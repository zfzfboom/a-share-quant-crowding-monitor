# A-Share Quant Crowding Monitor

中低频多因子 + AI增强策略拥挤度每日监测

**仓库**：[https://github.com/zfzfboom/a-share-quant-crowding-monitor](https://github.com/zfzfboom/a-share-quant-crowding-monitor)

## 指标实现状态

| 指标 | 状态 | 说明 |
|------|------|------|
| 小盘相对估值溢价及分位数 | ✅ | 中证1000 PE / 沪深300 PE |
| 风格相对波动率倍数 | ✅ | 动量拥挤代理 |
| 中小盘成交占比（近似） | ✅ | 指数成交额近似 |
| 近20日相对强度 | ✅ | 风格强弱 |
| **风格因子相关性** | ✅ | Size / Mom / Value 代理，近40日平均相关 |
| 指增近1月平均超额 | ⚠️ | 免费数据源限制，已预留接口与说明 |

## 快速开始

```bash
pip install akshare pandas numpy
python scripts/generate_daily_report.py
```

GitHub Actions 每个交易日北京时间 18:30 自动运行。

## 关于「指增超额」与「真实因子」

- **风格因子相关性**已用指数代理实现，可日常使用。
- **完整横截面因子**（动量、市值、换手等真实因子收益）需要全市场个股数据，适合本地或付费环境扩展。
- **指增平均超额**目前缺少稳定免费日更源，建议后续接入付费数据或自建基金池。

详见 `docs/indicator_definitions.md`。

---

*仅供研究参考，不构成投资建议。*
