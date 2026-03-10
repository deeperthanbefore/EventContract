
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from decimal import Decimal
from datetime import datetime, timezone
from engine import PriceEngine
from storage import PriceStorage
from binance_ws import TickerData

@pytest.mark.asyncio
async def test_engine_uses_db_precision_priority():
    """测试价格引擎优先使用数据库中的精度。"""
    engine = PriceEngine()
    
    # Mock storage
    engine._storage = MagicMock(spec=PriceStorage)
    # 模拟数据库中有精度 -4
    engine._storage.get_symbol_precision.return_value = -4
    
    # Mock other components
    engine._priority_queue = MagicMock()
    engine._priority_queue.get_next_target.return_value = (None, None)
    engine._calculator = MagicMock()
    engine._calculator._get_last_record.return_value = None
    engine._calculator.calculate_mixed_price.return_value = Decimal("95000.1234")
    
    # 初始 ticker 数据精度为 2
    ticker_data = TickerData(
        symbol="BTCUSDT",
        platform_symbol="BTC/TAKER",
        price=Decimal("95000.00"),
        timestamp=datetime.now(timezone.utc),
        precision=2
    )
    
    await engine._on_price_update(ticker_data)
    
    # 验证 ticker_data.precision 被更新为 -4
    assert ticker_data.precision == -4
    
    # 验证 get_symbol_precision 被调用
    engine._storage.get_symbol_precision.assert_called_with("BTC/TAKER")

@pytest.mark.asyncio
async def test_engine_falls_back_to_ticker_precision():
    """测试当数据库中没有精度时，回退到 ticker 自带的精度。"""
    engine = PriceEngine()
    
    # Mock storage
    engine._storage = MagicMock(spec=PriceStorage)
    # 模拟数据库中没有精度
    engine._storage.get_symbol_precision.return_value = None
    
    # Mock other components
    engine._priority_queue = MagicMock()
    engine._priority_queue.get_next_target.return_value = (None, None)
    engine._calculator = MagicMock()
    engine._calculator._get_last_record.return_value = None
    engine._calculator.calculate_mixed_price.return_value = Decimal("95000.12")
    
    # 初始 ticker 数据精度为 2
    ticker_data = TickerData(
        symbol="BTCUSDT",
        platform_symbol="BTC/TAKER",
        price=Decimal("95000.00"),
        timestamp=datetime.now(timezone.utc),
        precision=2
    )
    
    await engine._on_price_update(ticker_data)
    
    # 验证 ticker_data.precision 保持为 2
    assert ticker_data.precision == 2
