"""
TradingViewService 单元测试
"""
import pytest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import asyncio

from services.tradingview_service import TradingViewService
from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError


@pytest.fixture
def tradingview_service():
    """创建 TradingViewService 实例"""
    return TradingViewService()


class TestTradingViewServiceBasics:
    """基础功能测试"""

    def test_source_type(self, tradingview_service):
        """测试 source_type 属性"""
        assert tradingview_service.source_type == "tradingview"

    def test_convert_symbol_with_taker(self, tradingview_service):
        """测试符号转换 - /TAKER 格式"""
        result = tradingview_service.convert_symbol("BTC/TAKER")
        assert result == "BINANCE:BTCUSDT"

        result = tradingview_service.convert_symbol("ETH/TAKER")
        assert result == "BINANCE:ETHUSDT"

    def test_convert_symbol_binance_format(self, tradingview_service):
        """测试符号转换 - 币安格式（保持原样，不加前缀）"""
        result = tradingview_service.convert_symbol("BTCUSDT")
        assert result == "BTCUSDT"

        result = tradingview_service.convert_symbol("ETHUSDT")
        assert result == "ETHUSDT"

    def test_convert_symbol_lowercase(self, tradingview_service):
        """测试符号转换 - 小写转换"""
        result = tradingview_service.convert_symbol("btc/taker")
        assert result == "BINANCE:BTCUSDT"

        result = tradingview_service.convert_symbol("btcusdt")
        assert result == "BTCUSDT"

    def test_convert_symbol_other_formats(self, tradingview_service):
        """测试符号转换 - 其他格式（保持原样）"""
        result = tradingview_service.convert_symbol("BTC")
        assert result == "BTC"

        result = tradingview_service.convert_symbol("ETH")
        assert result == "ETH"

    @pytest.mark.asyncio
    async def test_supports_symbol_supported(self, tradingview_service):
        """测试 supports_symbol - 支持的符号"""
        # 设置支持的符号集合
        tradingview_service._supported_symbols = {"BTCUSDT", "ETHUSDT"}
        result = await tradingview_service.supports_symbol("BTCUSDT")
        assert result is True

        result = await tradingview_service.supports_symbol("ETHUSDT")
        assert result is True

    @pytest.mark.asyncio
    async def test_supports_symbol_unsupported(self, tradingview_service):
        """测试 supports_symbol - 不支持的符号"""
        # 设置支持的符号集合
        tradingview_service._supported_symbols = {"BTCUSDT", "ETHUSDT"}
        result = await tradingview_service.supports_symbol("UNKNOWNUSDT")
        assert result is False

    @pytest.mark.asyncio
    async def test_supports_symbol_with_exchange(self, tradingview_service):
        """测试 supports_symbol - 带交易所前缀"""
        # 设置支持的符号集合
        tradingview_service._supported_symbols = {"BTCUSDT", "ETHUSDT"}
        result = await tradingview_service.supports_symbol("BINANCE:BTCUSDT")
        assert result is True


class TestTradingViewServiceConvertInterval:
    """周期转换测试"""

    def test_convert_interval_minutes(self, tradingview_service):
        """测试周期转换 - 分钟级别"""
        assert tradingview_service._convert_interval("1m") == "1"
        assert tradingview_service._convert_interval("3m") == "3"
        assert tradingview_service._convert_interval("5m") == "5"
        assert tradingview_service._convert_interval("15m") == "15"
        assert tradingview_service._convert_interval("30m") == "30"

    def test_convert_interval_hours(self, tradingview_service):
        """测试周期转换 - 小时级别"""
        assert tradingview_service._convert_interval("1h") == "60"
        assert tradingview_service._convert_interval("2h") == "120"
        assert tradingview_service._convert_interval("4h") == "240"
        assert tradingview_service._convert_interval("6h") == "360"
        assert tradingview_service._convert_interval("8h") == "480"
        assert tradingview_service._convert_interval("12h") == "720"

    def test_convert_interval_days_weeks_months(self, tradingview_service):
        """测试周期转换 - 天、周、月级别"""
        assert tradingview_service._convert_interval("1d") == "D"
        assert tradingview_service._convert_interval("3d") == "3D"
        assert tradingview_service._convert_interval("1w") == "W"
        assert tradingview_service._convert_interval("1M") == "M"

    def test_convert_interval_invalid(self, tradingview_service):
        """测试周期转换 - 无效周期"""
        with pytest.raises(ValueError):
            tradingview_service._convert_interval("10m")

        with pytest.raises(ValueError):
            tradingview_service._convert_interval("invalid")


class TestTradingViewServiceGetCurrentPrice:
    """获取当前价格测试"""

    @pytest.mark.asyncio
    async def test_get_current_price_success(self, tradingview_service):
        """测试获取当前价格 - 成功"""
        # Mock 客户端
        mock_client = AsyncMock()
        mock_client.get_klines.return_value = [
            {
                'time': 1739184000,
                'open': 95000.0,
                'high': 96000.0,
                'low': 94500.0,
                'close': 95500.0,
                'volume': 1000.0
            }
        ]

        tradingview_service._client = mock_client

        # 调用方法
        price = await tradingview_service.get_current_price("BINANCE:BTCUSDT")

        # 验证结果
        assert price == Decimal("95500.0")
        mock_client.get_klines.assert_called_once_with(
            symbol="BINANCE:BTCUSDT",
            timeframe='1',
            range=1
        )

    @pytest.mark.asyncio
    async def test_get_current_price_empty_data(self, tradingview_service):
        """测试获取当前价格 - 空数据"""
        # Mock 客户端返回空数据
        mock_client = AsyncMock()
        mock_client.get_klines.return_value = []
        tradingview_service._client = mock_client

        # 调用方法并期望抛出异常（重试3次后）
        with pytest.raises(PriceDataUnavailableError):
            await tradingview_service.get_current_price("BINANCE:BTCUSDT")

        # 验证被调用了3次（重试次数）
        assert mock_client.get_klines.call_count == 3

    @pytest.mark.asyncio
    async def test_get_current_price_api_error(self, tradingview_service):
        """测试获取当前价格 - API 错误"""
        # Mock 客户端抛出异常
        mock_client = AsyncMock()
        mock_client.get_klines.side_effect = Exception("Network error")
        tradingview_service._client = mock_client

        # 调用方法并期望抛出异常（重试3次后）
        with pytest.raises(DataSourceAPIError):
            await tradingview_service.get_current_price("BINANCE:BTCUSDT")

        # 验证被调用了3次（重试次数）
        assert mock_client.get_klines.call_count == 3


class TestTradingViewServiceGetPrevKlineClosePrice:
    """获取前一根 K 线收盘价测试"""

    @pytest.mark.asyncio
    async def test_get_prev_kline_close_price_success(self, tradingview_service):
        """测试获取前一根 K 线收盘价 - 成功"""
        # Mock 客户端
        mock_client = AsyncMock()
        end_time = datetime(2025, 2, 10, 0, 0, tzinfo=timezone.utc)
        end_timestamp = int(end_time.timestamp())

        mock_client.get_klines.return_value = [
            {
                'time': end_timestamp - 7200,  # 2小时前（较早的数据在前）
                'open': 93500.0,
                'high': 94000.0,
                'low': 93000.0,
                'close': 93800.0,
                'volume': 400.0
            },
            {
                'time': end_timestamp - 3600,  # 1小时前（较晚的数据在后）
                'open': 94000.0,
                'high': 94500.0,
                'low': 93500.0,
                'close': 94200.0,
                'volume': 500.0
            }
        ]

        tradingview_service._client = mock_client

        # 调用方法
        price = await tradingview_service.get_prev_kline_close_price(
            "BINANCE:BTCUSDT",
            "1h",
            end_time
        )

        # 验证结果
        assert price == Decimal("94200.0")
        mock_client.get_klines.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_prev_kline_close_price_no_data(self, tradingview_service):
        """测试获取前一根 K 线收盘价 - 无数据"""
        # Mock 客户端返回空数据
        mock_client = AsyncMock()
        mock_client.get_klines.return_value = []
        tradingview_service._client = mock_client

        end_time = datetime(2025, 2, 10, 0, 0, tzinfo=timezone.utc)

        # 调用方法并期望抛出异常
        with pytest.raises(PriceDataUnavailableError):
            await tradingview_service.get_prev_kline_close_price(
                "BINANCE:BTCUSDT",
                "1h",
                end_time
            )

    @pytest.mark.asyncio
    async def test_get_prev_kline_close_price_after_time(self, tradingview_service):
        """测试获取前一根 K 线收盘价 - 所有数据都在 end_time 之后"""
        # Mock 客户端返回的数据都在 end_time 之后
        mock_client = AsyncMock()
        end_time = datetime(2025, 2, 10, 0, 0, tzinfo=timezone.utc)
        end_timestamp = int(end_time.timestamp())

        mock_client.get_klines.return_value = [
            {
                'time': end_timestamp + 3600,  # 1小时后
                'close': 94200.0
            }
        ]

        tradingview_service._client = mock_client

        # 调用方法并期望抛出异常
        with pytest.raises(PriceDataUnavailableError):
            await tradingview_service.get_prev_kline_close_price(
                "BINANCE:BTCUSDT",
                "1h",
                end_time
            )


class TestTradingViewServiceGetKlines:
    """获取 K 线数据测试"""

    @pytest.mark.asyncio
    async def test_get_klines_success(self, tradingview_service):
        """测试获取 K 线数据 - 成功"""
        # Mock 客户端
        mock_client = AsyncMock()
        mock_client.get_klines.return_value = [
            {
                'time': 1739184000,
                'open': 94000.0,
                'high': 95000.0,
                'low': 93500.0,
                'close': 94500.0,
                'volume': 1000.0
            },
            {
                'time': 1739187600,
                'open': 94500.0,
                'high': 95500.0,
                'low': 94000.0,
                'close': 95000.0,
                'volume': 1200.0
            }
        ]

        tradingview_service._client = mock_client

        # 调用方法
        klines = await tradingview_service.get_klines(
            "BINANCE:BTCUSDT",
            "1h",
            limit=2
        )

        # 验证结果
        assert len(klines) == 2
        assert klines[0]['open'] == "94000.0"
        assert klines[0]['close'] == "94500.0"
        assert klines[1]['open'] == "94500.0"
        assert klines[1]['close'] == "95000.0"
        assert 'open_time' in klines[0]
        assert 'close_time' in klines[0]
        assert klines[0]['volume'] == "1000.0"

    @pytest.mark.asyncio
    async def test_get_klines_empty_data(self, tradingview_service):
        """测试获取 K 线数据 - 空数据"""
        # Mock 客户端返回空数据
        mock_client = AsyncMock()
        mock_client.get_klines.return_value = []
        tradingview_service._client = mock_client

        # 调用方法
        klines = await tradingview_service.get_klines(
            "BINANCE:BTCUSDT",
            "1h"
        )

        # 验证结果
        assert klines == []

    @pytest.mark.asyncio
    async def test_get_klines_with_time_range(self, tradingview_service):
        """测试获取 K 线数据 - 带时间范围"""
        # Mock 客户端
        mock_client = AsyncMock()
        start_time = datetime(2025, 2, 9, 0, 0, tzinfo=timezone.utc)
        end_time = datetime(2025, 2, 10, 0, 0, tzinfo=timezone.utc)

        start_timestamp = int(start_time.timestamp())
        end_timestamp = int(end_time.timestamp())

        mock_client.get_klines.return_value = [
            {
                'time': start_timestamp + 3600,
                'open': 94000.0,
                'high': 95000.0,
                'low': 93500.0,
                'close': 94500.0,
                'volume': 1000.0
            },
            {
                'time': end_timestamp - 3600,
                'open': 94500.0,
                'high': 95500.0,
                'low': 94000.0,
                'close': 95000.0,
                'volume': 1200.0
            },
            {
                'time': end_timestamp + 3600,  # 在 end_time 之后，应该被过滤
                'open': 95000.0,
                'high': 96000.0,
                'low': 94500.0,
                'close': 95500.0,
                'volume': 1300.0
            }
        ]

        tradingview_service._client = mock_client

        # 调用方法
        klines = await tradingview_service.get_klines(
            "BINANCE:BTCUSDT",
            "1h",
            limit=10,
            start_time=start_time,
            end_time=end_time
        )

        # 验证结果 - 应该过滤掉 end_time 之后的数据
        assert len(klines) == 2

    @pytest.mark.asyncio
    async def test_get_klines_limit(self, tradingview_service):
        """测试获取 K 线数据 - 限制数量"""
        # Mock 客户端返回多根 K 线
        mock_client = AsyncMock()
        mock_client.get_klines.return_value = [
            {
                'time': 1739184000 + i * 3600,
                'open': 94000.0 + i * 100,
                'high': 95000.0 + i * 100,
                'low': 93500.0 + i * 100,
                'close': 94500.0 + i * 100,
                'volume': 1000.0
            }
            for i in range(10)
        ]

        tradingview_service._client = mock_client

        # 调用方法，限制数量为 5
        klines = await tradingview_service.get_klines(
            "BINANCE:BTCUSDT",
            "1h",
            limit=5
        )

        # 验证结果 - 只返回 5 根
        assert len(klines) == 5

    @pytest.mark.asyncio
    async def test_get_klines_returns_latest_klines(self, tradingview_service):
        """测试获取 K 线数据 - 返回最新的K线（而非最早的）

        此测试验证修复：当API返回20根K线但只需要10根时，
        应该返回最新的10根，而不是最早的10根。
        """
        # Mock 客户端返回20根 K 线（模拟实际场景：请求limit*2=20根）
        mock_client = AsyncMock()
        base_time = 1739184000
        mock_client.get_klines.return_value = [
            {
                'time': base_time + i * 3600,
                'open': 94000.0 + i * 100,  # 最早的K线 open=94000.0
                'high': 95000.0 + i * 100,
                'low': 93500.0 + i * 100,
                'close': 94500.0 + i * 100,
                'volume': 1000.0
            }
            for i in range(20)  # i从0到19，最新的K线 open=94000.0 + 19*100 = 95900.0
        ]

        tradingview_service._client = mock_client

        # 调用方法，限制数量为 10
        klines = await tradingview_service.get_klines(
            "BINANCE:BTCUSDT",
            "1h",
            limit=10
        )

        # 验证结果 - 返回10根K线
        assert len(klines) == 10

        # 关键验证：返回的应该是最新的10根K线（i=10到i=19）
        # i=10: open = 94000.0 + 10*100 = 95000.0 (返回的第一根)
        # i=19: open = 94000.0 + 19*100 = 95900.0 (返回的最后一根，最新的)
        # 如果是旧的逻辑（取最早的10根i=0到i=9），第一根open应该是94000.0
        assert klines[0]['open'] == "95000.0", f"Expected first open to be 95000.0 (latest 10th), got {klines[0]['open']}"
        assert klines[-1]['open'] == "95900.0", f"Expected last open to be 95900.0 (latest), got {klines[-1]['open']}"

        # 验证时间戳也是最新的
        # kline['time']是秒级时间戳，open_time是毫秒级 = time * 1000
        # i=10: time = base_time + 10 * 3600, open_time = (base_time + 36000) * 1000
        expected_first_time = int((base_time + 10 * 3600) * 1000)  # i=10
        expected_last_time = int((base_time + 19 * 3600) * 1000)   # i=19
        actual_first_time = int(klines[0]['open_time'])
        actual_last_time = int(klines[-1]['open_time'])
        assert actual_first_time == expected_first_time, f"Expected first open_time {expected_first_time}, got {actual_first_time}"
        assert actual_last_time == expected_last_time, f"Expected last open_time {expected_last_time}, got {actual_last_time}"


class TestTradingViewServiceClose:
    """关闭服务测试"""

    @pytest.mark.asyncio
    async def test_close(self, tradingview_service):
        """测试关闭服务"""
        # Mock 客户端
        mock_client = AsyncMock()
        tradingview_service._client = mock_client

        # 调用关闭方法
        await tradingview_service.close()

        # 验证客户端被关闭
        mock_client.end.assert_called_once()
        assert tradingview_service._client is None

    @pytest.mark.asyncio
    async def test_close_no_client(self, tradingview_service):
        """测试关闭服务 - 没有客户端"""
        # 不设置客户端
        tradingview_service._client = None

        # 调用关闭方法 - 不应该抛出异常
        await tradingview_service.close()
        assert tradingview_service._client is None


class TestTradingViewServiceEnsureClient:
    """客户端初始化测试"""

    @pytest.mark.asyncio
    async def test_ensure_client_not_initialized(self, tradingview_service):
        """测试确保客户端 - 未初始化"""
        # 模拟 TradingViewClient
        with patch('services.tradingview_service.TradingViewClient') as MockClient:
            mock_client_instance = AsyncMock()
            mock_client_instance.start.return_value = mock_client_instance
            MockClient.return_value = mock_client_instance

            # 调用方法
            client = await tradingview_service._ensure_client()

            # 验证结果
            assert client == mock_client_instance
            MockClient.assert_called_once()
            mock_client_instance.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_ensure_client_already_initialized(self, tradingview_service):
        """测试确保客户端 - 已初始化"""
        # 设置客户端
        mock_client = AsyncMock()
        tradingview_service._client = mock_client

        # 调用方法
        client = await tradingview_service._ensure_client()

        # 验证结果 - 应该返回已存在的客户端
        assert client == mock_client
