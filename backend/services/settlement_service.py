"""
结算服务模块

提供持仓结算相关的业务逻辑处理
"""
import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple
import msgspec

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.position import Position
from models.user_balance import UserBalance
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from services.balance_service import BalanceService
from services.data_dictionary_service import DataDictionaryService
from services.distribution_handle_service import DistributionHandleService
from services.price_service import PriceService
from services.base_data_source import PriceDataUnavailableError
from utils.constants import Constants
from redis_client import redis_client
from database import AsyncSessionLocal

# 配置日志
logger = logging.getLogger(__name__)
logger.info("settlement_service JSON backend selected: msgspec")


def _json_loads(payload: str | bytes):
    return msgspec.json.decode(payload)


class PositionAlreadySettledError(Exception):
    """持仓已结算错误"""
    pass


class SettlementResult:
    """
    结算结果类
    
    封装结算操作的结果信息
    """

    def __init__(
            self,
            position_id: int,
            is_profit: bool,
            profit_loss: Decimal,
            close_price: Decimal,
            new_balance: Decimal
    ):
        """
        初始化结算结果
        
        Args:
            position_id: 持仓 ID
            is_profit: 是否盈利
            profit_loss: 盈亏金额
            close_price: 平仓价格
            new_balance: 结算后的新余额
        """
        self.position_id = position_id
        self.is_profit = is_profit
        self.profit_loss = profit_loss
        self.close_price = close_price
        self.new_balance = new_balance

    def __repr__(self) -> str:
        return (
            f"SettlementResult(position_id={self.position_id}, "
            f"is_profit={self.is_profit}, profit_loss={self.profit_loss}, "
            f"close_price={self.close_price}, new_balance={self.new_balance})"
        )


class SettlementService:
    """
    结算服务类

    提供持仓结算相关的业务逻辑处理，包括：
    - 结算持仓（包含幂等性检查）
    - 计算盈亏
    - 获取平仓价格
    - 更新余额
    """

    # Redis 缓存配置
    _CACHE_TTL_SECONDS: int = 300  # 5分钟缓存有效期
    _LOCK_TTL_SECONDS: int = 30    # 分布式锁过期时间

    def __init__(self):
        """初始化结算服务"""
        self.balance_service = BalanceService()
        self.price_service = PriceService()
        self.data_dictionary_service = DataDictionaryService()
        self.distribution_handle_service = DistributionHandleService()

    @staticmethod
    def calculate_profit_loss(
            direction: str,
            open_price: Decimal,
            close_price: Decimal,
            amount: Decimal
    ) -> Tuple[bool, Decimal]:
        """
        计算盈亏
        
        盈亏判断规则：
        - 看涨（LONG）：平仓价 > 开仓价 = 盈利
        - 看跌（SHORT）：平仓价 < 开仓价 = 盈利
        
        盈利金额计算：
        - 盈利：持仓金额 × 80%
        - 亏损：持仓金额（全部亏损）
        
        Args:
            direction: 交易方向（"LONG" 或 "SHORT"）
            open_price: 开仓价格
            close_price: 平仓价格
            amount: 持仓金额
        
        Returns:
            Tuple[bool, Decimal]: (是否盈利, 盈亏金额)
                - 盈利：(True, 持仓金额 × 0.8)
                - 亏损：(False, 持仓金额)
        
        Examples:
            >>> # 看涨盈利
            >>> calculate_profit_loss("LONG", Decimal("45000"), Decimal("45500"), Decimal("100"))
            (True, Decimal("80.00"))
            
            >>> # 看涨亏损
            >>> calculate_profit_loss("LONG", Decimal("45000"), Decimal("44500"), Decimal("100"))
            (False, Decimal("100.00"))
            
            >>> # 看跌盈利
            >>> calculate_profit_loss("SHORT", Decimal("45000"), Decimal("44500"), Decimal("100"))
            (True, Decimal("80.00"))
            
            >>> # 看跌亏损
            >>> calculate_profit_loss("SHORT", Decimal("45000"), Decimal("45500"), Decimal("100"))
            (False, Decimal("100.00"))
        
        Note:
            - 盈利金额固定为持仓金额的 80%
            - 亏损金额等于持仓金额（全部亏损）
        """
        logger.info(
            f"[CALCULATE_PNL_START] Calculating profit/loss with params: "
            f"direction={direction}, open_price={open_price}, "
            f"close_price={close_price}, amount={amount}"
        )

        # 验证输入参数
        logger.debug(
            f"[CALCULATE_PNL_VALIDATE] Validating input parameters: "
            f"direction={direction}, amount={amount}, amount_is_positive={amount > 0}"
        )

        # 判断是否盈利
        if direction == "LONG":
            # 看涨：平仓价 > 开仓价 = 盈利
            logger.debug(
                f"[CALCULATE_PNL_DIRECTION_LONG] LONG direction: comparing close_price({close_price}) > open_price({open_price})")
            is_profit = close_price > open_price
        elif direction == "SHORT":
            # 看跌：平仓价 < 开仓价 = 盈利
            logger.debug(
                f"[CALCULATE_PNL_DIRECTION_SHORT] SHORT direction: comparing close_price({close_price}) < open_price({open_price})")
            is_profit = close_price < open_price
        else:
            logger.error(
                f"[CALCULATE_PNL_INVALID_DIRECTION] Invalid direction: {direction}, "
                f"expected 'LONG' or 'SHORT'")
            raise ValueError(f"Invalid direction: {direction}")

        logger.info(
            f"[CALCULATE_PNL_PROFIT_JUDGMENT] Profit judgment: direction={direction}, "
            f"open_price={open_price}, close_price={close_price}, is_profit={is_profit}")

        # 计算盈亏金额
        if is_profit:
            # 盈利：持仓金额 × 80%
            profit_loss = amount * Decimal("0.8")
            logger.info(
                f"[CALCULATE_PNL_PROFIT_CALC] Profit calculation: amount({amount}) × 0.8 = {profit_loss}")
        else:
            # 亏损：持仓金额（全部亏损）
            profit_loss = amount
            logger.info(
                f"[CALCULATE_PNL_LOSS_CALC] Loss calculation: amount({amount}) = {profit_loss}")

        logger.info(
            f"[CALCULATE_PNL_END] Profit/loss calculation completed: "
            f"direction={direction}, open_price={open_price}, close_price={close_price}, "
            f"amount={amount}, is_profit={is_profit}, profit_loss={profit_loss}")

        return is_profit, profit_loss

    def _get_cache_key(self, symbol: str, settlement_time: datetime) -> str:
        """生成 Redis 缓存键"""
        return f"settlement:price:{symbol}:{settlement_time.isoformat()}"

    def _get_lock_key(self, cache_key: str) -> str:
        """生成分布式锁键"""
        return f"lock:{cache_key}"

    async def _get_from_cache(self, cache_key: str) -> Optional[Tuple[Decimal, str]]:
        """从 Redis 缓存获取价格数据"""
        try:
            cached_value = await redis_client.get(cache_key)
            if cached_value is None:
                return None

            # 解析缓存值: "close_price,price_source"
            parts = cached_value.split(",")
            if len(parts) != 2:
                logger.warning(f"[CACHE_PARSE_ERROR] Invalid cache format for key={cache_key}")
                return None

            close_price = Decimal(parts[0])
            price_source = parts[1]

            logger.info(
                f"[CACHE_HIT] Redis cache hit for key={cache_key}, "
                f"close_price={close_price}, price_source={price_source}"
            )
            return close_price, price_source

        except Exception as e:
            logger.warning(f"[CACHE_ERROR] Failed to get from Redis cache: {e}")
            return None

    async def _set_to_cache(self, cache_key: str, close_price: Decimal, price_source: str) -> None:
        """将价格数据存入 Redis 缓存，设置5分钟过期时间"""
        try:
            # 序列化: "close_price,price_source"
            value = f"{close_price},{price_source}"
            await redis_client.set(cache_key, value, expire=SettlementService._CACHE_TTL_SECONDS)
            logger.info(
                f"[CACHE_SET] Set Redis cache for key={cache_key}, "
                f"close_price={close_price}, price_source={price_source}, "
                f"ttl_seconds={SettlementService._CACHE_TTL_SECONDS}"
            )
        except Exception as e:
            logger.warning(f"[CACHE_ERROR] Failed to set Redis cache: {e}")

    async def get_redis_close_price(
            self,
            symbol: str,
            settlement_time: datetime
    ) -> Tuple[Decimal, str]:
        """
        从Redis获取实时价格用于第一次快速结算

        使用 price_service.get_price_at_time 获取 settlement_time 之前最近的价格数据

        Args:
            symbol: 交易对符号（平台格式，如 "BTC/TAKER"）
            settlement_time: 结算时间

        Returns:
            Tuple[Decimal, str]: (平仓价格, 价格来源)
            来源: "REDIS_CACHE"

        Raises:
            DataSourceAPIError: 数据源 API 调用失败
            PriceDataUnavailableError: 价格数据不可用
        """
        logger.info(
            f"[GET_REDIS_CLOSE_PRICE_START] symbol={symbol}, "
            f"settlement_time={settlement_time.isoformat()}"
        )

        try:
            # 确保 Redis 连接已建立
            if not self.price_service.is_redis_connected:
                logger.info(f"[GET_REDIS_CLOSE_PRICE_CONNECT] Redis not connected, establishing connection")
                await self.price_service.connect_redis()

            # 从Redis获取 settlement_time 之前最近的价格
            price_data = await self.price_service.get_price_at_time(
                symbol=symbol,
                target_time=settlement_time
            )

            if price_data is None:
                logger.error(
                    f"[GET_REDIS_CLOSE_PRICE_EMPTY] No cached price found for {symbol} "
                    f"before {settlement_time.isoformat()}"
                )
                raise PriceDataUnavailableError(
                    f"No cached price found for {symbol} before {settlement_time.isoformat()}"
                )

            logger.info(
                f"[GET_REDIS_CLOSE_PRICE_SUCCESS] Fetched close price from Redis for {symbol}: "
                f"price={price_data.price}, "
                f"price_timestamp={price_data.timestamp.isoformat()}, "
                f"settlement_time={settlement_time.isoformat()}, "
                f"source=REDIS_CACHE"
            )
            return price_data.price, "REDIS_CACHE"

        except (ConnectionError, TimeoutError) as e:
            logger.error(
                f"[GET_REDIS_CLOSE_PRICE_CONNECTION_ERROR] Redis connection failed for {symbol}: {e}",
                extra={
                    "symbol": symbol,
                    "settlement_time": settlement_time.isoformat(),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                }
            )
            raise PriceDataUnavailableError(f"Redis connection failed: {e}") from e
        except Exception as e:
            logger.error(
                f"[GET_REDIS_CLOSE_PRICE_ERROR] Failed to get cached price for {symbol}: {e}",
                extra={
                    "symbol": symbol,
                    "settlement_time": settlement_time.isoformat(),
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                    "service": "settlement"
                }
            )
            raise

    async def get_prev_close_price(
            self,
            symbol: str,
            timeframe: str,
            settlement_time: datetime
    ) -> Tuple[Decimal, str]:
        """
        获取平仓价格（优先从 Redis 缓存获取，缓存未命中则从数据源 K 线获取）todo 控盘的话需要优化为获取控盘后K线

        使用 Redis 分布式锁优化并发场景：同一时间多个相同 symbol + settlement_time 的结算请求，
        只会执行一次实际的数据源请求，缓存有效期5分钟。

        Args:
            symbol: 交易对符号（平台格式，如 "BTC/TAKER"）
            timeframe: 时间周期（1m, 15m, 1h, 4h, 1d, 1w）
            settlement_time: 结算时间（下一个 K 线周期开始时间）

        Returns:
            Tuple[Decimal, str]: (平仓价格, 价格来源)
            来源: "SOURCE_KLINE" 或 "SOURCE_KLINE_CACHE"

        Raises:
            DataSourceAPIError: 数据源 API 调用失败
            PriceDataUnavailableError: 价格数据不可用

        Note:
            - 优先从 Redis 缓存获取，缓存未命中则从 K 线数据源获取
            - 使用 Redis 分布式锁确保跨进程只有一个请求执行数据源请求
            - 缓存有效期5分钟
        """
        logger.info(
            f"[GET_CLOSE_PRICE_START] symbol={symbol}, timeframe={timeframe}, "
            f"settlement_time={settlement_time.isoformat()}"
        )

        cache_key = self._get_cache_key(symbol, settlement_time)
        lock_key = self._get_lock_key(cache_key)

        # 1. 先不加锁检查缓存（快速路径）
        cached_result = await self._get_from_cache(cache_key)
        if cached_result is not None:
            close_price, price_source = cached_result
            logger.info(
                f"[GET_CLOSE_PRICE_CACHE_HIT] Returning cached price for {symbol}: "
                f"close_price={close_price}, price_source={price_source}_CACHE"
            )
            return close_price, f"{price_source}_CACHE"

        # 2. 检查Redis是否连接
        await redis_client.connect()
        if not redis_client.is_connected:
            # Redis未连接，直接从数据源获取
            logger.warning(f"[GET_CLOSE_PRICE_REDIS_DISCONNECTED] Redis not connected, fetching directly from source for {symbol}")
            close_price = await self.price_service.get_prev_kline_close_price(
                symbol=symbol,
                interval=timeframe,
                end_time=settlement_time
            )
            return close_price, "SOURCE_KLINE"

        # 3. 缓存未命中且Redis已连接，使用 Redis 分布式锁
        # 使用循环等待锁，避免递归导致的栈溢出
        max_lock_wait_attempts = 18000  # 最多等待1800秒 (18000 * 100ms = 30分钟)
        lock_wait_count = 0

        while True:
            lock_acquired = await redis_client.acquire_lock(lock_key, ttl_seconds=SettlementService._LOCK_TTL_SECONDS)

            if lock_acquired:
                break  # 获取锁成功，退出循环

            # 获取锁失败，检查缓存是否已被其他进程填充
            cached_result = await self._get_from_cache(cache_key)
            if cached_result is not None:
                close_price, price_source = cached_result
                logger.info(
                    f"[GET_CLOSE_PRICE_CACHE_HIT_WHILE_WAITING] Returning cached price for {symbol} "
                    f"(filled by another worker while waiting): close_price={close_price}, price_source={price_source}_CACHE"
                )
                return close_price, f"{price_source}_CACHE"

            lock_wait_count += 1
            if lock_wait_count > max_lock_wait_attempts:
                # 超时后最后尝试一次直接从数据源获取（降级方案）
                logger.warning(f"[GET_CLOSE_PRICE_LOCK_TIMEOUT] Failed to acquire lock for {symbol} after {max_lock_wait_attempts} attempts (1800s), fetching directly")
                close_price = await self.price_service.get_prev_kline_close_price(
                    symbol=symbol,
                    interval=timeframe,
                    end_time=settlement_time
                )
                return close_price, "SOURCE_KLINE"

            # 检查Redis连接状态，如果连接断开则直接从数据源获取
            if not redis_client.is_connected:
                logger.warning(f"[GET_CLOSE_PRICE_REDIS_DISCONNECTED_WHILE_WAITING] Redis disconnected while waiting for lock, fetching directly from source for {symbol}")
                close_price = await self.price_service.get_prev_kline_close_price(
                    symbol=symbol,
                    interval=timeframe,
                    end_time=settlement_time
                )
                return close_price, "SOURCE_KLINE"

            logger.debug(f"[GET_CLOSE_PRICE_LOCK_WAIT] Waiting for lock on {symbol}, attempt {lock_wait_count}/{max_lock_wait_attempts}")
            await asyncio.sleep(0.1)

        try:
            # 双重检查：获取锁后再次检查缓存（可能其他进程已填充）
            cached_result = await self._get_from_cache(cache_key)
            if cached_result is not None:
                close_price, price_source = cached_result
                logger.info(
                    f"[GET_CLOSE_PRICE_CACHE_HIT_AFTER_LOCK] Returning cached price for {symbol} "
                    f"(filled by another worker): close_price={close_price}, price_source={price_source}_CACHE"
                )
                return close_price, f"{price_source}_CACHE"

            # 3. 从 K 线数据源获取收盘价
            logger.info(
                f"[GET_CLOSE_PRICE_SOURCE_FETCH] Cache miss, fetching from source kline for {symbol}, "
                f"cache_key={cache_key}"
            )

            close_price = await self.price_service.get_prev_kline_close_price(
                symbol=symbol,
                interval=timeframe,
                end_time=settlement_time
            )
            price_source = "SOURCE_KLINE"

            logger.info(
                f"[GET_CLOSE_PRICE_SOURCE_SUCCESS] Fetched close price from source kline for {symbol}: "
                f"close_price={close_price}, "
                f"interval={timeframe}, "
                f"end_time={settlement_time.isoformat()}"
            )

            # 存入 Redis 缓存
            await self._set_to_cache(cache_key, close_price, price_source)

            return close_price, price_source

        except Exception as e:
            logger.error(
                f"[GET_CLOSE_PRICE_SOURCE_ERROR] Failed to fetch close price from SOURCE for {symbol}: {e}",
                extra={
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "settlement_time": settlement_time.isoformat(),
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                    "service": "settlement"
                }
            )
            raise
        finally:
            # 释放分布式锁
            await redis_client.release_lock(lock_key)
            # await redis_client.close()

    @staticmethod
    def _calculate_settlement_result(
            direction: str,
            open_price: Decimal,
            close_price: Decimal
    ) -> bool:
        """
        计算结算结果（是否盈利）

        Args:
            direction: 交易方向（"LONG" 或 "SHORT"）
            open_price: 开仓价格
            close_price: 平仓价格

        Returns:
            bool: True=盈利, False=亏损
        """
        if direction == "LONG":
            return close_price > open_price
        elif direction == "SHORT":
            return close_price < open_price
        else:
            raise ValueError(f"Invalid direction: {direction}")

    async def _rollback_first_settlement(
            self,
            db: AsyncSession,
            position: Position,
            first_is_profit: bool,
            first_profit_loss: Decimal
    ) -> None:
        """
        回滚第一次结算的余额变动

        Args:
            db: 数据库会话
            position: 持仓记录
            first_is_profit: 第一次结算是否盈利
            first_profit_loss: 第一次结算的盈亏金额
        """
        logger.info(
            f"[ROLLBACK_FIRST_SETTLEMENT_START] position_id={position.id}, "
            f"first_is_profit={first_is_profit}, first_profit_loss={first_profit_loss}"
        )

        chain_id = 0
        token_address = None

        try:
            if first_is_profit:
                # 第一次是盈利：需要扣除之前增加的盈利
                logger.info(
                    f"[ROLLBACK_PROFIT] Rolling back profit: position_id={position.id}, "
                    f"amount={first_profit_loss}"
                )
                await self.balance_service.update_balance(
                    user_id=position.user_id,
                    chain_id=chain_id,
                    token_symbol=position.token_symbol,
                    token_address=token_address,
                    amount=-first_profit_loss,  # 扣除盈利
                    session=db
                )
            else:
                # 第一次是亏损：需要恢复之前减少的余额
                logger.info(
                    f"[ROLLBACK_LOSS] Rolling back loss: position_id={position.id}, "
                    f"amount={first_profit_loss}"
                )
                await self.balance_service.update_balance(
                    user_id=position.user_id,
                    chain_id=chain_id,
                    token_symbol=position.token_symbol,
                    token_address=token_address,
                    amount=first_profit_loss,  # 恢复亏损金额
                    session=db
                )

            logger.info(
                f"[ROLLBACK_FIRST_SETTLEMENT_END] position_id={position.id}, rollback successful"
            )

        except Exception as e:
            logger.error(
                f"[ROLLBACK_FIRST_SETTLEMENT_ERROR] Failed to rollback: position_id={position.id}, {e}",
                extra={
                    "position_id": position.id,
                    "first_is_profit": first_is_profit,
                    "first_profit_loss": str(first_profit_loss),
                    "error_type": type(e).__name__,
                    "service": "settlement"
                }
            )
            raise

    async def settle_position(
            self,
            db: AsyncSession,
            position_id: int,
            trigger_type: str = "CELERY_TASK",
            settlement_phase: str = "FIRST"
    ) -> SettlementResult:
        """
        结算持仓（支持两次结算机制）

        业务流程：
        1. 查询持仓记录
        2. 幂等性检查（根据结算阶段判断）
        3. 获取平仓价格（根据阶段选择Redis价格或K线close价）
        4. 创建平仓价格快照
        5. 计算盈亏
        6. 更新余额（解冻 + 增加/减少）
        7. 更新持仓状态
        8. 提交事务

        Args:
            db: 数据库会话
            position_id: 持仓 ID
            trigger_type: 结算触发方式（"CELERY_TASK" 或 "SCAN_TASK"）
            settlement_phase: 结算阶段（"FIRST"=第一次快速结算, "FINAL"=最终严格结算）

        Returns:
            SettlementResult: 结算结果

        Raises:
            ValueError: 持仓不存在或参数错误
            PositionAlreadySettledError: 持仓已结算（幂等性检查）
            DataSourceAPIError: 数据源 API 调用失败

        Note:
            - 使用数据库事务确保原子性
            - 实现幂等性：多次调用只执行一次结算
            - 记录结算触发方式和时间戳
            - 第一次结算（FIRST）使用Redis实时价格
            - 最终结算（FINAL）使用K线close价
            - FINAL 阶段支持两种场景：
              1. 已完成第一次结算：比较两次结果，不一致则回滚并重新结算
              2. 未完成第一次结算：直接使用close价一步结算（兜底任务场景）
            - 如果两次结算结果不一致，会回滚第一次的盈亏并重新结算
        """
        logger.info(
            f"[SETTLEMENT_START] position_id={position_id}, trigger_type={trigger_type}, "
            f"settlement_phase={settlement_phase}"
        )

        if settlement_phase not in ("FIRST", "FINAL"):
            raise ValueError(f"Invalid settlement_phase: {settlement_phase}. Must be 'FIRST' or 'FINAL'")

        # 1. 查询持仓记录
        logger.info(
            f"[STEP1_QUERY_POSITION_START] position_id={position_id}"
        )
        result = await db.execute(
            select(Position).where(Position.id == position_id)
        )
        position = result.scalar_one_or_none()

        if position is None:
            logger.error(f"[STEP1_QUERY_POSITION_ERROR] Position not found: id={position_id}")
            raise ValueError(f"Position {position_id} not found")

        logger.info(
            f"[STEP1_QUERY_POSITION_END] position_id={position_id}, found_position={{'id': {position.id}, 'user_id': {position.user_id}, 'symbol': '{position.symbol}', 'direction': '{position.direction}', 'status': '{position.status}', 'settlement_time': '{position.settlement_time.isoformat()}'}}"
        )

        # 2. 幂等性检查（根据结算阶段）
        logger.info(
            f"[STEP2_IDEMPOTENCY_CHECK_START] position_id={position_id}, current_status={position.status}, "
            f"settlement_phase={settlement_phase}"
        )

        if settlement_phase == "FIRST":
            # 第一次结算：检查是否已经有first_close_price
            if position.first_close_price is not None:
                logger.warning(
                    f"[STEP2_IDEMPOTENCY_CHECK_FIRST_DONE] First settlement already done: id={position_id}, "
                    f"first_settled_at={position.first_settled_at}"
                )
                # 获取用户当前余额
                user_balance = await self.balance_service.get_or_create_balance(
                    user_id=position.user_id,
                    chain_id=0,
                    token_symbol=position.token_symbol,
                    token_address=None,
                    session=db
                )
                return SettlementResult(
                    position_id=position.id,
                    is_profit=position.profit_loss == position.amount * Decimal("0.8"),
                    profit_loss=position.profit_loss or Decimal("0"),
                    close_price=position.first_close_price,
                    new_balance=user_balance.balance
                )
        else:  # FINAL phase
            # 最终结算：检查是否已经有final_close_price
            if position.final_close_price is not None:
                logger.warning(
                    f"[STEP2_IDEMPOTENCY_CHECK_FINAL_DONE] Final settlement already done: id={position_id}"
                )
                user_balance = await self.balance_service.get_or_create_balance(
                    user_id=position.user_id,
                    chain_id=0,
                    token_symbol=position.token_symbol,
                    token_address=None,
                    session=db
                )
                return SettlementResult(
                    position_id=position.id,
                    is_profit=position.profit_loss == position.amount * Decimal("0.8"),
                    profit_loss=position.profit_loss or Decimal("0"),
                    close_price=position.final_close_price,
                    new_balance=user_balance.balance
                )

            # 最终结算时，如果 first_close_price 为 None，说明是直接使用 close 价一步结算
            # 这种情况下不需要先完成第一次结算
            if position.first_close_price is None:
                logger.info(
                    f"[STEP2_IDEMPOTENCY_CHECK_FINAL_DIRECT] Final settlement without first settlement: "
                    f"id={position_id}, will settle directly with close price"
                )

        logger.info(
            f"[STEP2_IDEMPOTENCY_CHECK_END] Position ready for settlement, proceeding"
        )

        # 3. 获取平仓价格（根据结算阶段选择来源）
        logger.info(
            f"[STEP3_GET_CLOSE_PRICE_START] position_id={position_id}, symbol={position.symbol}, "
            f"settlement_phase={settlement_phase}, settlement_time={position.settlement_time.isoformat()}"
        )

        try:
            if settlement_phase == "FIRST":
                # 第一次结算：从Redis获取实时价格
                close_price, price_source = await self.get_redis_close_price(
                    symbol=position.symbol,
                    settlement_time=position.settlement_time
                )
            else:  # FINAL phase
                # 最终结算：从K线获取close价
                close_price, price_source = await self.get_prev_close_price(
                    symbol=position.symbol,
                    timeframe=position.timeframe,
                    settlement_time=position.settlement_time
                )

            logger.info(
                f"[STEP3_GET_CLOSE_PRICE_END] position_id={position_id}, close_price={close_price}, "
                f"price_source={price_source}, settlement_phase={settlement_phase}"
            )
        except Exception as e:
            logger.error(
                f"[STEP3_GET_CLOSE_PRICE_ERROR] Failed to fetch close price for position {position_id}: {e}",
                extra={
                    "position_id": position_id,
                    "symbol": position.symbol,
                    "timeframe": position.timeframe,
                    "settlement_time": position.settlement_time.isoformat(),
                    "settlement_phase": settlement_phase,
                    "error_type": type(e).__name__,
                    "service": "settlement"
                }
            )
            raise

        # 4. 创建平仓价格快照（使用独立的数据库会话避免并发冲突）
        logger.info(
            f"[STEP4_CREATE_PRICE_SNAPSHOT_START] position_id={position_id}, symbol={position.symbol}, "
            f"close_price={close_price}, price_source={price_source}"
        )

        # 使用独立的数据库会话来创建价格快照，避免与主流程会话冲突
        async def create_snapshot_with_new_session():
            try:
                async with AsyncSessionLocal() as snapshot_db:
                    result = await self.price_service.create_price_snapshot(
                        db=snapshot_db,
                        symbol=position.symbol,
                        price=close_price,
                        source=price_source,
                        position_id=position.id
                    )
                    await snapshot_db.commit()
                    logger.info(
                        f"[STEP4_CREATE_PRICE_SNAPSHOT_SUCCESS] Price snapshot created successfully: "
                        f"position_id={position_id}, symbol={position.symbol}, snapshot_id={result.id}"
                    )
                    return result
            except Exception as e:
                logger.error(
                    f"[STEP4_CREATE_PRICE_SNAPSHOT_ERROR] Price snapshot creation failed: "
                    f"position_id={position_id}, symbol={position.symbol}, error={e}",
                    extra={
                        "position_id": position_id,
                        "symbol": position.symbol,
                        "close_price": close_price,
                        "price_source": price_source,
                        "error_type": type(e).__name__,
                        "service": "settlement"
                    }
                )
                # 价格快照失败不影响结算流程
                return None

        # 创建后台任务执行价格快照（非阻塞）
        price_snapshot_task = asyncio.create_task(create_snapshot_with_new_session())

        logger.info(
            f"[STEP4_CREATE_PRICE_SNAPSHOT_END] position_id={position_id}, price_snapshot_task_created, "
            f"task_id={id(price_snapshot_task)}"
        )

        # 5. 计算盈亏
        logger.info(
            f"[STEP5_CALCULATE_PNL_START] position_id={position_id}, direction={position.direction}, "
            f"open_price={position.open_price}, close_price={close_price}, amount={position.amount}"
        )
        is_profit, profit_loss = self.calculate_profit_loss(
            direction=position.direction,
            open_price=position.open_price,
            close_price=close_price,
            amount=position.amount
        )
        logger.info(
            f"[STEP5_CALCULATE_PNL_END] position_id={position_id}, is_profit={is_profit}, profit_loss={profit_loss}"
        )

        # 6. 更新余额
        chain_id = 0  # 平台内部
        token_address = None

        logger.info(
            f"[STEP6_UPDATE_BALANCE_START] position_id={position_id}, user_id={position.user_id}, "
            f"token_symbol={position.token_symbol}, is_profit={is_profit}, profit_loss={profit_loss}, "
            f"settlement_phase={settlement_phase}"
        )

        try:
            if settlement_phase == "FIRST":
                # 第一次结算：执行完整的解冻和盈亏更新
                # 获取当前冻结余额，用于验证解冻操作
                logger.info(
                    f"[STEP6_UPDATE_BALANCE_GET_CURRENT] Getting current balance for user_id={position.user_id}"
                )
                current_balance = await self.balance_service.get_or_create_balance(
                    user_id=position.user_id,
                    chain_id=chain_id,
                    token_symbol=position.token_symbol,
                    token_address=token_address,
                    session=db,
                    for_update=True
                )
                original_frozen = current_balance.frozen_balance

                logger.info(
                    f"[STEP6_UPDATE_BALANCE_CURRENT] user_id={position.user_id}, balance={{'balance': {current_balance.balance}, 'frozen_balance': {current_balance.frozen_balance}}}"
                )

                # 6.1 解冻余额
                logger.info(
                    f"[STEP6_1_UNFREEZE_BALANCE_START] user_id={position.user_id}, amount={position.amount}"
                )
                updated_balance = await self.balance_service.unfreeze_balance(
                    user_id=position.user_id,
                    chain_id=chain_id,
                    token_symbol=position.token_symbol,
                    token_address=token_address,
                    amount=position.amount,
                    session=db
                )

                # 验证解冻操作是否成功
                expected_frozen = max(Decimal("0"), original_frozen - position.amount)
                if updated_balance.frozen_balance != expected_frozen:
                    logger.error(
                        f"[STEP6_1_UNFREEZE_BALANCE_VERIFICATION_ERROR] Unfreeze balance verification failed: user_id={position.user_id}, "
                        f"token_symbol={position.token_symbol}, original_frozen={original_frozen}, "
                        f"amount={position.amount}, expected={expected_frozen}, got={updated_balance.frozen_balance}"
                    )
                    raise ValueError(
                        f"Unfreeze balance operation failed: expected frozen balance {expected_frozen}, got {updated_balance.frozen_balance}"
                    )

                logger.info(
                    f"[STEP6_1_UNFREEZE_BALANCE_END] user_id={position.user_id}, "
                    f"amount={position.amount}, original_frozen={original_frozen}, new_frozen={updated_balance.frozen_balance}"
                )

                # 6.2 更新余额（盈利/亏损）
                if is_profit:
                    logger.info(
                        f"[STEP6_2_UPDATE_PROFIT_START] user_id={position.user_id}, profit_amount={profit_loss}"
                    )
                    user_balance = await self.balance_service.update_balance(
                        user_id=position.user_id,
                        chain_id=chain_id,
                        token_symbol=position.token_symbol,
                        token_address=token_address,
                        amount=profit_loss,
                        session=db
                    )
                    logger.info(
                        f"[STEP6_2_UPDATE_PROFIT_END] user_id={position.user_id}, "
                        f"profit={profit_loss}, new_balance={user_balance.balance}"
                    )
                else:
                    logger.info(
                        f"[STEP6_2_UPDATE_LOSS_START] user_id={position.user_id}, loss_amount={profit_loss}"
                    )
                    user_balance = await self.balance_service.update_balance(
                        user_id=position.user_id,
                        chain_id=chain_id,
                        token_symbol=position.token_symbol,
                        token_address=token_address,
                        amount=-profit_loss,
                        session=db
                    )
                    logger.info(
                        f"[STEP6_2_UPDATE_LOSS_END] user_id={position.user_id}, "
                        f"loss={profit_loss}, new_balance={user_balance.balance}"
                    )

            else:  # FINAL phase
                # 检查是否是直接使用 close 价一步结算（first_close_price 为 None）
                if position.first_close_price is None:
                    # 直接使用 close 价一步结算：执行完整的解冻和盈亏更新
                    logger.info(
                        f"[STEP6_FINAL_DIRECT_SETTLEMENT] Direct final settlement (no first settlement): "
                        f"position_id={position_id}"
                    )
                    
                    # 获取当前冻结余额，用于验证解冻操作
                    current_balance = await self.balance_service.get_or_create_balance(
                        user_id=position.user_id,
                        chain_id=chain_id,
                        token_symbol=position.token_symbol,
                        token_address=token_address,
                        session=db,
                        for_update=True
                    )
                    original_frozen = current_balance.frozen_balance

                    # 解冻余额
                    updated_balance = await self.balance_service.unfreeze_balance(
                        user_id=position.user_id,
                        chain_id=chain_id,
                        token_symbol=position.token_symbol,
                        token_address=token_address,
                        amount=position.amount,
                        session=db
                    )

                    # 更新余额（盈利/亏损）
                    if is_profit:
                        user_balance = await self.balance_service.update_balance(
                            user_id=position.user_id,
                            chain_id=chain_id,
                            token_symbol=position.token_symbol,
                            token_address=token_address,
                            amount=profit_loss,
                            session=db
                        )
                    else:
                        user_balance = await self.balance_service.update_balance(
                            user_id=position.user_id,
                            chain_id=chain_id,
                            token_symbol=position.token_symbol,
                            token_address=token_address,
                            amount=-profit_loss,
                            session=db
                        )

                    logger.info(
                        f"[STEP6_FINAL_DIRECT_SETTLEMENT_COMPLETE] Direct final settlement completed: "
                        f"position_id={position_id}, new_balance={user_balance.balance}"
                    )
                else:
                    # 最终结算：比较两次结算结果
                    first_is_profit = self._calculate_settlement_result(
                        direction=position.direction,
                        open_price=position.open_price,
                        close_price=position.first_close_price
                    )
                    final_is_profit = is_profit

                    logger.info(
                        f"[STEP6_FINAL_COMPARE] position_id={position_id}, "
                        f"first_is_profit={first_is_profit}, final_is_profit={final_is_profit}, "
                        f"first_close_price={position.first_close_price}, final_close_price={close_price}"
                    )

                    if first_is_profit == final_is_profit:
                        # 结算结果一致，无需调整余额
                        logger.info(
                            f"[STEP6_FINAL_NO_ADJUSTMENT] Settlement results match, no balance adjustment needed: "
                            f"position_id={position_id}"
                        )
                        # 获取当前余额用于返回
                        user_balance = await self.balance_service.get_or_create_balance(
                            user_id=position.user_id,
                            chain_id=chain_id,
                            token_symbol=position.token_symbol,
                            token_address=token_address,
                            session=db
                        )
                    else:
                        # 结算结果不一致，需要回滚第一次结算并重新结算
                        logger.warning(
                            f"[STEP6_FINAL_ADJUSTMENT_REQUIRED] Settlement results differ, need to rollback and resettle: "
                            f"position_id={position_id}, first_is_profit={first_is_profit}, final_is_profit={final_is_profit}"
                        )

                        # 使用已存储的第一次结算盈亏金额（绝对值）
                        first_profit_loss = abs(position.profit_loss)

                        # 回滚第一次结算
                        await self._rollback_first_settlement(
                            db=db,
                            position=position,
                            first_is_profit=first_is_profit,
                            first_profit_loss=first_profit_loss
                        )

                        # 应用最终结算结果
                        logger.info(
                            f"[STEP6_FINAL_APPLY] Applying final settlement result: position_id={position.id}, "
                            f"is_profit={is_profit}, profit_loss={profit_loss}"
                        )

                        if is_profit:
                            user_balance = await self.balance_service.update_balance(
                                user_id=position.user_id,
                                chain_id=chain_id,
                                token_symbol=position.token_symbol,
                                token_address=token_address,
                                amount=profit_loss,
                                session=db
                            )
                        else:
                            user_balance = await self.balance_service.update_balance(
                                user_id=position.user_id,
                                chain_id=chain_id,
                                token_symbol=position.token_symbol,
                                token_address=token_address,
                                amount=-profit_loss,
                                session=db
                            )

                        logger.info(
                            f"[STEP6_FINAL_ADJUSTMENT_COMPLETE] Balance adjustment completed: "
                            f"position_id={position_id}, new_balance={user_balance.balance}"
                        )

        except Exception as e:
            logger.error(
                f"[STEP6_UPDATE_BALANCE_ERROR] Failed to update balance for position {position_id}: {e}",
                extra={
                    "position_id": position_id,
                    "user_id": position.user_id,
                    "token_symbol": position.token_symbol,
                    "amount": str(position.amount),
                    "is_profit": is_profit,
                    "profit_loss": str(profit_loss),
                    "error_type": type(e).__name__,
                    "service": "settlement"
                }
            )
            raise

        logger.info(
            f"[STEP6_UPDATE_BALANCE_END] position_id={position_id}, final_balance={user_balance.balance}"
        )

        # 7. 更新持仓状态
        logger.info(
            f"[STEP7_UPDATE_POSITION_STATUS_START] position_id={position_id}, "
            f"settlement_phase={settlement_phase}, new_status=SETTLED"
        )

        if settlement_phase == "FIRST":
            # 第一次结算：记录第一次结算信息
            position.first_close_price = close_price
            position.first_settled_at = datetime.now(timezone.utc)
            position.close_price = close_price  # 临时使用第一次结算价格
            position.profit_loss = profit_loss if is_profit else -profit_loss
            position.status = "SETTLED"
            position.settled_at = datetime.now(timezone.utc)
            position.settlement_trigger = trigger_type

            logger.info(
                f"[STEP7_FIRST_SETTLEMENT_RECORDED] position_id={position_id}, "
                f"first_close_price={close_price}, profit_loss={position.profit_loss}"
            )
        else:  # FINAL phase
            # 最终结算：记录最终结算信息
            position.final_close_price = close_price
            position.close_price = close_price  # 更新为最终结算价格
            position.profit_loss = profit_loss if is_profit else -profit_loss
            position.settled_at = datetime.now(timezone.utc)
            position.settlement_trigger = trigger_type
            
            # 如果是直接使用 close 价一步结算（first_close_price 为 None）
            # 同时设置 first_close_price 和 first_settled_at，保持数据一致性
            if position.first_close_price is None:
                position.first_close_price = close_price
                position.first_settled_at = datetime.now(timezone.utc)
                position.status = "SETTLED"
                logger.info(
                    f"[STEP7_FINAL_SETTLEMENT_RECORDED_DIRECT] position_id={position_id}, "
                    f"first_close_price={close_price}, final_close_price={close_price}, profit_loss={position.profit_loss}"
                )
            else:
                logger.info(
                    f"[STEP7_FINAL_SETTLEMENT_RECORDED] position_id={position_id}, "
                    f"final_close_price={close_price}, profit_loss={position.profit_loss}"
                )

        await db.flush()

        logger.info(
            f"[STEP7_UPDATE_POSITION_STATUS_END] position_id={position_id}, update_successful=true, "
            f"close_price={close_price}, profit_loss={position.profit_loss}, "
            f"settled_at={position.settled_at.isoformat()}"
        )

        logger.info(
            f"[SETTLEMENT_END] position_id={position_id}, settlement_phase={settlement_phase}, "
            f"is_profit={is_profit}, profit_loss={profit_loss}, "
            f"close_price={close_price}, new_balance={user_balance.balance}"
        )

        # 9. 检查保险条件（只在最终结算时检查）
        if settlement_phase == "FINAL" and not is_profit:
            if position.type == 1:
                # AI 预测合约保险理赔检查
                await self.check_insurance_conditions(
                    db=db,
                    position=position,
                    profit_loss=profit_loss
                )
            elif position.type == 0:
                # 事件合约保险理赔检查
                await self.check_event_insurance_conditions(
                    db=db,
                    position=position
                )

        # 8. 返回结算结果（事务由调用方提交）
        return SettlementResult(
            position_id=position.id,
            is_profit=is_profit,
            profit_loss=profit_loss if is_profit else -profit_loss,
            close_price=close_price,
            new_balance=user_balance.balance
        )

    async def check_insurance_conditions(
            self,
            db: AsyncSession,
            position: Position,
            profit_loss: Decimal
    ) -> None:
        """
        检查保险条件
        
        检查用户是否满足保险理赔条件：
        1. 这一笔开仓亏了，且它的方向符合ai_prediction_ref
        2. 这个仓位的token_symbol等同于表data_dictionary中的INSURANCE_BALANCE_TIERS的currency
        3. 仓位的amount等同于levels中某列表L的最后一个元素
        4. 检查该用户最近的开仓记录，是严格按照L中的仓位大小按顺序开仓的，且token_symbol都是currency
        5. 这些仓位全亏，它们的方向符合各自的ai_prediction_ref
        6. 该用户在表user_balances中的currency总余额加上这些仓位的亏损额绝对值总额，不小于表data_dictionary中的INSURANCE_BALANCE_TIERS的tiers中对应L列表的那个值
        7. user_insurance_wallet_log表中source_id字段即关联的仓位id，这些全亏的仓位都能在user_insurance_wallet_log中找到对应的记录
        """
        logger.info(
            f"[INSURANCE_CHECK_START] position_id={position.id}, user_id={position.user_id}, " \
            f"token_symbol={position.token_symbol}, amount={position.amount}"
        )

        # 1. 基本条件检查：方向是否符合ai_prediction_ref
        if not position.ai_prediction_ref:
            logger.info(
                f"[INSURANCE_CHECK_BASIC_FAIL] Direction mismatch: position_id={position.id}, " \
                f"direction={position.direction}, ai_prediction_ref={position.ai_prediction_ref}"
            )
            return
        if not ((position.direction.upper() == position.ai_prediction_ref.upper()) or
                (
                        {"LONG": "BULLISH",
                         "SHORT": "BEARISH"}[position.direction.upper()] == position.ai_prediction_ref.upper()
                )):
            logger.info(
                f"[INSURANCE_CHECK_BASIC_FAIL] Direction mismatch: position_id={position.id}, " \
                f"direction={position.direction}, ai_prediction_ref={position.ai_prediction_ref}"
            )
            return

        # 2. 获取保险配置
        insurance_config_str = await self.data_dictionary_service.get_data_dictionary_string(
            session=db,
            name="INSURANCE_BALANCE_TIERS",
            default="{}"
        )

        try:
            insurance_config = _json_loads(insurance_config_str)
        except msgspec.DecodeError as e:
            logger.error(
                f"[INSURANCE_CHECK_CONFIG_ERROR] Failed to parse insurance config, backend=msgspec: {e}",
                extra={
                    "config": insurance_config_str,
                    "error_type": type(e).__name__,
                    "service": "settlement"
                }
            )
            return

        # 检查配置是否有效
        if not isinstance(insurance_config,
                          dict) or "currency" not in insurance_config or "tiers" not in insurance_config:
            logger.info(
                f"[INSURANCE_CHECK_CONFIG_INVALID] Invalid insurance config: {insurance_config_str}"
            )
            return

        currency = insurance_config["currency"]
        tiers = insurance_config["tiers"]

        # 检查token_symbol是否匹配currency
        if position.token_symbol != currency:
            logger.info(
                f"[INSURANCE_CHECK_CURRENCY_MISMATCH] Token symbol mismatch: position_id={position.id}, " \
                f"token_symbol={position.token_symbol}, config_currency={currency}"
            )
            return

        # 3. 查找当前仓位金额对应的levels列表
        matched_levels = None
        matched_tier_value = None

        for tier_value, levels in tiers.items():
            if not isinstance(levels, list) or not levels:
                continue

            # 检查当前仓位金额是否为levels列表的最后一个元素
            if position.amount == Decimal(str(levels[-1])):
                matched_levels = levels
                matched_tier_value = Decimal(str(tier_value))
                break

        if not matched_levels:
            logger.info(
                f"[INSURANCE_CHECK_LEVELS_NOT_FOUND] No matching levels found: position_id={position.id}, " \
                f"amount={position.amount}, tiers={tiers}"
            )
            return

        logger.info(
            f"[INSURANCE_CHECK_LEVELS_MATCHED] Found matching levels: position_id={position.id}, " \
            f"levels={matched_levels}, tier_value={matched_tier_value}"
        )

        # 4. 检查用户最近开仓记录是否严格按照levels顺序开仓
        # 查询用户最近的开仓记录，按创建时间倒序排列
        result = await db.execute(
            select(Position)
            .where(
                Position.user_id == position.user_id,
                Position.token_symbol == currency,
                Position.status == "SETTLED",
                Position.type == 1
            )
            .order_by(Position.created_at.desc())
            .limit(len(matched_levels))
        )

        recent_positions = result.scalars().all()

        # 检查获取的仓位数量是否足够
        if len(recent_positions) < len(matched_levels):
            logger.info(
                f"[INSURANCE_CHECK_POSITIONS_INSUFFICIENT] Insufficient settled positions: position_id={position.id}, " \
                f"expected={len(matched_levels)}, got={len(recent_positions)}"
            )
            return

        # 反转仓位列表，按创建时间正序排列（最早到最新）
        recent_positions.reverse()

        # 检查仓位序列以及币种是否匹配levels列表
        matched_positions = []
        sequence_matched = True

        for i, (expected_amount, pos) in enumerate(zip(matched_levels, recent_positions)):
            expected_amount_decimal = Decimal(str(expected_amount))
            if pos.amount != expected_amount_decimal or currency != pos.token_symbol:
                sequence_matched = False
                break
            matched_positions.append(pos)

        if not sequence_matched:
            logger.info(
                f"[INSURANCE_CHECK_SEQUENCE_MISMATCH] Position sequence mismatch: position_id={position.id}, " \
                f"expected_levels={matched_levels}, actual_sequence={[p.amount for p in recent_positions]}"
            )
            return

        logger.info(
            f"[INSURANCE_CHECK_SEQUENCE_MATCHED] Position sequence matched: position_id={position.id}, " \
            f"matched_positions={[p.id for p in matched_positions]}"
        )

        # 5. 检查所有匹配的仓位是否全亏，且方向符合各自的ai_prediction_ref
        all_lost = True
        all_ai_matched = True
        total_loss = Decimal("0")

        for pos in matched_positions:
            # 检查是否亏损
            if pos.profit_loss > Decimal("0"):
                all_lost = False
                break

            # 检查方向是否符合ai_prediction_ref
            if not pos.ai_prediction_ref:
                all_ai_matched = False
                break
            if not ((pos.direction.upper() == pos.ai_prediction_ref.upper()) or
                    (
                            {"LONG": "BULLISH",
                             "SHORT": "BEARISH"}[pos.direction.upper()] == pos.ai_prediction_ref.upper()
                    )):
                all_ai_matched = False
                break

            # 累计亏损金额
            total_loss += abs(pos.profit_loss)

        if not all_lost:
            logger.info(
                f"[INSURANCE_CHECK_NOT_ALL_LOST] Not all positions are lost: position_id={position.id}, " \
                f"matched_positions={[p.id for p in matched_positions]}"
            )
            return

        if not all_ai_matched:
            logger.info(
                f"[INSURANCE_CHECK_AI_DIRECTION_MISMATCH] AI direction mismatch: position_id={position.id}, " \
                f"matched_positions={[p.id for p in matched_positions]}"
            )
            return

        logger.info(
            f"[INSURANCE_CHECK_ALL_LOST_MATCHED] All positions lost and AI directions matched: position_id={position.id}, " \
            f"total_loss={total_loss}"
        )

        # 6. 检查用户余额是否满足条件
        # 获取用户当前余额
        result = await db.execute(
            select(UserBalance)
            .where(
                UserBalance.user_id == position.user_id,
                UserBalance.chain_id == 0,  # 平台内部
                UserBalance.token_symbol == currency
            )
        )

        user_balance = result.scalar_one_or_none()
        current_balance = user_balance.balance if user_balance else Decimal("0")

        # 计算总余额（当前余额 + 总亏损）
        total_balance = current_balance + total_loss

        if total_balance < matched_tier_value:
            logger.info(
                f"[INSURANCE_CHECK_BALANCE_INSUFFICIENT] Insufficient total balance: position_id={position.id}, " \
                f"current_balance={current_balance}, total_loss={total_loss}, " \
                f"total_balance={total_balance}, required={matched_tier_value}"
            )
            return

        logger.info(
            f"[INSURANCE_CHECK_BALANCE_SUFFICIENT] Total balance sufficient: position_id={position.id}, " \
            f"total_balance={total_balance}, required={matched_tier_value}"
        )

        # 7. 检查所有仓位是否在user_insurance_wallet_log中有记录
        position_ids = [p.id for p in matched_positions]

        result = await db.execute(
            select(UserInsuranceWalletLog.source_id)
            .where(
                UserInsuranceWalletLog.user_id == position.user_id,
                UserInsuranceWalletLog.source_id.in_(position_ids)
            )
        )

        found_source_ids = set(result.scalars().all())

        if len(found_source_ids) != len(position_ids):
            missing_ids = [pid for pid in position_ids if pid not in found_source_ids]
            logger.info(
                f"[INSURANCE_CHECK_LOGS_MISSING] Missing insurance logs: position_id={position.id}, " \
                f"missing_ids={missing_ids}"
            )
            return

        logger.info(
            f"[INSURANCE_CHECK_LOGS_FOUND] All insurance logs found: position_id={position.id}, " \
            f"position_ids={position_ids}"
        )

        # 获取赔付比例
        compensation_ratio = insurance_config.get('compensation_ratio', 0.8)  # 默认0.8

        # 计算赔付金额
        compensation_amount = total_loss * Decimal(str(compensation_ratio))

        logger.info(
            f"[INSURANCE_CHECK_COMPENSATION_CALC] Calculated compensation: position_id={position.id}, " \
            f"total_loss={total_loss}, compensation_ratio={compensation_ratio}, " \
            f"compensation_amount={compensation_amount}"
        )

        # 调用BalanceService.add_user_balance方法增加用户余额
        await self.balance_service.add_user_balance(
            user_id=position.user_id,
            chain_id=0,  # 平台内部
            token_symbol=currency,
            trade_item=Constants.TRADE_ITEM["INSURANCE_COMPENSATION"],
            title="Insurance Compensation",
            amount=compensation_amount,
            source_id=position.id,  # 使用当前仓位ID作为来源ID
            session=db
        )

        logger.info(
            f"[INSURANCE_COMPENSATION_SUCCESS] Compensation added to user balance: user_id={position.user_id}, " \
            f"currency={currency}, compensation_amount={compensation_amount}, " \
            f"source_position={position.id}"
        )

        # 所有条件都满足，记录保险条件满足日志
        logger.info(
            f"[INSURANCE_CHECK_SUCCESS] All insurance conditions met: user_id={position.user_id}, " \
            f"position_ids={position_ids}, currency={currency}, tiers={matched_tier_value}, " \
            f"total_balance={total_balance}, total_loss={total_loss}, compensation_amount={compensation_amount}",
            extra={
                "user_id": position.user_id,
                "position_ids": position_ids,
                "currency": currency,
                "tier_value": str(matched_tier_value),
                "total_balance": str(total_balance),
                "total_loss": str(total_loss),
                "compensation_amount": str(compensation_amount),
                "service": "settlement"
            }
        )

    async def check_event_insurance_conditions(
            self,
            db: AsyncSession,
            position: Position,
    ) -> None:
        """
        检查事件合约保险条件

        触发条件须满足以下所有：
        1. 当前结算的仓位必须是亏损的（调用前已检查）
        2. user_insurance_wallet_log表中核实该仓位ID有对应的扣费记录
        3. 仓位的token_symbol是TAKER
        4. 下单金额小于等于资金可用余额的10%

        目前满足条件后仅需打日志而不需要实现赔付。
        """
        logger.info(
            f"[EVENT_INSURANCE_CHECK_START] position_id={position.id}, user_id={position.user_id}, "
            f"token_symbol={position.token_symbol}, amount={position.amount}"
        )

        # 1. 检查 token_symbol 是否为 TAKER
        if position.token_symbol != "TAKER":
            logger.info(
                f"[EVENT_INSURANCE_CHECK_FAIL] Token symbol mismatch: position_id={position.id}, "
                f"token_symbol={position.token_symbol}, expected=TAKER"
            )
            return

        # 2. 检查下单金额是否小于等于资金可用余额的10%
        # 使用 balance_service 获取用户的余额记录
        user_balance = await self.balance_service.get_or_create_balance(
            user_id=position.user_id,
            chain_id=0,  # 平台内部
            token_symbol=position.token_symbol,
            token_address=None,
            session=db
        )

        # 计算下单时的可用余额（扣除仓位亏损之前）
        # 注意：position.profit_loss 在亏损时为负数
        # 下单时可用余额 = 当前余额 + 亏损额（如果是亏损的话） - 冻结余额
        loss_amount = abs(position.profit_loss) if position.profit_loss < 0 else Decimal("0")
        available_balance_before_loss = user_balance.balance + loss_amount - user_balance.frozen_balance

        # 计算可用余额的10%
        balance_10_percent = available_balance_before_loss * Decimal("0.1")

        logger.info(
            f"[EVENT_INSURANCE_CHECK_BALANCE] Checking balance condition: position_id={position.id}, "
            f"user_id={position.user_id}, current_balance={user_balance.balance}, "
            f"frozen_balance={user_balance.frozen_balance}, loss_amount={loss_amount}, "
            f"available_balance_before_loss={available_balance_before_loss}, "
            f"balance_10_percent={balance_10_percent}, position_amount={position.amount}"
        )

        # 检查下单金额是否小于等于可用余额的10%
        if position.amount > balance_10_percent:
            logger.info(
                f"[EVENT_INSURANCE_CHECK_FAIL] Position amount exceeds 10% of available balance: "
                f"position_id={position.id}, position_amount={position.amount}, "
                f"balance_10_percent={balance_10_percent}, "
                f"available_balance_before_loss={available_balance_before_loss}"
            )
            return

        logger.info(
            f"[EVENT_INSURANCE_CHECK_BALANCE_PASSED] Position amount within 10% of available balance: "
            f"position_id={position.id}, position_amount={position.amount}, "
            f"balance_10_percent={balance_10_percent}, "
            f"available_balance_before_loss={available_balance_before_loss}"
        )

        # 3. 检查 user_insurance_wallet_log 表中是否有对应的扣费记录
        # 查询 trade_type=1 (支出) 且 source_id=position.id 的记录
        result = await db.execute(
            select(UserInsuranceWalletLog)
            .where(
                UserInsuranceWalletLog.user_id == position.user_id,
                UserInsuranceWalletLog.source_id == position.id,
                UserInsuranceWalletLog.trade_type == 1  # 支出
            )
        )
        log_record = result.scalar_one_or_none()

        if not log_record:
            logger.info(
                f"[EVENT_INSURANCE_CHECK_FAIL] No deduction log found: position_id={position.id}, "
                f"user_id={position.user_id}"
            )
            return

        # 所有条件满足，执行赔付逻辑
        # 赔付金额为亏损额（不再计算 90% 比例，也不再增加用户余额，而是直接记录为投资）
        # 注意：position.profit_loss 在亏损时为负数，需要取绝对值
        loss_amount = abs(position.profit_loss)

        logger.info(
            f"[EVENT_INSURANCE_COMPENSATION_EXEC] Executing event insurance compensation: "
            f"position_id={position.id}, loss_amount={loss_amount}"
        )

        # 调用 DistributionHandleService.insertUserInvestment 方法记录投资
        await self.distribution_handle_service.insertUserInvestment(
            user_id=position.user_id,
            taker_quantity=loss_amount,
            db=db
        )

        logger.info(
            f"[EVENT_INSURANCE_CHECK_SUCCESS] All event insurance conditions met and investment recorded: "
            f"position_id={position.id}, user_id={position.user_id}, "
            f"amount={position.amount}, loss={loss_amount}. "
            f"Event insurance claim qualification triggered and executed."
        )


# 创建全局服务实例
settlement_service = SettlementService()
