#!/usr/bin/env python3
"""
每日量化拥挤度报告生成脚本
含：风格拥挤度 + 板块/个股龙头 + 大盘成交量异常与趋势阶段甄别
"""

import warnings
from datetime import datetime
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


def safe_float(val) -> Optional[float]:
    try:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return None
        return float(val)
    except Exception:
        return None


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
            "沪深300": "sh000300",
            "中证500": "sh000905",
            "中证1000": "sh000852",
            "上证指数": "sh000001",
            "深证成指": "sz399001",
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
            result["note"] = f"未找到PE列: {list(pe_1000.columns)}"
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
            result["note"] = f"未找到成交额列: {list(d1000.columns)}"
            return result
        amt_1000 = safe_float(d1000.iloc[-1][amount_col])
        amt_300 = safe_float(d300.iloc[-1][amount_col])
        if amt_1000 and amt_300 and (amt_1000 + amt_300) > 0:
            result["approx_ratio"] = amt_1000 / (amt_1000 + amt_300)
        result["note"] = "ok (approximate)"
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
        result["note"] = "ok (style proxy)"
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
        result["note"] = "ok (style proxy: Size / Mom / Value)"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_market_volume_trend() -> Dict[str, Any]:
    """用上证+深成成交量之和作为两市活跃度代理，识别放量启动、天量高潮、缩量结束等阶段。"""
    result = {
        "latest_vol": None, "vol_ma20": None, "vol_ratio_ma20": None, "vol_pct_1y": None,
        "vol_chg_1d": None, "index_ret_5d": None, "index_ret_20d": None,
        "phase": "未知", "phase_emoji": "⚪", "signals": [], "note": "",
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
        ratio = result["vol_ratio_ma20"] or 0
        pct = result["vol_pct_1y"] or 0
        ret5 = result["index_ret_5d"] or 0
        ret20 = result["index_ret_20d"] or 0
        chg = result["vol_chg_1d"] or 0
        signals = []
        if ratio >= 1.5 and pct >= 0.70 and ret5 > 0.01:
            phase, emoji = "放量启动", "🚀"
            signals.append(f"成交量较20日均量放大至 {ratio:.2f}x，1年分位 {pct:.0%}，近5日指数上涨，疑似趋势启动")
        elif ratio >= 1.8 or pct >= 0.95:
            if ret5 < 0:
                phase, emoji = "天量滞涨/见顶风险", "⚠️"
                signals.append(f"成交量极端放大（比MA20 {ratio:.2f}x / 分位 {pct:.0%}），但近5日指数下跌，警惕出货")
            else:
                phase, emoji = "天量高潮", "🔥"
                signals.append(f"成交量处于极端高位（比MA20 {ratio:.2f}x / 分位 {pct:.0%}），情绪高潮，注意后续能否持续")
        elif ratio <= 0.75 and pct <= 0.40:
            if ret20 < -0.03:
                phase, emoji = "缩量下跌", "📉"
                signals.append(f"成交量持续萎缩（比MA20 {ratio:.2f}x），指数中期偏弱，趋势可能结束或进入冰点")
            else:
                phase, emoji = "缩量整理", "😴"
                signals.append(f"成交量低于20日均量（{ratio:.2f}x），市场交投清淡，等待方向选择")
        elif ratio >= 1.15 and ret5 > 0 and ret20 > 0:
            phase, emoji = "温和放量上行", "📈"
            signals.append(f"成交量温和放大（{ratio:.2f}x），指数中短期均上涨，趋势延续中")
        else:
            phase, emoji = "常态波动", "➡️"
            signals.append("成交量与价格未出现显著异常，处于常规波动区间")
        if chg is not None and abs(chg) >= 0.25:
            direction = "骤增" if chg > 0 else "骤减"
            signals.append(f"单日成交量{direction} {chg:+.1%}，需关注是否转折信号")
        result["phase"] = phase
        result["phase_emoji"] = emoji
        result["signals"] = signals
        result["note"] = "ok (上证+深成 volume 代理)"
    except Exception as e:
        result["note"] = str(e)
    return result


def fetch_industry_boards(top_n: int = 8) -> Dict[str, Any]:
    result = {"boards": [], "note": ""}
    if not HAS_AKSHARE:
        result["note"] = "akshare 未安装"
        return result
    try:
        df = ak.stock_board_industry_name_em()
        if df is None or df.empty:
            result["note"] = "行业板块数据为空"
            return result
        col_map = {}
        for c in df.columns:
            if "涨跌幅" in str(c) and "领涨" not in str(c):
                col_map[c] = "涨跌幅"
            elif c in ["板块名称", "名称"]:
                col_map[c] = "板块名称"
            elif "领涨股票" == c or c == "领涨股":
                col_map[c] = "领涨股票"
            elif "领涨股票-涨跌幅" in str(c) or "领涨涨跌幅" in str(c):
                col_map[c] = "领涨涨跌幅"
            elif "上涨家数" in str(c):
                col_map[c] = "上涨家数"
            elif "下跌家数" in str(c):
                col_map[c] = "下跌家数"
            elif "换手率" in str(c):
                col_map[c] = "换手率"
        df = df.rename(columns=col_map)
        if "涨跌幅" not in df.columns:
            result["note"] = f"未找到涨跌幅列: {list(df.columns)}"
            return result
        df = df.sort_values("涨跌幅", ascending=False).head(top_n)
        boards = []
        for _, row in df.iterrows():
            boards.append({
                "name": str(row.get("板块名称", "")), "chg": safe_float(row.get("涨跌幅")),
                "leader": str(row.get("领涨股票", "")) if pd.notna(row.get("领涨股票")) else "",
                "leader_chg": safe_float(row.get("领涨涨跌幅")),
                "up": int(row["上涨家数"]) if "上涨家数" in row and pd.notna(row.get("上涨家数")) else None,
                "down": int(row["下跌家数"]) if "下跌家数" in row and pd.notna(row.get("下跌家数")) else None,
                "turnover": safe_float(row.get("换手率")),
            })
        result["boards"] = boards
        result["note"] = "ok"
    except Exception as e:
        result["note"] = f"行业板块获取失败: {e}"
    return result


def fetch_concept_boards(top_n: int = 8) -> Dict[str, Any]:
    result = {"boards": [], "note": ""}
    if not HAS_AKSHARE:
        result["note"] = "akshare 未安装"
        return result
    try:
        df = ak.stock_board_concept_name_em()
        if df is None or df.empty:
            result["note"] = "概念板块数据为空"
            return result
        col_map = {}
        for c in df.columns:
            if "涨跌幅" in str(c) and "领涨" not in str(c):
                col_map[c] = "涨跌幅"
            elif c in ["板块名称", "名称"]:
                col_map[c] = "板块名称"
            elif "领涨股票" == c or c == "领涨股":
                col_map[c] = "领涨股票"
            elif "领涨股票-涨跌幅" in str(c) or "领涨涨跌幅" in str(c):
                col_map[c] = "领涨涨跌幅"
            elif "上涨家数" in str(c):
                col_map[c] = "上涨家数"
            elif "下跌家数" in str(c):
                col_map[c] = "下跌家数"
            elif "换手率" in str(c):
                col_map[c] = "换手率"
        df = df.rename(columns=col_map)
        if "涨跌幅" not in df.columns:
            result["note"] = f"未找到涨跌幅列: {list(df.columns)}"
            return result
        df = df.sort_values("涨跌幅", ascending=False).head(top_n)
        boards = []
        for _, row in df.iterrows():
            boards.append({
                "name": str(row.get("板块名称", "")), "chg": safe_float(row.get("涨跌幅")),
                "leader": str(row.get("领涨股票", "")) if pd.notna(row.get("领涨股票")) else "",
                "leader_chg": safe_float(row.get("领涨涨跌幅")),
                "up": int(row["上涨家数"]) if "上涨家数" in row and pd.notna(row.get("上涨家数")) else None,
                "down": int(row["下跌家数"]) if "下跌家数" in row and pd.notna(row.get("下跌家数")) else None,
                "turnover": safe_float(row.get("换手率")),
            })
        result["boards"] = boards
        result["note"] = "ok"
    except Exception as e:
        result["note"] = f"概念板块获取失败: {e}"
    return result


def extract_stock_leaders(industry: Dict, concept: Dict, max_stocks: int = 12) -> List[Dict]:
    candidates = []
    for src_name, src in [("行业", industry), ("概念", concept)]:
        for b in src.get("boards", []):
            if b.get("leader") and b.get("leader") not in ("", "nan", "None"):
                candidates.append({
                    "stock": b["leader"], "chg": b.get("leader_chg"),
                    "board": b["name"], "board_chg": b.get("chg"), "source": src_name,
                })
    seen, leaders = set(), []
    for c in sorted(candidates, key=lambda x: (x.get("chg") or -999), reverse=True):
        if c["stock"] not in seen:
            seen.add(c["stock"])
            leaders.append(c)
        if len(leaders) >= max_stocks:
            break
    return leaders


def determine_crowding_level(indicators: Dict[str, Any]) -> Tuple[str, List[str]]:
    signals, score = [], 0
    pct = indicators.get("small_cap_premium_pct")
    if pct is not None:
        if pct >= 0.90:
            signals.append(f"小盘估值溢价处于极高分位（{pct:.1%}）"); score += 2
        elif pct >= 0.80:
            signals.append(f"小盘估值溢价偏高（{pct:.1%}）"); score += 1
    vol_ratio = indicators.get("momentum_vol_ratio")
    if vol_ratio is not None:
        if vol_ratio >= 1.8:
            signals.append(f"风格相对波动显著放大（{vol_ratio:.2f}x）"); score += 2
        elif vol_ratio >= 1.4:
            signals.append(f"风格相对波动上升（{vol_ratio:.2f}x）"); score += 1
    turnover = indicators.get("mid_small_turnover_ratio")
    if turnover is not None and turnover >= 0.55:
        signals.append(f"中小盘成交占比偏高（{turnover:.1%}）"); score += 1
    factor_corr = indicators.get("factor_corr")
    if factor_corr is not None:
        if factor_corr >= 0.6:
            signals.append(f"风格因子相关性偏高（{factor_corr:.2f}），同质化风险上升"); score += 1
        elif factor_corr >= 0.4:
            signals.append(f"风格因子相关性中等（{factor_corr:.2f}）")
    level = "高" if score >= 4 else ("中" if score >= 2 else "低")
    if not signals:
        signals.append("暂无明显拥挤信号")
    return level, signals


def collect_all_indicators() -> Dict[str, Any]:
    print("正在计算小盘估值溢价..."); premium = calc_small_cap_premium()
    print("正在计算成交结构..."); turnover = calc_turnover_structure()
    print("正在计算动量/风格代理指标..."); momentum = calc_momentum_proxy()
    print("正在计算风格因子相关性..."); factor_corr = calc_style_factor_correlation(window=40)
    print("正在分析大盘成交量与趋势阶段..."); vol_trend = calc_market_volume_trend()
    print("正在获取行业板块龙头..."); industry = fetch_industry_boards(top_n=8)
    print("正在获取概念板块龙头..."); concept = fetch_concept_boards(top_n=8)
    stock_leaders = extract_stock_leaders(industry, concept, max_stocks=12)
    indicators = {
        "date": get_today_str(),
        "csi1000_pe": premium.get("csi1000_pe"), "csi300_pe": premium.get("csi300_pe"),
        "small_cap_premium": premium.get("premium"), "small_cap_premium_pct": premium.get("premium_percentile"),
        "mid_small_turnover_ratio": turnover.get("approx_ratio"),
        "momentum_vol_ratio": momentum.get("rel_vol_ratio"), "rel_strength_20d": momentum.get("rel_strength_20d"),
        "factor_corr": factor_corr.get("factor_corr"), "corr_size_mom": factor_corr.get("corr_size_mom"),
        "avg_excess_return_1m": None,
        "mkt_vol": vol_trend.get("latest_vol"), "mkt_vol_ma20": vol_trend.get("vol_ma20"),
        "mkt_vol_ratio": vol_trend.get("vol_ratio_ma20"), "mkt_vol_pct": vol_trend.get("vol_pct_1y"),
        "mkt_vol_chg_1d": vol_trend.get("vol_chg_1d"),
        "index_ret_5d": vol_trend.get("index_ret_5d"), "index_ret_20d": vol_trend.get("index_ret_20d"),
        "trend_phase": vol_trend.get("phase"), "trend_phase_emoji": vol_trend.get("phase_emoji"),
        "trend_signals": vol_trend.get("signals", []),
        "industry_boards": industry.get("boards", []), "concept_boards": concept.get("boards", []),
        "stock_leaders": stock_leaders,
        "data_notes": {
            "premium": premium.get("note"), "turnover": turnover.get("note"),
            "momentum": momentum.get("note"), "factor_corr": factor_corr.get("note"),
            "vol_trend": vol_trend.get("note"), "industry": industry.get("note"),
            "concept": concept.get("note"), "enhance": "免费数据源限制，指增平均超额暂不可用",
        },
    }
    level, signals = determine_crowding_level(indicators)
    indicators["crowding_level"] = level
    indicators["signals"] = signals
    return indicators


def fmt(val, pct=False, digits=2) -> str:
    if val is None: return "N/A"
    if pct: return f"{val:.1%}"
    return f"{val:.{digits}f}"


def fmt_vol(val) -> str:
    if val is None: return "N/A"
    return f"{val / 1e8:.1f}亿"


def render_board_table(boards: List[Dict], title: str) -> str:
    if not boards: return f"### {title}\n\n暂无数据\n"
    lines = [f"### {title}", "", "| 排名 | 板块 | 涨跌幅 | 领涨股 | 领涨涨幅 | 上涨/下跌 | 换手率 |", "|------|------|--------|--------|----------|-----------|--------|"]
    for i, b in enumerate(boards, 1):
        up_down = f"{b['up']}/{b['down']}" if b.get("up") is not None and b.get("down") is not None else ""
        lines.append(f"| {i} | {b.get('name','')} | {fmt(b.get('chg'))}% | {b.get('leader','')} | {fmt(b.get('leader_chg'))}% | {up_down} | {fmt(b.get('turnover'))}% |")
    lines.append("")
    return "\n".join(lines)


def render_stock_leaders(leaders: List[Dict]) -> str:
    if not leaders: return "### 个股龙头汇总\n\n暂无数据\n"
    lines = ["### 个股龙头汇总（来自热门板块领涨股）", "", "| 排名 | 股票 | 涨幅 | 所属板块 | 板块涨幅 | 来源 |", "|------|------|------|----------|----------|------|"]
    for i, s in enumerate(leaders, 1):
        lines.append(f"| {i} | **{s.get('stock','')}** | {fmt(s.get('chg'))}% | {s.get('board','')} | {fmt(s.get('board_chg'))}% | {s.get('source','')} |")
    lines.append("")
    return "\n".join(lines)


def render_report(ind: Dict[str, Any]) -> str:
    date = ind["date"]
    level = ind.get("crowding_level", "未知")
    emoji = {"低": "🟢", "中": "🟡", "高": "🔴"}.get(level, "⚪")
    phase = ind.get("trend_phase", "未知")
    phase_emoji = ind.get("trend_phase_emoji", "⚪")
    signals_text = "\n".join(f"- {s}" for s in ind.get("signals", []))
    trend_signals = "\n".join(f"- {s}" for s in ind.get("trend_signals", []))
    notes = ind.get("data_notes", {})
    note_lines = [f"- **{k}**: {v}" for k, v in notes.items() if v]
    industry_section = render_board_table(ind.get("industry_boards", []), "行业板块龙头（涨幅 Top）")
    concept_section = render_board_table(ind.get("concept_boards", []), "概念板块龙头（涨幅 Top）")
    stock_section = render_stock_leaders(ind.get("stock_leaders", []))
    report = f"""# 量化拥挤度日报 - {date}

**更新日期**：{date}  
**整体拥挤等级**：{emoji} **{level}**  
**趋势阶段**：{phase_emoji} **{phase}**

---

## 1. 核心拥挤指标

| 指标 | 当前值 | 说明 |
|------|--------|------|
| 中证1000 PE | {fmt(ind.get('csi1000_pe'))} | 滚动/静态市盈率 |
| 沪深300 PE | {fmt(ind.get('csi300_pe'))} | 滚动/静态市盈率 |
| 小盘相对估值溢价 | {fmt(ind.get('small_cap_premium'))} | 中证1000 / 沪深300 |
| 小盘溢价历史分位 | {fmt(ind.get('small_cap_premium_pct'), pct=True)} | 近3年分位数 |
| 中小盘成交占比（近似） | {fmt(ind.get('mid_small_turnover_ratio'), pct=True)} | 中证1000/(1000+300) |
| 风格相对波动率倍数 | {fmt(ind.get('momentum_vol_ratio'))} | 近20日 vs 近1年 |
| 近20日相对强度 | {fmt(ind.get('rel_strength_20d'), digits=4)} | 中证1000 相对沪深300 |
| 风格因子平均相关性 | {fmt(ind.get('factor_corr'), digits=3)} | Size / Mom / Value 代理 |
| Size-Mom 相关性 | {fmt(ind.get('corr_size_mom'), digits=3)} | 风格内部联动 |

---

## 2. 大盘成交量与趋势阶段

| 指标 | 当前值 | 说明 |
|------|--------|------|
| 两市成交量（上证+深成） | {fmt_vol(ind.get('mkt_vol'))} | 活跃度代理 |
| 20日均量 | {fmt_vol(ind.get('mkt_vol_ma20'))} | - |
| 量比（当日/MA20） | {fmt(ind.get('mkt_vol_ratio'))}x | >1.5 显著放量 |
| 成交量1年分位 | {fmt(ind.get('mkt_vol_pct'), pct=True)} | 历史位置 |
| 单日成交量变化 | {fmt(ind.get('mkt_vol_chg_1d'), pct=True)} | 骤变信号 |
| 上证近5日涨跌 | {fmt(ind.get('index_ret_5d'), pct=True)} | - |
| 上证近20日涨跌 | {fmt(ind.get('index_ret_20d'), pct=True)} | - |

**阶段判断**：{phase_emoji} **{phase}**

{trend_signals}

**规则摘要**：
- 🚀 **放量启动**：量比≥1.5 + 分位≥70% + 近5日上涨
- 🔥 **天量高潮**：量比≥1.8 或 分位≥95%（若价格滞涨则标⚠️见顶风险）
- 📈 **温和放量上行**：量比≥1.15 且中短期上涨
- 😴 **缩量整理 / 📉 缩量下跌**：量比≤0.75 且分位偏低

---

## 3. 拥挤触发信号

{signals_text}

---

## 4. 板块 & 个股龙头甄别

{industry_section}

{concept_section}

{stock_section}

**甄别说明**：板块按涨幅排序；个股龙头汇总自热门板块领涨股。高拥挤 + 天量阶段需警惕一致预期风险。

---

## 5. 简要解读

- **估值拥挤**：小盘溢价分位越高，中低频量化在小盘上的拥挤风险越大。
- **成交量阶段**：放量启动利于趋势延续；天量后若滞涨，常是短线高潮信号；持续缩量则趋势动能减弱。
- **因子同质化**：风格因子相关性升高，策略多样性下降。
- **板块/个股**：热门方向与领涨股集中时，量化与游资共振概率上升。

---

## 6. 数据说明

{chr(10).join(note_lines) if note_lines else "- 无额外说明"}

> 本报告由脚本自动生成。成交量用上证+深成 volume 之和代理；风格因子为指数代理。

---

*仅供研究参考，不构成投资建议。*
"""
    return report


def main():
    print(f"[{datetime.now()}] 开始生成每日拥挤度报告...")
    indicators = collect_all_indicators()
    report_content = render_report(indicators)
    output_dir = Path("daily")
    output_dir.mkdir(exist_ok=True)
    date_str = indicators["date"]
    (output_dir / f"{date_str}.md").write_text(report_content, encoding="utf-8")
    Path("LATEST_REPORT.md").write_text(report_content, encoding="utf-8")
    print(f"报告已生成: daily/{date_str}.md")
    print(f"拥挤等级: {indicators.get('crowding_level')}")
    print(f"趋势阶段: {indicators.get('trend_phase')}")
    print(f"量比: {indicators.get('mkt_vol_ratio')}")


if __name__ == "__main__":
    main()
