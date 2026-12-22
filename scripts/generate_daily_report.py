#!/usr/bin/env python3
"""每日量化拥挤度 + 趋势启动监测报告生成入口"""

from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Tuple
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from indicators import (
    HAS_AKSHARE,
    calc_small_cap_premium,
    calc_turnover_structure,
    calc_momentum_proxy,
    calc_style_factor_correlation,
    calc_market_volume_trend,
    calc_market_breadth,
    calc_limit_up_sentiment,
    calc_volatility_regime,
    fetch_industry_boards,
    determine_crowding_level,
    build_trend_score,
    get_today_str,
    fmt,
    fmt_vol,
)


def collect_all_indicators() -> Dict[str, Any]:
    print("1/8 小盘估值溢价...")
    premium = calc_small_cap_premium()
    print("2/8 成交结构...")
    turnover = calc_turnover_structure()
    print("3/8 动量/风格...")
    momentum = calc_momentum_proxy()
    print("4/8 因子相关性...")
    factor_corr = calc_style_factor_correlation()
    print("5/8 大盘量能与量价同步...")
    vol_trend = calc_market_volume_trend()
    print("6/8 市场广度...")
    breadth = calc_market_breadth()
    print("7/8 连板与情绪...")
    sentiment = calc_limit_up_sentiment()
    print("8/8 波动率regime + 板块...")
    vol_reg = calc_volatility_regime()
    industry = fetch_industry_boards(6)

    ind = {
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
        "mkt_vol": vol_trend.get("latest_vol"),
        "mkt_vol_ma20": vol_trend.get("vol_ma20"),
        "mkt_vol_ratio": vol_trend.get("vol_ratio_ma20"),
        "mkt_vol_pct": vol_trend.get("vol_pct_1y"),
        "mkt_vol_chg_1d": vol_trend.get("vol_chg_1d"),
        "index_ret_5d": vol_trend.get("index_ret_5d"),
        "index_ret_20d": vol_trend.get("index_ret_20d"),
        "price_vol_sync": vol_trend.get("price_vol_sync"),
        "trend_phase": vol_trend.get("phase"),
        "trend_phase_emoji": vol_trend.get("phase_emoji"),
        "trend_signals": vol_trend.get("signals", []),
        "up_count": breadth.get("up"),
        "down_count": breadth.get("down"),
        "breadth_ratio": breadth.get("breadth_ratio"),
        "limit_up_count": breadth.get("limit_up") or sentiment.get("limit_up_count"),
        "real_limit_up": breadth.get("real_limit_up"),
        "limit_down_count": breadth.get("limit_down"),
        "activity_rate": breadth.get("activity"),
        "max_lianban": sentiment.get("max_lianban"),
        "lianban_ge2": sentiment.get("lianban_ge2"),
        "top_lianban": sentiment.get("top_lianban", []),
        "prev_zt_count": sentiment.get("prev_zt_count"),
        "prev_zt_avg_ret": sentiment.get("prev_zt_avg_ret"),
        "emotion": sentiment.get("emotion"),
        "vol_20d": vol_reg.get("vol_20d"),
        "vol_60d": vol_reg.get("vol_60d"),
        "vol_ratio_reg": vol_reg.get("vol_ratio"),
        "vol_regime": vol_reg.get("regime"),
        "industry_boards": industry.get("boards", []),
        "data_notes": {
            "premium": premium.get("note"),
            "turnover": turnover.get("note"),
            "momentum": momentum.get("note"),
            "factor_corr": factor_corr.get("note"),
            "vol_trend": vol_trend.get("note"),
            "breadth": breadth.get("note"),
            "sentiment": sentiment.get("note"),
            "vol_regime": vol_reg.get("note"),
            "industry": industry.get("note"),
        },
    }
    level, signals = determine_crowding_level(ind)
    ind["crowding_level"] = level
    ind["signals"] = signals
    tscore, treasons, tbias = build_trend_score(ind)
    ind["trend_score"] = tscore
    ind["trend_reasons"] = treasons
    ind["trend_bias"] = tbias
    return ind


def render_report(ind: Dict[str, Any]) -> str:
    date = ind["date"]
    level = ind.get("crowding_level", "未知")
    emoji = {"低": "🟢", "中": "🟡", "高": "🔴"}.get(level, "⚪")
    phase = ind.get("trend_phase", "未知")
    phase_emoji = ind.get("trend_phase_emoji", "⚪")
    tscore = ind.get("trend_score", 0)
    tbias = ind.get("trend_bias", "")

    lines = []
    lines.append(f"# 量化拥挤度与趋势监测日报 - {date}")
    lines.append("")
    lines.append(f"**更新日期**：{date}  ")
    lines.append(f"**整体拥挤等级**：{emoji} **{level}**  ")
    lines.append(f"**趋势阶段**：{phase_emoji} **{phase}**  ")
    lines.append(f"**趋势综合评分**：**{tscore}/10** → {tbias}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 1. 趋势启动综合判断")
    lines.append("")
    lines.append("| 维度 | 当前状态 | 说明 |")
    lines.append("|------|----------|------|")
    lines.append(f"| 量能阶段 | {phase_emoji} {phase} | 量比 {fmt(ind.get('mkt_vol_ratio'))}x / 分位 {fmt(ind.get('mkt_vol_pct'), pct=True)} |")
    lines.append(f"| 量价关系 | {ind.get('price_vol_sync') or 'N/A'} | 近5日价量配合 |")
    lines.append(f"| 市场广度 | 上涨占比 {fmt(ind.get('breadth_ratio'), pct=True)} | 涨停 {ind.get('limit_up_count')} / 跌停 {ind.get('limit_down_count')} |")
    lines.append(f"| 连板情绪 | {ind.get('emotion')} | 最高板 {ind.get('max_lianban')} / ≥2板 {ind.get('lianban_ge2')} |")
    lines.append(f"| 昨日涨停表现 | {fmt(ind.get('prev_zt_avg_ret'), pct=True)} | 赚钱效应 |")
    lines.append(f"| 波动率regime | {ind.get('vol_regime')} | 20d/60d = {fmt(ind.get('vol_ratio_reg'))} |")
    lines.append(f"| 风格拥挤 | {emoji} {level} | 见第3节 |")
    lines.append("")
    lines.append("**评分依据**：")
    for r in ind.get("trend_reasons", []):
        lines.append(f"- {r}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 2. 大盘量能与广度")
    lines.append("")
    lines.append("| 指标 | 当前值 |")
    lines.append("|------|--------|")
    lines.append(f"| 两市成交量 | {fmt_vol(ind.get('mkt_vol'))} |")
    lines.append(f"| 量比 (vs MA20) | {fmt(ind.get('mkt_vol_ratio'))}x |")
    lines.append(f"| 成交量1年分位 | {fmt(ind.get('mkt_vol_pct'), pct=True)} |")
    lines.append(f"| 上证近5日 / 近20日 | {fmt(ind.get('index_ret_5d'), pct=True)} / {fmt(ind.get('index_ret_20d'), pct=True)} |")
    lines.append(f"| 上涨 / 下跌家数 | {ind.get('up_count')} / {ind.get('down_count')} |")
    lines.append(f"| 上涨家数占比 | {fmt(ind.get('breadth_ratio'), pct=True)} |")
    lines.append(f"| 涨停 / 真实涨停 / 跌停 | {ind.get('limit_up_count')} / {ind.get('real_limit_up')} / {ind.get('limit_down_count')} |")
    lines.append(f"| 活跃度 | {fmt(ind.get('activity_rate'), pct=True)} |")
    lines.append("")
    for s in ind.get("trend_signals", []):
        lines.append(f"- {s}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 3. 风格拥挤指标")
    lines.append("")
    lines.append("| 指标 | 当前值 |")
    lines.append("|------|--------|")
    lines.append(f"| 中证1000 PE / 沪深300 PE | {fmt(ind.get('csi1000_pe'))} / {fmt(ind.get('csi300_pe'))} |")
    lines.append(f"| 小盘相对估值溢价 / 分位 | {fmt(ind.get('small_cap_premium'))} / {fmt(ind.get('small_cap_premium_pct'), pct=True)} |")
    lines.append(f"| 中小盘成交占比 | {fmt(ind.get('mid_small_turnover_ratio'), pct=True)} |")
    lines.append(f"| 风格波动倍数 | {fmt(ind.get('momentum_vol_ratio'))} |")
    lines.append(f"| 风格因子相关性 | {fmt(ind.get('factor_corr'), digits=3)} |")
    lines.append("")
    lines.append("**拥挤信号**：")
    for s in ind.get("signals", []):
        lines.append(f"- {s}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 4. 连板高度与情绪")
    lines.append("")
    lines.append(f"- 最高连板：**{ind.get('max_lianban')}** 板")
    lines.append(f"- ≥2板家数：{ind.get('lianban_ge2')}")
    lines.append(f"- 情绪定性：**{ind.get('emotion')}**")
    lines.append(f"- 昨日涨停今日平均涨幅：{fmt(ind.get('prev_zt_avg_ret'), pct=True)}（样本 {ind.get('prev_zt_count')}）")
    lines.append("")
    if ind.get("top_lianban"):
        lines.append("| 股票 | 连板数 | 行业 |")
        lines.append("|------|--------|------|")
        for t in ind["top_lianban"][:6]:
            lines.append(f"| {t['name']} | {t['lianban']} | {t['industry']} |")
        lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 5. 波动率 Regime")
    lines.append("")
    lines.append(f"- 近20日年化波动：{fmt(ind.get('vol_20d'), digits=3)}")
    lines.append(f"- 近60日年化波动：{fmt(ind.get('vol_60d'), digits=3)}")
    lines.append(f"- 比值：{fmt(ind.get('vol_ratio_reg'))} → **{ind.get('vol_regime')}**")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 6. 行业板块龙头（Top）")
    lines.append("")
    boards = ind.get("industry_boards", [])
    if boards:
        lines.append("| 板块 | 涨跌幅 | 领涨股 | 领涨涨幅 |")
        lines.append("|------|--------|--------|----------|")
        for b in boards:
            lines.append(f"| {b.get('name','')} | {fmt(b.get('chg'))}% | {b.get('leader','')} | {fmt(b.get('leader_chg'))}% |")
    else:
        lines.append("暂无数据（接口限流时常见）")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 7. 数据说明")
    lines.append("")
    for k, v in ind.get("data_notes", {}).items():
        if v:
            lines.append(f"- **{k}**: {v}")
    lines.append("")
    lines.append("> 趋势综合评分仅供研究参考，不构成投资建议。胜率提升来自多维度共振，而非单一指标。")
    lines.append("")
    return "\n".join(lines)


def main():
    print(f"[{datetime.now()}] 开始生成增强版日报...")
    ind = collect_all_indicators()
    report = render_report(ind)
    Path("daily").mkdir(exist_ok=True)
    date_str = ind["date"]
    Path(f"daily/{date_str}.md").write_text(report, encoding="utf-8")
    Path("LATEST_REPORT.md").write_text(report, encoding="utf-8")
    print(f"报告已生成: daily/{date_str}.md")
    print(f"拥挤: {ind.get('crowding_level')} | 趋势阶段: {ind.get('trend_phase')} | 评分: {ind.get('trend_score')}/10")
    print(f"广度: {ind.get('breadth_ratio')} | 涨停: {ind.get('limit_up_count')} | 最高板: {ind.get('max_lianban')}")
    print(f"量价: {ind.get('price_vol_sync')} | 波动regime: {ind.get('vol_regime')} | 情绪: {ind.get('emotion')}")


if __name__ == "__main__":
    main()
