"""
币安服务模块

封装币安 API 调用，提供价格查询和价格快照创建功能
"""
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any, Set
import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from config import settings
from .base_data_source import BaseDataSource, DataSourceAPIError, PriceDataUnavailableError

# 配置日志
logger = logging.getLogger(__name__)


class BinanceService(BaseDataSource):
    """
    币安服务类
    
    提供币安 API 交互功能，包括：
    - 交易对符号格式转换
    - 获取当前市场价格
    - 获取 K 线收盘价
    - 创建价格快照记录
    """

    def __init__(self):
        """初始化币安服务"""
        self.client = httpx.AsyncClient(
            base_url=settings.BINANCE_API_BASE_URL,
            timeout=30.0,  # 超时设置为30秒
            headers={"Content-Type": "application/json"}
        )
        self._supported_bn_symbols = set()

    @property
    def source_type(self) -> str:
        """获取数据源类型标识"""
        return "binance"

    async def close(self):
        """关闭 HTTP 客户端"""
        await self.client.aclose()

    def convert_symbol(self, platform_symbol: str) -> str:
        """
        将平台符号转换为币安格式
        
        Args:
            platform_symbol: 平台符号，如 BTC/TAKER、BTCUSDT、XAUUSD
        
        Returns:
            币安格式的交易对符号，如 "BTCUSDT"
        """
        # 将平台的 TAKER 报价币种转换为 Binance 的 USDT
        symbol = platform_symbol.upper()
        if symbol.endswith("/TAKER"):
            symbol = symbol.replace("/TAKER", "/USDT")
        return symbol.replace("/", "")

    async def supports_symbol(self, source_symbol: str) -> bool:
        """
        判断数据源是否支持该平台符号
        
        Args:
            source_symbol: 数据源特定的符号格式
        Returns:
            是否支持该符号
        """
        # Binance 主要支持加密货币符号
        try:
            return source_symbol in (await self._get_supported_bn_symbols())
        except Exception:
            return False

    async def _get_supported_bn_symbols(self) -> Set[str]:
        """加载币安支持的所有平台符号

        通过调用币安 API 获取支持的交易对列表，转换为平台符号。

        Returns:
            支持的平台符号集合
        """
        if not self._supported_bn_symbols:
            try:
                url = f"{settings.BINANCE_API_BASE_URL}/fapi/v1/exchangeInfo"
                logger.info(f"Loading exchange info from {url}")
                response = await self.client.get(url)
                response.raise_for_status()

                data = response.json()
                symbols = data.get("symbols", [])
                for symbol_info in symbols:
                    symbol = symbol_info.get("symbol", "")
                    # 只缓存 USDT 交易对
                    if not symbol.endswith("USDT"):
                        continue
                    self._supported_bn_symbols.add(symbol)

                logger.info(f"Loaded {len(self._supported_bn_symbols)} supported symbols from Binance")
            except Exception as e:
                logger.error(f"Failed to load supported symbols from Binance: {e}")
                return set()
        return self._supported_bn_symbols

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, DataSourceAPIError)),
        reraise=True
    )
    async def get_current_price(self, source_symbol: str) -> Decimal:
        """
        获取当前市场价格（带重试机制）
        
        Args:
            source_symbol: 币安格式的交易对符号，如 "BTCUSDT"
        
        Returns:
            Decimal: 当前市场价格
        
        Raises:
            DataSourceAPIError: 币安 API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        
        Note:
            使用 tenacity 库实现重试机制：
            - 最多重试 3 次
            - 指数退避策略（1s, 2s, 4s...最多 10s）
            - 仅在 HTTP 错误或 API 错误时重试
        """
        try:
            logger.info(f"Fetching current price for {source_symbol}")

            response = await self.client.get(
                "/fapi/v1/ticker/price",
                params={"symbol": source_symbol}
            )

            if response.status_code != 200:
                error_msg = f"Binance API returned status {response.status_code}"
                logger.error(f"{error_msg}: {response.text}")
                raise DataSourceAPIError(error_msg)

            data = response.json()

            if "price" not in data:
                logger.error(f"Price data not found in response: {data}")
                raise PriceDataUnavailableError(f"Price not found for {source_symbol}")

            price = Decimal(str(data["price"]))
            logger.info(f"Successfully fetched price for {source_symbol}: {price}")

            return price

        except httpx.HTTPError as e:
            logger.warning(
                f"HTTP error fetching price for {source_symbol}: {e}",
                extra={
                    "symbol": source_symbol,
                    "error_type": type(e).__name__,
                    "service": "binance"
                }
            )
            raise DataSourceAPIError(f"HTTP error: {str(e)}") from e
        except (KeyError, ValueError, TypeError) as e:
            logger.error(
                f"Error parsing price data for {source_symbol}: {e}",
                extra={
                    "symbol": source_symbol,
                    "error_type": type(e).__name__,
                    "service": "binance"
                }
            )
            raise PriceDataUnavailableError(f"Invalid price data: {str(e)}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, DataSourceAPIError)),
        reraise=True
    )
    async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
        """
        获取前一根 K 线收盘价（带重试机制）
        
        Args:
            source_symbol: 币安格式的交易对符号，如 "BTCUSDT"
            interval: K 线周期，如 "1m", "15m", "1h", "4h", "1d", "1w"
            end_time: 结束时间（UTC），获取该时间之前最近一根 K 线的收盘价
        
        Returns:
            Decimal: K 线收盘价
        
        Raises:
            DataSourceAPIError: 币安 API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        
        Note:
            - 使用币安 K 线接口获取历史数据
            - end_time 应该是 UTC 时间
            - 返回 end_time 之前最近一根完整 K 线的收盘价
        """
        try:
            # 将 end_time 转换为毫秒时间戳
            end_timestamp = int(end_time.timestamp() * 1000)

            logger.info(
                f"Fetching kline close price for {source_symbol}, "
                f"interval={interval}, end_time={end_time.isoformat()}"
            )

            # 获取最近的 2 根 K 线（确保有数据）
            response = await self.client.get(
                "/fapi/v1/klines",
                params={
                    "symbol": source_symbol,
                    "interval": interval,
                    "endTime": end_timestamp,
                    "limit": 2
                }
            )

            if response.status_code != 200:
                error_msg = f"Binance API returned status {response.status_code}"
                logger.error(f"{error_msg}: {response.text}")
                raise DataSourceAPIError(error_msg)

            klines = response.json()

            if not klines or len(klines) == 0:
                logger.error(f"No kline data found for {source_symbol}")
                raise PriceDataUnavailableError(
                    f"No kline data found for {source_symbol} at {end_time.isoformat()}"
                )

            # 获取最后一根 K 线（最接近 end_time 的完整 K 线）
            prev_kline = klines[-1]
            for kline in klines[::-1]:
                if kline[0] < end_timestamp:
                    prev_kline = kline
                    break
            # K 线数据格式：
            # [
            #   开盘时间, 开盘价, 最高价, 最低价, 收盘价, 成交量,
            #   收盘时间, 成交额, 成交笔数, 主动买入成交量, 主动买入成交额, 忽略
            # ]
            close_price = Decimal(str(prev_kline[4]))

            logger.info(
                f"Successfully fetched kline close price for {source_symbol}: {close_price}"
            )

            return close_price

        except httpx.HTTPError as e:
            logger.warning(
                f"HTTP error fetching kline for {source_symbol}: {e}",
                extra={
                    "symbol": source_symbol,
                    "interval": interval,
                    "end_time": end_time.isoformat(),
                    "error_type": type(e).__name__,
                    "service": "binance"
                }
            )
            raise DataSourceAPIError(f"HTTP error: {str(e)}") from e
        except (KeyError, ValueError, TypeError, IndexError) as e:
            logger.error(
                f"Error parsing kline data for {source_symbol}: {e}",
                extra={
                    "symbol": source_symbol,
                    "interval": interval,
                    "end_time": end_time.isoformat(),
                    "error_type": type(e).__name__,
                    "service": "binance"
                }
            )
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
        """
        获取 K 线数据列表（带重试机制）
        
        Args:
            source_symbol: 币安格式的交易对符号，如 "BTCUSDT"
            interval: K 线周期，如 "1m", "5m", "15m", "1h", "4h", "1d"
            limit: 返回的 K 线数量，默认 500，最大 1000
            start_time: 开始时间（UTC，可选）
            end_time: 结束时间（UTC，可选）
        
        Returns:
            List[Dict[str, Any]]: K 线数据列表，每个元素包含：
                - open_time: 开盘时间（毫秒时间戳）
                - open: 开盘价
                - high: 最高价
                - low: 最低价
                - close: 收盘价
                - volume: 成交量
                - close_time: 收盘时间（毫秒时间戳）
                - quote_volume: 成交额
                - trades: 成交笔数
                - taker_buy_volume: 主动买入成交量
                - taker_buy_quote_volume: 主动买入成交额
        
        Raises:
            DataSourceAPIError: 币安 API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        
        Note:
            - 使用币安 K 线接口获取历史数据
            - 返回的数据按时间升序排列
            - 支持的时间间隔：1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 3d, 1w, 1M
        """
        try:
            logger.info(
                f"Fetching klines for {source_symbol}, interval={interval}, limit={limit}"
            )

            # 构建请求参数
            params = {
                "symbol": source_symbol,
                "interval": interval,
                "limit": min(limit, 1000)  # 币安 API 最大限制 1000
            }

            if start_time:
                params["startTime"] = int(start_time.timestamp() * 1000)
            if end_time:
                params["endTime"] = int(end_time.timestamp() * 1000)

            response = await self.client.get("/fapi/v1/klines", params=params)

            if response.status_code != 200:
                error_msg = f"Binance API returned status {response.status_code}"
                logger.error(f"{error_msg}: {response.text}")
                raise DataSourceAPIError(error_msg)

            raw_klines = response.json()

            if not raw_klines:
                logger.warning(f"No kline data found for {source_symbol}")
                return []

            # 转换为结构化数据
            # K 线数据格式：
            # [
            #   开盘时间, 开盘价, 最高价, 最低价, 收盘价, 成交量,
            #   收盘时间, 成交额, 成交笔数, 主动买入成交量, 主动买入成交额, 忽略
            # ]
            klines = []
            for kline in raw_klines:
                klines.append({
                    "open_time": kline[0],
                    "open": kline[1],
                    "high": kline[2],
                    "low": kline[3],
                    "close": kline[4],
                    "volume": kline[5],
                    "close_time": kline[6],
                    "quote_volume": kline[7],
                    "trades": kline[8],
                    "taker_buy_volume": kline[9],
                    "taker_buy_quote_volume": kline[10]
                })

            logger.info(f"Successfully fetched {len(klines)} klines for {source_symbol}")

            return klines

        except httpx.HTTPError as e:
            logger.warning(
                f"HTTP error fetching klines for {source_symbol}: {e}",
                extra={
                    "symbol": source_symbol,
                    "interval": interval,
                    "error_type": type(e).__name__,
                    "service": "binance"
                }
            )
            raise DataSourceAPIError(f"HTTP error: {str(e)}") from e
        except (KeyError, ValueError, TypeError, IndexError) as e:
            logger.error(
                f"Error parsing klines data for {source_symbol}: {e}",
                extra={
                    "symbol": source_symbol,
                    "interval": interval,
                    "error_type": type(e).__name__,
                    "service": "binance"
                }
            )
            raise PriceDataUnavailableError(f"Invalid klines data: {str(e)}") from e
# todo 418限频处理