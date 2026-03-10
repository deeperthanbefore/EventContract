"""
API 依赖函数测试

测试 api/deps.py 中的依赖注入函数
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from fastapi import HTTPException

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from api.deps import get_current_user_from_query
from models.user import User


class TestGetCurrentUserFromQuery:
    """测试 get_current_user_from_query 依赖函数"""
    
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
            "wallet_address": wallet_address
        }
    
    @pytest.mark.asyncio
    async def test_get_current_user_from_query_success(
        self,
        test_session,
        test_user_with_token
    ):
        """测试从查询参数获取用户成功"""
        user_data = test_user_with_token
        token = user_data["token"]
        expected_user = user_data["user"]
        
        # 调用依赖函数
        user = await get_current_user_from_query(token=token, session=test_session)
        
        # 验证返回的用户
        assert user is not None
        assert user.id == expected_user.id
        assert user.wallet_address == expected_user.wallet_address
    
    @pytest.mark.asyncio
    async def test_get_current_user_from_query_invalid_token(
        self,
        test_session
    ):
        """测试无效 Token 时抛出异常"""
        invalid_token = "invalid.token.here"
        
        # 验证抛出 401 异常
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user_from_query(token=invalid_token, session=test_session)
        
        assert exc_info.value.status_code == 401
        assert "Invalid authentication credentials" in exc_info.value.detail
    
    @pytest.mark.asyncio
    async def test_get_current_user_from_query_expired_token(
        self,
        test_session
    ):
        """测试过期 Token 时抛出异常"""
        # 使用一个格式正确但已过期的 Token
        expired_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyLCJleHAiOjE1MTYyMzkwMjJ9.4Adcj0vfLwf6JqLnKnqbqKqYqKqYqKqYqKqYqKqYqKqY"
        
        # 验证抛出 401 异常
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user_from_query(token=expired_token, session=test_session)
        
        assert exc_info.value.status_code == 401
    
    @pytest.mark.asyncio
    async def test_get_current_user_from_query_user_not_found(
        self,
        test_session
    ):
        """测试用户不存在时抛出异常"""
        # 创建一个有效的 Token，但用户 ID 不存在
        from utils.jwt import create_jwt_token
        
        fake_user_id = 99999
        fake_wallet_address = "0x0000000000000000000000000000000000000000"
        token = create_jwt_token(user_id=fake_user_id, wallet_address=fake_wallet_address)
        
        # 验证抛出 401 异常
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user_from_query(token=token, session=test_session)
        
        assert exc_info.value.status_code == 401
        assert "User not found" in exc_info.value.detail


# SSE 流测试被跳过，因为流式响应会阻塞测试
# SSE 功能已在集成测试中通过手动测试验证
