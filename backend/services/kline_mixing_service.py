"""
K 线混合服务模块

将数据源原始 K 线数据与 price_snapshots 表中的价格记录进行融合。

需求：2.1-2.6, 3.1-3.10, 6.2-6.3
"""
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Dict, Any
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from services.price_service import PriceService

logger = logging.getLogger(__name__)

# 目标 source 类型 - 用于查询 price_snapshots 表
# Requirements: 2.4
TARGET_SOURCES = (
    'PRICE_ENGINE_MIXED',
    'PRICE_ENGINE_BACKFILL',
    'PRICE_ENGINE_TAIL_FILL'
)


class KlineMixingService:
    """
    K 线混合服务
    
    将数据源原始 K 线数据与 PostgreSQL price_snapshots 表中的价格记录进行融合，
    为用户提供反映价格目标影响的 K 线图表数据。
    """

    async def get_mixed_klines(
            self,
            session: AsyncSession,
            symbol: str,
            limit: int = 500
    ) -> List[Dict[str, Any]]:
        """
        获取混合后的 K 线数据
        
        Args:
            session: 数据库会话
            symbol: 市场符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）
            limit: K 线数量
        
        Returns:
            混合后的 K 线数据列表
        
        Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6
        """
        # 1. 从数据源获取原始 K 线数据 (Requirement 2.2)
        org_klines = await (await PriceService.create_instance()).get_klines(
            symbol=symbol,
            interval="1m",
            limit=limit
        )

        if not org_klines:
            return []

        # 2. 计算时间范围 (Requirement 2.3)
        first_open_time = org_klines[0]["open_time"]
        last_close_time = org_klines[-1]["close_time"]

        # 3. 查询 price_snapshots (Requirement 2.4)
        snapshots = await self._query_price_snapshots(
            session=session,
            symbol=symbol,
            start_time=first_open_time,
            end_time=last_close_time
        )

        # 4. 按分钟分组 snapshots
        snapshots_by_minute = self._group_by_minute(snapshots)

        # 5. 合成 K 线 (Requirement 2.5, 2.6)
        mixed_klines = []
        for kline in org_klines:
            open_time = kline["open_time"]
            minute_key = self._get_minute_key(open_time)

            if minute_key in snapshots_by_minute:
                # 该分钟有价格记录，使用记录合成 OHLC (Requirement 2.5)
                mixed_kline = self._synthesize_kline(
                    kline, snapshots_by_minute[minute_key]
                )
            else:
                # 该分钟无价格记录，使用原始 K 线 (Requirement 2.6)
                mixed_kline = kline

            mixed_klines.append(mixed_kline)

        return mixed_klines

    @staticmethod
    async def _query_price_snapshots(
            session: AsyncSession,
            symbol: str,
            start_time: int,
            end_time: int
    ) -> List[Dict[str, Any]]:
        """
        查询 price_snapshots 表
        
        Args:
            session: 数据库会话
            symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
            start_time: 开始时间（毫秒时间戳）
            end_time: 结束时间（毫秒时间戳）
        
        Returns:
            价格快照记录列表
        
        Requirements: 2.4, 6.2, 6.3
        """
        # 使用条件 source IN ('PRICE_ENGINE_MIXED', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')
        # 限制查询结果为 10000 条 (Requirement 6.2)
        query = text("""
                     SELECT symbol, price, real_price, source, timestamp
                     FROM price_snapshots
                     WHERE symbol = :symbol
                       AND source IN ('PRICE_ENGINE_MIXED'
                         , 'PRICE_ENGINE_BACKFILL'
                         , 'PRICE_ENGINE_TAIL_FILL')
                       AND timestamp >= to_timestamp(:start_time / 1000.0)
                       AND timestamp
                         < to_timestamp(:end_time / 1000.0)
                     ORDER BY timestamp ASC
                         LIMIT 10000
                     """)

        result = await session.execute(query, {
            "symbol": symbol,
            "start_time": start_time,
            "end_time": end_time
        })

        rows = result.fetchall()

        # 超过限制时记录警告日志 (Requirement 6.3)
        if len(rows) >= 10000:
            logger.warning(
                f"Price snapshots query hit limit (10000) for {symbol}, "
                f"time range: {start_time} - {end_time}"
            )

        return [
            {
                "symbol": row.symbol,
                "price": row.price,
                "real_price": row.real_price,
                "source": row.source,
                "timestamp": row.timestamp
            }
            for row in rows
        ]

    def _group_by_minute(self, snapshots: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        按分钟分组价格快照
        
        Args:
            snapshots: 价格快照列表
        
        Returns:
            按分钟键分组的字典
        """
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for snapshot in snapshots:
            minute_key = self._get_minute_key_from_datetime(snapshot["timestamp"])
            if minute_key not in grouped:
                grouped[minute_key] = []
            grouped[minute_key].append(snapshot)
        return grouped

    def _get_minute_key(self, timestamp_ms: int) -> str:
        """
        从毫秒时间戳获取分钟键
        
        Args:
            timestamp_ms: 毫秒时间戳
        
        Returns:
            分钟键字符串（格式：YYYY-MM-DD HH:MM）
        """
        dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M")

    def _get_minute_key_from_datetime(self, dt: datetime) -> str:
        """
        从 datetime 获取分钟键
        
        Args:
            dt: datetime 对象
        
        Returns:
            分钟键字符串（格式：YYYY-MM-DD HH:MM）
        """
        # 确保使用 UTC 时区
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M")

    def _synthesize_kline(
            self,
            original_kline: Dict[str, Any],
            snapshots: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        使用价格记录合成 K 线
        
        OHLC 计算规则 (Requirements 3.1-3.10):
        - Open: 第一条记录的 price (Requirement 3.5)
        - Close: 最后一条记录的 price (Requirement 3.6)
        - High: 所有记录 price 的最大值 (Requirement 3.7)
        - Low: 所有记录 price 的最小值 (Requirement 3.8)
        - Volume: 使用数据源原始成交量 (Requirement 3.9)
        
        Args:
            original_kline: 数据源原始 K 线数据
            snapshots: 该分钟内的价格快照列表（已按时间排序）
        
        Returns:
            合成后的 K 线数据
        """
        # 提取所有价格
        prices = [Decimal(str(s["price"])) for s in snapshots]

        return {
            "open_time": original_kline["open_time"],
            "open": str(prices[0]),  # 第一条记录的 price
            "high": str(max(prices)),  # 所有记录 price 的最大值
            "low": str(min(prices)),  # 所有记录 price 的最小值
            "close": str(prices[-1]),  # 最后一条记录的 price
            "volume": original_kline["volume"],  # 使用数据源原始成交量
            "close_time": original_kline["close_time"],
            "quote_volume": original_kline["quote_volume"],
            "trades": original_kline["trades"],
            "taker_buy_volume": original_kline["taker_buy_volume"],
            "taker_buy_quote_volume": original_kline["taker_buy_quote_volume"]
        }


# 全局服务实例
kline_mixing_service = KlineMixingService()
