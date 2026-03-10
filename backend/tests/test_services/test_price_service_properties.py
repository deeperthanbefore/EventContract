"""
价格服务属性测试

测试 PriceService 的属性测试，验证正确性属性。

需求：1.5, 2.2, 2.3, 2.4, 2.6
"""

import asyncio
import json
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch, MagicMock

from hypothesis import given, strategies as st, settings, assume

import sys
sys.path.insert(0, '/app')

from services.price_service import PriceService, PriceData


# =============================================================================
# 生成策略
# =============================================================================

symbol_strategy = st.sampled_from(["BTC/TAKER", "ETH/TAKER", "SOL/TAKER", "DOGE/TAKER", "XRP/TAKER"])

price_strategy = st.decimals(
    min_value=Decimal("0.00000001"),
    max_value=Decimal("1000000.00000000"),
    places=8,
    allow_nan=False,
    allow_infinity=False
)

# 生成有效的时间戳（带时区）
timestamp_strategy = st.datetimes(
    min_value=datetime(2020, 1, 1),
    max_value=datetime(2030, 12, 31),
    timezones=st.just(timezone.utc)
)


# =============================================================================
# Property 2: 最新价格查询正确性
# =============================================================================

class TestLatestPriceQueryProperty:
    """
    **Feature: price-cache-service, Property 2: 最新价格查询正确性**
    
    *对于任意*包含多条价格记录的有序集合，查询最新价格应返回 score（时间戳）最大的单条记录。
    
    **Validates: Requirements 1.5, 2.2**
    """
    
    @given(
        symbol=symbol_strategy,
        prices=st.lists(
            st.tuples(price_strategy, price_strategy, timestamp_strategy, st.booleans()),
            min_size=2,
            max_size=10
        )
    )
    @settings(max_examples=100)
    def test_property_latest_price_query_returns_newest(
        self,
        symbol: str,
        prices: list
    ):
        """
        **Feature: price-cache-service, Property 2: 最新价格查询正确性**
        
        *对于任意*包含多条价格记录的有序集合，查询最新价格应返回 score（时间戳）最大的单条记录。
        
        **Validates: Requirements 1.5, 2.2**
        """
        # 确保时间戳唯一
        timestamps = [p[2] for p in prices]
        assume(len(set(timestamps)) == len(timestamps))
        
        # 找出时间戳最大的记录
        latest_idx = max(range(len(prices)), key=lambda i: prices[i][2])
        latest_price, latest_real_price, latest_timestamp, latest_is_mixed = prices[latest_idx]
        
        # 构建最新记录的 JSON
        latest_data = {
            "symbol": symbol,
            "price": str(latest_price),
            "real_price": str(latest_real_price),
            "timestamp": latest_timestamp.isoformat(),
            "is_mixed": latest_is_mixed
        }
        
        async def run_test():
            # Mock Redis 客户端
            mock_redis = AsyncMock()
            
            # ZREVRANGE 应该返回 score 最大的记录
            mock_redis.zrevrange = AsyncMock(return_value=[json.dumps(latest_data)])
            
            service = PriceService()
            service._redis_client = mock_redis
            service._redis_connected = True
            
            # 执行查询
            result = await service.get_cached_price(symbol)
            
            return result, mock_redis
        
        # 运行异步测试
        result, mock_redis = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 验证 ZREVRANGE 被正确调用
        mock_redis.zrevrange.assert_called_once()
        call_args = mock_redis.zrevrange.call_args
        
        # 验证键格式
        assert call_args[0][0] == f"price_history:{symbol}"
        # 验证只获取一条记录（0, 0）
        assert call_args[0][1] == 0
        assert call_args[0][2] == 0
        
        # 验证返回的是最新记录
        assert result is not None
        assert result.symbol == symbol
        assert result.price == latest_price
        assert result.real_price == latest_real_price
        assert result.is_mixed == latest_is_mixed
    
    @given(symbol=symbol_strategy)
    @settings(max_examples=50)
    def test_property_empty_cache_returns_none(self, symbol: str):
        """
        **Feature: price-cache-service, Property 2: 最新价格查询正确性（空缓存）**
        
        *对于任意*空的有序集合，查询最新价格应返回 None。
        
        **Validates: Requirements 1.5, 2.2**
        """
        async def run_test():
            mock_redis = AsyncMock()
            # 空缓存返回空列表
            mock_redis.zrevrange = AsyncMock(return_value=[])
            
            service = PriceService()
            service._redis_client = mock_redis
            service._redis_connected = True
            
            result = await service.get_cached_price(symbol)
            return result
        
        result = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 空缓存应返回 None
        assert result is None


# =============================================================================
# Property 3: 缓存有效期判断
# =============================================================================

class TestCacheFreshnessProperty:
    """
    **Feature: price-cache-service, Property 3: 缓存有效期判断**
    
    *对于任意*缓存价格，当时间戳在当前时间 2 秒以内时应返回缓存价格和来源 "REDIS_CACHE"；
    当时间戳超过 2 秒时应回退到币安 API 并返回来源 "SOURCE_TICKER"。
    
    **Validates: Requirements 2.3, 2.4, 2.6**
    """
    
    @given(
        symbol=symbol_strategy,
        price=price_strategy,
        real_price=price_strategy,
        age_seconds=st.floats(min_value=0.0, max_value=1.9, allow_nan=False)
    )
    @settings(max_examples=100)
    def test_property_fresh_cache_returns_redis_source(
        self,
        symbol: str,
        price: Decimal,
        real_price: Decimal,
        age_seconds: float
    ):
        """
        **Feature: price-cache-service, Property 3: 缓存有效期判断（新鲜缓存）**
        
        *对于任意*时间戳在 2 秒以内的缓存价格，应返回缓存价格和来源 "REDIS_CACHE"。
        
        **Validates: Requirements 2.3, 2.6**
        """
        # 构建新鲜的缓存数据（时间戳在 2 秒以内）
        timestamp = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
        
        cached_data = {
            "symbol": symbol,
            "price": str(price),
            "real_price": str(real_price),
            "timestamp": timestamp.isoformat(),
            "is_mixed": True
        }
        
        async def run_test():
            mock_redis = AsyncMock()
            mock_redis.zrevrange = AsyncMock(return_value=[json.dumps(cached_data)])
            
            service = PriceService()
            service._redis_client = mock_redis
            service._redis_connected = True
            service._cache_max_age_seconds = 2.0
            
            result_price, source = await service.get_current_price(symbol)
            return result_price, source
        
        result_price, source = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 验证返回缓存价格
        assert result_price == price
        # 验证来源为 REDIS_CACHE
        assert source == PriceService.SOURCE_REDIS_CACHE
    
    @given(
        symbol=symbol_strategy,
        cached_price=price_strategy,
        fallback_price=price_strategy,
        age_seconds=st.floats(min_value=2.1, max_value=10.0, allow_nan=False)
    )
    @settings(max_examples=100)
    def test_property_stale_cache_falls_back_to_binance(
        self,
        symbol: str,
        cached_price: Decimal,
        fallback_price: Decimal,
        age_seconds: float
    ):
        """
        **Feature: price-cache-service, Property 3: 缓存有效期判断（过期缓存）**
        
        *对于任意*时间戳超过 2 秒的缓存价格，应回退到数据源 API 并返回来源 "SOURCE_TICKER"。
        
        **Validates: Requirements 2.4, 2.6**
        """
        # 构建过期的缓存数据（时间戳超过 2 秒）
        timestamp = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
        
        cached_data = {
            "symbol": symbol,
            "price": str(cached_price),
            "real_price": str(cached_price),
            "timestamp": timestamp.isoformat(),
            "is_mixed": True
        }
        
        async def run_test():
            mock_redis = AsyncMock()
            mock_redis.zrevrange = AsyncMock(return_value=[json.dumps(cached_data)])
            
            # Mock 数据源
            mock_data_source = AsyncMock()
            mock_data_source.get_current_price = AsyncMock(return_value=fallback_price)
            mock_data_source.convert_symbol = MagicMock(return_value="BTCUSDT")
            mock_data_source.supports_symbol = AsyncMock(return_value=True)
            mock_data_source.source_type = "binance"
            
            service = PriceService()
            service._redis_client = mock_redis
            service._redis_connected = True
            service._cache_max_age_seconds = 2.0
            # 使用 OrderedDict 模拟数据源
            from collections import OrderedDict
            service._data_sources = OrderedDict([("binance", mock_data_source)])
            
            result_price, source = await service.get_current_price(symbol)
            return result_price, source, mock_data_source
        
        result_price, source, mock_data_source = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 验证返回数据源价格
        assert result_price == fallback_price
        # 验证来源为 SOURCE_TICKER
        assert source == PriceService.SOURCE_TICKER
        # 验证调用了数据源 API
        mock_data_source.get_current_price.assert_called_once()
    
    @given(
        symbol=symbol_strategy,
        fallback_price=price_strategy
    )
    @settings(max_examples=50)
    def test_property_redis_unavailable_falls_back_to_binance(
        self,
        symbol: str,
        fallback_price: Decimal
    ):
        """
        **Feature: price-cache-service, Property 3: 缓存有效期判断（Redis 不可用）**
        
        *对于任意*符号，当 Redis 不可用时，应回退到数据源 API 并返回来源 "SOURCE_TICKER"。
        
        **Validates: Requirements 2.5, 2.6**
        """
        async def run_test():
            # Mock 数据源
            mock_data_source = AsyncMock()
            mock_data_source.get_current_price = AsyncMock(return_value=fallback_price)
            mock_data_source.convert_symbol = MagicMock(return_value="BTCUSDT")
            mock_data_source.supports_symbol = AsyncMock(return_value=True)
            mock_data_source.source_type = "binance"
            
            service = PriceService()
            service._redis_client = None
            service._redis_connected = False  # Redis 不可用
            # 使用 OrderedDict 模拟数据源
            from collections import OrderedDict
            service._data_sources = OrderedDict([("binance", mock_data_source)])
            
            result_price, source = await service.get_current_price(symbol)
            return result_price, source, mock_data_source
        
        result_price, source, mock_data_source = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 验证返回数据源价格
        assert result_price == fallback_price
        # 验证来源为 SOURCE_TICKER
        assert source == PriceService.SOURCE_TICKER
        # 验证调用了数据源 API
        mock_data_source.get_current_price.assert_called_once()


# =============================================================================
# 辅助测试
# =============================================================================

# =============================================================================
# Property: 按时间戳查询价格
# =============================================================================

class TestPriceAtTimeProperty:
    """
    **Feature: price-cache-service, Property: 按时间戳查询价格**

    *对于任意*目标时间点，查询应返回时间戳小于目标时间的最新一条记录。

    **Validates: 结算服务需求**
    """
    
    @given(
        symbol=symbol_strategy,
        prices=st.lists(
            st.tuples(price_strategy, price_strategy, timestamp_strategy, st.booleans()),
            min_size=3,
            max_size=10
        )
    )
    @settings(max_examples=100)
    def test_property_get_price_at_time_returns_correct_record(
        self,
        symbol: str,
        prices: list
    ):
        """
        **Feature: price-cache-service, Property: 按时间戳查询价格**

        *对于任意*目标时间点，查询应返回时间戳小于目标时间的最新一条记录。

        **Validates: 结算服务需求**
        """
        # 确保时间戳唯一
        timestamps = [p[2] for p in prices]
        assume(len(set(timestamps)) == len(timestamps))

        # 排序价格数据
        sorted_prices = sorted(prices, key=lambda p: p[2])

        # 选择中间的时间戳作为目标时间
        target_idx = len(sorted_prices) // 2
        target_time = sorted_prices[target_idx][2]

        # 找出目标时间之前（不包含）的最新记录
        valid_prices = [p for p in sorted_prices if p[2] < target_time]
        # 如果没有满足条件的记录（target_time 是最早的时间），跳过测试
        if not valid_prices:
            return
        expected_price, expected_real_price, expected_timestamp, expected_is_mixed = valid_prices[-1]
        
        # 构建预期返回的 JSON
        expected_data = {
            "symbol": symbol,
            "price": str(expected_price),
            "real_price": str(expected_real_price),
            "timestamp": expected_timestamp.isoformat(),
            "is_mixed": expected_is_mixed
        }
        
        async def run_test():
            mock_redis = AsyncMock()
            
            # ZREVRANGEBYSCORE 应该返回目标时间之前最新的记录
            mock_redis.zrevrangebyscore = AsyncMock(return_value=[json.dumps(expected_data)])
            
            service = PriceService()
            service._redis_client = mock_redis
            service._redis_connected = True
            
            result = await service.get_price_at_time(symbol, target_time)
            
            return result, mock_redis
        
        result, mock_redis = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 验证 ZREVRANGEBYSCORE 被正确调用
        mock_redis.zrevrangebyscore.assert_called_once()
        call_kwargs = mock_redis.zrevrangebyscore.call_args[1]
        
        # 验证参数
        assert call_kwargs['max'] == f"({int(target_time.timestamp() * 1000)}"
        assert call_kwargs['min'] == "-inf"
        assert call_kwargs['start'] == 0
        assert call_kwargs['num'] == 1
        
        # 验证返回的是正确的记录
        assert result is not None
        assert result.symbol == symbol
        assert result.price == expected_price
        assert result.real_price == expected_real_price
        assert result.is_mixed == expected_is_mixed
    
    @given(
        symbol=symbol_strategy,
        target_time=timestamp_strategy
    )
    @settings(max_examples=50)
    def test_property_get_price_at_time_empty_cache_returns_none(
        self,
        symbol: str,
        target_time: datetime
    ):
        """
        **Feature: price-cache-service, Property: 按时间戳查询价格（空缓存）**
        
        *对于任意*空的有序集合，查询应返回 None。
        
        **Validates: 结算服务需求**
        """
        async def run_test():
            mock_redis = AsyncMock()
            mock_redis.zrevrangebyscore = AsyncMock(return_value=[])
            
            service = PriceService()
            service._redis_client = mock_redis
            service._redis_connected = True
            
            result = await service.get_price_at_time(symbol, target_time)
            return result
        
        result = asyncio.get_event_loop().run_until_complete(run_test())
        
        assert result is None
    
    @given(
        symbol=symbol_strategy,
        target_time=timestamp_strategy
    )
    @settings(max_examples=50)
    def test_property_get_price_at_time_redis_disconnected_returns_none(
        self,
        symbol: str,
        target_time: datetime
    ):
        """
        **Feature: price-cache-service, Property: 按时间戳查询价格（Redis 断开）**
        
        *对于任意*符号，当 Redis 未连接时，查询应返回 None。
        
        **Validates: 结算服务需求**
        """
        async def run_test():
            service = PriceService()
            service._redis_client = None
            service._redis_connected = False
            
            result = await service.get_price_at_time(symbol, target_time)
            return result
        
        result = asyncio.get_event_loop().run_until_complete(run_test())
        
        assert result is None


class TestPriceServiceUnit:
    """PriceService 单元测试"""
    
    def test_is_price_fresh_within_threshold(self):
        """测试时间戳在阈值内"""
        service = PriceService()
        service._cache_max_age_seconds = 2.0
        
        # 1 秒前的时间戳应该是新鲜的
        timestamp = datetime.now(timezone.utc) - timedelta(seconds=1)
        assert service._is_price_fresh(timestamp) is True
    
    def test_is_price_fresh_beyond_threshold(self):
        """测试时间戳超过阈值"""
        service = PriceService()
        service._cache_max_age_seconds = 2.0
        
        # 3 秒前的时间戳应该是过期的
        timestamp = datetime.now(timezone.utc) - timedelta(seconds=3)
        assert service._is_price_fresh(timestamp) is False
    
    def test_is_price_fresh_at_boundary(self):
        """测试时间戳在边界"""
        service = PriceService()
        service._cache_max_age_seconds = 2.0
        
        # 略小于 2 秒前的时间戳应该是新鲜的（<=）
        # 使用 1.9 秒来避免测试执行时间导致的边界问题
        timestamp = datetime.now(timezone.utc) - timedelta(seconds=1.9)
        assert service._is_price_fresh(timestamp) is True
        
        # 略大于 2 秒前的时间戳应该是过期的
        timestamp_stale = datetime.now(timezone.utc) - timedelta(seconds=2.1)
        assert service._is_price_fresh(timestamp_stale) is False
    
    def test_is_price_fresh_handles_naive_timestamp(self):
        """测试处理无时区的时间戳"""
        service = PriceService()
        service._cache_max_age_seconds = 2.0
        
        # 无时区的时间戳应该被正确处理
        timestamp = datetime.utcnow() - timedelta(seconds=1)
        # 应该不会抛出异常
        result = service._is_price_fresh(timestamp)
        assert isinstance(result, bool)
    
    def test_price_data_from_dict(self):
        """测试从字典创建 PriceData"""
        data = {
            "symbol": "BTC/TAKER",
            "price": "50000.12345678",
            "real_price": "49999.00000000",
            "timestamp": "2025-12-01T10:00:00+00:00",
            "is_mixed": True
        }
        
        price_data = PriceData.from_dict(data)
        
        assert price_data.symbol == "BTC/TAKER"
        assert price_data.price == Decimal("50000.12345678")
        assert price_data.real_price == Decimal("49999.00000000")
        assert price_data.is_mixed is True
        assert price_data.timestamp.year == 2025
