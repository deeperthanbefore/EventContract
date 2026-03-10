"""
精度服务模块

提供价格精度校准功能，根据 coin_info 表的 decimal_precision 字段校准价格。
"""
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Dict
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.coin_info import CoinInfo

logger = logging.getLogger(__name__)


class PrecisionService:
    """
    精度服务（单例模式）
    
    提供价格精度校准功能，根据 coin_info 表的 decimal_precision 字段校准价格。
    decimal_precision 值为负数，-1表示小数点后1位，-2表示小数点后2位，依此类推。
    """

    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """初始化精度服务（仅首次调用时执行）"""
        if PrecisionService._initialized:
            return
        PrecisionService._initialized = True

        # 精度缓存：{symbol: (precision, expire_time)}
        self._precision_cache: Dict[str, tuple[Optional[int], datetime]] = {}
        # 缓存锁，防止并发加载
        self._cache_lock = asyncio.Lock()
        # 缓存过期时间（秒）
        self._cache_ttl: int = 3600  # 1小时

    async def get_precision(self, db: AsyncSession, symbol: str) -> Optional[int]:
        """
        获取指定交易对的精度。
        
        优先从缓存获取，缓存过期或不存在时从数据库获取。
        
        Args:
            db: 数据库会话
            symbol: 交易对符号
            
        Returns:
            精度值，-1表示1位小数，-2表示2位小数，依此类推；
            如果不存在或获取失败返回None
        """
        # 1. 检查缓存
        now = datetime.now(timezone.utc)
        if symbol in self._precision_cache:
            precision, expire_time = self._precision_cache[symbol]
            if now < expire_time:
                # 缓存未过期
                logger.debug(f"从缓存获取精度: {symbol} -> {precision}")
                return precision
            # 缓存已过期，删除
            del self._precision_cache[symbol]
            logger.debug(f"缓存精度已过期: {symbol}")

        # 2. 从数据库获取
        async with self._cache_lock:
            # 双重检查锁定
            if symbol in self._precision_cache:
                precision, expire_time = self._precision_cache[symbol]
                if now < expire_time:
                    logger.debug(f"从缓存获取精度（双重检查）: {symbol} -> {precision}")
                    return precision

            logger.debug(f"从数据库获取精度: {symbol}")
            try:
                # 查询 coin_info 表
                result = await db.execute(
                    select(CoinInfo.decimal_precision)
                    .where(CoinInfo.symbol == symbol)
                )
                precision = result.scalar_one_or_none()

                # 更新缓存
                expire_time = now + timedelta(seconds=self._cache_ttl)
                self._precision_cache[symbol] = (precision, expire_time)

                logger.debug(f"从数据库获取到精度: {symbol} -> {precision}")
                return precision
            except Exception as e:
                logger.error(f"获取精度失败: {symbol}, 错误: {e}")
                return None

    @staticmethod
    def calibrate_price(price: Optional[Decimal], precision: Optional[int]) -> Optional[str]:
        """
        根据精度校准价格。
        
        Args:
            price: 原始价格
            precision: 精度值，-1表示1位小数，-2表示2位小数，依此类推；
                      None表示不校准
            
        Returns:
            校准后的价格字符串；如果价格为None返回None
        """
        if price is None:
            return None

        if precision is None:
            # 不校准，直接返回字符串
            logger.debug(f"精度为None，不校准价格: {price}")
            return str(price)

        try:
            # 转换精度值：-1 → 1位小数，-2 → 2位小数
            decimal_places = abs(precision) if precision < 0 else 0

            # 校准价格
            if decimal_places <= 0:
                # 0位小数或正数，取整
                calibrated_price = price.quantize(
                    Decimal("1"),
                    rounding=ROUND_HALF_UP
                )
            else:
                # 构建量化格式，如 precision=2 → "0.00"
                quantize_str = f"0.{''.join(['0' for _ in range(decimal_places)])}"
                calibrated_price = price.quantize(
                    Decimal(quantize_str),
                    rounding=ROUND_HALF_UP
                )

            logger.debug(f"校准价格: {price} → {calibrated_price}, 精度: {precision}")
            return str(calibrated_price)
        except Exception as e:
            logger.error(f"校准价格失败: {price}, 精度: {precision}, 错误: {e}")
            # 校准失败，返回原始价格字符串
            return str(price)
