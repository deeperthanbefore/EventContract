"""
持仓 API 集成测试

测试前后端集成场景，确保前端传递的数据格式与后端期望一致
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, patch, MagicMock
from httpx import ASGITransport, AsyncClient
from eth_account import Account

import sys
sys.path.insert(0, '/app')

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from models.user import User
from models.user_balance import UserBalance


@pytest.mark.asyncio
class TestPositionAPIIntegration:
    """持仓 API 集成测试类"""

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
    
    async def test_create_position_with_frontend_symbol_format(
        self,
        test_engine,
        test_user_with_token,
        test_session
    ):
        """
        测试前端传递的交易对格式
        
        前端应该传递 "BTC/USDT" 格式（后端期望格式）
        而不是 "BTC/TAKER" 格式（前端显示格式）
        
        这个测试确保前后端集成正确
        """
        user_data = test_user_with_token
        user = user_data["user"]
        token = user_data["token"]
        
        # 初始化用户余额
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.00"),
            frozen_balance=Decimal("0.00")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # Mock 价格服务、滑点服务和 Celery 任务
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
            mock_price_service.get_current_price = AsyncMock(
                return_value=(Decimal("45000.50"), "REDIS_CACHE")
            )
            
            # Mock price_service.create_price_snapshot
            mock_snapshot = MagicMock()
            mock_snapshot.id = 1
            mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)
            
            # Mock 滑点服务
            mock_slippage_service = MockSlippageService.return_value
            mock_slippage_service.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage_service.calculate_slippage = Mock(return_value=Decimal("45000.50"))
            
            # Mock Celery 任务
            mock_task = MagicMock()
            mock_task.apply_async = MagicMock(return_value=MagicMock())
            MockSettlePositionTask.return_value = mock_task
            
            # 创建 HTTP 客户端
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 测试正确的格式：BTC/USDT（后端期望格式）
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/USDT",  # 正确格式
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
                
                assert response.status_code == 201
                data = response.json()
                assert data["success"] is True
                assert data["data"]["symbol"] == "BTC/USDT"  # 现在直接返回数据源格式
    
    async def test_create_position_with_wrong_frontend_format(
        self,
        test_engine,
        test_user_with_token,
        test_session
    ):
        """
        测试错误的前端格式：BTC/TAKER
        
        这个测试确保如果前端错误地传递了显示格式（BTC/TAKER），
        后端会返回明确的错误信息
        """
        user_data = test_user_with_token
        user = user_data["user"]
        token = user_data["token"]
        
        # 初始化用户余额
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.00"),
            frozen_balance=Decimal("0.00")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # Mock 价格服务为“缓存无值 + 实时价获取异常”
        with patch('services.position_service.PriceService') as MockPriceService, \
             patch('services.position_service.SlippageService') as MockSlippageService:
            mock_price_service = MockPriceService.return_value
            mock_price_service.is_redis_connected = True
            mock_price_service.connect_redis = AsyncMock()
            mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                price=Decimal("45000.50"),
                timestamp=datetime.now(timezone.utc) - timedelta(seconds=10),
            ))
            mock_price_service.cache_max_age_seconds = 2
            mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
            mock_price_service.get_current_price = AsyncMock(
                side_effect=Exception("Failed to fetch price for BTC/TAKER: Invalid symbol")
            )

            mock_slippage_service = MockSlippageService.return_value
            mock_slippage_service.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
            mock_slippage_service.calculate_slippage = Mock(return_value=Decimal("45000.50"))

            # 创建 HTTP 客户端
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 测试错误的格式：BTC/TAKER（前端显示格式）
                response = await client.post(
                    "/api/v1/positions",
                    json={
                        "symbol": "BTC/TAKER",  # 错误格式
                        "direction": "LONG",
                        "amount": "100.00",
                        "token_symbol": "TAKER",
                        "timeframe": "15m"
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )

                # 应该返回错误
                assert response.status_code == 400
                data = response.json()
                # 响应格式是 {'detail': {'success': False, 'error': {...}}}
                assert "detail" in data
                error_data = data["detail"]
                assert error_data["success"] is False
                assert "POSITION_003" in error_data["error"]["code"]  # 无效的交易对符号
    
    async def test_multiple_trading_pairs_format(
        self,
        test_engine,
        test_user_with_token,
        test_session
    ):
        """
        测试多个交易对的格式转换
        
        确保所有常见交易对都能正确处理
        """
        user_data = test_user_with_token
        user = user_data["user"]
        token = user_data["token"]
        
        # 初始化用户余额
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("10000.00"),
            frozen_balance=Decimal("0.00")
        )
        test_session.add(balance)
        await test_session.commit()
        
        # 测试多个交易对
        # 格式：(前端输入格式, 币安格式, API返回格式)
        test_pairs = [
            ("BTC/USDT", "BTCUSDT", "BTC/USDT"),  # 现在直接返回数据源格式
            ("ETH/USDT", "ETHUSDT", "ETH/USDT"),  # 现在直接返回数据源格式
            ("BNB/USDT", "BNBUSDT", "BNB/USDT"),  # 现在直接返回数据源格式
            ("SOL/USDT", "SOLUSDT", "SOL/USDT"),  # 现在直接返回数据源格式
        ]
        
        for display_format, binance_format, expected_response in test_pairs:
            with patch('services.position_service.PriceService') as MockPriceService, \
                 patch('services.position_service.SlippageService') as MockSlippageService, \
                 patch('tasks.settlement_tasks.settle_position_task') as MockSettlePositionTask:
                mock_price_service = MockPriceService.return_value
                mock_price_service.is_redis_connected = True
                mock_price_service.get_cached_price = AsyncMock(return_value=MagicMock(
                    price=Decimal("100.00"),
                    timestamp=datetime.now(timezone.utc)
                ))
                mock_price_service.cache_max_age_seconds = 2
                mock_price_service.SOURCE_REDIS_CACHE = "REDIS_CACHE"
                mock_price_service.get_current_price = AsyncMock(
                    return_value=(Decimal("100.00"), "REDIS_CACHE")
                )
                mock_price_service.connect_redis = AsyncMock()
                
                # Mock price_service.create_price_snapshot
                mock_snapshot = MagicMock()
                mock_snapshot.id = 1
                mock_price_service.create_price_snapshot = AsyncMock(return_value=mock_snapshot)
                
                # Mock 滑点服务
                mock_slippage_service = MockSlippageService.return_value
                mock_slippage_service.get_slippage_ratio = AsyncMock(return_value=Decimal("0.001"))
                mock_slippage_service.calculate_slippage = Mock(return_value=Decimal("100.00"))
                
                # Mock Celery 任务
                mock_task = MagicMock()
                mock_task.apply_async = MagicMock(return_value=MagicMock())
                MockSettlePositionTask.return_value = mock_task
                
                # 创建 HTTP 客户端
                transport = ASGITransport(app=app)
                async with AsyncClient(transport=transport, base_url="http://test") as client:
                    response = await client.post(
                        "/api/v1/positions",
                        json={
                            "symbol": display_format,
                            "direction": "LONG",
                            "amount": "10.00",
                            "token_symbol": "TAKER",
                            "timeframe": "1m"
                        },
                        headers={"Authorization": f"Bearer {token}"}
                    )
                    
                    assert response.status_code == 201, f"Failed for {display_format}"
                    data = response.json()
                    assert data["success"] is True
                    # API 返回的是表现层格式（使用 TAKER 作为报价货币）
                    assert data["data"]["symbol"] == expected_response, f"Expected {expected_response}, got {data['data']['symbol']}"
