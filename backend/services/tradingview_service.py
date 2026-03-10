"""
TradingView 数据源服务模块

封装 TradingView API 调用，通过 Node.js Bridge 获取价格查询和 K 线数据。
"""
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from config import settings
from .base_data_source import BaseDataSource, DataSourceAPIError, PriceDataUnavailableError

# 导入 TradingView 客户端
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'tradingview_api_py'))
from tradingview_client import TradingViewClient

logger = logging.getLogger(__name__)


class TradingViewService(BaseDataSource):
    """TradingView 数据源服务

    封装 TradingView API 调用，通过 Node.js Bridge 提供价格查询和 K 线获取功能。
    """

    def __init__(self):
        """初始化 TradingViewService"""
        self._client: Optional[TradingViewClient] = None
        self._supported_symbols = set(settings.TRADINGVIEW_SYMBOLS)

    @property
    def source_type(self) -> str:
        """获取数据源类型标识"""
        return "tradingview"

    async def _ensure_client(self) -> TradingViewClient:
        """确保客户端已启动

        Returns:
            TradingViewClient: 客户端实例
        """
        if self._client is None:
            self._client = TradingViewClient()
            await self._client.start()
        return self._client

    def convert_symbol(self, platform_symbol: str) -> str:
        """将平台符号转换为 TradingView 格式

        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、ETH/TAKER）

        Returns:
            TradingView 符号（如 BINANCE:BTCUSDT、BINANCE:ETHUSDT）
        """
        platform_symbol = platform_symbol.upper()

        # 处理 /TAKER 格式
        if '/' in platform_symbol:
            base = platform_symbol.split('/')[0]
            return f"BINANCE:{base}USDT"

        return platform_symbol

    async def supports_symbol(self, source_symbol: str) -> bool:
        """判断数据源是否支持该平台符号

        Args:
            source_symbol: TradingView 格式的符号（如 BINANCE:BTCUSDT）

        Returns:
            是否支持该符号
        """
        # 提取交易对部分（去掉交易所前缀）
        if ':' in source_symbol:
            pair = source_symbol.split(':')[1]
        else:
            pair = source_symbol

        return pair in self._supported_symbols

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True
    )
    async def get_current_price(self, source_symbol: str) -> Decimal:
        """获取当前市场价格（带重试机制）

        Args:
            source_symbol: TradingView 格式的符号，如 "BINANCE:BTCUSDT"

        Returns:
            当前市场价格

        Raises:
            DataSourceAPIError: API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        """
        try:
            logger.info(f"Fetching current price for TradingView symbol: {source_symbol}")

            client = await self._ensure_client()

            # 获取最新 1 根 K 线（1分钟周期）
            klines = await client.get_klines(
                symbol=source_symbol,
                timeframe='1',
                range=1
            )

            if not klines or len(klines) == 0:
                logger.error(f"No price data found for {source_symbol}")
                raise PriceDataUnavailableError(f"Price not found for {source_symbol}")

            # 获取最新价格（最后一根 K 线的收盘价）
            latest_kline = klines[-1]
            price = Decimal(str(latest_kline['close']))

            logger.info(f"Successfully fetched price for {source_symbol}: {price}")
            return price
        except (PriceDataUnavailableError, DataSourceAPIError):
            raise
        except Exception as e:
            logger.error(f"Error fetching current price for {source_symbol}: {e}")
            raise DataSourceAPIError(f"Error fetching current price: {str(e)}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True
    )
    async def get_prev_kline_close_price(
            self,
            source_symbol: str,
            interval: str,
            end_time: datetime
    ) -> Decimal:
        """获取指定时间前的最新价格记录（渐进式查询）

        Args:
            source_symbol: TradingView 格式的符号，如 "BINANCE:BTCUSDT"
            interval: K 线周期，如 "1m", "15m", "1h", "4h", "1d", "1w" todo 并非所有市场都支持所有interval，例如NKY仅支持1D及以上
            end_time: 结算时间（UTC）

        Returns:
            end_time 前的最新价格记录（收盘价）

        Raises:
            DataSourceAPIError: API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        """
        try:
            # 确保 end_time 是 UTC
            if end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=timezone.utc)

            # 将 interval 转换为 TradingView 支持的格式
            tv_interval = self._convert_interval(interval)

            # 将 end_time 转换为 Unix 时间戳（秒）
            end_timestamp = int(end_time.timestamp())

            logger.info(
                f"Fetching price record for {source_symbol} before {end_time.isoformat()} "
                f"(interval={interval}, tv_interval={tv_interval})"
            )

            client = await self._ensure_client()

            # 获取多根 K 线以确保能找到 end_time 前的数据
            # 根据周期调整获取数量
            range_size = min(500, self._get_range_size_for_interval(interval))

            klines = await client.get_klines(
                symbol=source_symbol,
                timeframe=tv_interval,
                range=range_size,
                to=end_timestamp
            )

            if not klines or len(klines) == 0:
                logger.error(f"No price data found for {source_symbol}")
                raise PriceDataUnavailableError(
                    f"No price data found for {source_symbol} before {end_time.isoformat()}"
                )

            # 查找最后一个时间点严格小于 end_time 的记录
            # klines 已经按时间正序排列
            target_kline = None
            for kline in klines:
                kline_time = datetime.fromtimestamp(kline['time'], tz=timezone.utc)
                if kline_time < end_time:
                    target_kline = kline
                else:
                    break

            if target_kline:
                close_price = Decimal(str(target_kline['close']))
                logger.info(
                    f"Successfully found price record before {end_time.isoformat()} for {source_symbol}: "
                    f"{close_price} (record time: {target_kline['time']})"
                )
                return close_price

            raise PriceDataUnavailableError(
                f"No price record found strictly before {end_time.isoformat()} for {source_symbol}"
            )

        except (PriceDataUnavailableError, DataSourceAPIError):
            raise
        except Exception as e:
            logger.error(f"Error fetching kline close price for {source_symbol}: {e}")
            raise DataSourceAPIError(f"Error fetching kline close price: {str(e)}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True
    )
    async def get_klines(
            self,
            source_symbol: str,
            interval: str,
            limit: int = 500,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """获取 K 线数据列表（带重试机制）

        Args:
            source_symbol: TradingView 格式的符号，如 "BINANCE:BTCUSDT"
            interval: K 线周期，如 "1m", "5m", "1h", "4h", "1d"
            limit: 返回的 K 线数量，默认 500
            start_time: 开始时间（UTC，可选）
            end_time: 结束时间（UTC，可选）

        Returns:
            K 线数据列表，每个元素包含：
                - open_time: 开盘时间（毫秒时间戳）
                - open: 开盘价
                - high: 最高价
                - low: 最低价
                - close: 收盘价
                - volume: 成交量
                - close_time: 收盘时间（毫秒时间戳）
                - quote_volume: 成交额（TradingView 不提供，设为 "0"）
                - trades: 成交笔数（TradingView 不提供，设为 0）
                - taker_buy_volume: 主动买入成交量（TradingView 不提供，设为 "0"）
                - taker_buy_quote_volume: 主动买入成交额（TradingView 不提供，设为 "0"）

        Raises:
            DataSourceAPIError: API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        """
        try:
            logger.info(
                f"Fetching klines for {source_symbol}, interval={interval}, limit={limit}"
            )

            # 将 interval 转换为 TradingView 支持的格式
            tv_interval = self._convert_interval(interval)

            client = await self._ensure_client()

            # 确定结束时间，默认为当前时间
            if end_time:
                if end_time.tzinfo is None:
                    end_time = end_time.replace(tzinfo=timezone.utc)
                to_timestamp = int(end_time.timestamp())
            else:
                to_timestamp = None

            # 获取 K 线数据
            # 注意：TradingView API 不支持精确的时间范围查询，只能使用 to 和 range
            # 如果有时间范围筛选，多获取一些数据以保证筛选后仍有足够数量
            fetch_limit = limit * 2 if (start_time or end_time) else limit
            raw_klines = await client.get_klines(
                symbol=source_symbol,
                timeframe=tv_interval,
                range=fetch_limit,
                to=to_timestamp
            )

            if not raw_klines:
                logger.warning(f"No kline data found for {source_symbol}")
                return []

            # 转换为统一的 K 线格式
            # 注意：raw_klines 是按时间升序排列的（旧 -> 新）
            # 为了获取最新的 K 线，需要从后面截取
            klines = []
            interval_ms = self._get_interval_ms(interval)

            # 先从 raw_klines 截取最后 limit 根（最新的），保证获取到的是最新数据
            # 然后再进行时间范围筛选
            recent_klines = raw_klines[-limit:] if len(raw_klines) > limit else raw_klines
            logger.debug(f"从 {len(raw_klines)} 根K线中截取最新的 {len(recent_klines)} 根进行处理")

            for kline in recent_klines:
                kline_time = datetime.fromtimestamp(kline['time'], tz=timezone.utc)

                # 时间范围筛选
                if start_time and kline_time < start_time:
                    continue
                if end_time and kline_time > end_time:
                    continue

                # 转换为毫秒时间戳
                open_time = int(kline['time'] * 1000)
                close_time = open_time + interval_ms - 1

                klines.append({
                    "open_time": open_time,
                    "open": str(kline['open']),
                    "high": str(kline['high']),
                    "low": str(kline['low']),
                    "close": str(kline['close']),
                    "volume": str(kline['volume']),
                    "close_time": close_time,
                    # TradingView API 不提供以下字段，设为默认值
                    "quote_volume": "0",
                    "trades": 0,
                    "taker_buy_volume": "0",
                    "taker_buy_quote_volume": "0"
                })

            logger.info(f"Successfully fetched {len(klines)} klines for {source_symbol} (from {len(raw_klines)} raw klines)")
            return klines

        except Exception as e:
            logger.error(f"Error fetching klines for {source_symbol}: {e}")
            raise DataSourceAPIError(f"Error fetching klines: {str(e)}") from e

    @staticmethod
    def _convert_interval(interval: str) -> str:
        """将通用 K 线周期转换为 TradingView 支持的格式

        Args:
            interval: 通用 K 线周期（如 "1m", "5m", "1h", "4h", "1d"）

        Returns:
            TradingView 支持的周期格式（如 "1", "5", "60", "240", "D"）
        """
        interval_map = {
            "1m": "1",
            "3m": "3",
            "5m": "5",
            "15m": "15",
            "30m": "30",
            "1h": "60",
            "2h": "120",
            "4h": "240",
            "6h": "360",
            "8h": "480",
            "12h": "720",
            "1d": "D",
            "3d": "3D",
            "1w": "W",
            "1M": "M"
        }

        if interval not in interval_map:
            raise ValueError(f"Unsupported interval: {interval}")

        return interval_map[interval]

    @staticmethod
    def _get_interval_ms(interval: str) -> int:
        """获取周期对应的毫秒数

        Args:
            interval: 通用 K 线周期（如 "1m", "1h", "1d"）

        Returns:
            毫秒数
        """
        interval_ms_map = {
            "1m": 60 * 1000,
            "3m": 3 * 60 * 1000,
            "5m": 5 * 60 * 1000,
            "15m": 15 * 60 * 1000,
            "30m": 30 * 60 * 1000,
            "1h": 60 * 60 * 1000,
            "2h": 2 * 60 * 60 * 1000,
            "4h": 4 * 60 * 60 * 1000,
            "6h": 6 * 60 * 60 * 1000,
            "8h": 8 * 60 * 60 * 1000,
            "12h": 12 * 60 * 60 * 1000,
            "1d": 24 * 60 * 60 * 1000,
            "3d": 3 * 24 * 60 * 60 * 1000,
            "1w": 7 * 24 * 60 * 60 * 1000,
            "1M": 30 * 24 * 60 * 60 * 1000
        }

        return interval_ms_map.get(interval, 60 * 1000)  # 默认 1 分钟

    @staticmethod
    def _get_range_size_for_interval(interval: str) -> int:
        """根据周期获取合理的查询范围

        Args:
            interval: K 线周期

        Returns:
            查询范围大小
        """
        # 对于大周期，需要更小的范围以避免获取太多数据
        large_intervals = ["1d", "3d", "1w", "1M"]
        if interval in large_intervals:
            return 100
        return 500

    async def close(self):
        """关闭客户端"""
        if self._client:
            await self._client.end()
            self._client = None
        logger.info("TradingView Service 已关闭")
