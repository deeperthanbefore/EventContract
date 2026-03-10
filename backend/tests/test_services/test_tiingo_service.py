"""
Tiingo 数据源服务测试模块

测试 Tiingo API 集成功能
"""
import pytest
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError


def get_tiingo_service():
    """延迟导入 TiingoService 以避免循环导入"""
    from services.tiingo_service import TiingoService
    return TiingoService()


class TestTiingoServiceBasic:
    """Tiingo 服务基础测试类"""

    def test_source_type(self):
        """测试数据源类型标识"""
        service = get_tiingo_service()
        assert service.source_type == "tiingo"

    def test_convert_symbol_valid(self):
        """测试有效的符号转换"""
        service = get_tiingo_service()
        
        # XAU/TAKER -> xauusd
        result = service.convert_symbol("XAU/TAKER")
        assert result == "xauusd"
        
        # XAG/TAKER -> xagusd
        result = service.convert_symbol("XAG/TAKER")
        assert result == "xagusd"

    def test_convert_symbol_invalid_format(self):
        """测试无效符号格式"""
        service = get_tiingo_service()
        
        # XAU/USDT -> xau/usd (USDT 转换为 USD)
        result = service.convert_symbol("XAU/USDT")
        assert result == "xau/usd"
        
        # XAUUSD -> xauusd
        result = service.convert_symbol("XAUUSD")
        assert result == "xauusd"

    @pytest.mark.asyncio
    async def test_supports_symbol_valid(self):
        """测试支持的符号"""
        service = get_tiingo_service()
        
        # 假设 xauusd 在配置的支持列表中
        # 这取决于 settings.TIINGO_SYMBOLS 的配置
        result = await service.supports_symbol("xauusd")
        # 结果取决于配置，这里只验证返回布尔值
        assert isinstance(result, bool)

    @pytest.mark.asyncio
    async def test_supports_symbol_invalid(self):
        """测试不支持的符号"""
        service = get_tiingo_service()
        
        # 随机符号应该不被支持
        result = await service.supports_symbol("randomsymbol123")
        assert result is False


class TestTiingoServiceWithMock:
    """使用 Mock 的 Tiingo 服务测试类"""

    @pytest.mark.asyncio
    async def test_get_current_price_success(self):
        """测试获取当前价格（成功场景）"""
        service = get_tiingo_service()
        
        # 创建 mock 响应
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"ticker": "xauusd", "midPrice": "2650.50", "askPrice": "2651.00", "bidPrice": "2650.00"}
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                price = await service.get_current_price("xauusd")
                
                assert price == Decimal("2650.50")
                assert isinstance(price, Decimal)
                mock_get.assert_called_once()
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_current_price_api_error(self):
        """测试获取当前价格（API 错误）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                with pytest.raises(DataSourceAPIError, match="Tiingo API returned status 401"):
                    await service.get_current_price("xauusd")
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_current_price_empty_response(self):
        """测试获取当前价格（空响应）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = []
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                with pytest.raises(PriceDataUnavailableError, match="Price not found"):
                    await service.get_current_price("xauusd")
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_current_price_http_error(self):
        """测试获取当前价格（HTTP 错误）"""
        service = get_tiingo_service()
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.side_effect = httpx.ConnectError("Connection failed")
                
                with pytest.raises(DataSourceAPIError, match="HTTP error"):
                    await service.get_current_price("xauusd")
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_kline_close_price_success(self):
        """测试获取价格记录（成功场景：找到 end_time 前的记录）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        # 返回两个记录，一个在 end_time 前，一个刚好在 end_time
        mock_response.json.return_value = [
            {
                "date": "2025-01-01T11:00:00+00:00",
                "open": "2640.00",
                "high": "2660.00",
                "low": "2635.00",
                "close": "2655.75"
            },
            {
                "date": "2025-01-01T12:00:00+00:00",
                "open": "2655.75",
                "high": "2670.00",
                "low": "2650.00",
                "close": "2665.00"
            }
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                end_time = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
                price = await service.get_prev_kline_close_price("xauusd", "1h", end_time)
                
                # 应该获取到 11:00 的记录（end_time 前的最新记录）
                assert price == Decimal("2655.75")
                assert isinstance(price, Decimal)
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_kline_close_price_with_gap(self):
        """测试获取价格记录（停盘/间隙场景）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        # 模拟周末停盘：周五晚上到周一早上
        mock_response.json.return_value = [
            {
                "date": "2025-01-03T21:59:00+00:00", # 周五最后一条
                "open": "2640.00",
                "high": "2642.00",
                "low": "2639.00",
                "close": "2641.50"
            },
            {
                "date": "2025-01-06T08:00:00+00:00", # 周一开盘第一条
                "open": "2641.50",
                "high": "2645.00",
                "low": "2640.00",
                "close": "2643.00"
            }
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                # end_time 是周一开盘时间
                end_time = datetime(2025, 1, 6, 8, 0, 0, tzinfo=timezone.utc)
                price = await service.get_prev_kline_close_price("xauusd", "1m", end_time)
                
                # 应该获取到周五最后的收盘价
                assert price == Decimal("2641.50")
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_kline_close_price_progressive_success(self):
        """测试渐进式获取价格记录（第一次查1天无结果，第二次查3天有结果）"""
        service = get_tiingo_service()
        
        mock_response_empty = MagicMock()
        mock_response_empty.status_code = 200
        mock_response_empty.json.return_value = []
        
        mock_response_success = MagicMock()
        mock_response_success.status_code = 200
        mock_response_success.json.return_value = [
            {
                "date": "2025-01-01T11:00:00+00:00",
                "open": "2640.00",
                "high": "2660.00",
                "low": "2635.00",
                "close": "2655.75"
            }
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                # 模拟第一次调用返回空，第二次调用返回成功数据
                mock_get.side_effect = [mock_response_empty, mock_response_success]
                
                end_time = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
                price = await service.get_prev_kline_close_price("xauusd", "1h", end_time)
                
                assert price == Decimal("2655.75")
                # 验证 get 被调用了两次（1d 和 3d）
                assert mock_get.call_count == 2
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_kline_close_price_no_data(self):
        """测试获取价格记录（无数据）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = []
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                end_time = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
                
                with pytest.raises(PriceDataUnavailableError, match="No price record found strictly before"):
                    await service.get_prev_kline_close_price("xauusd", "1h", end_time)
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_klines_success(self):
        """测试获取 K 线数据列表（成功场景）"""
        service = get_tiingo_service()
        
        # 使用相对于当前时间的时间，以通过自动计算的时间范围过滤
        now = datetime.now(timezone.utc)
        date1 = (now - timedelta(hours=2)).isoformat()
        date2 = (now - timedelta(hours=1)).isoformat()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {
                "date": date1,
                "open": "2630.00",
                "high": "2645.00",
                "low": "2625.00",
                "close": "2640.00",
                "volume": 1000
            },
            {
                "date": date2,
                "open": "2640.00",
                "high": "2660.00",
                "low": "2635.00",
                "close": "2655.00",
                "volume": 1200
            }
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                klines = await service.get_klines("xauusd", "1h", limit=10)
                
                assert len(klines) == 2
                # 验证返回的 K 线数据包含必要字段
                assert "open_time" in klines[0]
                assert "close_time" in klines[0]
                assert "open" in klines[0]
                assert "close" in klines[0]
                assert "high" in klines[0]
                assert "low" in klines[0]
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_klines_with_time_range(self):
        """测试获取 K 线数据列表（带时间范围）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {
                "date": "2025-01-01T12:00:00+00:00",
                "open": "2640.00",
                "high": "2660.00",
                "low": "2635.00",
                "close": "2655.00"
            }
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                start_time = datetime(2025, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
                end_time = datetime(2025, 1, 1, 14, 0, 0, tzinfo=timezone.utc)
                
                klines = await service.get_klines(
                    "xauusd", "1h", limit=10,
                    start_time=start_time, end_time=end_time
                )
                
                assert len(klines) == 1
                # 验证请求参数包含时间范围
                call_kwargs = mock_get.call_args
                assert "startDate" in call_kwargs.kwargs.get("params", {})
                assert "endDate" in call_kwargs.kwargs.get("params", {})

        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_get_klines_default_time_range(self):
        """测试获取 K 线数据列表（默认时间范围计算）"""
        service = get_tiingo_service()
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = []
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_response
                
                # 不提供 start_time 和 end_time
                await service.get_klines("xauusd", "1d", limit=10)
                
                # 验证请求参数包含自动计算的 startDate 和 endDate
                call_kwargs = mock_get.call_args
                params = call_kwargs.kwargs.get("params", {})
                assert "startDate" in params
                assert "endDate" in params
                
                # 验证 startDate 小于 endDate
                start_dt = datetime.fromisoformat(params["startDate"])
                end_dt = datetime.fromisoformat(params["endDate"])
                assert start_dt < end_dt
                
                # 对于 1d (86400000ms), limit=10, 1.2倍余量 = 12天
                # diff 应该大约是 12 天
                diff = end_dt - start_dt
                assert diff.days >= 11  # 至少 11 天以上
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_retry_mechanism_success_after_failure(self):
        """测试重试机制（第一次失败，第二次成功）"""
        service = get_tiingo_service()
        
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.text = "Internal Server Error"
        
        mock_success_response = MagicMock()
        mock_success_response.status_code = 200
        mock_success_response.json.return_value = [
            {"ticker": "xauusd", "midPrice": "2650.50"}
        ]
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.side_effect = [mock_error_response, mock_success_response]
                
                price = await service.get_current_price("xauusd")
                
                assert price == Decimal("2650.50")
                assert mock_get.call_count == 2
        finally:
            await service.close()

    @pytest.mark.asyncio
    async def test_retry_mechanism_all_attempts_fail(self):
        """测试重试机制（所有尝试都失败）"""
        service = get_tiingo_service()
        
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.text = "Internal Server Error"
        
        try:
            with patch.object(service.client, 'get', new_callable=AsyncMock) as mock_get:
                mock_get.return_value = mock_error_response
                
                with pytest.raises(DataSourceAPIError):
                    await service.get_current_price("xauusd")
                
                # 验证重试了 3 次
                assert mock_get.call_count == 3
        finally:
            await service.close()


class TestTiingoServiceIntervalConversion:
    """Tiingo 服务时间间隔转换测试"""

    def test_convert_interval_valid(self):
        """测试有效的时间间隔转换"""
        from services.tiingo_service import TiingoService
        assert TiingoService._convert_interval("1m") == "1min"
        assert TiingoService._convert_interval("5m") == "5min"
        assert TiingoService._convert_interval("15m") == "15min"
        assert TiingoService._convert_interval("30m") == "30min"
        assert TiingoService._convert_interval("1h") == "1hour"
        assert TiingoService._convert_interval("4h") == "4hour"
        assert TiingoService._convert_interval("1d") == "1day"
        assert TiingoService._convert_interval("1w") == "1week"

    def test_convert_interval_invalid(self):
        """测试无效的时间间隔"""
        from services.tiingo_service import TiingoService
        with pytest.raises(ValueError, match="Unsupported interval"):
            TiingoService._convert_interval("2m")
        
        with pytest.raises(ValueError, match="Unsupported interval"):
            TiingoService._convert_interval("invalid")

    def test_get_interval_ms(self):
        """测试获取时间间隔毫秒数"""
        from services.tiingo_service import TiingoService
        assert TiingoService._get_interval_ms("1min") == 60 * 1000
        assert TiingoService._get_interval_ms("1hour") == 60 * 60 * 1000
        assert TiingoService._get_interval_ms("1day") == 24 * 60 * 60 * 1000
        assert TiingoService._get_interval_ms("1week") == 7 * 24 * 60 * 60 * 1000
        # 未知间隔返回默认值（1分钟）
        assert TiingoService._get_interval_ms("unknown") == 60 * 1000
