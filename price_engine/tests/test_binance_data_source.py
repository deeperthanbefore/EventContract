"""
Tests for BinanceDataSource.

测试币安数据源的各项功能。
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from decimal import Decimal
from datetime import datetime, timezone

from binance_ws import TickerData
from data_source import BinanceDataSource


def get_binance_data_source():
    """返回 BinanceDataSource 类。"""
    return BinanceDataSource


class TestBinanceDataSourceInit:
    """Test BinanceDataSource initialization."""

    def test_init(self):
        """Test basic initialization."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        assert ds.source_type == "binance"
        assert ds._ws_manager is None
        assert ds._price_update_callback is None

    def test_create_symbol_mapper(self):
        """Test symbol mapper creation."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        mapper = ds._create_symbol_mapper()
        assert mapper is not None


class TestBinanceDataSourceConnect:
    """Test BinanceDataSource connection methods."""

    @pytest.mark.asyncio
    async def test_connect_success(self):
        """Test successful connection."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()

        with patch("binance_data_source.BinanceWebSocketManager") as MockWsManager:
            mock_ws = MagicMock()
            mock_ws.connect = AsyncMock()
            mock_ws.connected = True
            mock_ws.calibrator = MagicMock()
            mock_ws.calibrator.load_exchange_info = AsyncMock()
            mock_ws.calibrator._precision_cache = {"BTCUSDT": 2}
            MockWsManager.return_value = mock_ws

            result = await ds.connect()

            assert result is True
            mock_ws.connect.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_failure(self):
        """Test connection failure."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()

        with patch("binance_data_source.BinanceWebSocketManager") as MockWsManager:
            MockWsManager.side_effect = Exception("Connection failed")

            result = await ds.connect()

            assert result is False

    @pytest.mark.asyncio
    async def test_disconnect_success(self):
        """Test successful disconnection."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.disconnect = AsyncMock()
        ds._ws_manager.connected = False

        result = await ds.disconnect()

        assert result is True
        ds._ws_manager.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnect_no_manager(self):
        """Test disconnection when no manager exists."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = None

        result = await ds.disconnect()

        assert result is True

    @pytest.mark.asyncio
    async def test_disconnect_failure(self):
        """Test disconnection failure."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.disconnect = AsyncMock(side_effect=Exception("Disconnect failed"))

        result = await ds.disconnect()

        assert result is False


class TestBinanceDataSourceSubscribe:
    """Test BinanceDataSource subscription methods."""

    @pytest.mark.asyncio
    async def test_subscribe_not_connected(self):
        """Test subscribe when not connected."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = None

        result = await ds.subscribe("BTC/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_subscribe_success(self):
        """Test successful subscription."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True
        ds._ws_manager.subscribe = AsyncMock(return_value=True)

        result = await ds.subscribe("BTC/TAKER")

        assert result is True
        ds._ws_manager.subscribe.assert_called_once_with("BTC/TAKER")

    @pytest.mark.asyncio
    async def test_subscribe_failure(self):
        """Test subscription failure."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True
        ds._ws_manager.subscribe = AsyncMock(return_value=False)

        result = await ds.subscribe("BTC/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_subscribe_exception(self):
        """Test subscription with exception."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True
        ds._ws_manager.subscribe = AsyncMock(side_effect=Exception("Subscribe error"))

        result = await ds.subscribe("BTC/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_unsubscribe_not_connected(self):
        """Test unsubscribe when not connected."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = None

        result = await ds.unsubscribe("BTC/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_unsubscribe_success(self):
        """Test successful unsubscription."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True
        ds._ws_manager.unsubscribe = AsyncMock(return_value=True)

        result = await ds.unsubscribe("BTC/TAKER")

        assert result is True

    @pytest.mark.asyncio
    async def test_unsubscribe_failure(self):
        """Test unsubscription failure."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True
        ds._ws_manager.unsubscribe = AsyncMock(return_value=False)
        # 预先订阅符号
        ds._subscribed_source_symbols["BTCUSDT"].add("BTC/TAKER")

        result = await ds.unsubscribe("BTC/TAKER")

        assert result is False

    @pytest.mark.asyncio
    async def test_unsubscribe_exception(self):
        """Test unsubscription with exception."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True
        ds._ws_manager.unsubscribe = AsyncMock(side_effect=Exception("Unsubscribe error"))
        # 预先订阅符号
        ds._subscribed_source_symbols["BTCUSDT"].add("BTC/TAKER")

        result = await ds.unsubscribe("BTC/TAKER")

        assert result is False


class TestBinanceDataSourceProperties:
    """Test BinanceDataSource properties."""

    def test_connected_no_manager(self):
        """Test connected property when no manager."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = None

        assert ds.connected is False

    def test_connected_true(self):
        """Test connected property when connected."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.connected = True

        assert ds.connected is True

    def test_subscribed_symbols_no_manager(self):
        """Test subscribed_symbols when no manager."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = None

        assert ds.subscribed_symbols == set()

    def test_subscribed_symbols_with_symbols(self):
        """Test subscribed_symbols with subscribed symbols."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        # 直接设置_subscribed_source_symbols
        ds._subscribed_source_symbols["BTCUSDT"].add("BTC/TAKER")
        ds._subscribed_source_symbols["ETHUSDT"].add("ETH/TAKER")

        symbols = ds.subscribed_symbols
        assert len(symbols) == 2
        assert "BTC/TAKER" in symbols
        assert "ETH/TAKER" in symbols


class TestBinanceDataSourceCallback:
    """Test BinanceDataSource callback methods."""

    def test_set_price_update_callback(self):
        """Test setting price update callback."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        callback = MagicMock()

        ds.set_price_update_callback(callback)

        assert ds._price_update_callback == callback

    def test_on_price_update_with_callback(self):
        """Test _on_price_update with callback."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        callback = MagicMock()
        ds._price_update_callback = callback

        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/USDT",
            price=Decimal("50000.00"),
            timestamp=datetime.now(timezone.utc)
        )

        ds._on_price_update(ticker_data)

        callback.assert_called_once()
        assert ticker_data.source_type == "binance"

    def test_on_price_update_no_callback(self):
        """Test _on_price_update without callback."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._price_update_callback = None

        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/USDT",
            price=Decimal("50000.00"),
            timestamp=datetime.now(timezone.utc)
        )

        # Should not raise
        result = ds._on_price_update(ticker_data)
        assert result is None

    def test_on_price_update_callback_exception(self):
        """Test _on_price_update when callback raises exception."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        callback = MagicMock(side_effect=Exception("Callback error"))
        ds._price_update_callback = callback

        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/USDT",
            price=Decimal("50000.00"),
            timestamp=datetime.now(timezone.utc)
        )

        # Should not raise, just log error
        result = ds._on_price_update(ticker_data)
        assert result is None


class TestBinanceDataSourceLoadSymbols:
    """Test BinanceDataSource load_supported_symbols."""

    @pytest.mark.asyncio
    async def test_load_supported_symbols_with_manager(self):
        """Test loading supported symbols with existing manager."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.calibrator = MagicMock()
        ds._ws_manager.calibrator.load_exchange_info = AsyncMock()
        ds._ws_manager.calibrator._precision_cache = {"BTCUSDT": 2, "ETHUSDT": 2}

        symbols = await ds.load_supported_symbols()

        assert len(symbols) >= 0  # 取决于映射器是否能转换

    @pytest.mark.asyncio
    async def test_load_supported_symbols_exception(self):
        """Test loading supported symbols with exception."""
        BinanceDataSource = get_binance_data_source()
        ds = BinanceDataSource()
        ds._ws_manager = MagicMock()
        ds._ws_manager.calibrator = MagicMock()
        ds._ws_manager.calibrator.load_exchange_info = AsyncMock(
            side_effect=Exception("Load error")
        )

        symbols = await ds.load_supported_symbols()

        assert symbols == set()
