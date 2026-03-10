"""
Tests for TradingViewDataSource.

测试 TradingView 数据源的各项功能。
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, Mock, call
from decimal import Decimal
from datetime import datetime, timezone

from data_source import TradingViewDataSource


class TestTradingViewDataSourceInit:
    """Test TradingViewDataSource initialization."""

    def test_init(self):
        """Test basic initialization."""
        ds = TradingViewDataSource()
        assert ds.source_type == "tradingview"
        assert ds._client is None
        assert ds._connected is False
        assert ds._running is False
        assert ds._price_update_callback is None
        # assert len(ds._markets) == 0
        assert len(ds._subscribed_source_symbols) == 0

    def test_create_symbol_mapper(self):
        """Test symbol mapper creation."""
        ds = TradingViewDataSource()
        mapper = ds._create_symbol_mapper()
        assert mapper is not None
        assert mapper.__class__.__name__ == "TradingViewSymbolMapper"


class TestTradingViewDataSourceConnect:
    """Test TradingViewDataSource connection methods."""

    @pytest.mark.asyncio
    async def test_connect_success(self):
        """Test successful connection."""
        ds = TradingViewDataSource()

        # Mock TradingViewClient
        mock_client = MagicMock()
        mock_client._running = True
        mock_client.start = AsyncMock()
        mock_client.end = AsyncMock()

        with patch("tradingview_data_source.TradingViewClient", return_value=mock_client):
            with patch.object(ds, "load_supported_symbols", AsyncMock(return_value={"BTC/TAKER", "BINANCE:BTCUSDT"})):
                result = await ds.connect()

                assert result is True
                assert ds._connected is True
                assert ds._client is not None
                mock_client.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_client_not_available(self):
        """Test connection when TradingViewClient is not available."""
        ds = TradingViewDataSource()

        with patch("tradingview_data_source.TradingViewClient", None):
            result = await ds.connect()

            assert result is False
            assert ds._connected is False

    @pytest.mark.asyncio
    async def test_connect_failure(self):
        """Test connection failure."""
        ds = TradingViewDataSource()

        with patch("tradingview_data_source.TradingViewClient") as mock_client_class:
            mock_client = MagicMock()
            mock_client.start = AsyncMock(side_effect=Exception("Connection failed"))
            mock_client_class.return_value = mock_client

            result = await ds.connect()

            assert result is False
            assert ds._connected is False

    @pytest.mark.asyncio
    async def test_connect_node_not_found(self):
        """Test connection when Node.js is not installed."""
        ds = TradingViewDataSource()

        with patch("tradingview_data_source.TradingViewClient") as mock_client_class:
            mock_client = MagicMock()
            mock_client.start = AsyncMock(side_effect=FileNotFoundError("Node.js not found"))
            mock_client_class.return_value = mock_client

            result = await ds.connect()

            assert result is False
            assert ds._connected is False

    @pytest.mark.asyncio
    async def test_disconnect_success(self):
        """Test successful disconnection."""
        ds = TradingViewDataSource()
        ds._running = True
        ds._connected = True

        # Mock client
        mock_client = MagicMock()
        mock_client.end = AsyncMock()
        ds._client = mock_client

        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER"}}
        ds._markets = {"BINANCE:BTCUSDT": MagicMock()}

        result = await ds.disconnect()

        assert result is True
        assert ds._connected is False
        assert len(ds._subscribed_source_symbols) == 0
        # assert len(ds._markets) == 0
        mock_client.end.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnect_error(self):
        """Test disconnection with error."""
        ds = TradingViewDataSource()
        ds._running = True
        ds._connected = True

        # Mock client that raises error
        mock_client = MagicMock()
        mock_client.end = AsyncMock(side_effect=Exception("Disconnect error"))
        ds._client = mock_client

        result = await ds.disconnect()

        assert result is False


class TestTradingViewDataSourceSubscribe:
    """Test TradingViewDataSource subscription methods."""

    @pytest.mark.asyncio
    async def test_subscribe_success(self):
        """Test successful subscription."""
        ds = TradingViewDataSource()
        ds._connected = True

        # Mock market and client
        mock_market = MagicMock()
        mock_market.on_data = MagicMock()
        mock_market.on_error = MagicMock()

        mock_client = MagicMock()
        mock_client._running = True
        mock_client.subscribe = AsyncMock(return_value=mock_market)
        ds._client = mock_client

        result = await ds.subscribe("BTC/TAKER")

        assert result is True
        mock_client.subscribe.assert_called_once_with("BINANCE:BTCUSDT", name="BINANCE:BTCUSDT")
        mock_market.on_data.assert_called_once()
        mock_market.on_error.assert_called_once()
        assert "BINANCE:BTCUSDT" in ds._subscribed_source_symbols

    @pytest.mark.asyncio
    async def test_subscribe_already_subscribed(self):
        """Test subscribing to already subscribed symbol."""
        ds = TradingViewDataSource()
        ds._connected = True

        # Pre-populate subscribed symbols
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER"}}

        mock_client = MagicMock()
        mock_client._running = True
        ds._client = mock_client

        result = await ds.subscribe("BTC/TAKER")

        assert result is True
        # Should not call client.subscribe again
        mock_client.subscribe.assert_not_called()

    @pytest.mark.asyncio
    async def test_subscribe_not_connected(self):
        """Test subscription when not connected."""
        ds = TradingViewDataSource()
        ds._connected = False

        result = await ds.subscribe("BTC/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_unsubscribe_source_symbol(self):
        """Test unsubscribing from source symbol."""
        ds = TradingViewDataSource()
        ds._connected = True

        # Mock client
        mock_client = MagicMock()
        mock_client._running = True
        mock_client.unsubscribe = AsyncMock()
        ds._client = mock_client

        # Pre-populate markets
        mock_market = MagicMock()
        ds._markets = {"BINANCE:BTCUSDT": mock_market}

        result = await ds._unsubscribe_source_symbol("BINANCE:BTCUSDT")

        assert result is True
        mock_client.unsubscribe.assert_called_once_with("BINANCE:BTCUSDT")
        # assert "BINANCE:BTCUSDT" not in ds._markets


class TestTradingViewDataSourceLoadSymbols:
    """Test TradingViewDataSource load supported symbols."""

    @pytest.mark.asyncio
    async def test_load_supported_symbols(self):
        """Test loading supported symbols from config."""
        ds = TradingViewDataSource()

        with patch("tradingview_data_source.settings") as mock_settings:
            mock_settings.TRADINGVIEW_SYMBOLS = {
                "BINANCE:BTCUSDT",
                "INDEX:NKY",
                "NASDAQ:AAPL"
            }

            result = await ds.load_supported_symbols()

            assert len(result) == 6  # 3 TV symbols + 3 platform symbols
            assert "BINANCE:BTCUSDT" in result
            assert "INDEX:NKY" in result
            assert "NASDAQ:AAPL" in result
            assert "BTC/TAKER" in result
            assert "NKY/TAKER" in result
            assert "AAPL/TAKER" in result

    @pytest.mark.asyncio
    async def test_load_supported_symbols_empty(self):
        """Test loading with empty config."""
        ds = TradingViewDataSource()

        with patch("tradingview_data_source.settings") as mock_settings:
            mock_settings.TRADINGVIEW_SYMBOLS = set()

            result = await ds.load_supported_symbols()

            assert len(result) == 0


class TestTradingViewDataSourceProperties:
    """Test TradingViewDataSource properties."""

    def test_connected_property_true(self):
        """Test connected property when connected."""
        ds = TradingViewDataSource()
        ds._client = MagicMock()
        ds._client._running = True

        assert ds.connected is True

    def test_connected_property_false(self):
        """Test connected property when not connected."""
        ds = TradingViewDataSource()
        ds._client = None

        assert ds.connected is False

        ds._client = MagicMock()
        ds._client._running = False

        assert ds.connected is False

    def test_subscribed_symbols_property(self):
        """Test subscribed_symbols property."""
        ds = TradingViewDataSource()
        ds._subscribed_source_symbols = {
            "BINANCE:BTCUSDT": {"BTC/TAKER", "BTCUSD"},
            "INDEX:NKY": {"NKY/TAKER"}
        }

        result = ds.subscribed_symbols

        assert len(result) == 3
        assert "BTC/TAKER" in result
        assert "BTCUSD" in result
        assert "NKY/TAKER" in result


class TestTradingViewDataSourceCallback:
    """Test TradingViewDataSource callback methods."""

    def test_set_price_update_callback(self):
        """Test setting price update callback."""
        ds = TradingViewDataSource()
        callback = MagicMock()

        ds.set_price_update_callback(callback)

        assert ds._price_update_callback is callback

    def test_on_quote_data_with_callback(self):
        """Test processing quote data with callback."""
        ds = TradingViewDataSource()

        # Mock callback
        mock_callback = MagicMock()
        ds._price_update_callback = mock_callback

        # Pre-populate subscribed symbols
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER"}}

        # Create mock QuoteData
        mock_quote = MagicMock()
        mock_quote.symbol = "BINANCE:BTCUSDT"
        mock_quote.lp = 50000.50
        mock_quote.lp_time = 1700000000

        ds._on_quote_data(mock_quote)

        # Verify callback was called
        mock_callback.assert_called_once()
        call_args = mock_callback.call_args[0][0]
        assert call_args.symbol == "BINANCE:BTCUSDT"
        assert call_args.platform_symbol == "BTC/TAKER"
        assert call_args.price == Decimal("50000.50")
        assert call_args.source_type == "tradingview"

    def test_on_quote_data_no_lp(self):
        """Test processing quote data with no price (lp is None)."""
        ds = TradingViewDataSource()

        # Mock callback
        mock_callback = MagicMock()
        ds._price_update_callback = mock_callback

        # Create mock QuoteData with no price
        mock_quote = MagicMock()
        mock_quote.lp = None

        ds._on_quote_data(mock_quote)

        # Verify callback was not called
        mock_callback.assert_not_called()

    def test_on_quote_data_no_subscribers(self):
        """Test processing quote data with no subscribers."""
        ds = TradingViewDataSource()

        # Mock callback
        mock_callback = MagicMock()
        ds._price_update_callback = mock_callback

        # Empty subscribed symbols
        ds._subscribed_source_symbols = {}

        # Create mock QuoteData
        mock_quote = MagicMock()
        mock_quote.symbol = "BINANCE:BTCUSDT"
        mock_quote.lp = 50000.50
        mock_quote.lp_time = 1700000000

        ds._on_quote_data(mock_quote)

        # Verify callback was not called (warning logged instead)
        mock_callback.assert_not_called()

    def test_on_market_error(self):
        """Test processing market error."""
        ds = TradingViewDataSource()

        # Should not raise exception
        ds._on_market_error("Test error message")

    def test_on_quote_data_callback_error(self):
        """Test that callback errors are handled gracefully."""
        ds = TradingViewDataSource()

        # Mock callback that raises exception
        mock_callback = MagicMock(side_effect=Exception("Callback error"))
        ds._price_update_callback = mock_callback

        # Pre-populate subscribed symbols
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER"}}

        # Create mock QuoteData
        mock_quote = MagicMock()
        mock_quote.symbol = "BINANCE:BTCUSDT"
        mock_quote.lp = 50000.50
        mock_quote.lp_time = 1700000000

        # Should not raise exception
        ds._on_quote_data(mock_quote)

        mock_callback.assert_called_once()


class TestTradingViewDataSourceUnsubscribe:
    """Test TradingViewDataSource unsubscribe behavior."""

    @pytest.mark.asyncio
    async def test_unsubscribe_removes_last_mapping(self):
        """Test unsubscribe removes last mapping and calls source unsubscribe."""
        ds = TradingViewDataSource()
        ds._connected = True
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER"}}

        with patch.object(ds, "_unsubscribe_source_symbol", AsyncMock(return_value=True)) as mock_unsub:
            result = await ds.unsubscribe("BTC/TAKER")

        assert result is True
        assert "BINANCE:BTCUSDT" not in ds._subscribed_source_symbols
        mock_unsub.assert_called_once_with("BINANCE:BTCUSDT")

    @pytest.mark.asyncio
    async def test_unsubscribe_keeps_other_mappings(self):
        """Test unsubscribe does not remove source symbol if mappings remain."""
        ds = TradingViewDataSource()
        ds._connected = True
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER", "BTCUSDT"}}

        with patch.object(ds, "_unsubscribe_source_symbol", AsyncMock(return_value=True)) as mock_unsub:
            result = await ds.unsubscribe("BTC/TAKER")

        assert result is True
        assert ds._subscribed_source_symbols["BINANCE:BTCUSDT"] == {"BTCUSDT"}
        mock_unsub.assert_not_called()


class TestTradingViewDataSourceQuoteHandling:
    """Test TradingView quote handling details."""

    def test_on_quote_data_multiple_platform_symbols(self):
        """Test quote data dispatches to multiple platform symbols."""
        ds = TradingViewDataSource()
        mock_callback = MagicMock()
        ds._price_update_callback = mock_callback
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER", "BTCUSDT"}}

        mock_quote = MagicMock()
        mock_quote.symbol = "BINANCE:BTCUSDT"
        mock_quote.lp = 50000.50
        mock_quote.lp_time = 1700000000

        ds._on_quote_data(mock_quote)

        assert mock_callback.call_count == 2
        # mock_callback.call_args_list 包含 (args, kwargs) 元组，第一个参数在 args[0] 中
        platform_symbols = {call_args.args[0].platform_symbol for call_args in mock_callback.call_args_list}
        assert platform_symbols == {"BTC/TAKER", "BTCUSDT"}

    def test_on_quote_data_async_callback(self):
        """Test async callback is scheduled via asyncio.create_task."""
        ds = TradingViewDataSource()

        async def async_callback(_ticker):
            return "ok"

        ds._price_update_callback = async_callback
        ds._subscribed_source_symbols = {"BINANCE:BTCUSDT": {"BTC/TAKER"}}

        mock_quote = MagicMock()
        mock_quote.symbol = "BINANCE:BTCUSDT"
        mock_quote.lp = 50000.50
        mock_quote.lp_time = 1700000000

        with patch("tradingview_data_source.asyncio.create_task") as mock_create_task:
            def _side_effect(coro):
                coro.close()
                return MagicMock()

            mock_create_task.side_effect = _side_effect
            ds._on_quote_data(mock_quote)

        mock_create_task.assert_called_once()
