import pytest
import pytest_asyncio
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone
from eth_account import Account

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from models.user import User
from models.user_balance import UserBalance
from models.user_insurance_wallet import UserInsuranceWallet
from models.position import Position

class TestPositionsInsurance:
    """持仓保险扣费集成测试"""

    @pytest.fixture(autouse=True)
    def reset_position_service_singleton(self):
        """重置 PositionService 单例，避免跨测试污染导致 mock 失效"""
        from services.position_service import PositionService
        PositionService._instance = None
        PositionService._initialized = False
        yield
        PositionService._instance = None
        PositionService._initialized = False

    @pytest_asyncio.fixture
    async def test_user_with_insurance(self, test_session):
        """创建测试用户、余额和保险钱包"""
        # 创建测试钱包
        account = Account.create()
        wallet_address = account.address.lower()
        
        # 创建用户
        user = User(
            wallet_address=wallet_address,
            user_level=-1,
            referrer_id=None
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.00"),
            frozen_balance=Decimal("0.00")
        )
        
        # 创建保险钱包
        wallet = UserInsuranceWallet(
            user_id=user.id,
            balance=Decimal("100.00"),
            switch=1,
            event_switch=1
        )
        test_session.add_all([balance, wallet])
        await test_session.commit()
        
        # 登录获取 Token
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
            "token": token,
            "wallet": wallet
        }

    @pytest.mark.asyncio
    async def test_create_ai_position_insurance_deduction(
        self,
        test_user_with_insurance
    ):
        """测试 AI 预测仓位自动扣除保费"""
        user_data = test_user_with_insurance
        token = user_data["token"]
        
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('services.insurance_wallet_service.InsuranceWalletService.deduct_balance', new_callable=AsyncMock) as mock_deduct:
            
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("45000.50"), "REDIS_CACHE"))
            
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)
            
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m",
                        "type": 1  # AI预测仓位
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
            
            assert response.status_code == 201
            # 默认费率 0.05, 100 * 0.05 = 5.0
            mock_deduct.assert_called_once()
            args, kwargs = mock_deduct.call_args
            assert kwargs['amount'] == Decimal("5.00")
            assert "AI" in kwargs['title']

    @pytest.mark.asyncio
    async def test_create_event_position_insurance_deduction(
        self,
        test_user_with_insurance
    ):
        """测试 事件合约仓位自动扣除保费"""
        user_data = test_user_with_insurance
        token = user_data["token"]
        
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('services.insurance_wallet_service.InsuranceWalletService.deduct_balance', new_callable=AsyncMock) as mock_deduct:
            
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("45000.50"), "REDIS_CACHE"))
            
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)
            
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m",
                        "type": 0  # 普通/事件合约仓位
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
            
            assert response.status_code == 201
            # 默认费率 0.05, 100 * 0.05 = 5.0
            mock_deduct.assert_called_once()
            args, kwargs = mock_deduct.call_args
            assert kwargs['amount'] == Decimal("5.00")
            assert "Event" in kwargs['title']

    @pytest.mark.asyncio
    async def test_create_event_position_switch_off(
        self,
        test_user_with_insurance,
        test_session
    ):
        """测试 事件合约保险开关关闭时不扣费"""
        user_data = test_user_with_insurance
        token = user_data["token"]
        user = user_data["user"]
        
        # 关闭事件开关
        from sqlalchemy import update
        await test_session.execute(
            update(UserInsuranceWallet).where(UserInsuranceWallet.user_id == user.id).values(event_switch=0)
        )
        await test_session.commit()
        
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('services.insurance_wallet_service.InsuranceWalletService.deduct_balance', new_callable=AsyncMock) as mock_deduct:
            
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("45000.50"), "REDIS_CACHE"))
            mock_price_service.create_price_snapshot = AsyncMock(return_value=MagicMock(position_id=None))

            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m",
                        "type": 0
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
            
            assert response.status_code == 201
            # 验证保险扣费未被调用
            mock_deduct.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_event_position_amount_exceeds_10_percent_no_deduction(
        self,
        test_user_with_insurance
    ):
        """测试事件合约下单金额超过下单时可用余额10%时不扣保费"""
        user_data = test_user_with_insurance
        token = user_data["token"]

        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('services.insurance_wallet_service.InsuranceWalletService.deduct_balance', new_callable=AsyncMock) as mock_deduct:

            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("45000.50"), "REDIS_CACHE"))
            mock_price_service.create_price_snapshot = AsyncMock(return_value=MagicMock(position_id=None))

            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "150.00",  # 初始可用余额1000，10%阈值=100，此处超过阈值
                        "token_symbol": "TAKER",
                        "timeframe": "15m",
                        "type": 0
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

            assert response.status_code == 201
            mock_deduct.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_positions_type_filter(
        self,
        test_user_with_insurance,
        test_session
    ):
        """测试按 type=0 筛选持仓列表"""
        user_data = test_user_with_insurance
        token = user_data["token"]
        user = user_data["user"]
        
        # 创建一个 type=0 的持仓
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            type=0,
            settlement_time=datetime.utcnow(),
            created_at=datetime.utcnow()
        )
        test_session.add(position)
        await test_session.commit()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/positions?type=0",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total"] == 1
        assert data["data"]["positions"][0]["type"] == 0
