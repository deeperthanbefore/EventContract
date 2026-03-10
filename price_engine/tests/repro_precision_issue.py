
import pytest
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from unittest.mock import MagicMock, AsyncMock
from engine import PriceEngine
from binance_ws import TickerData

@pytest.mark.asyncio
async def test_is_mixed_precision_issue():
    """
    重现精度导致的 is_mixed 始终为 True 的问题。
    当 real_price 的精度高于 ticker_data.precision 时，
    即使没有混合逻辑（next_target 为 None，且 mixed_price 等于 real_price），
    is_mixed 也会因为 (calibrated_price != real_price) 而被判定为 True。
    """
    engine = PriceEngine()
    
    # Mock 核心组件
    engine._priority_queue = MagicMock()
    engine._calculator = MagicMock()
    engine._storage = MagicMock()
    
    # 设置精度为 2 位小数 (precision = -2)
    precision = -2
    symbol = "BTC/TAKER"
    
    # real_price 有 5 位小数
    real_price = Decimal("95000.12345")
    # calibrated_price 应该被校准为 95000.12
    calibrated_price = real_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    
    ticker_data = TickerData(
        symbol="BTCUSDT",
        platform_symbol=symbol,
        price=real_price,
        timestamp=datetime.now(timezone.utc)
    )
    ticker_data.precision = precision
    
    # Mock 返回值
    engine._storage.get_symbol_precision = MagicMock(return_value=precision)
    engine._priority_queue.get_next_target = MagicMock(return_value=(None, None))
    engine._calculator._get_last_record = MagicMock(return_value=None)
    engine._calculator.calculate_mixed_price = MagicMock(return_value=real_price)
    engine._storage.store_and_publish = AsyncMock()
    engine._storage._redis_client = AsyncMock()
    
    # 执行 _on_price_update
    await engine._on_price_update(ticker_data)
    
    # 验证 store_and_publish 被调用时的参数
    args, kwargs = engine._storage.store_and_publish.call_args
    price_data = args[0]
    
    print(f"\nReal Price: {real_price}")
    print(f"Calibrated Price: {price_data.price}")
    print(f"Is Mixed: {price_data.is_mixed}")
    
    # 如果存在问题，is_mixed 会是 True
    # 我们期望修复后 is_mixed 为 False
    assert price_data.is_mixed is False, "is_mixed should be False when no target and price only differs by precision"

@pytest.mark.asyncio
async def test_last_is_mixed_precision_issue():
    """
    重现 last_is_mixed 判定中的精度问题。
    """
    engine = PriceEngine()
    engine._priority_queue = MagicMock()
    engine._calculator = MagicMock()
    engine._storage = MagicMock()
    
    precision = -2
    symbol = "BTC/TAKER"
    
    # 模拟上一次记录：last_price (real) 有高精度，last_mixed_price (calibrated) 只有 2 位
    last_real_price = Decimal("95000.12345")
    last_calibrated_price = Decimal("95000.12")
    last_ts = datetime.now(timezone.utc)
    
    from calculator import LastPriceRecord
    last_record = LastPriceRecord(
        last_price=last_real_price,
        last_mixed_price=last_calibrated_price,
        last_ts=last_ts
    )
    
    ticker_data = TickerData(
        symbol="BTCUSDT",
        platform_symbol=symbol,
        price=Decimal("95000.12"), # 当前价格
        timestamp=datetime.now(timezone.utc)
    )
    ticker_data.precision = precision
    
    # Mock 返回值
    engine._storage.get_symbol_precision = MagicMock(return_value=precision)
    engine._priority_queue.get_next_target = MagicMock(return_value=(None, None))
    engine._calculator._get_last_record = MagicMock(return_value=last_record)
    engine._calculator.calculate_mixed_price = MagicMock(return_value=Decimal("95000.12"))
    engine._storage.store_and_publish = AsyncMock()
    engine._storage._redis_client = AsyncMock()
    
    # 我们期望 last_is_mixed 应该被判定为 False，因为 95000.12345 量化后等于 95000.12
    # 如果代码有 Bug，它会把 last_is_mixed 判定为 True (因为 95000.12345 != 95000.12)
    
    # 为了观察内部状态，我们可以通过 mock _on_mixed_phase_start 来间接验证
    engine._on_mixed_phase_start = AsyncMock()
    engine._on_mixed_phase_end = AsyncMock()
    
    await engine._on_price_update(ticker_data)
    
    # 如果 last_is_mixed 错误地为 True，而 current_is_mixed 为 False (因为 current_price == mixed_price == 95000.12)
    # 则会触发 _on_mixed_phase_end
    
    # 检查 current_is_mixed
    args, kwargs = engine._storage.store_and_publish.call_args
    price_data = args[0]
    print(f"Current Is Mixed: {price_data.is_mixed}")
    
    # 验证是否错误地触发了结束回调（如果 last_is_mixed 为 True，则 True -> False 触发 end）
    assert not engine._on_mixed_phase_end.called, "Should not trigger phase end if it wasn't actually mixed"

if __name__ == "__main__":
    import asyncio
    asyncio.run(test_is_mixed_precision_issue())
