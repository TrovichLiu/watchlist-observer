# Watchlist Observer

自选股信息观察：把进门投研 MCP 的基本面动态同步到本地网页，并基于进门 K 线做趋势转折提醒。

> **免责声明**：仅供研究与信息整理，不构成任何投资建议。

## 功能

1. **基本面同步**（进门 MCP）
   - 财务快照、估值/行情摘要
   - 资讯汇总（`research_query` / `dailyReport`）
   - 动态跟踪（`searchComeinResource`）
   - REST + SSE 推送到网页
2. **技术面转折提醒**
   - **行情数据仅来自进门** `get_stock_kline`（不使用第三方行情源）
   - 本地计算 MA 交叉、MACD 交叉、ZigZag 峰谷
   - 提醒展示在网页；手机 message 推送预留接口，本期不做

默认种子自选股：**联想集团**（`hk00992`）。

## 快速开始

```bash
cd watchlist-observer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# 编辑 .env，填入 COMEIN_MCP_KEY（进门 PC 企业版 → 用户密钥）

PYTHONPATH=src python -m watchlist_observer.main
```

浏览器打开：http://127.0.0.1:8765

## API（节选）

| Method | Path | 说明 |
|--------|------|------|
| GET | `/api/v1/health` | 健康检查 / ComeIn 连通性 |
| GET/POST/DELETE | `/api/v1/watchlist` | 自选股 |
| GET | `/api/v1/fundamentals/{symbol}` | 最新基本面快照 |
| GET | `/api/v1/fundamentals/{symbol}/feed` | 资讯时间线 |
| POST | `/api/v1/fundamentals/{symbol}/sync` | 手动同步 |
| GET | `/api/v1/fundamentals/stream` | SSE |
| GET | `/api/v1/technical/{symbol}` | 技术面状态 |
| POST | `/api/v1/technical/{symbol}/scan` | 手动扫描 |
| GET | `/api/v1/alerts` | 转折提醒 |
| GET | `/api/v1/alerts/stream` | SSE |

## 环境变量

见 [`.env.example`](.env.example)。**切勿**把真实 `COMEIN_MCP_KEY` 提交到 Git。

## 致谢

- 进门投研 MCP：数据与工具
- 技术面算法思路参考（仅算法，行情不用其数据源）：
  - [jangviktor-web/a-stock-data-quant](https://github.com/jangviktor-web/a-stock-data-quant)（ZigZag / MA·MACD）
  - [arbeldolevvv/ma-monitor](https://github.com/arbeldolevvv/ma-monitor)、[eli-alvarado/us-watchlist-alerts](https://github.com/eli-alvarado/us-watchlist-alerts)（告警冷却）

## License

[MIT](LICENSE)
