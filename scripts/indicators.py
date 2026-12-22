#!/usr/bin/env python3
"""指标计算模块：风格拥挤、量能趋势、市场广度、量价同步、连板情绪、波动率regime"""

import warnings
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple

import pandas as pd
import numpy as np

warnings.filterwarnings("ignore")

try:
    import akshare as ak
    HAS_AKSHARE = True
except ImportError:
    HAS_AKSHARE = False
    print("Warning: akshare not installed")


def get_today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def get_date_yyyymmdd(offset_days: int = 0) -> str:
    return (datetime.now() - timedelta(days=offset_days)).strftime("%Y%m%d")


def safe_float(val) -> Optional[float]:
    try:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return None
        return float(val)
    except Exception:
        return None


def fmt(val, pct=False, digits=2) -> str:
    if val is None:
        return "N/A"
    if pct:
        return f"{val:.1%}"
    return f"{val:.{digits}f}"


def fmt_vol(val) -> str:
    if val is None:
        return "N/A"
    return f"{val / 1e8:.1f}亿"


def fetch_index_pe(symbol: str) -> Optional[pd.DataFrame]:
    if not HAS_AKSHARE:
        return None
    try:
        df = ak.stock_index_pe_lg(symbol=symbol)
        if df is None or df.empty:
            return None
        df = df.copy()
        if "日期" in df.columns:
            df["date"] = pd.to_datetime(df["日期"])
        elif "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"])
        else:
            return None
        return df.sort_values("date")
    except Exception as e:
        print(f"获取 {symbol} PE 失败: {e}")
        return None


def fetch_index_daily(symbol: str) -> Optional[pd.DataFrame]:
    if not HAS_AKSHARE:
        return None
    try:
        code_map = {
            "沪深300": "sh000300", "中证500": "sh000905", "中证1000": "sh000852",
            "上证指数": "sh000001", "深证成指": "sz399001",
        }
        sina_code = code_map.get(symbol, symbol)
        df = ak.index_zh_daily_sina(symbol=sina_code)
        if df is None or df.empty:
            return None
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"])
        return df.sort_values("date")
    except Exception as e:
        print(f"获取 {symbol} 日线失败: {e}")
        return None


def calc_percentile(series: pd.Series, lookback: int = 750) -> Optional[float]:
    if series is None or len(series) < 30:
        return None
    s = series.dropna().tail(lookback)
    if len(s) < 30:
        return None
    latest = s.iloc[-1]
    return float((s <= latest).mean())


def calc_small_cap_premium() -> Dict[str, Any]:
    result = {"csi1000_pe": None, "csi300_pe": None, "premium": None, "premium_percentile": None, "note": ""}
    try:
        pe_1000 = fetch_index_pe("中证1000")
        pe_300 = fetch_index_pe("沪深300")
        if pe_1000 is None or pe_300 is None:
            result["note"] = "PE数据获取失败"
            return result
        pe_col_candidates = ["滚动市盈率", "静态市盈率", "等权滚动市盈率", "middlePETTM", "averagePETTM"]
        pe_col_1000 = next((c for c in pe_col_candidates if c in pe_1000.columns), None)
        pe_col_300 = next((c for c in pe_col_candidates if c in pe_300.columns), None)
        if pe_col_1000 is None or pe_col_300 is None:
            result["note"] = "未找到PE列"
            return result
        df = pd.merge(
            pe_1000[["date", pe_col_1000]].rename(columns={pe_col_1000: "pe_1000"}),
            pe_300[["date", pe_col_300]].rename(columns={pe_col_300: "pe_300"}),
            on="date", how="inner",
        ).dropna()
        if df.empty:
            result["note"] = "合并后无数据"
            return result
        df["premium"] = df["pe_1000"] / df["pe_300"]
        latest = df.iloc[-1]
        result["csi1000_pe"] = safe_float(latest["pe_1000"])
        result["csi300_pe"] = safe_float(latest["pe_300"])
        result["premium"] = safe_float(latest["premium"])
        result["premium_percentile"] = calc_percentile(df["premium"], lookback=750)
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_turnover_structure() -> Dict[str, Any]:
    result = {"approx_ratio": None, "note": ""}
    try:
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")
        if d1000 is None or d300 is None:
            result["note"] = "日线数据获取失败"
            return result
        amount_col = next((c for c in ["amount", "成交额", "volume"] if c in d1000.columns), None)
        if amount_col is None:
            result["note"] = "未找到成交额列"
            return result
        amt_1000 = safe_float(d1000.iloc[-1][amount_col])
        amt_300 = safe_float(d300.iloc[-1][amount_col])
        if amt_1000 and amt_300 and (amt_1000 + amt_300) > 0:
            result["approx_ratio"] = amt_1000 / (amt_1000 + amt_300)
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_momentum_proxy() -> Dict[str, Any]:
    result = {"rel_strength_20d": None, "rel_vol_ratio": None, "note": ""}
    try:
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")
        if d1000 is None or d300 is None or len(d1000) < 60:
            result["note"] = "数据不足"
            return result
        df = pd.merge(
            d1000[["date", "close"]].rename(columns={"close": "c1000"}),
            d300[["date", "close"]].rename(columns={"close": "c300"}),
            on="date", how="inner",
        ).sort_values("date")
        df["ret_1000"] = df["c1000"].pct_change()
        df["ret_300"] = df["c300"].pct_change()
        df["rel_ret"] = df["ret_1000"] - df["ret_300"]
        result["rel_strength_20d"] = safe_float(df["rel_ret"].tail(20).sum())
        vol_20 = df["rel_ret"].tail(20).std() * np.sqrt(252)
        vol_long = df["rel_ret"].tail(252).std() * np.sqrt(252)
        if vol_long and vol_long > 0:
            result["rel_vol_ratio"] = safe_float(vol_20 / vol_long)
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_style_factor_correlation(window: int = 40) -> Dict[str, Any]:
    result = {"factor_corr": None, "corr_size_mom": None, "note": ""}
    try:
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")
        if d1000 is None or d300 is None or len(d1000) < window + 30:
            result["note"] = "数据不足"
            return result
        df = pd.merge(
            d1000[["date", "close"]].rename(columns={"close": "c1000"}),
            d300[["date", "close"]].rename(columns={"close": "c300"}),
            on="date", how="inner",
        ).sort_values("date").reset_index(drop=True)
        df["ret_1000"] = df["c1000"].pct_change()
        df["ret_300"] = df["c300"].pct_change()
        df["size"] = df["ret_1000"] - df["ret_300"]
        df["mom"] = df["size"].rolling(20).sum().diff()
        df["value_proxy"] = -df["size"].rolling(60).mean()
        factors = df[["size", "mom", "value_proxy"]].dropna().tail(window + 5)
        if len(factors) < window:
            result["note"] = "有效因子序列不足"
            return result
        corr = factors.tail(window).corr()
        mask = np.triu(np.ones(corr.shape), k=1).astype(bool)
        avg_corr = corr.where(mask).stack().mean()
        result["factor_corr"] = safe_float(avg_corr)
        result["corr_size_mom"] = safe_float(corr.loc["size", "mom"]) if "size" in corr.index else None
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_market_breadth() -> Dict[str, Any]:
    result = {
        "up": None, "down": None, "flat": None, "breadth_ratio": None,
        "limit_up": None, "real_limit_up": None, "limit_down": None,
        "activity": None, "note": "",
    }
    if not HAS_AKSHARE:
        result["note"] = "akshare未安装"
        return result
    try:
        df = ak.stock_market_activity_legu()
        m = {str(k).strip(): v for k, v in zip(df["item"].astype(str), df["value"])}
        result["up"] = safe_float(m.get("上涨"))
        result["down"] = safe_float(m.get("下跌"))
        result["flat"] = safe_float(m.get("平盘"))
        result["limit_up"] = safe_float(m.get("涨停"))
        result["real_limit_up"] = safe_float(m.get("真实涨停"))
        result["limit_down"] = safe_float(m.get("跌停"))
        act = m.get("活跃度")
        if isinstance(act, str) and act.endswith("%"):
            result["activity"] = safe_float(act.replace("%", "")) / 100.0
        else:
            result["activity"] = safe_float(act)
        up, down = result["up"], result["down"]
        if up is not None and down is not None and (up + down) > 0:
            result["breadth_ratio"] = up / (up + down)
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_market_volume_trend() -> Dict[str, Any]:
    result = {
        "latest_vol": None, "vol_ma20": None, "vol_ratio_ma20": None, "vol_pct_1y": None,
        "vol_chg_1d": None, "index_ret_5d": None, "index_ret_20d": None,
        "price_vol_sync": None, "phase": "未知", "phase_emoji": "⚪", "signals": [], "note": "",
    }
    try:
        sh = fetch_index_daily("上证指数")
        sz = fetch_index_daily("深证成指")
        if sh is None or sz is None or len(sh) < 60:
            result["note"] = "指数日线不足"
            return result
        df = pd.merge(
            sh[["date", "close", "volume"]].rename(columns={"close": "sh_close", "volume": "sh_vol"}),
            sz[["date", "close", "volume"]].rename(columns={"close": "sz_close", "volume": "sz_vol"}),
            on="date", how="inner",
        ).sort_values("date").reset_index(drop=True)
        df["mkt_vol"] = df["sh_vol"] + df["sz_vol"]
        df["sh_ret"] = df["sh_close"].pct_change()
        df["vol_ma20"] = df["mkt_vol"].rolling(20).mean()
        df["vol_ratio"] = df["mkt_vol"] / df["vol_ma20"]
        df["vol_chg"] = df["mkt_vol"].pct_change()
        latest = df.iloc[-1]
        result["latest_vol"] = safe_float(latest["mkt_vol"])
        result["vol_ma20"] = safe_float(latest["vol_ma20"])
        result["vol_ratio_ma20"] = safe_float(latest["vol_ratio"])
        result["vol_chg_1d"] = safe_float(latest["vol_chg"])
        result["vol_pct_1y"] = calc_percentile(df["mkt_vol"], lookback=252)
        if len(df) >= 6:
            result["index_ret_5d"] = safe_float(df["sh_close"].iloc[-1] / df["sh_close"].iloc[-6] - 1)
        if len(df) >= 21:
            result["index_ret_20d"] = safe_float(df["sh_close"].iloc[-1] / df["sh_close"].iloc[-21] - 1)
        recent = df.tail(6)
        ret5 = result["index_ret_5d"] or 0
        vol_chg5 = safe_float(recent["mkt_vol"].iloc[-1] / recent["mkt_vol"].iloc[0] - 1) if len(recent) >= 2 else 0
        if ret5 > 0.005 and (vol_chg5 or 0) > 0.05:
            result["price_vol_sync"] = "价量齐升"
        elif ret5 > 0.005 and (vol_chg5 or 0) < -0.05:
            result["price_vol_sync"] = "价升量缩"
        elif ret5 < -0.005 and (vol_chg5 or 0) > 0.05:
            result["price_vol_sync"] = "价跌量增"
        elif ret5 < -0.005 and (vol_chg5 or 0) < -0.05:
            result["price_vol_sync"] = "价跌量缩"
        else:
            result["price_vol_sync"] = "中性"
        ratio = result["vol_ratio_ma20"] or 0
        pct = result["vol_pct_1y"] or 0
        ret20 = result["index_ret_20d"] or 0
        chg = result["vol_chg_1d"] or 0
        signals = []
        if ratio >= 1.5 and pct >= 0.70 and ret5 > 0.01:
            phase, emoji = "放量启动", "🚀"
            signals.append(f"成交量较MA20放大至 {ratio:.2f}x，分位 {pct:.0%}，近5日上涨，疑似趋势启动")
        elif ratio >= 1.8 or pct >= 0.95:
            if ret5 < 0:
                phase, emoji = "天量滞涨/见顶风险", "⚠️"
                signals.append(f"成交量极端放大（{ratio:.2f}x / 分位 {pct:.0%}），近5日下跌，警惕出货")
            else:
                phase, emoji = "天量高潮", "🔥"
                signals.append(f"成交量极端高位（{ratio:.2f}x / 分位 {pct:.0%}），情绪高潮")
        elif ratio <= 0.75 and pct <= 0.40:
            if ret20 < -0.03:
                phase, emoji = "缩量下跌", "📉"
                signals.append(f"成交量持续萎缩（{ratio:.2f}x），指数中期偏弱")
            else:
                phase, emoji = "缩量整理", "😴"
                signals.append(f"成交量低于MA20（{ratio:.2f}x），交投清淡")
        elif ratio >= 1.15 and ret5 > 0 and ret20 > 0:
            phase, emoji = "温和放量上行", "📈"
            signals.append(f"成交量温和放大（{ratio:.2f}x），趋势延续中")
        else:
            phase, emoji = "常态波动", "➡️"
            signals.append("成交量与价格未出现显著异常")
        if result["price_vol_sync"] == "价升量缩":
            signals.append("⚠️ 价升量缩，上涨动能存疑")
        elif result["price_vol_sync"] == "价量齐升":
            signals.append("✅ 价量齐升，上涨较健康")
        if chg is not None and abs(chg) >= 0.25:
            direction = "骤增" if chg > 0 else "骤减"
            signals.append(f"单日成交量{direction} {chg:+.1%}")
        result["phase"] = phase
        result["phase_emoji"] = emoji
        result["signals"] = signals
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_limit_up_sentiment() -> Dict[str, Any]:
    result = {
        "limit_up_count": None, "max_lianban": None, "lianban_ge2": None,
        "top_lianban": [], "prev_zt_count": None, "prev_zt_avg_ret": None,
        "emotion": "未知", "note": "",
    }
    if not HAS_AKSHARE:
        result["note"] = "akshare未安装"
        return result
    try:
        d = get_date_yyyymmdd(0)
        pool = None
        for offset in range(0, 5):
            try:
                dd = get_date_yyyymmdd(offset)
                pool = ak.stock_zt_pool_em(date=dd)
                if pool is not None and len(pool) > 0:
                    d = dd
                    break
            except Exception:
                continue
        if pool is None or len(pool) == 0:
            result["note"] = "涨停池获取失败"
            return result
        result["limit_up_count"] = len(pool)
        if "连板数" in pool.columns:
            result["max_lianban"] = int(pool["连板数"].max())
            result["lianban_ge2"] = int((pool["连板数"] >= 2).sum())
            top = pool.sort_values("连板数", ascending=False).head(6)
            for _, r in top.iterrows():
                result["top_lianban"].append({
                    "name": str(r.get("名称", "")),
                    "lianban": int(r["连板数"]) if pd.notna(r.get("连板数")) else 0,
                    "industry": str(r.get("所属行业", "")),
                })
        try:
            prev = ak.stock_zt_pool_previous_em(date=d)
            if prev is not None and len(prev) > 0:
                result["prev_zt_count"] = len(prev)
                if "涨跌幅" in prev.columns:
                    mean_pct = prev["涨跌幅"].mean()
                    result["prev_zt_avg_ret"] = safe_float(mean_pct / 100.0) if mean_pct is not None else None
        except Exception:
            pass
        max_lb = result["max_lianban"] or 0
        avg_ret = result["prev_zt_avg_ret"]
        if max_lb >= 5 and (avg_ret or 0) > 0.02:
            result["emotion"] = "高潮"
        elif max_lb >= 3 and (avg_ret or 0) > 0:
            result["emotion"] = "偏强"
        elif max_lb <= 2 and (avg_ret or 0) < -0.02:
            result["emotion"] = "退潮"
        elif (avg_ret or 0) < -0.03:
            result["emotion"] = "亏钱效应明显"
        else:
            result["emotion"] = "平稳"
        result["note"] = f"ok (date={d})"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_volatility_regime() -> Dict[str, Any]:
    result = {"vol_20d": None, "vol_60d": None, "vol_ratio": None, "regime": "未知", "note": ""}
    try:
        sh = fetch_index_daily("上证指数")
        if sh is None or len(sh) < 80:
            result["note"] = "数据不足"
            return result
        sh = sh.sort_values("date")
        sh["ret"] = sh["close"].pct_change()
        vol20 = sh["ret"].tail(20).std() * np.sqrt(252)
        vol60 = sh["ret"].tail(60).std() * np.sqrt(252)
        result["vol_20d"] = safe_float(vol20)
        result["vol_60d"] = safe_float(vol60)
        if vol60 and vol60 > 0:
            ratio = vol20 / vol60
            result["vol_ratio"] = safe_float(ratio)
            if ratio >= 1.3:
                result["regime"] = "波动扩张"
            elif ratio <= 0.75:
                result["regime"] = "波动收缩"
            else:
                result["regime"] = "波动常态"
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)
    return result


def fetch_industry_boards(top_n: int = 6) -> Dict[str, Any]:
    result = {"boards": [], "note": ""}
    if not HAS_AKSHARE:
        result["note"] = "akshare未安装"
        return result
    try:
        df = ak.stock_board_industry_name_em()
        if df is None or df.empty:
            result["note"] = "行业板块为空"
            return result
        col_map = {}
        for c in df.columns:
            if "涨跌幅" in str(c) and "领涨" not in str(c):
                col_map[c] = "涨跌幅"
            elif c in ["板块名称", "名称"]:
                col_map[c] = "板块名称"
            elif "领涨股票" == c:
                col_map[c] = "领涨股票"
            elif "领涨股票-涨跌幅" in str(c):
                col_map[c] = "领涨涨跌幅"
        df = df.rename(columns=col_map)
        if "涨跌幅" not in df.columns:
            result["note"] = "无涨跌幅列"
            return result
        df = df.sort_values("涨跌幅", ascending=False).head(top_n)
        for _, row in df.iterrows():
            result["boards"].append({
                "name": str(row.get("板块名称", "")),
                "chg": safe_float(row.get("涨跌幅")),
                "leader": str(row.get("领涨股票", "")) if pd.notna(row.get("领涨股票")) else "",
                "leader_chg": safe_float(row.get("领涨涨跌幅")),
            })
        result["note"] = "ok"
    except Exception as e:
        result["note"] = str(e)[:100]
    return result


def determine_crowding_level(ind: Dict) -> Tuple[str, List[str]]:
    signals, score = [], 0
    pct = ind.get("small_cap_premium_pct")
    if pct is not None:
        if pct >= 0.90:
            signals.append(f"小盘估值溢价极高分位（{pct:.1%}）"); score += 2
        elif pct >= 0.80:
            signals.append(f"小盘估值溢价偏高（{pct:.1%}）"); score += 1
    vol_ratio = ind.get("momentum_vol_ratio")
    if vol_ratio is not None:
        if vol_ratio >= 1.8:
            signals.append(f"风格波动显著放大（{vol_ratio:.2f}x）"); score += 2
        elif vol_ratio >= 1.4:
            signals.append(f"风格波动上升（{vol_ratio:.2f}x）"); score += 1
    if ind.get("mid_small_turnover_ratio") is not None and ind["mid_small_turnover_ratio"] >= 0.55:
        signals.append(f"中小盘成交占比偏高（{ind['mid_small_turnover_ratio']:.1%}）"); score += 1
    fc = ind.get("factor_corr")
    if fc is not None and fc >= 0.6:
        signals.append(f"风格因子相关性偏高（{fc:.2f}）"); score += 1
    level = "高" if score >= 4 else ("中" if score >= 2 else "低")
    if not signals:
        signals.append("暂无明显拥挤信号")
    return level, signals


def build_trend_score(ind: Dict) -> Tuple[int, List[str], str]:
    score = 0
    reasons = []
    vr = ind.get("mkt_vol_ratio") or 0
    if vr >= 1.5:
        score += 2; reasons.append("量能显著放大")
    elif vr >= 1.15:
        score += 1; reasons.append("量能温和放大")
    br = ind.get("breadth_ratio")
    if br is not None:
        if br >= 0.55:
            score += 2; reasons.append(f"上涨家数占比高（{br:.0%}）")
        elif br >= 0.45:
            score += 1; reasons.append(f"上涨家数占比尚可（{br:.0%}）")
        elif br < 0.35:
            score -= 1; reasons.append(f"上涨家数占比偏低（{br:.0%}）")
    lu = ind.get("limit_up_count") or 0
    if lu >= 80:
        score += 1; reasons.append(f"涨停家数较多（{lu}）")
    max_lb = ind.get("max_lianban") or 0
    if max_lb >= 4:
        score += 1; reasons.append(f"连板高度{max_lb}板")
    prev_ret = ind.get("prev_zt_avg_ret")
    if prev_ret is not None:
        if prev_ret > 0.02:
            score += 1; reasons.append("昨日涨停今日赚钱效应好")
        elif prev_ret < -0.03:
            score -= 1; reasons.append("昨日涨停今日亏钱效应明显")
    sync = ind.get("price_vol_sync")
    if sync == "价量齐升":
        score += 1; reasons.append("价量齐升")
    elif sync == "价升量缩":
        score -= 1; reasons.append("价升量缩")
    regime = ind.get("vol_regime")
    if regime == "波动扩张" and (ind.get("index_ret_5d") or 0) > 0:
        score += 1; reasons.append("波动扩张且价格上涨")
    elif regime == "波动收缩":
        reasons.append("波动收缩（可能酝酿方向）")
    if ind.get("crowding_level") == "高":
        score -= 1; reasons.append("风格拥挤度高，警惕反杀")
    score = max(0, min(10, score))
    if score >= 7:
        bias = "偏多·启动/延续概率较高"
    elif score >= 4:
        bias = "中性偏多·需进一步确认"
    elif score >= 2:
        bias = "中性·方向不明"
    else:
        bias = "偏空/谨慎·胜率偏低"
    return score, reasons, bias
