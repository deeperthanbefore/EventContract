"""
认证服务测试模块

测试 AuthService 的各项功能
"""
import pytest
from datetime import datetime, timedelta, timezone
from jose import JWTError
from eth_account import Account
from eth_account.messages import encode_defunct

import sys
sys.path.insert(0, '/app')

from services.auth_service import AuthService
from services.user_service import UserService
from models.user import User
from utils.jwt import create_jwt_token
from config import settings


class TestAuthService:
    """认证服务测试类"""
    
    @pytest.fixture
    def auth_service(self):
        """创建认证服务实例"""
        return AuthService()
    
    @pytest.fixture
    def test_wallet(self):
        """创建测试钱包"""
        account = Account.create()
        return {
            "address": account.address,
            "private_key": account.key.hex()
        }
    
    @pytest.fixture
    def test_message(self):
        """创建测试消息"""
        timestamp = datetime.utcnow().isoformat() + "Z"
        return f"Login to instantContract at {timestamp}"
    
    @pytest.fixture
    def test_signature(self, test_wallet, test_message):
        """创建测试签名"""
        message_hash = encode_defunct(text=test_message)
        signed_message = Account.sign_message(
            message_hash,
            private_key=test_wallet["private_key"]
        )
        return signed_message.signature.hex()
    
    def test_verify_signature_valid(
        self,
        auth_service,
        test_wallet,
        test_message,
        test_signature
    ):
        """测试验证有效签名"""
        result = auth_service.verify_signature(
            wallet_address=test_wallet["address"],
            message=test_message,
            signature=test_signature
        )
        assert result is True
    
    def test_verify_signature_invalid_address(
        self,
        auth_service,
        test_message,
        test_signature
    ):
        """测试验证签名时使用错误的钱包地址"""
        wrong_address = "0x0000000000000000000000000000000000000000"
        result = auth_service.verify_signature(
            wallet_address=wrong_address,
            message=test_message,
            signature=test_signature
        )
        assert result is False
    
    def test_verify_signature_invalid_signature(
        self,
        auth_service,
        test_wallet,
        test_message
    ):
        """测试验证无效签名"""
        invalid_signature = "0x" + "0" * 130
        result = auth_service.verify_signature(
            wallet_address=test_wallet["address"],
            message=test_message,
            signature=invalid_signature
        )
        assert result is False
    
    @pytest.mark.asyncio
    async def test_login_or_register_new_user(
        self,
        auth_service,
        test_session,
        test_wallet
    ):
        """测试新用户注册"""
        user = await auth_service.login_or_register(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        
        assert user is not None
        assert user.id is not None
        assert user.wallet_address.lower() == test_wallet["address"].lower()
        assert user.user_level == 0
        assert user.referrer_id is None
    
    @pytest.mark.asyncio
    async def test_login_or_register_existing_user(
        self,
        auth_service,
        test_session,
        test_wallet
    ):
        """测试已存在用户登录"""
        # 先创建用户
        user1 = await auth_service.login_or_register(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 再次登录
        user2 = await auth_service.login_or_register(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        
        assert user1.id == user2.id
        assert user1.wallet_address == user2.wallet_address
    
    @pytest.mark.asyncio
    async def test_login_or_register_with_referrer(
        self,
        auth_service,
        test_session
    ):
        """测试通过邀请链接注册"""
        # 创建邀请人
        referrer_account = Account.create()
        referrer = await auth_service.login_or_register(
            wallet_address=referrer_account.address,
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 创建被邀请用户
        new_account = Account.create()
        new_user = await auth_service.login_or_register(
            wallet_address=new_account.address,
            referrer_code=referrer.referrer_code,
            session=test_session
        )
        
        assert new_user.referrer_id == referrer.id

    @pytest.mark.asyncio
    async def test_issue_login_challenge_success(
        self,
        auth_service,
        test_session,
        test_wallet
    ):
        """测试签发登录 challenge 成功"""
        challenge = await auth_service.issue_login_challenge(
            wallet_address=test_wallet["address"],
            session=test_session
        )

        assert challenge.id is not None
        assert challenge.wallet_address == test_wallet["address"].lower()
        assert challenge.nonce is not None
        assert challenge.message is not None
        assert test_wallet["address"].lower() in challenge.message.lower()
        assert challenge.used_at is None
        assert challenge.expires_at > datetime.now(timezone.utc)

    @pytest.mark.asyncio
    async def test_challenge_can_be_consumed_only_once(
        self,
        auth_service,
        test_session,
        test_wallet
    ):
        """测试 challenge 只能消费一次（防重放）"""
        challenge = await auth_service.issue_login_challenge(
            wallet_address=test_wallet["address"],
            session=test_session
        )
        validated = await auth_service.validate_login_challenge(
            wallet_address=test_wallet["address"],
            message=challenge.message,
            session=test_session
        )

        first_consume = await auth_service.consume_login_challenge(
            challenge_id=validated.id,
            session=test_session
        )
        second_consume = await auth_service.consume_login_challenge(
            challenge_id=validated.id,
            session=test_session
        )

        assert first_consume is True
        assert second_consume is False
    
    def test_create_access_token(self, auth_service, test_wallet):
        """测试创建 JWT Token"""
        user_id = 123
        token = auth_service.create_access_token(
            user_id=user_id,
            wallet_address=test_wallet["address"]
        )
        
        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_verify_token_valid(self, auth_service, test_wallet):
        """测试验证有效 Token"""
        user_id = 123
        token = auth_service.create_access_token(
            user_id=user_id,
            wallet_address=test_wallet["address"]
        )
        
        payload = auth_service.verify_token(token)
        
        assert payload is not None
        assert int(payload.get("sub")) == user_id
        assert payload.get("wallet_address") == test_wallet["address"]
    
    def test_verify_token_invalid(self, auth_service):
        """测试验证无效 Token"""
        invalid_token = "invalid.token.here"
        
        with pytest.raises(JWTError):
            auth_service.verify_token(invalid_token)
    
    def test_refresh_token_valid(self, auth_service, test_wallet):
        """测试刷新有效 Token"""
        import time
        user_id = 123
        old_token = auth_service.create_access_token(
            user_id=user_id,
            wallet_address=test_wallet["address"]
        )
        
        # 等待 1 秒确保时间戳不同
        time.sleep(1)
        
        new_token = auth_service.refresh_token(old_token)
        
        assert new_token is not None
        assert new_token != old_token
        
        # 验证新 Token 包含相同的用户信息
        payload = auth_service.verify_token(new_token)
        assert int(payload.get("sub")) == user_id
        assert payload.get("wallet_address") == test_wallet["address"]
    
    def test_refresh_token_expired_beyond_window(self, auth_service, test_wallet):
        """测试刷新超过窗口期的 Token"""
        user_id = 123
        
        # 创建一个已过期超过刷新窗口期的 Token
        from jose import jwt, ExpiredSignatureError
        
        # 手动创建一个过期的 Token
        expire = datetime.utcnow() - timedelta(hours=settings.JWT_REFRESH_WINDOW_HOURS + 1)
        to_encode = {
            "sub": str(user_id),
            "wallet_address": test_wallet["address"],
            "exp": expire,
            "iat": datetime.utcnow() - timedelta(hours=settings.JWT_REFRESH_WINDOW_HOURS + 2)
        }
        expired_token = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
        
        # JWT 解码时会抛出 ExpiredSignatureError，而不是 ValueError
        with pytest.raises(ExpiredSignatureError):
            auth_service.refresh_token(expired_token)
