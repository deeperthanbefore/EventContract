"""
端到端测试

测试完整的业务流程，包括：
- 新用户通过邀请链接注册流程
- 用户生成邀请链接并分享
- 邀请列表查询
- Token 过期和刷新
"""
import pytest
import time
from datetime import datetime, timedelta
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from jose import jwt

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from config import settings


class TestEndToEnd:
    """端到端测试类"""

    @pytest.fixture(autouse=True)
    def relax_registration_ip_limit_for_e2e(self):
        """
        E2E 场景会在单测内连续创建多个账号，放宽IP限流避免非业务干扰
        """
        original_limit = settings.REGISTRATION_IP_LIMIT
        settings.REGISTRATION_IP_LIMIT = 1000
        try:
            yield
        finally:
            settings.REGISTRATION_IP_LIMIT = original_limit
    
    async def create_user_and_login(self, referrer_code=None):
        """辅助方法：创建用户并登录，返回用户数据和 Token"""
        account = Account.create()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await nonce_login(
                client=client,
                wallet_address=account.address,
                private_key=account.key.hex(),
                referrer_code=referrer_code,
            )
        
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()["data"]
        return {
            "token": data["access_token"],
            "user_id": data["user"]["id"],
            "wallet_address": data["user"]["wallet_address"],
            "user_level": data["user"]["user_level"],
            "referrer_id": data["user"]["referrer_id"],
            "referrer_code": data["user"].get("referrer_code"),
            "account": account
        }
    
    @pytest.mark.asyncio
    async def test_complete_referral_flow(self, test_engine):
        """
        测试完整的邀请流程：
        1. 用户 A 注册并登录
        2. 用户 A 生成邀请链接
        3. 用户 B 通过邀请链接注册
        4. 用户 C 通过邀请链接注册
        5. 用户 A 查询邀请列表，验证有 2 个被邀请用户
        """
        # Step 1: 用户 A 注册并登录
        user_a = await self.create_user_and_login()
        assert user_a["user_id"] is not None
        assert user_a["token"] is not None
        assert user_a["referrer_code"] is not None
        assert user_a["referrer_id"] is None  # 用户 A 没有邀请人
        
        # Step 2: 用户 A 生成邀请链接
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referral_response = await client.get(
                "/api/v1/users/referral-link",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        assert referral_response.status_code == 200
        referral_data = referral_response.json()["data"]
        assert referral_data["referral_code"] == user_a["referrer_code"]
        
        # Step 3: 用户 B 通过邀请链接注册
        user_b = await self.create_user_and_login(referrer_code=user_a["referrer_code"])
        assert user_b["referrer_id"] == user_a["user_id"]  # 验证邀请关系
        
        # Step 4: 用户 C 通过邀请链接注册
        user_c = await self.create_user_and_login(referrer_code=user_a["referrer_code"])
        assert user_c["referrer_id"] == user_a["user_id"]  # 验证邀请关系
        
        # Step 5: 用户 A 查询邀请列表
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referrals_response = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        assert referrals_response.status_code == 200
        referrals_data = referrals_response.json()["data"]
        
        # 验证邀请列表
        assert referrals_data["total"] == 2
        assert len(referrals_data["items"]) == 2
        
        # 验证被邀请用户的信息
        referral_ids = [item["id"] for item in referrals_data["items"]]
        assert user_b["user_id"] in referral_ids
        assert user_c["user_id"] in referral_ids
        
        # 验证每个被邀请用户的详细信息
        for item in referrals_data["items"]:
            assert item["user_level"] == 0
            assert "wallet_address" in item
            assert "created_at" in item
    
    @pytest.mark.asyncio
    async def test_multi_level_referral_chain(self, test_engine):
        """
        测试多级邀请链：
        1. 用户 A 注册
        2. 用户 B 通过 A 的邀请注册
        3. 用户 C 通过 B 的邀请注册
        4. 验证邀请关系：A -> B -> C
        """
        # 用户 A 注册
        user_a = await self.create_user_and_login()
        
        # 用户 B 通过 A 的邀请注册
        user_b = await self.create_user_and_login(referrer_code=user_a["referrer_code"])
        assert user_b["referrer_id"] == user_a["user_id"]
        
        # 用户 C 通过 B 的邀请注册
        user_c = await self.create_user_and_login(referrer_code=user_b["referrer_code"])
        assert user_c["referrer_id"] == user_b["user_id"]
        
        # 验证 A 的邀请列表只有 B
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            a_referrals = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        a_data = a_referrals.json()["data"]
        assert a_data["total"] == 1
        assert a_data["items"][0]["id"] == user_b["user_id"]
        
        # 验证 B 的邀请列表只有 C
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            b_referrals = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user_b['token']}"}
            )
        
        b_data = b_referrals.json()["data"]
        assert b_data["total"] == 1
        assert b_data["items"][0]["id"] == user_c["user_id"]
        
        # 验证 C 的邀请列表为空
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            c_referrals = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user_c['token']}"}
            )
        
        c_data = c_referrals.json()["data"]
        assert c_data["total"] == 0
    
    @pytest.mark.asyncio
    async def test_referral_link_sharing_and_usage(self, test_engine):
        """
        测试邀请链接分享和使用：
        1. 用户 A 生成邀请链接
        2. 多个新用户通过该链接注册
        3. 验证所有新用户都正确关联到用户 A
        """
        # 用户 A 注册并生成邀请链接
        user_a = await self.create_user_and_login()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referral_response = await client.get(
                "/api/v1/users/referral-link",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        referral_code = referral_response.json()["data"]["referral_code"]
        
        # 验证邀请码
        referrer_id = user_a["user_id"]
        assert referral_code == user_a["referrer_code"]
        
        # 5 个新用户通过邀请链接注册
        new_users = []
        for i in range(5):
            user = await self.create_user_and_login(referrer_code=referral_code)
            assert user["referrer_id"] == referrer_id
            new_users.append(user)
        
        # 验证用户 A 的邀请列表
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referrals_response = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        referrals_data = referrals_response.json()["data"]
        assert referrals_data["total"] == 5
        
        # 验证所有新用户都在邀请列表中
        referral_ids = [item["id"] for item in referrals_data["items"]]
        for user in new_users:
            assert user["user_id"] in referral_ids
    
    @pytest.mark.asyncio
    async def test_token_refresh_flow(self, test_engine):
        """
        测试 Token 刷新流程：
        1. 用户登录获取 Token
        2. 使用 Token 访问受保护的端点
        3. 刷新 Token
        4. 使用新 Token 访问受保护的端点
        5. 验证旧 Token 和新 Token 都有效（在过期前）
        """
        # Step 1: 用户登录
        user = await self.create_user_and_login()
        original_token = user["token"]
        
        transport = ASGITransport(app=app)
        
        # Step 2: 使用原始 Token 访问受保护端点
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            me_response_1 = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {original_token}"}
            )
        
        assert me_response_1.status_code == 200
        user_data_1 = me_response_1.json()["data"]
        assert user_data_1["id"] == user["user_id"]
        
        # Step 3: 刷新 Token
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            refresh_response = await client.post(
                "/api/v1/auth/refresh",
                headers={"Authorization": f"Bearer {original_token}"}
            )
        
        assert refresh_response.status_code == 200
        new_token = refresh_response.json()["data"]["access_token"]
        assert new_token is not None
        
        # Step 4: 使用新 Token 访问受保护端点
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            me_response_2 = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {new_token}"}
            )
        
        assert me_response_2.status_code == 200
        user_data_2 = me_response_2.json()["data"]
        assert user_data_2["id"] == user["user_id"]
        
        # Step 5: 验证原始 Token 仍然有效（如果未过期）
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            me_response_3 = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {original_token}"}
            )
        
        # 原始 Token 应该仍然有效
        assert me_response_3.status_code == 200
    
    @pytest.mark.asyncio
    async def test_token_expiration(self, test_engine):
        """
        测试 Token 过期：
        1. 创建一个已过期的 Token
        2. 尝试使用过期 Token 访问受保护端点
        3. 验证返回 401 错误
        """
        # 创建用户
        user = await self.create_user_and_login()
        
        # 手动创建一个已过期的 Token
        expired_time = datetime.utcnow() - timedelta(hours=1)  # 1 小时前过期
        expired_payload = {
            "sub": str(user["user_id"]),
            "wallet_address": user["wallet_address"],
            "exp": expired_time,
            "iat": datetime.utcnow() - timedelta(hours=25)
        }
        
        expired_token = jwt.encode(
            expired_payload,
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM
        )
        
        # 尝试使用过期 Token 访问受保护端点
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {expired_token}"}
            )
        
        # 验证返回 401 错误
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_complete_user_journey(self, test_engine):
        """
        测试完整的用户旅程：
        1. 新用户注册
        2. 获取用户信息
        3. 生成邀请链接
        4. 邀请新用户
        5. 查询邀请列表
        6. 刷新 Token
        7. 再次查询邀请列表验证 Token 有效
        """
        # Step 1: 新用户注册
        user = await self.create_user_and_login()
        assert user["user_id"] is not None
        
        transport = ASGITransport(app=app)
        
        # Step 2: 获取用户信息
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            me_response = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {user['token']}"}
            )
        
        assert me_response.status_code == 200
        user_info = me_response.json()["data"]
        assert user_info["id"] == user["user_id"]
        assert user_info["wallet_address"].lower() == user["wallet_address"].lower()
        
        # Step 3: 生成邀请链接
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referral_response = await client.get(
                "/api/v1/users/referral-link",
                headers={"Authorization": f"Bearer {user['token']}"}
            )
        
        assert referral_response.status_code == 200
        referral_code = referral_response.json()["data"]["referral_code"]
        
        # Step 4: 邀请 3 个新用户
        for i in range(3):
            await self.create_user_and_login(referrer_code=referral_code)
        
        # Step 5: 查询邀请列表
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referrals_response = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user['token']}"}
            )
        
        assert referrals_response.status_code == 200
        referrals_data = referrals_response.json()["data"]
        assert referrals_data["total"] == 3
        
        # Step 6: 刷新 Token
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            refresh_response = await client.post(
                "/api/v1/auth/refresh",
                headers={"Authorization": f"Bearer {user['token']}"}
            )
        
        assert refresh_response.status_code == 200
        new_token = refresh_response.json()["data"]["access_token"]
        
        # Step 7: 使用新 Token 再次查询邀请列表
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            referrals_response_2 = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {new_token}"}
            )
        
        assert referrals_response_2.status_code == 200
        referrals_data_2 = referrals_response_2.json()["data"]
        assert referrals_data_2["total"] == 3
    
    @pytest.mark.asyncio
    async def test_invalid_referrer_id(self, test_engine):
        """
        测试使用无效的 referrer_code 注册：
        1. 尝试使用不存在的 referrer_code 注册
        2. 验证用户创建成功但 referrer_id 为 NULL
        """
        # 使用一个不存在的 referrer_code（例如 "999999"）
        user = await self.create_user_and_login(referrer_code="999999")
        
        # 验证用户创建成功，但 referrer_id 为 None
        assert user["user_id"] is not None
        assert user["referrer_id"] is None
    
    @pytest.mark.asyncio
    async def test_referral_list_pagination_e2e(self, test_engine):
        """
        测试邀请列表分页的端到端流程：
        1. 用户 A 注册
        2. 邀请 10 个新用户
        3. 分页查询邀请列表（每页 3 条）
        4. 验证分页数据的正确性
        """
        # 用户 A 注册
        user_a = await self.create_user_and_login()
        
        # 邀请 10 个新用户
        invited_users = []
        for i in range(10):
            user = await self.create_user_and_login(referrer_code=user_a["referrer_code"])
            invited_users.append(user)
        
        transport = ASGITransport(app=app)
        
        # 查询第 1 页（每页 3 条）
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            page1_response = await client.get(
                "/api/v1/users/referrals?page=1&page_size=3",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        page1_data = page1_response.json()["data"]
        assert page1_data["total"] == 10
        assert page1_data["page"] == 1
        assert page1_data["page_size"] == 3
        assert len(page1_data["items"]) == 3
        
        # 查询第 2 页
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            page2_response = await client.get(
                "/api/v1/users/referrals?page=2&page_size=3",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        page2_data = page2_response.json()["data"]
        assert page2_data["total"] == 10
        assert page2_data["page"] == 2
        assert len(page2_data["items"]) == 3
        
        # 查询第 4 页（最后一页，只有 1 条）
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            page4_response = await client.get(
                "/api/v1/users/referrals?page=4&page_size=3",
                headers={"Authorization": f"Bearer {user_a['token']}"}
            )
        
        page4_data = page4_response.json()["data"]
        assert page4_data["total"] == 10
        assert page4_data["page"] == 4
        assert len(page4_data["items"]) == 1
        
        # 验证所有页面的用户 ID 不重复
        all_ids = set()
        for page_data in [page1_data, page2_data, page4_data]:
            for item in page_data["items"]:
                all_ids.add(item["id"])
        
        # 应该有 7 个不同的用户 ID（3 + 3 + 1）
        assert len(all_ids) == 7
