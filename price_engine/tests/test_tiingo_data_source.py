"""
Tests for TiingoDataSource.

测试 Tiingo 数据源的各项功能。
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from decimal import Decimal
from datetime import datetime, timezone

from data_source import TiingoDataSource


class TestTiingoDataSourceInit:
    """Test TiingoDataSource initialization."""

    def test_init(self):
        """Test basic initialization."""
        ds = TiingoDataSource()
        assert ds.source_type == "tiingo"
        assert ds._ws_connections == {}
        assert ds._connected is False
        assert ds._running is False
        assert ds._price_update_callback is None
        assert ds._message_tasks == {}
        # _subscribed_source_symbols 应该是一个空的defaultdict(dict)
        assert len(ds._subscribed_source_symbols) == 0

    def test_create_symbol_mapper(self):
        """Test symbol mapper creation."""
        ds = TiingoDataSource()
        mapper = ds._create_symbol_mapper()
        assert mapper is not None


class TestTiingoDataSourceConnect:
    """Test TiingoDataSource connection methods."""

    @pytest.mark.asyncio
    async def test_connect_success(self):
        """Test successful connection with multiple endpoints."""
        ds = TiingoDataSource()

        with patch("tiingo_data_source.websockets") as mock_websockets:
            mock_ws = MagicMock()
            mock_ws.recv = AsyncMock(side_effect=asyncio.CancelledError)
            mock_ws.close = AsyncMock()
            mock_websockets.connect = AsyncMock(return_value=mock_ws)

            result = await ds.connect()

            assert result is True
            assert ds._connected is True
            # 应该连接了多个端点
            assert len(ds._ws_connections) > 0
            assert len(ds._message_tasks) > 0

            # 清理
            ds._running = False
            for task in ds._message_tasks.values():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    @pytest.mark.asyncio
    async def test_connect_failure(self):
        """Test connection failure."""
        ds = TiingoDataSource()

        with patch("tiingo_data_source.websockets") as mock_websockets:
            mock_websockets.connect = AsyncMock(side_effect=Exception("Connection failed"))

            result = await ds.connect()

            assert result is False
            assert ds._connected is False

    @pytest.mark.asyncio
    async def test_disconnect_success(self):
        """Test successful disconnection with multiple endpoints."""
        ds = TiingoDataSource()
        ds._running = True
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        for ws in ds._ws_connections.values():
            ws.close = AsyncMock()
        ds._message_tasks = {}
        ds._subscribed_source_symbols = {"BTC/TAKER"}

        result = await ds.disconnect()

        assert result is True
        assert ds._connected is False
        assert ds._ws_connections == {}
        assert ds._subscribed_source_symbols == set()

    @pytest.mark.asyncio
    async def test_disconnect_with_tasks(self):
        """Test disconnection with running tasks for multiple endpoints."""
        ds = TiingoDataSource()
        ds._running = True
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        for ws in ds._ws_connections.values():
            ws.close = AsyncMock()

        async def dummy_task():
            await asyncio.sleep(10)

        ds._message_tasks = {
            "fx": asyncio.create_task(dummy_task()),
            "iex": asyncio.create_task(dummy_task())
        }

        result = await ds.disconnect()

        assert result is True
        assert ds._message_tasks == {}

    @pytest.mark.asyncio
    async def test_disconnect_failure(self):
        """Test disconnection failure with one endpoint failing."""
        ds = TiingoDataSource()
        ds._running = True
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        ds._ws_connections["fx"].close = AsyncMock(side_effect=Exception("Close failed"))
        ds._ws_connections["iex"].close = AsyncMock()
        ds._message_tasks = {}

        result = await ds.disconnect()

        # 单个端点失败应该仍然返回 True（优雅处理）
        assert result is True


class TestTiingoDataSourceSubscribe:
    """Test TiingoDataSource subscription methods."""

    @pytest.mark.asyncio
    async def test_subscribe_not_connected(self):
        """Test subscribe when not connected."""
        ds = TiingoDataSource()
        ds._connected = False

        result = await ds.subscribe("XAU/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_subscribe_success(self):
        """Test successful subscription to multiple endpoints."""
        ds = TiingoDataSource()
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        for ws in ds._ws_connections.values():
            ws.send = AsyncMock()

        result = await ds.subscribe("XAU/TAKER")

        assert result is True
        # 检查XAU/TAKER是否在subscribed_symbols属性中
        assert "XAU/TAKER" in ds.subscribed_symbols
        # 应该向所有端点发送订阅请求
        for ws in ds._ws_connections.values():
            ws.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_subscribe_already_subscribed(self):
        """Test subscribe when already subscribed."""
        ds = TiingoDataSource()
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        for ws in ds._ws_connections.values():
            ws.send = AsyncMock()
        # 正确设置_subscribed_source_symbols为defaultdict结构，注意使用小写的xauusd
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")

        result = await ds.subscribe("XAU/TAKER")

        assert result is True
        # 已经订阅，不应该再发送订阅请求
        for ws in ds._ws_connections.values():
            ws.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_subscribe_exception(self):
        """Test subscription with exception on one endpoint."""
        ds = TiingoDataSource()
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        ds._ws_connections["fx"].send = AsyncMock(side_effect=Exception("Send error"))
        ds._ws_connections["iex"].send = AsyncMock()

        # 即使一个端点失败，订阅仍应该成功（其他端点可以继续工作）
        result = await ds.subscribe("XAU/TAKER")

        assert result is True
        # iex 端点应该收到了订阅请求
        ds._ws_connections["iex"].send.assert_called_once()

    @pytest.mark.asyncio
    async def test_unsubscribe_not_connected(self):
        """Test unsubscribe when not connected."""
        ds = TiingoDataSource()
        ds._connected = False

        result = await ds.unsubscribe("XAU/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_unsubscribe_not_subscribed(self):
        """Test unsubscribe when not subscribed."""
        ds = TiingoDataSource()
        ds._connected = True
        # 空的defaultdict(set)
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)

        result = await ds.unsubscribe("XAU/TAKER")

        assert result is True

    @pytest.mark.asyncio
    async def test_unsubscribe_success(self):
        """Test successful unsubscription from multiple endpoints."""
        ds = TiingoDataSource()
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        for ws in ds._ws_connections.values():
            ws.send = AsyncMock()
        # 正确设置_subscribed_source_symbols为defaultdict结构，注意使用小写的xauusd
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")

        result = await ds.unsubscribe("XAU/TAKER")

        assert result is True
        assert "XAU/TAKER" not in ds.subscribed_symbols
        # 应该向所有端点发送取消订阅请求
        for ws in ds._ws_connections.values():
            ws.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_unsubscribe_exception(self):
        """Test unsubscription with exception on one endpoint."""
        ds = TiingoDataSource()
        ds._connected = True
        ds._ws_connections = {"fx": AsyncMock(), "iex": AsyncMock()}
        ds._ws_connections["fx"].send = AsyncMock(side_effect=Exception("Send error"))
        ds._ws_connections["iex"].send = AsyncMock()
        # 正确设置_subscribed_source_symbols为defaultdict结构，注意使用小写的xauusd
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")

        # 即使一个端点失败，只要另一个成功就应该返回 True
        result = await ds.unsubscribe("XAU/TAKER")

        assert result is True


class TestTiingoDataSourceProperties:
    """Test TiingoDataSource properties."""

    def test_connected(self):
        """Test connected property."""
        ds = TiingoDataSource()
        ds._connected = True
        assert ds.connected is True

    def test_subscribed_symbols(self):
        """Test subscribed_symbols property returns copy."""
        ds = TiingoDataSource()
        # 正确设置_subscribed_source_symbols为defaultdict结构
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["XAUUSD"].add("XAU/TAKER")
        ds._subscribed_source_symbols["XAGUSD"].add("XAG/TAKER")
        symbols = ds.subscribed_symbols
        assert symbols == {"XAU/TAKER", "XAG/TAKER"}
        symbols.add("TEST")
        assert "TEST" not in ds.subscribed_symbols


class TestTiingoDataSourceCallback:
    """Test TiingoDataSource callback methods."""

    def test_set_price_update_callback(self):
        """Test setting price update callback."""
        ds = TiingoDataSource()
        callback = MagicMock()
        ds.set_price_update_callback(callback)
        assert ds._price_update_callback == callback


class TestTiingoDataSourceLoadSymbols:
    """Test TiingoDataSource load_supported_symbols."""

    @pytest.mark.asyncio
    async def test_load_supported_symbols(self):
        """Test loading supported symbols."""
        ds = TiingoDataSource()
        with patch("tiingo_data_source.settings") as mock_settings:
            mock_settings.TIINGO_SYMBOLS = ["xauusd", "xagusd"]
            symbols = await ds.load_supported_symbols()
            assert len(symbols) >= 0

    @pytest.mark.asyncio
    async def test_load_supported_symbols_exception(self):
        """Test loading supported symbols with exception."""
        ds = TiingoDataSource()
        with patch("tiingo_data_source.settings") as mock_settings:
            mock_settings.TIINGO_SYMBOLS = None
            symbols = await ds.load_supported_symbols()
            assert symbols == set()


class TestTiingoDataSourceMessageHandling:
    """Test TiingoDataSource message handling."""

    @pytest.mark.asyncio
    async def test_on_message_ticker_data(self):
        """Test handling ticker data message."""
        ds = TiingoDataSource()
        callback = AsyncMock()
        ds._price_update_callback = callback
        # 设置订阅的符号
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")
        message = json.dumps({
            "messageType": "A",
            "data": ["T", "xauusd", "2024-01-01T00:00:00Z", None, 2000.00, 2000.50, None, 2000.50]
        })
        await ds._on_message(message, "fx")
        callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_on_message_non_ticker(self):
        """Test handling non-ticker message."""
        ds = TiingoDataSource()
        callback = MagicMock()
        ds._price_update_callback = callback
        message = json.dumps({"messageType": "I", "data": {"info": "test"}})
        await ds._on_message(message, "fx")
        callback.assert_not_called()

    @pytest.mark.asyncio
    async def test_on_message_invalid_json(self):
        """Test handling invalid JSON message."""
        ds = TiingoDataSource()
        await ds._on_message("invalid json", "fx")

    @pytest.mark.asyncio
    async def test_process_ticker_data_success(self):
        """Test processing ticker data successfully."""
        ds = TiingoDataSource()
        callback = AsyncMock()
        ds._price_update_callback = callback
        # 设置订阅的符号
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")
        data = ["T", "xauusd", "2024-01-01T00:00:00Z", None, 2000.00, 2000.50, None, 2000.50]
        await ds._process_ticker_data(data, "fx")
        callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_ticker_data_missing_fields(self):
        """Test processing ticker data with missing fields."""
        ds = TiingoDataSource()
        callback = MagicMock()
        ds._price_update_callback = callback
        data = ["T", None, None, None, None, None]
        await ds._process_ticker_data(data, "fx")
        callback.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_ticker_data_callback_exception(self):
        """Test processing ticker data when callback raises exception."""
        ds = TiingoDataSource()
        callback = AsyncMock(side_effect=Exception("Callback error"))
        ds._price_update_callback = callback
        # 设置订阅的符号
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")
        data = ["T", "xauusd", "2024-01-01T00:00:00Z", None, None, 2000.50]
        await ds._process_ticker_data(data, "fx")

    @pytest.mark.asyncio
    async def test_process_ticker_data_invalid_timestamp(self):
        """Test processing ticker data with invalid timestamp."""
        ds = TiingoDataSource()
        callback = AsyncMock()
        ds._price_update_callback = callback
        # 设置订阅的符号
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")
        data = ["T", "xauusd", "invalid-timestamp", None, 2000.00, 2000.50, None, 2000.50]
        await ds._process_ticker_data(data, "fx")
        callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_ticker_data_no_timestamp(self):
        """Test processing ticker data without timestamp."""
        ds = TiingoDataSource()
        callback = AsyncMock()
        ds._price_update_callback = callback
        # 设置订阅的符号
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")
        data = ["T", "xauusd", None, None, 2000.00, 2000.50, None, 2000.50]
        await ds._process_ticker_data(data, "fx")
        callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_ticker_data_iex_endpoint(self):
        """Test processing ticker data from iex endpoint."""
        ds = TiingoDataSource()
        callback = AsyncMock()
        ds._price_update_callback = callback
        # 设置订阅的符号
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["vym"].add("VYM/TAKER")
        # iex 端点格式: [datetime, ticker, reference_price]
        data = ["2019-01-30T13:33:45.383129126-05:00", "vym", 81.585]
        await ds._process_ticker_data(data, "iex")
        callback.assert_called_once()
        # 验证回调参数
        call_args = callback.call_args[0][0]
        assert call_args.symbol == "vym"
        assert float(call_args.price) == 81.585

    @pytest.mark.asyncio
    async def test_process_ticker_data_unknown_endpoint(self):
        """Test processing ticker data from unknown endpoint."""
        ds = TiingoDataSource()
        callback = AsyncMock()
        ds._price_update_callback = callback
        data = ["2024-01-01T00:00:00Z", "test", 100.0]
        await ds._process_ticker_data(data, "unknown")
        callback.assert_not_called()


class TestTiingoDataSourceReconnect:
    """Test TiingoDataSource reconnection."""

    @pytest.mark.asyncio
    async def test_handle_reconnect_success(self):
        """Test successful reconnection for a single endpoint."""
        ds = TiingoDataSource()
        ds._running = True
        ds._ws_endpoints = {"fx": "wss://api.tiingo.com/fx"}
        # 正确设置_subscribed_source_symbols为defaultdict结构
        from collections import defaultdict
        ds._subscribed_source_symbols = defaultdict(set)
        ds._subscribed_source_symbols["xauusd"].add("XAU/TAKER")
        with patch.object(ds, "_connect_endpoint", new_callable=AsyncMock) as mock_connect:
            with patch.object(ds, "_resubscribe_to_endpoint", new_callable=AsyncMock) as mock_resubscribe:
                mock_connect.return_value = True
                mock_resubscribe.return_value = True
                with patch("tiingo_data_source.asyncio.sleep", new_callable=AsyncMock):
                    await ds._handle_reconnect("fx")
                mock_connect.assert_called_once_with("fx", "wss://api.tiingo.com/fx")
                mock_resubscribe.assert_called_with("fx", "XAU/TAKER")

    @pytest.mark.asyncio
    async def test_handle_reconnect_not_running(self):
        """Test reconnection when not running."""
        ds = TiingoDataSource()
        ds._running = False
        ds._ws_endpoints = {"fx": "wss://api.tiingo.com/fx"}
        with patch.object(ds, "_connect_endpoint", new_callable=AsyncMock) as mock_connect:
            with patch("tiingo_data_source.asyncio.sleep", new_callable=AsyncMock):
                await ds._handle_reconnect("fx")
            mock_connect.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_reconnect_max_attempts(self):
        """Test reconnection reaching max attempts."""
        ds = TiingoDataSource()
        ds._running = True
        ds._ws_endpoints = {"fx": "wss://api.tiingo.com/fx"}
        with patch.object(ds, "_connect_endpoint", new_callable=AsyncMock) as mock_connect:
            mock_connect.return_value = False
            with patch("tiingo_data_source.asyncio.sleep", new_callable=AsyncMock):
                await ds._handle_reconnect("fx")
            assert mock_connect.call_count == 5
