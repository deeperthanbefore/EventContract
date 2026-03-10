"""
持仓服务模块

提供持仓创建、查询和管理的业务逻辑
"""
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from models.position import Position
from models.distribution_handle_queue import DistributionHandleQueue
from models.coin_info import CoinInfo
from services.balance_service import BalanceService
from services.price_service import PriceService
from services.precision_service import PrecisionService
from services.slippage_service import SlippageService
from services.market_subscription_service import (
    get_market_redis_client,
    handle_subscribe,
    handle_unsubscribe
)

from utils.constants import Constants

# 配置日志
logger = logging.getLogger(__name__)


class InsufficientBalanceError(Exception):
    """余额不足错误"""
    pass


class InvalidTimeframeError(Exception):
    """无效的时间周期错误"""
    pass


class InvalidSymbolError(Exception):
    """无效的交易对错误"""
    pass


class PositionNotFoundError(Exception):
    """持仓不存在错误"""
    pass


class MarketNotOpenError(Exception):
    """当前市场未开盘错误"""
    pass


# 支持的时间周期映射（显示格式 -> 分钟数）
TIMEFRAME_MINUTES = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
    "1w": 10080,
}

# 开仓已开放的时间周期（其余周期仍可用于历史数据/结算等场景）
OPEN_POSITION_TIMEFRAMES = {"1m", "5m", "15m", "1h"}


class PositionService:
    """
    持仓服务类（单例模式）
    
    提供持仓相关的业务逻辑处理，包括：
    - 创建持仓（包含余额冻结和价格快照）
    - 查询用户持仓列表
    - 查询指定持仓详情
    - 计算结算时间
    """
    
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """初始化持仓服务（仅首次调用时执行）"""
        if PositionService._initialized:
            return
        PositionService._initialized = True

        self.balance_service = BalanceService()
        self.price_service = PriceService()
        self.precision_service = PrecisionService()
        self.slippage_service = SlippageService()
    
    @staticmethod
    def calculate_settlement_time(
        created_at: datetime,
        timeframe: str
    ) -> datetime:
        """
        计算下一个 K 线周期开始时间
        
        Args:
            created_at: 持仓创建时间（UTC）
            timeframe: 时间周期（1m, 15m, 1h, 4h, 1d, 1w）
        
        Returns:
            datetime: 下一个 K 线周期开始时间（UTC）
        
        Raises:
            InvalidTimeframeError: 无效的时间周期
        
        Examples:
            >>> # 创建时间：10:37:25
            >>> created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
            >>> calculate_settlement_time(created_at, "15m")
            datetime(2025, 1, 15, 10, 45, 0, tzinfo=timezone.utc)  # 下一个 15 分钟周期
            
            >>> calculate_settlement_time(created_at, "1h")
            datetime(2025, 1, 15, 11, 0, 0, tzinfo=timezone.utc)  # 下一个小时
        
        Note:
            - 所有时间使用 UTC 时区
            - 结算时间对齐到周期边界（秒和微秒归零）
            - 1d 周期对齐到 00:00:00 UTC
            - 1w 周期对齐到周一 00:00:00 UTC
        """
        if timeframe not in TIMEFRAME_MINUTES:
            raise InvalidTimeframeError(
                f"Invalid timeframe: {timeframe}. "
                f"Supported: {list(TIMEFRAME_MINUTES.keys())}"
            )
        
        # 确保时间是 UTC
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        elif created_at.tzinfo != timezone.utc:
            created_at = created_at.astimezone(timezone.utc)
        
        # 获取周期分钟数
        minutes = TIMEFRAME_MINUTES[timeframe]
        
        # 处理不同的时间周期
        if timeframe == "1w":
            # 周线：对齐到下周一 00:00:00 UTC
            # weekday(): 0=周一, 6=周日
            days_until_next_monday = (7 - created_at.weekday()) % 7
            if days_until_next_monday == 0:
                # 如果今天是周一，总是等到下周一
                # 即使正好在 00:00:00 创建，也应该等到下周一
                days_until_next_monday = 7
            
            next_monday = created_at.date() + timedelta(days=days_until_next_monday)
            settlement_time = datetime.combine(
                next_monday,
                datetime.min.time(),
                tzinfo=timezone.utc
            )
        
        elif timeframe == "1d":
            # 日线：对齐到下一个 00:00:00 UTC
            # 即使创建时间正好在 00:00:00，也应该等到下一天
            next_day = created_at.date() + timedelta(days=1)
            
            settlement_time = datetime.combine(
                next_day,
                datetime.min.time(),
                tzinfo=timezone.utc
            )
        
        else:
            # 分钟级周期：对齐到下一个周期边界
            # 计算当前时间距离 epoch 的总分钟数
            epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
            total_minutes = int((created_at - epoch).total_seconds() / 60)
            
            # 计算下一个周期边界
            next_period_minutes = ((total_minutes // minutes) + 1) * minutes
            
            # 转换回 datetime
            settlement_time = epoch + timedelta(minutes=next_period_minutes)
        
        logger.info(
            f"Calculated settlement time: created_at={created_at.isoformat()}, "
            f"timeframe={timeframe}, settlement_time={settlement_time.isoformat()}"
        )
        
        return settlement_time
    
    async def create_position(
        self,
        db: AsyncSession,
        user_id: int,
        symbol: str,
        direction: str,
        amount: Decimal,
        token_symbol: str,
        timeframe: str,
        type: int = 0,
        ai_prediction_ref: str = ""
    ) -> Position:
        """
        创建持仓
        
        业务流程：
        1. 验证参数（时间周期、交易方向、金额、类型）
        2. 转换交易对符号为币安格式
        3. 从币安 API 获取当前市场价格
        4. 创建开仓价格快照
        5. 验证用户余额是否充足
        6. 冻结用户余额
        7. 计算结算时间
        8. 创建持仓记录
        9. 提交事务
        
        Args:
            db: 数据库会话
            user_id: 用户 ID
            symbol: 交易对符号（显示格式，如 BTC/TAKER、BTCUSDT、XAUUSD）
            direction: 交易方向（"LONG" 或 "SHORT"）
            amount: 持仓金额
            token_symbol: 持仓金额的代币符号（如 "TAKER"）
            timeframe: 时间周期（1m, 15m, 1h, 4h, 1d, 1w）
            type: 仓位类型（0=普通仓位, 1=AI预测仓位），默认值 0
        
        Returns:
            Position: 创建的持仓记录
        
        Raises:
            InvalidTimeframeError: 无效的时间周期
            InvalidSymbolError: 无效的交易对
            InsufficientBalanceError: 余额不足
            ValueError: 参数验证失败
        
        Note:
            - 使用数据库事务确保原子性
            - 余额冻结和持仓创建在同一事务中
            - 如果任何步骤失败，整个事务回滚
        """
        logger.info(
            f"Creating position: user_id={user_id}, symbol={symbol}, "
            f"direction={direction}, amount={amount}, token_symbol={token_symbol}, "
            f"timeframe={timeframe}, type={type}"
        )
        
        # 0. 显式订阅行情（确保价格引擎开始获取数据）
        # 需求：增加开仓前显式对交易对进行行情订阅的逻辑
        subscribed = False
        redis_client = await get_market_redis_client()
        if redis_client:
            try:
                await handle_subscribe(redis_client, symbol)
                subscribed = True
                logger.info(f"Explicitly subscribed to market data for {symbol} before opening position")
            except Exception as e:
                logger.error(f"Failed to subscribe to market data for {symbol}: {e}")
                raise

        try:
            # 0.5 检查市场交易时间限制（外汇和大宗商品只在UTC 0-20点开放）
            await self._check_market_trading_time(db, symbol)

            # 1. 验证参数
            if direction not in ("LONG", "SHORT"):
                raise ValueError(
                    f"Invalid direction: {direction}. Must be 'LONG' or 'SHORT'"
                )
            
            normalized_token_symbol = token_symbol.upper()
            min_amount = Decimal("1") if normalized_token_symbol == "TAKER" else Decimal("0.1")
            if amount < min_amount:
                logger.warning(
                    "Invalid amount for opening position: user_id=%s, token_symbol=%s, amount=%s, min_amount=%s",
                    user_id,
                    normalized_token_symbol,
                    amount,
                    min_amount,
                )
                raise ValueError(
                    f"Amount must be at least {min_amount} for token {normalized_token_symbol}, got {amount}"
                )
            # if amount > Decimal("22400"):
            #     raise ValueError(f"Amount must not exceed 22400, got {amount}")
            
            if timeframe not in TIMEFRAME_MINUTES:
                raise InvalidTimeframeError(
                    f"Invalid timeframe: {timeframe}. "
                    f"Supported: {list(TIMEFRAME_MINUTES.keys())}"
                )
            
            if timeframe not in OPEN_POSITION_TIMEFRAMES:
                raise InvalidTimeframeError("Not open yet")
            
            try:
                # 3. 从价格服务获取当前价格（缓存优先，回退到币安 API）
                # 需求 2.1: 开仓时首先尝试从 Redis 缓存获取价格
                # 需求 2.6: 记录价格来源
                
                # 确保 Redis 连接已建立
                if not self.price_service.is_redis_connected:
                    await self.price_service.connect_redis()
                
                # 增加开仓时的价格检查逻辑：检查 Redis 中缓存的价格数据
                cached_price = await self.price_service.get_cached_price(symbol)
                if cached_price is None:
                    logger.warning(f"Reject opening position for {symbol}: No price data in Redis cache")
                    raise MarketNotOpenError("当前市场未开盘")
                
                # 检查最新价格数据是否在 5 分钟之内
                now = datetime.now(timezone.utc)
                price_time = cached_price.timestamp
                if price_time.tzinfo is None:
                    price_time = price_time.replace(tzinfo=timezone.utc)
                
                age_seconds = (now - price_time).total_seconds()
                if age_seconds > 300:  # 5 minutes
                    logger.warning(
                        f"Reject opening position for {symbol}: Price data is too old ({age_seconds:.1f}s), "
                        f"last update: {price_time.isoformat()}"
                    )
                    raise MarketNotOpenError("当前市场未开盘")

                # 优化：既然已经获取了验证过的 cached_price，如果它足够新鲜（在 PriceService 定义的 2s 内），
                # 则直接使用，避免 get_current_price 内部再次发起重复的 Redis 查询。
                if age_seconds <= self.price_service.cache_max_age_seconds:
                    original_open_price = cached_price.price
                    price_source = self.price_service.SOURCE_REDIS_CACHE
                    logger.info(f"Using validated fresh cached price for {symbol}: {original_open_price}")
                else:
                    # 如果缓存虽然在 5 分钟内（市场视为已开盘），但超过了常规新鲜度（2秒），
                    # 则仍然调用 get_current_price 尝试从数据源 API 获取更及时的价格。
                    logger.info(
                        f"Cached price for {symbol} is slightly stale ({age_seconds:.1f}s), "
                        f"attempting fallback to data sources"
                    )
                    original_open_price, price_source = await self.price_service.get_current_price(symbol)
                logger.info(
                    f"Fetched original open price for {symbol}: {original_open_price}, source={price_source}"
                )
                
                # 4. 计算滑点比例并调整开仓价格
                slippage_ratio = await self.slippage_service.get_slippage_ratio(
                    db=db,
                    position_type=type,
                    amount=amount,
                    token_symbol=token_symbol,
                    symbol=symbol
                )
                
                # 根据滑点比例调整开仓价格
                open_price = self.slippage_service.calculate_slippage(
                    slippage_ratio=slippage_ratio,
                    open_price=original_open_price,
                    direction=direction
                )
                
                logger.info(
                    f"Adjusted open price with slippage: original={original_open_price}, "
                    f"slippage_ratio={slippage_ratio}, direction={direction}, adjusted={open_price}"
                )
                
                # 需求：价格精度校准 - 根据 coin_info.decimal_precision 校准价格
                precision = await self.precision_service.get_precision(db=db, symbol=symbol)
                if precision is not None:
                    # 使用 precision_service 的 calibrate_price 方法获取校准后的价格字符串，然后转换回 Decimal 存储
                    calibrated_price_str = self.precision_service.calibrate_price(price=open_price, precision=precision)
                    if calibrated_price_str is not None:
                        open_price = Decimal(calibrated_price_str)
                        logger.info(
                            f"Calibrated open price with precision: original={open_price}, "
                            f"precision={precision}, calibrated={open_price}"
                        )
                
            except MarketNotOpenError:
                # 直接向上抛出市场未开盘错误，不包装成 InvalidSymbolError
                raise
            except Exception as e:
                logger.error(
                    f"Failed to fetch price for {symbol}: {e}",
                    extra={
                        "symbol": symbol,
                        "user_id": user_id,
                        "error_type": e.__class__.__name__,
                        "service": "position"
                    }
                )
                raise InvalidSymbolError(
                    f"Failed to fetch price for {symbol}: {str(e)}"
                ) from e
            
            # 5. 创建开仓价格快照（先创建，position_id 稍后更新）
            # 需求 2.6: 使用正确的价格来源（REDIS_CACHE 或 SOURCE_TICKER）
            price_snapshot = await self.price_service.create_price_snapshot(
                db=db,
                symbol=symbol,
                price=open_price,
                source=price_source,
                position_id=None  # 稍后更新
            )

            # 5. 验证用户余额是否充足
            # 使用 chain_id=0 表示平台内部代币
            chain_id = 0
            token_address = None
            
            try:
                # 获取或创建余额记录
                user_balance = await self.balance_service.get_or_create_balance(
                    user_id=user_id,
                    chain_id=chain_id,
                    token_symbol=token_symbol,
                    token_address=token_address,
                    session=db,
                    for_update=True
                )
                
                # 计算可用余额
                available_balance = user_balance.balance - user_balance.frozen_balance
                
                if available_balance < amount:
                    logger.warning(
                        f"Insufficient balance: user_id={user_id}, "
                        f"available={available_balance}, required={amount}"
                    )
                    raise InsufficientBalanceError(
                        f"Insufficient balance: available {available_balance}, "
                        f"required {amount}"
                    )
                
                # 6. 冻结用户余额
                original_frozen = user_balance.frozen_balance
                updated_balance = await self.balance_service.freeze_balance(
                    user_id=user_id,
                    chain_id=chain_id,
                    token_symbol=token_symbol,
                    token_address=token_address,
                    amount=amount,
                    session=db
                )
                # 验证冻结操作是否成功
                expected_frozen = original_frozen + amount
                if updated_balance.frozen_balance != expected_frozen:
                    logger.error(
                        f"Freeze balance verification failed: user_id={user_id}, "
                        f"token_symbol={token_symbol}, original_frozen={original_frozen}, "
                        f"amount={amount}, expected={expected_frozen}, got={updated_balance.frozen_balance}"
                    )
                    raise ValueError(
                        f"Freeze balance operation failed: expected frozen balance {expected_frozen}, got {updated_balance.frozen_balance}"
                    )
                logger.info(f"Frozen balance: user_id={user_id}, amount={amount}, new_frozen={updated_balance.frozen_balance}")
                
            except ValueError as e:
                logger.error(
                    f"Balance operation failed: {e}",
                    extra={
                        "user_id": user_id,
                        "token_symbol": token_symbol,
                        "amount": str(amount),
                        "available_balance": str(available_balance) if 'available_balance' in locals() else "unknown",
                        "error_type": type(e).__name__,
                        "service": "position"
                    }
                )
                raise InsufficientBalanceError(str(e)) from e
            
            # 7. 计算结算时间
            created_at = datetime.now(timezone.utc)
            settlement_time = self.calculate_settlement_time(created_at, timeframe)
            
            # 8. 创建持仓记录 - 存储平台格式（如 BTC/TAKER、BTCUSDT、XAUUSD）
            position = Position(
                user_id=user_id,
                symbol=symbol,  # 存储平台格式
                direction=direction,
                open_price=open_price,
                amount=amount,
                token_symbol=token_symbol,
                timeframe=timeframe,
                status="ACTIVE",
                type=type,  # 仓位类型
                ai_prediction_ref=ai_prediction_ref,
                settlement_time=settlement_time,
                created_at=created_at
            )
            
            db.add(position)
            await db.flush()  # 刷新以获取 position.id
            
            # 更新价格快照的 position_id
            price_snapshot.position_id = position.id

            # 9. 创建分销处理队列表（必须在 flush 之后，确保 position.id 已生成）
            distribution_handle_queue = DistributionHandleQueue(
                source_id=position.id,
                type=Constants.HANDLE_TYPE["CREATE_ORDER"],
                handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                created_at=created_at
            )
            db.add(distribution_handle_queue)
            
            # 10. 提交事务（由调用方控制）
            logger.info(
                f"Position created successfully: id={position.id}, "
                f"settlement_time={settlement_time.isoformat()}"
            )
            
            return position

        finally:
            # 不论什么情况都取消订阅，并回收同一个 Redis 客户端
            if redis_client:
                try:
                    if subscribed:
                        await handle_unsubscribe(redis_client, symbol)
                        logger.info(f"Unsubscribed from market data for {symbol} after position creation process")
                except Exception as unsub_e:
                    logger.error(f"Failed to unsubscribe after position creation: {unsub_e}")
                finally:
                    try:
                        await redis_client.aclose()
                    except AttributeError:
                        await redis_client.close()
                    except Exception as close_e:
                        logger.warning(f"Failed to close market redis client: {close_e}")
    
    async def get_user_positions(
        self,
        db: AsyncSession,
        user_id: int,
        status: Optional[str] = None,
        type: int = 0
    ) -> List[Position]:
        """
        获取用户持仓列表
        
        Args:
            db: 数据库会话
            user_id: 用户 ID
            status: 持仓状态筛选（可选）
                   - None: 返回所有持仓
                   - "ACTIVE": 仅返回活跃持仓
                   - "PENDING_SETTLEMENT": 仅返回待结算持仓
                   - "SETTLED": 仅返回已结算持仓
            type: 仓位类型筛选（0=普通仓位, 1=AI预测仓位），默认值 0
        
        Returns:
            List[Position]: 持仓列表，按创建时间倒序排列
        
        Note:
            - 使用索引 idx_user_status_type 优化查询
            - 按创建时间倒序排列（最新的在前）
        """
        logger.info(f"Fetching positions: user_id={user_id}, status={status}, type={type}")
        
        # 构建查询
        query = select(Position).where(Position.user_id == user_id)
        
        # 添加状态筛选
        if status is not None:
            query = query.where(Position.status == status)
        
        # 添加类型筛选
        query = query.where(Position.type == type)
        
        # 按创建时间倒序排列
        query = query.order_by(Position.created_at.desc())
        
        # 执行查询
        result = await db.execute(query)
        positions = list(result.scalars().all())
        
        logger.info(f"Found {len(positions)} positions for user {user_id}")
        
        return positions

    async def get_user_positions_paginated(
        self,
        db: AsyncSession,
        user_id: int,
        page: int = 1,
        limit: int = 20,
        status: Optional[str] = None,
        type: int = 0
    ) -> tuple[List[Position], int]:
        """
        分页获取用户持仓列表

        Args:
            db: 数据库会话
            user_id: 用户 ID
            page: 页码（从 1 开始）
            limit: 每页数量
            status: 持仓状态筛选（可选）
            type: 仓位类型筛选（0=普通仓位, 1=AI预测仓位）

        Returns:
            tuple[List[Position], int]: (当前页持仓列表, 总数量)
        """
        logger.info(
            f"Fetching paginated positions: user_id={user_id}, status={status}, "
            f"type={type}, page={page}, limit={limit}"
        )

        base_query = select(Position).where(Position.user_id == user_id)
        if status is not None:
            base_query = base_query.where(Position.status == status)
        base_query = base_query.where(Position.type == type)

        total_query = select(func.count()).select_from(base_query.subquery())
        total_result = await db.execute(total_query)
        total = int(total_result.scalar_one() or 0)

        offset = (page - 1) * limit
        paginated_query = (
            base_query
            .order_by(Position.created_at.desc())
            .offset(offset)
            .limit(limit)
        )

        result = await db.execute(paginated_query)
        positions = list(result.scalars().all())

        logger.info(
            f"Found paginated positions: user_id={user_id}, page={page}, "
            f"limit={limit}, returned={len(positions)}, total={total}"
        )
        return positions, total
    
    async def get_position_by_id(
        self,
        db: AsyncSession,
        position_id: int,
        user_id: int
    ) -> Optional[Position]:
        """
        获取指定持仓详情
        
        Args:
            db: 数据库会话
            position_id: 持仓 ID
            user_id: 用户 ID（用于权限验证）
        
        Returns:
            Optional[Position]: 持仓记录，如果不存在或不属于该用户则返回 None
        
        Raises:
            PositionNotFoundError: 持仓不存在或不属于该用户
        
        Note:
            - 验证持仓是否属于指定用户（权限检查）
            - 如果持仓不存在或不属于该用户，抛出异常
        """
        logger.info(f"Fetching position: id={position_id}, user_id={user_id}")
        
        # 查询持仓
        result = await db.execute(
            select(Position).where(
                Position.id == position_id,
                Position.user_id == user_id
            )
        )
        position = result.scalar_one_or_none()
        
        if position is None:
            logger.warning(
                f"Position not found or access denied: "
                f"id={position_id}, user_id={user_id}"
            )
            raise PositionNotFoundError(
                f"Position {position_id} not found or access denied"
            )
        
        logger.info(f"Position found: {position}")
        
        return position

    async def _check_market_trading_time(
        self,
        db: AsyncSession,
        symbol: str
    ) -> None:
        """
        检查市场交易时间限制

        对于外汇和大宗商品市场，只在UTC时间0点到20点之间开放交易。

        Args:
            db: 数据库会话
            symbol: 交易对符号（如 BTC/TAKER、BTCUSDT、XAUUSD）

        Raises:
            MarketNotOpenError: 当前市场未在交易时间内
        """
        # 直接使用市场符号查询 CoinInfo
        # CoinInfo.symbol 存储的是完整的市场符号，如 "BTC/TAKER"、"BTCUSDT"、"XAUUSD"
        result = await db.execute(
            select(CoinInfo).where(CoinInfo.symbol == symbol)
        )
        coin_info = result.scalar_one_or_none()

        if coin_info is None:
            # 如果找不到对应的coin_info，跳过时间限制检查
            logger.warning(f"CoinInfo not found for symbol {symbol}, skipping trading time check")
            return

        # 外汇市场类型 = 1，大宗商品市场类型 = 2
        if coin_info.type in (1, 2):
            # 获取当前UTC时间
            now = datetime.now(timezone.utc)
            current_hour = now.hour

            # 检查是否在0点到20点之间（不包括20点）
            if current_hour >= 20:
                market_type_name = "外汇" if coin_info.type == 1 else "大宗商品"
                logger.warning(
                    f"Market {market_type_name} ({symbol}) is closed. "
                    f"Current UTC time: {now.hour}:00:00. "
                    f"Trading hours: 00:00-20:00 UTC"
                )
                raise MarketNotOpenError(
                    f"{market_type_name}市场只在UTC时间0点到20点之间开放，"
                    f"当前时间（UTC {current_hour}:00）不在交易时间内"
                )

            logger.info(
                f"Market {symbol} (type={coin_info.type}) trading time check passed. "
                f"Current UTC time: {now.hour}:00:00"
            )
