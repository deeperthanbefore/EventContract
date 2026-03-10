"""
认证测试辅助函数
"""

from eth_account.messages import encode_defunct
from eth_account import Account
from httpx import AsyncClient


async def nonce_login(
    client: AsyncClient,
    wallet_address: str,
    private_key: str,
    referrer_code: str | None = None,
):
    """
    通过 nonce/challenge 流程完成登录请求并返回响应
    """
    nonce_response = await client.post(
        "/api/v1/auth/nonce",
        json={"wallet_address": wallet_address},
    )
    assert nonce_response.status_code == 200, f"Get nonce failed: {nonce_response.text}"
    nonce_payload = nonce_response.json()
    assert nonce_payload.get("success") is True
    message = nonce_payload["data"]["message"]

    message_hash = encode_defunct(text=message)
    signed_message = Account.sign_message(message_hash, private_key=private_key)
    signature = signed_message.signature.hex()
    if not signature.startswith("0x"):
        signature = f"0x{signature}"

    return await client.post(
        "/api/v1/auth/login",
        json={
            "wallet_address": wallet_address,
            "signature": signature,
            "message": message,
            "referrer_code": referrer_code,
        },
    )

