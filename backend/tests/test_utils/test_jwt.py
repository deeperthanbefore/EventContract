"""
JWT Token 处理工具测试模块
"""

import pytest
from datetime import datetime, timedelta
from jose import JWTError
from utils.jwt import create_jwt_token, decode_jwt_token, is_token_expired


class TestCreateJwtToken:
    """测试 JWT Token 创建"""
    
    def test_create_token_with_default_expiry(self):
        """测试使用默认过期时间创建 Token"""
        user_id = 1
        wallet_address = "0x1234567890123456789012345678901234567890"
        
        token = create_jwt_token(user_id, wallet_address)
        
        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_create_token_with_custom_expiry(self):
        """测试使用自定义过期时间创建 Token"""
        user_id = 1
        wallet_address = "0x1234567890123456789012345678901234567890"
        expires_delta = timedelta(hours=1)
        
        token = create_jwt_token(user_id, wallet_address, expires_delta)
        
        assert token is not None
        payload = decode_jwt_token(token)
        assert payload["sub"] == str(user_id)
        assert payload["wallet_address"] == wallet_address


class TestDecodeJwtToken:
    """测试 JWT Token 解码"""
    
    def test_decode_valid_token(self):
        """测试解码有效 Token"""
        user_id = 1
        wallet_address = "0x1234567890123456789012345678901234567890"
        
        token = create_jwt_token(user_id, wallet_address)
        payload = decode_jwt_token(token)
        
        assert payload["sub"] == str(user_id)
        assert payload["wallet_address"] == wallet_address
        assert "exp" in payload
        assert "iat" in payload
    
    def test_decode_invalid_token(self):
        """测试解码无效 Token"""
        invalid_token = "invalid.token.string"
        
        with pytest.raises(JWTError):
            decode_jwt_token(invalid_token)
    
    def test_decode_expired_token(self):
        """测试解码过期 Token"""
        user_id = 1
        wallet_address = "0x1234567890123456789012345678901234567890"
        expires_delta = timedelta(seconds=-1)
        
        token = create_jwt_token(user_id, wallet_address, expires_delta)
        
        with pytest.raises(JWTError):
            decode_jwt_token(token)


class TestIsTokenExpired:
    """测试 Token 过期检查"""
    
    def test_valid_token_not_expired(self):
        """测试有效 Token 未过期"""
        user_id = 1
        wallet_address = "0x1234567890123456789012345678901234567890"
        expires_delta = timedelta(hours=1)
        
        token = create_jwt_token(user_id, wallet_address, expires_delta)
        
        assert is_token_expired(token) is False
    
    def test_expired_token(self):
        """测试过期 Token"""
        user_id = 1
        wallet_address = "0x1234567890123456789012345678901234567890"
        expires_delta = timedelta(seconds=-1)
        
        token = create_jwt_token(user_id, wallet_address, expires_delta)
        
        assert is_token_expired(token) is True
    
    def test_invalid_token_is_expired(self):
        """测试无效 Token 被视为过期"""
        invalid_token = "invalid.token.string"
        
        assert is_token_expired(invalid_token) is True
