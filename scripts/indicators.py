"""
A-share Quant Crowding Indicators
中低频多因子 + AI增强策略拥挤度指标计算示例

注意：本脚本为示例框架，实际使用时需要接入真实数据源
（如akshare、tushare、baostock、本地数据库或券商接口）
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Optional, List


def calc_momentum_volatility(
    high_mom_returns: pd.Series,
    low_mom_returns: pd.Series,
    window: int = 20,
    annualize: bool = True
) -> pd.Series:
    """计算动量因子多空收益的滚动波动率"""
    long_short = high_mom_returns - low_mom_returns
    vol = long_short.rolling(window).std()
    if annualize:
        vol = vol * np.sqrt(252)
    return vol


def calc_valuation_premium(
    small_pe: pd.Series,
    large_pe: pd.Series
) -> pd.Series:
    """计算小盘相对大盘的估值溢价"""
    return small_pe / large_pe


def calc_percentile(series: pd.Series, lookback: int = 252 * 3) -> pd.Series:
    """计算滚动历史分位数"""
    def _pct(x):
        if len(x) < 20:
            return np.nan
        return (x[-1] > x[:-1]).mean()
    return series.rolling(lookback).apply(_pct, raw=True)


def calc_factor_correlation(
    factor_returns: pd.DataFrame,
    window: int = 40
) -> pd.Series:
    """计算多因子收益的平均两两相关性"""
    def _avg_corr(window_df: pd.DataFrame) -> float:
        corr = window_df.corr()
        mask = np.triu(np.ones(corr.shape), k=1).astype(bool)
        vals = corr.where(mask).stack()
        return vals.mean() if len(vals) > 0 else np.nan
    
    result = []
    for i in range(len(factor_returns)):
        if i < window:
            result.append(np.nan)
        else:
            window_data = factor_returns.iloc[i-window+1:i+1]
            result.append(_avg_corr(window_data))
    return pd.Series(result, index=factor_returns.index)


def generate_daily_summary(
    date: str,
    indicators: Dict[str, float],
    thresholds: Optional[Dict] = None
) -> str:
    """生成简易日报文本"""
    if thresholds is None:
        thresholds = {
            "momentum_vol_ratio": 1.8,
            "small_cap_premium_pct": 0.85,
            "mid_small_turnover_ratio": 0.45,
        }
    
    signals = []
    level = "低"
    
    if indicators.get("momentum_vol_ratio") is not None and indicators["momentum_vol_ratio"] > thresholds["momentum_vol_ratio"]:
        signals.append("动量波动率偏高")
    if indicators.get("small_cap_premium_pct") is not None and indicators["small_cap_premium_pct"] > thresholds["small_cap_premium_pct"]:
        signals.append("小盘估值溢价处于高位")
    if indicators.get("mid_small_turnover_ratio") is not None and indicators["mid_small_turnover_ratio"] > thresholds["mid_small_turnover_ratio"]:
        signals.append("中小盘成交占比偏高")
    
    if len(signals) >= 3:
        level = "高"
    elif len(signals) >= 1:
        level = "中"
    
    summary = f"""# 量化拥挤度日报 - {date}

**整体拥挤等级**：{level}

### 触发信号
{chr(10).join('- ' + s for s in signals) if signals else '- 暂无明显拥挤信号'}

### 指标快照
"""
    for k, v in indicators.items():
        if isinstance(v, (int, float)):
            summary += f"- {k}: {v:.4f}\n"
        else:
            summary += f"- {k}: {v}\n"
    
    return summary


if __name__ == "__main__":
    print("A-share Quant Crowding Indicators Framework")
    print("请接入真实数据源后使用")
