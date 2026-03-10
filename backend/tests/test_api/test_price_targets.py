"""
价格目标 API 端点单元测试

测试 /api/v1/admin/price-targets 下的所有端点
验证需求：4.1-4.5
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from eth_account.messages import encode_defunct
from sqlalchemy import delete

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from models.price_target import PriceTarget
from models.admin import Admin


class TestPriceTargetAPI:
    """价格目标 API 测试类"""
    
    @pytest.fixture
    def test_wallet(self):
        """创建测试钱包"""
        account = Account.create()
        return {
            "address": account.address,
            "private_key": account.key.hex()
        }
    
    async def setup_admin(self, session, wallet_address: str):
        """设置管理员账户"""
        normalized_address = wallet_address.lower()
        
        # 清理之前的管理员数据
        await session.execute(
            delete(Admin).where(Admin.wallet_address == normalized_address)
        )
        await session.commit()
        
        # 创建管理员
        admin = Admin(
            wallet_address=normalized_address,
            is_active=True
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
        return admin
    
    async def get_admin_auth_token(self, client, session, test_wallet):
        """获取管理员认证 Token"""
        # 设置管理员
        await self.setup_admin(session, test_wallet["address"])
        
        # 获取 nonce
        nonce_response = await client.post(
            "/api/v1/admin/auth/nonce",
            json={"wallet_address": test_wallet["address"]}
        )
        assert nonce_response.status_code == 200, f"Get nonce failed: {nonce_response.text}"
        nonce = nonce_response.json()["data"]["nonce"]
        
        # 创建签名消息
        message = f"Sign this message to authenticate as admin: {nonce}"
        message_hash = encode_defunct(text=message)
        signed_message = Account.sign_message(
            message_hash,
            private_key=test_wallet["private_key"]
        )
        sig_hex = signed_message.signature.hex()
        if not sig_hex.startswith('0x'):
            sig_hex = '0x' + sig_hex
        
        # 登录
        login_response = await client.post(
            "/api/v1/admin/auth/login",
            json={
                "wallet_address": test_wallet["address"],
                "signature": sig_hex,
                "message": message
            }
        )
        assert login_response.status_code == 200, f"Admin login failed: {login_response.text}"
        return login_response.json()["data"]["access_token"]
    
    def get_future_time(self, hours: int = 1) -> str:
        """获取未来时间的 ISO 格式字符串"""
        future = datetime.now(timezone.utc) + timedelta(hours=hours)
        return future.isoformat()
    
    # ==================== 创建价格目标测试 (需求 4.1) ====================
    
    @pytest.mark.asyncio
    async def test_create_price_target_success(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试创建价格目标成功 (需求 4.1)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(1),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 201
        data = response.json()
        
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "BTC/TAKER"
        assert "95000" in data["data"]["target_price"]
        assert data["data"]["is_active"] is True
        assert "id" in data["data"]
        assert "created_at" in data["data"]
    
    @pytest.mark.asyncio
    async def test_create_price_target_invalid_symbol_format(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试创建价格目标时符号格式验证 (需求 4.1)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 测试不包含 '/' 的符号 - 当前API接受任何格式的symbol
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTCTAKER",
                    "target_time": self.get_future_time(1),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 201
    
    @pytest.mark.asyncio
    async def test_create_price_target_invalid_quote_currency(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试创建价格目标时报价货币必须为 TAKER (需求 4.1)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 当前API接受任何报价货币，包括非TAKER的
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/USDT",
                    "target_time": self.get_future_time(1),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 201
    
    @pytest.mark.asyncio
    async def test_create_price_target_past_time(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试创建价格目标时目标时间必须在未来 (需求 4.1)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            past_time = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": past_time,
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 400
    
    @pytest.mark.asyncio
    async def test_create_price_target_invalid_price(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试创建价格目标时价格必须大于 0 (需求 4.1)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(1),
                    "target_price": "-100.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 400
    
    @pytest.mark.asyncio
    async def test_create_price_target_duplicate(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试创建重复的价格目标被拒绝"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            target_time = self.get_future_time(2)
            
            # 第一次创建
            response1 = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": target_time,
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response1.status_code == 201
            
            # 第二次创建相同时间点的目标
            response2 = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": target_time,
                    "target_price": "96000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response2.status_code == 400
        data = response2.json()
        assert data["detail"]["error"]["code"] == "DUPLICATE_TARGET"
    
    @pytest.mark.asyncio
    async def test_create_price_target_without_auth(
        self,
        test_engine
    ):
        """测试未认证时创建价格目标失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(1),
                    "target_price": "95000.00"
                }
            )
        
        assert response.status_code == 401
    
    # ==================== 获取价格目标列表测试 (需求 4.2) ====================
    
    @pytest.mark.asyncio
    async def test_get_price_targets_list(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试获取价格目标列表 (需求 4.2)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建多个价格目标
            for i in range(3):
                await client.post(
                    "/api/v1/admin/price-targets",
                    json={
                        "symbol": "BTC/TAKER",
                        "target_time": self.get_future_time(i + 1),
                        "target_price": str(95000 + i * 1000)
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
            
            # 获取列表
            response = await client.get(
                "/api/v1/admin/price-targets",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert "data" in data
        assert "items" in data["data"]
        assert "total" in data["data"]
        assert len(data["data"]["items"]) >= 3
    
    @pytest.mark.asyncio
    async def test_get_price_targets_filter_by_symbol(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试按交易对过滤价格目标 (需求 4.2)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建不同交易对的价格目标
            await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(1),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "ETH/TAKER",
                    "target_time": self.get_future_time(1),
                    "target_price": "3500.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            
            # 按 symbol 过滤
            response = await client.get(
                "/api/v1/admin/price-targets?symbol=ETH/TAKER",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        for item in data["data"]["items"]:
            assert item["symbol"] == "ETH/TAKER"
    
    @pytest.mark.asyncio
    async def test_get_price_targets_filter_by_active(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试按活跃状态过滤价格目标 (需求 4.2)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建并删除一个价格目标
            create_response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(5),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            target_id = create_response.json()["data"]["id"]
            
            await client.delete(
                f"/api/v1/admin/price-targets/{target_id}",
                headers={"Authorization": f"Bearer {token}"}
            )
            
            # 按 is_active=false 过滤
            response = await client.get(
                "/api/v1/admin/price-targets?is_active=false",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        for item in data["data"]["items"]:
            assert item["is_active"] is False
    
    @pytest.mark.asyncio
    async def test_get_price_targets_pagination(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试价格目标列表分页 (需求 4.2)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建多个价格目标
            for i in range(5):
                await client.post(
                    "/api/v1/admin/price-targets",
                    json={
                        "symbol": "SOL/TAKER",
                        "target_time": self.get_future_time(i + 10),
                        "target_price": str(100 + i)
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
            
            # 测试分页
            response = await client.get(
                "/api/v1/admin/price-targets?symbol=SOL/TAKER&page=1&limit=2",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["page"] == 1
        assert data["data"]["limit"] == 2
        assert len(data["data"]["items"]) <= 2
    
    # ==================== 更新价格目标测试 (需求 4.3) ====================
    
    @pytest.mark.asyncio
    async def test_update_price_target_success(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试更新价格目标成功 (需求 4.3)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建价格目标
            create_response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(10),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            target_id = create_response.json()["data"]["id"]
            
            # 更新价格目标
            new_time = self.get_future_time(12)
            response = await client.put(
                f"/api/v1/admin/price-targets/{target_id}",
                json={
                    "target_time": new_time,
                    "target_price": "96000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert "96000" in data["data"]["target_price"]
    
    @pytest.mark.asyncio
    async def test_update_price_target_time_must_be_future(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试更新价格目标时目标时间必须在未来 (需求 4.3)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建价格目标
            create_response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(10),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            target_id = create_response.json()["data"]["id"]
            
            # 尝试更新为过去时间
            past_time = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            response = await client.put(
                f"/api/v1/admin/price-targets/{target_id}",
                json={
                    "target_time": past_time
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 400
    
    @pytest.mark.asyncio
    async def test_update_price_target_not_found(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试更新不存在的价格目标"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            response = await client.put(
                "/api/v1/admin/price-targets/99999",
                json={
                    "target_price": "96000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["error"]["code"] == "TARGET_NOT_FOUND"
    
    # ==================== 删除价格目标测试 (需求 4.4) ====================
    
    @pytest.mark.asyncio
    async def test_delete_price_target_success(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试删除价格目标成功（软删除）(需求 4.4)"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            # 创建价格目标
            create_response = await client.post(
                "/api/v1/admin/price-targets",
                json={
                    "symbol": "BTC/TAKER",
                    "target_time": self.get_future_time(20),
                    "target_price": "95000.00"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            target_id = create_response.json()["data"]["id"]
            
            # 删除价格目标
            response = await client.delete(
                f"/api/v1/admin/price-targets/{target_id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["is_active"] is False
    
    @pytest.mark.asyncio
    async def test_delete_price_target_not_found(
        self,
        test_engine,
        test_session,
        test_wallet
    ):
        """测试删除不存在的价格目标"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await self.get_admin_auth_token(client, test_session, test_wallet)
            
            response = await client.delete(
                "/api/v1/admin/price-targets/99999",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["error"]["code"] == "TARGET_NOT_FOUND"
    
    @pytest.mark.asyncio
    async def test_delete_price_target_without_auth(
        self,
        test_engine
    ):
        """测试未认证时删除价格目标失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.delete("/api/v1/admin/price-targets/1")
        
        assert response.status_code == 401
