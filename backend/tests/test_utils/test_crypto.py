"""
加密和签名验证工具测试模块
"""

import pytest
from eth_account import Account
from eth_account.messages import encode_defunct
from utils.crypto import verify_eth_signature, generate_login_message


class TestVerifyEthSignature:
    """测试以太坊签名验证"""
    
    def test_valid_signature(self):
        """测试有效签名验证"""
        # 创建测试账户
        account = Account.create()
        wallet_address = account.address
        message = "Test message"
        
        # 签名消息
        message_hash = encode_defunct(text=message)
        signed_message = account.sign_message(message_hash)
        signature = signed_message.signature.hex()
        
        # 验证签名
        result = verify_eth_signature(wallet_address, message, signature)
        assert result is True
    
    def test_invalid_signature(self):
        """测试无效签名"""
        wallet_address = "0x1234567890123456789012345678901234567890"
        message = "Test message"
        signature = "0x" + "0" * 130
        
        result = verify_eth_signature(wallet_address, message, signature)
        assert result is False
    
    def test_wrong_address(self):
        """测试错误的钱包地址"""
        account = Account.create()
        message = "Test message"
        
        # 使用正确账户签名
        message_hash = encode_defunct(text=message)
        signed_message = account.sign_message(message_hash)
        signature = signed_message.signature.hex()
        
        # 使用错误的地址验证
        wrong_address = "0x1234567890123456789012345678901234567890"
        result = verify_eth_signature(wrong_address, message, signature)
        assert result is False
    
    def test_case_insensitive_address(self):
        """测试地址大小写不敏感"""
        account = Account.create()
        wallet_address = account.address
        message = "Test message"
        
        # 签名消息
        message_hash = encode_defunct(text=message)
        signed_message = account.sign_message(message_hash)
        signature = signed_message.signature.hex()
        
        # 使用小写地址验证
        result = verify_eth_signature(wallet_address.lower(), message, signature)
        assert result is True


class TestGenerateLoginMessage:
    """测试登录消息生成"""
    
    def test_generate_message_format(self):
        """测试消息格式"""
        timestamp = "2024-01-01T00:00:00Z"
        message = generate_login_message(timestamp)
        
        assert message == f"Login to instantContract at {timestamp}"
        assert "Login to instantContract" in message
        assert timestamp in message
    
    def test_generate_message_with_different_timestamps(self):
        """测试不同时间戳"""
        timestamp1 = "2024-01-01T00:00:00Z"
        timestamp2 = "2024-12-31T23:59:59Z"
        
        message1 = generate_login_message(timestamp1)
        message2 = generate_login_message(timestamp2)
        
        assert message1 != message2
        assert timestamp1 in message1
        assert timestamp2 in message2
