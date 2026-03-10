"""
Binance WebSocket Manager Tests

测试币安 WebSocket 管理器的核心功能：
- 指数退避时间增长
- 消息解析
- 订阅状态管理

需求：1.4, 2.1-2.10
"""

import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from hypothesis import given, settings as hypothesis_settings, strategies as st, assume

from binance_ws import (
    BinanceWebSocketManager,
    TickerData,
    SubscriptionState,
    calculate_backoff_delay,
    PrecisionCalibrator,
)


# ============================================================================
# Unit Tests for calculate_backoff_delay
# ============================================================================

class TestCalculateBackoffDelay:
    """指数退避延迟计算单元测试。"""
    
    def test_backoff_delay_first_retry(self):
        """测试第一次重试的延迟（retry_count=0）。"""
        delay = calculate_backoff_delay(retry_count=0, base_delay=5, max_delay=80)
        assert delay == 5  # 5 * 2^0 = 5
    
    def test_backoff_delay_second_retry(self):
        """测试第二次重试的延迟（retry_count=1）。"""
        delay = calculate_backoff_delay(retry_count=1, base_delay=5, max_delay=80)
        assert delay == 10  # 5 * 2^1 = 10
    
    def test_backoff_delay_third_retry(self):
        """测试第三次重试的延迟（retry_count=2）。"""
        delay = calculate_backoff_delay(retry_count=2, base_delay=5, max_delay=80)
        assert delay == 20  # 5 * 2^2 = 20
    
    def test_backoff_delay_fourth_retry(self):
        """测试第四次重试的延迟（retry_count=3）。"""
        delay = calculate_backoff_delay(retry_count=3, base_delay=5, max_delay=80)
        assert delay == 40  # 5 * 2^3 = 40
    
    def test_backoff_delay_fifth_retry(self):
        """测试第五次重试的延迟（retry_count=4）。"""
        delay = calculate_backoff_delay(retry_count=4, base_delay=5, max_delay=80)
        assert delay == 80  # 5 * 2^4 = 80
    
    def test_backoff_delay_max_cap(self):
        """测试延迟不超过最大值。"""
        delay = calculate_backoff_delay(retry_count=5, base_delay=5, max_delay=80)
        assert delay == 80  # 5 * 2^5 = 160，但被限制为 80
    
    def test_backoff_delay_large_retry_count(self):
        """测试大重试次数时的延迟。"""
        delay = calculate_backoff_delay(retry_count=100, base_delay=5, max_delay=80)
        assert delay == 80  # 应该被限制为最大值
    
    def test_backoff_delay_custom_base(self):
        """测试自定义基础延迟。"""
        delay = calculate_backoff_delay(retry_count=0, base_delay=10, max_delay=100)
        assert delay == 10
        
        delay = calculate_backoff_delay(retry_count=1, base_delay=10, max_delay=100)
        assert delay == 20
    
    def test_backoff_delay_custom_max(self):
        """测试自定义最大延迟。"""
        delay = calculate_backoff_delay(retry_count=10, base_delay=5, max_delay=50)
        assert delay == 50


# ============================================================================
# Property-Based Tests for Exponential Backoff
# ============================================================================

class TestExponentialBackoffProperties:
    """
    指数退避属性测试。
    
    **Feature: managed-market-price-engine, Property 7: 指数退避时间增长**
    **Validates: Requirements 1.4**
    """
    
    @given(
        retry_count=st.integers(min_value=0, max_value=100),
        base_delay=st.integers(min_value=1, max_value=60),
        max_delay=st.integers(min_value=10, max_value=300),
    )
    @hypothesis_settings(max_examples=100)
    def test_backoff_delay_exponential_growth(
        self,
        retry_count: int,
        base_delay: int,
        max_delay: int,
    ):
        """
        属性 7：指数退避时间增长
        
        *对于任意*重试次数 n（n >= 0），第 n 次重试的退避时间应等于 
        base_delay * 2^n 秒，且不超过最大退避时间。
        
        **Feature: managed-market-price-engine, Property 7: 指数退避时间增长**
        **Validates: Requirements 1.4**
        """
        # 确保 max_delay >= base_delay
        assume(max_delay >= base_delay)
        
        delay = calculate_backoff_delay(
            retry_count=retry_count,
            base_delay=base_delay,
            max_delay=max_delay,
        )
        
        # 计算预期延迟
        expected_delay = base_delay * (2 ** retry_count)
        expected_delay = min(expected_delay, max_delay)
        
        # 验证
        assert delay == expected_delay, \
            f"Expected delay {expected_delay} for retry {retry_count}, got {delay}"
    
    @given(
        retry_count=st.integers(min_value=0, max_value=100),
        base_delay=st.integers(min_value=1, max_value=60),
        max_delay=st.integers(min_value=10, max_value=300),
    )
    @hypothesis_settings(max_examples=100)
    def test_backoff_delay_never_exceeds_max(
        self,
        retry_count: int,
        base_delay: int,
        max_delay: int,
    ):
        """
        属性 7 扩展：退避时间永不超过最大值
        
        *对于任意*重试次数，退避时间应始终 <= max_delay。
        
        **Feature: managed-market-price-engine, Property 7: 指数退避时间增长**
        **Validates: Requirements 1.4**
        """
        assume(max_delay >= base_delay)
        
        delay = calculate_backoff_delay(
            retry_count=retry_count,
            base_delay=base_delay,
            max_delay=max_delay,
        )
        
        assert delay <= max_delay, \
            f"Delay {delay} exceeds max_delay {max_delay}"
    
    @given(
        retry_count=st.integers(min_value=0, max_value=10),
        base_delay=st.integers(min_value=1, max_value=60),
        max_delay=st.integers(min_value=100, max_value=300),
    )
    @hypothesis_settings(max_examples=100)
    def test_backoff_delay_monotonically_increasing(
        self,
        retry_count: int,
        base_delay: int,
        max_delay: int,
    ):
        """
        属性 7 扩展：退避时间单调递增
        
        *对于任意*重试次数 n，第 n+1 次的退避时间应 >= 第 n 次的退避时间。
        
        **Feature: managed-market-price-engine, Property 7: 指数退避时间增长**
        **Validates: Requirements 1.4**
        """
        assume(max_delay >= base_delay)
        
        delay_n = calculate_backoff_delay(
            retry_count=retry_count,
            base_delay=base_delay,
            max_delay=max_delay,
        )
        
        delay_n_plus_1 = calculate_backoff_delay(
            retry_count=retry_count + 1,
            base_delay=base_delay,
            max_delay=max_delay,
        )
        
        assert delay_n_plus_1 >= delay_n, \
            f"Delay should be monotonically increasing: {delay_n} -> {delay_n_plus_1}"
    
    @given(
        base_delay=st.integers(min_value=1, max_value=60),
        max_delay=st.integers(min_value=10, max_value=300),
    )
    @hypothesis_settings(max_examples=50)
    def test_backoff_delay_first_retry_equals_base(
        self,
        base_delay: int,
        max_delay: int,
    ):
        """
        属性 7 扩展：第一次重试延迟等于基础延迟
        
        *对于任意*基础延迟，retry_count=0 时的延迟应等于 base_delay。
        
        **Feature: managed-market-price-engine, Property 7: 指数退避时间增长**
        **Validates: Requirements 1.4**
        """
        assume(max_delay >= base_delay)
        
        delay = calculate_backoff_delay(
            retry_count=0,
            base_delay=base_delay,
            max_delay=max_delay,
        )
        
        assert delay == base_delay, \
            f"First retry delay should equal base_delay: {delay} != {base_delay}"


# ============================================================================
# Unit Tests for TickerData
# ============================================================================

class TestTickerData:
    """TickerData 数据类测试。"""
    
    def test_ticker_data_creation(self):
        """测试 TickerData 创建。"""
        now = datetime.now(timezone.utc)
        ticker = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("94500.00"),
            timestamp=now,
        )
        
        assert ticker.symbol == "BTCUSDT"
        assert ticker.platform_symbol == "BTC/TAKER"
        assert ticker.price == Decimal("94500.00")
        assert ticker.timestamp == now


# ============================================================================
# Unit Tests for SubscriptionState
# ============================================================================

class TestSubscriptionState:
    """SubscriptionState 数据类测试。"""
    
    def test_subscription_state_default(self):
        """测试默认订阅状态。"""
        state = SubscriptionState()
        
        assert state.subscribed is False
        assert state.subscribe_id == 0
    
    def test_subscription_state_custom(self):
        """测试自定义订阅状态。"""
        state = SubscriptionState(subscribed=True, subscribe_id=123)
        
        assert state.subscribed is True
        assert state.subscribe_id == 123


# ============================================================================
# Unit Tests for PrecisionCalibrator
# ============================================================================

class TestPrecisionCalibrator:
    """PrecisionCalibrator 单元测试。"""
    
    def test_tick_size_to_precision(self):
        """测试 tickSize 到精度的转换。"""
        # 测试不同 tickSize
        assert PrecisionCalibrator._tick_size_to_precision("0.01") == 2
        assert PrecisionCalibrator._tick_size_to_precision("0.00000100") == 6
        assert PrecisionCalibrator._tick_size_to_precision("1") == 0
        assert PrecisionCalibrator._tick_size_to_precision("0.1") == 1
        assert PrecisionCalibrator._tick_size_to_precision("0.00000001") == 8
        
        # 测试异常情况
        assert PrecisionCalibrator._tick_size_to_precision("invalid") == 8
    
    def test_extract_precision(self):
        """测试从交易对信息中提取精度。"""
        calibrator = PrecisionCalibrator()
        
        # 测试直接使用 pricePrecision
        symbol_info = {"symbol": "BTCUSDT", "pricePrecision": 2}
        assert calibrator._extract_precision(symbol_info) == 2
        
        # 测试从 PRICE_FILTER 提取
        symbol_info = {
            "symbol": "BTCUSDT",
            "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.0001"}]
        }
        assert calibrator._extract_precision(symbol_info) == 4
        
        # 测试没有价格精度信息
        symbol_info = {"symbol": "BTCUSDT"}
        assert calibrator._extract_precision(symbol_info) is None
    
    def test_round_to_precision(self):
        """测试价格四舍五入到指定精度。"""
        # 测试整数精度
        assert PrecisionCalibrator._round_to_precision(Decimal("123.456"), 0) == Decimal("123")
        
        # 测试不同小数精度
        assert PrecisionCalibrator._round_to_precision(Decimal("123.456"), 2) == Decimal("123.46")
        assert PrecisionCalibrator._round_to_precision(Decimal("123.454"), 2) == Decimal("123.45")
        assert PrecisionCalibrator._round_to_precision(Decimal("123.455"), 2) == Decimal("123.46")
        
        # 测试高精度
        assert PrecisionCalibrator._round_to_precision(Decimal("0.000001234"), 8) == Decimal("0.00000123")
    
    def test_calibrate_price(self):
        """测试根据精度校准价格。"""
        calibrator = PrecisionCalibrator()
        # 预先设置精度缓存
        calibrator._precision_cache["BTCUSDT"] = 2
        
        # 测试校准
        assert calibrator.calibrate_price("BTCUSDT", Decimal("94500.1234")) == Decimal("94500.12")
        assert calibrator.calibrate_price("BTCUSDT", Decimal("94500.1264")) == Decimal("94500.13")
    
    def test_get_precision(self):
        """测试获取指定交易对的精度。"""
        calibrator = PrecisionCalibrator()
        # 预先设置精度缓存
        calibrator._precision_cache["BTCUSDT"] = 2
        calibrator._precision_cache["ETHUSDT"] = 3
        
        # 测试币安符号
        assert calibrator.get_precision("BTCUSDT") == 2
        assert calibrator.get_precision("ETHUSDT") == 3
        
        # 测试平台符号
        assert calibrator.get_precision("BTC/TAKER") == 2
        assert calibrator.get_precision("ETH/TAKER") == 3
        
        # 测试默认精度（从配置中获取）
        default_precision = calibrator._default_precision
        assert calibrator.get_precision("UNKNOWN") == default_precision
    
    def test_is_symbol_cached(self):
        """测试检查交易对是否已缓存。"""
        calibrator = PrecisionCalibrator()
        calibrator._precision_cache["BTCUSDT"] = 2
        
        # 测试已缓存的符号
        assert calibrator.is_symbol_cached("BTCUSDT") is True
        assert calibrator.is_symbol_cached("BTC/TAKER") is True
        
        # 测试未缓存的符号
        assert calibrator.is_symbol_cached("ETHUSDT") is False
        assert calibrator.is_symbol_cached("ETH/TAKER") is False
    
    def test_properties(self):
        """测试属性访问。"""
        calibrator = PrecisionCalibrator()
        
        # 测试 cached_symbols_count
        assert calibrator.cached_symbols_count == 0
        
        # 设置缓存
        calibrator._precision_cache["BTCUSDT"] = 2
        calibrator._precision_cache["ETHUSDT"] = 3
        assert calibrator.cached_symbols_count == 2
        
        # 测试 cache_loaded_at
        assert calibrator.cache_loaded_at is None
        
        from datetime import datetime, timezone
        calibrator._cache_loaded_at = datetime.now(timezone.utc)
        assert calibrator.cache_loaded_at is not None
    
    @pytest.mark.asyncio
    async def test_is_cache_expired(self):
        """测试缓存是否过期。"""
        calibrator = PrecisionCalibrator()
        
        # 新创建的缓存应该是过期的
        assert calibrator._is_cache_expired() is True
        
        # 设置缓存加载时间为当前时间
        from datetime import datetime, timezone, timedelta
        calibrator._cache_loaded_at = datetime.now(timezone.utc)
        assert calibrator._is_cache_expired() is False
        
        # 设置缓存加载时间为过期时间
        calibrator._cache_loaded_at = datetime.now(timezone.utc) - timedelta(seconds=calibrator._cache_ttl + 1)
        assert calibrator._is_cache_expired() is True
    
    @pytest.mark.asyncio
    async def test_ensure_loaded(self):
        """测试确保精度信息已加载。"""
        calibrator = PrecisionCalibrator()
        
        # 模拟 load_exchange_info 方法
        with patch.object(calibrator, 'load_exchange_info') as mock_load:
            # 当缓存为空时，应该调用 load_exchange_info
            await calibrator.ensure_loaded()
            mock_load.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_refresh_cache(self):
        """测试刷新缓存。"""
        calibrator = PrecisionCalibrator()
        
        # 模拟 load_exchange_info 方法
        with patch.object(calibrator, 'load_exchange_info') as mock_load:
            await calibrator.refresh_cache()
            mock_load.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_close(self):
        """测试关闭 HTTP 客户端。"""
        calibrator = PrecisionCalibrator()
        
        # 使用 AsyncMock 来模拟异步客户端
        mock_client = AsyncMock()
        mock_client.is_closed = False
        calibrator._http_client = mock_client
        
        await calibrator.close()
        # 检查客户端是否被关闭
        assert calibrator._http_client is None
    
    @pytest.mark.asyncio
    async def test_get_precision_async(self):
        """测试异步获取精度。"""
        calibrator = PrecisionCalibrator()
        
        # 设置缓存命中
        calibrator._precision_cache["BTCUSDT"] = 2
        
        # 调用 get_precision_async，应该从缓存获取
        precision = await calibrator.get_precision_async("BTCUSDT")
        assert precision == 2


# ============================================================================
# Unit Tests for BinanceWebSocketManager
# ============================================================================

class TestBinanceWebSocketManager:
    """BinanceWebSocketManager 单元测试。"""
    
    def test_manager_initialization(self):
        """测试管理器初始化。"""
        manager = BinanceWebSocketManager()
        
        # 使用配置中的 URL（期货 WebSocket）
        from config import settings
        assert manager.ws_url == settings.BINANCE_WS_URL
        assert manager.connected is False
        assert len(manager.subscribed_symbols) == 0
    
    def test_manager_custom_config(self):
        """测试自定义配置。"""
        callback = MagicMock()
        manager = BinanceWebSocketManager(
            on_price_update=callback,
            ws_url="wss://custom.url/stream",
            base_reconnect_delay=10,
            max_reconnect_delay=100,
            max_retries=3,
        )
        
        assert manager.ws_url == "wss://custom.url/stream"
        assert manager.base_reconnect_delay == 10
        assert manager.max_reconnect_delay == 100
        assert manager.max_retries == 3
        assert manager.on_price_update == callback
    
    def test_get_next_message_id(self):
        """测试消息 ID 递增。"""
        manager = BinanceWebSocketManager()
        
        id1 = manager._get_next_message_id()
        id2 = manager._get_next_message_id()
        id3 = manager._get_next_message_id()
        
        assert id1 == 1
        assert id2 == 2
        assert id3 == 3


# ============================================================================
# Async Tests for BinanceWebSocketManager
# ============================================================================

@pytest.mark.asyncio
class TestBinanceWebSocketManagerAsync:
    """BinanceWebSocketManager 异步测试。"""
    
    async def test_subscribe_not_connected(self):
        """测试未连接时订阅失败。"""
        manager = BinanceWebSocketManager()
        
        result = await manager.subscribe("BTC/TAKER")
        
        assert result is False
    
    async def test_unsubscribe_not_connected(self):
        """测试未连接时取消订阅。"""
        manager = BinanceWebSocketManager()
        
        result = await manager.unsubscribe("BTC/TAKER")
        
        assert result is False
    
    async def test_is_subscribed_invalid_symbol(self):
        """测试无效符号的订阅检查。"""
        manager = BinanceWebSocketManager()
        
        result = await manager.is_subscribed("INVALID")
        
        assert result is False
    
    async def test_disconnect_when_not_connected(self):
        """测试未连接时断开连接。"""
        manager = BinanceWebSocketManager()
        
        # 应该不会抛出异常
        await manager.disconnect()
        
        assert manager.connected is False


# ============================================================================
# Tests for Message Processing
# ============================================================================

@pytest.mark.asyncio
class TestMessageProcessing:
    """消息处理测试。"""
    
    async def test_process_ticker_data(self):
        """测试处理 aggTrade 数据。"""
        received_data: List[TickerData] = []

        async def callback(data: TickerData):
            received_data.append(data)

        manager = BinanceWebSocketManager(on_price_update=callback)
        # 预先设置订阅的符号
        from collections import defaultdict
        manager._subscribed_source_symbols = defaultdict(set)
        manager._subscribed_source_symbols["BTCUSDT"].add("BTC/TAKER")

        # 模拟 aggTrade 数据（使用 "p" 字段表示价格）
        ticker_data = {
            "e": "aggTrade",
            "s": "BTCUSDT",
            "p": "94500.12345678",
        }

        await manager._process_ticker_data(ticker_data)

        assert len(received_data) == 1
        assert received_data[0].symbol == "BTCUSDT"
        assert received_data[0].platform_symbol == "BTC/TAKER"
        assert received_data[0].price == Decimal("94500.12345678")
    
    async def test_process_ticker_data_missing_fields(self):
        """测试处理缺少字段的 ticker 数据。"""
        received_data: List[TickerData] = []
        
        async def callback(data: TickerData):
            received_data.append(data)
        
        manager = BinanceWebSocketManager(on_price_update=callback)
        
        # 缺少 "c" 字段
        ticker_data = {
            "e": "24hrTicker",
            "s": "BTCUSDT",
        }
        
        await manager._process_ticker_data(ticker_data)
        
        # 应该不调用回调
        assert len(received_data) == 0
    
    async def test_process_ticker_data_non_usdt_pair(self):
        """测试处理非 USDT 交易对。"""
        received_data: List[TickerData] = []
        
        async def callback(data: TickerData):
            received_data.append(data)
        
        manager = BinanceWebSocketManager(on_price_update=callback)
        
        # 非 USDT 交易对
        ticker_data = {
            "e": "24hrTicker",
            "s": "BTCETH",  # 不是 USDT 结尾
            "c": "15.5",
        }
        
        await manager._process_ticker_data(ticker_data)
        
        # 应该不调用回调（因为无法转换为平台符号）
        assert len(received_data) == 0
    
    async def test_on_message_combined_stream(self):
        """测试处理 Combined Stream aggTrade 消息。"""
        received_data: List[TickerData] = []

        async def callback(data: TickerData):
            received_data.append(data)

        manager = BinanceWebSocketManager(on_price_update=callback)
        # 预先设置订阅的符号
        from collections import defaultdict
        manager._subscribed_source_symbols = defaultdict(set)
        manager._subscribed_source_symbols["BTCUSDT"].add("BTC/TAKER")

        # Combined Stream aggTrade 格式（使用 "p" 字段表示价格）
        message = json.dumps({
            "stream": "btcusdt@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": "BTCUSDT",
                "p": "94500.00",
            }
        })

        await manager._on_message(message)

        assert len(received_data) == 1
        assert received_data[0].platform_symbol == "BTC/TAKER"
    
    async def test_on_message_non_ticker_stream(self):
        """测试忽略非 ticker 流消息。"""
        received_data: List[TickerData] = []
        
        async def callback(data: TickerData):
            received_data.append(data)
        
        manager = BinanceWebSocketManager(on_price_update=callback)
        
        # 非 ticker 流（如 kline）
        message = json.dumps({
            "stream": "btcusdt@kline_1m",
            "data": {
                "e": "kline",
                "s": "BTCUSDT",
            }
        })
        
        await manager._on_message(message)
        
        # 应该不调用回调
        assert len(received_data) == 0
    
    async def test_on_message_subscribe_response(self):
        """测试处理订阅响应消息。"""
        manager = BinanceWebSocketManager()
        
        # 创建一个 pending request
        future = asyncio.get_event_loop().create_future()
        manager._pending_requests[1] = future
        
        # 模拟订阅响应
        message = json.dumps({
            "result": None,
            "id": 1
        })
        
        await manager._on_message(message)
        
        # Future 应该被设置结果
        assert future.done()
        result = future.result()
        assert result["result"] is None
        assert result["id"] == 1
    
    async def test_on_message_invalid_json(self):
        """测试处理无效 JSON 消息。"""
        manager = BinanceWebSocketManager()
        
        # 无效 JSON
        message = "not valid json"
        
        # 应该不抛出异常
        await manager._on_message(message)
    
    async def test_sync_callback(self):
        """测试同步回调函数。"""
        received_data: List[TickerData] = []

        def sync_callback(data: TickerData):
            received_data.append(data)

        manager = BinanceWebSocketManager(on_price_update=sync_callback)
        # 预先设置订阅的符号
        from collections import defaultdict
        manager._subscribed_source_symbols = defaultdict(set)
        manager._subscribed_source_symbols["ETHUSDT"].add("ETH/TAKER")

        # 使用 aggTrade 格式（"p" 字段表示价格）
        ticker_data = {
            "e": "aggTrade",
            "s": "ETHUSDT",
            "p": "3400.50",
        }

        await manager._process_ticker_data(ticker_data)

        assert len(received_data) == 1
        assert received_data[0].platform_symbol == "ETH/TAKER"
