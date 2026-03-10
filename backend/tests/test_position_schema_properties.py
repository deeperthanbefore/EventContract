"""
Position Schema 属性测试模块

使用 Hypothesis 进行基于属性的测试
测试 CreatePositionRequest 和 PositionResponse 的属性
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from hypothesis import given, strategies as st, settings, HealthCheck
from unittest.mock import AsyncMock

import sys
sys.path.insert(0, '/app')

from schemas.position import CreatePositionRequest, PositionResponse
from models.position import Position


# 配置 Hypothesis 设置
settings.register_profile(
    "position_schema_ci",
    max_examples=100,
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("position_schema_ci")


# 定义策略：生成有效的交易对符号
valid_symbols_strategy = st.sampled_from([
    "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", 
    "XRP/USDT", "ADA/USDT", "DOGE/USDT", "DOT/USDT"
])

# 定义策略：生成有效的交易方向
valid_directions_strategy = st.sampled_from(["LONG", "SHORT"])

# 定义策略：生成有效的持仓金额
valid_amount_strategy = st.decimals(
    min_value=Decimal("0.01"),
    max_value=Decimal("100000.00"),
    places=2
).filter(lambda x: x > 0)

# 定义策略：生成有效的代币符号
valid_token_symbols_strategy = st.sampled_from(["TAKER", "USDT"])

# 定义策略：生成有效的时间周期
valid_timeframes_strategy = st.sampled_from(["1m", "15m", "1h", "4h", "1d", "1w"])


class TestCreatePositionRequestProperties:
    """CreatePositionRequest 属性测试类"""
    
    # ==================== Property 2: CreatePositionRequest type 默认值 ====================
    
    @given(
        symbol=valid_symbols_strategy,
        direction=valid_directions_strategy,
        amount=valid_amount_strategy,
        token_symbol=valid_token_symbols_strategy,
        timeframe=valid_timeframes_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_property_create_position_request_type_default(
        self,
        symbol: str,
        direction: str,
        amount: Decimal,
        token_symbol: str,
        timeframe: str
    ):
        """
        **Feature: position-type-field, Property 2: CreatePositionRequest type 默认值**
        
        *For any* CreatePositionRequest，如果未指定 type 字段，则 type 应为 0
        
        **Validates: Requirements 2.1**
        """
        # 创建请求（不指定 type 字段）
        request = CreatePositionRequest(
            symbol=symbol,
            direction=direction,
            amount=amount,
            token_symbol=token_symbol,
            timeframe=timeframe
        )
        
        # 验证 type 默认值为 0
        assert request.type == 0, \
            f"CreatePositionRequest type should default to 0, got {request.type}"
    
    @given(
        symbol=valid_symbols_strategy,
        direction=valid_directions_strategy,
        amount=valid_amount_strategy,
        token_symbol=valid_token_symbols_strategy,
        timeframe=valid_timeframes_strategy,
        position_type=st.sampled_from([0, 1])
    )
    @settings(max_examples=100, deadline=None)
    def test_property_create_position_request_type_explicit(
        self,
        symbol: str,
        direction: str,
        amount: Decimal,
        token_symbol: str,
        timeframe: str,
        position_type: int
    ):
        """
        **Feature: position-type-field, Property 2 (补充): CreatePositionRequest type 显式值**
        
        *For any* CreatePositionRequest，如果指定 type 字段（0 或 1），则 type 应保持该值
        
        **Validates: Requirements 2.1**
        """
        # 创建请求（显式指定 type 字段）
        request = CreatePositionRequest(
            symbol=symbol,
            direction=direction,
            amount=amount,
            token_symbol=token_symbol,
            timeframe=timeframe,
            type=position_type
        )
        
        # 验证 type 值与指定值一致
        assert request.type == position_type, \
            f"CreatePositionRequest type should be {position_type}, got {request.type}"
    
    @given(
        symbol=valid_symbols_strategy,
        direction=valid_directions_strategy,
        amount=valid_amount_strategy,
        token_symbol=valid_token_symbols_strategy,
        timeframe=valid_timeframes_strategy,
        invalid_type=st.integers().filter(lambda x: x < 0 or x > 1)
    )
    @settings(max_examples=50, deadline=None)
    def test_property_create_position_request_type_validation(
        self,
        symbol: str,
        direction: str,
        amount: Decimal,
        token_symbol: str,
        timeframe: str,
        invalid_type: int
    ):
        """
        **Feature: position-type-field, Property 2 (边界): CreatePositionRequest type 验证**
        
        *For any* 无效的 type 值（非 0 或 1），创建 CreatePositionRequest 应该失败
        
        **Validates: Requirements 2.1**
        """
        from pydantic import ValidationError
        
        # 尝试创建请求（使用无效的 type 值）
        with pytest.raises(ValidationError) as exc_info:
            CreatePositionRequest(
                symbol=symbol,
                direction=direction,
                amount=amount,
                token_symbol=token_symbol,
                timeframe=timeframe,
                type=invalid_type
            )
        
        # 验证错误信息包含 type 字段
        error_str = str(exc_info.value)
        assert "type" in error_str.lower(), \
            f"Validation error should mention 'type' field, got: {error_str}"


class TestPositionResponseProperties:
    """PositionResponse 属性测试类"""
    
    # ==================== Property 4: PositionResponse 包含 type 字段 ====================
    
    @given(
        position_type=st.sampled_from([0, 1]),
        symbol=st.sampled_from(["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]),
        direction=valid_directions_strategy,
        open_price=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("100000.00"), places=8).filter(lambda x: x > 0),
        amount=valid_amount_strategy,
        timeframe=valid_timeframes_strategy
    )
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_position_response_contains_type(
        self,
        position_type: int,
        symbol: str,
        direction: str,
        open_price: Decimal,
        amount: Decimal,
        timeframe: str
    ):
        """
        **Feature: position-type-field, Property 4: PositionResponse 包含 type 字段**
        
        *For any* Position 实例，转换为 PositionResponse 后应包含正确的 type 值
        
        **Validates: Requirements 2.4**
        """
        # 创建模拟的 Position 对象
        class MockPosition:
            def __init__(self):
                self.id = 1
                self.symbol = symbol
                self.direction = direction
                self.open_price = open_price
                self.close_price = None
                self.amount = amount
                self.token_symbol = "TAKER"
                self.timeframe = timeframe
                self.status = "ACTIVE"
                self.type = position_type
                self.created_at = datetime.now(timezone.utc)
                self.settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
                self.settled_at = None
                self.profit_loss = None
                self.settlement_trigger = None
                self.ai_prediction_ref = None
        
        mock_position = MockPosition()
        
        # 转换为 PositionResponse
        # 使用 mock 数据库会话
        mock_db = AsyncMock()
        response = await PositionResponse.from_position(mock_position, mock_db)
        
        # 验证 type 字段存在且值正确
        assert hasattr(response, 'type'), \
            "PositionResponse should have 'type' attribute"
        assert response.type == position_type, \
            f"PositionResponse type should be {position_type}, got {response.type}"
    
    @given(
        position_type=st.sampled_from([0, 1]),
        symbol=st.sampled_from(["BTCUSDT", "ETHUSDT", "BNBUSDT"]),
        direction=valid_directions_strategy,
        open_price=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("100000.00"), places=8).filter(lambda x: x > 0),
        close_price=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("100000.00"), places=8).filter(lambda x: x > 0),
        amount=valid_amount_strategy,
        profit_loss=st.decimals(min_value=Decimal("-10000.00"), max_value=Decimal("10000.00"), places=8).filter(lambda x: x != 0)
    )
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_position_response_settled_contains_type(
        self,
        position_type: int,
        symbol: str,
        direction: str,
        open_price: Decimal,
        close_price: Decimal,
        amount: Decimal,
        profit_loss: Decimal
    ):
        """
        **Feature: position-type-field, Property 4 (补充): 已结算 PositionResponse 包含 type 字段**
        
        *For any* 已结算的 Position 实例，转换为 PositionResponse 后应包含正确的 type 值
        
        **Validates: Requirements 2.4**
        """
        # 创建模拟的 Position 对象
        class MockPosition:
            def __init__(self):
                self.id = 1
                self.symbol = symbol
                self.direction = direction
                self.open_price = open_price
                self.close_price = close_price
                self.amount = amount
                self.token_symbol = "TAKER"
                self.timeframe = "15m"
                self.status = "SETTLED"
                self.type = position_type
                self.created_at = datetime.now(timezone.utc) - timedelta(minutes=30)
                self.settlement_time = datetime.now(timezone.utc) - timedelta(minutes=15)
                self.settled_at = datetime.now(timezone.utc)
                self.profit_loss = profit_loss
                self.settlement_trigger = "CELERY_TASK"
                self.ai_prediction_ref = None
        
        mock_position = MockPosition()
        
        # 转换为 PositionResponse
        mock_db = AsyncMock()
        response = await PositionResponse.from_position(mock_position, mock_db)
        
        # 验证 type 字段存在且值正确
        assert hasattr(response, 'type'), \
            "PositionResponse should have 'type' attribute"
        assert response.type == position_type, \
            f"PositionResponse type should be {position_type}, got {response.type}"
        
        # 验证其他字段也正确转换
        assert response.status == "SETTLED"
        assert isinstance(response.close_price, str)
        assert isinstance(response.profit_loss, str)
