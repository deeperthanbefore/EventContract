"""
持仓服务单元测试

测试 PositionService 的业务逻辑
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

import sys
sys.path.insert(0, '/app')

from models.user import User
from models.user_balance import UserBalance
from models.position import Position
from services.position_service import (
    PositionService,
    InsufficientBalanceError,
    InvalidTimeframeError,
    InvalidSymbolError,
    PositionNotFoundError,
    MarketNotOpenError,
)
from services.price_service import PriceData


class TestPositionService:
    """持仓服务测试类"""
    
    @pytest.fixture
    def position_service(self):
        """创建持仓服务实例"""
        return PositionService()
    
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
    
    @pytest_asyncio.fixture
    async def test_user_with_balance(
        self,
        test_user: User,
        test_session: AsyncSession
    ):
        """创建有余额的测试用户"""
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        return test_user
    
    # ==================== 结算时间计算测试 ====================
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_1m(self, position_service):
        """
        测试 1 分钟周期的结算时间计算
        
        验证需求: 1.7, 2.1
        """
        # 创建时间：10:37:25
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        settlement_time = position_service.calculate_settlement_time(
            created_at, "1m"
        )
        
        # 下一个 1 分钟周期应该是 10:38:00
        expected = datetime(2025, 1, 15, 10, 38, 0, tzinfo=timezone.utc)
        assert settlement_time == expected
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_15m(self, position_service):
        """
        测试 15 分钟周期的结算时间计算
        
        验证需求: 1.7, 2.1
        """
        # 创建时间：10:37:25
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        settlement_time = position_service.calculate_settlement_time(
            created_at, "15m"
        )
        
        # 下一个 15 分钟周期应该是 10:45:00
        expected = datetime(2025, 1, 15, 10, 45, 0, tzinfo=timezone.utc)
        assert settlement_time == expected
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_1h(self, position_service):
        """
        测试 1 小时周期的结算时间计算
        
        验证需求: 1.7, 2.1
        """
        # 创建时间：10:37:25
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        settlement_time = position_service.calculate_settlement_time(
            created_at, "1h"
        )
        
        # 下一个 1 小时周期应该是 11:00:00
        expected = datetime(2025, 1, 15, 11, 0, 0, tzinfo=timezone.utc)
        assert settlement_time == expected
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_4h(self, position_service):
        """
        测试 4 小时周期的结算时间计算
        
        验证需求: 1.7, 2.1
        """
        # 创建时间：10:37:25
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        settlement_time = position_service.calculate_settlement_time(
            created_at, "4h"
        )
        
        # 下一个 4 小时周期应该是 12:00:00
        expected = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
        assert settlement_time == expected
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_1d(self, position_service):
        """
        测试 1 天周期的结算时间计算
        
        验证需求: 1.7, 2.1
        """
        # 创建时间：2025-01-15 10:37:25
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        settlement_time = position_service.calculate_settlement_time(
            created_at, "1d"
        )
        
        # 下一个 1 天周期应该是 2025-01-16 00:00:00
        expected = datetime(2025, 1, 16, 0, 0, 0, tzinfo=timezone.utc)
        assert settlement_time == expected
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_1w(self, position_service):
        """
        测试 1 周周期的结算时间计算
        
        验证需求: 1.7, 2.1
        """
        # 创建时间：2025-01-15（周三）10:37:25
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        settlement_time = position_service.calculate_settlement_time(
            created_at, "1w"
        )
        
        # 下一个周一应该是 2025-01-20 00:00:00
        expected = datetime(2025, 1, 20, 0, 0, 0, tzinfo=timezone.utc)
        assert settlement_time == expected
    
    @pytest.mark.asyncio
    async def test_calculate_settlement_time_invalid_timeframe(
        self,
        position_service
    ):
        """
        测试无效时间周期
        
        验证需求: 1.7
        """
        created_at = datetime(2025, 1, 15, 10, 37, 25, tzinfo=timezone.utc)
        
        with pytest.raises(InvalidTimeframeError):
            position_service.calculate_settlement_time(created_at, "30m")
    
    # ==================== 持仓创建测试 ====================
    
    @pytest.mark.asyncio
    async def test_create_position_success(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试成功创建持仓
        
        验证需求: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8
        """
        # Mock 价格服务调用（现在使用 price_service 而不是 binance_service）
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            # 设置新鲜的缓存价格
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10),
                is_mixed=False
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            # Mock _redis_connected 属性
            position_service.price_service._redis_connected = True
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            # 创建持仓
            position = await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="15m"
            )
            
            await test_session.commit()
            await test_session.refresh(position)
        
        # 验证持仓记录
        assert position.id is not None
        assert position.user_id == test_user_with_balance.id
        assert position.symbol == "BTC/TAKER"  # 存储平台格式
        assert position.direction == "LONG"
        assert position.open_price == Decimal("45000.50")
        assert position.amount == Decimal("100.0")
        assert position.token_symbol == "TAKER"
        assert position.timeframe == "15m"
        assert position.status == "ACTIVE"
        assert position.settlement_time is not None
        assert position.created_at is not None
        
        # 验证余额被冻结
        await test_session.refresh(test_user_with_balance)
        from sqlalchemy import select
        result = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user_with_balance.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance = result.scalar_one()
        assert balance.frozen_balance == Decimal("100.0")
    
    @pytest.mark.asyncio
    async def test_create_position_insufficient_balance(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试余额不足时创建持仓失败
        
        验证需求: 1.9, 1.10
        """
        # Mock 价格服务调用
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            # 设置新鲜的缓存价格
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10),
                is_mixed=False
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            position_service.price_service._redis_connected = True
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            # 尝试创建超过余额的持仓
            with pytest.raises(InsufficientBalanceError):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user_with_balance.id,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=Decimal("2000.0"),  # 超过可用余额 1000.0
                    token_symbol="TAKER",
                    timeframe="15m"
                )
    
    @pytest.mark.asyncio
    async def test_create_position_invalid_direction(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试无效交易方向
        
        验证需求: 4.5
        """
        with pytest.raises(ValueError, match="Invalid direction"):
            await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="INVALID",
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="15m"
            )
    
    @pytest.mark.asyncio
    async def test_create_position_amount_below_minimum(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试 TAKER 持仓金额低于最小值（1）
        
        验证需求: 4.5
        """
        with pytest.raises(ValueError, match="Amount must be at least 1 for token TAKER"):
            await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("0.5"),
                token_symbol="TAKER",
                timeframe="15m"
            )
    
    @pytest.mark.asyncio
    async def test_create_position_amount_above_maximum(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试持仓金额超过用户可用余额
        
        验证需求: 4.5
        """
        from services.position_service import InsufficientBalanceError
        with patch.object(
            position_service.price_service,
            "get_cached_price",
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
            position_service.price_service,
            "get_current_price",
            new_callable=AsyncMock
        ) as mock_get_price, patch.object(
            position_service.price_service,
            "connect_redis",
            new_callable=AsyncMock
        ), patch.object(
            position_service.slippage_service,
            "get_slippage_ratio",
            new_callable=AsyncMock
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            "calculate_slippage",
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10),
                is_mixed=False,
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            position_service.price_service._redis_connected = True
            mock_get_slippage.return_value = Decimal("0.001")
            mock_calculate_slippage.return_value = Decimal("45000.50")

            with pytest.raises(InsufficientBalanceError):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user_with_balance.id,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=Decimal("23000"),
                    token_symbol="TAKER",
                    timeframe="15m"
                )
    
    @pytest.mark.asyncio
    async def test_create_position_invalid_timeframe(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试无效时间周期
        
        验证需求: 4.5
        """
        with pytest.raises(InvalidTimeframeError):
            await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="30m"  # 不支持的时间周期
            )
    
    @pytest.mark.asyncio
    async def test_create_position_not_opened_timeframe(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试未开放时间周期
        """
        with pytest.raises(InvalidTimeframeError, match=r"暂未开放|Not open yet"):
            await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="4h"
            )
    
    @pytest.mark.asyncio
    async def test_create_position_invalid_symbol(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试无效交易对（价格服务返回错误）
        
        验证需求: 4.5
        """
        # Mock 价格服务调用失败
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10),
                is_mixed=False
            )
            mock_get_price.side_effect = Exception("Symbol not found")
            position_service.price_service._redis_connected = True
            position_service.price_service._cache_max_age_seconds = 2
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            with pytest.raises(InvalidSymbolError):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user_with_balance.id,
                    symbol="INVALID/USDT",
                    direction="LONG",
                    amount=Decimal("100.0"),
                    token_symbol="TAKER",
                    timeframe="15m"
                )
    
    # ==================== 持仓查询测试 ====================
    
    @pytest.mark.asyncio
    async def test_get_user_positions_empty(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取空持仓列表
        
        验证需求: 4.2
        """
        positions = await position_service.get_user_positions(
            db=test_session,
            user_id=test_user.id
        )
        
        assert isinstance(positions, list)
        assert len(positions) == 0
    
    @pytest.mark.asyncio
    async def test_get_user_positions_with_data(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试获取有数据的持仓列表
        
        验证需求: 4.2
        """
        # 创建多个持仓
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc),
                is_mixed=False
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            position_service.price_service._redis_connected = True
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            for i in range(3):
                await position_service.create_position(
                    db=test_session,
                    user_id=test_user_with_balance.id,
                    symbol="BTC/TAKER",
                    direction="LONG" if i % 2 == 0 else "SHORT",
                    amount=Decimal("50.0"),
                    token_symbol="TAKER",
                    timeframe="15m"
                )
            
            await test_session.commit()
        
        # 获取持仓列表
        positions = await position_service.get_user_positions(
            db=test_session,
            user_id=test_user_with_balance.id
        )
        
        assert len(positions) == 3
        # 验证按创建时间倒序排列
        for i in range(len(positions) - 1):
            assert positions[i].created_at >= positions[i + 1].created_at
    
    @pytest.mark.asyncio
    async def test_get_user_positions_filter_by_status(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试按状态筛选持仓列表
        
        验证需求: 4.2
        """
        # 创建不同状态的持仓
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc),
                is_mixed=False
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            position_service.price_service._redis_connected = True
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            # 创建活跃持仓
            position1 = await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("50.0"),
                token_symbol="TAKER",
                timeframe="15m"
            )
            
            # 创建已结算持仓
            position2 = await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="ETH/USDT",
                direction="SHORT",
                amount=Decimal("50.0"),
                token_symbol="TAKER",
                timeframe="1h"
            )
            position2.status = "SETTLED"
            
            await test_session.commit()
        
        # 获取活跃持仓
        active_positions = await position_service.get_user_positions(
            db=test_session,
            user_id=test_user_with_balance.id,
            status="ACTIVE"
        )
        
        assert len(active_positions) == 1
        assert active_positions[0].status == "ACTIVE"
        
        # 获取已结算持仓
        settled_positions = await position_service.get_user_positions(
            db=test_session,
            user_id=test_user_with_balance.id,
            status="SETTLED"
        )
        
        assert len(settled_positions) == 1
        assert settled_positions[0].status == "SETTLED"
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_success(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试获取指定持仓详情（成功）
        
        验证需求: 4.3
        """
        # 创建持仓
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc),
                is_mixed=False
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            position_service.price_service._redis_connected = True
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")
            
            position = await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="15m"
            )
            
            await test_session.commit()
        
        # 获取持仓详情
        found_position = await position_service.get_position_by_id(
            db=test_session,
            position_id=position.id,
            user_id=test_user_with_balance.id
        )
        
        assert found_position is not None
        assert found_position.id == position.id
        assert found_position.user_id == test_user_with_balance.id
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_not_found(
        self,
        position_service: PositionService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取不存在的持仓
        
        验证需求: 4.3
        """
        with pytest.raises(PositionNotFoundError):
            await position_service.get_position_by_id(
                db=test_session,
                position_id=99999,
                user_id=test_user.id
            )
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_wrong_user(
        self,
        position_service: PositionService,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """
        测试获取其他用户的持仓（权限检查）
        
        验证需求: 4.3
        """
        # 创建持仓
        with patch.object(
            position_service.price_service,
            'get_cached_price',
            new_callable=AsyncMock
        ) as mock_get_cached, patch.object(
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
        ) as mock_get_slippage, patch.object(
            position_service.slippage_service,
            'calculate_slippage',
            new_callable=MagicMock
        ) as mock_calculate_slippage:
            from services.price_service import PriceData
            mock_get_cached.return_value = PriceData(
                symbol="BTC/TAKER",
                price=Decimal("45000.50"),
                real_price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc),
                is_mixed=False
            )
            mock_get_price.return_value = (Decimal("45000.50"), "REDIS_CACHE")
            position_service.price_service._redis_connected = True
            # Mock 滑点服务调用
            mock_get_slippage.return_value = Decimal("0.001")
            # 不修改原始价格，返回原始值
            mock_calculate_slippage.return_value = Decimal("45000.50")

            position = await position_service.create_position(
                db=test_session,
                user_id=test_user_with_balance.id,
                symbol="BTC/TAKER",
                direction="LONG",
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="15m"
            )

            await test_session.commit()
        
        # 创建另一个用户
        other_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=0
        )
        test_session.add(other_user)
        await test_session.commit()
        await test_session.refresh(other_user)
        
        # 尝试用其他用户 ID 获取持仓
        with pytest.raises(PositionNotFoundError):
            await position_service.get_position_by_id(
                db=test_session,
                position_id=position.id,
                user_id=other_user.id
            )
