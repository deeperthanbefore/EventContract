"""
用户 API 端点集成测试

测试 /api/v1/users 下的所有端点
"""
import pytest
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from sqlalchemy import select, func

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from config import settings
from models.external_user import ExternalUser
from models.user import User
from models.team_path import TeamPath


class TestUsersAPI:
    """用户 API 测试类"""
    
    async def create_test_user_with_token(self):
        """辅助方法：创建测试用户并返回 Token"""
        account = Account.create()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await nonce_login(
                client=client,
                wallet_address=account.address,
                private_key=account.key.hex(),
            )
        
        # 验证登录成功
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()["data"]
        return {
            "token": data["access_token"],
            "user_id": data["user"]["id"],
            "wallet_address": account.address,
            "referrer_code": data["user"]["referrer_code"]
        }
    
    @pytest.mark.asyncio
    async def test_get_referral_link_success(
        self,
        test_engine
    ):
        """测试生成邀请链接成功"""
        # 创建用户并获取 Token
        user_data = await self.create_test_user_with_token()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/referral-link",
                headers={"Authorization": f"Bearer {user_data['token']}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        
        # 验证邀请链接响应
        referral_data = data["data"]
        assert "referral_code" in referral_data
        assert "user_id" in referral_data
        assert referral_data["user_id"] == user_data["user_id"]
        # referral_code 是 6 位大写字母+数字的字符串
        assert isinstance(referral_data["referral_code"], str)
        assert len(referral_data["referral_code"]) == 6

    @pytest.mark.asyncio
    async def test_get_referral_link_without_auth(
        self,
        test_engine
    ):
        """测试未提供 Token 时获取邀请链接失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/users/referral-link")
        
        assert response.status_code == 401  # Unauthorized (no credentials)
    
    @pytest.mark.asyncio
    async def test_get_referral_link_invalid_token(
        self,
        test_engine
    ):
        """测试使用无效 Token 获取邀请链接失败"""
        invalid_token = "invalid.token.here"
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/referral-link",
                headers={"Authorization": f"Bearer {invalid_token}"}
            )
        
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_get_referrals_empty_list(
        self,
        test_engine
    ):
        """测试获取空的邀请列表"""
        # 创建用户并获取 Token
        user_data = await self.create_test_user_with_token()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {user_data['token']}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        
        # 验证邀请列表为空
        referrals_data = data["data"]
        assert referrals_data["total"] == 0
        assert referrals_data["page"] == 1
        assert referrals_data["page_size"] == 20
        assert len(referrals_data["items"]) == 0
    
    @pytest.mark.asyncio
    async def test_get_referrals_with_data(
        self,
        test_engine
    ):
        """测试获取有数据的邀请列表"""
        # 创建邀请人
        referrer_data = await self.create_test_user_with_token()
        
        # 创建 3 个被邀请用户
        for _ in range(3):
            account = Account.create()
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await nonce_login(
                    client=client,
                    wallet_address=account.address,
                    private_key=account.key.hex(),
                    referrer_code=referrer_data["referrer_code"],
                )
        
        # 获取邀请列表
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {referrer_data['token']}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        referrals_data = data["data"]
        assert referrals_data["total"] == 3
        assert len(referrals_data["items"]) == 3
        
        # 验证每个被邀请用户的信息
        for item in referrals_data["items"]:
            assert "id" in item
            assert "wallet_address" in item
            assert "user_level" in item
            assert "created_at" in item
            assert item["user_level"] == 0
    
    @pytest.mark.asyncio
    async def test_get_referrals_pagination(
        self,
        test_engine
    ):
        """测试邀请列表分页功能"""
        # 创建邀请人
        referrer_data = await self.create_test_user_with_token()
        
        # 创建 5 个被邀请用户
        for _ in range(5):
            account = Account.create()
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await nonce_login(
                    client=client,
                    wallet_address=account.address,
                    private_key=account.key.hex(),
                    referrer_code=referrer_data["referrer_code"],
                )
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 获取第一页（每页 2 条）
            response_page1 = await client.get(
                "/api/v1/users/referrals?page=1&page_size=2",
                headers={"Authorization": f"Bearer {referrer_data['token']}"}
            )
            
            # 获取第二页
            response_page2 = await client.get(
                "/api/v1/users/referrals?page=2&page_size=2",
                headers={"Authorization": f"Bearer {referrer_data['token']}"}
            )
            
            # 获取第三页
            response_page3 = await client.get(
                "/api/v1/users/referrals?page=3&page_size=2",
                headers={"Authorization": f"Bearer {referrer_data['token']}"}
            )
        
        # 验证第一页
        data1 = response_page1.json()["data"]
        assert data1["total"] == 5
        assert data1["page"] == 1
        assert data1["page_size"] == 2
        assert len(data1["items"]) == 2
        
        # 验证第二页
        data2 = response_page2.json()["data"]
        assert data2["total"] == 5
        assert data2["page"] == 2
        assert len(data2["items"]) == 2
        
        # 验证第三页
        data3 = response_page3.json()["data"]
        assert data3["total"] == 5
        assert data3["page"] == 3
        assert len(data3["items"]) == 1
    
    @pytest.mark.asyncio
    async def test_get_referrals_without_auth(
        self,
        test_engine
    ):
        """测试未提供 Token 时获取邀请列表失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/users/referrals")
        
        assert response.status_code == 401  # Unauthorized (no credentials)
    
    @pytest.mark.asyncio
    async def test_get_referrals_invalid_token(
        self,
        test_engine
    ):
        """测试使用无效 Token 获取邀请列表失败"""
        invalid_token = "invalid.token.here"
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/referrals",
                headers={"Authorization": f"Bearer {invalid_token}"}
            )
        
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_get_user_assets_success(
        self,
        test_engine
    ):
        """测试获取用户资产列表成功"""
        # 创建用户并获取 Token
        user_data = await self.create_test_user_with_token()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/assets",
                headers={"Authorization": f"Bearer {user_data['token']}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        
        # 验证资产列表响应
        assets_data = data["data"]
        assert "total_balance_usdt" in assets_data
        assert "assets" in assets_data
        assert isinstance(assets_data["assets"], list)
        
        # 验证至少有一些热门币种（即使用户余额为 0）
        assert len(assets_data["assets"]) > 0
        
        # 验证每个资产的结构
        for asset in assets_data["assets"]:
            assert "chain_id" in asset
            assert "token_symbol" in asset
            assert "balance" in asset
            assert "frozen_balance" in asset
            assert "available_balance" in asset
            assert "balance_usdt" in asset
            assert "icon" in asset
            assert "current_price" in asset
            assert "price_change_24h" in asset
    
    @pytest.mark.asyncio
    async def test_get_user_assets_without_auth(
        self,
        test_engine
    ):
        """测试未提供 Token 时获取资产列表失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/users/assets")
        
        assert response.status_code == 401  # Unauthorized (no credentials)
    
    @pytest.mark.asyncio
    async def test_get_user_assets_invalid_token(
        self,
        test_engine
    ):
        """测试使用无效 Token 获取资产列表失败"""
        invalid_token = "invalid.token.here"
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/assets",
                headers={"Authorization": f"Bearer {invalid_token}"}
            )
        
        assert response.status_code == 401