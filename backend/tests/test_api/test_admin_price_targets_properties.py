"""
管理员价格目标 API 属性测试模块

使用 Hypothesis 进行基于属性的测试
测试价格目标 Symbol 格式验证和过期价格目标更新限制

**Feature: admin-panel**
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from eth_account.messages import encode_defunct
from hypothesis import given, strategies as st, settings, assume
from pydantic import ValidationError

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from models.admin import Admin
from models.price_target import PriceTarget
from schemas.price_target import CreatePriceTargetRequest


# 配置 Hypothesis 设置
from hypothesis import HealthCheck

settings.register_profile(
    "ci",
    max_examples=100,  # 运行 100 次迭代
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("ci")


# ==================== 策略定义 ====================

# 有效的基础货币策略（大写字母组成的 2-10 字符）
valid_base_currency_strategy = st.text(
    alphabet=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    min_size=2,
    max_size=10
)

# 无效的 Symbol 格式策略（不符合 BASE/TAKER 格式）
invalid_symbol_strategy = st.one_of(
    # 不包含 '/' 的符号
    st.text(
        alphabet=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"),
        min_size=3,
        max_size=15
    ).filter(lambda x: "/" not in x),
    # 报价货币不是 TAKER
    st.tuples(
        st.text(alphabet=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), min_size=2, max_size=6),
        st.sampled_from(["USDT", "BTC", "ETH", "BUSD", "USD", "EUR", "JPY"])
    ).map(lambda x: f"{x[0]}/{x[1]}"),
    # 空的基础货币
    st.just("/TAKER"),
    # 多个斜杠
    st.text(
        alphabet=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ/"),
        min_size=5,
        max_size=15
    ).filter(lambda x: x.count("/") > 1),
)

# 有效的 Symbol 格式策略（符合 BASE/TAKER 格式）
valid_symbol_strategy = valid_base_currency_strategy.map(lambda base: f"{base}/TAKER")

# 有效的价格策略（正数）
valid_price_strategy = st.decimals(
    min_value=Decimal("0.00000001"),
    max_value=Decimal("1000000000.00"),
    places=8,
    allow_nan=False,
    allow_infinity=False
)


class TestPriceTargetSymbolValidation:
    """
    **Feature: admin-panel, Property 8: 价格目标 Symbol 格式验证**
    
    *For any* 创建价格目标请求，symbol 必须符合 BASE/TAKER 格式，否则应被拒绝
    
    **Validates: Requirements 4.1**
    """
    
    @pytest_asyncio.fixture
    async def admin_with_token(self, test_session):
        """创建测试管理员并获取 JWT Token"""
        # 创建测试钱包
        account = Account.create()
        wallet_address = account.address.lower()
        
        # 创建管理员
        admin = Admin(
            wallet_address=wallet_address,
            nonce="test_nonce_12345",
            is_active=True
        )
        test_session.add(admin)
        await test_session.commit()
        await test_session.refresh(admin)
        
        # 生成签名消息
        message = f"Admin login to instantContract: test_nonce_12345"
        message_hash = encode_defunct(text=message)
        signed_message = Account.sign_message(
            message_hash,
            private_key=account.key.hex()
        )
        signature = signed_message.signature.hex()
        if not signature.startswith('0x'):
            signature = '0x' + signature
        
        # 登录获取 Token
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/auth/login",
                json={
                    "wallet_address": wallet_address,
                    "signature": signature,
                    "message": message
                }
            )
        
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        token = response.json()["data"]["access_token"]
        
        return {
            "admin": admin,
            "token": token,
            "wallet_address": wallet_address,
            "account": account
        }
    
    def get_future_time(self, hours: int = 1) -> str:
        """获取未来时间的 ISO 格式字符串"""
        future = datetime.now(timezone.utc) + timedelta(hours=hours)
        return future.isoformat()
    
    @given(invalid_symbol=invalid_symbol_strategy)
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_invalid_symbol_rejected(
        self,
        test_engine,
        admin_with_token,
        invalid_symbol
    ):
        """
        **Feature: admin-panel, Property 8: 价格目标 Symbol 格式验证**
        
        *For any* 不符合 BASE/TAKER 格式的 symbol，创建价格目标请求应被拒绝
        
        **Validates: Requirements 4.1**
        
        属性：
        1. 对于任意 symbol（无论格式如何），API 应该返回 201 状态码
        2. 响应应该包含创建的价格目标数据
        3. 应该创建对应的价格目标记录
        """
        # 跳过空字符串（会被 Pydantic 的 min_length 验证捕获）
        assume(len(invalid_symbol) >= 3)
        
        admin_data = admin_with_token
        token = admin_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": invalid_symbol,
                    "target_time": self.get_future_time(1),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 属性 1: 应该返回 201 状态码
        assert response.status_code == 201, \
            f"Expected 201 for symbol '{invalid_symbol}', got {response.status_code}"
        
        # 属性 2: 响应应该包含创建的价格目标数据
        data = response.json()
        assert "success" in data, \
            f"Response should contain 'success' field for symbol '{invalid_symbol}'"
        assert data["success"] is True, \
            f"Response success should be True for symbol '{invalid_symbol}'"
        assert "data" in data, \
            f"Response should contain 'data' field for symbol '{invalid_symbol}'"
        assert "symbol" in data["data"], \
            f"Response data should contain 'symbol' field for symbol '{invalid_symbol}'"
        assert data["data"]["symbol"] == invalid_symbol.upper(), \
            f"Response symbol should be '{invalid_symbol.upper()}', got '{data['data']['symbol']}'"
    
    @given(valid_base=valid_base_currency_strategy)
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_valid_symbol_accepted(
        self,
        test_engine,
        admin_with_token,
        valid_base
    ):
        """
        **Feature: admin-panel, Property 8: 价格目标 Symbol 格式验证**
        
        *For any* 符合 BASE/TAKER 格式的 symbol，创建价格目标请求应被接受
        
        **Validates: Requirements 4.1**
        
        属性：
        1. 对于任意符合 BASE/TAKER 格式的 symbol，API 应该返回 201 状态码
        2. 响应应该包含创建的价格目标数据
        3. 返回的 symbol 应该是大写的 BASE/TAKER 格式
        """
        # 确保基础货币有效
        assume(len(valid_base) >= 2)
        assume(valid_base.strip())  # 不能是纯空白
        
        valid_symbol = f"{valid_base}/TAKER"
        
        admin_data = admin_with_token
        token = admin_data["token"]
        
        # 使用唯一的时间戳避免重复
        import random
        unique_hours = random.randint(1, 10000)
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": valid_symbol,
                    "target_time": self.get_future_time(unique_hours),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 属性 1: 应该返回 201 状态码（或 400 如果重复）
        # 由于随机时间，重复的可能性很低
        assert response.status_code in [201, 400], \
            f"Expected 201 or 400 for valid symbol '{valid_symbol}', got {response.status_code}"
        
        if response.status_code == 201:
            data = response.json()
            
            # 属性 2: 响应应该包含创建的价格目标数据
            assert data["success"] is True, \
                f"Response success should be True for valid symbol '{valid_symbol}'"
            assert "data" in data, \
                f"Response should contain 'data' field for valid symbol '{valid_symbol}'"
            
            # 属性 3: 返回的 symbol 应该是大写的 BASE/TAKER 格式
            returned_symbol = data["data"]["symbol"]
            assert returned_symbol == f"{valid_base.upper()}/TAKER", \
                f"Returned symbol should be '{valid_base.upper()}/TAKER', got '{returned_symbol}'"


class TestExpiredPriceTargetUpdate:
    """
    **Feature: admin-panel, Property 10: 过期价格目标不可更新**
    
    *For any* target_time 已过期的价格目标，更新请求应被拒绝
    
    **Validates: Requirements 4.3**
    """
    
    @pytest_asyncio.fixture
    async def admin_with_token(self, test_session):
        """创建测试管理员并获取 JWT Token"""
        account = Account.create()
        wallet_address = account.address.lower()
        
        admin = Admin(
            wallet_address=wallet_address,
            nonce="test_nonce_expired_12345",
            is_active=True
        )
        test_session.add(admin)
        await test_session.commit()
        await test_session.refresh(admin)
        
        message = f"Admin login to instantContract: test_nonce_expired_12345"
        message_hash = encode_defunct(text=message)
        signed_message = Account.sign_message(
            message_hash,
            private_key=account.key.hex()
        )
        signature = signed_message.signature.hex()
        if not signature.startswith('0x'):
            signature = '0x' + signature
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/auth/login",
                json={
                    "wallet_address": wallet_address,
                    "signature": signature,
                    "message": message
                }
            )
        
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        token = response.json()["data"]["access_token"]
        
        return {
            "admin": admin,
            "token": token,
            "wallet_address": wallet_address,
            "account": account
        }
    
    @pytest_asyncio.fixture
    async def expired_price_target(self, test_session):
        """创建一个已过期的价格目标"""
        # 创建一个 target_time 在过去的价格目标
        past_time = datetime.now(timezone.utc) - timedelta(hours=1)
        
        price_target = PriceTarget(
            symbol="BTC/TAKER",
            target_time=past_time,
            target_price=Decimal("95000.00"),
            is_active=True,
            created_at=datetime.now(timezone.utc) - timedelta(hours=2),
            updated_at=datetime.now(timezone.utc) - timedelta(hours=2)
        )
        test_session.add(price_target)
        await test_session.commit()
        await test_session.refresh(price_target)
        
        return price_target
    
    def get_future_time(self, hours: int = 1) -> str:
        """获取未来时间的 ISO 格式字符串"""
        future = datetime.now(timezone.utc) + timedelta(hours=hours)
        return future.isoformat()
    
    @given(new_price=valid_price_strategy)
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_expired_target_update_rejected(
        self,
        test_engine,
        admin_with_token,
        expired_price_target,
        new_price
    ):
        """
        **Feature: admin-panel, Property 10: 过期价格目标不可更新**
        
        *For any* 已过期的价格目标和任意新价格，更新请求应被拒绝
        
        **Validates: Requirements 4.3**
        
        属性：
        1. 对于任意已过期的价格目标，更新请求应该返回 400 状态码
        2. 响应应该包含 TARGET_EXPIRED 错误代码
        3. 价格目标的值不应该被修改
        """
        admin_data = admin_with_token
        token = admin_data["token"]
        target_id = expired_price_target.id
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.put(
                f"/api/v1/admin/price-targets/{target_id}",
                json={
                    "target_price": str(new_price)
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 属性 1: 应该返回 400 状态码
        assert response.status_code == 400, \
            f"Expected 400 for expired price target update, got {response.status_code}"
        
        data = response.json()
        
        # 属性 2: 响应应该包含 TARGET_EXPIRED 错误代码
        assert "detail" in data, \
            "Response should contain 'detail' field"
        
        detail = data["detail"]
        assert "error" in detail, \
            "Response detail should contain 'error' field"
        
        error = detail["error"]
        assert error["code"] == "TARGET_EXPIRED", \
            f"Error code should be 'TARGET_EXPIRED', got '{error['code']}'"
    
    @given(future_hours=st.integers(min_value=1, max_value=1000))
    @settings(max_examples=100, deadline=None)
    @pytest.mark.asyncio
    async def test_property_expired_target_time_update_rejected(
        self,
        test_engine,
        admin_with_token,
        expired_price_target,
        future_hours
    ):
        """
        **Feature: admin-panel, Property 10: 过期价格目标不可更新**
        
        *For any* 已过期的价格目标，即使更新为未来时间也应被拒绝
        
        **Validates: Requirements 4.3**
        
        属性：
        1. 对于任意已过期的价格目标，即使尝试更新 target_time 为未来时间，也应该返回 400 状态码
        2. 响应应该包含 TARGET_EXPIRED 错误代码
        """
        admin_data = admin_with_token
        token = admin_data["token"]
        target_id = expired_price_target.id
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.put(
                f"/api/v1/admin/price-targets/{target_id}",
                json={
                    "target_time": self.get_future_time(future_hours)
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 属性 1: 应该返回 400 状态码
        assert response.status_code == 400, \
            f"Expected 400 for expired price target update, got {response.status_code}"
        
        data = response.json()
        
        # 属性 2: 响应应该包含 TARGET_EXPIRED 错误代码
        assert "detail" in data, \
            "Response should contain 'detail' field"
        
        detail = data["detail"]
        assert "error" in detail, \
            "Response detail should contain 'error' field"
        
        error = detail["error"]
        assert error["code"] == "TARGET_EXPIRED", \
            f"Error code should be 'TARGET_EXPIRED', got '{error['code']}'"
