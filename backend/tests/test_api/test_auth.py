"""
认证 API 端点集成测试

测试 /api/v1/auth 下的所有端点
"""
import pytest
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from eth_account.messages import encode_defunct

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app


class TestAuthAPI:
    """认证 API 测试类"""

    @pytest.fixture
    def test_wallet(self):
        """创建测试钱包"""
        account = Account.create()
        return {
            "address": account.address,
            "private_key": account.key.hex()
        }

    async def _request_user_nonce(self, client: AsyncClient, wallet_address: str) -> dict:
        """请求用户登录 nonce"""
        response = await client.post(
            "/api/v1/auth/nonce",
            json={"wallet_address": wallet_address}
        )
        assert response.status_code == 200, f"Get nonce failed: {response.text}"
        payload = response.json()
        assert payload["success"] is True
        assert "data" in payload
        assert "nonce" in payload["data"]
        assert "message" in payload["data"]
        assert "expires_at" in payload["data"]
        return payload["data"]

    @staticmethod
    def _sign_message(private_key: str, message: str) -> str:
        """使用私钥对消息签名"""
        message_hash = encode_defunct(text=message)
        signed_message = Account.sign_message(
            message_hash,
            private_key=private_key
        )
        sig_hex = signed_message.signature.hex()
        if not sig_hex.startswith("0x"):
            sig_hex = "0x" + sig_hex
        return sig_hex

    async def _nonce_login(
        self,
        client: AsyncClient,
        wallet_address: str,
        private_key: str,
        referrer_code: str | None = None,
        message_override: str | None = None,
        signature_override: str | None = None,
        headers: dict | None = None,
    ):
        """完整 nonce 登录流程"""
        nonce_payload = await self._request_user_nonce(client, wallet_address)
        message = message_override or nonce_payload["message"]
        signature = signature_override or self._sign_message(private_key, message)

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "wallet_address": wallet_address,
                "signature": signature,
                "message": message,
                "referrer_code": referrer_code,
            },
            headers=headers,
        )
        return response, nonce_payload

    @pytest.mark.asyncio
    async def test_get_nonce_success(self, test_engine, test_wallet):
        """测试获取 nonce 成功"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = await self._request_user_nonce(client, test_wallet["address"])

        assert payload["nonce"]
        assert test_wallet["address"].lower() in payload["message"].lower()

    @pytest.mark.asyncio
    async def test_login_new_user_success(self, test_engine, test_wallet):
        """测试新用户登录成功"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response, _ = await self._nonce_login(
                client=client,
                wallet_address=test_wallet["address"],
                private_key=test_wallet["private_key"],
            )

        assert response.status_code == 200
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data

        # 验证 Token 信息
        assert "access_token" in data["data"]
        assert data["data"]["token_type"] == "bearer"
        assert data["data"]["expires_in"] > 0

        # 验证用户信息
        user_info = data["data"]["user"]
        assert user_info["wallet_address"].lower() == test_wallet["address"].lower()
        assert user_info["user_level"] == 0
        assert user_info["referrer_id"] is None
        assert "id" in user_info
        assert "created_at" in user_info

    @pytest.mark.asyncio
    async def test_login_existing_user_success(self, test_engine, test_wallet):
        """测试已存在用户登录成功"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 第一次登录（注册）
            response1, _ = await self._nonce_login(
                client=client,
                wallet_address=test_wallet["address"],
                private_key=test_wallet["private_key"],
            )

            # 验证第一次请求成功
            assert response1.status_code == 200, f"First login failed: {response1.text}"
            user_id_1 = response1.json()["data"]["user"]["id"]

            # 第二次登录（需要新的 nonce）
            response2, _ = await self._nonce_login(
                client=client,
                wallet_address=test_wallet["address"],
                private_key=test_wallet["private_key"],
            )

        assert response2.status_code == 200
        data = response2.json()

        # 验证返回的是同一个用户
        user_id_2 = data["data"]["user"]["id"]
        assert user_id_1 == user_id_2

    @pytest.mark.asyncio
    async def test_login_replay_attack_blocked(self, test_engine, test_wallet):
        """测试重放攻击被拦截（同一 message/signature 只能成功一次）"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            nonce_payload = await self._request_user_nonce(client, test_wallet["address"])
            message = nonce_payload["message"]
            signature = self._sign_message(test_wallet["private_key"], message)

            first_response = await client.post(
                "/api/v1/auth/login",
                json={
                    "wallet_address": test_wallet["address"],
                    "signature": signature,
                    "message": message,
                    "referrer_code": None,
                },
            )
            second_response = await client.post(
                "/api/v1/auth/login",
                json={
                    "wallet_address": test_wallet["address"],
                    "signature": signature,
                    "message": message,
                    "referrer_code": None,
                },
            )

        assert first_response.status_code == 200
        assert second_response.status_code == 401
        detail = second_response.json()["detail"]
        assert detail["error"]["code"] == "AUTH_005"

    @pytest.mark.asyncio
    async def test_login_with_referrer_success(self, test_engine):
        """测试通过邀请链接注册成功"""
        # 创建邀请人
        referrer_account = Account.create()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 邀请人注册
            referrer_response, _ = await self._nonce_login(
                client=client,
                wallet_address=referrer_account.address,
                private_key=referrer_account.key.hex(),
            )

            assert referrer_response.status_code == 200, f"Referrer login failed: {referrer_response.text}"
            referrer_code = referrer_response.json()["data"]["user"]["referrer_code"]
            referrer_id = referrer_response.json()["data"]["user"]["id"]

            # 被邀请用户注册
            new_account = Account.create()
            new_user_response, _ = await self._nonce_login(
                client=client,
                wallet_address=new_account.address,
                private_key=new_account.key.hex(),
                referrer_code=referrer_code,
            )

        assert new_user_response.status_code == 200
        data = new_user_response.json()

        # 验证邀请关系
        assert data["data"]["user"]["referrer_id"] == referrer_id

    @pytest.mark.asyncio
    async def test_login_invalid_signature(self, test_engine, test_wallet):
        """测试使用无效签名登录失败"""
        invalid_signature = "0x" + "0" * 130

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            nonce_payload = await self._request_user_nonce(client, test_wallet["address"])
            response = await client.post(
                "/api/v1/auth/login",
                json={
                    "wallet_address": test_wallet["address"],
                    "signature": invalid_signature,
                    "message": nonce_payload["message"],
                    "referrer_code": None,
                }
            )

        assert response.status_code == 401
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "AUTH_001"

    @pytest.mark.asyncio
    async def test_login_without_nonce_failed(self, test_engine, test_wallet):
        """测试未申请 nonce 直接登录失败"""
        message = "Login to instantContract at 2026-01-01T00:00:00Z"
        signature = self._sign_message(test_wallet["private_key"], message)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={
                    "wallet_address": test_wallet["address"],
                    "signature": signature,
                    "message": message,
                    "referrer_code": None,
                }
            )

        assert response.status_code == 401
        data = response.json()
        assert data["detail"]["error"]["code"] == "AUTH_005"

    @pytest.mark.asyncio
    async def test_login_invalid_wallet_address(self, test_engine, test_wallet):
        """测试使用无效钱包地址格式登录失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/nonce",
                json={"wallet_address": "invalid_address"}
            )

        # 验证错误（可能是 400 或 422，取决于验证器）
        assert response.status_code in [400, 422]

    @pytest.mark.asyncio
    async def test_login_registration_ip_blocked_after_threshold(self, test_engine):
        """测试同一 IP 注册达到阈值后会被封禁（仅影响新注册）"""
        from config import settings

        original_limit = settings.REGISTRATION_IP_LIMIT
        original_block_seconds = settings.REGISTRATION_IP_BLOCK_SECONDS
        settings.REGISTRATION_IP_LIMIT = 2
        settings.REGISTRATION_IP_BLOCK_SECONDS = 86400

        fixed_ip_headers = {"X-Forwarded-For": "203.0.113.10"}
        wallet_1 = Account.create()
        wallet_2 = Account.create()
        wallet_3 = Account.create()

        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 第一次新注册：通过
                response_1, _ = await self._nonce_login(
                    client=client,
                    wallet_address=wallet_1.address,
                    private_key=wallet_1.key.hex(),
                    headers=fixed_ip_headers,
                )
                assert response_1.status_code == 200, f"first register failed: {response_1.text}"

                # 第二次新注册：通过，并触发该 IP 封禁
                response_2, _ = await self._nonce_login(
                    client=client,
                    wallet_address=wallet_2.address,
                    private_key=wallet_2.key.hex(),
                    headers=fixed_ip_headers,
                )
                assert response_2.status_code == 200, f"second register failed: {response_2.text}"

                # 旧用户登录仍然通过（不属于新注册）
                existing_login_response, _ = await self._nonce_login(
                    client=client,
                    wallet_address=wallet_1.address,
                    private_key=wallet_1.key.hex(),
                    headers=fixed_ip_headers,
                )
                assert existing_login_response.status_code == 200, (
                    f"existing user login should pass: {existing_login_response.text}"
                )

                # 第三次新注册：应被封禁拦截
                blocked_response, _ = await self._nonce_login(
                    client=client,
                    wallet_address=wallet_3.address,
                    private_key=wallet_3.key.hex(),
                    headers=fixed_ip_headers,
                )

            assert blocked_response.status_code == 429
            payload = blocked_response.json()
            assert payload["detail"]["error"]["code"] == "SYS_003"
            assert payload["detail"]["error"]["details"]["client_ip"] == "203.0.113.10"
        finally:
            settings.REGISTRATION_IP_LIMIT = original_limit
            settings.REGISTRATION_IP_BLOCK_SECONDS = original_block_seconds

    @pytest.mark.asyncio
    async def test_refresh_token_success(self, test_engine, test_wallet):
        """测试刷新 Token 成功"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 先登录获取 Token
            login_response, _ = await self._nonce_login(
                client=client,
                wallet_address=test_wallet["address"],
                private_key=test_wallet["private_key"],
            )

            # 验证登录成功
            assert login_response.status_code == 200, f"Login failed: {login_response.text}"
            access_token = login_response.json()["data"]["access_token"]

            # 刷新 Token
            refresh_response = await client.post(
                "/api/v1/auth/refresh",
                headers={"Authorization": f"Bearer {access_token}"}
            )

        assert refresh_response.status_code == 200
        data = refresh_response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert "access_token" in data["data"]
        assert data["data"]["token_type"] == "bearer"
        assert data["data"]["expires_in"] > 0

        # 验证返回了有效的 Token（可能与旧 Token 相同，如果在同一秒内生成）
        new_token = data["data"]["access_token"]
        assert new_token is not None
        assert len(new_token) > 0

    @pytest.mark.asyncio
    async def test_refresh_token_without_auth(self, test_engine):
        """测试未提供 Token 时刷新失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 401  # Unauthorized (no credentials)

    @pytest.mark.asyncio
    async def test_refresh_token_invalid_token(self, test_engine):
        """测试使用无效 Token 刷新失败"""
        invalid_token = "invalid.token.here"

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/refresh",
                headers={"Authorization": f"Bearer {invalid_token}"}
            )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_current_user_success(self, test_engine, test_wallet):
        """测试获取当前用户信息成功"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 先登录获取 Token
            login_response, _ = await self._nonce_login(
                client=client,
                wallet_address=test_wallet["address"],
                private_key=test_wallet["private_key"],
            )

            # 验证登录成功
            assert login_response.status_code == 200, f"Login failed: {login_response.text}"
            access_token = login_response.json()["data"]["access_token"]
            user_id = login_response.json()["data"]["user"]["id"]

            # 获取用户信息
            me_response = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {access_token}"}
            )

        assert me_response.status_code == 200
        data = me_response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data

        # 验证用户信息
        user_info = data["data"]
        assert user_info["id"] == user_id
        assert user_info["wallet_address"].lower() == test_wallet["address"].lower()
        assert user_info["user_level"] == 0
        assert "created_at" in user_info
        assert "updated_at" in user_info

    @pytest.mark.asyncio
    async def test_get_current_user_without_auth(self, test_engine):
        """测试未提供 Token 时获取用户信息失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/auth/me")

        assert response.status_code == 401  # Unauthorized (no credentials)

    @pytest.mark.asyncio
    async def test_get_current_user_invalid_token(self, test_engine):
        """测试使用无效 Token 获取用户信息失败"""
        invalid_token = "invalid.token.here"

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {invalid_token}"}
            )

        assert response.status_code == 401
