#!/usr/bin/env python3
"""
每日量化拥挤度报告生成脚本
用于 GitHub Actions 自动运行
"""

import os
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
import numpy as np

# 尝试导入 akshare（如果环境有的话）
try:
    import akshare as ak
    HAS_AKSHARE = True
except ImportError:
    HAS_AKSHARE = False
    print("Warning: akshare not installed, using placeholder data")


def get_today_str() -> str:
    """获取今天的日期字符串（北京时间）"""
    return datetime.now().strftime("%Y-%m-%d")


def fetch_basic_market_data():
    """
    获取基础市场数据（示例）
    实际使用时可以扩展更多指标
    """
    data = {}
    
    if not HAS_AKSHARE:
        # 占位数据
        data["note"] = "akshare 未安装，使用占位数据"
        data["csi1000_pe"] = None
        data["csi300_pe"] = None
        data["turnover_ratio"] = None
        return data
    
    try:
        # 示例：获取指数估值（实际接口可能需要调整）
        # 这里只做框架演示
        data["note"] = "数据获取成功（示例）"
        data["csi1000_pe"] = None  # 需要实际接口
        data["csi300_pe"] = None
        data["turnover_ratio"] = None
    except Exception as e:
        data["note"] = f"数据获取失败: {str(e)}"
        data["csi1000_pe"] = None
        data["csi300_pe"] = None
        data["turnover_ratio"] = None
    
    return data


def calculate_indicators(market_data: dict) -> dict:
    """
    计算拥挤度指标
    目前为框架，后续可逐步完善真实计算逻辑
    """
    indicators = {
        "date": get_today_str(),
        "momentum_vol_ratio": None,          # 动量波动率 / 历史均值
        "small_cap_premium_pct": None,       # 小盘估值溢价分位数
        "mid_small_turnover_ratio": None,    # 中小盘成交占比
        "avg_excess_return_1m": None,        # 指增近1月平均超额
        "factor_corr": None,                 # 因子平均相关性
        "crowding_level": "未知",
        "signals": [],
        "note": market_data.get("note", ""),
    }
    
    # TODO: 在这里填充真实计算逻辑
    # 目前先返回框架结果
    
    return indicators


def render_report(indicators: dict) -> str:
    """根据指标生成 Markdown 报告"""
    date = indicators["date"]
    level = indicators.get("crowding_level", "未知")
    
    level_emoji = {
        "低": "🟢",
        "中": "🟡", 
        "高": "🔴",
        "未知": "⚪"
    }.get(level, "⚪")
    
    signals = indicators.get("signals", [])
    signals_text = "\n".join(f"- {s}" for s in signals) if signals else "- 暂无触发信号（或数据未就绪）"
    
    report = f"""# 量化拥挤度日报 - {date}

**更新日期**：{date}  
**整体拥挤等级**：{level_emoji} {level}

---

## 1. 核心指标一览

| 指标 | 当前值 | 状态 | 信号 |
|------|--------|------|------|
| 中证1000指增平均超额（近1月） | {indicators.get('avg_excess_return_1m', '待计算')} | - | - |
| 动量因子20日波动率 vs 历史均值 | {indicators.get('momentum_vol_ratio', '待计算')} | - | - |
| 小盘相对估值溢价分位数 | {indicators.get('small_cap_premium_pct', '待计算')} | - | - |
| 中小盘成交额占比 | {indicators.get('mid_small_turnover_ratio', '待计算')} | - | - |
| 主要因子收益相关性 | {indicators.get('factor_corr', '待计算')} | - | - |

---

## 2. 触发信号

{signals_text}

---

## 3. 说明

{indicators.get('note', '')}

> 本报告由 GitHub Actions 自动生成。  
> 指标计算逻辑仍在完善中，当前为框架版本。

---

*仅供研究参考，不构成投资建议。*
"""
    return report


def main():
    print(f"[{datetime.now()}] 开始生成每日拥挤度报告...")
    
    # 1. 获取数据
    market_data = fetch_basic_market_data()
    
    # 2. 计算指标
    indicators = calculate_indicators(market_data)
    
    # 3. 生成报告
    report_content = render_report(indicators)
    
    # 4. 写入文件
    date_str = indicators["date"]
    output_dir = Path("daily")
    output_dir.mkdir(exist_ok=True)
    
    output_path = output_dir / f"{date_str}.md"
    output_path.write_text(report_content, encoding="utf-8")
    
    print(f"报告已生成: {output_path}")
    print(f"拥挤等级: {indicators.get('crowding_level')}")
    
    # 同时保存一份最新报告到根目录方便查看
    latest_path = Path("LATEST_REPORT.md")
    latest_path.write_text(report_content, encoding="utf-8")
    print(f"最新报告已同步至: {latest_path}")


if __name__ == "__main__":
    main()
