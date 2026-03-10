"""
Price Calculator Module

基于上一次价格记录和下一个价格目标计算混合价格，实现平滑的价格过渡。

功能：
- 计算混合价格（有目标时使用线性插值，无目标时逐步恢复）
- 管理价格记录缓存（last_price、last_mixed_price、last_ts）
- 使用 Decimal 类型进行所有价格计算

需求：5.1-5.12, 13.1-13.5, 15.1-15.5
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Dict, Optional

from config import settings
from priority_queue import PriceTarget

logger = logging.getLogger("PriceEngine.Calculator")


@dataclass
class LastPriceRecord:
    """
    上一次价格记录数据类
    
    缓存每个交易对的上一次价格数据，用于计算混合价格。
    
    需求：13.1-13.5
    """
    last_price: Decimal  # 上一次真实价格
    last_mixed_price: Decimal  # 上一次混合价格
    last_ts: datetime  # 上一次时间戳

    def __post_init__(self):
        """确保 last_ts 是时区感知的。"""
        if self.last_ts.tzinfo is None:
            self.last_ts = self.last_ts.replace(tzinfo=timezone.utc)


class PriceCalculator:
    """
    价格计算器类
    
    负责计算混合价格，实现从当前价格到目标价格的平滑过渡。
    
    混合价格算法：
    1. 有目标时：使用线性插值公式
    2. 无目标时：逐步恢复到真实价格
    
    需求：5.1-5.12, 13.1-13.5, 15.1-15.5
    """

    def __init__(self):
        """初始化价格计算器。"""
        # 价格记录缓存：{symbol: LastPriceRecord}
        self._price_cache: Dict[str, LastPriceRecord] = {}
        # 偏移恢复速率
        self._offset_recovery_rate: Decimal = Decimal(str(settings.OFFSET_RECOVERY_RATE))
        # 缓存 TTL（秒）
        self._cache_ttl: int = settings.PRICE_RECORD_CACHE_TTL

    def calculate_mixed_price(
            self,
            symbol: str,
            current_price: Decimal,
            current_ts: datetime,
            next_target: Optional[PriceTarget],
            tick_size: Optional[Decimal] = None
    ) -> Decimal:
        """
        计算混合价格。
        
        根据是否存在下一个价格目标，选择不同的计算方式：
        - 有目标：使用线性插值公式
        - 无目标：逐步恢复到真实价格
        
        Args:
            symbol: 交易对符号（平台符号，如 BTC/TAKER、BTCUSDT、XAUUSD）
            current_price: 当前真实价格
            current_ts: 当前时间戳
            next_target: 下一个价格目标（可为 None）
            tick_size: 价格精度（最小价格变动单位），用于初始化时偏移
        
        Returns:
            计算后的混合价格
        
        需求：5.1-5.12
        """
        # 确保时间戳是时区感知的
        if current_ts.tzinfo is None:
            current_ts = current_ts.replace(tzinfo=timezone.utc)

        # 获取上一次价格记录
        last_record = self._get_last_record(symbol)

        # 如果不存在上一次记录，初始化
        # 需求：5.3 - 不存在上一次价格记录时初始化
        if last_record is None:
            mixed_price = current_price
            
            # 如果存在价格目标，让 mixed_price 向目标方向偏移一个 tick_size
            # 这样 last_price != last_mixed_price，后续能正确检测 is_mixed 状态
            if next_target is not None and tick_size is not None:
                if next_target.target_price > current_price:
                    # 目标价格高于当前价格，向上偏移
                    mixed_price = current_price + tick_size
                elif next_target.target_price < current_price:
                    # 目标价格低于当前价格，向下偏移
                    mixed_price = current_price - tick_size
                # 如果目标价格等于当前价格，不偏移
                
                logger.debug(
                    f"[{symbol}] Initialized with target offset: "
                    f"price={current_price}, mixed_price={mixed_price}, "
                    f"target_price={next_target.target_price}, tick_size={tick_size}"
                )
            else:
                logger.debug(
                    f"[{symbol}] Initialized price record: "
                    f"price={current_price}, mixed_price={mixed_price}"
                )
            return mixed_price

        # 根据是否有目标选择计算方式
        if next_target is not None:
            # 需求：5.4-5.6 - 有目标时使用线性插值
            mixed_price = self._calculate_with_target(
                current_price=current_price,
                current_ts=current_ts,
                last_record=last_record,
                target=next_target
            )
        else:
            # 需求：5.7-5.11 - 无目标时逐步恢复
            mixed_price = self._calculate_without_target(
                current_price=current_price,
                current_ts=current_ts,
                last_record=last_record
            )

        logger.debug(
            f"[{symbol}] Mixed price calculated: "
            f"real={current_price}, mixed={mixed_price}, "
            f"has_target={next_target is not None}"
        )

        return mixed_price

    def _calculate_with_target(
            self,
            current_price: Decimal,
            current_ts: datetime,
            last_record: LastPriceRecord,
            target: PriceTarget
    ) -> Decimal:
        """
        有目标时的混合价格计算（线性插值）。
        
        公式：
        如果 target_price == last_price:
            current_mixed_price = target_price
        否则:
            time_progress = (current_ts - last_ts) / (target_ts - last_ts)
            price_adjustment = (target_price - last_mixed_price) / (target_price - last_price)
            price_offset = (target_price - current_price)
            current_mixed_price = current_price + (time_progress * price_adjustment * price_offset)
        
        Args:
            current_price: 当前真实价格
            current_ts: 当前时间戳
            last_record: 上一次价格记录
            target: 价格目标
        
        Returns:
            计算后的混合价格
        
        需求：5.4-5.6
        """
        target_price = target.target_price
        target_time = target.target_time
        target_created_time = target.created_time
        last_price = last_record.last_price
        last_mixed_price = last_record.last_mixed_price
        last_ts = last_record.last_ts

        # 需求：5.5 - 如果 target_price == last_price，直接返回 target_price
        if target_price == last_mixed_price:
            return target_price

        last_offset_ratio = (last_mixed_price - last_price) / (target_price - last_price)
        # offset_ratio = Decimal(1 - last_offset_ratio) / Decimal(
        #     1 - (last_ts - target_created_time).total_seconds() / target.ts_distance()) * \
        #                Decimal((current_ts - last_ts).total_seconds() / target.ts_distance()) + last_offset_ratio
        offset_ratio = (1 - last_offset_ratio) / Decimal((target_time - last_ts).total_seconds()) * Decimal(
            (current_ts - last_ts).total_seconds()) + last_offset_ratio

        mixed_price = offset_ratio * (target_price - current_price) + current_price
        return mixed_price

    def _calculate_without_target(
            self,
            current_price: Decimal,
            current_ts: datetime,
            last_record: LastPriceRecord
    ) -> Decimal:
        """
        无目标时的恢复计算。
        
        计算偏移比例并逐步恢复到真实价格：
        1. 计算 last_offset_ratio = (last_mixed_price - last_price) / last_price
        2. 如果 last_offset_ratio < 0: offset_ratio = min(0, last_offset_ratio + 0.01)
        3. 如果 last_offset_ratio >= 0: offset_ratio = max(0, last_offset_ratio - 0.01)
        4. current_mixed_price = current_price * (1 + offset_ratio)
        
        Args:
            current_price: 当前真实价格
            current_ts: 当前时间戳
            last_record: 上一次价格记录
        
        Returns:
            计算后的混合价格
        
        需求：5.7-5.11
        """
        last_price = last_record.last_price
        last_mixed_price = last_record.last_mixed_price

        # 防止除零错误
        if last_price == 0:
            return current_price

        # 需求：5.8 - 计算上一次偏移比例
        last_offset_ratio = (last_mixed_price - last_price) / last_price

        # 需求：5.9, 5.10 - 逐步恢复偏移比例
        if last_offset_ratio == Decimal("0"):
            return current_price
        offset_ratio_delta = Decimal(
            (current_ts - last_record.last_ts).total_seconds() / 3600
        ) * self._offset_recovery_rate
        if last_offset_ratio < 0:
            # 负偏移：逐步增加，但不超过 0
            offset_ratio = min(Decimal("0"), last_offset_ratio + offset_ratio_delta)
        else:
            # 正偏移：逐步减少，但不低于 0
            offset_ratio = max(Decimal("0"), last_offset_ratio - offset_ratio_delta)

        # 需求：5.11 - 应用公式
        mixed_price = current_price * (Decimal("1") + offset_ratio)

        return mixed_price

    def _get_last_record(self, symbol: str) -> Optional[LastPriceRecord]:
        """
        获取上一次价格记录。
        
        Args:
            symbol: 交易对符号
        
        Returns:
            上一次价格记录，如果不存在返回 None
        
        需求：5.2
        """
        record = self._price_cache.get(symbol)

        # 检查缓存是否过期
        # 需求：13.5 - 超过 1 小时未更新的缓存自动清理
        if record is not None:
            elapsed = (datetime.now(timezone.utc) - record.last_ts).total_seconds()
            if elapsed > self._cache_ttl:
                logger.debug(f"[{symbol}] Price record cache expired, removing")
                del self._price_cache[symbol]
                return None

        return record

    def _update_cache(
            self,
            symbol: str,
            current_price: Decimal,
            mixed_price: Decimal,
            current_ts: datetime
    ) -> None:
        """
        更新价格记录缓存。
        
        Args:
            symbol: 交易对符号
            current_price: 当前真实价格
            mixed_price: 当前混合价格
            current_ts: 当前时间戳
        
        需求：5.12, 13.3-13.4
        """
        self._price_cache[symbol] = LastPriceRecord(
            last_price=current_price,
            last_mixed_price=mixed_price,
            last_ts=current_ts
        )

    def get_last_record(self, symbol: str) -> Optional[LastPriceRecord]:
        """
        公开方法：获取上一次价格记录。
        
        Args:
            symbol: 交易对符号
        
        Returns:
            上一次价格记录，如果不存在返回 None
        """
        return self._get_last_record(symbol)

    def clear_cache(self, symbol: Optional[str] = None) -> None:
        """
        清理价格记录缓存。
        
        Args:
            symbol: 可选，指定交易对符号。如果为 None，清理所有缓存。
        """
        if symbol is not None:
            if symbol in self._price_cache:
                del self._price_cache[symbol]
                logger.debug(f"[{symbol}] Price record cache cleared")
        else:
            self._price_cache.clear()
            logger.debug("All price record caches cleared")

    def cleanup_expired_caches(self) -> int:
        """
        清理所有过期的价格记录缓存。
        
        Returns:
            清理的缓存数量
        
        需求：13.5
        """
        now = datetime.now(timezone.utc)
        expired_symbols = []

        for symbol, record in self._price_cache.items():
            elapsed = (now - record.last_ts).total_seconds()
            if elapsed > self._cache_ttl:
                expired_symbols.append(symbol)

        for symbol in expired_symbols:
            del self._price_cache[symbol]

        if expired_symbols:
            logger.info(f"Cleaned {len(expired_symbols)} expired price record caches")

        return len(expired_symbols)

    def get_cached_symbols(self) -> list:
        """
        获取所有有缓存的交易对符号。
        
        Returns:
            交易对符号列表
        """
        return list(self._price_cache.keys())

    def get_cache_size(self) -> int:
        """
        获取缓存大小。
        
        Returns:
            缓存的交易对数量
        """
        return len(self._price_cache)

    def calculate_offset_ratio(self, symbol: str) -> Optional[Decimal]:
        """
        计算当前偏移比例。
        
        Args:
            symbol: 交易对符号
        
        Returns:
            偏移比例，如果没有缓存返回 None
        """
        record = self._get_last_record(symbol)
        if record is None or record.last_price == 0:
            return None

        return (record.last_mixed_price - record.last_price) / record.last_price


# 全局价格计算器实例
price_calculator = PriceCalculator()


# 便捷函数
def calculate_mixed_price(
        symbol: str,
        current_price: Decimal,
        current_ts: datetime,
        next_target: Optional[PriceTarget]
) -> Decimal:
    """
    计算混合价格。
    
    Args:
        symbol: 交易对符号
        current_price: 当前真实价格
        current_ts: 当前时间戳
        next_target: 下一个价格目标
    
    Returns:
        计算后的混合价格
    
    需求：5.1-5.12
    """
    return price_calculator.calculate_mixed_price(
        symbol=symbol,
        current_price=current_price,
        current_ts=current_ts,
        next_target=next_target
    )


def get_last_price_record(symbol: str) -> Optional[LastPriceRecord]:
    """
    获取上一次价格记录。
    
    Args:
        symbol: 交易对符号
    
    Returns:
        上一次价格记录
    """
    return price_calculator.get_last_record(symbol)
