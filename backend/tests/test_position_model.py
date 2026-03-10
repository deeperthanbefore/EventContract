"""
Position 模型单元测试

测试持仓模型的创建、约束、索引和关系功能
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy import select, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from hypothesis import given, strategies as st, settings, HealthCheck

from models.position import Position
from models.user import User


# 配置 Hypothesis 设置
settings.register_profile(
    "position_model_ci",
    max_examples=100,
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("position_model_ci")


class TestPositionModel:
    """Position 模型测试类"""
    
    @pytest.mark.asyncio
    async def test_create_position(self, test_session: AsyncSession):
        """
        测试创建持仓
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.50"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 验证持仓创建成功
        assert position.id is not None
        assert position.user_id == user.id
        assert position.symbol == "BTCUSDT"
        assert position.direction == "LONG"
        assert position.open_price == Decimal("45000.50")
        assert position.close_price is None
        assert position.amount == Decimal("100.00")
        assert position.token_symbol == "TAKER"
        assert position.timeframe == "15m"
        assert position.status == "ACTIVE"
        assert position.settlement_time == settlement_time
        assert position.settled_at is None
        assert position.profit_loss is None
        assert position.settlement_trigger is None
        assert position.created_at is not None
        assert position.updated_at is not None
    
    @pytest.mark.asyncio
    async def test_position_default_values(self, test_session: AsyncSession):
        """
        测试持仓默认值
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建持仓（使用默认值）
        settlement_time = datetime.now(timezone.utc) + timedelta(hours=1)
        position = Position(
            user_id=user.id,
            symbol="ETHUSDT",
            direction="SHORT",
            open_price=Decimal("3000.00"),
            amount=Decimal("50.00"),
            timeframe="1h",
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 验证默认值
        assert position.token_symbol == "TAKER"  # 默认代币符号
        assert position.status == "ACTIVE"  # 默认状态
    
    @pytest.mark.asyncio
    async def test_position_direction_constraint(self, test_session: AsyncSession):
        """
        测试交易方向约束（必须是 LONG 或 SHORT）
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建无效方向的持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=1)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="INVALID",  # 无效方向
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="1m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_direction_valid" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_position_status_constraint(self, test_session: AsyncSession):
        """
        测试持仓状态约束（必须是有效值）
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建无效状态的持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=1)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="1m",
            status="INVALID_STATUS",  # 无效状态
            settlement_time=settlement_time
        )
        test_session.add(position)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_status_valid" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_position_amount_positive_constraint(self, test_session: AsyncSession):
        """
        测试持仓金额必须大于 0 的约束
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建金额为 0 的持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=1)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("0.00"),  # 无效金额
            timeframe="1m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_amount_positive" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_position_open_price_positive_constraint(self, test_session: AsyncSession):
        """
        测试开仓价格必须大于 0 的约束
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建开仓价格为 0 的持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=1)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("0.00"),  # 无效价格
            amount=Decimal("100.00"),
            timeframe="1m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_open_price_positive" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_position_close_price_positive_constraint(self, test_session: AsyncSession):
        """
        测试平仓价格必须大于 0 的约束（如果不为 NULL）
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建平仓价格为 0 的持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=1)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("0.00"),  # 无效价格
            amount=Decimal("100.00"),
            timeframe="1m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_close_price_positive" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_position_user_foreign_key(self, test_session: AsyncSession):
        """
        测试用户外键关系
        
        验证需求: 3.1
        """
        # 尝试创建引用不存在用户的持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=1)
        position = Position(
            user_id=99999,  # 不存在的用户 ID
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="1m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        
        # 验证外键约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_position_user_relationship(self, test_session: AsyncSession):
        """
        测试持仓与用户的关系
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=1
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="15m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 查询持仓及其用户
        stmt = select(Position).where(Position.id == position.id)
        result = await test_session.execute(stmt)
        queried_position = result.scalar_one()
        
        # 验证用户关系
        assert queried_position.user_id == user.id
        await test_session.refresh(queried_position, ["user"])
        assert queried_position.user.id == user.id
        assert queried_position.user.wallet_address == user.wallet_address
    
    @pytest.mark.asyncio
    async def test_position_indexes_exist(self, test_session: AsyncSession):
        """
        测试持仓表索引是否创建
        
        验证需求: 3.1, 3.4
        """
        # 获取表的索引信息
        def get_indexes(sync_conn):
            from sqlalchemy import inspect as sync_inspect
            inspector = sync_inspect(sync_conn)
            return inspector.get_indexes("positions")
        
        conn = await test_session.connection()
        indexes = await conn.run_sync(get_indexes)
        
        # 提取索引名称
        index_names = {idx["name"] for idx in indexes}
        
        # 验证必需的索引存在
        assert "idx_user_status_type" in index_names  # 更新后的复合索引
        assert "idx_settlement_time" in index_names
        assert "idx_status_settlement" in index_names
    
    @pytest.mark.asyncio
    async def test_position_settled_state(self, test_session: AsyncSession):
        """
        测试已结算持仓的完整状态
        
        验证需求: 3.1
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建已结算的持仓
        settlement_time = datetime.now(timezone.utc)
        settled_at = settlement_time + timedelta(seconds=5)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("45500.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            settlement_time=settlement_time,
            settled_at=settled_at,
            profit_loss=Decimal("80.00"),
            settlement_trigger="CELERY_TASK"
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 验证已结算持仓的所有字段
        assert position.status == "SETTLED"
        assert position.close_price == Decimal("45500.00")
        assert position.settled_at == settled_at
        assert position.profit_loss == Decimal("80.00")
        assert position.settlement_trigger == "CELERY_TASK"
    
    @pytest.mark.asyncio
    async def test_position_repr(self, test_session: AsyncSession):
        """
        测试持仓字符串表示
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="15m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 验证字符串表示
        repr_str = repr(position)
        assert "Position" in repr_str
        assert "BTCUSDT" in repr_str
        assert "LONG" in repr_str
        assert "ACTIVE" in repr_str


class TestPositionTypeFieldProperties:
    """Position type 字段属性测试类"""
    
    # ==================== Property 1: Position type 字段默认值 ====================
    
    @pytest.mark.asyncio
    async def test_property_position_type_default_value(
        self,
        test_session: AsyncSession
    ):
        """
        **Feature: position-type-field, Property 1: Position type 字段默认值**
        
        *For any* Position 实例，如果创建时未指定 type 值，则 type 应为 0
        
        **Validates: Requirements 1.1, 1.2**
        
        Note: 此测试验证 Position 在数据库中的默认值行为
        """
        # 测试多种组合以覆盖不同场景
        test_cases = [
            {"symbol": "BTCUSDT", "direction": "LONG", "open_price": Decimal("45000.00"), "amount": Decimal("100.00"), "timeframe": "15m"},
            {"symbol": "ETHUSDT", "direction": "SHORT", "open_price": Decimal("3000.00"), "amount": Decimal("50.00"), "timeframe": "1h"},
            {"symbol": "BNBUSDT", "direction": "LONG", "open_price": Decimal("500.00"), "amount": Decimal("200.00"), "timeframe": "4h"},
            {"symbol": "SOLUSDT", "direction": "SHORT", "open_price": Decimal("100.00"), "amount": Decimal("1000.00"), "timeframe": "1d"},
            {"symbol": "BTCUSDT", "direction": "SHORT", "open_price": Decimal("0.01"), "amount": Decimal("1.00"), "timeframe": "1m"},
            {"symbol": "ETHUSDT", "direction": "LONG", "open_price": Decimal("100000.00"), "amount": Decimal("10000.00"), "timeframe": "1w"},
        ]
        
        for i, case in enumerate(test_cases):
            # 创建测试用户
            user = User(
                wallet_address=f"0x{'a' * 38}{i:02d}",
                user_level=0
            )
            test_session.add(user)
            await test_session.commit()
            await test_session.refresh(user)
            
            # 创建持仓（不指定 type 字段）
            settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
            position = Position(
                user_id=user.id,
                symbol=case["symbol"],
                direction=case["direction"],
                open_price=case["open_price"],
                amount=case["amount"],
                token_symbol="TAKER",
                timeframe=case["timeframe"],
                settlement_time=settlement_time
            )
            test_session.add(position)
            await test_session.commit()
            await test_session.refresh(position)
            
            # 验证 type 默认值为 0
            assert position.type == 0, \
                f"Position type should default to 0, got {position.type} for case {case}"
    
    @pytest.mark.asyncio
    async def test_property_position_type_explicit_value(
        self,
        test_session: AsyncSession
    ):
        """
        **Feature: position-type-field, Property 1 (补充): Position type 字段显式值**
        
        *For any* Position 实例，如果创建时指定 type 值（0 或 1），则 type 应保持该值
        
        **Validates: Requirements 1.1, 1.2**
        """
        # 测试 type=0 和 type=1
        for position_type in [0, 1]:
            # 创建测试用户
            user = User(
                wallet_address=f"0x{'b' * 38}{position_type:02d}",
                user_level=0
            )
            test_session.add(user)
            await test_session.commit()
            await test_session.refresh(user)
            
            # 创建持仓（显式指定 type 字段）
            settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
            position = Position(
                user_id=user.id,
                symbol="BTCUSDT",
                direction="LONG",
                open_price=Decimal("45000.00"),
                amount=Decimal("100.00"),
                token_symbol="TAKER",
                timeframe="15m",
                settlement_time=settlement_time,
                type=position_type  # 显式指定 type
            )
            test_session.add(position)
            await test_session.commit()
            await test_session.refresh(position)
            
            # 验证 type 值与指定值一致
            assert position.type == position_type, \
                f"Position type should be {position_type}, got {position.type}"
