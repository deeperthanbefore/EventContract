#!/usr/bin/env python3
"""
TradingView K线数据客户端 - Python 异步客户端
使用 asyncio 与 Node.js Bridge 进程通信，获取 K 线数据
"""
import asyncio
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
import msgspec

logger = logging.getLogger(__name__)
logger.info("TradingViewClient JSON backend selected: msgspec")


def _json_loads(payload: str | bytes) -> Any:
    return msgspec.json.decode(payload)


def _json_dumps(payload: Any) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class TradingViewClient:
    """异步 TradingView K线客户端"""

    def __init__(self, bridge_path: Optional[str] = None):
        """初始化客户端

        Args:
            bridge_path: Node.js Bridge 文件路径，默认使用同级目录下的 tv-bridge-klines.js
        """
        self._error_task = None
        if bridge_path is None:
            bridge_path = str(Path(__file__).parent / 'tv-bridge-klines.js')

        self.bridge_path = bridge_path
        self._process: Optional[asyncio.subprocess.Process] = None
        self._request_counter = 0
        self._running = False
        self._read_task: Optional[asyncio.Task] = None
        self._ready_event = asyncio.Event()
        self._pending_requests: Dict[int, asyncio.Future] = {}

    async def start(self) -> 'TradingViewClient':
        """异步启动 Bridge 进程

        Returns:
            self: 返回自身以便链式调用

        Raises:
            RuntimeError: Node.js 未安装或进程启动失败
        """
        logger.info(f"启动 TradingView Klines Bridge: {self.bridge_path}")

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
        try:
            await asyncio.wait_for(self._ready_event.wait(), timeout=30.0)
        except asyncio.TimeoutError:
            await self.end()
            raise RuntimeError("Bridge 启动超时")

        logger.info("TradingView Klines Client 已就绪")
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
                elif '[DEBUG]' in text:
                    logger.debug(f"Bridge: {text}")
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
        """异步处理消息

        Args:
            message: 从 Bridge 接收的消息
        """
        msg_type = message.get('type')
        request_id = message.get('requestId')

        if msg_type == 'ready':
            self._ready_event.set()
            logger.info(f"Bridge: {message.get('message')}")

        elif msg_type == 'klines':
            future = self._pending_requests.get(request_id)
            if future:
                klines = message.get('klines', [])
                symbol = message.get('symbol')
                logger.info(f"收到 K 线数据: {symbol}, 数量: {len(klines)}")
                if not future.done():
                    future.set_result(klines)
                self._pending_requests.pop(request_id, None)

        elif msg_type == 'error':
            future = self._pending_requests.get(request_id)
            error_msg = message.get('message', 'Unknown error')
            logger.error(f"Bridge error: {error_msg}")
            if future:
                if not future.done():
                    future.set_exception(Exception(error_msg))
                self._pending_requests.pop(request_id, None)

        elif msg_type == 'shutdown':
            logger.info(f"Bridge: {message.get('message')}")
            self._running = False

    async def _send_command(self, action: str, **kwargs) -> int:
        """异步发送命令

        Args:
            action: 命令类型
            **kwargs: 其他参数

        Returns:
            request_id: 请求 ID

        Raises:
            RuntimeError: Bridge 进程未运行
        """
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

    async def get_klines(
            self,
            symbol: str,
            timeframe: str,
            range: int = 500,
            to: Optional[int] = None,
            timeout: float = 30.0
    ) -> List[Dict[str, Any]]:
        """获取 K 线数据

        Args:
            symbol: 交易对符号，如 "BINANCE:BTCUSDT"
            timeframe: 时间周期，如 "1", "5", "15", "30", "60", "240", "D", "W", "M"
            range: 获取 K 线数量
            to: 结束时间（Unix 时间戳，秒），None 表示获取最新数据
            timeout: 超时时间（秒）

        Returns:
            List[Dict]: K 线数据列表，每根 K 线包含：
                - time: 时间戳（秒）
                - open: 开盘价
                - high: 最高价
                - low: 最低价
                - close: 收盘价
                - volume: 成交量

        Raises:
            RuntimeError: Bridge 进程未运行
            asyncio.TimeoutError: 请求超时
            Exception: API 错误
        """
        if not self._running:
            raise RuntimeError("Bridge 进程未运行，请先调用 start()")

        request_id = await self._send_command(
            'get_klines',
            symbol=symbol,
            timeframe=timeframe,
            range=range,
            to=to
        )

        # 创建 Future 等待响应
        future = asyncio.Future()
        self._pending_requests[request_id] = future

        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            self._pending_requests.pop(request_id, None)
            raise TimeoutError(f"获取 K 线数据超时: {symbol}")
        finally:
            self._pending_requests.pop(request_id, None)

    async def end(self):
        """异步结束客户端"""
        logger.info("正在关闭 TradingView Klines Client...")
        self._running = False

        # 发送关闭命令
        if self._process and self._process.returncode is None:
            try:
                await self._send_command('shutdown')
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except Exception:
                if self._process and self._process.returncode is None:
                    self._process.terminate()
                    try:
                        await asyncio.wait_for(self._process.wait(), timeout=2)
                    except:
                        self._process.kill()

        # 取消所有等待的请求
        for future in self._pending_requests.values():
            if not future.done():
                future.set_exception(RuntimeError("客户端已关闭"))
        self._pending_requests.clear()

        if self._read_task:
            self._read_task.cancel()
            try:
                await self._read_task
            except asyncio.CancelledError:
                pass

        logger.info("TradingView Klines Client 已关闭")

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.end()
