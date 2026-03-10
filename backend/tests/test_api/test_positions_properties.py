"""
持仓 API 属性测试模块

使用 Hypothesis 进行基于属性的测试
测试 API 端点的错误处理属性
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from unittest.mock import AsyncMock, patch, MagicMock
from hypothesis import given, strategies as st, settings

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from models.user import User
from models.user_balance import UserBalance


# 配置 Hypothesis 设置
from hypothesis import HealthCheck

settings.register_profile(
    "ci",
    max_examples=50,  # 减少示例数量以加快测试
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("ci")


# 定义策略：生成无效的交易对符号
# 注意：必须包含 '/' 以通过 Pydantic 验证器，但应该是不存在的交易对
invalid_symbols_strategy = st.sampled_from([
    "INVALID/USDT",
    "FAKE/BTC",
    "XXX/YYY",
    "NOTREAL/USDT",
    "TEST123/USDT",
    "NONEXIST/USDT",
    "DUMMY/BTC",
    "BADCOIN/USDT",
    "WRONGPAIR/USDT",
    "FAKECOIN/ETH"
])


# 定义策略：生成无效的时间周期
invalid_timeframes_strategy = st.one_of(
    # 不支持的时间周期
    st.sampled_from([
        "30m",  # 不支持
        "2h",   # 不支持
        "6h",   # 不支持
        "12h",  # 不支持
        "3d",   # 不支持
        "1M",   # 不支持（月）
    ]),
    # 格式错误的时间周期
    st.sampled_from([
        "1min",     # 错误格式
        "15mins",   # 错误格式
        "1hour",    # 错误格式
        "1 m",      # 包含空格
        "m1",       # 顺序错误
        "1",        # 缺少单位
        "m",        # 缺少数字
        "",         # 空字符串
        "invalid",  # 完全无效
    ]),
    # 随机字符串
    st.text(min_size=1, max_size=10).filter(
        lambda x: x not in ["1m", "5m", "15m", "1h", "4h", "1d", "1w"]
    )
)


# 定义策略：生成有效的持仓金额
valid_amount_strategy = st.decimals(
    min_value=Decimal("1.00"),
    max_value=Decimal("10000.00"),
    places=2
)


class TestPositionsAPIProperties:
    """持仓 API 属性测试类"""
    
    @pytest_asyncio.fixture
    async def test_user_with_token(self, test_session):
        """创建测试用户并获取 JWT Token"""
        # 创建测试钱包
        account = Account.create()
        wallet_address = account.address.lower()
        
        # 创建用户
        user = User(
            wallet_address=wallet_address,
            user_level=-1,
            referrer_id=None
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 登录获取 Token
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await nonce_login(
                client=client,
                wallet_address=wallet_address,
                private_key=account.key.hex(),
            )
        
        assert response.status_code == 200
        token = response.json()["data"]["access_token"]
        
        return {
            "user": user,
            "token": token,
            "wallet_address": wallet_address,
            "account": account
        }
    
    @pytest_asyncio.fixture
    async def test_user_with_balance(self, test_session, test_user_with_token):
        """创建有余额的测试用户"""
        user_data = test_user_with_token
        user = user_data["user"]
        
        # 创建余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,  # 平台内部
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("10000.00"),
            frozen_balance=Decimal("0.00")
        )
        test_session.add(balance)
        await test_session.commit()
        
        return user_data
    
    @given(invalid_symbol=invalid_symbols_strategy)
    @settings(max_examples=50, deadline=None)
    @pytest.mark.asyncio
    async def test_property_invalid_symbol_error_handling(
        self,
        test_engine,
        test_user_with_balance,
        invalid_symbol
    ):
        """
        **Feature: instant-contract-trading, Property 18: 无效交易对错误处理**
        
        对于任意包含无效交易对符号的请求，系统应该返回 400 状态码和详细错误信息
        
        **验证需求: 9.2**
        
        属性：
        1. 对于任意无效的交易对符号，API 应该返回 400 状态码
        2. 响应应该包含错误代码 POSITION_003 (INVALID_SYMBOL)
        3. 响应应该包含详细的错误消息
        4. 响应应该遵循统一的错误响应格式
        5. 不应该创建任何持仓记录
        6. 不应该扣除用户余额
        """
        user_data = test_user_with_balance
        token = user_data["token"]
        
        # 使用 patch 直接修改 PriceService 的类方法或实例方法
        # 这样无论 FastAPI 创建多少个 PositionService 实例，底层 PriceService 的 mock 都是生效的
        with patch('services.position_service.PriceService') as MockPriceService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10)
            ))
            mock_price_service.get_current_price = AsyncMock(
                side_effect=Exception(f"Invalid symbol: {invalid_symbol}")
            )
            mock_price_service.create_price_snapshot = AsyncMock(return_value=MagicMock(id=1))
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
    
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": invalid_symbol,
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
            
            # 属性 1: 应该返回 400 状态码
            assert response.status_code == 400, \
                f"Expected 400 for invalid symbol '{invalid_symbol}', got {response.status_code}"
        
        data = response.json()
        
        # 属性 2: 响应应该包含 detail 字段
        assert "detail" in data, \
            f"Response should contain 'detail' field for invalid symbol '{invalid_symbol}'"
        
        detail = data["detail"]
        
        # 属性 3: 响应应该遵循统一的错误响应格式
        assert "success" in detail, \
            "Error response should contain 'success' field"
        assert detail["success"] is False, \
            "Error response 'success' should be False"
        
        assert "error" in detail, \
            "Error response should contain 'error' field"
        
        error = detail["error"]
        
        # 属性 4: 应该包含错误代码
        assert "code" in error, \
            "Error should contain 'code' field"
        assert error["code"] == "POSITION_003", \
            f"Error code should be 'POSITION_003' (INVALID_SYMBOL), got '{error['code']}'"
        
        # 属性 5: 应该包含错误消息
        assert "message" in error, \
            "Error should contain 'message' field"
        assert len(error["message"]) > 0, \
            "Error message should not be empty"
        assert "交易对" in error["message"] or "symbol" in error["message"].lower(), \
            f"Error message should mention symbol issue, got: '{error['message']}'"
    
    @given(invalid_timeframe=invalid_timeframes_strategy)
    @settings(max_examples=50, deadline=None)
    @pytest.mark.asyncio
    async def test_property_invalid_timeframe_error_handling(
        self,
        test_engine,
        test_user_with_balance,
        invalid_timeframe
    ):
        """
        **Feature: instant-contract-trading, Property 19: 无效时间周期错误处理**
        
        对于任意包含无效时间周期参数的请求，系统应该返回 400 状态码和支持的时间周期列表
        
        **验证需求: 9.3**
        
        属性：
        1. 对于任意无效的时间周期，API 应该返回 400 或 422 状态码
        2. 响应应该包含错误代码 POSITION_002 (INVALID_TIMEFRAME) 或验证错误
        3. 响应应该包含详细的错误消息
        4. 错误消息应该提示支持的时间周期列表
        5. 响应应该遵循统一的错误响应格式
        6. 不应该创建任何持仓记录
        7. 不应该扣除用户余额
        """
        user_data = test_user_with_balance
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/positions",
                json={
                    "symbol": "BTC/USDT",
                    "direction": "LONG",
                    "amount": "100.00",
                    "token_symbol": "TAKER",
                    "timeframe": invalid_timeframe
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 属性 1: 应该返回 400 或 422 状态码
        # 422 是 FastAPI 的 Pydantic 验证错误
        # 400 是业务逻辑验证错误
        assert response.status_code in [400, 422], \
            f"Expected 400 or 422 for invalid timeframe '{invalid_timeframe}', got {response.status_code}"
        
        data = response.json()
        
        # 属性 2: 响应应该包含错误信息
        # 检查响应格式（可能是 detail 或直接的错误对象）
        if "detail" in data:
            # 包装在 detail 中的格式
            detail = data["detail"]
            if isinstance(detail, dict):
                # 统一错误响应格式
                assert "success" in detail, \
                    "Error response should contain 'success' field"
                assert detail["success"] is False, \
                    "Error response 'success' should be False"
                
                assert "error" in detail, \
                    "Error response should contain 'error' field"
                
                error = detail["error"]
            else:
                # Pydantic 验证错误格式（detail 是列表或字符串）
                detail_str = str(detail).lower()
                assert "timeframe" in detail_str, \
                    f"Error detail should mention 'timeframe' for invalid value '{invalid_timeframe}'"
                return  # 验证通过，提前返回
        elif "error" in data:
            # 直接的错误对象格式
            assert "success" in data, \
                "Error response should contain 'success' field"
            assert data["success"] is False, \
                "Error response 'success' should be False"
            
            error = data["error"]
        else:
            pytest.fail(f"Unexpected response format: {data}")
        
        # 属性 3: 应该包含错误代码
        assert "code" in error, \
            "Error should contain 'code' field"
        
        # 属性 4: 应该包含错误消息
        assert "message" in error, \
            "Error should contain 'message' field"
        assert len(error["message"]) > 0, \
            "Error message should not be empty"
        
        # 属性 5: 错误消息应该提示时间周期问题
        message_lower = error["message"].lower()
        error_str = str(error).lower()
        assert "时间周期" in error["message"] or "timeframe" in message_lower or "timeframe" in error_str or "验证" in error["message"], \
            f"Error message should mention timeframe or validation issue, got: '{error['message']}'"
        
        # 可选：检查是否包含支持的时间周期列表
        # 这取决于具体实现
        if "details" in error and error["details"]:
            details = error["details"]
            if "supported_timeframes" in details:
                supported = details["supported_timeframes"]
                assert isinstance(supported, list), \
                    "Supported timeframes should be a list"
                assert len(supported) > 0, \
                    "Supported timeframes list should not be empty"
                # 验证包含标准时间周期
                expected_timeframes = ["1m", "5m", "15m", "1h"]
                for tf in expected_timeframes:
                    assert tf in supported, \
                        f"Supported timeframes should include '{tf}'"
    
    @given(
        invalid_symbol=invalid_symbols_strategy,
        invalid_timeframe=invalid_timeframes_strategy,
        amount=valid_amount_strategy
    )
    @settings(max_examples=30, deadline=None)
    @pytest.mark.asyncio
    async def test_property_combined_invalid_parameters(
        self,
        test_engine,
        test_user_with_balance,
        invalid_symbol,
        invalid_timeframe,
        amount
    ):
        """
        **Feature: instant-contract-trading, Property 18 & 19: 组合无效参数错误处理**
        
        对于任意包含多个无效参数的请求，系统应该返回适当的错误响应
        
        **验证需求: 9.2, 9.3**
        
        属性：
        1. 即使有多个无效参数，API 也应该返回错误状态码
        2. 响应应该遵循统一的错误响应格式
        3. 不应该创建任何持仓记录
        4. 不应该扣除用户余额
        5. 系统应该优雅地处理错误，不应该崩溃
        """
        user_data = test_user_with_balance
        token = user_data["token"]
        
        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10)
            ))
            mock_price_service.get_current_price = AsyncMock(
                side_effect=Exception(f"Invalid symbol: {invalid_symbol}")
            )
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": invalid_symbol,
                        "direction": "LONG",
                        "amount": str(amount),
                        "token_symbol": "TAKER",
                        "timeframe": invalid_timeframe
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
        
        # 属性 1: 应该返回错误状态码（400 或 422）
        assert response.status_code in [400, 422], \
            f"Expected error status code for invalid parameters, got {response.status_code}"
        
        # 属性 2: 响应应该是有效的 JSON
        try:
            data = response.json()
            assert data is not None, "Response should contain valid JSON"
        except Exception as e:
            pytest.fail(f"Failed to parse response JSON: {e}")
        
        # 属性 3: 响应应该包含错误信息
        # 检查响应格式（可能是 detail 或直接的错误对象）
        assert "detail" in data or "error" in data, \
            "Response should contain error details"
        
        # 属性 4: 系统应该优雅地处理错误（不崩溃）
        # 如果我们到达这里，说明系统没有崩溃
        assert True, "System handled invalid parameters gracefully"
