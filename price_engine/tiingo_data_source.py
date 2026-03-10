import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timezone
from email.policy import default
from typing import Set, Callable, Optional, Dict
from dataclasses import dataclass
import msgspec
import websockets
from websockets.exceptions import ConnectionClosed
from data_source import DataSource, TickerData
from symbol_mapper import TiingoSymbolMapper
from config import settings
from decimal import Decimal

logger = logging.getLogger(__name__)
logger.info("TiingoDataSource JSON backend selected: msgspec")


def _json_loads(payload: str | bytes):
    return msgspec.json.decode(payload)


def _json_dumps(payload: object) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class TiingoDataSource(DataSource):
    """
    Tiingo数据源类
    
    实现DataSource接口，处理Tiingo实时行情数据。
    """

    def __init__(self):
        """初始化Tiingo数据源
        """
        super().__init__(source_type="tiingo")
        self._ws_connections: Dict[str, websockets.WebSocketClientProtocol] = {}
        self._running: bool = False
        self._price_update_callback: Callable = None
        self._ws_endpoints: Dict[str, str] = settings.TIINGO_WS_ENDPOINTS
        self._api_token: str = settings.TIINGO_API_TOKEN
        self._message_tasks: Dict[str, asyncio.Task] = {}

    def _create_symbol_mapper(self) -> TiingoSymbolMapper:
        """创建Tiingo符号映射器
        
        Returns:
            Tiingo符号映射器实例
        """
        return TiingoSymbolMapper()

    async def connect(self) -> bool:
        """连接Tiingo WebSocket数据源（支持多端点）

        Returns:
            连接是否成功（任一成功即返回True）
        """
        try:
            self._running = True
            logger.info(f"Connecting to Tiingo WebSocket endpoints: {list(self._ws_endpoints.keys())}")

            # 并行连接所有端点
            connect_tasks = []
            for endpoint_id, ws_url in self._ws_endpoints.items():
                task = asyncio.create_task(self._connect_endpoint(endpoint_id, ws_url))
                connect_tasks.append(task)
            self._connected = True
            results = await asyncio.gather(*connect_tasks, return_exceptions=True)

            # 统计连接结果
            success_count = sum(1 for r in results if r is True)
            # fail_count = len(results) - success_count

            self._connected = success_count > 0

            if self._connected:
                # 加载支持的符号
                self._supported_symbols = await self.load_supported_symbols()
                logger.info(f"Tiingo connected to {success_count}/{len(self._ws_endpoints)} endpoints. "
                            f"Supported symbols: {len(self._supported_symbols)}")
            else:
                logger.error(f"Failed to connect to any Tiingo endpoint")

            return self._connected
        except Exception as e:
            logger.error(f"Failed to connect to Tiingo data source: {e}")
            self._connected = False
            return False

    async def _connect_endpoint(self, endpoint_id: str, ws_url: str) -> bool:
        """连接单个端点

        Args:
            endpoint_id: 端点标识
            ws_url: WebSocket URL

        Returns:
            连接是否成功
        """
        try:
            logger.info(f"[{endpoint_id}] Connecting to {ws_url}")
            ws = await websockets.connect(ws_url)
            self._ws_connections[endpoint_id] = ws

            # 启动该端点的消息处理任务
            task = asyncio.create_task(self._message_loop(endpoint_id, ws))
            self._message_tasks[endpoint_id] = task

            logger.info(f"[{endpoint_id}] Connected successfully")
            return True
        except Exception as e:
            logger.error(f"[{endpoint_id}] Failed to connect: {e}")
            return False

    async def disconnect(self) -> bool:
        """断开所有Tiingo WebSocket端点连接

        Returns:
            断开连接是否成功
        """
        try:
            self._running = False

            # 取消所有消息处理任务
            for endpoint_id, task in self._message_tasks.items():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                logger.debug(f"[{endpoint_id}] Message task cancelled")
            self._message_tasks.clear()

            # 关闭所有WebSocket连接
            for endpoint_id, ws in self._ws_connections.items():
                try:
                    await ws.close()
                    logger.debug(f"[{endpoint_id}] WebSocket closed")
                except Exception as e:
                    logger.warning(f"[{endpoint_id}] Error closing WebSocket: {e}")
            self._ws_connections.clear()

            self._connected = False
            self._subscribed_source_symbols.clear()

            logger.info("Tiingo data source disconnected from all endpoints")
            return True
        except Exception as e:
            logger.error(f"Failed to disconnect from Tiingo data source: {e}")
            return False

    async def subscribe(self, platform_symbol: str) -> bool:
        """订阅指定平台符号（广播到所有端点）

        Args:
            platform_symbol: 平台符号（如 XAU/TAKER、XAUUSD、EURUSDT）

        Returns:
            订阅是否成功（任一成功即返回True）
        """
        if not self._connected:
            logger.error("Cannot subscribe: Tiingo WebSocket not connected")
            return False

        try:
            # 转换为Tiingo符号
            tiingo_symbol = self.symbol_mapper.to_data_source_symbol(platform_symbol)

            # 检查是否已经订阅
            if tiingo_symbol not in self._subscribed_source_symbols.keys():
                tasks = []
                # 向所有端点发送订阅请求，每个端点使用自己的thresholdLevel
                for endpoint_id, ws in self._ws_connections.items():
                    threshold_level = settings.TIINGO_THRESHOLD_LEVELS.get(endpoint_id, 5)
                    subscribe_message = {
                        "eventName": "subscribe",
                        "authorization": self._api_token,
                        "eventData": {
                            'thresholdLevel': threshold_level,
                            "tickers": [tiingo_symbol]  # Tiingo API 要求使用 tickers 字段
                        }
                    }
                    message_json = _json_dumps(subscribe_message)
                    task = self._send_to_endpoint(endpoint_id, ws, message_json, f"subscribe {tiingo_symbol}")
                    tasks.append(task)

                results = await asyncio.gather(*tasks, return_exceptions=True)
                success_count = sum(1 for r in results if r is True)
                logger.debug(f"Subscribed {tiingo_symbol} to {success_count}/{len(self._ws_connections)} endpoints")

            # 添加到已订阅列表
            self._subscribed_source_symbols[tiingo_symbol].add(platform_symbol)

            logger.info(f"Successfully subscribed to {platform_symbol} (Tiingo: {tiingo_symbol})")
            return True
        except Exception as e:
            logger.error(f"Error subscribing to {platform_symbol} on Tiingo: {e}")
            return False

    @staticmethod
    async def _send_to_endpoint(endpoint_id: str, ws: websockets.WebSocketClientProtocol,
                                message: str, operation: str) -> bool:
        """向指定端点发送消息

        Args:
            endpoint_id: 端点标识
            ws: WebSocket连接
            message: 要发送的消息
            operation: 操作描述（用于日志）

        Returns:
            发送是否成功
        """
        try:
            await ws.send(message)
            logger.debug(f"[{endpoint_id}] Sent {operation}")
            return True
        except Exception as e:
            logger.warning(f"[{endpoint_id}] Failed to send {operation}: {e}")
            return False

    async def _unsubscribe_source_symbol(self, source_symbol: str) -> bool:
        """取消订阅指定符号（向所有端点发送取消订阅）

        Args:
            source_symbol: Tiingo源符号

        Returns:
            取消订阅是否成功（任一成功即返回True）
        """
        try:
            message = _json_dumps({
                "eventName": "unsubscribe",
                "authorization": self._api_token,
                "eventData": {
                    "tickers": [source_symbol]  # Tiingo API 要求使用 tickers 字段
                }
            })

            # 向所有端点发送取消订阅
            tasks = []
            for endpoint_id, ws in self._ws_connections.items():
                task = self._send_to_endpoint(endpoint_id, ws, message, f"unsubscribe {source_symbol}")
                tasks.append(task)

            results = await asyncio.gather(*tasks, return_exceptions=True)
            success_count = sum(1 for r in results if r is True)
            logger.info(f"Unsubscribed {source_symbol} from {success_count}/{len(self._ws_connections)} endpoints")
            return success_count > 0
        except Exception as e:
            logger.error(f"Error unsubscribing from Tiingo: {e}")
            return False

    async def load_supported_symbols(self) -> Set[str]:
        """加载Tiingo支持的所有平台符号
        
        Tiingo支持的符号以"usd"结尾，这里生成一些常见的大宗商品和外汇符号。
        
        Returns:
            支持的平台符号集合
        """
        try:
            # Tiingo支持的主要大宗商品和外汇符号（以usd结尾）
            tiingo_symbols = settings.TIINGO_SYMBOLS

            # 转换为平台符号
            supported_platform_symbols = set()
            for tiingo_symbol in tiingo_symbols:
                try:
                    platform_symbol = self.symbol_mapper.to_classic_platform_symbol(tiingo_symbol)
                    supported_platform_symbols.add(platform_symbol)
                    supported_platform_symbols.add(tiingo_symbol.upper())
                except ValueError as e:
                    logger.warning(f"Failed to convert Tiingo symbol {tiingo_symbol} to platform symbol: {e}")
                    continue

            logger.info(f"Loaded {len(supported_platform_symbols)} supported platform symbols from Tiingo")
            return supported_platform_symbols
        except Exception as e:
            logger.error(f"Failed to load supported symbols from Tiingo: {e}")
            return set()

    @property
    def connected(self) -> bool:
        """检查是否已连接到Tiingo WebSocket

        Returns:
            是否已连接
        """
        return self._connected

    @property
    def subscribed_symbols(self) -> Set[str]:
        """获取已订阅的平台符号集合

        Returns:
            已订阅的平台符号集合
        """
        subscribed = set()
        for platform_symbols in self._subscribed_source_symbols.values():
            subscribed.update(platform_symbols)
        return subscribed

    def set_price_update_callback(self, callback: Callable) -> None:
        """设置价格更新回调函数
        
        Args:
            callback: 价格更新回调函数，接收 TickerData 对象
        """
        self._price_update_callback = callback

    async def _message_loop(self, endpoint_id: str, ws: websockets.WebSocketClientProtocol) -> None:
        """消息接收循环（每端点独立）

        Args:
            endpoint_id: 端点标识
            ws: WebSocket连接
        """
        logger.info(f"[{endpoint_id}] Message loop started")
        while self._running and self._connected and endpoint_id in self._ws_connections:
            try:
                message = await ws.recv()
                asyncio.create_task(self._on_message(message, endpoint_id))
            except ConnectionClosed as e:
                logger.warning(f"[{endpoint_id}] WebSocket connection closed: {e}")
                # 检查是否需要重连
                if self._running and endpoint_id in self._ws_connections:
                    await self._handle_reconnect(endpoint_id)
                break
            except Exception as e:
                logger.error(f"[{endpoint_id}] Error in message loop: {e}")
                if not self._running:
                    break
        logger.info(f"[{endpoint_id}] Message loop ended")

    async def _on_message(self, raw_message: str, endpoint_id: str) -> None:
        """处理接收到的WebSocket消息

        Args:
            raw_message: 原始JSON消息字符串
            endpoint_id: 消息来源端点标识
        """
        try:
            message = _json_loads(raw_message)

            # 处理Tiingo行情数据
            if message.get('messageType') == "A" and "data" in message:
                await self._process_ticker_data(message["data"], endpoint_id)
            else:
                logger.debug(f"[{endpoint_id}] Received message: {message}")
        except msgspec.DecodeError as e:
            logger.warning(f"[{endpoint_id}] Failed to parse message (backend=msgspec): {e}")
        except Exception as e:
            logger.error(f"[{endpoint_id}] Error processing message: {e}")

    async def _process_ticker_data(self, data: list, endpoint_id: str) -> None:
        """处理Tiingo ticker数据

        Args:
            data: Tiingo ticker数据数组
            endpoint_id: 数据来源端点标识 ("fx" 或 "iex")
        """
        try:
            # 根据端点类型解析不同格式的数据
            if endpoint_id == "iex":
                # iex 端点格式: [datetime, ticker, reference_price]
                timestamp_str = data[0]
                tiingo_symbol = data[1]
                price = data[2]
            elif endpoint_id == "fx":
                # fx 端点格式: [..., ticker, timestamp, ..., mid_price, ...]
                tiingo_symbol = data[1]
                price = data[5]
                timestamp_str = data[2]
            else:
                logger.warning(f"[{endpoint_id}] Unknown endpoint type, cannot process data: {data}")
                return

            if not tiingo_symbol or not price:
                logger.warning(f"[{endpoint_id}] Missing required fields in ticker data: {data}")
                return

            # 解析价格
            price = Decimal(str(price))

            # 解析时间戳
            if timestamp_str:
                try:
                    timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                except ValueError:
                    timestamp = datetime.now(timezone.utc)
            else:
                timestamp = datetime.now(timezone.utc)

            # 创建多个平台符号TickerData对象
            platform_symbols = self._subscribed_source_symbols[tiingo_symbol]

            # 根据端点类型计算精度
            if endpoint_id == "fx":
                # fx 端点有专门的精度字段
                self.vote_price_precision(tiingo_symbol, Decimal(str(data[4])))
                precision = self.vote_price_precision(tiingo_symbol, Decimal(str(data[7])))
            else:
                # iex 端点使用价格的小数位数估算精度
                precision = self.vote_price_precision(tiingo_symbol, price)
            tasks = []
            for platform_symbol in platform_symbols:
                # 创建TickerData对象
                ticker_data = TickerData(
                    symbol=tiingo_symbol,
                    platform_symbol=platform_symbol,
                    price=price,
                    timestamp=timestamp,
                    source_type=self._source_type
                )
                ticker_data.precision = precision
                # 调用回调函数
                if self._price_update_callback:
                    try:
                        call_res = self._price_update_callback(ticker_data)
                        if asyncio.iscoroutine(call_res):
                            tasks.append(asyncio.create_task(call_res))
                    except Exception as e:
                        logger.error(f"[{endpoint_id}] Error in price update callback: {e}")
            # 等待tasks
            if tasks:
                await asyncio.gather(*tasks)
                logger.debug(f"[{endpoint_id}] Processed {len(tasks)} price updates for {tiingo_symbol}")
        except Exception as e:
            logger.error(f"[{endpoint_id}] Error processing ticker data: {e}")

    async def _handle_reconnect(self, endpoint_id: str) -> None:
        """处理单个端点连接断开，尝试重新连接

        Args:
            endpoint_id: 需要重连的端点标识
        """
        logger.info(f"[{endpoint_id}] Starting reconnection process...")
        reconnect_delay = 5  # 初始重连延迟5秒
        max_reconnect_attempts = 5

        # 保存当前订阅列表的副本
        symbols_to_resubscribe = [
            platform_symbol
            for platform_symbols in self._subscribed_source_symbols.values()
            for platform_symbol in platform_symbols
        ]

        ws_url = self._ws_endpoints.get(endpoint_id)
        if not ws_url:
            logger.error(f"[{endpoint_id}] No URL found for endpoint, cannot reconnect")
            return

        for attempt in range(max_reconnect_attempts):
            if not self._running:
                logger.info(f"[{endpoint_id}] Reconnection aborted: data source stopped")
                break

            logger.info(f"[{endpoint_id}] Reconnect attempt {attempt + 1}/{max_reconnect_attempts}...")
            await asyncio.sleep(reconnect_delay)

            # 尝试重新连接该端点
            if await self._connect_endpoint(endpoint_id, ws_url):
                # 重新订阅之前的符号
                if symbols_to_resubscribe:
                    logger.info(f"[{endpoint_id}] Resubscribing to {len(symbols_to_resubscribe)} symbols...")
                    for symbol in symbols_to_resubscribe:
                        await self._resubscribe_to_endpoint(endpoint_id, symbol)
                    logger.info(f"[{endpoint_id}] Resubscription completed")
                break

            # 指数退避
            reconnect_delay *= 2
        else:
            logger.error(f"[{endpoint_id}] Failed to reconnect after {max_reconnect_attempts} attempts")

    async def _resubscribe_to_endpoint(self, endpoint_id: str, platform_symbol: str) -> bool:
        """向指定端点重新订阅符号

        Args:
            endpoint_id: 端点标识
            platform_symbol: 平台符号

        Returns:
            订阅是否成功
        """
        try:
            ws = self._ws_connections.get(endpoint_id)
            if not ws:
                return False

            tiingo_symbol = self.symbol_mapper.to_data_source_symbol(platform_symbol)
            # 使用端点特定的thresholdLevel
            threshold_level = settings.TIINGO_THRESHOLD_LEVELS.get(endpoint_id, 5)
            subscribe_message = {
                "eventName": "subscribe",
                "authorization": self._api_token,
                "eventData": {
                    'thresholdLevel': threshold_level,
                    "tickers": [tiingo_symbol]
                }
            }
            await ws.send(_json_dumps(subscribe_message))
            logger.debug(f"[{endpoint_id}] Resubscribed {platform_symbol}")
            return True
        except Exception as e:
            logger.warning(f"[{endpoint_id}] Failed to resubscribe {platform_symbol}: {e}")
            return False
