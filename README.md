# A-Share Quant Crowding Monitor

中低频多因子 + AI增强策略拥挤度每日监测

本仓库用于跟踪中国A股市场中低频量化（多因子 + AI增强）策略的拥挤度变化，帮助观察潜在的风格切换与因子坍塌风险。

**仓库地址**：[https://github.com/zfzfboom/a-share-quant-crowding-monitor](https://github.com/zfzfboom/a-share-quant-crowding-monitor)

## 当前已实现的核心指标

| 指标 | 状态 | 说明 |
|------|------|------|
| 小盘相对估值溢价及分位数 | ✅ 已实现 | 中证1000 PE / 沪深300 PE |
| 风格相对波动率倍数 | ✅ 已实现 | 代理动量拥挤 |
| 中小盘成交占比（近似） | ✅ 已实现 | 用指数成交额近似 |
| 近20日相对强度 | ✅ 已实现 | 风格强弱辅助 |
| 指增超额同步性 | ⏳ 待完善 | 需要产品净值数据 |
| 多因子收益相关性 | ⏳ 待完善 | 需要因子收益序列 |

## 目录结构

```
├── .github/workflows/
│   └── daily_report.yml          # 每个交易日 18:30 自动运行
├── daily/                        # 每日报告
│   ├── _template.md
│   └── YYYY-MM-DD.md
├── scripts/
│   ├── generate_daily_report.py  # 主脚本（含真实计算逻辑）
│   └── indicators.py             # 通用计算函数
├── docs/
│   └── indicator_definitions.md  # 指标定义与阈值
├── LATEST_REPORT.md              # 最新一期报告
└── README.md
```

## 自动化

- **定时**：每个交易日北京时间 18:30（cron: `30 10 * * 1-5`）
- **手动**：GitHub Actions 页面点击 `Run workflow`

## 本地运行

```bash
pip install akshare pandas numpy
python scripts/generate_daily_report.py
```

## 信号解读

- 🟢 **低拥挤**：指标处于历史中低分位
- 🟡 **中度拥挤**：部分指标偏高，需警惕风格切换
- 🔴 **高度拥挤**：多个指标同时发出警告，因子坍塌风险上升

---

*数据仅供研究参考，不构成投资建议。*
