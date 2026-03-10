#!/usr/bin/env python
"""
Price Engine Verification Script

验证价格引擎的核心功能是否正常工作。
"""

import sys
from datetime import datetime, timezone
from decimal import Decimal

from engine import PriceEngine
from data_source import TickerData
from priority_queue import PriceTarget
from calculator import PriceCalculator
from storage import PriceData


def verify_engine_initialization():
    """验证价格引擎初始化。"""
    print("Testing: Engine Initialization...")
    
    engine = PriceEngine()
    
    assert not engine.is_running, "Engine should not be running initially"
    assert engine._ws_manager is None, "WebSocket manager should be None"
    assert engine._priority_queue is None, "Priority queue should be None"
    assert engine._calculator is None, "Calculator should be None"
    
    stats = engine.get_stats()
    assert stats['running'] == False, "Stats should show not running"
    
    print("✓ Engine initialization verified")


def verify_ticker_data():
    """验证 TickerData 数据结构。"""
    print("Testing: TickerData Structure...")
    
    ticker = TickerData(
        symbol="BTCUSDT",
        platform_symbol="BTC/TAKER",
        price=Decimal("94500.00"),
        timestamp=datetime.now(timezone.utc)
    )
    
    assert ticker.symbol == "BTCUSDT"
    assert ticker.platform_symbol == "BTC/TAKER"
    assert ticker.price == Decimal("94500.00")
    assert ticker.timestamp.tzinfo is not None
    
    print("✓ TickerData structure verified")


def verify_price_target():
    """验证 PriceTarget 数据结构。"""
    print("Testing: PriceTarget Structure...")
    
    target = PriceTarget(
        id=1,
        symbol="BTC/TAKER",
        target_time=datetime.now(timezone.utc),
        target_price=Decimal("96000.00")
    )
    
    assert target.id == 1
    assert target.symbol == "BTC/TAKER"
    assert target.target_price == Decimal("96000.00")
    assert target.target_time.tzinfo is not None
    
    print("✓ PriceTarget structure verified")


def verify_calculator():
    """验证价格计算器。"""
    print("Testing: Price Calculator...")
    
    calculator = PriceCalculator()
    
    symbol = "BTC/TAKER"
    current_price = Decimal("94500.00")
    current_ts = datetime.now(timezone.utc)
    
    # 测试无目标的混合价格计算
    mixed_price = calculator.calculate_mixed_price(
        symbol=symbol,
        current_price=current_price,
        current_ts=current_ts,
        next_target=None
    )
    
    # 首次计算，混合价格应等于当前价格
    assert mixed_price == current_price, "Initial mixed price should equal current price"
    
    # 验证缓存已创建
    record = calculator.get_last_record(symbol)
    assert record is not None, "Cache should be created"
    assert record.last_price == current_price
    
    calculator.clear_cache()
    
    print("✓ Price Calculator verified")


def verify_price_data():
    """验证 PriceData 数据结构。"""
    print("Testing: PriceData Structure...")
    
    price_data = PriceData(
        symbol="BTC/TAKER",
        price=Decimal("94500.00"),
        real_price=Decimal("94000.00"),
        timestamp=datetime.now(timezone.utc),
        is_mixed=True
    )
    
    assert price_data.symbol == "BTC/TAKER"
    assert price_data.price == Decimal("94500.00")
    assert price_data.real_price == Decimal("94000.00")
    assert price_data.is_mixed == True
    
    # 测试转换为 Redis 字典
    redis_dict = price_data.to_redis_dict()
    assert "symbol" in redis_dict
    assert "price" in redis_dict
    assert "real_price" in redis_dict
    
    # 测试转换为 JSON
    json_str = price_data.to_json()
    assert isinstance(json_str, str)
    assert "BTC/TAKER" in json_str
    
    print("✓ PriceData structure verified")


def main():
    """运行所有验证测试。"""
    print("=" * 60)
    print("Price Engine Verification")
    print("=" * 60)
    print()
    
    try:
        verify_engine_initialization()
        verify_ticker_data()
        verify_price_target()
        verify_calculator()
        verify_price_data()
        
        print()
        print("=" * 60)
        print("✓ All verifications passed!")
        print("=" * 60)
        return 0
        
    except AssertionError as e:
        print()
        print("=" * 60)
        print(f"✗ Verification failed: {e}")
        print("=" * 60)
        return 1
    except Exception as e:
        print()
        print("=" * 60)
        print(f"✗ Unexpected error: {e}")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
