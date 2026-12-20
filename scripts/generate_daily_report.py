#!/usr/bin/env python3
"""
每日量化拥挤度报告生成脚本
支持 GitHub Actions 自动运行 + 本地手动运行
"""

import os
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, Optional, List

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
    """获取指数市盈率历史（乐咕乐股）"""
    if not HAS_AKSHARE:
        return None
    try:
        df = ak.stock_index_pe_lg(symbol=symbol)
        if df is None or df.empty:
            return None
        df = df.copy()
        # 统一列名
        if "日期" in df.columns:
            df["date"] = pd.to_datetime(df["日期"])
        elif "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"])
        else:
            return None
        df = df.sort_values("date")
        return df
    except Exception as e:
        print(f"获取 {symbol} PE 失败: {e}")
        return None


def fetch_index_daily(symbol: str, start_date: str = "20200101") -> Optional[pd.DataFrame]:
    """获取指数日线行情"""
    if not HAS_AKSHARE:
        return None
    try:
        # 新浪接口常见代码：sh000300, sh000905, sh000852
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
        df = df.sort_values("date")
        return df
    except Exception as e:
        print(f"获取 {symbol} 日线失败: {e}")
        return None


def calc_percentile(series: pd.Series, lookback: int = 750) -> Optional[float]:
    """计算最新值在过去 lookback 个交易日的分位数"""
    if series is None or len(series) < 30:
        return None
    s = series.dropna().tail(lookback)
    if len(s) < 30:
        return None
    latest = s.iloc[-1]
    return float((s <= latest).mean())


def calc_small_cap_premium() -> Dict[str, Any]:
    """计算小盘相对大盘的估值溢价及分位数"""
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

        # 优先使用滚动市盈率（TTM），其次静态
        pe_col_candidates = ["滚动市盈率", "静态市盈率", "等权滚动市盈率", "middlePETTM", "averagePETTM"]
        pe_col_1000 = next((c for c in pe_col_candidates if c in pe_1000.columns), None)
        pe_col_300 = next((c for c in pe_col_candidates if c in pe_300.columns), None)

        if pe_col_1000 is None or pe_col_300 is None:
            result["note"] = f"未找到PE列，可用列: {list(pe_1000.columns)}"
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
    """估算中小盘成交额占比（用指数成交额近似）"""
    result = {
        "csi1000_amount": None,
        "csi300_amount": None,
        "approx_ratio": None,
        "note": "",
    }
    try:
        # 尝试获取最近日线
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")

        if d1000 is None or d300 is None:
            result["note"] = "日线数据获取失败"
            return result

        # 成交额字段可能是 amount 或 成交额
        amount_col = None
        for col in ["amount", "成交额", "volume"]:
            if col in d1000.columns:
                amount_col = col
                break

        if amount_col is None:
            result["note"] = f"未找到成交额列: {list(d1000.columns)}"
            return result

        latest_1000 = d1000.iloc[-1]
        latest_300 = d300.iloc[-1]

        amt_1000 = safe_float(latest_1000[amount_col])
        amt_300 = safe_float(latest_300[amount_col])

        result["csi1000_amount"] = amt_1000
        result["csi300_amount"] = amt_300

        if amt_1000 and amt_300 and (amt_1000 + amt_300) > 0:
            # 粗略代理：中证1000 / (中证1000 + 沪深300)
            result["approx_ratio"] = amt_1000 / (amt_1000 + amt_300)
        result["note"] = "ok (approximate)"
    except Exception as e:
        result["note"] = str(e)
    return result


def calc_momentum_proxy() -> Dict[str, Any]:
    """
    动量拥挤度代理：中证1000 相对沪深300 的近期强度与波动
    （真实动量因子需要全市场横截面，这里用风格相对表现做代理）
    """
    result = {
        "rel_strength_20d": None,
        "rel_vol_ratio": None,
        "note": "",
    }
    try:
        d1000 = fetch_index_daily("中证1000")
        d300 = fetch_index_daily("沪深300")

        if d1000 is None or d300 is None or len(d1000) < 60 or len(d300) < 60:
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

        # 近20日相对强度
        rel_20 = df["rel_ret"].tail(20).sum()
        result["rel_strength_20d"] = safe_float(rel_20)

        # 相对收益波动率 vs 过去一年
        vol_20 = df["rel_ret"].tail(20).std() * np.sqrt(252)
        vol_long = df["rel_ret"].tail(252).std() * np.sqrt(252)
        if vol_long and vol_long > 0:
            result["rel_vol_ratio"] = safe_float(vol_20 / vol_long)

        result["note"] = "ok (style proxy)"
    except Exception as e:
        result["note"] = str(e)
    return result


def determine_crowding_level(indicators: Dict[str, Any]) -> tuple[str, List[str]]:
    """根据指标判断拥挤等级并生成信号列表"""
    signals = []
    score = 0

    # 小盘估值溢价分位数
    pct = indicators.get("small_cap_premium_pct")
    if pct is not None:
        if pct >= 0.90:
            signals.append(f"小盘估值溢价处于极高分位（{pct:.1%}）")
            score += 2
        elif pct >= 0.80:
            signals.append(f"小盘估值溢价偏高（{pct:.1%}）")
            score += 1

    # 相对波动率
    vol_ratio = indicators.get("momentum_vol_ratio")
    if vol_ratio is not None:
        if vol_ratio >= 1.8:
            signals.append(f"风格相对波动显著放大（{vol_ratio:.2f}x）")
            score += 2
        elif vol_ratio >= 1.4:
            signals.append(f"风格相对波动上升（{vol_ratio:.2f}x）")
            score += 1

    # 成交结构
    turnover = indicators.get("mid_small_turnover_ratio")
    if turnover is not None:
        if turnover >= 0.55:
            signals.append(f"中小盘成交占比偏高（{turnover:.1%}）")
            score += 1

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
    """汇总所有可计算的指标"""
    print("正在计算小盘估值溢价...")
    premium = calc_small_cap_premium()

    print("正在计算成交结构...")
    turnover = calc_turnover_structure()

    print("正在计算动量/风格代理指标...")
    momentum = calc_momentum_proxy()

    indicators = {
        "date": get_today_str(),
        "csi1000_pe": premium.get("csi1000_pe"),
        "csi300_pe": premium.get("csi300_pe"),
        "small_cap_premium": premium.get("premium"),
        "small_cap_premium_pct": premium.get("premium_percentile"),
        "mid_small_turnover_ratio": turnover.get("approx_ratio"),
        "momentum_vol_ratio": momentum.get("rel_vol_ratio"),
        "rel_strength_20d": momentum.get("rel_strength_20d"),
        "avg_excess_return_1m": None,  # 需要指增产品数据，暂留空
        "factor_corr": None,           # 需要多因子收益，暂留空
        "data_notes": {
            "premium": premium.get("note"),
            "turnover": turnover.get("note"),
            "momentum": momentum.get("note"),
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
    note_lines = [f"- {k}: {v}" for k, v in notes.items() if v]

    report = f"""# 量化拥挤度日报 - {date}

**更新日期**：{date}  
**整体拥挤等级**：{emoji} **{level}**

---

## 1. 核心指标一览

| 指标 | 当前值 | 说明 |
|------|--------|------|
| 中证1000 PE | {fmt(ind.get('csi1000_pe'))} | 滚动/静态市盈率 |
| 沪深300 PE | {fmt(ind.get('csi300_pe'))} | 滚动/静态市盈率 |
| 小盘相对估值溢价 | {fmt(ind.get('small_cap_premium'))} | 中证1000 PE / 沪深300 PE |
| 小盘溢价历史分位 | {fmt(ind.get('small_cap_premium_pct'), pct=True)} | 近3年分位数 |
| 中小盘成交占比（近似） | {fmt(ind.get('mid_small_turnover_ratio'), pct=True)} | 中证1000 / (1000+300) |
| 风格相对波动率倍数 | {fmt(ind.get('momentum_vol_ratio'))} | 近20日 vs 近1年 |
| 近20日相对强度 | {fmt(ind.get('rel_strength_20d'), digits=4)} | 中证1000 相对沪深300 |
| 指增近1月平均超额 | N/A | 需产品净值数据 |
| 主要因子收益相关性 | N/A | 需因子收益数据 |

---

## 2. 触发信号

{signals_text}

---

## 3. 简要解读

- **估值拥挤**：小盘相对大盘的估值溢价分位越高，中低频量化在小盘上的拥挤风险越大。
- **波动拥挤**：风格相对波动率倍数升高，通常意味着资金在风格上的分歧/调仓加剧。
- **成交结构**：中小盘成交占比维持高位，说明市场交易仍由中小盘主导，与量化偏好一致。

---

## 4. 数据说明

{chr(10).join(note_lines) if note_lines else "- 无额外说明"}

> 本报告由脚本自动生成。部分指标为代理变量，真实动量因子与指增超额需更完整数据源支持。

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
    output_path = output_dir / f"{date_str}.md"
    output_path.write_text(report_content, encoding="utf-8")
    print(f"报告已生成: {output_path}")

    latest_path = Path("LATEST_REPORT.md")
    latest_path.write_text(report_content, encoding="utf-8")
    print(f"最新报告已同步: {latest_path}")
    print(f"拥挤等级: {indicators.get('crowding_level')}")


if __name__ == "__main__":
    main()
