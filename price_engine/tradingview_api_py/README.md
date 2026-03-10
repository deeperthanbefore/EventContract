# TradingView Python Bridge

混合架构：Node.js 负责 TradingView 连接，Python 作为胶水层提供友好的 API。

## 架构

```
Python (胶水层)                    Node.js (TradingView 引擎)
┌─────────────────┐               ┌─────────────────┐
│  market_client  │◄─────────────►│   tv-bridge.js  │
│  - TradingView  │  subprocess   │  - TradingView  │
│    Client       │  (stdin/stdout│    Client       │
│  - Market       │   JSON 协议)  │  - QuoteSession │
│  - QuoteData    │               │  - Market       │
└─────────────────┘               └────────┬────────┘
                                           │
                                    WebSocket
                                           │
                                    ┌──────┴──────┐
                                    │ TradingView │
                                    │   Server    │
                                    └─────────────┘
```

## 文件说明

| 文件 | 说明 |
|------|------|
| **同步版** ||
| `market_client.py` | Python 胶水层（同步，基于线程） |
| `demo.py` | 完整示例（同步） |
| `simple_demo.py` | 简化示例（同步） |
| **异步版** ||
| `market_client_async.py` | Python 胶水层（异步，基于 asyncio） |
| `demo_async.py` | 基础异步示例 |
| `demo_async_advanced.py` | 高级异步示例（批量订阅、数据聚合） |
| **Node.js 层** ||
| `tv-bridge.js` | Node.js 引擎，封装 TradingView API |

## 快速开始

### 1. 确保 Node.js 依赖已安装

```bash
cd /Users/antasann/Desktop/TradingView-API
npm install
```

### 2. 运行 Demo

**同步版:**
```bash
cd python-bridge
python3 demo.py
```

**异步版:**
```bash
cd python-bridge
python3 demo_async.py
```

**高级异步版（批量订阅、价格预警）:**
```bash
python3 demo_async_advanced.py
```

## API 对比

### SimpleChart.js (Node.js)

```javascript
const client = new TradingView.Client();
const quoteSession = new client.Session.Quote();

const market = new quoteSession.Market('HSI:HSI');
market.onLoaded(() => console.log('已订阅'));
market.onData((data) => console.log(data.lp));
market.onError((err) => console.error(err));
```

### Python Bridge - 同步版

```python
from market_client import TradingViewClient

with TradingViewClient() as client:
    market = client.subscribe('HSI:HSI')
    market.on_loaded(lambda: print('已订阅'))
    market.on_data(lambda d: print(d.lp))
    market.on_error(lambda e: print(e))
```

### Python Bridge - 异步版

```python
import asyncio
from market_client_async import TradingViewClient

async def main():
    async with TradingViewClient() as client:
        market = await client.subscribe('HSI:HSI')
        market.on_loaded(lambda: print('已订阅'))
        market.on_data(lambda d: print(d.lp))
        market.on_error(lambda e: print(e))
        await asyncio.sleep(60)

asyncio.run(main())
```

### Python Bridge - 异步高级用法

```python
import asyncio
from market_client_async import TradingViewClient

async def main():
    async with TradingViewClient() as client:
        # 批量订阅
        symbols = ['HSI:HSI', 'INDEX:NKY', 'BINANCE:BTCUSDT']
        markets = await asyncio.gather(*[
            client.subscribe(s) for s in symbols
        ])
        
        # 统一回调
        async def on_data(data):
            print(f"{data.symbol}: ${data.lp}")
        
        for m in markets:
            m.on_data(on_data)
        
        await asyncio.sleep(60)

asyncio.run(main())
```

## 通信协议

Python 和 Node.js 之间使用 JSON Lines 协议（每行一个 JSON 对象）:

### Python -> Node.js (命令)

```json
{"action": "subscribe", "symbol": "HSI:HSI", "name": "恒生指数", "requestId": 1}
{"action": "unsubscribe", "symbol": "HSI:HSI", "requestId": 2}
{"action": "shutdown"}
```

### Node.js -> Python (消息)

```json
{"type": "ready", "message": "Bridge 已就绪"}
{"type": "loaded", "symbol": "HSI:HSI", "name": "恒生指数"}
{"type": "quote", "symbol": "HSI:HSI", "data": {"lp": 19500.5, ...}}
{"type": "error", "symbol": "HSI:HSI", "message": "..."}
```

## 扩展方式

如需支持更多功能（如 ChartSession、历史数据等），可按以下步骤扩展:

1. **Node.js 层**: 在 `tv-bridge.js` 中添加新的处理逻辑
2. **Python 层**: 在 `market_client.py` 中添加对应的 API
3. **通信协议**: 定义新的 action 和 message type
