"""
Additional tests for PriceEngine.

补充测试以提升 engine.py 的覆盖率。
"""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from engine import PriceEngine
from binance_ws import TickerData


class TestPriceEngineDatabaseConnection:
    """Test database connection methods."""

    @pytest.mark.asyncio
    async def test_connect_database_success(self):
        """Test successful database connection."""
        engine = PriceEngine()

        with patch("engine.create_async_engine") as mock_create_engine:
            with patch("engine.async_sessionmaker") as mock_sessionmaker:
                mock_engine = MagicMock()
                mock_conn = MagicMock()
                mock_conn.execute = AsyncMock()
                mock_engine.connect = MagicMock(return_value=mock_conn)
                mock_create_engine.return_value = mock_engine

                result = await engine._connect_database()

                assert result is True
                assert engine._db_engine == mock_engine
                assert engine._session_factory is not None

    @pytest.mark.asyncio
    async def test_connect_database_failure(self):
        """Test database connection failure."""
        engine = PriceEngine()

        with patch("engine.create_async_engine") as mock_create_engine:
            mock_create_engine.side_effect = Exception("Connection error")

            result = await engine._connect_database()

            assert result is False


class TestPriceEngineComponentInitialization:
    """Test component initialization."""

    @pytest.mark.asyncio
    async def test_initialize_components_success(self):
        """Test successful component initialization."""
        engine = PriceEngine()
        engine._session_factory = MagicMock()

        with patch.object(engine, "_storage", new_callable=MagicMock) as mock_storage:
            mock_storage.connect_redis = AsyncMock(return_value=True)
            mock_storage.connect_postgres = AsyncMock(return_value=True)
            mock_storage._redis_client = MagicMock()

            with patch.object(engine, "_price_history_cleanup", new_callable=MagicMock):
                result = await engine._initialize_components()

                assert result is True
                assert engine._priority_queue is not None
                assert engine._calculator is not None
                assert engine._subscription_manager is not None
                assert engine._data_source_manager is not None

    @pytest.mark.asyncio
    async def test_initialize_components_redis_failure(self):
        """Test component initialization with Redis failure."""
        engine = PriceEngine()
        engine._session_factory = MagicMock()

        with patch("engine.PriceStorage") as MockStorage:
            mock_storage = MagicMock()
            mock_storage.connect_redis = AsyncMock(return_value=False)
            MockStorage.return_value = mock_storage

            result = await engine._initialize_components()

            assert result is False

    @pytest.mark.asyncio
    async def test_initialize_components_postgres_failure(self):
        """Test component initialization with PostgreSQL failure."""
        engine = PriceEngine()
        engine._session_factory = MagicMock()

        with patch("engine.PriceStorage") as MockStorage:
            mock_storage = MagicMock()
            mock_storage.connect_redis = AsyncMock(return_value=True)
            mock_storage.connect_postgres = AsyncMock(return_value=False)
            MockStorage.return_value = mock_storage

            result = await engine._initialize_components()

            assert result is False


class TestPriceEngineLoadPriceTargets:
    """Test price target loading."""

    @pytest.mark.asyncio
    async def test_load_price_targets_success(self):
        """Test successful price targets loading."""
        engine = PriceEngine()
        engine._priority_queue = MagicMock()
        engine._priority_queue.load_from_db = AsyncMock()
        engine._priority_queue.get_total_targets_count = MagicMock(return_value=10)
        engine._priority_queue.get_all_symbols = MagicMock(return_value=["BTC/TAKER", "ETH/TAKER"])

        result = await engine._load_price_targets()

        assert result is True

    @pytest.mark.asyncio
    async def test_load_price_targets_failure(self):
        """Test price targets loading failure."""
        engine = PriceEngine()
        engine._priority_queue = MagicMock()
        engine._priority_queue.load_from_db = AsyncMock(side_effect=Exception("Load error"))

        result = await engine._load_price_targets()

        # Should return True to continue running with empty queue
        assert result is True


class TestPriceEngineStartStop:
    """Test engine start and stop."""

    @pytest.mark.asyncio
    async def test_start_already_running(self):
        """Test start when already running."""
        engine = PriceEngine()
        engine._running = True

        await engine.start()

        # Should not raise an error, just return

    @pytest.mark.asyncio
    async def test_stop_not_running(self):
        """Test stop when not running."""
        engine = PriceEngine()
        engine._running = False

        await engine.stop()

        # Should not raise an error, just return

    @pytest.mark.asyncio
    async def test_stop_with_cleanup(self):
        """Test stop with cleanup."""
        engine = PriceEngine()
        engine._running = True
        engine._shutdown_event = asyncio.Event()
        engine._redis_listener = MagicMock()
        engine._redis_listener.stop = MagicMock()
        engine._storage = MagicMock()
        engine._storage.cleanup = AsyncMock()
        engine._data_source_manager = MagicMock()
        engine._data_source_manager.disconnect_all = AsyncMock()
        engine._price_history_cleanup = MagicMock()
        engine._price_history_cleanup.stop = AsyncMock()

        await engine.stop()

        assert engine._running is False


class TestPriceEngineCallbacks:
    """Test engine callback methods."""

    @pytest.mark.asyncio
    async def test_on_mixed_phase_start(self):
        """Test mixed phase start callback."""
        from datetime import datetime, timezone
        
        engine = PriceEngine()
        engine._storage = MagicMock()
        engine._storage._redis_client = MagicMock()
        engine._storage._redis_client.incr = AsyncMock(return_value=1)
        engine._storage._redis_client.publish = AsyncMock()
        engine._storage.backfill_minute_start = AsyncMock(return_value=0)

        timestamp = datetime.now(timezone.utc)
        await engine._on_mixed_phase_start("BTC/TAKER", timestamp)

        # 验证增加了订阅计数
        engine._storage._redis_client.incr.assert_called_once_with("subscription_count:BTC/TAKER")

    @pytest.mark.asyncio
    async def test_on_mixed_phase_end(self):
        """Test mixed phase end callback."""
        engine = PriceEngine()
        engine._storage = MagicMock()
        engine._storage._redis_client = MagicMock()
        engine._storage._redis_client.decr = AsyncMock(return_value=0)
        engine._storage._redis_client.set = AsyncMock()
        engine._storage._redis_client.publish = AsyncMock()

        await engine._on_mixed_phase_end("BTC/TAKER")

        # 验证减少了订阅计数
        engine._storage._redis_client.decr.assert_called_once_with("subscription_count:BTC/TAKER")

    @pytest.mark.asyncio
    async def test_on_price_targets_update(self):
        """Test price targets update callback."""
        engine = PriceEngine()
        engine._priority_queue = MagicMock()
        engine._priority_queue.load_from_db = AsyncMock()
        engine._priority_queue.get_total_targets_count = MagicMock(return_value=5)
        engine._storage = MagicMock()
        engine._storage._redis_client = MagicMock()
        engine._storage._redis_client.incr = AsyncMock(return_value=1)
        engine._storage._redis_client.decr = AsyncMock(return_value=0)
        engine._storage._redis_client.set = AsyncMock()
        engine._storage._redis_client.publish = AsyncMock()

        await engine._on_price_targets_update("BTC/TAKER", "create")

        engine._priority_queue.load_from_db.assert_called_once_with("BTC/TAKER")

    @pytest.mark.asyncio
    async def test_on_subscription_request(self):
        """Test subscription request callback."""
        engine = PriceEngine()
        engine._subscription_manager = MagicMock()
        engine._subscription_manager.handle_subscribe_request = AsyncMock()

        await engine._on_subscription_request("BTC/TAKER")

        engine._subscription_manager.handle_subscribe_request.assert_called_once_with("BTC/TAKER")

    @pytest.mark.asyncio
    async def test_on_subscription_cancel(self):
        """Test subscription cancel callback."""
        engine = PriceEngine()
        engine._subscription_manager = MagicMock()
        engine._subscription_manager.handle_unsubscribe_request = AsyncMock()

        await engine._on_subscription_cancel("BTC/TAKER")

        engine._subscription_manager.handle_unsubscribe_request.assert_called_once_with("BTC/TAKER")


class TestPriceEngineStats:
    """Test engine stats."""

    def test_get_stats(self):
        """Test getting engine stats."""
        engine = PriceEngine()
        engine._running = True
        engine._data_source_manager = MagicMock()
        engine._data_source_manager.data_sources = []
        engine._data_source_manager.get_connected_data_sources = MagicMock(return_value=[])
        engine._data_source_manager.get_supported_symbols_by_source = MagicMock(return_value={})
        engine._data_source_manager.get_all_supported_symbols = MagicMock(return_value=[])
        engine._priority_queue = MagicMock()
        engine._priority_queue.get_total_targets_count = MagicMock(return_value=10)
        engine._priority_queue.get_all_symbols = MagicMock(return_value=["BTC/TAKER"])
        engine._subscription_manager = MagicMock()
        engine._subscription_manager.get_stats = MagicMock(return_value={})
        engine._calculator = MagicMock()
        engine._calculator.get_cached_symbols = MagicMock(return_value=[])
        engine._calculator.get_cache_size = MagicMock(return_value=0)
        engine._storage = MagicMock()
        engine._storage.is_redis_connected = True
        engine._storage.is_postgres_connected = True
        engine._redis_listener = MagicMock()
        engine._redis_listener.get_stats = MagicMock(return_value={})
        engine._price_history_cleanup = MagicMock()
        engine._price_history_cleanup.is_running = False
        engine._price_history_cleanup.ttl_seconds = 3600
        engine._price_history_cleanup.cleanup_interval = 60

        stats = engine.get_stats()

        assert stats["running"] is True
        assert stats["components"]["priority_queue"]["total_targets"] == 10
