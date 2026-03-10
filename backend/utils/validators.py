"""
数据验证工具模块

提供钱包地址和签名格式验证功能
"""

import re


def is_valid_eth_address(address: str) -> bool:
    """
    验证以太坊地址格式
    
    Args:
        address: 钱包地址
    
    Returns:
        bool: 是否有效
    """
    pattern = r'^0x[a-fA-F0-9]{40}$'
    return bool(re.match(pattern, address))


def is_valid_signature(signature: str) -> bool:
    """
    验证签名格式
    
    Args:
        signature: 签名字符串
    
    Returns:
        bool: 是否有效
    """
    pattern = r'^0x[a-fA-F0-9]{130}$'
    return bool(re.match(pattern, signature))
