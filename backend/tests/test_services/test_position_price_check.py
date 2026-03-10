
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User
from models.user_balance import UserBalance
from services.position_service import PositionService, MarketNotOpenError, InvalidSymbolError
from services.price_service import PriceData

class TestPositionPriceCheck:
    """持仓价格检查逻辑测试"""

    @pytest.fixture
    def position_service(self):
        """创建持仓服务实例"""
        return PositionService()

    @pytest.mark.asyncio
    async def test_create_position_no_cached_price(self, position_service, test_session):
        """测试 Redis 中没有缓存价格时拒绝开仓"""
        with patch.object(position_service.price_service, 'get_cached_price', new_callable=AsyncMock) as mock_get_cached:
            mock_get_cached.return_value = None
            
            with pytest.raises(MarketNotOpenError) as excinfo:
                await position_service.create_position(
                    db=test_session,
                    user_id=1,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=Decimal("100"),
                    token_symbol="TAKER",
                    timeframe="15m"
                )
            
            assert "当前市场未开盘" in str(excinfo.value)

    @pytest.mark.asyncio
    async def test_create_position_old_cached_price(self, position_service, test_session):
        """测试 Redis 中缓存价格过旧（>5分钟）时拒绝开仓"""
        old_time = datetime.now(timezone.utc) - timedelta(minutes=6)
        mock_price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("50000"),
            real_price=Decimal("50000"),
            timestamp=old_time,
            is_mixed=False
        )
        
        with patch.object(position_service.price_service, 'get_cached_price', new_callable=AsyncMock) as mock_get_cached:
            mock_get_cached.return_value = mock_price_data
            
            with pytest.raises(MarketNotOpenError) as excinfo:
                await position_service.create_position(
                    db=test_session,
                    user_id=1,
                    symbol="BTC/TAKER",
                    direction="LONG",
                    amount=Decimal("100"),
                    token_symbol="TAKER",
                    timeframe="15m"
                )
            
            assert "当前市场未开盘" in str(excinfo.value)

    @pytest.mark.asyncio
    async def test_create_position_stale_but_open_price(self, position_service, test_session):
        """测试价格虽旧（>2秒但<5分钟）时，触发 fallback 获取价格"""
        # 1分钟前的价格
        stale_time = datetime.now(timezone.utc) - timedelta(minutes=1)
        mock_price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("50000"),
            real_price=Decimal("50000"),
            timestamp=stale_time,
            is_mixed=False
        )
        
        with patch.object(position_service.price_service, 'get_cached_price', new_callable=AsyncMock) as mock_get_cached:
            mock_get_cached.return_value = mock_price_data
            
            with patch.object(position_service.price_service, 'get_current_price', new_callable=AsyncMock) as mock_get_current:
                mock_get_current.side_effect = ValueError("Fallback triggered")
                
                with pytest.raises(InvalidSymbolError) as excinfo:
                    await position_service.create_position(
                        db=test_session,
                        user_id=1,
                        symbol="BTC/TAKER",
                        direction="LONG",
                        amount=Decimal("100"),
                        token_symbol="TAKER",
                        timeframe="15m"
                    )
                
                assert "Fallback triggered" in str(excinfo.value)
                mock_get_current.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_position_very_fresh_price(self, position_service, test_session):
        """测试价格非常新鲜（<2秒）时，直接使用缓存而不触发 fallback"""
        # 1秒前的价格
        fresh_time = datetime.now(timezone.utc) - timedelta(seconds=1)
        mock_price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("51000"),
            real_price=Decimal("51000"),
            timestamp=fresh_time,
            is_mixed=False
        )
        
        with patch.object(position_service.price_service, 'get_cached_price', new_callable=AsyncMock) as mock_get_cached:
            mock_get_cached.return_value = mock_price_data
            
            with patch.object(position_service.price_service, 'get_current_price', new_callable=AsyncMock) as mock_get_current:
                # 如果代码正确优化，这里不应该被调用，而是继续往下走到滑点计算
                # 我们 mock 掉后续流程
                with patch.object(position_service.slippage_service, 'get_slippage_ratio', new_callable=AsyncMock) as mock_slippage:
                    mock_slippage.side_effect = ValueError("Success: skipped fallback")
                    
                    with pytest.raises(InvalidSymbolError) as excinfo:
                        await position_service.create_position(
                            db=test_session,
                            user_id=1,
                            symbol="BTC/TAKER",
                            direction="LONG",
                            amount=Decimal("100"),
                            token_symbol="TAKER",
                            timeframe="15m"
                        )
                    
                    assert "Success: skipped fallback" in str(excinfo.value)
                    mock_get_current.assert_not_called()
