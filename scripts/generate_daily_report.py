#!/usr/bin/env python3
"""
每日量化拥挤度报告生成脚本
支持 GitHub Actions 自动运行 + 本地手动运行

已实现：
- 小盘相对估值溢价及分位数
- 风格相对波动率 / 相对强度
- 中小盘成交占比近似
- 风格因子相关性代理（Size / Mom-proxy / Value-proxy）

指增超额：受免费数据源限制，目前提供说明与扩展接口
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
        }
        sina_code = code_map.get(symbol, symbol)
        df = ak.stock_zh_index_daily(symbol=sina_code)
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
    result = {
        "csi1000_pe": None,
        "csi300_pe": None,
        "premium": None,
        "premium_percentile": None,
        "note": "",
    }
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
            on="date",
            how="inner",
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
    result = {
        "approx_ratio": None,
        "note": "",
    }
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
    result = {
        "rel_strength_20d": None,
        "rel_vol_ratio": None,
        "note": "",
    }
    try:
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")
        if d1000 is None or d300 is None or len(d1000) < 60:
            result["note"] = "数据不足"
            return result

        df = pd.merge(
            d1000[["date", "close"]].rename(columns={"close": "c1000"}),
            d300[["date", "close"]].rename(columns={"close": "c300"}),
            on="date",
            how="inner",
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
    """
    风格因子相关性代理
    - Size: 中证1000 日收益 - 沪深300 日收益
    - Mom-proxy: 中证1000 近20日累计收益变化（差分）近似
    - Value-proxy: 用 PE 溢价的日变化近似（若有）
    计算近 window 日两两平均相关性
    """
    result = {
        "factor_corr": None,
        "corr_size_mom": None,
        "note": "",
    }
    try:
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")
        if d1000 is None or d300 is None or len(d1000) < window + 30:
            result["note"] = "数据不足"
            return result

        df = pd.merge(
            d1000[["date", "close"]].rename(columns={"close": "c1000"}),
            d300[["date", "close"]].rename(columns={"close": "c300"}),
            on="date",
            how="inner",
        ).sort_values("date").reset_index(drop=True)

        df["ret_1000"] = df["c1000"].pct_change()
        df["ret_300"] = df["c300"].pct_change()

        # Size factor proxy
        df["size"] = df["ret_1000"] - df["ret_300"]

        # Momentum proxy: 20-day relative strength change
        df["mom"] = df["size"].rolling(20).sum().diff()

        # Value proxy: try PE premium change
        pe_data = calc_small_cap_premium()
        # 我们只有最新溢价，这里用 size 的反向或简单用 -size 作为粗代理不理想
        # 更好：用中证1000与沪深300的累计相对表现作为另一维度
        df["value_proxy"] = -df["size"].rolling(60).mean()  # 长期均值回归代理

        factors = df[["size", "mom", "value_proxy"]].dropna().tail(window + 5)
        if len(factors) < window:
            result["note"] = "有效因子序列不足"
            return result

        corr = factors.tail(window).corr()
        # 平均上三角相关性
        mask = np.triu(np.ones(corr.shape), k=1).astype(bool)
        avg_corr = corr.where(mask).stack().mean()
        result["factor_corr"] = safe_float(avg_corr)
        result["corr_size_mom"] = safe_float(corr.loc["size", "mom"]) if "size" in corr.index else None
        result["note"] = "ok (style proxy: Size / Mom / Value)"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_index_enhance_proxy() -> Dict[str, Any]:
    """
    指增超额代理说明
    免费稳定日更的「全市场指增平均超额」数据源非常有限。
    这里返回明确状态，并预留扩展位。
    """
    return {
        "avg_excess_1m": None,
        "note": (
            "免费数据源难以稳定获取全市场中证500/1000指增产品的日度平均超额。"
            "建议后续接入：1) 朝阳永续/私募排排等付费数据；"
            "2) 或自行维护一篮子代表性公募指增基金净值。"
            "当前以风格因子与估值拥挤度为主监测。"
        ),
    }


def determine_crowding_level(indicators: Dict[str, Any]) -> Tuple[str, List[str]]:
    signals = []
    score = 0

    pct = indicators.get("small_cap_premium_pct")
    if pct is not None:
        if pct >= 0.90:
            signals.append(f"小盘估值溢价处于极高分位（{pct:.1%}）")
            score += 2
        elif pct >= 0.80:
            signals.append(f"小盘估值溢价偏高（{pct:.1%}）")
            score += 1

    vol_ratio = indicators.get("momentum_vol_ratio")
    if vol_ratio is not None:
        if vol_ratio >= 1.8:
            signals.append(f"风格相对波动显著放大（{vol_ratio:.2f}x）")
            score += 2
        elif vol_ratio >= 1.4:
            signals.append(f"风格相对波动上升（{vol_ratio:.2f}x）")
            score += 1

    turnover = indicators.get("mid_small_turnover_ratio")
    if turnover is not None and turnover >= 0.55:
        signals.append(f"中小盘成交占比偏高（{turnover:.1%}）")
        score += 1

    factor_corr = indicators.get("factor_corr")
    if factor_corr is not None:
        if factor_corr >= 0.6:
            signals.append(f"风格因子相关性偏高（{factor_corr:.2f}），同质化风险上升")
            score += 1
        elif factor_corr >= 0.4:
            signals.append(f"风格因子相关性中等（{factor_corr:.2f}）")

    if score >= 4:
        level = "高"
    elif score >= 2:
        level = "中"
    else:
        level = "低"

    if not signals:
        signals.append("暂无明显拥挤信号")

    return level, signals


def collect_all_indicators() -> Dict[str, Any]:
    print("正在计算小盘估值溢价...")
    premium = calc_small_cap_premium()

    print("正在计算成交结构...")
    turnover = calc_turnover_structure()

    print("正在计算动量/风格代理指标...")
    momentum = calc_momentum_proxy()

    print("正在计算风格因子相关性...")
    factor_corr = calc_style_factor_correlation(window=40)

    print("指增超额状态检查...")
    enhance = calc_index_enhance_proxy()

    indicators = {
        "date": get_today_str(),
        "csi1000_pe": premium.get("csi1000_pe"),
        "csi300_pe": premium.get("csi300_pe"),
        "small_cap_premium": premium.get("premium"),
        "small_cap_premium_pct": premium.get("premium_percentile"),
        "mid_small_turnover_ratio": turnover.get("approx_ratio"),
        "momentum_vol_ratio": momentum.get("rel_vol_ratio"),
        "rel_strength_20d": momentum.get("rel_strength_20d"),
        "factor_corr": factor_corr.get("factor_corr"),
        "corr_size_mom": factor_corr.get("corr_size_mom"),
        "avg_excess_return_1m": enhance.get("avg_excess_1m"),
        "data_notes": {
            "premium": premium.get("note"),
            "turnover": turnover.get("note"),
            "momentum": momentum.get("note"),
            "factor_corr": factor_corr.get("note"),
            "enhance": enhance.get("note"),
        },
    }

    level, signals = determine_crowding_level(indicators)
    indicators["crowding_level"] = level
    indicators["signals"] = signals
    return indicators


def fmt(val, pct=False, digits=2) -> str:
    if val is None:
        return "N/A"
    if pct:
        return f"{val:.1%}"
    return f"{val:.{digits}f}"


def render_report(ind: Dict[str, Any]) -> str:
    date = ind["date"]
    level = ind.get("crowding_level", "未知")
    emoji = {"低": "🟢", "中": "🟡", "高": "🔴"}.get(level, "⚪")

    signals_text = "\n".join(f"- {s}" for s in ind.get("signals", []))
    notes = ind.get("data_notes", {})
    note_lines = [f"- **{k}**: {v}" for k, v in notes.items() if v]

    report = f"""# 量化拥挤度日报 - {date}

**更新日期**：{date}  
**整体拥挤等级**：{emoji} **{level}**

---

## 1. 核心指标一览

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
| 指增近1月平均超额 | {fmt(ind.get('avg_excess_return_1m'))} | 见下方说明 |

---

## 2. 触发信号

{signals_text}

---

## 3. 简要解读

- **估值拥挤**：小盘相对大盘估值溢价分位越高，中低频量化在小盘上的拥挤风险越大。
- **波动拥挤**：风格相对波动率倍数升高，通常意味着资金在风格上的分歧/调仓加剧。
- **因子同质化**：风格因子相关性升高，说明不同风格收益联动增强，策略多样性下降。
- **指增超额**：目前免费数据源难以稳定获取全市场平均超额，建议结合付费数据或自建基金池。

---

## 4. 数据说明

{chr(10).join(note_lines) if note_lines else "- 无额外说明"}

> 本报告由脚本自动生成。风格因子为指数代理，真实横截面因子与完整指增超额需更完整数据源。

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
    print(f"因子相关性: {indicators.get('factor_corr')}")


if __name__ == "__main__":
    main()
