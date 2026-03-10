"""
Position 接口精度校准集成测试

测试 Position 接口返回的价格数据是否根据 coin_info 表的 decimal_precision 字段进行了精度校准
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

from sqlalchemy import text

from tests.test_app import test_app as app
from tests.utils.auth_helper import nonce_login
from models.user import User
from models.user_balance import UserBalance
from models.coin_info import CoinInfo
from models.position import Position


@pytest.mark.asyncio
class TestPositionPrecisionCalibration:
    """Position 接口精度校准测试类"""
    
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
    async def test_position(self, test_session, test_user_with_token):
        """创建测试持仓"""
        user_data = test_user_with_token
        user = user_data["user"]
        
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
        
        # 创建测试持仓
        position = Position(
            user_id=user.id,
            symbol="BTC/USDT",
            direction="LONG",
            open_price=Decimal("45678.12345678"),  # 原始价格，8位小数
            close_price=Decimal("46789.23456789"),  # 原始价格，8位小数
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            type=0,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=30),
            settlement_time=datetime.now(timezone.utc) - timedelta(minutes=15),
            settled_at=datetime.now(timezone.utc),
            profit_loss=Decimal("123.456789"),
            settlement_trigger="CELERY_TASK",
            ai_prediction_ref=""
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        return position
    
    async def test_position_price_precision_calibration(self, test_session, test_user_with_token, test_position):
        """测试 Position 接口返回的价格数据是否进行了精度校准"""
        """
        测试场景：
        1. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 -2（2位小数）
        2. 获取该 Position 的详情
        3. 验证返回的开仓价格和平仓价格是否被校准为 2 位小数
        4. 验证盈亏金额未被校准
        """
        user_data = test_user_with_token
        token = user_data["token"]
        
        # 1. 清除 PrecisionService 的缓存，避免单例模式下缓存影响测试
        from services.precision_service import PrecisionService
        precision_service = PrecisionService()
        precision_service._precision_cache.clear()
        
        # 2. 先删除可能存在的 coin_info 记录
        await test_session.execute(
            text("DELETE FROM coin_info WHERE symbol = :symbol"),
            {"symbol": "BTC/USDT"}
        )
        await test_session.commit()
        
        # 2. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 -2（2位小数）
        coin_info = CoinInfo(
            symbol="BTC/USDT",
            name="Bitcoin/Tether",
            decimal_precision=-2,  # 2位小数
            price="45678.12",
            change_percent="0.5",
            high_price="46000.00",
            low_price="45000.00",
            volume="100000000",
            quote_volume="4500000000000",
            sort=1,
            type=0,
            hot_status=1,
            new_status=0,
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()
        
        # 3. 获取该 Position 的详情
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{test_position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证响应状态
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        
        # 4. 验证返回的开仓价格和平仓价格是否被校准为 2 位小数
        position_data = data["data"]
        assert position_data["open_price"] == "45678.12", f"开仓价格精度校准失败，预期: 45678.12, 实际: {position_data['open_price']}"
        assert position_data["close_price"] == "46789.23", f"平仓价格精度校准失败，预期: 46789.23, 实际: {position_data['close_price']}"
        
        # 5. 验证盈亏金额未被校准（允许末尾有0）
        assert "123.456789" in position_data["profit_loss"], f"盈亏金额不应被校准，预期包含: 123.456789, 实际: {position_data['profit_loss']}"
    
    async def test_position_price_no_precision_calibration(self, test_session, test_user_with_token, test_position):
        """测试当 coin_info 表中没有记录时不进行精度校准"""
        """
        测试场景：当 coin_info 表中没有该交易对的记录时，不进行精度校准
        """
        user_data = test_user_with_token
        token = user_data["token"]
        
        # 1. 清除 PrecisionService 的缓存，避免单例模式下缓存影响测试
        from services.precision_service import PrecisionService
        precision_service = PrecisionService()
        precision_service._precision_cache.clear()
        
        # 2. 删除所有 coin_info 记录
        await test_session.execute(text("DELETE FROM coin_info"))
        await test_session.commit()
        
        # 2. 获取该 Position 的详情
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{test_position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证响应状态
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        
        # 验证价格数据未被校准（返回原始格式，可能有8位小数）
        position_data = data["data"]
        assert position_data["open_price"] == "45678.12345678", f"开仓价格不应被校准，预期: 45678.12345678, 实际: {position_data['open_price']}"
        assert position_data["close_price"] == "46789.23456789", f"平仓价格不应被校准，预期: 46789.23456789, 实际: {position_data['close_price']}"
    
    async def test_position_price_precision_calibration_1_decimal(self, test_session, test_user_with_token, test_position):
        """测试 Position 接口返回的价格数据被校准为 1 位小数"""
        """
        测试场景：
        1. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 -1（1位小数）
        2. 获取该 Position 的详情
        3. 验证返回的开仓价格和平仓价格是否被校准为 1 位小数
        """
        user_data = test_user_with_token
        token = user_data["token"]
        
        # 1. 清除 PrecisionService 的缓存，避免单例模式下缓存影响测试
        from services.precision_service import PrecisionService
        precision_service = PrecisionService()
        precision_service._precision_cache.clear()
        
        # 2. 先删除可能存在的 coin_info 记录
        await test_session.execute(
            text("DELETE FROM coin_info WHERE symbol = :symbol"),
            {"symbol": "BTC/USDT"}
        )
        await test_session.commit()
        
        # 2. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 -1（1位小数）
        coin_info = CoinInfo(
            symbol="BTC/USDT",
            name="Bitcoin/Tether",
            decimal_precision=-1,  # 1位小数
            price="45678.1",
            change_percent="0.5",
            high_price="46000.0",
            low_price="45000.0",
            volume="100000000",
            quote_volume="4500000000000",
            sort=1,
            type=0,
            hot_status=1,
            new_status=0,
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()
        
        # 3. 获取该 Position 的详情
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{test_position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证响应状态
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        
        # 验证返回的开仓价格和平仓价格是否被校准为 1 位小数
        position_data = data["data"]
        assert position_data["open_price"] == "45678.1", f"开仓价格精度校准失败，预期: 45678.1, 实际: {position_data['open_price']}"
        assert position_data["close_price"] == "46789.2", f"平仓价格精度校准失败，预期: 46789.2, 实际: {position_data['close_price']}"
    
    async def test_position_price_precision_calibration_3_decimal(self, test_session, test_user_with_token, test_position):
        """测试 Position 接口返回的价格数据被校准为 3 位小数"""
        """
        测试场景：
        1. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 -3（3位小数）
        2. 获取该 Position 的详情
        3. 验证返回的开仓价格和平仓价格是否被校准为 3 位小数
        """
        user_data = test_user_with_token
        token = user_data["token"]
        
        # 1. 清除 PrecisionService 的缓存，避免单例模式下缓存影响测试
        from services.precision_service import PrecisionService
        precision_service = PrecisionService()
        precision_service._precision_cache.clear()
        
        # 2. 先删除可能存在的 coin_info 记录
        await test_session.execute(
            text("DELETE FROM coin_info WHERE symbol = :symbol"),
            {"symbol": "BTC/USDT"}
        )
        await test_session.commit()
        
        # 2. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 -3（3位小数）
        coin_info = CoinInfo(
            symbol="BTC/USDT",
            name="Bitcoin/Tether",
            decimal_precision=-3,  # 3位小数
            price="45678.123",
            change_percent="0.5",
            high_price="46000.000",
            low_price="45000.000",
            volume="100000000",
            quote_volume="4500000000000",
            sort=1,
            type=0,
            hot_status=1,
            new_status=0,
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()
        
        # 3. 获取该 Position 的详情
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{test_position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证响应状态
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        
        # 验证返回的开仓价格和平仓价格是否被校准为 3 位小数
        position_data = data["data"]
        assert position_data["open_price"] == "45678.123", f"开仓价格精度校准失败，预期: 45678.123, 实际: {position_data['open_price']}"
        assert position_data["close_price"] == "46789.235", f"平仓价格精度校准失败，预期: 46789.235, 实际: {position_data['close_price']}"
    
    async def test_position_price_precision_calibration_integer(self, test_session, test_user_with_token, test_position):
        """测试 Position 接口返回的价格数据被校准为整数"""
        """
        测试场景：
        1. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 0（整数）
        2. 获取该 Position 的详情
        3. 验证返回的开仓价格和平仓价格是否被校准为整数
        """
        user_data = test_user_with_token
        token = user_data["token"]
        
        # 1. 清除 PrecisionService 的缓存，避免单例模式下缓存影响测试
        from services.precision_service import PrecisionService
        precision_service = PrecisionService()
        precision_service._precision_cache.clear()
        
        # 2. 先删除可能存在的 coin_info 记录
        await test_session.execute(
            text("DELETE FROM coin_info WHERE symbol = :symbol"),
            {"symbol": "BTC/USDT"}
        )
        await test_session.commit()
        
        # 2. 在 coin_info 表中设置 BTC/USDT 的 decimal_precision 为 0（整数）
        coin_info = CoinInfo(
            symbol="BTC/USDT",
            name="Bitcoin/Tether",
            decimal_precision=0,  # 整数
            price="45678",
            change_percent="0.5",
            high_price="46000",
            low_price="45000",
            volume="100000000",
            quote_volume="4500000000000",
            sort=1,
            type=0,
            hot_status=1,
            new_status=0,
            delete_status=0
        )
        test_session.add(coin_info)
        await test_session.commit()
        
        # 3. 获取该 Position 的详情
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/positions/{test_position.id}",
                headers={"Authorization": f"Bearer {token}"}
            )
        
        # 验证响应状态
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        
        # 验证返回的开仓价格和平仓价格是否被校准为整数
        position_data = data["data"]
        assert position_data["open_price"] == "45678", f"开仓价格精度校准失败，预期: 45678, 实际: {position_data['open_price']}"
        assert position_data["close_price"] == "46789", f"平仓价格精度校准失败，预期: 46789, 实际: {position_data['close_price']}"
