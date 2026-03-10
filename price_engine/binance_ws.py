"""
Binance WebSocket Manager Module

管理与币安 WebSocket 的连接、订阅和消息处理。

使用币安 Combined Streams (wss://stream.binance.com:9443/stream) 
在单个连接中管理多个交易对的订阅。

需求：2.1-2.10
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable, Set, Any
from dataclasses import dataclass
import msgspec
import websockets
from websockets.exceptions import ConnectionClosed
from config import settings
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Optional
import httpx
from symbol_mapper import BinanceSymbolMapper

logger = logging.getLogger(__name__)
logger.info("BinanceWS JSON backend selected: msgspec")


def _json_loads(payload: str | bytes):
    return msgspec.json.decode(payload)


def _json_dumps(payload: object) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


@dataclass
class TickerData:
    """Ticker 数据结构"""
    symbol: str  # 数据源符号（如 BTCUSDT、xauusd）
    platform_symbol: str  # 平台符号（如 BTC/TAKER、XAU/TAKER）
    price: Decimal  # 最新成交价
    timestamp: datetime  # 接收时间
    source_type: str = "binance"  # 数据源类型标识（如 binance、tiingo）
    precision: int = -2  # 价格精度 Decimal标准


@dataclass
class SubscriptionState:
    """订阅状态"""
    subscribed: bool = False
    subscribe_id: int = 0


def calculate_backoff_delay(retry_count: int, base_delay: int = 5, max_delay: int = 80) -> int:
    """
    计算指数退避延迟时间。
    
    公式：delay = min(base_delay * 2^retry_count, max_delay)
    
    Args:
        retry_count: 重试次数（从 0 开始）
        base_delay: 基础延迟时间（秒）
        max_delay: 最大延迟时间（秒）
    
    Returns:
        延迟时间（秒）
    
    需求：1.4 - 指数退避的自动重试机制
    
    **属性 7：指数退避时间增长**
    **验证：需求 1.4**
    """
    delay = base_delay * (2 ** retry_count)
    return min(delay, max_delay)


class PrecisionCalibrator:
    """
    精度校准器类

    负责从币安 API 加载交易对精度信息，并根据精度校准价格。
    """

    def __init__(self):
        """初始化精度校准器。"""
        # 精度缓存：{binance_symbol: precision}
        self._precision_cache: Dict[str, int] = {}
        # 缓存加载时间
        self._cache_loaded_at: Optional[datetime] = None
        # 缓存锁，防止并发加载
        self._cache_lock: asyncio.Lock = asyncio.Lock()
        # HTTP 客户端
        self._http_client: Optional[httpx.AsyncClient] = None
        # 缓存 TTL（秒）
        self._cache_ttl: int = settings.EXCHANGE_INFO_CACHE_TTL
        # 默认精度
        self._default_precision: int = settings.DEFAULT_PRICE_PRECISION

    async def _get_http_client(self) -> httpx.AsyncClient:
        """获取或创建 HTTP 客户端。"""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(10.0),
                follow_redirects=True,
            )
        return self._http_client

    async def close(self) -> None:
        """关闭 HTTP 客户端。"""
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def _is_cache_expired(self) -> bool:
        """检查缓存是否过期。"""
        if self._cache_loaded_at is None:
            return True
        elapsed = (datetime.now(timezone.utc) - self._cache_loaded_at).total_seconds()
        return elapsed >= self._cache_ttl

    async def load_exchange_info(self) -> None:
        """
        从币安 API 加载交易对精度信息。

        请求 https://api.binance.com/api/v3/exchangeInfo 获取交易对信息，
        解析每个交易对的 pricePrecision 或 PRICE_FILTER 的 tickSize。

        需求：27.1-27.4
        """
        async with self._cache_lock:
            try:
                client = await self._get_http_client()
                url = f"{settings.BINANCE_API_URL}/fapi/v1/exchangeInfo"

                logger.info(f"Loading exchange info from {url}")
                response = await client.get(url)
                response.raise_for_status()

                raw_content = response.content
                if isinstance(raw_content, (bytes, bytearray, str)):
                    data = _json_loads(raw_content)
                    logger.debug("Exchange info parsed via msgspec from raw content")
                else:
                    logger.warning(
                        "Exchange info response content type is unexpected (%s), fallback to response.json()",
                        type(raw_content).__name__
                    )
                    data = response.json()
                symbols = data.get("symbols", [])

                # 清空旧缓存
                self._precision_cache.clear()

                for symbol_info in symbols:
                    symbol = symbol_info.get("symbol", "")
                    # 只缓存 USDT 交易对
                    if not symbol.endswith("USDT"):
                        continue

                    precision = self._extract_precision(symbol_info)
                    if precision is not None:
                        self._precision_cache[symbol] = precision

                self._cache_loaded_at = datetime.now(timezone.utc)
                logger.info(
                    f"Exchange info loaded successfully. "
                    f"Cached {len(self._precision_cache)} USDT trading pairs."
                )

            except httpx.HTTPStatusError as e:
                logger.error(f"HTTP error loading exchange info: {e}")
                raise
            except httpx.RequestError as e:
                logger.error(f"Request error loading exchange info: {e}")
                raise
            except Exception as e:
                logger.error(f"Unexpected error loading exchange info: {e}")
                raise

    def _extract_precision(self, symbol_info: dict) -> Optional[int]:
        """
        从交易对信息中提取价格精度。

        优先使用 pricePrecision 字段，如果不存在则从 PRICE_FILTER 的 tickSize 计算。

        Args:
            symbol_info: 币安 API 返回的交易对信息

        Returns:
            价格精度（小数位数），如果无法提取返回 None
        """
        # 方法 1：直接使用 pricePrecision 字段
        if "pricePrecision" in symbol_info:
            return symbol_info["pricePrecision"]

        # 方法 2：从 PRICE_FILTER 的 tickSize 计算
        filters = symbol_info.get("filters", [])
        for f in filters:
            if f.get("filterType") == "PRICE_FILTER":
                tick_size = f.get("tickSize")
                if tick_size:
                    return self._tick_size_to_precision(tick_size)

        return None

    @staticmethod
    def _tick_size_to_precision(tick_size: str) -> int:
        """
        将 tickSize 转换为精度（小数位数）。

        Args:
            tick_size: 币安 PRICE_FILTER 的 tickSize（如 "0.00000100"）

        Returns:
            精度（小数位数）

        Examples:
            >>> PrecisionCalibrator._tick_size_to_precision("0.01")
            2
            >>> PrecisionCalibrator._tick_size_to_precision("0.00000100")
            6
            >>> PrecisionCalibrator._tick_size_to_precision("1")
            0
        """
        try:
            tick = Decimal(tick_size)
            if tick >= 1:
                return 0

            # 使用 Decimal 的 as_tuple() 方法获取精确的指数
            # 这避免了字符串转换时的科学计数法问题
            sign, digits, exponent = tick.as_tuple()

            # exponent 是负数，表示小数位数
            # 例如：0.01 -> exponent = -2, digits = (1,)
            # 0.00000001 -> exponent = -8, digits = (1,)
            # 0.00000100 -> exponent = -8, digits = (1, 0, 0)

            if exponent >= 0:
                return 0

            # 计算有效精度：总小数位数减去尾部零的数量
            # 尾部零的数量
            trailing_zeros = 0
            for d in reversed(digits):
                if d == 0:
                    trailing_zeros += 1
                else:
                    break

            # 总小数位数
            total_decimals = abs(exponent)
            # 有效精度 = 总小数位数 - 尾部零数量
            effective_precision = total_decimals - trailing_zeros

            return effective_precision
        except Exception:
            return 8  # 默认精度

    def get_precision(self, symbol: str) -> int:
        """
        获取指定交易对的价格精度。

        Args:
            symbol: 币安符号（如 BTCUSDT）或平台符号（如 BTC/TAKER）

        Returns:
            价格精度（小数位数）
        """
        # 如果是平台符号，转换为币安符号
        if BinanceSymbolMapper().is_valid_platform_symbol_format(symbol):
            binance_symbol = BinanceSymbolMapper().to_data_source_symbol(symbol)
        else:
            binance_symbol = symbol.upper()

        return self._precision_cache.get(binance_symbol, self._default_precision)

    def calibrate_price(self, symbol: str, price: Decimal) -> Decimal:
        """
        根据精度校准价格。

        将价格四舍五入到指定的小数位数。

        Args:
            symbol: 币安符号（如 BTCUSDT）或平台符号（如 BTC/TAKER）
            price: 原始价格

        Returns:
            校准后的价格

        需求：27.5-27.6, 27.9

        Examples:
            >>> calibrator = PrecisionCalibrator()
            >>> calibrator._precision_cache["BTCUSDT"] = 2
            >>> calibrator.calibrate_price("BTCUSDT", Decimal("94567.12345"))
            Decimal('94567.12')
        """
        precision = self.get_precision(symbol)
        return self._round_to_precision(price, precision)

    @staticmethod
    def _round_to_precision(price: Decimal, precision: int) -> Decimal:
        """
        将价格四舍五入到指定精度。

        Args:
            price: 原始价格
            precision: 精度（小数位数）

        Returns:
            四舍五入后的价格
        """
        if precision <= 0:
            return price.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

        # 构建量化格式，如 precision=2 -> "0.01"
        quantize_str = "0." + "0" * precision
        return price.quantize(Decimal(quantize_str), rounding=ROUND_HALF_UP)

    async def ensure_loaded(self) -> None:
        """
        确保精度信息已加载。

        如果缓存为空或已过期，则重新加载。

        需求：27.7
        """
        if not self._precision_cache or self._is_cache_expired():
            await self.load_exchange_info()

    async def refresh_cache(self) -> None:
        """
        刷新缓存。

        强制重新加载交易对精度信息。

        需求：27.10
        """
        await self.load_exchange_info()

    async def get_precision_async(self, symbol: str) -> int:
        """
        异步获取指定交易对的价格精度。

        如果缓存中不存在该交易对，会尝试重新加载缓存。

        Args:
            symbol: 币安符号（如 BTCUSDT）或平台符号（如 BTC/TAKER）

        Returns:
            价格精度（小数位数）

        需求：27.7
        """
        # 如果是平台符号，转换为币安符号
        if BinanceSymbolMapper().is_valid_platform_symbol_format(symbol):
            binance_symbol = BinanceSymbolMapper().to_data_source_symbol(symbol)
        else:
            binance_symbol = symbol.upper()

        # 检查缓存
        if binance_symbol in self._precision_cache:
            return self._precision_cache[binance_symbol]

        # 缓存未命中，尝试重新加载
        logger.warning(
            f"Precision not found for {binance_symbol}, reloading exchange info"
        )
        try:
            await self.load_exchange_info()
        except Exception as e:
            logger.warning(
                f"Failed to reload exchange info: {e}. "
                f"Using default precision: {self._default_precision}"
            )
            return self._default_precision

        return self._precision_cache.get(binance_symbol, self._default_precision)

    async def calibrate_price_async(self, symbol: str, price: Decimal) -> Decimal:
        """
        异步校准价格。

        如果缓存中不存在该交易对的精度信息，会尝试重新加载缓存。

        Args:
            symbol: 币安符号（如 BTCUSDT）或平台符号（如 BTC/TAKER）
            price: 原始价格

        Returns:
            校准后的价格
        """
        precision = await self.get_precision_async(symbol)
        return self._round_to_precision(price, precision)

    @property
    def cached_symbols_count(self) -> int:
        """返回缓存的交易对数量。"""
        return len(self._precision_cache)

    @property
    def cache_loaded_at(self) -> Optional[datetime]:
        """返回缓存加载时间。"""
        return self._cache_loaded_at

    def is_symbol_cached(self, symbol: str) -> bool:
        """
        检查指定交易对是否已缓存。

        Args:
            symbol: 币安符号（如 BTCUSDT）或平台符号（如 BTC/TAKER）

        Returns:
            如果已缓存返回 True，否则返回 False
        """
        if BinanceSymbolMapper().is_valid_platform_symbol_format(symbol):
            binance_symbol = BinanceSymbolMapper().to_data_source_symbol(symbol)
        else:
            binance_symbol = symbol.upper()

        return binance_symbol in self._precision_cache


class BinanceWebSocketManager:
    """
    币安 WebSocket 管理器
    
    管理与币安 WebSocket 的连接，支持动态订阅和取消订阅交易对。
    使用 Combined Streams 在单个连接中处理多个交易对。
    
    需求：2.1-2.10
    """

    def __init__(
            self,
            on_price_update: Optional[Callable[[TickerData], None]] = None,
            ws_url: str = None,
            base_reconnect_delay: int = None,
            max_reconnect_delay: int = None,
            max_retries: int = None,
            subscribed_source_symbols: Dict[str, Set[str]] = None
    ):
        """
        初始化 WebSocket 管理器。
        
        Args:
            on_price_update: 价格更新回调函数
            ws_url: WebSocket URL（默认从配置读取）
            base_reconnect_delay: 基础重连延迟（秒）
            max_reconnect_delay: 最大重连延迟（秒）
            max_retries: 最大重试次数
        """
        self._subscribed_source_symbols = subscribed_source_symbols if subscribed_source_symbols is not None else {}
        self.ws_url = ws_url or settings.BINANCE_WS_URL
        self.base_reconnect_delay = base_reconnect_delay or settings.BINANCE_WS_RECONNECT_DELAY
        self.max_reconnect_delay = max_reconnect_delay or settings.BINANCE_WS_MAX_RECONNECT_DELAY
        self.max_retries = max_retries or settings.BINANCE_WS_MAX_RETRIES

        self.on_price_update = on_price_update

        # WebSocket 连接
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._connected: bool = False
        self._running: bool = False

        # 订阅管理
        self._subscriptions: Dict[str, SubscriptionState] = {}  # 币安符号 -> 订阅状态
        self._message_id: int = 0
        self._pending_requests: Dict[int, asyncio.Future] = {}

        # 重连状态
        self._retry_count: int = 0
        self._reconnect_task: Optional[asyncio.Task] = None

        # 消息处理任务
        self._message_task: Optional[asyncio.Task] = None

        # 锁
        self._lock = asyncio.Lock()

        self.calibrator = PrecisionCalibrator()

    @property
    def connected(self) -> bool:
        """检查是否已连接"""
        return self._connected and self._ws is not None

    @property
    def subscribed_symbols(self) -> Set[str]:
        """获取已订阅的币安符号集合"""
        return {
            symbol for symbol, state in self._subscriptions.items()
            if state.subscribed
        }

    def _get_next_message_id(self) -> int:
        """获取下一个消息 ID"""
        self._message_id += 1
        return self._message_id

    async def connect(self) -> None:
        """
        建立 WebSocket 连接。
        
        需求：2.1 - 创建单个币安 WebSocket 连接到 wss://stream.binance.com:9443/stream
        需求：2.2 - 不预先订阅任何交易对，等待订阅请求
        """
        if self._connected:
            logger.warning("WebSocket already connected")
            return

        self._running = True

        try:
            logger.info(f"Connecting to Binance WebSocket: {self.ws_url}")

            self._ws = await websockets.connect(
                self.ws_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5
            )

            self._connected = True
            self._retry_count = 0

            # 启动消息处理任务
            self._message_task = asyncio.create_task(self._message_loop())

            logger.info("Successfully connected to Binance WebSocket")

        except Exception as e:
            logger.error(f"Failed to connect to Binance WebSocket: {e}")
            self._connected = False
            raise

    async def disconnect(self) -> None:
        """
        断开 WebSocket 连接。
        
        需求：1.5 - 优雅地关闭所有 WebSocket 连接
        """
        self._running = False

        # 取消消息处理任务
        if self._message_task:
            self._message_task.cancel()
            try:
                await self._message_task
            except asyncio.CancelledError:
                pass
            self._message_task = None

        # 取消重连任务
        if self._reconnect_task:
            self._reconnect_task.cancel()
            try:
                await self._reconnect_task
            except asyncio.CancelledError:
                pass
            self._reconnect_task = None

        # 关闭 WebSocket 连接
        if self._ws:
            try:
                await self._ws.close()
            except Exception as e:
                logger.warning(f"Error closing WebSocket: {e}")
            self._ws = None

        self._connected = False
        self._subscriptions.clear()
        self._pending_requests.clear()

        logger.info("Disconnected from Binance WebSocket")

    async def subscribe(self, platform_symbol: str) -> bool:
        """
        订阅交易对的 aggTrade 流。
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
        
        Returns:
            订阅是否成功
        
        需求：2.3 - 订阅 aggTrade 流（如 btcusdt@aggTrade）
        需求：2.8 - 通过现有连接发送 SUBSCRIBE 消息
        需求：2.10 - 在同一个 WebSocket 连接中处理所有订阅
        """
        if not self._connected:
            logger.error("Cannot subscribe: WebSocket not connected")
            return False

        try:
            # 转换为币安符号
            binance_symbol = BinanceSymbolMapper().to_data_source_symbol(platform_symbol)
            stream_symbol = binance_symbol.lower()
            stream_name = f"{stream_symbol}@aggTrade"

            async with self._lock:
                # 检查是否已订阅
                if binance_symbol in self._subscriptions and self._subscriptions[binance_symbol].subscribed:
                    logger.debug(f"Already subscribed to {platform_symbol}")
                    return True

                # 发送订阅请求
                message_id = self._get_next_message_id()
                subscribe_message = {
                    "method": "SUBSCRIBE",
                    "params": [stream_name],
                    "id": message_id
                }

                # 创建响应 Future
                response_future = asyncio.get_event_loop().create_future()
                self._pending_requests[message_id] = response_future

                await self._ws.send(_json_dumps(subscribe_message))
                logger.info(f"Sent SUBSCRIBE request for {stream_name} (id={message_id})")

                # 等待响应（超时 10 秒）
                try:
                    response = await asyncio.wait_for(response_future, timeout=10.0)

                    if response.get("result") is None:
                        # 订阅成功
                        self._subscriptions[binance_symbol] = SubscriptionState(
                            subscribed=True,
                            subscribe_id=message_id
                        )
                        logger.info(f"Successfully subscribed to {platform_symbol} ({stream_name})")
                        return True
                    else:
                        logger.error(f"Subscribe failed for {platform_symbol}: {response}")
                        return False

                except asyncio.TimeoutError:
                    logger.error(f"Subscribe timeout for {platform_symbol}")
                    self._pending_requests.pop(message_id, None)
                    return False

        except ValueError as e:
            logger.error(f"Invalid symbol {platform_symbol}: {e}")
            return False
        except Exception as e:
            logger.error(f"Error subscribing to {platform_symbol}: {e}")
            return False

    async def unsubscribe(self, platform_symbol: str) -> bool:
        """
        取消订阅交易对。
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）也支持直接用数据源符号
        
        Returns:
            取消订阅是否成功
        
        需求：2.9 - 通过现有连接发送 UNSUBSCRIBE 消息
        """
        if not self._connected:
            logger.warning("Cannot unsubscribe: WebSocket not connected")
            return False

        try:
            # 转换为币安符号
            binance_symbol = BinanceSymbolMapper().to_data_source_symbol(platform_symbol)
            stream_symbol = binance_symbol.lower()
            stream_name = f"{stream_symbol}@aggTrade"

            async with self._lock:
                # 检查是否已订阅
                if binance_symbol not in self._subscriptions or not self._subscriptions[binance_symbol].subscribed:
                    logger.debug(f"Not subscribed to {binance_symbol}")
                    return True

                # 发送取消订阅请求
                message_id = self._get_next_message_id()
                unsubscribe_message = {
                    "method": "UNSUBSCRIBE",
                    "params": [stream_name],
                    "id": message_id
                }

                # 创建响应 Future
                response_future = asyncio.get_event_loop().create_future()
                self._pending_requests[message_id] = response_future

                await self._ws.send(_json_dumps(unsubscribe_message))
                logger.info(f"Sent UNSUBSCRIBE request for {stream_name} (id={message_id})")

                # 等待响应（超时 10 秒）
                try:
                    response = await asyncio.wait_for(response_future, timeout=10.0)

                    if response.get("result") is None:
                        # 取消订阅成功
                        self._subscriptions[binance_symbol].subscribed = False
                        logger.info(f"Successfully unsubscribed from {binance_symbol} ({stream_name})")
                        return True
                    else:
                        logger.error(f"Unsubscribe failed for {binance_symbol}: {response}")
                        return False

                except asyncio.TimeoutError:
                    logger.error(f"Unsubscribe timeout for {binance_symbol}")
                    self._pending_requests.pop(message_id, None)
                    return False

        except ValueError as e:
            logger.error(f"Invalid symbol {platform_symbol}: {e}")
            return False
        except Exception as e:
            logger.error(f"Error unsubscribing from {platform_symbol}: {e}")
            return False

    async def _message_loop(self) -> None:
        """消息接收循环"""
        while self._running and self._connected:
            try:
                message = await self._ws.recv()
                asyncio.create_task(self._on_message(message))

            except ConnectionClosed as e:
                logger.warning(f"WebSocket connection closed: {e}")
                self._connected = False
                if self._running:
                    await self._handle_disconnect()
                break

            except Exception as e:
                logger.error(f"Error in message loop: {e}")
                if not self._running:
                    break

    async def _on_message(self, raw_message: str) -> None:
        """
        处理接收到的 WebSocket 消息。
        
        Args:
            raw_message: 原始 JSON 消息字符串
        
        需求：2.4 - 从消息的 "p" 字段提取最新成交价作为真实价格
        需求：2.5 - 忽略非 aggTrade 消息
        """
        try:
            message = _json_loads(raw_message)

            # 处理订阅/取消订阅响应
            if "id" in message:
                message_id = message["id"]
                if message_id in self._pending_requests:
                    future = self._pending_requests.pop(message_id)
                    if not future.done():
                        future.set_result(message)
                return

            # 处理 aggTrade 数据
            # Combined Streams 格式：{"stream": "btcusdt@aggTrade", "data": {...}}
            if "stream" in message and "data" in message:
                stream = message["stream"]
                data = message["data"]

                # 验证是否为 aggTrade 流
                if not stream.endswith("@aggTrade"):
                    logger.debug(f"Ignoring non-aggTrade message: {stream}")
                    return

                await self._process_ticker_data(data)
            else:
                logger.debug(f"Ignoring unknown message type: {message}")

        except msgspec.DecodeError as e:
            logger.warning(f"Failed to parse message (backend=msgspec): {e}")
        except Exception as e:
            logger.error(f"Error processing message: {e}")

    async def _process_ticker_data(self, data: Dict[str, Any]) -> None:
        """
        处理 aggTrade 数据。
        
        Args:
            data: aggTrade 数据字典
        
        需求：2.4 - 从消息的 "c" 字段提取最新成交价作为真实价格
        """
        try:
            # 提取必要字段
            source_symbol = data.get("s")  # 交易对符号
            price_str = data.get("p")  # 最新成交价
            # 尾部去0
            price_str = price_str.rstrip("0").rstrip(".")

            if not source_symbol or not price_str:
                logger.warning(f"Missing required fields in aggTrade data: {data}")
                return
            # 解析价格
            price = Decimal(price_str)
            # 创建多个平台符号TickerData对象
            platform_symbols = self._subscribed_source_symbols[source_symbol]
            tasks = []
            for platform_symbol in platform_symbols:
                # 创建TickerData对象
                ticker_data = TickerData(
                    symbol=source_symbol,
                    platform_symbol=platform_symbol,
                    price=price,
                    timestamp=datetime.now(timezone.utc)
                )
                # 调用回调函数
                if self.on_price_update:
                    try:
                        call_result = self.on_price_update(ticker_data)
                        if asyncio.iscoroutine(call_result):
                            tasks.append(asyncio.create_task(call_result))
                    except Exception as e:
                        logger.error(f"Error in price update callback: {e}")
            # 等待tasks
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error(f"Error processing aggTrade data: {e}")

    async def _handle_disconnect(self) -> None:
        """处理断开连接，启动重连"""
        if not self._running:
            return

        logger.info("Starting reconnection process...")
        self._reconnect_task = asyncio.create_task(self._reconnect())

    async def _reconnect(self) -> None:
        """
        重连逻辑，使用指数退避。
        # todo 参考其他数据源的实现重写这个
        需求：2.6 - WebSocket 连接断开时在 5 秒内自动重连
        需求：2.7 - 重连失败 5 次时记录严重错误并通知监控系统
        需求：1.4 - 实现指数退避的自动重试机制
        """
        # 保存当前订阅列表，以便重连后恢复
        subscribed_symbols = list(self.subscribed_symbols)

        while self._running and self._retry_count < self.max_retries:
            # 计算退避延迟
            delay = calculate_backoff_delay(
                self._retry_count,
                self.base_reconnect_delay,
                self.max_reconnect_delay
            )

            logger.info(
                f"Reconnecting in {delay} seconds... "
                f"(attempt {self._retry_count + 1}/{self.max_retries})"
            )

            await asyncio.sleep(delay)

            if not self._running:
                break

            try:
                # 尝试重新连接
                self._ws = await websockets.connect(
                    self.ws_url,
                    ping_interval=20,
                    ping_timeout=10,
                    close_timeout=5
                )

                self._connected = True
                self._retry_count = 0

                # 启动消息处理任务
                self._message_task = asyncio.create_task(self._message_loop())

                logger.info("Successfully reconnected to Binance WebSocket")

                # 恢复订阅
                for binance_symbol in subscribed_symbols:
                    try:
                        platform_symbol = BinanceSymbolMapper().to_classic_platform_symbol(binance_symbol)
                        await self.subscribe(platform_symbol)
                    except Exception as e:
                        logger.error(f"Failed to restore subscription for {binance_symbol}: {e}")

                return

            except Exception as e:
                logger.error(f"Reconnection attempt {self._retry_count + 1} failed: {e}")
                self._retry_count += 1

        # 达到最大重试次数
        if self._retry_count >= self.max_retries:
            logger.critical(
                f"Failed to reconnect after {self.max_retries} attempts. "
                "Manual intervention required!"
            )
            # TODO: 通知监控系统

    async def is_subscribed(self, platform_symbol: str) -> bool:
        """
        检查是否已订阅指定交易对。
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER）
        
        Returns:
            是否已订阅
        """
        try:
            binance_symbol = BinanceSymbolMapper().to_data_source_symbol(platform_symbol)
            return (
                    binance_symbol in self._subscriptions and
                    self._subscriptions[binance_symbol].subscribed
            )
        except ValueError:
            return False
