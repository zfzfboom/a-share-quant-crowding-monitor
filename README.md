# A-Share Quant Crowding Monitor

中低频多因子 + AI增强策略拥挤度每日监测

本仓库用于跟踪中国A股市场中低频量化（多因子 + AI增强）策略的拥挤度变化，帮助观察潜在的风格切换与因子坍塌风险。

**仓库地址**：[https://github.com/zfzfboom/a-share-quant-crowding-monitor](https://github.com/zfzfboom/a-share-quant-crowding-monitor)

## 核心监测指标

### 1. 指增超额同步性
- 中证500 / 中证1000指增产品平均超额收益
- 超额同步回撤比例

### 2. 动量因子拥挤度
- 动量因子近20日收益波动率 vs 历史均值
- 高动量组 vs 低动量组估值溢价

### 3. 小盘风格拥挤度
- 中证1000 / 微盘相对沪深300的估值溢价分位数
- 中小盘成交额占比

### 4. 因子收益相关性
- 主要因子（动量、小市值、反转、换手等）近期收益相关性

## 目录结构

```
├── .github/workflows/
│   └── daily_report.yml    # 每日自动生成报告的 GitHub Actions
├── daily/                  # 每日监测报告
│   ├── _template.md
│   └── YYYY-MM-DD.md
├── data/                   # 原始数据或计算结果（可选）
├── scripts/
│   ├── indicators.py       # 指标计算函数
│   └── generate_daily_report.py  # 日报生成主脚本
├── docs/
│   └── indicator_definitions.md
├── LATEST_REPORT.md        # 最新一期报告（Actions 自动更新）
└── README.md
```

## 自动化说明

已配置 GitHub Actions：

- **定时运行**：每个交易日北京时间 18:30（UTC 10:30）自动生成日报
- **手动触发**：可在 Actions 页面点击 “Run workflow” 立即运行
- 生成的报告会自动提交到 `daily/` 目录，并更新 `LATEST_REPORT.md`

> 注意：当前脚本为框架版本，指标计算逻辑需要后续接入真实数据源后完善。

## 使用方式

1. 每日报告自动生成后可在 `daily/` 目录查看
2. 最新报告也可直接查看根目录的 `LATEST_REPORT.md`
3. 指标定义见 `docs/indicator_definitions.md`
4. 计算逻辑见 `scripts/` 目录

## 信号解读参考

- **低拥挤**：指标处于历史中低分位，策略容量充裕
- **中度拥挤**：部分指标偏高，需警惕风格切换
- **高度拥挤**：3个及以上核心指标同时发出警告，因子坍塌风险上升

---

*数据仅供研究参考，不构成投资建议。*
