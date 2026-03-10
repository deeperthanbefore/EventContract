import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional, List, Dict, Any

import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from config import settings
from .base_data_source import BaseDataSource, DataSourceAPIError, PriceDataUnavailableError

logger = logging.getLogger(__name__)


class TiingoService(BaseDataSource):
    """Tiingo 数据源服务
    
    封装 Tiingo API 调用，提供价格查询和 K 线获取功能。
    """

    def __init__(self):
        """初始化 TiingoService"""
        self.client = httpx.AsyncClient(
            base_url="https://api.tiingo.com",
            timeout=30.0,
            headers={"Content-Type": "application/json"}
        )
        self._supported_tiingo_symbols = set(settings.TIINGO_SYMBOLS)

    @property
    def source_type(self) -> str:
        """获取数据源类型标识"""
        return "tiingo"

    def convert_symbol(self, platform_symbol: str) -> str:
        """平台符号转换为 Tiingo 符号
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）
            
        Returns:
            Tiingo 符号（如 xauusd）
        """
        platform_symbol = platform_symbol.upper()
        # 平台: XAU/TAKER → Tiingo: xauusd
        if not platform_symbol.endswith("/TAKER"):
            # USDT转USD
            if platform_symbol.startswith("USDT") or platform_symbol.endswith("USDT"):
                return platform_symbol.replace("USDT", "USD").lower()
            return platform_symbol.lower()
        base = platform_symbol.split("/")[0].lower()
        return f"{base}usd"

    async def supports_symbol(self, source_symbol: str) -> bool:
        """判断是否支持该平台符号
        
        Args:
            source_symbol: Tiingo 符号（如 xauusd）
        Returns:
            是否支持该符号
        """
        return source_symbol in self._supported_tiingo_symbols

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, DataSourceAPIError)),
        reraise=True
    )
    async def get_current_price(self, source_symbol: str) -> Decimal:
        """获取当前市场价格（带重试机制）
        
        Args:
            source_symbol: Tiingo 格式的交易对符号，如 "xauusd"
            
        Returns:
            当前市场价格
            
        Raises:
            DataSourceAPIError: API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        """
        try:
            logger.info(f"Fetching current price for Tiingo symbol: {source_symbol}")

            response = await self.client.get(
                f"/tiingo/fx/top",
                params={
                    "tickers": source_symbol
                },
                headers={
                    'Content-Type': 'application/json',
                    'Authorization': f'Token {settings.TIINGO_API_TOKEN}'
                }
            )

            if response.status_code != 200:
                error_msg = f"Tiingo API returned status {response.status_code}"
                logger.error(f"{error_msg}: {response.text}")
                raise DataSourceAPIError(error_msg)

            data = response.json()

            if not data or len(data) == 0:
                logger.error(f"No price data found for {source_symbol}")
                raise PriceDataUnavailableError(f"Price not found for {source_symbol}")

            # 获取最新价格
            tiker_data = data[-1]
            price = Decimal(str(tiker_data['midPrice']))

            logger.info(f"Successfully fetched price for {source_symbol}: {price}")
            return price

        except httpx.HTTPError as e:
            logger.warning(f"HTTP error fetching price for {source_symbol}: {e}")
            raise DataSourceAPIError(f"HTTP error: {str(e)}") from e
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Error parsing price data for {source_symbol}: {e}")
            raise PriceDataUnavailableError(f"Invalid price data: {str(e)}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, DataSourceAPIError)),
        reraise=True
    )
    async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
        """获取指定时间（end_time）前的最新价格记录（渐进式查询）。 todo 还需要大周期测试、跨停盘期测试
        
        通常 end_time 是结算时间，即当前 K 线的开盘时间。
        我们需要获取该时间点之前的最后一个价格记录。
        采用渐进式查询策略：先查 1 天，若无则查 3 天，最后查 7 天，以平衡效率和可靠性。
        
        Args:
            source_symbol: Tiingo 格式的交易对符号，如 "xauusd"
            interval: K 线周期，如 （1m, 15m, 1h, 4h, 1d, 1w）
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

            # 将 interval 转换为 Tiingo 支持的格式
            tiingo_interval = self._convert_interval(interval)

            # 渐进式回溯天数：1天（常规），3天（周末），7天（长假）
            lookback_days_steps = [0, 1, 3, 7]

            for days in lookback_days_steps:
                start_time = end_time - timedelta(days=days)

                logger.info(
                    f"Fetching price record for {source_symbol} in range [{start_time.isoformat()}, {end_time.isoformat()}] "
                    f"(lookback={days}d, interval={interval})"
                )

                response = await self.client.get(
                    f"/tiingo/fx/{source_symbol}/prices",
                    params={
                        "resampleFreq": tiingo_interval,
                        "startDate": start_time.isoformat(),
                        "endDate": end_time.isoformat(),
                        "token": settings.TIINGO_API_TOKEN
                    }
                )

                if response.status_code != 200:
                    error_msg = f"Tiingo API returned status {response.status_code}"
                    logger.error(f"{error_msg}: {response.text}")
                    raise DataSourceAPIError(error_msg)

                klines = response.json()

                if not klines:
                    logger.info(f"No price data found in {days}d lookback for {source_symbol}, trying next step...")
                    continue
                logger.info(f"Found {len(klines)} klines in {days}d window for {source_symbol}")
                # 倒序寻找第一个时间点严格小于 end_time 的记录
                target_kline = None
                for kline in reversed(klines):
                    kline_time = datetime.fromisoformat(kline["date"].rstrip('Z'))
                    if kline_time.tzinfo is None:
                        kline_time = kline_time.replace(tzinfo=timezone.utc)

                    if kline_time < end_time:
                        target_kline = kline
                        break

                if target_kline:
                    close_price = Decimal(str(target_kline["close"]))
                    logger.info(
                        f"Successfully found price record before {end_time.isoformat()} for {source_symbol}: "
                        f"{close_price} (record date: {target_kline['date']}, found in {days}d window)"
                    )
                    return close_price
                
                logger.warning(f"Found {len(klines)} klines in {days}d window but none are before {end_time.isoformat()}")

            # 如果所有步骤都查完了还没找到
            raise PriceDataUnavailableError(
                f"No price record found strictly before {end_time.isoformat()} for {source_symbol} after 7 days lookback"
            )

        except httpx.HTTPError as e:
            logger.warning(f"HTTP error fetching kline for {source_symbol}: {e}")
            raise DataSourceAPIError(f"HTTP error: {str(e)}") from e
        except (KeyError, ValueError, TypeError, IndexError) as e:
            logger.error(f"Error parsing kline data for {source_symbol}: {e}")
            raise PriceDataUnavailableError(f"Invalid kline data: {str(e)}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, DataSourceAPIError)),
        reraise=True
    )
    async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                         start_time: Optional[datetime] = None,
                         end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """获取 K 线数据列表（带重试机制）
        
        Args:
            source_symbol: Tiingo 格式的交易对符号，如 "xauusd"
            interval: K 线周期，如 "1min", "5min", "1h", "4h", "1d"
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
        
        Raises:
            DataSourceAPIError: API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        """
        try:
            logger.info(
                f"Fetching klines for {source_symbol}, interval={interval}, limit={limit}"
            )

            # 将 interval 转换为 Tiingo 支持的格式
            tiingo_interval = self._convert_interval(interval)

            # 确定结束时间，默认为当前时间
            if not end_time:
                end_time = datetime.now(timezone.utc)
            elif end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=timezone.utc)

            # 如果未提供开始时间，根据 limit 和 interval 计算默认开始时间
            # 增加 20% 的余量以确保能获取到足够的 K 线
            if not start_time:
                interval_ms = self._get_interval_ms(tiingo_interval)
                # 计算需要的总时长（毫秒）
                total_duration_ms = limit * interval_ms * 1.2
                start_time = end_time - timedelta(milliseconds=total_duration_ms)
            elif start_time.tzinfo is None:
                start_time = start_time.replace(tzinfo=timezone.utc)

            # 构建请求参数
            params = {
                "resampleFreq": tiingo_interval,
                "limit": min(limit, 1000),  # Tiingo API 最大限制 1000
                "token": settings.TIINGO_API_TOKEN,
                "startDate": start_time.isoformat(),
                "endDate": end_time.isoformat()
            }

            response = await self.client.get(f"/tiingo/fx/{source_symbol}/prices", params=params)

            if response.status_code != 200:
                error_msg = f"Tiingo API returned status {response.status_code}"
                logger.error(f"{error_msg}: {response.text}")
                raise DataSourceAPIError(error_msg)

            raw_klines: list[dict] = response.json()

            if not raw_klines:
                logger.warning(f"No kline data found for {source_symbol}")
                return []

            # 转换为统一的 K 线格式
            klines = []
            while raw_klines:
                kline = raw_klines.pop()
                # 解析时间戳
                date_str = kline["date"]
                timestamp = datetime.fromisoformat(date_str.rstrip('Z'))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                # 时间范围二次筛选
                if (start_time and timestamp < start_time) or (end_time and timestamp > end_time):
                    continue
                # 转换为毫秒时间戳
                open_time = int(timestamp.timestamp() * 1000)
                close_time = open_time + self._get_interval_ms(tiingo_interval) - 1

                klines.insert(0, {
                    "open_time": open_time,
                    "open": str(kline["open"]),
                    "high": str(kline["high"]),
                    "low": str(kline["low"]),
                    "close": str(kline["close"]),
                    "volume": str(kline.get("volume", 0)),
                    "close_time": close_time,
                    # Tiingo API 不提供以下字段，设为默认值
                    "quote_volume": "0",
                    "trades": 0,
                    "taker_buy_volume": "0",
                    "taker_buy_quote_volume": "0"
                })
                if len(klines) >= limit:
                    break

            logger.info(f"Successfully fetched {len(klines)} klines for {source_symbol}")
            return klines

        except httpx.HTTPError as e:
            logger.warning(f"HTTP error fetching klines for {source_symbol}: {e}")
            raise DataSourceAPIError(f"HTTP error: {str(e)}") from e
        except (KeyError, ValueError, TypeError, IndexError) as e:
            logger.error(f"Error parsing klines data for {source_symbol}: {e}")
            raise PriceDataUnavailableError(f"Invalid klines data: {str(e)}") from e

    @staticmethod
    def _convert_interval(interval: str) -> str:
        """将通用 K 线周期转换为 Tiingo 支持的格式
        
        Args:
            interval: 通用 K 线周期（如 "1m", "5m", "1h", "4h", "1d"）
            
        Returns:
            Tiingo 支持的周期格式（如 "1min", "5min", "1hour", "4hour", "1day"）
        """
        interval_map = {
            "1m": "1min",
            "5m": "5min",
            "15m": "15min",
            "30m": "30min",
            "1h": "1hour",
            "2h": "2hour",
            "4h": "4hour",
            "6h": "6hour",
            "12h": "12hour",
            "1d": "1day",
            "1w": "1week"
        }

        if interval not in interval_map:
            raise ValueError(f"Unsupported interval: {interval}")

        return interval_map[interval]

    @staticmethod
    def _get_interval_ms(tiingo_interval: str) -> int:
        """获取 Tiingo 周期对应的毫秒数
        
        Args:
            tiingo_interval: Tiingo 周期格式（如 "1min", "1hour", "1day"）
            
        Returns:
            毫秒数
        """
        # Tiingo 周期对应的毫秒数
        interval_ms_map = {
            "1min": 60 * 1000,
            "5min": 5 * 60 * 1000,
            "15min": 15 * 60 * 1000,
            "30min": 30 * 60 * 1000,
            "1hour": 60 * 60 * 1000,
            "2hour": 2 * 60 * 60 * 1000,
            "4hour": 4 * 60 * 60 * 1000,
            "6hour": 6 * 60 * 60 * 1000,
            "12hour": 12 * 60 * 60 * 1000,
            "1day": 24 * 60 * 60 * 1000,
            "1week": 7 * 24 * 60 * 60 * 1000
        }

        return interval_ms_map.get(tiingo_interval, 60 * 1000)  # 默认 1 分钟

    async def close(self):
        """关闭 HTTP 客户端"""
        await self.client.aclose()
