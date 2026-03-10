import pytest
import pytest_asyncio
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from datetime import datetime, timezone
from eth_account import Account

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from models.user import User
from models.user_insurance_wallet import UserInsuranceWallet

class TestInsuranceWalletAPI:
    """保险钱包 API 测试"""

    @pytest_asyncio.fixture
    async def test_user_with_token(self, test_session):
        """创建测试用户并获取登录 Token"""
        account = Account.create()
        wallet_address = account.address.lower()
        
        user = User(
            wallet_address=wallet_address,
            user_level=1
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 登录
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await nonce_login(
                client=client,
                wallet_address=wallet_address,
                private_key=account.key.hex(),
            )
        assert response.status_code == 200, f"Login failed: {response.text}"
        token = response.json()["data"]["access_token"]
        
        return {
            "user": user,
            "token": token
        }

    @pytest.mark.asyncio
    async def test_get_insurance_wallet_info(self, test_user_with_token, test_session):
        """测试获取保险钱包信息"""
        user_data = test_user_with_token
        token = user_data["token"]
        user = user_data["user"]
        
        # 先确保有一个钱包记录
        wallet = UserInsuranceWallet(
            user_id=user.id,
            balance=Decimal("50.00"),
            switch=1,
            event_switch=0
        )
        test_session.add(wallet)
        await test_session.commit()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/insurance-wallet",
                headers={"Authorization": f"Bearer {token}"}
            )
            
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["balance"] == "50.00"
        assert data["switch"] is True
        assert data["event_switch"] is False

    @pytest.mark.asyncio
    async def test_switch_ai_insurance(self, test_user_with_token, test_session):
        """测试切换 AI 预测保险开关（兼容旧版本）"""
        user_data = test_user_with_token
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 开启
            response = await client.post(
                "/api/v1/insurance-wallet/switch?switch=true",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            assert response.json()["data"]["switch"] is True
            
            # 关闭
            response = await client.post(
                "/api/v1/insurance-wallet/switch?switch=false",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            assert response.json()["data"]["switch"] is False

    @pytest.mark.asyncio
    async def test_switch_event_insurance(self, test_user_with_token, test_session):
        """测试切换事件合约保险开关"""
        user_data = test_user_with_token
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 开启 event_switch
            response = await client.post(
                "/api/v1/insurance-wallet/switch?event_switch=true",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            assert response.json()["data"]["event_switch"] is True
            
            # 关闭 event_switch
            response = await client.post(
                "/api/v1/insurance-wallet/switch?event_switch=false",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            assert response.json()["data"]["event_switch"] is False

    @pytest.mark.asyncio
    async def test_switch_both_insurance(self, test_user_with_token, test_session):
        """测试同时切换两个开关"""
        user_data = test_user_with_token
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/insurance-wallet/switch?switch=true&event_switch=true",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            data = response.json()["data"]
            assert data["switch"] is True
            assert data["event_switch"] is True
            
            response = await client.post(
                "/api/v1/insurance-wallet/switch?switch=false&event_switch=false",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            data = response.json()["data"]
            assert data["switch"] is False
            assert data["event_switch"] is False
