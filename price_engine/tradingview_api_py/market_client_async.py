#!/usr/bin/env python3
"""
TradingView Market Client - Python 异步胶水层
使用 asyncio 替代线程，提供更好的并发性能 todo 底层由于是轮询的。对于过老的数据就不要推送了。
"""
import asyncio
import logging
from typing import Callable, Dict, Optional, Any
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import msgspec

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
logger.info("TradingView Market Client JSON backend selected: msgspec")


def _json_loads(payload: str | bytes) -> Any:
    return msgspec.json.decode(payload)


def _json_dumps(payload: Any) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


@dataclass
class QuoteData:
    """行情数据结构"""
    symbol: str
    name: str
    lp: Optional[float] = None
    lp_time: Optional[int] = None
    currency_code: Optional[str] = None
    high_price: Optional[float] = None
    low_price: Optional[float] = None
    open_price: Optional[float] = None
    prev_close_price: Optional[float] = None
    volume: Optional[int] = None
    change: Optional[float] = None
    change_percent: Optional[float] = None
    bid: Optional[float] = None
    ask: Optional[float] = None
    raw: Optional[Dict] = None

    @property
    def formatted_time(self) -> str:
        if not self.lp_time:
            return 'N/A'
        dt = datetime.fromtimestamp(self.lp_time)
        return dt.strftime('%m-%d %H:%M:%S')

    @property
    def change_text(self) -> str:
        if self.lp is None or self.prev_close_price is None:
            return 'N/A'
        change = self.lp - self.prev_close_price
        change_pct = (change / self.prev_close_price) * 100 if self.prev_close_price else 0
        trend = '📈' if change >= 0 else '📉'
        sign = '+' if change >= 0 else ''
        return f"{trend} {sign}{change:.2f} ({sign}{change_pct:.2f}%)"

    def __str__(self) -> str:
        return (
            f"[{self.formatted_time}] {self.name}({self.symbol})\n"
            f"  最新价: {self.lp:.2f} {self.currency_code or ''}\n"
            f"  涨跌: {self.change_text}"
        )


class Market:
    """异步市场订阅对象"""

    def __init__(self, symbol: str, name: str, client: 'TradingViewClient'):
        self.symbol = symbol
        self.name = name
        self._client = client
        self._loaded = False
        self._callbacks = {
            'loaded': [],
            'data': [],
            'error': []
        }

    def on_loaded(self, callback: Callable[[], Any]) -> 'Market':
        """注册加载完成回调（支持同步或异步函数）"""
        self._callbacks['loaded'].append(callback)
        if self._loaded:
            asyncio.create_task(self._invoke_callback(callback))
        return self

    def on_data(self, callback: Callable[[QuoteData], Any]) -> 'Market':
        """注册数据接收回调（支持同步或异步函数）"""
        self._callbacks['data'].append(callback)
        return self

    def on_error(self, callback: Callable[[str], Any]) -> 'Market':
        """注册错误回调（支持同步或异步函数）"""
        self._callbacks['error'].append(callback)
        return self

    async def _invoke_callback(self, callback: Callable, *args):
        """调用回调（自动处理同步/异步）"""
        try:
            result = callback(*args)
            if asyncio.iscoroutine(result):
                await result
        except Exception as e:
            logger.error(f"Callback error: {e}")

    async def emit_loaded(self):
        self._loaded = True
        callbacks = list(self._callbacks['loaded'])
        if not callbacks:
            logger.info(f"Market[{self.symbol}] emit_loaded: 无回调可触发")
            return
        logger.info(f"Market[{self.symbol}] emit_loaded: 调度 {len(callbacks)} 个回调")
        for cb in callbacks:
            asyncio.create_task(self._invoke_callback(cb))

    async def emit_data(self, data: QuoteData):
        callbacks = list(self._callbacks['data'])
        if not callbacks:
            logger.info(f"Market[{self.symbol}] emit_data: 无回调可触发")
            return
        logger.debug(f"Market[{self.symbol}] emit_data: 调度 {len(callbacks)} 个回调")
        for cb in callbacks:
            asyncio.create_task(self._invoke_callback(cb, data))

    async def emit_error(self, error: str):
        callbacks = list(self._callbacks['error'])
        if not callbacks:
            logger.info(f"Market[{self.symbol}] emit_error: 无回调可触发")
            return
        logger.info(f"Market[{self.symbol}] emit_error: 调度 {len(callbacks)} 个回调")
        for cb in callbacks:
            asyncio.create_task(self._invoke_callback(cb, error))

    async def close(self):
        """异步关闭订阅"""
        await self._client.unsubscribe(self.symbol)


class TradingViewClient:
    """异步 TradingView 客户端"""

    def __init__(self, bridge_path: Optional[str] = None):
        self.bridge_path = bridge_path or str(Path(__file__).parent / 'tv-bridge.js')
        self._process: Optional[asyncio.subprocess.Process] = None
        self._markets: Dict[str, Market] = {}
        self._request_counter = 0
        self._running = False
        self._read_task: Optional[asyncio.Task] = None
        self._ready_event = asyncio.Event()

    async def start(self) -> 'TradingViewClient':
        """异步启动 Bridge 进程"""
        logger.info(f"启动 TradingView Bridge: {self.bridge_path}")

        try:
            self._process = await asyncio.create_subprocess_exec(
                'node', self.bridge_path,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
        except FileNotFoundError:
            raise RuntimeError("Node.js 未安装，请先安装 Node.js")
        except Exception as e:
            raise RuntimeError(f"启动 Bridge 失败: {e}")

        self._running = True

        # 启动读取任务
        self._read_task = asyncio.create_task(self._read_loop())
        # 启动错误读取任务
        self._error_task = asyncio.create_task(self._read_error_loop())

        # 等待 Bridge 就绪
        await asyncio.wait_for(self._ready_event.wait(), timeout=30.0)

        logger.info("TradingView Client 已就绪")
        return self

    async def _read_error_loop(self):
        """异步读取 Bridge 错误输出"""
        while self._running and self._process:
            try:
                line = await self._process.stderr.readline()
                if not line:
                    break
                text = line.decode().strip()
                if '[ERROR]' in text:
                    logger.error(f"Bridge: {text}")
                elif '[WARNING]' in text:
                    logger.warning(f"Bridge: {text}")
                else:
                    logger.info(f"Bridge: {text}")
            except Exception as e:
                logger.error(f"读取错误消息失败: {e}")

    async def _read_loop(self):
        """异步读取 Bridge 输出"""
        while self._running and self._process:
            line = b''
            try:
                line = await self._process.stdout.readline()
                if not line:
                    break

                message = _json_loads(line.decode().strip())
                asyncio.create_task(self._handle_message(message))

            except msgspec.DecodeError:
                logger.warning(f"无法解析 JSON (backend=msgspec): {line.decode().strip()}")
            except Exception as e:
                logger.error(f"读取消息失败: {e}")

        logger.info("Bridge 读取任务已结束")

    async def _handle_message(self, message: Dict[str, Any]):
        """异步处理消息"""
        msg_type = message.get('type')
        symbol = message.get('symbol')

        if msg_type == 'ready':
            self._ready_event.set()
            logger.info(f"Bridge: {message.get('message')}")

        elif msg_type == 'loaded':
            market = self._markets.get(symbol)
            if market:
                await market.emit_loaded()

        elif msg_type == 'quote':
            market = self._markets.get(symbol)
            if market:
                data = QuoteData(
                    symbol=symbol,
                    name=message.get('name', symbol),
                    **{k: v for k, v in message.get('data', {}).items() if k != 'raw'}
                )
                await market.emit_data(data)

        elif msg_type == 'error':
            market = self._markets.get(symbol)
            if market:
                await market.emit_error(message.get('message', 'Unknown error'))
            else:
                logger.error(f"Bridge error: {message.get('message')}")

        elif msg_type == 'shutdown':
            logger.info(f"Bridge: {message.get('message')}")
            self._running = False

    async def _send_command(self, action: str, **kwargs) -> int:
        """异步发送命令"""
        self._request_counter += 1
        request_id = self._request_counter

        cmd = {
            'action': action,
            'requestId': request_id,
            **kwargs
        }

        if self._process and self._process.returncode is None:
            data = _json_dumps(cmd) + '\n'
            self._process.stdin.write(data.encode())
            await self._process.stdin.drain()
            return request_id
        else:
            raise RuntimeError("Bridge 进程未运行")

    async def subscribe(self, symbol: str, name: Optional[str] = None) -> Market:
        """异步订阅市场行情"""
        if symbol in self._markets:
            return self._markets[symbol]

        market = Market(symbol, name or symbol, self)
        self._markets[symbol] = market

        await self._send_command('subscribe', symbol=symbol, name=name or symbol)
        logger.debug(f"订阅请求已发送: {symbol}")

        return market

    async def unsubscribe(self, symbol: str):
        """异步取消订阅"""
        if symbol in self._markets:
            await self._send_command('unsubscribe', symbol=symbol)
            del self._markets[symbol]
            logger.debug(f"取消订阅: {symbol}")

    async def end(self):
        """异步结束客户端"""
        logger.info("正在关闭 TradingView Client...")
        self._running = False

        # 关闭所有订阅
        for symbol in list(self._markets.keys()):
            await self.unsubscribe(symbol)

        # 发送关闭命令
        if self._process and self._process.returncode is None:
            try:
                await self._send_command('shutdown')
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except:
                self._process.terminate()

        if self._read_task:
            self._read_task.cancel()
            try:
                await self._read_task
            except asyncio.CancelledError:
                pass

        self._markets.clear()
        logger.info("TradingView Client 已关闭")

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.end()


# 便捷函数
async def create_client(bridge_path: Optional[str] = None) -> TradingViewClient:
    """异步创建 TradingView 客户端"""
    client = TradingViewClient(bridge_path)
    await client.start()
    return client


async def subscribe_market(
        client: TradingViewClient,
        symbol: str,
        name: Optional[str] = None,
        flag: str = '📊'
) -> Market:
    """异步创建市场订阅"""
    market = await client.subscribe(symbol, name or symbol)
    market.on_loaded(lambda: logger.info(f"[{flag}] {name}({symbol}) 已订阅"))
    return market
