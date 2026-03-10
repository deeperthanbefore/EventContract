"""
数据验证工具测试模块
"""

import pytest
from utils.validators import is_valid_eth_address, is_valid_signature


class TestIsValidEthAddress:
    """测试以太坊地址验证"""
    
    def test_valid_address(self):
        """测试有效地址"""
        valid_addresses = [
            "0x1234567890123456789012345678901234567890",
            "0xAbCdEf1234567890123456789012345678901234",
            "0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF",
            "0x0000000000000000000000000000000000000000",
        ]
        
        for address in valid_addresses:
            assert is_valid_eth_address(address) is True
    
    def test_invalid_address_no_prefix(self):
        """测试无 0x 前缀的地址"""
        address = "1234567890123456789012345678901234567890"
        assert is_valid_eth_address(address) is False
    
    def test_invalid_address_wrong_length(self):
        """测试长度错误的地址"""
        invalid_addresses = [
            "0x123",
            "0x12345678901234567890123456789012345678901",  # 41 字符
            "0x123456789012345678901234567890123456789",    # 39 字符
        ]
        
        for address in invalid_addresses:
            assert is_valid_eth_address(address) is False
    
    def test_invalid_address_invalid_chars(self):
        """测试包含非法字符的地址"""
        invalid_addresses = [
            "0x123456789012345678901234567890123456789G",  # G 不是十六进制
            "0x123456789012345678901234567890123456789z",  # z 不是十六进制
            "0x 1234567890123456789012345678901234567890", # 包含空格
        ]
        
        for address in invalid_addresses:
            assert is_valid_eth_address(address) is False
    
    def test_empty_address(self):
        """测试空地址"""
        assert is_valid_eth_address("") is False


class TestIsValidSignature:
    """测试签名验证"""
    
    def test_valid_signature(self):
        """测试有效签名"""
        valid_signatures = [
            "0x" + "a" * 130,
            "0x" + "1234567890abcdef" * 8 + "12",
            "0x" + "F" * 130,
        ]
        
        for signature in valid_signatures:
            assert is_valid_signature(signature) is True
    
    def test_invalid_signature_no_prefix(self):
        """测试无 0x 前缀的签名"""
        signature = "a" * 130
        assert is_valid_signature(signature) is False
    
    def test_invalid_signature_wrong_length(self):
        """测试长度错误的签名"""
        invalid_signatures = [
            "0x" + "a" * 129,  # 129 字符
            "0x" + "a" * 131,  # 131 字符
            "0x" + "a" * 64,   # 64 字符
        ]
        
        for signature in invalid_signatures:
            assert is_valid_signature(signature) is False
    
    def test_invalid_signature_invalid_chars(self):
        """测试包含非法字符的签名"""
        invalid_signatures = [
            "0x" + "g" * 130,  # g 不是十六进制
            "0x" + "z" * 130,  # z 不是十六进制
        ]
        
        for signature in invalid_signatures:
            assert is_valid_signature(signature) is False
    
    def test_empty_signature(self):
        """测试空签名"""
        assert is_valid_signature("") is False
