"""
加密和签名验证工具模块

提供 Web3 钱包签名验证、登录消息生成和合约签名功能
"""

from datetime import datetime
from typing import Tuple

from eth_account.messages import encode_defunct
from eth_account import Account
from web3 import Web3


def verify_eth_signature(
    wallet_address: str,
    message: str,
    signature: str
) -> bool:
    """
    验证以太坊签名
    
    Args:
        wallet_address: 钱包地址
        message: 原始消息
        signature: 签名
    
    Returns:
        bool: 签名是否有效
    """
    try:
        # 编码消息
        message_hash = encode_defunct(text=message)
        # 恢复签名者地址
        recovered_address = Account.recover_message(
            message_hash,
            signature=signature
        )
        # 比较地址（不区分大小写）
        return recovered_address.lower() == wallet_address.lower()
    except Exception:
        return False


def generate_login_message(timestamp: str) -> str:
    """
    生成登录消息
    
    Args:
        timestamp: ISO 格式时间戳
    
    Returns:
        str: 登录消息
    """
    return f"Login to instantContract at {timestamp}"


def generate_login_challenge_message(
    wallet_address: str,
    nonce: str,
    expires_at: datetime
) -> str:
    """
    生成带 challenge 的登录消息

    Args:
        wallet_address: 钱包地址（建议小写）
        nonce: 服务端随机挑战
        expires_at: 过期时间（UTC）

    Returns:
        str: 用于钱包签名的完整消息
    """
    expires_at_iso = expires_at.replace(microsecond=0).isoformat()
    return (
        "instantContract Wallet Login\n"
        f"Wallet: {wallet_address}\n"
        f"Nonce: {nonce}\n"
        f"Expires At: {expires_at_iso}"
    )


def sign_contract_message(
    private_key: str,
    *abi_values: any,
) -> Tuple[str, str, int]:
    """
    使用管理员私钥对合约参数进行签名，兼容 Solidity ecrecover 验证。

    签名流程与合约 verifyMessage 对应：
      1. msgHash = keccak256(abi.encodePacked(...values))
      2. prefixedHash = keccak256("\\x19Ethereum Signed Message:\\n32" + msgHash)
      3. ecrecover(prefixedHash, v, r, s) == secretSigner

    Args:
        private_key: 管理员私钥（hex，带或不带 0x 前缀）
        *abi_values: 需要打包的参数值，每个元素为 (type_str, value) 元组
                     例如 ("uint256", 100), ("string", "seed123")

    Returns:
        (r, s, v) 元组：r 和 s 为 bytes32 hex 字符串，v 为 int
    """
    w3 = Web3()

    # abi.encodePacked
    types = [t for t, _ in abi_values]
    values = [v for _, v in abi_values]
    packed = w3.solidity_keccak(types, values)

    # 以太坊签名（自动加 "\x19Ethereum Signed Message:\n32" 前缀）
    message = encode_defunct(primitive=packed)
    signed = Account.sign_message(message, private_key=private_key)

    r = "0x" + signed.r.to_bytes(32, "big").hex()
    s = "0x" + signed.s.to_bytes(32, "big").hex()
    v = signed.v

    return r, s, v
