"""
Tests for Precision Calibrator Module

测试精度校准器的功能：
- 从币安 API 加载交易对精度信息
- 根据精度四舍五入价格
- 缓存管理

需求：27.1-27.10
"""

import asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from hypothesis import given, strategies as st, settings, assume

from binance_ws import PrecisionCalibrator

# 创建全局实例用于测试
precision_calibrator = PrecisionCalibrator()


def calibrate_price(symbol: str, price: Decimal) -> Decimal:
    """全局便捷函数：校准价格"""
    return precision_calibrator.calibrate_price(symbol, price)


async def load_exchange_info() -> None:
    """全局便捷函数：加载交易对信息"""
    await precision_calibrator.load_exchange_info()


class TestPrecisionCalibrator:
    """精度校准器单元测试。"""

    def setup_method(self):
        """每个测试方法前重置校准器状态。"""
        self.calibrator = PrecisionCalibrator()

    def teardown_method(self):
        """每个测试方法后清理资源。"""
        # 重置全局实例的缓存
        precision_calibrator._precision_cache.clear()
        precision_calibrator._cache_loaded_at = None

    # ==================== tick_size_to_precision 测试 ====================

    def test_tick_size_to_precision_two_decimals(self):
        """测试 tickSize 0.01 转换为精度 2。"""
        assert PrecisionCalibrator._tick_size_to_precision("0.01") == 2

    def test_tick_size_to_precision_six_decimals(self):
        """测试 tickSize 0.000001 转换为精度 6。"""
        assert PrecisionCalibrator._tick_size_to_precision("0.000001") == 6

    def test_tick_size_to_precision_with_trailing_zeros(self):
        """测试带尾部零的 tickSize（如 0.00000100）。"""
        assert PrecisionCalibrator._tick_size_to_precision("0.00000100") == 6

    def test_tick_size_to_precision_integer(self):
        """测试整数 tickSize。"""
        assert PrecisionCalibrator._tick_size_to_precision("1") == 0
        assert PrecisionCalibrator._tick_size_to_precision("10") == 0

    def test_tick_size_to_precision_eight_decimals(self):
        """测试 8 位小数精度。"""
        assert PrecisionCalibrator._tick_size_to_precision("0.00000001") == 8

    def test_tick_size_to_precision_invalid_format(self):
        """测试无效格式的 tickSize 返回默认精度 8。"""
        assert PrecisionCalibrator._tick_size_to_precision("invalid") == 8
        assert PrecisionCalibrator._tick_size_to_precision("") == 8
        assert PrecisionCalibrator._tick_size_to_precision("abc123") == 8

    def test_tick_size_to_precision_exponent_gt_zero(self):
        """测试 tickSize 转换时 exponent >= 0 的情况。"""
        # 测试 Decimal(0.0) 应该触发 exponent >= 0 的条件
        result = PrecisionCalibrator._tick_size_to_precision("0.0")
        assert result == 0
        
        result = PrecisionCalibrator._tick_size_to_precision("0")
        assert result == 0

    # ==================== round_to_precision 测试 ====================

    def test_round_to_precision_two_decimals(self):
        """测试四舍五入到 2 位小数。"""
        result = PrecisionCalibrator._round_to_precision(
            Decimal("94567.12345"), 2
        )
        assert result == Decimal("94567.12")

    def test_round_to_precision_round_up(self):
        """测试四舍五入（进位）。"""
        result = PrecisionCalibrator._round_to_precision(
            Decimal("94567.125"), 2
        )
        assert result == Decimal("94567.13")

    def test_round_to_precision_round_down(self):
        """测试四舍五入（舍去）。"""
        result = PrecisionCalibrator._round_to_precision(
            Decimal("94567.124"), 2
        )
        assert result == Decimal("94567.12")

    def test_round_to_precision_zero_decimals(self):
        """测试四舍五入到整数。"""
        result = PrecisionCalibrator._round_to_precision(
            Decimal("94567.5"), 0
        )
        assert result == Decimal("94568")

    def test_round_to_precision_eight_decimals(self):
        """测试四舍五入到 8 位小数。"""
        result = PrecisionCalibrator._round_to_precision(
            Decimal("0.123456789"), 8
        )
        assert result == Decimal("0.12345679")

    # ==================== extract_precision 测试 ====================

    def test_extract_precision_from_price_precision(self):
        """测试从 pricePrecision 字段提取精度。"""
        symbol_info = {
            "symbol": "BTCUSDT",
            "pricePrecision": 2,
        }
        assert self.calibrator._extract_precision(symbol_info) == 2

    def test_extract_precision_from_price_filter(self):
        """测试从 PRICE_FILTER 提取精度。"""
        symbol_info = {
            "symbol": "ETHUSDT",
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
                {"filterType": "LOT_SIZE", "stepSize": "0.001"},
            ],
        }
        assert self.calibrator._extract_precision(symbol_info) == 2

    def test_extract_precision_price_precision_priority(self):
        """测试 pricePrecision 优先于 PRICE_FILTER。"""
        symbol_info = {
            "symbol": "BTCUSDT",
            "pricePrecision": 4,
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
            ],
        }
        # pricePrecision 应该优先
        assert self.calibrator._extract_precision(symbol_info) == 4

    def test_extract_precision_no_precision_info(self):
        """测试没有精度信息时返回 None。"""
        symbol_info = {
            "symbol": "BTCUSDT",
            "filters": [
                {"filterType": "LOT_SIZE", "stepSize": "0.001"},
            ],
        }
        assert self.calibrator._extract_precision(symbol_info) is None

    # ==================== get_precision 测试 ====================

    def test_get_precision_cached_binance_symbol(self):
        """测试获取已缓存的币安符号精度。"""
        self.calibrator._precision_cache["BTCUSDT"] = 2
        assert self.calibrator.get_precision("BTCUSDT") == 2

    def test_get_precision_cached_platform_symbol(self):
        """测试使用平台符号获取已缓存的精度。"""
        self.calibrator._precision_cache["BTCUSDT"] = 2
        assert self.calibrator.get_precision("BTC/TAKER") == 2

    def test_get_precision_not_cached(self):
        """测试未缓存时返回默认精度。"""
        assert self.calibrator.get_precision("UNKNOWN") == 8

    def test_get_precision_case_insensitive(self):
        """测试符号大小写不敏感。"""
        self.calibrator._precision_cache["BTCUSDT"] = 2
        assert self.calibrator.get_precision("btcusdt") == 2

    # ==================== calibrate_price 测试 ====================

    def test_calibrate_price_with_cached_precision(self):
        """测试使用缓存精度校准价格。"""
        self.calibrator._precision_cache["BTCUSDT"] = 2
        result = self.calibrator.calibrate_price("BTCUSDT", Decimal("94567.12345"))
        assert result == Decimal("94567.12")

    def test_calibrate_price_with_platform_symbol(self):
        """测试使用平台符号校准价格。"""
        self.calibrator._precision_cache["BTCUSDT"] = 2
        result = self.calibrator.calibrate_price("BTC/TAKER", Decimal("94567.12345"))
        assert result == Decimal("94567.12")

    def test_calibrate_price_default_precision(self):
        """测试使用默认精度校准价格。"""
        result = self.calibrator.calibrate_price("UNKNOWN", Decimal("0.123456789"))
        assert result == Decimal("0.12345679")  # 默认 8 位精度

    # ==================== is_cache_expired 测试 ====================

    def test_is_cache_expired_no_cache(self):
        """测试没有缓存时返回 True。"""
        assert self.calibrator._is_cache_expired() is True

    def test_is_cache_expired_fresh_cache(self):
        """测试新鲜缓存返回 False。"""
        self.calibrator._cache_loaded_at = datetime.now(timezone.utc)
        assert self.calibrator._is_cache_expired() is False

    def test_is_cache_expired_old_cache(self):
        """测试过期缓存返回 True。"""
        # 设置缓存时间为 25 小时前
        self.calibrator._cache_loaded_at = datetime.now(timezone.utc) - timedelta(hours=25)
        assert self.calibrator._is_cache_expired() is True

    # ==================== is_symbol_cached 测试 ====================

    def test_is_symbol_cached_true(self):
        """测试已缓存的符号。"""
        self.calibrator._precision_cache["BTCUSDT"] = 2
        assert self.calibrator.is_symbol_cached("BTCUSDT") is True
        assert self.calibrator.is_symbol_cached("BTC/TAKER") is True

    def test_is_symbol_cached_false(self):
        """测试未缓存的符号。"""
        assert self.calibrator.is_symbol_cached("UNKNOWN") is False


class TestPrecisionCalibratorAsync:
    """精度校准器异步测试。"""

    @pytest.fixture
    def calibrator(self):
        """创建测试用的校准器实例。"""
        return PrecisionCalibrator()

    @pytest.mark.asyncio
    async def test_get_http_client_and_close(self):
        """测试获取和关闭 HTTP 客户端。"""
        calibrator = PrecisionCalibrator()
        
        # 获取客户端
        client1 = await calibrator._get_http_client()
        assert client1 is not None
        
        # 再次获取应该返回同一个客户端
        client2 = await calibrator._get_http_client()
        assert client1 is client2
        
        # 关闭客户端
        await calibrator.close()
        assert calibrator._http_client is None
        
        # 再次获取应该创建新客户端
        client3 = await calibrator._get_http_client()
        assert client3 is not None
        assert client3 is not client1
        
        # 清理
        await calibrator.close()
    
    @pytest.mark.asyncio
    async def test_ensure_loaded_and_refresh_cache(self):
        """测试 ensure_loaded 和 refresh_cache 方法。"""
        calibrator = PrecisionCalibrator()
        
        # 模拟 load_exchange_info 方法
        original_load = calibrator.load_exchange_info
        mock_load = AsyncMock()
        
        async def mock_load_wrapper():
            mock_load()
            # 更新缓存加载时间，避免缓存过期
            calibrator._cache_loaded_at = datetime.now(timezone.utc)
            # 添加一些缓存数据
            calibrator._precision_cache["BTCUSDT"] = 2
        
        calibrator.load_exchange_info = mock_load_wrapper
        
        # 第一次调用 ensure_loaded 应该调用 load_exchange_info
        await calibrator.ensure_loaded()
        mock_load.assert_called_once()
        
        # 第二次调用 ensure_loaded 不应该调用 load_exchange_info（缓存未过期）
        mock_load.reset_mock()
        await calibrator.ensure_loaded()
        mock_load.assert_not_called()
        
        # 调用 refresh_cache 应该调用 load_exchange_info
        mock_load.reset_mock()
        await calibrator.refresh_cache()
        mock_load.assert_called_once()
        
        # 恢复原方法
        calibrator.load_exchange_info = original_load

    @pytest.fixture
    def mock_exchange_info_response(self):
        """模拟币安 exchangeInfo API 响应。"""
        return {
            "symbols": [
                {
                    "symbol": "BTCUSDT",
                    "pricePrecision": 2,
                    "filters": [
                        {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
                    ],
                },
                {
                    "symbol": "ETHUSDT",
                    "pricePrecision": 2,
                    "filters": [
                        {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
                    ],
                },
                {
                    "symbol": "DOGEUSDT",
                    "filters": [
                        {"filterType": "PRICE_FILTER", "tickSize": "0.00001"},
                    ],
                },
                {
                    "symbol": "BTCEUR",  # 非 USDT 交易对，应被忽略
                    "pricePrecision": 2,
                },
            ]
        }

    @pytest.mark.asyncio
    async def test_load_exchange_info_success(
        self, calibrator, mock_exchange_info_response
    ):
        """测试成功加载交易对信息。"""
        mock_response = MagicMock()
        mock_response.json.return_value = mock_exchange_info_response
        mock_response.raise_for_status = MagicMock()

        with patch.object(
            calibrator, "_get_http_client"
        ) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            await calibrator.load_exchange_info()

            # 验证缓存
            assert calibrator.cached_symbols_count == 3  # BTCUSDT, ETHUSDT, DOGEUSDT
            assert calibrator.get_precision("BTCUSDT") == 2
            assert calibrator.get_precision("ETHUSDT") == 2
            assert calibrator.get_precision("DOGEUSDT") == 5
            assert calibrator.cache_loaded_at is not None

            # 验证非 USDT 交易对未被缓存
            assert not calibrator.is_symbol_cached("BTCEUR")

    @pytest.mark.asyncio
    async def test_load_exchange_info_http_error(self, calibrator):
        """测试 HTTP 错误处理。"""
        import httpx

        with patch.object(
            calibrator, "_get_http_client"
        ) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(
                side_effect=httpx.HTTPStatusError(
                    "Server Error",
                    request=MagicMock(),
                    response=MagicMock(status_code=500),
                )
            )
            mock_get_client.return_value = mock_client

            with pytest.raises(httpx.HTTPStatusError):
                await calibrator.load_exchange_info()

    @pytest.mark.asyncio
    async def test_ensure_loaded_empty_cache(
        self, calibrator, mock_exchange_info_response
    ):
        """测试空缓存时 ensure_loaded 会加载数据。"""
        mock_response = MagicMock()
        mock_response.json.return_value = mock_exchange_info_response
        mock_response.raise_for_status = MagicMock()

        with patch.object(
            calibrator, "_get_http_client"
        ) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            await calibrator.ensure_loaded()

            assert calibrator.cached_symbols_count > 0

    @pytest.mark.asyncio
    async def test_ensure_loaded_fresh_cache(self, calibrator):
        """测试新鲜缓存时 ensure_loaded 不会重新加载。"""
        # 预设缓存
        calibrator._precision_cache["BTCUSDT"] = 2
        calibrator._cache_loaded_at = datetime.now(timezone.utc)

        with patch.object(calibrator, "load_exchange_info") as mock_load:
            await calibrator.ensure_loaded()
            mock_load.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_precision_async_cached(self, calibrator):
        """测试异步获取已缓存的精度。"""
        calibrator._precision_cache["BTCUSDT"] = 2

        result = await calibrator.get_precision_async("BTCUSDT")
        assert result == 2

    @pytest.mark.asyncio
    async def test_get_precision_async_not_cached(
        self, calibrator, mock_exchange_info_response
    ):
        """测试异步获取未缓存的精度会触发重新加载。"""
        mock_response = MagicMock()
        mock_response.json.return_value = mock_exchange_info_response
        mock_response.raise_for_status = MagicMock()

        with patch.object(
            calibrator, "_get_http_client"
        ) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            result = await calibrator.get_precision_async("BTCUSDT")
            assert result == 2

    @pytest.mark.asyncio
    async def test_get_precision_async_load_failure(self, calibrator):
        """测试加载失败时返回默认精度。"""
        with patch.object(
            calibrator, "_get_http_client"
        ) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(side_effect=Exception("Network error"))
            mock_get_client.return_value = mock_client

            result = await calibrator.get_precision_async("UNKNOWN")
            assert result == 8  # 默认精度

    @pytest.mark.asyncio
    async def test_calibrate_price_async(
        self, calibrator, mock_exchange_info_response
    ):
        """测试异步校准价格。"""
        calibrator._precision_cache["BTCUSDT"] = 2

        result = await calibrator.calibrate_price_async(
            "BTCUSDT", Decimal("94567.12345")
        )
        assert result == Decimal("94567.12")

    @pytest.mark.asyncio
    async def test_close_http_client(self, calibrator):
        """测试关闭 HTTP 客户端。"""
        # 创建一个 mock 客户端
        mock_client = AsyncMock()
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        calibrator._http_client = mock_client

        await calibrator.close()

        mock_client.aclose.assert_called_once()
        assert calibrator._http_client is None


class TestGlobalFunctions:
    """测试全局便捷函数。"""

    def teardown_method(self):
        """每个测试方法后清理资源。"""
        precision_calibrator._precision_cache.clear()
        precision_calibrator._cache_loaded_at = None

    def test_calibrate_price_function(self):
        """测试全局 calibrate_price 函数。"""
        precision_calibrator._precision_cache["BTCUSDT"] = 2

        result = calibrate_price("BTCUSDT", Decimal("94567.12345"))
        assert result == Decimal("94567.12")

    @pytest.mark.asyncio
    async def test_load_exchange_info_function(self):
        """测试全局 load_exchange_info 函数。"""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "symbols": [
                {"symbol": "BTCUSDT", "pricePrecision": 2},
            ]
        }
        mock_response.raise_for_status = MagicMock()

        with patch.object(
            precision_calibrator, "_get_http_client"
        ) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            await load_exchange_info()

            assert precision_calibrator.cached_symbols_count == 1


# =============================================================================
# 属性测试策略（Strategies）
# =============================================================================

# 生成有效的价格（正数 Decimal，范围从 0.00000001 到 1000000）
valid_price = st.decimals(
    min_value=Decimal("0.00000001"),
    max_value=Decimal("1000000"),
    allow_nan=False,
    allow_infinity=False,
    places=10,
).filter(lambda x: x > 0)

# 生成有效的精度（0-8 位小数）
valid_precision = st.integers(min_value=0, max_value=8)


# =============================================================================
# 属性测试：价格精度校准
# Feature: managed-market-price-engine, Property 5: 价格精度校准
# =============================================================================

class TestPrecisionCalibratorProperties:
    """
    属性测试：价格精度校准

    **Feature: managed-market-price-engine, Property 5: 价格精度校准**
    **Validates: Requirements 27.6**

    对于任意价格和精度设置，校准后的价格小数位数应等于指定精度，
    且校准后的价格应是最接近原始价格的符合精度的值。
    """

    @given(price=valid_price, precision=valid_precision)
    @settings(max_examples=100)
    def test_calibrated_price_has_correct_precision(
        self, price: Decimal, precision: int
    ):
        """
        属性测试：校准后的价格小数位数应等于指定精度

        **Feature: managed-market-price-engine, Property 5: 价格精度校准**
        **Validates: Requirements 27.6**

        对于任意有效的价格和精度，校准后的价格应具有正确的小数位数。
        """
        # 执行校准
        calibrated = PrecisionCalibrator._round_to_precision(price, precision)

        # 获取校准后价格的小数位数
        sign, digits, exponent = calibrated.as_tuple()

        # 计算实际小数位数
        if exponent >= 0:
            actual_decimals = 0
        else:
            actual_decimals = abs(exponent)

        # 验证小数位数不超过指定精度
        # 注意：由于尾部零可能被省略，实际小数位数可能小于等于精度
        assert actual_decimals <= precision, \
            f"Calibrated price {calibrated} has {actual_decimals} decimals, " \
            f"expected at most {precision}"

    @given(price=valid_price, precision=valid_precision)
    @settings(max_examples=100)
    def test_calibrated_price_is_closest_value(
        self, price: Decimal, precision: int
    ):
        """
        属性测试：校准后的价格应是最接近原始价格的符合精度的值

        **Feature: managed-market-price-engine, Property 5: 价格精度校准**
        **Validates: Requirements 27.6**

        对于任意有效的价格和精度，校准后的价格与原始价格的差值
        应小于等于精度单位的一半（四舍五入规则）。
        """
        # 执行校准
        calibrated = PrecisionCalibrator._round_to_precision(price, precision)

        # 计算精度单位（如 precision=2 -> unit=0.01）
        if precision == 0:
            unit = Decimal("1")
        else:
            unit = Decimal("0." + "0" * (precision - 1) + "1")

        # 计算差值
        diff = abs(calibrated - price)

        # 验证差值小于等于精度单位的一半
        # 由于四舍五入，差值最大为 unit / 2
        half_unit = unit / 2

        assert diff <= half_unit, \
            f"Calibrated price {calibrated} differs from original {price} " \
            f"by {diff}, which exceeds half unit {half_unit}"

    @given(price=valid_price, precision=valid_precision)
    @settings(max_examples=100)
    def test_calibration_is_idempotent(
        self, price: Decimal, precision: int
    ):
        """
        属性测试：校准操作是幂等的

        **Feature: managed-market-price-engine, Property 5: 价格精度校准**
        **Validates: Requirements 27.6**

        对于任意有效的价格和精度，对已校准的价格再次校准应得到相同结果。
        """
        # 第一次校准
        first_calibration = PrecisionCalibrator._round_to_precision(price, precision)

        # 第二次校准
        second_calibration = PrecisionCalibrator._round_to_precision(
            first_calibration, precision
        )

        # 验证幂等性
        assert first_calibration == second_calibration, \
            f"Calibration is not idempotent: " \
            f"{price} -> {first_calibration} -> {second_calibration}"

    @given(price=valid_price, precision=valid_precision)
    @settings(max_examples=100)
    def test_calibrated_price_is_quantized_correctly(
        self, price: Decimal, precision: int
    ):
        """
        属性测试：校准后的价格应正确量化

        **Feature: managed-market-price-engine, Property 5: 价格精度校准**
        **Validates: Requirements 27.6**

        对于任意有效的价格和精度，校准后的价格应等于使用 ROUND_HALF_UP
        规则量化后的结果。
        """
        # 执行校准
        calibrated = PrecisionCalibrator._round_to_precision(price, precision)

        # 使用标准 Decimal 量化方法计算期望值
        if precision <= 0:
            quantize_str = "1"
        else:
            quantize_str = "0." + "0" * precision

        expected = price.quantize(Decimal(quantize_str), rounding=ROUND_HALF_UP)

        # 验证校准结果与期望值一致
        assert calibrated == expected, \
            f"Calibrated price {calibrated} does not match expected {expected} " \
            f"for price {price} with precision {precision}"

    @given(
        price=valid_price,
        precision1=valid_precision,
        precision2=valid_precision
    )
    @settings(max_examples=100)
    def test_higher_precision_preserves_more_information(
        self, price: Decimal, precision1: int, precision2: int
    ):
        """
        属性测试：更高精度保留更多信息

        **Feature: managed-market-price-engine, Property 5: 价格精度校准**
        **Validates: Requirements 27.6**

        对于任意有效的价格和两个不同的精度，使用更高精度校准的结果
        与原始价格的差值应小于等于使用更低精度校准的结果。
        """
        # 确保两个精度不同
        assume(precision1 != precision2)

        # 确定高精度和低精度
        high_precision = max(precision1, precision2)
        low_precision = min(precision1, precision2)

        # 分别校准
        high_calibrated = PrecisionCalibrator._round_to_precision(price, high_precision)
        low_calibrated = PrecisionCalibrator._round_to_precision(price, low_precision)

        # 计算差值
        high_diff = abs(high_calibrated - price)
        low_diff = abs(low_calibrated - price)

        # 验证高精度差值小于等于低精度差值
        assert high_diff <= low_diff, \
            f"Higher precision {high_precision} has larger diff {high_diff} " \
            f"than lower precision {low_precision} with diff {low_diff}"
