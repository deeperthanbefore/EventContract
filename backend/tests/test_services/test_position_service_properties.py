"""
持仓服务属性测试

使用 Hypothesis 进行属性测试，验证持仓服务的正确性属性
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, patch
from hypothesis import given, strategies as st, settings, HealthCheck
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete

import sys
sys.path.insert(0, '/app')

from models.user import User
from models.user_balance import UserBalance
from models.position import Position
from models.price_snapshot import PriceSnapshot
from services.position_service import (
    PositionService,
    InsufficientBalanceError,
    InvalidTimeframeError,
    TIMEFRAME_MINUTES,
    OPEN_POSITION_TIMEFRAMES,
)
from services.price_service import PriceData


# 配置 Hypothesis 设置
settings.register_profile(
    "ci",
    max_examples=50,  # 减少示例数量以加快测试
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("ci")


class TestPositionServiceProperties:
    """持仓服务属性测试类"""
    
    @pytest.fixture
    def position_service(self):
        """创建持仓服务实例并进行必要的 Mock"""
        service = PositionService()
        
        # 统一 Mock get_cached_price，返回新鲜的价格
        # 注意：这里我们直接在实例上设置 AsyncMock
        service.price_service.get_cached_price = AsyncMock(return_value=PriceData(
            symbol="BTC/TAKER",
            price=Decimal("45000.50"),
            real_price=Decimal("45000.50"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=False
        ))
        service.price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
        service.price_service._redis_connected = True
        
        return service
    
    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        """创建测试用户"""
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user
    
    # ==================== Property 1: 结算时间计算正确性 ====================
    
    @given(
        created_at=st.datetimes(
            min_value=datetime(2025, 1, 1),
            max_value=datetime(2025, 12, 31),
            timezones=st.just(timezone.utc)
        ),
        timeframe=st.sampled_from(["1m", "15m", "1h", "4h", "1d", "1w"])
    )
    @settings(max_examples=50)
    def test_property_settlement_time_calculation(
        self,
        position_service: PositionService,
        created_at: datetime,
        timeframe: str
    ):
        """
        **Feature: instant-contract-trading, Property 1: 结算时间计算正确性**
        
        对于任意的持仓创建时间和时间周期，计算出的结算时间应该总是下一个 K 线周期的开始时间点（基于 UTC 时间）
        
        **验证需求: 1.7, 2.1**
        """
        settlement_time = position_service.calculate_settlement_time(
            created_at, timeframe
        )
        
        # 验证结算时间在创建时间之后
        assert settlement_time > created_at, \
            f"Settlement time {settlement_time} should be after created_at {created_at}"
        
        # 验证结算时间使用 UTC 时区
        assert settlement_time.tzinfo == timezone.utc, \
            "Settlement time must use UTC timezone"
        
        # 验证结算时间对齐到周期边界
        if timeframe == "1m":
            # 1 分钟周期：秒和微秒应该为 0
            assert settlement_time.second == 0, \
                f"1m timeframe: seconds should be 0, got {settlement_time.second}"
            assert settlement_time.microsecond == 0, \
                f"1m timeframe: microseconds should be 0"
        
        elif timeframe == "15m":
            # 15 分钟周期：分钟应该是 15 的倍数，秒和微秒为 0
            assert settlement_time.minute % 15 == 0, \
                f"15m timeframe: minutes should be multiple of 15, got {settlement_time.minute}"
            assert settlement_time.second == 0, \
                f"15m timeframe: seconds should be 0"
            assert settlement_time.microsecond == 0, \
                f"15m timeframe: microseconds should be 0"
        
        elif timeframe == "1h":
            # 1 小时周期：分钟、秒和微秒应该为 0
            assert settlement_time.minute == 0, \
                f"1h timeframe: minutes should be 0, got {settlement_time.minute}"
            assert settlement_time.second == 0, \
                f"1h timeframe: seconds should be 0"
            assert settlement_time.microsecond == 0, \
                f"1h timeframe: microseconds should be 0"
        
        elif timeframe == "4h":
            # 4 小时周期：小时应该是 4 的倍数，分钟、秒和微秒为 0
            assert settlement_time.hour % 4 == 0, \
                f"4h timeframe: hours should be multiple of 4, got {settlement_time.hour}"
            assert settlement_time.minute == 0, \
                f"4h timeframe: minutes should be 0"
            assert settlement_time.second == 0, \
                f"4h timeframe: seconds should be 0"
            assert settlement_time.microsecond == 0, \
                f"4h timeframe: microseconds should be 0"
        
        elif timeframe == "1d":
            # 1 天周期：时间应该是 00:00:00
            assert settlement_time.hour == 0, \
                f"1d timeframe: hour should be 0, got {settlement_time.hour}"
            assert settlement_time.minute == 0, \
                f"1d timeframe: minutes should be 0"
            assert settlement_time.second == 0, \
                f"1d timeframe: seconds should be 0"
            assert settlement_time.microsecond == 0, \
                f"1d timeframe: microseconds should be 0"
        
        elif timeframe == "1w":
            # 1 周周期：应该是周一 00:00:00
            assert settlement_time.weekday() == 0, \
                f"1w timeframe: should be Monday (0), got {settlement_time.weekday()}"
            assert settlement_time.hour == 0, \
                f"1w timeframe: hour should be 0"
            assert settlement_time.minute == 0, \
                f"1w timeframe: minutes should be 0"
            assert settlement_time.second == 0, \
                f"1w timeframe: seconds should be 0"
            assert settlement_time.microsecond == 0, \
                f"1w timeframe: microseconds should be 0"
        
        # 验证结算时间与创建时间的间隔不超过一个周期
        max_interval = timedelta(minutes=TIMEFRAME_MINUTES[timeframe])
        actual_interval = settlement_time - created_at
        
        assert actual_interval <= max_interval, \
            f"Settlement time interval {actual_interval} should not exceed {max_interval}"
    
    # ==================== Property 3: 冻结余额增加 ====================
    
    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        )
    )
    @settings(max_examples=30)
    @pytest.mark.asyncio
    async def test_property_frozen_balance_increase(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 3: 冻结余额增加**
        
        对于任意成功创建的持仓，用户指定代币的冻结余额应该增加等于持仓金额的数值
        
        **验证需求: 1.8**
        """
        # 清理之前的余额记录（避免重复）
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.commit()
        
        # 创建用户余额（确保余额充足）
        initial_balance = amount * 2  # 确保余额充足
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=initial_balance,
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # 记录初始冻结余额
        await test_session.refresh(balance)
        initial_frozen = balance.frozen_balance
        
        # Mock 价格服务和滑点服务调用
        # 设置内部属性以模拟 Redis 已连接
        position_service.price_service._redis_connected = True
        
        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ), patch.object(
            position_service.slippage_service,
            'get_slippage_ratio',
            new_callable=AsyncMock
        ) as mock_get_slippage_ratio, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=Mock
        ) as mock_calculate_slippage, patch.object(
            position_service.price_service,
            'create_price_snapshot',
            new_callable=AsyncMock
        ) as mock_create_price_snapshot:
            # 确保返回正确的元组格式 (price, source)
            mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
            mock_get_slippage_ratio.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = Decimal("45000.50")
            mock_create_price_snapshot.return_value = Mock(position_id=None)
            
            # 创建持仓
            position = await position_service.create_position(
                db=test_session,
                user_id=test_user.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=amount,
                token_symbol="TAKER",
                timeframe="15m"
            )
            
            await test_session.commit()
        
        # 验证冻结余额增加
        await test_session.refresh(balance)
        final_frozen = balance.frozen_balance
        
        assert final_frozen == initial_frozen + amount, \
            f"Frozen balance should increase by {amount}, " \
            f"initial={initial_frozen}, final={final_frozen}"
    
    # ==================== Property 4: 可用余额验证 ====================
    
    @given(
        balance=st.decimals(
            min_value=Decimal("0"),
            max_value=Decimal("10000.0"),
            places=2
        ),
        frozen=st.decimals(
            min_value=Decimal("0"),
            max_value=Decimal("10000.0"),
            places=2
        ),
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("10000.0"),
            places=2
        )
    )
    @settings(max_examples=30)
    @pytest.mark.asyncio
    async def test_property_available_balance_validation(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession,
        balance: Decimal,
        frozen: Decimal,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 4: 可用余额验证**
        
        对于任意的持仓创建请求，如果用户指定代币的可用余额（总余额 - 冻结余额）小于持仓金额，系统应该拒绝创建持仓
        
        **验证需求: 1.9, 1.10**
        """
        # 清理之前的余额记录（避免重复）
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.commit()
        
        # 确保 frozen 不超过 balance
        if frozen > balance:
            frozen = balance
        
        # 创建用户余额
        user_balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=balance,
            frozen_balance=frozen
        )
        test_session.add(user_balance)
        await test_session.commit()
        
        # 计算可用余额
        available = balance - frozen
        
        # Mock 价格服务和滑点服务调用
        # 设置内部属性以模拟 Redis 已连接
        position_service.price_service._redis_connected = True
        
        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ), patch.object(
            position_service.slippage_service,
            'get_slippage_ratio',
            new_callable=AsyncMock
        ) as mock_get_slippage_ratio, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=Mock
        ) as mock_calculate_slippage, patch.object(
            position_service.price_service,
            'create_price_snapshot',
            new_callable=AsyncMock
        ) as mock_create_price_snapshot:
            mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
            mock_get_slippage_ratio.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = Decimal("45000.50")
            mock_create_price_snapshot.return_value = Mock(position_id=None)
            
            if available < amount:
                # 可用余额不足，应该抛出异常
                with pytest.raises(InsufficientBalanceError):
                    await position_service.create_position(
                        db=test_session,
                        user_id=test_user.id,
                        symbol="BTC/TAKER",
                        direction="LONG",
                        amount=amount,
                        token_symbol="TAKER",
                        timeframe="15m"
                    )
                
                # 验证余额没有变化
                await test_session.refresh(user_balance)
                assert user_balance.frozen_balance == frozen, \
                    "Frozen balance should not change when creation fails"
            
            else:
                # 可用余额充足，应该成功创建
                position = await position_service.create_position(
                    db=test_session,
                    user_id=test_user.id,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=amount,
                    token_symbol="TAKER",
                    timeframe="15m"
                )
                
                await test_session.commit()
                
                # 验证持仓创建成功
                assert position.id is not None, \
                    "Position should be created when balance is sufficient"
                
                # 验证冻结余额增加
                await test_session.refresh(user_balance)
                assert user_balance.frozen_balance == frozen + amount, \
                    f"Frozen balance should increase by {amount}"
    
    # ==================== Property 11: 开仓价格快照 ====================
    
    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        ),
        open_price=st.decimals(
            min_value=Decimal("100.0"),
            max_value=Decimal("100000.0"),
            places=2
        ),
        price_source=st.sampled_from(["REDIS_CACHE", "SOURCE_TICKER"])
    )
    @settings(max_examples=30)
    @pytest.mark.asyncio
    async def test_property_open_price_snapshot(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal,
        open_price: Decimal,
        price_source: str
    ):
        """
        **Feature: instant-contract-trading, Property 11: 开仓价格快照**
        
        对于任意创建的持仓，应该同时创建一条对应的开仓价格快照记录
        
        **验证需求: 3.3**
        
        Note: 价格来源可能是 REDIS_CACHE（从价格引擎缓存获取）或 SOURCE_TICKER（从币安 API 获取）
        """
        # 清理之前的余额记录（避免重复）
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.commit()
        
        # 创建用户余额
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=amount * 2,
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # Mock 价格服务和滑点服务
        # 设置内部属性以模拟 Redis 已连接
        position_service.price_service._redis_connected = True
        
        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ) as mock_connect_redis, patch.object(
            position_service.slippage_service,
            'get_slippage_ratio',
            new_callable=AsyncMock
        ) as mock_get_slippage_ratio, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=Mock
        ) as mock_calculate_slippage, patch.object(
            position_service.price_service,
            'create_price_snapshot',
            new_callable=AsyncMock
        ) as mock_create_price_snapshot:
            # 返回价格和来源
            mock_get_price.return_value = (open_price, price_source)
            mock_connect_redis.return_value = None
            mock_get_slippage_ratio.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = open_price
            mock_create_price_snapshot.return_value = Mock(position_id=None)

            # 设置缓存最大有效期为2秒（与代码一致）
            original_cache_max_age = position_service.price_service._cache_max_age_seconds
            position_service.price_service._cache_max_age_seconds = 2

            try:
                # 创建持仓
                position = await position_service.create_position(
                    db=test_session,
                    user_id=test_user.id,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=amount,
                    token_symbol="TAKER",
                    timeframe="15m"
                )

                await test_session.commit()
            finally:
                # 恢复原始值
                position_service.price_service._cache_max_age_seconds = original_cache_max_age

        # 验证 create_price_snapshot 方法被正确调用
        mock_create_price_snapshot.assert_awaited_once()

        # 获取调用参数
        call_args = mock_create_price_snapshot.call_args
        assert call_args is not None
        call_kwargs = call_args.kwargs

        # 验证调用参数
        assert call_kwargs['symbol'] == "BTC/TAKER", \
            f"Snapshot symbol should be BTC/TAKER, got {call_kwargs.get('symbol')}"
        assert call_kwargs['price'] == open_price, \
            f"Snapshot price should be {open_price}, got {call_kwargs.get('price')}"
        # 价格来源应该是 REDIS_CACHE（因为 mock 的缓存时间是当前时间，在2秒内）
        # 注意：由于缓存时间在2秒内，代码会使用 REDIS_CACHE 而不是调用 get_current_price
        expected_source = "REDIS_CACHE"
        assert call_kwargs['source'] == expected_source, \
            f"Snapshot source should be {expected_source}, got {call_kwargs.get('source')}"
        assert call_kwargs['position_id'] is None, \
            f"Snapshot position_id should be None initially, got {call_kwargs.get('position_id')}"
    
    # ==================== Property 13: 持仓创建事务原子性 ====================
    
    @pytest.mark.asyncio
    async def test_property_position_creation_atomicity(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        **Feature: instant-contract-trading, Property 13: 持仓创建事务原子性**
        
        对于任意持仓创建操作，如果持仓记录创建失败，则用户余额不应该被扣除；
        如果余额扣除失败，则持仓记录不应该被创建
        
        **验证需求: 3.5**
        
        Note: 这个测试不使用 @given 装饰器，因为它需要访问 test_user.id，
        而 Hypothesis 在打印失败示例时会触发 SQLAlchemy 的懒加载，导致 MissingGreenlet 错误
        """
        # 获取 user_id（避免在 Hypothesis 错误报告中访问）
        user_id = test_user.id
        
        # 清理之前的余额和持仓记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == user_id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == user_id)
        )
        await test_session.commit()
        
        # 测试多个金额值
        test_amounts = [
            Decimal("1.0"),
            Decimal("10.0"),
            Decimal("100.0"),
            Decimal("500.0")
        ]
        
        for amount in test_amounts:
            # 测试场景: 余额不足导致创建失败
            # 创建余额不足的用户
            insufficient_balance = amount / 2
            balance = UserBalance(
                user_id=user_id,
                chain_id=0,
                token_symbol="TAKER",
                token_address=None,
                balance=insufficient_balance,
                frozen_balance=Decimal("0")
            )
            test_session.add(balance)
            await test_session.commit()
            
            # 记录初始状态
            await test_session.refresh(balance)
            initial_balance = balance.balance
            initial_frozen = balance.frozen_balance
            
            # 查询初始持仓数量
            result = await test_session.execute(
                select(func.count(Position.id)).where(
                    Position.user_id == user_id
                )
            )
            initial_position_count = result.scalar()
            
            # Mock 价格服务和滑点服务调用
            # 设置内部属性以模拟 Redis 已连接
            position_service.price_service._redis_connected = True
            
            with patch.object(
                position_service.price_service,
                'get_current_price',
                new_callable=AsyncMock
            ) as mock_get_price, patch.object(
                position_service.price_service,
                'connect_redis',
                new_callable=AsyncMock
            ), patch.object(
                position_service,
                'slippage_service',
                create_autospec=True
            ) as mock_slippage_service, patch.object(
                position_service.price_service,
                'create_price_snapshot',
                new_callable=AsyncMock
            ) as mock_create_price_snapshot:
                mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
                mock_slippage_service.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
                mock_slippage_service.calculate_slippage = Mock(return_value=Decimal("45000.50"))
                mock_create_price_snapshot.return_value = Mock(position_id=None)
                
                # 尝试创建持仓（应该失败）
                with pytest.raises(InsufficientBalanceError):
                    await position_service.create_position(
                        db=test_session,
                        user_id=user_id,
                        symbol="BTC/TAKER",
                        direction="LONG",
                        amount=amount,
                        token_symbol="TAKER",
                        timeframe="15m"
                    )
                
                # 回滚事务
                await test_session.rollback()
            
            # 验证余额没有变化
            await test_session.refresh(balance)
            assert balance.balance == initial_balance, \
                f"Balance should not change when position creation fails (amount={amount})"
            assert balance.frozen_balance == initial_frozen, \
                f"Frozen balance should not change when position creation fails (amount={amount})"
            
            # 验证持仓没有创建
            result = await test_session.execute(
                select(func.count(Position.id)).where(
                    Position.user_id == user_id
                )
            )
            final_position_count = result.scalar()
            
            assert final_position_count == initial_position_count, \
                f"No position should be created when balance is insufficient (amount={amount})"
            
            # 清理余额记录，准备下一次测试
            await test_session.execute(
                delete(UserBalance).where(
                    UserBalance.user_id == user_id,
                    UserBalance.token_symbol == "TAKER"
                )
            )
            await test_session.commit()
    
    # ==================== Property 3: 创建仓位时 type 值传递 ====================
    
    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        ),
        position_type=st.sampled_from([0, 1])
    )
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_property_position_type_passthrough(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal,
        position_type: int
    ):
        """
        **Feature: position-type-field, Property 3: 创建仓位时 type 值传递**
        
        *For any* 有效的仓位创建请求，创建后的 Position 的 type 值应与请求中指定的 type 值一致
        
        **Validates: Requirements 2.3, 4.3**
        """
        # 清理之前的余额记录（避免重复）
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.commit()
        
        # 创建用户余额（确保余额充足）
        initial_balance = amount * 2
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=initial_balance,
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # Mock 价格服务和滑点服务调用
        position_service.price_service._redis_connected = True
        
        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ), patch.object(
            position_service.slippage_service,
            'get_slippage_ratio',
            new_callable=AsyncMock
        ) as mock_get_slippage_ratio, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=Mock
        ) as mock_calculate_slippage, patch.object(
            position_service.price_service,
            'create_price_snapshot',
            new_callable=AsyncMock
        ) as mock_create_price_snapshot:
            mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
            mock_get_slippage_ratio.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = Decimal("45000.50")
            mock_create_price_snapshot.return_value = Mock(position_id=None)
            
            # 创建持仓，传入 type 参数
            position = await position_service.create_position(
                db=test_session,
                user_id=test_user.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=amount,
                token_symbol="TAKER",
                timeframe="15m",
                type=position_type
            )
            
            await test_session.commit()
        
        # 验证 type 值与传入值一致
        assert position.type == position_type, \
            f"Position type should be {position_type}, got {position.type}"
    
    # ==================== Property 5: 查询筛选 type 正确性 ====================
    
    @given(
        query_type=st.sampled_from([0, 1])
    )
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_property_query_filter_type_correctness(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession,
        query_type: int
    ):
        """
        **Feature: position-type-field, Property 5: 查询筛选 type 正确性**
        
        *For any* 用户拥有的仓位集合，按 type 值查询时，返回的所有仓位的 type 值应与查询参数一致
        
        **Validates: Requirements 3.2, 3.3, 4.4**
        """
        # 清理之前的余额和持仓记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == test_user.id)
        )
        await test_session.commit()
        
        # 创建用户余额（确保余额充足）
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("10000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # Mock 价格服务和滑点服务调用
        position_service.price_service._redis_connected = True
        
        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ), patch.object(
            position_service.slippage_service,
            'get_slippage_ratio',
            new_callable=AsyncMock
        ) as mock_get_slippage_ratio, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=Mock
        ) as mock_calculate_slippage, patch.object(
            position_service.price_service,
            'create_price_snapshot',
            new_callable=AsyncMock
        ) as mock_create_price_snapshot:
            mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
            mock_get_slippage_ratio.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = Decimal("45000.50")
            mock_create_price_snapshot.return_value = Mock(position_id=None)
            
            # 创建两种类型的持仓
            for i in range(2):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user.id,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=Decimal("100.0"),
                    token_symbol="TAKER",
                    timeframe="15m",
                    type=0  # 普通仓位
                )
            
            for i in range(2):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user.id,
                    symbol="ETH/USDT",
                    direction="SHORT",
                    amount=Decimal("100.0"),
                    token_symbol="TAKER",
                    timeframe="1h",
                    type=1  # AI预测仓位
                )
            
            await test_session.commit()
        
        # 按 type 查询
        positions = await position_service.get_user_positions(
            db=test_session,
            user_id=test_user.id,
            type=query_type
        )
        
        # 验证所有返回的仓位 type 值与查询参数一致
        for position in positions:
            assert position.type == query_type, \
                f"All returned positions should have type={query_type}, got {position.type}"
        
        # 验证返回数量正确（每种类型创建了 2 个）
        assert len(positions) == 2, \
            f"Should return 2 positions of type {query_type}, got {len(positions)}"
    
    # ==================== Property 6: 查询默认筛选 type=0 ====================
    
    @pytest.mark.asyncio
    async def test_property_query_default_type_zero(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        **Feature: position-type-field, Property 6: 查询默认筛选 type=0**
        
        *For any* 不指定 type 参数的查询，返回的所有仓位的 type 值应为 0
        
        **Validates: Requirements 3.1, 4.2**
        """
        # 清理之前的余额和持仓记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == test_user.id)
        )
        await test_session.commit()
        
        # 创建用户余额（确保余额充足）
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("10000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # Mock 价格服务和滑点服务调用
        position_service.price_service._redis_connected = True
        
        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ), patch.object(
            position_service.slippage_service,
            'get_slippage_ratio',
            new_callable=AsyncMock
        ) as mock_get_slippage_ratio, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=Mock
        ) as mock_calculate_slippage:
            mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
            mock_get_slippage_ratio.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            # 创建两种类型的持仓
            for i in range(3):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user.id,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=Decimal("100.0"),
                    token_symbol="TAKER",
                    timeframe="15m",
                    type=0  # 普通仓位
                )
            
            for i in range(2):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user.id,
                    symbol="ETH/USDT",
                    direction="SHORT",
                    amount=Decimal("100.0"),
                    token_symbol="TAKER",
                    timeframe="1h",
                    type=1  # AI预测仓位
                )
            
            await test_session.commit()
        
        # 不指定 type 参数查询（使用默认值）
        positions = await position_service.get_user_positions(
            db=test_session,
            user_id=test_user.id
        )
        
        # 验证所有返回的仓位 type 值为 0
        for position in positions:
            assert position.type == 0, \
                f"Default query should only return type=0 positions, got type={position.type}"
        
        # 验证返回数量正确（只返回 type=0 的 3 个）
        assert len(positions) == 3, \
            f"Should return 3 positions of type 0, got {len(positions)}"
    
    # ==================== Property 15: 输入参数验证 ====================

    @pytest.mark.parametrize(
        "direction,amount,timeframe",
        [
            # 有效参数组合
            ("LONG", Decimal("100.0"), "15m"),
            ("SHORT", Decimal("50.0"), "1h"),
            ("LONG", Decimal("1.0"), "1d"),
            # 无效 direction
            ("INVALID", Decimal("100.0"), "15m"),
            ("long", Decimal("100.0"), "15m"),
            ("short", Decimal("100.0"), "15m"),
            ("", Decimal("100.0"), "15m"),
            # 无效 amount
            ("LONG", Decimal("0.05"), "15m"),
            ("LONG", Decimal("-10.0"), "15m"),
            ("LONG", Decimal("0"), "15m"),
            # 无效 timeframe
            ("LONG", Decimal("100.0"), "30m"),
            ("LONG", Decimal("100.0"), "5m"),
            ("LONG", Decimal("100.0"), ""),
            # 多参数无效组合
            ("INVALID", Decimal("0.05"), "30m"),
            ("", Decimal("-10.0"), "5m"),
        ]
    )
    @pytest.mark.asyncio
    async def test_property_input_parameter_validation(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession,
        direction: str,
        amount: Decimal,
        timeframe: str
    ):
        """
        **Feature: instant-contract-trading, Property 15: 输入参数验证**

        对于任意的创建持仓请求，后端应该验证所有必要参数
        （用户身份、余额充足性、交易对有效性、时间周期有效性、持仓金额有效性）

        **验证需求: 4.5, 7.10**
        """
        # 清理之前的余额记录（避免重复）
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.commit()

        # 创建用户余额（确保余额充足，以便测试其他参数验证）
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("10000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()

        # Mock 价格服务和滑点服务调用
        # 设置内部属性以模拟 Redis 已连接
        position_service.price_service._redis_connected = True

        # 创建滑点服务 mock
        mock_slippage_service = Mock()
        mock_slippage_service.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
        mock_slippage_service.calculate_slippage = Mock(return_value=Decimal("45000.50"))

        with patch.object(
            position_service.price_service,
            'get_current_price',
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            'connect_redis',
            new_callable=AsyncMock
        ), patch.object(
            position_service,
            'slippage_service',
            mock_slippage_service
        ), patch.object(
            position_service.price_service,
            'create_price_snapshot',
            new_callable=AsyncMock
        ) as mock_create_price_snapshot:
            # 设置get_current_price返回正确的元组格式
            mock_get_price.return_value = (Decimal("45000.50"), "SOURCE_TICKER")
            mock_create_price_snapshot.return_value = Mock(position_id=None)

            # 判断参数是否有效
            is_valid_direction = direction in ("LONG", "SHORT")
            is_valid_amount = amount >= Decimal("1")
            # 开仓能力只校验已开放周期，不等同于所有系统支持周期
            is_valid_timeframe = timeframe in OPEN_POSITION_TIMEFRAMES

            # 所有参数都有效时，应该成功创建
            if is_valid_direction and is_valid_amount and is_valid_timeframe:
                try:
                    position = await position_service.create_position(
                        db=test_session,
                        user_id=test_user.id,
                        symbol="BTC/TAKER",
                        direction=direction,
                        amount=amount,
                        token_symbol="TAKER",
                        timeframe=timeframe
                    )

                    await test_session.commit()

                    # 验证持仓创建成功
                    assert position.id is not None, \
                        "Position should be created when all parameters are valid"

                except Exception as e:
                    pytest.fail(
                        f"Should not raise exception when all parameters are valid: {e}"
                    )

            # 任何参数无效时，应该抛出异常
            else:
                with pytest.raises((ValueError, InvalidTimeframeError)):
                    await position_service.create_position(
                        db=test_session,
                        user_id=test_user.id,
                        symbol="BTC/TAKER",
                        direction=direction,
                        amount=amount,
                        token_symbol="TAKER",
                        timeframe=timeframe
                    )

                # 回滚事务
                await test_session.rollback()
