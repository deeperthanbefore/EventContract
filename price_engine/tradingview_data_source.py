"""
TradingView 数据源模块

基于 tradingview-api-py 异步客户端实现 DataSource 接口，
通过 Node.js Bridge 与 TradingView 进行通信获取实时行情数据。
"""
import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable, Set, Dict, Optional
from tradingview_api_py.market_client_async import TradingViewClient, QuoteData
from data_source import DataSource
from symbol_mapper import TradingViewSymbolMapper
from binance_ws import TickerData
from config import settings

logger = logging.getLogger(__name__)


class TradingViewDataSource(DataSource):
    """
    TradingView 数据源类

    实现 DataSource 接口，通过 TradingViewClient 异步客户端
    从 TradingView 获取实时行情数据。

    支持的市场类型：
    - 加密货币: BINANCE:BTCUSDT, BINANCE:ETHUSDT, ETHUSDT
    - 指数: INDEX:NKY, INDEX:HSI, HKY
    - 股票: NASDAQ:AAPL, NYSE:IBM, AAPL
    """

    def __init__(self):
        """初始化 TradingView 数据源"""
        super().__init__(source_type="tradingview")
        self._client: Optional[TradingViewClient] = None
        self._price_update_callback: Optional[Callable] = None
        self._running: bool = False
        # # 存储 market 对象，用于取消订阅
        # self._markets: Dict[str, any] = {}

    # @property
    # def _markets(self):
    #     return self._client._markets

    def _create_symbol_mapper(self) -> TradingViewSymbolMapper:
        """创建 TradingView 符号映射器

        Returns:
            TradingView 符号映射器实例
        """
        return TradingViewSymbolMapper()

    async def connect(self) -> bool:
        """连接 TradingView 数据源

        启动 TradingViewClient 并建立与 Node.js Bridge 的连接。

        Returns:
            连接是否成功
        """
        if TradingViewClient is None:
            logger.error("TradingView client not available, cannot connect")
            return False

        try:
            self._running = True

            # 创建 TradingViewClient 实例
            bridge_path = settings.TRADINGVIEW_BRIDGE_PATH
            self._client = TradingViewClient(bridge_path=bridge_path)

            # 启动客户端（会启动 Node.js Bridge 进程）
            await self._client.start()

            # 加载支持的符号
            self._supported_symbols = await self.load_supported_symbols()

            self._connected = self._client._running

            if self._connected:
                logger.info(
                    f"TradingView data source connected successfully. "
                    f"Supported symbols: {len(self._supported_symbols)}"
                )
            else:
                logger.error("TradingView Client failed to start")

            return self._connected

        except FileNotFoundError:
            logger.error("Node.js not installed, please install Node.js to use TradingView data source")
            self._connected = False
            return False
        except Exception as e:
            logger.error(f"Failed to connect to TradingView data source: {e}")
            self._connected = False
            return False

    async def disconnect(self) -> bool:
        """断开 TradingView 数据源连接

        关闭 TradingViewClient 并终止 Node.js Bridge 进程。

        Returns:
            断开连接是否成功
        """
        try:
            self._running = False

            if self._client:
                await self._client.end()
                logger.info("TradingView data source disconnected successfully")

            self._connected = False
            self._subscribed_source_symbols.clear()
            # self._markets.clear()

            return True

        except Exception as e:
            logger.error(f"Failed to disconnect from TradingView data source: {e}")
            return False

    async def subscribe(self, platform_symbol: str) -> bool:
        """订阅指定平台符号

        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BINANCE:BTCUSDT）

        Returns:
            订阅是否成功
        """
        if not self._client or not self._client._running:
            logger.error("Cannot subscribe: TradingView client not connected")
            return False

        try:
            # 转换为 TradingView 符号
            tv_symbol = self.symbol_mapper.to_data_source_symbol(platform_symbol)

            # 检查是否已经订阅
            if tv_symbol in self._subscribed_source_symbols:
                # 已经订阅，只需要添加平台符号映射
                self._subscribed_source_symbols[tv_symbol].add(platform_symbol)
                logger.debug(f"Already subscribed to {tv_symbol}, added platform symbol mapping")
                return True

            # 创建市场订阅
            market = await self._client.subscribe(tv_symbol, name=tv_symbol)

            # 注册数据回调
            market.on_data(self._on_quote_data)

            # 注册错误回调
            market.on_error(self._on_market_error)

            # # 存储 market 对象
            # self._markets[tv_symbol] = market

            # 添加到已订阅列表
            self._subscribed_source_symbols[tv_symbol].add(platform_symbol)

            logger.info(f"Successfully subscribed to {platform_symbol} (TradingView: {tv_symbol})")
            return True

        except Exception as e:
            logger.error(f"Error subscribing to {platform_symbol} on TradingView: {e}")
            return False

    async def _unsubscribe_source_symbol(self, source_symbol: str) -> bool:
        """取消订阅指定数据源符号

        Args:
            source_symbol: TradingView 符号（如 BINANCE:BTCUSDT）

        Returns:
            取消订阅是否成功
        """
        try:
            if self._client:
                await self._client.unsubscribe(source_symbol)
                logger.debug(f"Unsubscribed from {source_symbol} on TradingView")
                return True
            return True
        except Exception as e:
            logger.error(f"Error unsubscribing from {source_symbol} on TradingView: {e}")
            return False

    async def load_supported_symbols(self) -> Set[str]:
        """加载 TradingView 支持的所有平台符号

        从配置中加载预定义的 TradingView 符号列表，
        并转换为平台符号格式。

        Returns:
            支持的平台符号集合
        """
        try:
            # 从配置获取 TradingView 符号列表
            tv_symbols = settings.TRADINGVIEW_SYMBOLS

            # 转换为平台符号
            supported_platform_symbols = set()
            for tv_symbol in tv_symbols:
                try:
                    # 同时添加 TradingView 格式和经典平台格式
                    supported_platform_symbols.add(tv_symbol.upper())
                    platform_symbol = self.symbol_mapper.to_classic_platform_symbol(tv_symbol)
                    supported_platform_symbols.add(platform_symbol)
                except ValueError as e:
                    logger.warning(f"Failed to convert TradingView symbol {tv_symbol} to platform symbol: {e}")
                    continue

            logger.info(f"Loaded {len(supported_platform_symbols)} supported platform symbols from TradingView")
            return supported_platform_symbols

        except Exception as e:
            logger.error(f"Failed to load supported symbols from TradingView: {e}")
            return set()

    @property
    def connected(self) -> bool:
        """检查是否已连接到 TradingView

        Returns:
            是否已连接
        """
        return self._client is not None and self._client._running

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

    def _on_quote_data(self, quote_data: QuoteData) -> None:
        """处理 TradingView 报价数据

        将 QuoteData 转换为 TickerData 并调用回调函数。

        Args:
            quote_data: TradingView 报价数据
        """
        try:
            if quote_data.lp is None:
                return

            # 获取 TradingView 符号
            tv_symbol = quote_data.symbol.upper()

            # 获取该平台符号对应的所有已订阅平台符号
            platform_symbols = self._subscribed_source_symbols.get(tv_symbol, set())

            if not platform_symbols:
                logger.warning(f"Received data for unsubscribed symbol: {tv_symbol}")
                return

            # 解析价格
            price = Decimal(str(quote_data.lp))

            # 解析时间戳
            if quote_data.lp_time:
                timestamp = datetime.fromtimestamp(quote_data.lp_time, tz=timezone.utc)
            else:
                timestamp = datetime.now(timezone.utc)

            # 精度投票
            precision = self.vote_price_precision(tv_symbol, price)

            # 为每个订阅的平台符号创建 TickerData
            for platform_symbol in platform_symbols:
                ticker_data = TickerData(
                    symbol=tv_symbol,
                    platform_symbol=platform_symbol,
                    price=price,
                    timestamp=timestamp,
                    source_type=self._source_type
                )
                ticker_data.precision = precision

                # 调用回调函数
                if self._price_update_callback:
                    try:
                        result = self._price_update_callback(ticker_data)
                        # 处理异步回调
                        if asyncio.iscoroutine(result):
                            asyncio.create_task(result)
                    except Exception as e:
                        logger.error(f"Error in price update callback: {e}")

            logger.debug(f"Processed price update for {tv_symbol}: {price}")

        except Exception as e:
            logger.error(f"Error processing TradingView quote data: {e}")

    def _on_market_error(self, error: str) -> None:
        """处理市场订阅错误

        Args:
            error: 错误信息
        """
        logger.error(f"TradingView market error: {error}")
