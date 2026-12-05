# Watchlist Observer

开源自选股观察骨架：本地 fixtures 驱动「资讯汇总 / 动态跟踪」两栏 + 技术面转折（MA / MACD / ZigZag）与网页下钻。

> **免责声明**：仅供研究与信息整理，不构成任何投资建议。

## 与私有产品的边界

| | Watchlist Observer（本仓） | 投资伙伴等私有集成 |
|---|---|---|
| 数据源 | 文件 / fixtures（默认可离线跑） | 私有情报源适配器 |
| 密钥 | **公开树不含** API Key / MCP 客户端 | 环境变量 / `.secrets/`（gitignore） |
| 目标 | 架构示范 + 技术面 / UI | 生产简报与真实资讯 |

私有远程源请放在仓外，或未跟踪的 `reporting/sources/_private/`（已 gitignore）。**不要**把密钥或 MCP 客户端写回本公开仓。

## 功能

1. **资讯汇总 / 动态跟踪**（本地 JSON fixtures）
2. **技术面转折提醒**（CSV OHLCV → MA / MACD / ZigZag）
3. **网页**：两栏 feed 下钻 + K 线 / MACD 图

默认演示标的：**联想集团**（`00992.HK` / `hk00992`）。

## 快速开始

```bash
cd watchlist-observer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 无需 .env：默认读 fixtures/
python3 pipeline.py local

# 可选：跑完起网页
python3 pipeline.py local --web
```

浏览器打开：http://127.0.0.1:8765

## 包结构

```
pipeline.py                 # CLI 入口 → reporting.pipeline
reporting/
  models.py                 # Stock / FeedItem / Bar / Alert
  pipeline.py               # local：行情 → 指标 → feed → cache
  indicators.py             # MA / MACD / ZigZag
  brief.py                  # 文本/JSON 简报
  webapp.py                 # FastAPI 薄层
  sources/
    base.py                 # QuoteSource / FeedSource 协议
    file_quotes.py          # CSV/JSON OHLCV
    file_feeds.py           # digest/tracking JSON
  storage/sqlite.py
  cache.py
fixtures/                   # 联想样例（合成/脱敏）
web/                        # 静态页
tests/                      # 无网络
```

## API（节选）

| Method | Path | 说明 |
|--------|------|------|
| GET | `/api/v1/health` | 健康检查（本地源） |
| GET | `/api/v1/watchlist` | 自选股 |
| GET | `/api/v1/fundamentals/{symbol}/feed` | 资讯时间线 |
| GET | `/api/v1/fundamentals/feed/{id}` | 单条下钻 |
| POST | `/api/v1/fundamentals/{symbol}/sync` | 重载 fixtures |
| GET | `/api/v1/technical/{symbol}` | 技术面状态 |
| POST | `/api/v1/technical/{symbol}/scan` | 重算技术面 |
| GET | `/api/v1/alerts` | 转折提醒 |

## 致谢

技术面算法思路参考（仅算法）：

- [jangviktor-web/a-stock-data-quant](https://github.com/jangviktor-web/a-stock-data-quant)（ZigZag / MA·MACD）
- [arbeldolevvv/ma-monitor](https://github.com/arbeldolevvv/ma-monitor)、[eli-alvarado/us-watchlist-alerts](https://github.com/eli-alvarado/us-watchlist-alerts)（告警冷却）

## License

[MIT](LICENSE)
