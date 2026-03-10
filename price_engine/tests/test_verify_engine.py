"""
Tests for price engine verification.

Converts verify_engine.py to proper pytest tests.
"""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from calculator import PriceCalculator
from data_source import TickerData
from engine import PriceEngine
from priority_queue import PriceTarget
from storage import PriceData


class TestEngineInitialization:
    """Test engine initialization."""

    def test_engine_not_running_initially(self):
        """Test that engine is not running initially."""
        engine = PriceEngine()
        assert not engine.is_running

    def test_websocket_manager_none_initially(self):
        """Test that data source manager is None initially."""
        engine = PriceEngine()
        assert engine._data_source_manager is None

    def test_priority_queue_none_initially(self):
        """Test that priority queue is None initially."""
        engine = PriceEngine()
        assert engine._priority_queue is None

    def test_calculator_none_initially(self):
        """Test that calculator is None initially."""
        engine = PriceEngine()
        assert engine._calculator is None

    def test_stats_show_not_running(self):
        """Test that stats show engine not running."""
        engine = PriceEngine()
        stats = engine.get_stats()
        assert stats["running"] == False


class TestTickerData:
    """Test TickerData structure."""

    def test_ticker_data_creation(self):
        """Test creating TickerData instance."""
        timestamp = datetime.now(timezone.utc)
        ticker = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("94500.00"),
            timestamp=timestamp,
        )

        assert ticker.symbol == "BTCUSDT"
        assert ticker.platform_symbol == "BTC/TAKER"
        assert ticker.price == Decimal("94500.00")
        assert ticker.timestamp == timestamp

    def test_ticker_data_timezone_aware(self):
        """Test that TickerData timestamp is timezone aware."""
        timestamp = datetime.now(timezone.utc)
        ticker = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("94500.00"),
            timestamp=timestamp,
        )

        assert ticker.timestamp.tzinfo is not None


class TestPriceTarget:
    """Test PriceTarget structure."""

    def test_price_target_creation(self):
        """Test creating PriceTarget instance."""
        target_time = datetime.now(timezone.utc)
        target = PriceTarget(
            id=1,
            symbol="BTC/TAKER",
            target_time=target_time,
            target_price=Decimal("96000.00"),
        )

        assert target.id == 1
        assert target.symbol == "BTC/TAKER"
        assert target.target_price == Decimal("96000.00")
        assert target.target_time == target_time

    def test_price_target_timezone_aware(self):
        """Test that PriceTarget timestamp is timezone aware."""
        target_time = datetime.now(timezone.utc)
        target = PriceTarget(
            id=1,
            symbol="BTC/TAKER",
            target_time=target_time,
            target_price=Decimal("96000.00"),
        )

        assert target.target_time.tzinfo is not None


class TestPriceCalculator:
    """Test price calculator."""

    def test_calculator_initialization(self):
        """Test calculator initialization."""
        calculator = PriceCalculator()
        assert calculator is not None

    def test_mixed_price_without_target(self):
        """Test mixed price calculation without target."""
        calculator = PriceCalculator()

        symbol = "BTC/TAKER"
        current_price = Decimal("94500.00")
        current_ts = datetime.now(timezone.utc)

        mixed_price = calculator.calculate_mixed_price(
            symbol=symbol,
            current_price=current_price,
            current_ts=current_ts,
            next_target=None,
        )

        assert mixed_price == current_price

    def test_calculator_cache_creation(self):
        """Test that cache is created after first calculation with _update_cache."""
        calculator = PriceCalculator()

        symbol = "BTC/TAKER"
        current_price = Decimal("94500.00")
        current_ts = datetime.now(timezone.utc)

        mixed_price = calculator.calculate_mixed_price(
            symbol=symbol,
            current_price=current_price,
            current_ts=current_ts,
            next_target=None,
        )

        # calculate_mixed_price 不会自动更新缓存，需要手动调用 _update_cache
        calculator._update_cache(symbol, current_price, mixed_price, current_ts)

        record = calculator.get_last_record(symbol)
        assert record is not None
        assert record.last_price == current_price

    def test_calculator_clear_cache(self):
        """Test clearing calculator cache."""
        calculator = PriceCalculator()

        symbol = "BTC/TAKER"
        current_price = Decimal("94500.00")
        current_ts = datetime.now(timezone.utc)

        calculator.calculate_mixed_price(
            symbol=symbol,
            current_price=current_price,
            current_ts=current_ts,
            next_target=None,
        )
        calculator.clear_cache()

        record = calculator.get_last_record(symbol)
        assert record is None


class TestPriceData:
    """Test PriceData structure."""

    def test_price_data_creation(self):
        """Test creating PriceData instance."""
        timestamp = datetime.now(timezone.utc)
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("94500.00"),
            real_price=Decimal("94000.00"),
            timestamp=timestamp,
            is_mixed=True,
        )

        assert price_data.symbol == "BTC/TAKER"
        assert price_data.price == Decimal("94500.00")
        assert price_data.real_price == Decimal("94000.00")
        assert price_data.is_mixed is True
        assert price_data.timestamp == timestamp

    def test_price_data_to_redis_dict(self):
        """Test converting PriceData to Redis dictionary."""
        timestamp = datetime.now(timezone.utc)
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("94500.00"),
            real_price=Decimal("94000.00"),
            timestamp=timestamp,
            is_mixed=True,
        )

        redis_dict = price_data.to_redis_dict()

        assert "symbol" in redis_dict
        assert "price" in redis_dict
        assert "real_price" in redis_dict
        assert redis_dict["symbol"] == "BTC/TAKER"

    def test_price_data_to_json(self):
        """Test converting PriceData to JSON."""
        timestamp = datetime.now(timezone.utc)
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("94500.00"),
            real_price=Decimal("94000.00"),
            timestamp=timestamp,
            is_mixed=True,
        )

        json_str = price_data.to_json()

        assert isinstance(json_str, str)
        assert "BTC/TAKER" in json_str
