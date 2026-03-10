"""
持仓 API 端点集成测试

测试 /api/v1/positions 下的所有端点
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from unittest.mock import AsyncMock, MagicMock, patch

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from models.user import User
from models.user_balance import UserBalance
from models.position import Position
from models.coin_info import CoinInfo


class TestPositionsAPI:
    """持仓 API 测试类"""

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
    async def test_user_with_token(self, test_session):
        """创建测试用户并获取 JWT Token"""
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
        
        # 登录获取 Token
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await nonce_login(
                client=client,
                wallet_address=wallet_address,
                private_key=account.key.hex(),
            )
        
        assert response.status_code == 200
        token = response.json()["data"]["access_token"]
        
        return {
            "user": user,
            "token": token,
            "wallet_address": wallet_address
        }
    
    @pytest_asyncio.fixture
    async def test_user_with_balance(self, test_session, test_user_with_token):
        """创建有余额的测试用户"""
        user_data = test_user_with_token
        user = user_data["user"]
        
        # 创建余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,  # 平台内部
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.00"),
            frozen_balance=Decimal("0.00")
        )
        test_session.add(balance)
        await test_session.commit()
        
        return user_data
    
    # ==================== 创建持仓测试 ====================
    
    @pytest.mark.asyncio
    async def test_create_position_success(
        self,
        test_engine,
        test_user_with_balance
    ):
        """测试创建持仓成功"""
        user_data = test_user_with_balance
        token = user_data["token"]
        
        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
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

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            # 不修改原始价格，返回原始值
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
        
        assert response.status_code == 201
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        
        # 验证持仓信息
        position = data["data"]
        assert position["symbol"] == "BTC/USDT"  # 现在直接返回数据源格式
        assert position["direction"] == "LONG"
        assert Decimal(position["amount"]) == Decimal("100.00")
        assert position["token_symbol"] == "TAKER"
        assert position["timeframe"] == "15m"
        assert position["status"] == "ACTIVE"
        assert "id" in position
        assert "open_price" in position
        assert "settlement_time" in position
        assert position["close_price"] is None
        assert position["profit_loss"] is None
    
    @pytest.mark.asyncio
    async def test_create_position_insufficient_balance(
        self,
        test_engine,
        test_user_with_balance
    ):
        """测试余额不足时创建持仓失败"""
        user_data = test_user_with_balance
        token = user_data["token"]
        
        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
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
            
            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)
            
            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            # 不修改原始价格，返回原始值
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "2000.00",  # 超过可用余额
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
        
        assert response.status_code == 400
        data = response.json()
        
        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_001"  # INSUFFICIENT_BALANCE
        assert "Insufficient available balance" in data["detail"]["error"]["message"]
    
    @pytest.mark.asyncio
    async def test_create_position_invalid_timeframe(
        self,
        test_engine,
        test_user_with_balance
    ):
        """测试无效时间周期时创建持仓失败"""
        user_data = test_user_with_balance
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/positions",
                json={
                    "symbol": "BTC/USDT",
                    "direction": "LONG",
                    "amount": "100.00",
                    "token_symbol": "TAKER",
                    "timeframe": "2m"  # 无效的时间周期
                },
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证错误（可能是 400 或 422，取决于验证器）
        assert response.status_code in [400, 422]
    
    @pytest.mark.asyncio
    async def test_create_position_unopened_timeframe(
        self,
        test_engine,
        test_user_with_balance
    ):
        """测试未开放时间周期时创建持仓失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/positions",
                json={
                    "symbol": "BTC/USDT",
                    "direction": "LONG",
                    "amount": "100.00",
                    "token_symbol": "TAKER",
                    "timeframe": "4h"
                },
                headers={"Authorization": f"Bearer {token}"}
            )

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_002"
        assert data["detail"]["error"]["message"] == "Not open yet"
    
    @pytest.mark.asyncio
    async def test_create_position_invalid_symbol(
        self,
        test_engine,
        test_user_with_balance
    ):
        """测试无效交易对时创建持仓失败"""
        user_data = test_user_with_balance
        token = user_data["token"]
        
        # 使用 patch 来 mock 单例实例的方法
        from services.position_service import PositionService
        position_service = PositionService()
        
        # 保存原始值以便恢复
        original_redis_connected = position_service.price_service._redis_connected
        original_get_current_price = position_service.price_service.get_current_price
        
        try:
            # Mock _redis_connected 和 get_current_price
            position_service.price_service._redis_connected = True
            position_service.price_service._cache_max_age_seconds = 2
            position_service.price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10)
            ))
            position_service.price_service.get_current_price = AsyncMock(
                side_effect=Exception("Symbol not found")
            )
            
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "INVALID/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
        finally:
            # 恢复原始值
            position_service.price_service._redis_connected = original_redis_connected
            position_service.price_service.get_current_price = original_get_current_price
        
        assert response.status_code == 400
        data = response.json()
        
        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_003"  # INVALID_SYMBOL
    
    @pytest.mark.asyncio
    async def test_create_position_without_auth(
        self,
        test_engine
    ):
        """测试未认证时创建持仓失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/positions",
                json={
                    "symbol": "BTC/USDT",
                    "direction": "LONG",
                    "amount": "100.00",
                    "token_symbol": "TAKER",
                    "timeframe": "15m"
                }
            )
        
        assert response.status_code == 401  # Unauthorized (no credentials)

    # ==================== 市场交易时间限制测试 ====================

    @pytest.mark.asyncio
    async def test_create_position_forex_market_closed(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试外汇市场在非交易时间内创建仓位失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建外汇市场的coin_info (EUR/USDT)
        coin_info = CoinInfo(
            name="Euro",
            symbol="EUR/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=1,  # 外汇市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 21:00（非交易时间）
        freezer.move_to(datetime(2025, 1, 15, 21, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("1.08"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("1.08"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("1.08"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "EUR/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 400
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_007"  # MARKET_NOT_OPEN
        assert "Current market is not open" in data["detail"]["error"]["message"]
        # 详细错误信息在details字段中
        assert "外汇" in data["detail"]["error"]["details"]["error"]
        assert "UTC时间0点到20点之间开放" in data["detail"]["error"]["details"]["error"]

    @pytest.mark.asyncio
    async def test_create_position_forex_market_open(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试外汇市场在交易时间内可以创建仓位"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建外汇市场的coin_info (EUR/USDT)
        coin_info = CoinInfo(
            name="Euro",
            symbol="EUR/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=1,  # 外汇市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 10:00（交易时间内）
        freezer.move_to(datetime(2025, 1, 15, 10, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("1.08"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("1.08"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("1.08"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "EUR/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 201
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "EUR/USDT"

    @pytest.mark.asyncio
    async def test_create_position_commodity_market_closed(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试大宗商品市场在非交易时间内创建仓位失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建大宗商品市场的coin_info (XAUUSD)
        coin_info = CoinInfo(
            name="Gold",
            symbol="XAUUSD",  # CoinInfo.symbol 是完整的市场符号
            type=2,  # 大宗商品市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 22:00（非交易时间）
        freezer.move_to(datetime(2025, 1, 15, 22, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("2000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("2000.50"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("2000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "XAUUSD",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 400
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_007"  # MARKET_NOT_OPEN
        assert "Current market is not open" in data["detail"]["error"]["message"]
        # 详细错误信息在details字段中
        assert "大宗商品" in data["detail"]["error"]["details"]["error"]
        assert "UTC时间0点到20点之间开放" in data["detail"]["error"]["details"]["error"]

    @pytest.mark.asyncio
    async def test_create_position_crypto_market_no_time_restriction(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试加密货币市场不受交易时间限制"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建加密货币市场的coin_info (BTC/USDT)
        coin_info = CoinInfo(
            name="Bitcoin",
            symbol="BTC/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=0,  # 加密货币市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 23:00（非交易时间，但加密货币不受限制）
        freezer.move_to(datetime(2025, 1, 15, 23, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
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

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 201
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "BTC/USDT"
    
    # ==================== 获取持仓列表测试 ====================
    
    @pytest.mark.asyncio
    async def test_get_positions_empty_list(
        self,
        test_engine,
        test_user_with_token
    ):
        """测试获取空持仓列表"""
        user_data = test_user_with_token
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/positions",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["positions"] == []
        assert data["data"]["total"] == 0
        assert data["data"]["page"] == 1
        assert data["data"]["limit"] == 20
    
    @pytest.mark.asyncio
    async def test_get_positions_with_data(
        self,
        test_engine,
        test_session,
        test_user_with_balance
    ):
        """测试获取持仓列表（有数据）"""
        user_data = test_user_with_balance
        user = user_data["user"]
        token = user_data["token"]
        
        # 创建测试持仓
        position1 = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            settlement_time=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc)
        )
        position2 = Position(
            user_id=user.id,
            symbol="ETHUSDT",
            direction="SHORT",
            open_price=Decimal("3000.00"),
            close_price=Decimal("2950.00"),
            amount=Decimal("50.00"),
            token_symbol="TAKER",
            timeframe="1h",
            status="SETTLED",
            settlement_time=datetime.now(timezone.utc),
            settled_at=datetime.now(timezone.utc),
            profit_loss=Decimal("40.00"),
            settlement_trigger="CELERY_TASK",
            created_at=datetime.now(timezone.utc)
        )
        test_session.add_all([position1, position2])
        await test_session.commit()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/positions",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert len(data["data"]["positions"]) == 2
        assert data["data"]["total"] == 2
        assert data["data"]["page"] == 1
        assert data["data"]["limit"] == 20
        
        # 验证持仓信息
        positions = data["data"]["positions"]
        assert any(p["symbol"] == "BTCUSDT" for p in positions)  # 现在直接返回数据源格式
        assert any(p["symbol"] == "ETHUSDT" for p in positions)  # 现在直接返回数据源格式

    @pytest.mark.asyncio
    async def test_get_positions_with_pagination(
        self,
        test_engine,
        test_session,
        test_user_with_balance
    ):
        """测试持仓列表分页参数生效并返回总数"""
        user_data = test_user_with_balance
        user = user_data["user"]
        token = user_data["token"]

        base_time = datetime.now(timezone.utc)
        positions = [
            Position(
                user_id=user.id,
                symbol="BTCUSDT",
                direction="LONG",
                open_price=Decimal("45000.00"),
                amount=Decimal("100.00"),
                token_symbol="TAKER",
                timeframe="15m",
                status="ACTIVE",
                settlement_time=base_time + timedelta(minutes=15),
                created_at=base_time
            ),
            Position(
                user_id=user.id,
                symbol="ETHUSDT",
                direction="LONG",
                open_price=Decimal("3000.00"),
                amount=Decimal("100.00"),
                token_symbol="TAKER",
                timeframe="15m",
                status="ACTIVE",
                settlement_time=base_time + timedelta(minutes=30),
                created_at=base_time + timedelta(seconds=1)
            ),
            Position(
                user_id=user.id,
                symbol="SOLUSDT",
                direction="LONG",
                open_price=Decimal("150.00"),
                amount=Decimal("100.00"),
                token_symbol="TAKER",
                timeframe="15m",
                status="ACTIVE",
                settlement_time=base_time + timedelta(minutes=45),
                created_at=base_time + timedelta(seconds=2)
            ),
        ]
        test_session.add_all(positions)
        await test_session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/positions?page=2&limit=1",
                headers={"Authorization": f"Bearer {token}"}
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total"] == 3
        assert data["data"]["page"] == 2
        assert data["data"]["limit"] == 1
        assert len(data["data"]["positions"]) == 1
        assert data["data"]["positions"][0]["symbol"] == "ETHUSDT"
    
    @pytest.mark.asyncio
    async def test_get_positions_with_status_filter(
        self,
        test_engine,
        test_session,
        test_user_with_balance
    ):
        """测试按状态筛选持仓列表"""
        user_data = test_user_with_balance
        user = user_data["user"]
        token = user_data["token"]
        
        # 创建不同状态的测试持仓
        position1 = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            settlement_time=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc)
        )
        position2 = Position(
            user_id=user.id,
            symbol="ETHUSDT",
            direction="SHORT",
            open_price=Decimal("3000.00"),
            close_price=Decimal("2950.00"),
            amount=Decimal("50.00"),
            token_symbol="TAKER",
            timeframe="1h",
            status="SETTLED",
            settlement_time=datetime.now(timezone.utc),
            settled_at=datetime.now(timezone.utc),
            profit_loss=Decimal("40.00"),
            created_at=datetime.now(timezone.utc)
        )
        test_session.add_all([position1, position2])
        await test_session.commit()
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 筛选活跃持仓
            response_active = await client.get(
                "/api/v1/positions?status=ACTIVE",
                headers={"Authorization": f"Bearer {token}"}
            )
            
            # 筛选已结算持仓
            response_settled = await client.get(
                "/api/v1/positions?status=SETTLED",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证活跃持仓
        assert response_active.status_code == 200
        data_active = response_active.json()
        assert data_active["data"]["total"] == 1
        assert data_active["data"]["positions"][0]["status"] == "ACTIVE"
        
        # 验证已结算持仓
        assert response_settled.status_code == 200
        data_settled = response_settled.json()
        assert data_settled["data"]["total"] == 1
        assert data_settled["data"]["positions"][0]["status"] == "SETTLED"
    
    @pytest.mark.asyncio
    async def test_get_positions_without_auth(
        self,
        test_engine
    ):
        """测试未认证时获取持仓列表失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/positions")
        
        assert response.status_code == 401  # Unauthorized (no credentials)

    # ==================== 市场交易时间限制测试 ====================

    @pytest.mark.asyncio
    async def test_create_position_forex_market_closed(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试外汇市场在非交易时间内创建仓位失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建外汇市场的coin_info (EUR/USDT)
        coin_info = CoinInfo(
            name="Euro",
            symbol="EUR/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=1,  # 外汇市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 21:00（非交易时间）
        freezer.move_to(datetime(2025, 1, 15, 21, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("1.08"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("1.08"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("1.08"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "EUR/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 400
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_007"  # MARKET_NOT_OPEN
        assert "Current market is not open" in data["detail"]["error"]["message"]
        # 详细错误信息在details字段中
        assert "外汇" in data["detail"]["error"]["details"]["error"]
        assert "UTC时间0点到20点之间开放" in data["detail"]["error"]["details"]["error"]

    @pytest.mark.asyncio
    async def test_create_position_forex_market_open(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试外汇市场在交易时间内可以创建仓位"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建外汇市场的coin_info (EUR/USDT)
        coin_info = CoinInfo(
            name="Euro",
            symbol="EUR/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=1,  # 外汇市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 10:00（交易时间内）
        freezer.move_to(datetime(2025, 1, 15, 10, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("1.08"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("1.08"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("1.08"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "EUR/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 201
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "EUR/USDT"

    @pytest.mark.asyncio
    async def test_create_position_commodity_market_closed(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试大宗商品市场在非交易时间内创建仓位失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建大宗商品市场的coin_info (XAUUSD)
        coin_info = CoinInfo(
            name="Gold",
            symbol="XAUUSD",  # CoinInfo.symbol 是完整的市场符号
            type=2,  # 大宗商品市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 22:00（非交易时间）
        freezer.move_to(datetime(2025, 1, 15, 22, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("2000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("2000.50"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("2000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "XAUUSD",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 400
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_007"  # MARKET_NOT_OPEN
        assert "Current market is not open" in data["detail"]["error"]["message"]
        # 详细错误信息在details字段中
        assert "大宗商品" in data["detail"]["error"]["details"]["error"]
        assert "UTC时间0点到20点之间开放" in data["detail"]["error"]["details"]["error"]

    @pytest.mark.asyncio
    async def test_create_position_crypto_market_no_time_restriction(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试加密货币市场不受交易时间限制"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建加密货币市场的coin_info (BTC/USDT)
        coin_info = CoinInfo(
            name="Bitcoin",
            symbol="BTC/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=0,  # 加密货币市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 23:00（非交易时间，但加密货币不受限制）
        freezer.move_to(datetime(2025, 1, 15, 23, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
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

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 201
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "BTC/USDT"
    
    # ==================== 获取持仓详情测试 ====================
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_success(
        self,
        test_engine,
        test_session,
        test_user_with_balance
    ):
        """测试获取持仓详情成功"""
        user_data = test_user_with_balance
        user = user_data["user"]
        token = user_data["token"]
        
        # 创建测试持仓
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("45500.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            settlement_time=datetime.now(timezone.utc),
            settled_at=datetime.now(timezone.utc),
            profit_loss=Decimal("80.00"),
            settlement_trigger="CELERY_TASK",
            created_at=datetime.now(timezone.utc)
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        
        # 验证持仓详情
        position_data = data["data"]
        assert position_data["id"] == position.id
        assert position_data["symbol"] == "BTCUSDT"  # 现在直接返回数据源格式
        assert position_data["direction"] == "LONG"
        assert position_data["open_price"] == "45000.00000000"
        assert position_data["close_price"] == "45500.00000000"
        assert position_data["amount"] == "100.00000000"
        assert position_data["token_symbol"] == "TAKER"
        assert position_data["timeframe"] == "15m"
        assert position_data["status"] == "SETTLED"
        assert position_data["profit_loss"] == "80.00000000"
        assert position_data["settlement_trigger"] == "CELERY_TASK"
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_not_found(
        self,
        test_engine,
        test_user_with_token
    ):
        """测试获取不存在的持仓详情失败"""
        user_data = test_user_with_token
        token = user_data["token"]
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/positions/99999",  # 不存在的 ID
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 404
        data = response.json()
        
        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_005"  # POSITION_NOT_FOUND
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_access_denied(
        self,
        test_engine,
        test_session,
        test_user_with_balance
    ):
        """测试访问其他用户的持仓失败"""
        user_data = test_user_with_balance
        token = user_data["token"]
        
        # 创建另一个用户的持仓
        other_account = Account.create()
        other_user = User(
            wallet_address=other_account.address.lower(),
            user_level=-1,
            referrer_id=None
        )
        test_session.add(other_user)
        await test_session.commit()
        await test_session.refresh(other_user)
        
        position = Position(
            user_id=other_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            settlement_time=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc)
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        assert response.status_code == 404
        data = response.json()
        
        # 验证错误响应（不存在或无权访问）
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_005"  # POSITION_NOT_FOUND
    
    @pytest.mark.asyncio
    async def test_get_position_by_id_without_auth(
        self,
        test_engine
    ):
        """测试未认证时获取持仓详情失败"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/positions/1")
        
        assert response.status_code == 401  # Unauthorized (no credentials)

    # ==================== 市场交易时间限制测试 ====================

    @pytest.mark.asyncio
    async def test_create_position_forex_market_closed(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试外汇市场在非交易时间内创建仓位失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建外汇市场的coin_info (EUR/USDT)
        coin_info = CoinInfo(
            name="Euro",
            symbol="EUR/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=1,  # 外汇市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 21:00（非交易时间）
        freezer.move_to(datetime(2025, 1, 15, 21, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("1.08"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("1.08"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("1.08"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "EUR/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 400
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_007"  # MARKET_NOT_OPEN
        assert "Current market is not open" in data["detail"]["error"]["message"]
        # 详细错误信息在details字段中
        assert "外汇" in data["detail"]["error"]["details"]["error"]
        assert "UTC时间0点到20点之间开放" in data["detail"]["error"]["details"]["error"]

    @pytest.mark.asyncio
    async def test_create_position_forex_market_open(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试外汇市场在交易时间内可以创建仓位"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建外汇市场的coin_info (EUR/USDT)
        coin_info = CoinInfo(
            name="Euro",
            symbol="EUR/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=1,  # 外汇市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 10:00（交易时间内）
        freezer.move_to(datetime(2025, 1, 15, 10, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("1.08"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("1.08"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("1.08"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "EUR/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 201
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "EUR/USDT"

    @pytest.mark.asyncio
    async def test_create_position_commodity_market_closed(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试大宗商品市场在非交易时间内创建仓位失败"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建大宗商品市场的coin_info (XAUUSD)
        coin_info = CoinInfo(
            name="Gold",
            symbol="XAUUSD",  # CoinInfo.symbol 是完整的市场符号
            type=2,  # 大宗商品市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 22:00（非交易时间）
        freezer.move_to(datetime(2025, 1, 15, 22, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("2000.50"),
                timestamp=datetime.now(timezone.utc)
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(return_value=(Decimal("2000.50"), "REDIS_CACHE"))

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("2000.50"))

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "XAUUSD",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 400
        data = response.json()

        # 验证错误响应
        assert "detail" in data
        assert data["detail"]["success"] is False
        assert data["detail"]["error"]["code"] == "POSITION_007"  # MARKET_NOT_OPEN
        assert "Current market is not open" in data["detail"]["error"]["message"]
        # 详细错误信息在details字段中
        assert "大宗商品" in data["detail"]["error"]["details"]["error"]
        assert "UTC时间0点到20点之间开放" in data["detail"]["error"]["details"]["error"]

    @pytest.mark.asyncio
    async def test_create_position_crypto_market_no_time_restriction(
        self,
        test_engine,
        test_session,
        test_user_with_balance,
        freezer
    ):
        """测试加密货币市场不受交易时间限制"""
        user_data = test_user_with_balance
        token = user_data["token"]

        # 创建加密货币市场的coin_info (BTC/USDT)
        coin_info = CoinInfo(
            name="Bitcoin",
            symbol="BTC/USDT",  # CoinInfo.symbol 是完整的市场符号
            type=0,  # 加密货币市场
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()

        # 冻结时间到UTC 23:00（非交易时间，但加密货币不受限制）
        freezer.move_to(datetime(2025, 1, 15, 23, 0, 0, tzinfo=timezone.utc))

        # Mock 价格服务
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService, \
             patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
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

            # Mock create_price_snapshot 返回一个简单的对象
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_snapshot.position_id = None
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)

            # Mock 滑点服务
            mock_slippage = MockSlippageService.return_value
            mock_slippage.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage.calculate_slippage = MagicMock(return_value=Decimal("45000.50"))

            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

        assert response.status_code == 201
        data = response.json()

        # 验证响应结构
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["symbol"] == "BTC/USDT"
