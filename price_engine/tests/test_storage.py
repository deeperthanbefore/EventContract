"""
Price Storage Module Tests

测试价格存储和发布功能。

需求：6.1-6.8, 12.1-12.5
"""

import asyncio
import json
import pytest
import redis.asyncio as redis
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from hypothesis import given, strategies as st, settings

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage import (
    PriceData,
    PriceStorage,
    PriceHistoryCleanup,
    price_storage,
    store_price,
)


class TestPriceData:
    """测试 PriceData 数据类。"""
    
    def test_price_data_creation(self):
        """测试创建 PriceData 实例。"""
        timestamp = datetime.now(timezone.utc)
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.12345678"),
            real_price=Decimal("94500.00000000"),
            timestamp=timestamp,
            is_mixed=True
        )
        
        assert price_data.symbol == "BTC/TAKER"
        assert price_data.price == Decimal("95000.12345678")
        assert price_data.real_price == Decimal("94500.00000000")
        assert price_data.timestamp == timestamp
        assert price_data.is_mixed is True
    
    def test_to_redis_dict(self):
        """测试转换为 Redis 字典格式。"""
        timestamp = datetime(2025, 11, 25, 10, 0, 0, tzinfo=timezone.utc)
        price_data = PriceData(
            symbol="ETH/TAKER",
            price=Decimal("3500.50"),
            real_price=Decimal("3480.25"),
            timestamp=timestamp,
            is_mixed=True
        )
        
        redis_dict = price_data.to_redis_dict()
        
        assert redis_dict["symbol"] == "ETH/TAKER"
        assert redis_dict["price"] == "3500.50"
        assert redis_dict["real_price"] == "3480.25"
        assert redis_dict["timestamp"] == "2025-11-25T10:00:00+00:00"
        assert redis_dict["is_mixed"] is True
    
    def test_to_json(self):
        """测试转换为 JSON 字符串。"""
        timestamp = datetime(2025, 11, 25, 10, 0, 0, tzinfo=timezone.utc)
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            real_price=Decimal("94500.00"),
            timestamp=timestamp,
            is_mixed=False
        )
        
        json_str = price_data.to_json()
        parsed = json.loads(json_str)
        
        assert parsed["symbol"] == "BTC/TAKER"
        assert parsed["price"] == "95000.00"
        assert parsed["is_mixed"] is False


class TestPriceStorage:
    """测试 PriceStorage 类。"""
    
    @pytest.fixture
    def storage(self):
        """创建测试用的 PriceStorage 实例。"""
        return PriceStorage()
    
    @pytest.fixture
    def sample_price_data(self):
        """创建测试用的价格数据。"""
        return PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.12345678"),
            real_price=Decimal("94500.00000000"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=True
        )
    
    @pytest.mark.asyncio
    async def test_store_to_redis_success(self, storage, sample_price_data):
        """测试成功存储到 Redis。"""
        # Mock Redis client
        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock(return_value=True)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        
        result = await storage.store_to_redis(sample_price_data)
        
        assert result is True
        mock_redis.set.assert_called_once()
        
        # 验证调用参数
        call_args = mock_redis.set.call_args
        key = call_args[0][0]
        value = call_args[0][1]
        
        assert key == "market_price:BTC/TAKER"
        assert "95000.12345678" in value
    
    @pytest.mark.asyncio
    async def test_store_to_redis_not_connected(self, storage, sample_price_data):
        """测试 Redis 未连接时的行为。"""
        storage._redis_connected = False
        
        result = await storage.store_to_redis(sample_price_data)
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_store_to_redis_with_ttl(self, storage, sample_price_data):
        """测试 Redis 存储设置 TTL。"""
        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock(return_value=True)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._price_cache_ttl = 10
        
        await storage.store_to_redis(sample_price_data)
        
        # 验证 TTL 参数
        call_args = mock_redis.set.call_args
        assert call_args.kwargs.get("ex") == 10
    
    @pytest.mark.asyncio
    async def test_publish_update_success(self, storage, sample_price_data):
        """测试成功发布更新消息。"""
        mock_redis = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        
        result = await storage.publish_update(sample_price_data)
        
        assert result is True
        mock_redis.publish.assert_called_once()
        
        # 验证频道名称
        call_args = mock_redis.publish.call_args
        channel = call_args[0][0]
        assert channel == "market_update:BTC/TAKER"
    
    @pytest.mark.asyncio
    async def test_publish_update_message_format(self, storage, sample_price_data):
        """测试发布消息的格式。"""
        mock_redis = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        
        await storage.publish_update(sample_price_data)
        
        # 验证消息格式
        call_args = mock_redis.publish.call_args
        message = json.loads(call_args[0][1])
        
        assert "symbol" in message
        assert "price" in message
        assert "real_price" in message
        assert "timestamp" in message
        assert "is_mixed" in message
        assert message["symbol"] == "BTC/TAKER"
    
    @pytest.mark.asyncio
    async def test_publish_update_not_connected(self, storage, sample_price_data):
        """测试 Redis 未连接时的发布行为。"""
        storage._redis_connected = False
        
        result = await storage.publish_update(sample_price_data)
        
        assert result is False

    @pytest.mark.asyncio
    async def test_redis_circuit_breaker_open_and_recover(self, storage, sample_price_data):
        """测试 Redis 熔断器打开后可恢复。"""
        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock(side_effect=redis.RedisError("max number of clients reached"))
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._redis_circuit_breaker_threshold = 2
        storage._redis_circuit_breaker_cooldown = 0

        first_result = await storage.store_to_redis(sample_price_data)
        second_result = await storage.store_to_redis(sample_price_data)

        assert first_result is False
        assert second_result is False
        assert storage._redis_circuit_opened_at is not None

        mock_redis.set = AsyncMock(return_value=True)
        third_result = await storage.store_to_redis(sample_price_data)

        assert third_result is True
        assert storage._redis_circuit_opened_at is None
        assert storage._redis_failure_streak == 0

    @pytest.mark.asyncio
    async def test_redis_not_connected_warning_is_throttled(self, storage, sample_price_data):
        """测试 Redis 未连接告警日志会限频。"""
        storage._redis_client = None
        storage._redis_connected = False
        storage._redis_warn_log_window_seconds = 60

        with patch("storage.logger") as mock_logger:
            await storage.store_to_redis(sample_price_data)
            await storage.store_to_redis(sample_price_data)

        mock_logger.warning.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_store_to_postgres_skip_non_mixed(self, storage):
        """测试非混合价格会尝试 tail fill 检查。"""
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            real_price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=False  # 非混合价格
        )
        
        # Mock session for tail fill check
        mock_result = MagicMock()
        mock_result.rowcount = 0  # 没有插入记录
        
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        
        mock_factory = MagicMock(return_value=mock_session)
        
        storage._db_connected = True
        storage._session_factory = mock_factory
        
        result = await storage.store_to_postgres(price_data)
        
        # 非混合价格会尝试 tail fill 检查
        assert result is True
    
    @pytest.mark.asyncio
    async def test_store_to_postgres_not_connected(self, storage, sample_price_data):
        """测试 PostgreSQL 未连接时的行为。"""
        storage._db_connected = False
        
        result = await storage.store_to_postgres(sample_price_data)
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_store_to_postgres_retry_on_failure(self, storage, sample_price_data):
        """测试 PostgreSQL 存储失败时的重试机制。"""
        # Mock session factory
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(side_effect=Exception("Connection error"))
        mock_session.commit = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        
        mock_factory = MagicMock(return_value=mock_session)
        
        storage._session_factory = mock_factory
        storage._db_connected = True
        storage._max_retries = 3
        storage._retry_delay = 0.01  # 快速重试用于测试
        
        result = await storage.store_to_postgres(sample_price_data)
        
        assert result is False
        # 验证重试了 3 次
        assert mock_session.execute.call_count == 3
    
    @pytest.mark.asyncio
    async def test_store_and_publish_combined(self, storage, sample_price_data):
        """测试组合存储和发布操作。"""
        mock_redis = AsyncMock()
        mock_redis.zadd = AsyncMock(return_value=1)
        mock_redis.publish = AsyncMock(return_value=1)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._db_connected = False  # 禁用 PostgreSQL 存储
        
        results = await storage.store_and_publish(sample_price_data)
        
        assert results["redis_stored"] is False
        assert results["price_history_stored"] is True
        assert results["published"] is True
        assert results["postgres_stored"] is True  # 任务已启动
    
    @pytest.mark.asyncio
    async def test_get_cached_price_success(self, storage):
        """测试成功获取缓存价格。"""
        cached_data = {
            "symbol": "BTC/TAKER",
            "price": "95000.00",
            "real_price": "94500.00",
            "timestamp": "2025-11-25T10:00:00+00:00",
            "is_mixed": True
        }
        
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=json.dumps(cached_data))
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        
        result = await storage.get_cached_price("BTC/TAKER")
        
        assert result is not None
        assert result["symbol"] == "BTC/TAKER"
        assert result["price"] == "95000.00"
    
    @pytest.mark.asyncio
    async def test_get_cached_price_not_found(self, storage):
        """测试获取不存在的缓存价格。"""
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        
        result = await storage.get_cached_price("UNKNOWN/TAKER")
        
        assert result is None
    
    def test_is_redis_connected_property(self, storage):
        """测试 Redis 连接状态属性。"""
        storage._redis_connected = True
        assert storage.is_redis_connected is True
        
        storage._redis_connected = False
        assert storage.is_redis_connected is False
    
    def test_is_postgres_connected_property(self, storage):
        """测试 PostgreSQL 连接状态属性。"""
        storage._db_connected = True
        assert storage.is_postgres_connected is True
        
        storage._db_connected = False
        assert storage.is_postgres_connected is False


class TestConvenienceFunctions:
    """测试便捷函数。"""
    
    @pytest.mark.asyncio
    async def test_store_price_function(self):
        """测试 store_price 便捷函数。"""
        # Mock global storage instance
        with patch.object(price_storage, 'store_and_publish', new_callable=AsyncMock) as mock_store:
            mock_store.return_value = {
                "redis_stored": False,
                "published": True,
                "postgres_stored": True
            }
            
            result = await store_price(
                symbol="BTC/TAKER",
                price=Decimal("95000.00"),
                real_price=Decimal("94500.00"),
                timestamp=datetime.now(timezone.utc),
                is_mixed=True
            )
            
            assert result["redis_stored"] is False
            mock_store.assert_called_once()


class TestRedisKeyFormat:
    """测试 Redis 键格式。"""
    
    def test_market_price_key_format(self):
        """测试市场价格键格式。"""
        symbol = "BTC/TAKER"
        expected_key = f"market_price:{symbol}"
        assert expected_key == "market_price:BTC/TAKER"
    
    def test_market_update_channel_format(self):
        """测试市场更新频道格式。"""
        symbol = "ETH/TAKER"
        expected_channel = f"market_update:{symbol}"
        assert expected_channel == "market_update:ETH/TAKER"


class TestPriceDataSerialization:
    """测试价格数据序列化。"""
    
    def test_decimal_serialization(self):
        """测试 Decimal 类型序列化。"""
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.12345678"),
            real_price=Decimal("94500.87654321"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=True
        )
        
        json_str = price_data.to_json()
        parsed = json.loads(json_str)
        
        # 验证 Decimal 被正确序列化为字符串
        assert parsed["price"] == "95000.12345678"
        assert parsed["real_price"] == "94500.87654321"
    
    def test_timestamp_serialization(self):
        """测试时间戳序列化。"""
        timestamp = datetime(2025, 11, 25, 10, 30, 45, tzinfo=timezone.utc)
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            real_price=Decimal("94500.00"),
            timestamp=timestamp,
            is_mixed=True
        )
        
        json_str = price_data.to_json()
        parsed = json.loads(json_str)
        
        # 验证时间戳被正确序列化为 ISO 格式
        assert "2025-11-25" in parsed["timestamp"]
        assert "10:30:45" in parsed["timestamp"]


# =============================================================================
# Property-Based Tests
# =============================================================================

# 定义生成策略
symbol_strategy = st.sampled_from(["BTC/TAKER", "ETH/TAKER", "SOL/TAKER", "DOGE/TAKER"])
price_strategy = st.decimals(
    min_value=Decimal("0.00000001"),
    max_value=Decimal("1000000.00000000"),
    places=8,
    allow_nan=False,
    allow_infinity=False
)
timestamp_strategy = st.datetimes(
    min_value=datetime(2020, 1, 1),
    max_value=datetime(2030, 12, 31),
    timezones=st.just(timezone.utc)
)


class TestPriceStorageProperties:
    """
    价格存储属性测试
    
    **Feature: price-cache-service, Property 1: 价格存储完整性**
    **Validates: Requirements 1.1, 1.2, 1.3**
    """
    
    @given(
        symbol=symbol_strategy,
        price=price_strategy,
        real_price=price_strategy,
        timestamp=timestamp_strategy,
        is_mixed=st.booleans()
    )
    @settings(max_examples=100)
    def test_property_price_storage_integrity(
        self,
        symbol: str,
        price: Decimal,
        real_price: Decimal,
        timestamp: datetime,
        is_mixed: bool
    ):
        """
        **Feature: price-cache-service, Property 1: 价格存储完整性**
        
        *对于任意*价格数据，存储到 Redis 后，从 `price_history:{symbol}` 有序集合中
        读取的数据应包含所有必需字段（symbol、price、real_price、timestamp、is_mixed），
        且 score 为毫秒级 Unix 时间戳。
        
        **Validates: Requirements 1.1, 1.2, 1.3**
        """
        # 创建价格数据
        price_data = PriceData(
            symbol=symbol,
            price=price,
            real_price=real_price,
            timestamp=timestamp,
            is_mixed=is_mixed
        )
        
        # 用于捕获 ZADD 调用参数
        captured_data = {"key": None, "score": None, "member": None}
        
        async def mock_zadd(key, mapping):
            captured_data["key"] = key
            for member, score in mapping.items():
                captured_data["member"] = member
                captured_data["score"] = score
            return 1
        
        async def run_test():
            # Mock Redis client
            mock_redis = AsyncMock()
            mock_redis.zadd = mock_zadd
            
            storage = PriceStorage()
            storage._redis_client = mock_redis
            storage._redis_connected = True
            
            # 执行存储
            result = await storage.store_to_price_history(price_data)
            return result
        
        # 运行异步测试
        result = asyncio.get_event_loop().run_until_complete(run_test())
        
        # 验证存储成功
        assert result is True
        
        # 验证键格式：price_history:{symbol}
        assert captured_data["key"] == f"price_history:{symbol}"
        
        # 验证 score 为毫秒级 Unix 时间戳
        expected_timestamp_ms = int(timestamp.timestamp() * 1000)
        assert captured_data["score"] == expected_timestamp_ms
        
        # 验证 member 包含所有必需字段
        parsed_member = json.loads(captured_data["member"])
        
        # 需求 1.3：包含 symbol、price、real_price、timestamp、is_mixed
        assert "symbol" in parsed_member
        assert "price" in parsed_member
        assert "real_price" in parsed_member
        assert "timestamp" in parsed_member
        assert "is_mixed" in parsed_member
        
        # 验证字段值正确
        assert parsed_member["symbol"] == symbol
        assert parsed_member["price"] == str(price)
        assert parsed_member["real_price"] == str(real_price)
        assert parsed_member["is_mixed"] == is_mixed


class TestPriceHistoryCleanup:
    """测试 PriceHistoryCleanup 类。"""
    
    @pytest.fixture
    def cleanup(self):
        """创建测试用的 PriceHistoryCleanup 实例。"""
        return PriceHistoryCleanup(
            ttl_seconds=120,
            cleanup_interval=30
        )
    
    def test_cleanup_initialization(self, cleanup):
        """测试清理器初始化。"""
        assert cleanup.ttl_seconds == 120
        assert cleanup.cleanup_interval == 30
        assert cleanup.is_running is False
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_entries_no_client(self, cleanup):
        """测试没有 Redis 客户端时的清理行为。"""
        result = await cleanup.cleanup_expired_entries("BTC/TAKER")
        assert result == 0
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_entries_success(self, cleanup):
        """
        测试成功清理过期条目。

        场景：总共 150 条记录，keep_count=100
        第 100 条（倒数）的时间戳为 50000ms（在 TTL 内）
        TTL 阈值计算后为 30000ms（模拟超过 TTL 的边界）
        cleanup_threshold = min(30000, 50000) = 30000
        应清理 score < 30000 的记录（即最旧的 50 条）
        """
        mock_redis = AsyncMock()
        # 模拟总共 150 条记录
        mock_redis.zcard = AsyncMock(return_value=150)
        # 模拟第 100 条记录的 score 为 50000ms（在 TTL 内）
        mock_redis.zrange = AsyncMock(return_value=[
            ('{"price": "100"}', 50000),
        ])
        mock_redis.zremrangebyscore = AsyncMock(return_value=50)

        # 使用较短的 TTL 来模拟 TTL 阈值为 30000ms 的场景
        # TTL 阈值 = 当前时间戳(ms) - ttl_seconds * 1000
        # 我们希望 TTL 阈值约为 30000ms
        # 所以 ttl_seconds 应该设为 (当前时间戳 - 30000) / 1000
        import time
        current_ts = int(time.time() * 1000)
        ttl_threshold = 30000
        ttl_seconds = (current_ts - ttl_threshold) / 1000

        cleanup.set_redis_client(mock_redis)
        cleanup._ttl_seconds = ttl_seconds

        result = await cleanup.cleanup_expired_entries("BTC/TAKER")

        assert result == 50
        mock_redis.zcard.assert_called_once()
        mock_redis.zrange.assert_called_once()
        mock_redis.zremrangebyscore.assert_called_once()

    @pytest.mark.asyncio
    async def test_cleanup_expired_entries_no_cleanup_needed(self, cleanup):
        """
        测试总记录数不足时无需清理。

        场景：总共 80 条记录，少于 keep_count=100，无需清理
        """
        mock_redis = AsyncMock()
        # 模拟只有 80 条记录，少于 keep_count
        mock_redis.zcard = AsyncMock(return_value=80)

        cleanup.set_redis_client(mock_redis)

        result = await cleanup.cleanup_expired_entries("BTC/TAKER")

        assert result == 0
        mock_redis.zcard.assert_called_once()
        # 不应调用 zremrangebyscore
        mock_redis.zremrangebyscore.assert_not_called()

    @pytest.mark.asyncio
    async def test_cleanup_expired_entries_ttl_within_keep_range(self, cleanup):
        """
        测试 TTL 阈值大于 keep_threshold_score 时的清理。

        场景：总共 150 条记录，第 100 条的 score 为 50000ms
        TTL 阈值计算后为 80000ms（大于 50000ms）
        cleanup_threshold = min(80000, 50000) = 50000
        应清理 score < 50000 的记录（即最旧的 50 条）

        注：即使 TTL 阈值大于 keep_threshold_score，score < keep_threshold_score
        的记录仍然应该被清理，因为它们既在 keep_count 条之前，也超过 TTL 时间。
        """
        mock_redis = AsyncMock()
        mock_redis.zcard = AsyncMock(return_value=150)
        # 第 100 条的 score 为 50000ms
        mock_redis.zrange = AsyncMock(return_value=[
            ('{"price": "100"}', 50000),
        ])
        mock_redis.zremrangebyscore = AsyncMock(return_value=50)

        # 设置 TTL 使得 TTL 阈值 > keep_threshold_score
        import time
        current_ts = int(time.time() * 1000)
        ttl_threshold = 80000
        ttl_seconds = (current_ts - ttl_threshold) / 1000

        cleanup.set_redis_client(mock_redis)
        cleanup._ttl_seconds = ttl_seconds

        result = await cleanup.cleanup_expired_entries("BTC/TAKER")

        assert result == 50
        mock_redis.zcard.assert_called_once()
        mock_redis.zrange.assert_called_once()
        # 应调用 zremrangebyscore 清理 score < 50000 的记录
        mock_redis.zremrangebyscore.assert_called_once_with(
            'price_history:BTC/TAKER', '-inf', '(50000'
        )

    @pytest.mark.asyncio
    async def test_cleanup_all_symbols(self, cleanup):
        """测试清理所有交易对。"""
        mock_redis = AsyncMock()
        mock_redis.zcard = AsyncMock(return_value=150)
        mock_redis.zrange = AsyncMock(return_value=[
            ('{"price": "100"}', 50000),
        ])
        mock_redis.zremrangebyscore = AsyncMock(return_value=50)

        import time
        current_ts = int(time.time() * 1000)
        ttl_threshold = 30000
        ttl_seconds = (current_ts - ttl_threshold) / 1000

        cleanup.set_redis_client(mock_redis)
        cleanup._ttl_seconds = ttl_seconds

        symbols = ["BTC/TAKER", "ETH/TAKER", "SOL/TAKER"]
        results = await cleanup.cleanup_all_symbols(symbols)

        assert len(results) == 3
        assert results["BTC/TAKER"] == 50
        assert results["ETH/TAKER"] == 50
        assert results["SOL/TAKER"] == 50
    
    @pytest.mark.asyncio
    async def test_start_stop_cleanup_task(self, cleanup):
        """测试启动和停止清理任务。"""
        mock_redis = AsyncMock()
        mock_redis.scan = AsyncMock(return_value=(0, []))
        
        cleanup.set_redis_client(mock_redis)
        
        # 启动任务
        await cleanup.start_cleanup_task()
        assert cleanup.is_running is True
        
        # 等待一小段时间
        await asyncio.sleep(0.1)
        
        # 停止任务
        await cleanup.stop_cleanup_task()
        assert cleanup.is_running is False


class TestBackfillMinuteStart:
    """
    测试分钟开头回填功能。
    
    需求：1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 6.4
    """
    
    @pytest.fixture
    def storage(self):
        """创建测试用的 PriceStorage 实例。"""
        return PriceStorage()
    
    @pytest.mark.asyncio
    async def test_backfill_minute_start_no_redis(self, storage):
        """测试 Redis 未连接时的回填行为。"""
        storage._redis_connected = False
        
        result = await storage.backfill_minute_start(
            "BTC/TAKER",
            datetime.now(timezone.utc)
        )
        
        assert result == 0
    
    @pytest.mark.asyncio
    async def test_backfill_minute_start_no_postgres(self, storage):
        """测试 PostgreSQL 未连接时的回填行为。"""
        mock_redis = AsyncMock()
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._db_connected = False
        
        result = await storage.backfill_minute_start(
            "BTC/TAKER",
            datetime.now(timezone.utc)
        )
        
        assert result == 0
    
    @pytest.mark.asyncio
    async def test_backfill_minute_start_no_records(self, storage):
        """测试 Redis 中无记录时的回填行为。"""
        mock_redis = AsyncMock()
        mock_redis.zrangebyscore = AsyncMock(return_value=[])
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._db_connected = True
        storage._session_factory = MagicMock()
        
        result = await storage.backfill_minute_start(
            "BTC/TAKER",
            datetime.now(timezone.utc)
        )
        
        assert result == 0
    
    @pytest.mark.asyncio
    async def test_backfill_minute_start_success(self, storage):
        """测试成功回填记录。"""
        # 准备测试数据
        timestamp = datetime(2025, 12, 3, 10, 30, 15, tzinfo=timezone.utc)
        minute_start = timestamp.replace(second=0, microsecond=0)
        
        # 模拟 Redis 中的价格记录
        records = [
            json.dumps({
                "symbol": "BTC/TAKER",
                "price": "95000.00",
                "real_price": "94500.00",
                "timestamp": (minute_start.replace(second=5)).isoformat(),
                "is_mixed": False
            }),
            json.dumps({
                "symbol": "BTC/TAKER",
                "price": "95100.00",
                "real_price": "94600.00",
                "timestamp": (minute_start.replace(second=10)).isoformat(),
                "is_mixed": False
            })
        ]
        
        mock_redis = AsyncMock()
        mock_redis.zrangebyscore = AsyncMock(return_value=records)
        
        # Mock session
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock()
        mock_session.commit = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        
        mock_factory = MagicMock(return_value=mock_session)
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._db_connected = True
        storage._session_factory = mock_factory
        
        result = await storage.backfill_minute_start("BTC/TAKER", timestamp)
        
        # 验证回填了 2 条记录
        assert result == 2
        
        # 验证 Redis 查询参数
        mock_redis.zrangebyscore.assert_called_once()
        call_args = mock_redis.zrangebyscore.call_args
        assert call_args[0][0] == "price_history:BTC/TAKER"
        
        # 验证 PostgreSQL 插入被调用
        assert mock_session.execute.call_count == 2
        assert mock_session.commit.call_count == 1
    
    @pytest.mark.asyncio
    async def test_backfill_minute_start_time_range(self, storage):
        """测试回填时间范围计算。"""
        timestamp = datetime(2025, 12, 3, 10, 30, 45, 123456, tzinfo=timezone.utc)
        
        # 用于捕获 zrangebyscore 调用参数
        captured_args = {}
        
        async def mock_zrangebyscore(key, min, max):
            captured_args["key"] = key
            captured_args["min"] = min
            captured_args["max"] = max
            return []
        
        mock_redis = AsyncMock()
        mock_redis.zrangebyscore = mock_zrangebyscore
        
        storage._redis_client = mock_redis
        storage._redis_connected = True
        storage._db_connected = True
        storage._session_factory = MagicMock()
        
        await storage.backfill_minute_start("BTC/TAKER", timestamp)
        
        # 验证时间范围
        minute_start = timestamp.replace(second=0, microsecond=0)
        expected_start_ms = int(minute_start.timestamp() * 1000)
        expected_end_ms = int(timestamp.timestamp() * 1000) - 1
        
        assert captured_args["min"] == expected_start_ms
        assert captured_args["max"] == expected_end_ms


class TestTailFill:
    """
    测试分钟结尾补足功能。
    
    需求：10.1, 10.2, 10.3, 10.4, 10.5
    """
    
    @pytest.fixture
    def storage(self):
        """创建测试用的 PriceStorage 实例。"""
        return PriceStorage()
    
    @pytest.mark.skip(reason="分钟结尾补足功能暂时关闭")
    @pytest.mark.asyncio
    async def test_tail_fill_triggered_when_mixed_exists(self, storage):
        """测试当同分钟内存在混合记录时触发补足。"""
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            real_price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=False
        )
        
        # Mock session
        mock_result = MagicMock()
        mock_result.rowcount = 1  # 表示插入了一条记录
        
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        
        mock_factory = MagicMock(return_value=mock_session)
        
        storage._db_connected = True
        storage._session_factory = mock_factory
        
        result = await storage.store_to_postgres(price_data)
        
        assert result is True
        mock_session.execute.assert_called_once()
        
        # 验证 SQL 包含 PRICE_ENGINE_TAIL_FILL
        call_args = mock_session.execute.call_args
        sql_text = str(call_args[0][0])
        assert "PRICE_ENGINE_TAIL_FILL" in sql_text
    
    @pytest.mark.asyncio
    async def test_tail_fill_not_triggered_when_no_mixed(self, storage):
        """测试当同分钟内不存在混合记录时不触发补足。"""
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            real_price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=False
        )
        
        # Mock session - rowcount = 0 表示没有插入记录
        mock_result = MagicMock()
        mock_result.rowcount = 0
        
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        
        mock_factory = MagicMock(return_value=mock_session)
        
        storage._db_connected = True
        storage._session_factory = mock_factory
        
        result = await storage.store_to_postgres(price_data)
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_mixed_price_stored_directly(self, storage):
        """测试混合价格直接存储。"""
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95500.00"),
            real_price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=True
        )
        
        # Mock session
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock()
        mock_session.commit = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        
        mock_factory = MagicMock(return_value=mock_session)
        
        storage._db_connected = True
        storage._session_factory = mock_factory
        
        result = await storage.store_to_postgres(price_data)
        
        assert result is True
        
        # 验证 SQL 包含 PRICE_ENGINE_MIXED
        call_args = mock_session.execute.call_args
        params = call_args[0][1]
        assert params["source"] == "PRICE_ENGINE_MIXED"


class TestTailFillIntegration:
    """
    Tail Fill 集成测试 - 使用真实数据库连接测试 SQL 执行。
    
    这些测试验证：
    1. SQL 语法正确（参数绑定、类型转换）
    2. 时区感知的 datetime 正确处理
    3. 参数类型推断不会产生歧义
    
    需求：10.1-10.5
    """
    
    @pytest.fixture
    def storage(self):
        """创建测试用的 PriceStorage 实例。"""
        return PriceStorage()
    
    @pytest.mark.asyncio
    async def test_tail_fill_sql_with_timezone_aware_datetime(self, storage):
        """
        测试 tail fill SQL 能正确处理带时区的 datetime。
        
        这个测试验证修复的 bug：
        - 使用 CAST(:check_timestamp AS timestamptz) 而不是 timestamp
        - 避免 offset-naive 和 offset-aware datetime 比较错误
        """
        # 使用带时区的 datetime
        timestamp_with_tz = datetime.now(timezone.utc)
        
        price_data = PriceData(
            symbol="TEST/TAKER",
            price=Decimal("100.00"),
            real_price=Decimal("100.00"),
            timestamp=timestamp_with_tz,
            is_mixed=False
        )
        
        # 连接到真实数据库
        await storage.connect_postgres()
        
        try:
            # 这个调用应该不会抛出异常
            # 即使没有匹配的混合记录，SQL 也应该能正确执行
            result = await storage.store_to_postgres(price_data)
            assert result is True
        finally:
            await storage.close()
    
    @pytest.mark.asyncio
    async def test_tail_fill_sql_parameter_types(self, storage):
        """
        测试 tail fill SQL 参数类型不会产生歧义。
        
        这个测试验证修复的 bug：
        - 使用独立的参数名 :check_symbol 和 :check_timestamp
        - 避免 asyncpg 的 AmbiguousParameterError
        """
        timestamp = datetime.now(timezone.utc)
        
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("95000.12345678"),
            real_price=Decimal("95000.12345678"),
            timestamp=timestamp,
            is_mixed=False
        )
        
        await storage.connect_postgres()
        
        try:
            # 多次调用确保参数绑定稳定
            for _ in range(3):
                result = await storage.store_to_postgres(price_data)
                assert result is True
        finally:
            await storage.close()
    
    @pytest.mark.skip(reason="分钟结尾补足功能暂时关闭")
    @pytest.mark.asyncio
    async def test_tail_fill_with_existing_mixed_record(self, storage):
        """
        测试当存在混合记录时，tail fill 能正确插入补足记录。
        """
        from sqlalchemy import text
        
        await storage.connect_postgres()
        
        try:
            # 先插入一条混合记录
            # 使用分钟开头的时间，确保 +30 秒后仍在同一分钟内
            from datetime import timedelta
            now = datetime.now(timezone.utc)
            base_time = now.replace(second=10, microsecond=0)  # 固定在分钟的第 10 秒
            
            mixed_price_data = PriceData(
                symbol="TAILFILL_TEST/TAKER",
                price=Decimal("100.50"),  # 不等于 real_price
                real_price=Decimal("100.00"),
                timestamp=base_time,
                is_mixed=True
            )
            
            result = await storage.store_to_postgres(mixed_price_data)
            assert result is True
            
            # 然后在同一分钟内插入一条非混合记录（第 40 秒）
            tail_time = base_time + timedelta(seconds=30)
            tail_price_data = PriceData(
                symbol="TAILFILL_TEST/TAKER",
                price=Decimal("100.00"),
                real_price=Decimal("100.00"),
                timestamp=tail_time,
                is_mixed=False
            )
            
            result = await storage.store_to_postgres(tail_price_data)
            assert result is True
            
            # 验证补足记录被插入
            async with storage._session_factory() as session:
                query = text("""
                    SELECT COUNT(*) FROM price_snapshots
                    WHERE symbol = :symbol
                      AND source = 'PRICE_ENGINE_TAIL_FILL'
                """)
                result = await session.execute(query, {"symbol": "TAILFILL_TEST/TAKER"})
                count = result.scalar()
                assert count >= 1, "应该至少有一条 TAIL_FILL 记录"
                
                # 清理测试数据
                cleanup = text("DELETE FROM price_snapshots WHERE symbol = :symbol")
                await session.execute(cleanup, {"symbol": "TAILFILL_TEST/TAKER"})
                await session.commit()
                
        finally:
            await storage.close()


class TestPriceHistoryCleanupProperties:
    """
    价格历史清理属性测试
    
    **Feature: price-cache-service, Property 4: 过期数据清理**
    **Validates: Requirements 1.4, 3.2**
    """
    
    @given(
        total_entries=st.integers(min_value=0, max_value=300),
        keep_count=st.integers(min_value=50, max_value=150)
    )
    @settings(max_examples=100)
    def test_property_expired_data_cleanup(
        self,
        total_entries: int,
        keep_count: int
    ):
        """
        **Feature: price-cache-service, Property 4: 过期数据清理**

        清理逻辑：
        1. 最近 keep_count 条记录强制保留
        2. 更早的记录如果在 TTL 时间范围内也需要保留
        3. 只有既不在最近 keep_count 条、又超过 TTL 时间范围的记录才被清理

        **Validates: Requirements 1.4, 3.2**
        """
        # 计算预期删除数量
        if total_entries <= keep_count:
            # 总记录数不足，无需清理
            expected_removed = 0
        else:
            # 假设第 keep_count 条记录的 score 为 50000ms（在 TTL 内）
            # TTL 阈值为 30000ms
            # cleanup_threshold = min(30000, 50000) = 30000 < 50000
            # 需要清理 score < 30000 的记录，假设清理 50 条
            expected_removed = 50

        async def mock_zcard(key):
            return total_entries

        async def mock_zrange(key, start, end, withscores=False):
            if total_entries > keep_count:
                # 返回第 keep_count 条记录的 score（在 TTL 内）
                return [('{"price": "100"}', 50000)]
            return []

        async def mock_zremrangebyscore(key, min_val, max_val):
            return expected_removed

        async def run_test():
            mock_redis = AsyncMock()
            mock_redis.zcard = mock_zcard
            mock_redis.zrange = mock_zrange
            mock_redis.zremrangebyscore = mock_zremrangebyscore

            import time
            current_ts = int(time.time() * 1000)
            ttl_threshold = 30000
            ttl_seconds = (current_ts - ttl_threshold) / 1000

            cleanup = PriceHistoryCleanup(
                redis_client=mock_redis,
                ttl_seconds=ttl_seconds,
                cleanup_interval=30
            )

            result = await cleanup.cleanup_expired_entries("BTC/TAKER", keep_count=keep_count)
            return result

        # 运行异步测试
        result = asyncio.get_event_loop().run_until_complete(run_test())

        # 验证返回的删除数量
        if total_entries <= keep_count:
            assert result == 0
    
    @given(
        symbols=st.lists(
            st.sampled_from(["BTC/TAKER", "ETH/TAKER", "SOL/TAKER", "DOGE/TAKER", "XRP/TAKER"]),
            min_size=1,
            max_size=5,
            unique=True
        ),
        total_entries_per_symbol=st.integers(min_value=50, max_value=200),
        keep_count=st.integers(min_value=50, max_value=100)
    )
    @settings(max_examples=100)
    def test_property_cleanup_all_symbols_completeness(
        self,
        symbols: list[str],
        total_entries_per_symbol: int,
        keep_count: int
    ):
        """
        **Feature: price-cache-service, Property 4: 过期数据清理（多交易对）**

        *对于任意*交易对列表，cleanup_all_symbols 应该清理所有交易对，
        并返回每个交易对的删除数量。

        **Validates: Requirements 1.4, 3.2, 3.4**
        """
        # 用于跟踪清理的交易对
        cleaned_symbols = []

        # 根据新逻辑计算预期删除数量
        if total_entries_per_symbol <= keep_count:
            expected_removed = 0
        else:
            # 模拟需要清理的情况
            expected_removed = 50

        async def mock_zcard(key):
            return total_entries_per_symbol

        async def mock_zrange(key, start, end, withscores=False):
            if total_entries_per_symbol > keep_count:
                # 返回第 keep_count 条记录的 score（在 TTL 内）
                return [('{"price": "100"}', 50000)]
            return []

        async def mock_zremrangebyscore(key, min_val, max_val):
            symbol = key.replace("price_history:", "")
            cleaned_symbols.append(symbol)
            return expected_removed

        async def run_test():
            mock_redis = AsyncMock()
            mock_redis.zcard = mock_zcard
            mock_redis.zrange = mock_zrange
            mock_redis.zremrangebyscore = mock_zremrangebyscore

            import time
            current_ts = int(time.time() * 1000)
            ttl_threshold = 30000
            ttl_seconds = (current_ts - ttl_threshold) / 1000

            cleanup = PriceHistoryCleanup(
                redis_client=mock_redis,
                ttl_seconds=ttl_seconds,
                cleanup_interval=30
            )

            results = await cleanup.cleanup_all_symbols(symbols, keep_count=keep_count)
            return results

        # 运行异步测试
        results = asyncio.get_event_loop().run_until_complete(run_test())

        # 验证所有交易对都被清理（只有当需要清理时才会调用）
        if expected_removed > 0:
            assert set(cleaned_symbols) == set(symbols)

        # 验证返回结果包含所有交易对
        assert set(results.keys()) == set(symbols)
        
        # 验证每个交易对的删除数量
        for symbol in symbols:
            assert results[symbol] == expected_removed
        
        # 验证总删除数量
        total_removed = sum(results.values())
        assert total_removed == len(symbols) * expected_removed


class TestDecimalPrecision:
    """测试价格精度自动检测和更新功能。"""
    
    @pytest.fixture
    def storage(self):
        """创建测试用的 PriceStorage 实例。"""
        return PriceStorage()
    
    @pytest.mark.asyncio
    async def test_check_and_update_decimal_precision_existing(self, storage):
        """测试当 decimal_precision 已存在时，不进行更新。"""
        # 模拟 Redis 连接
        storage._redis_client = AsyncMock()
        storage._redis_connected = True
        
        # 模拟 PostgreSQL 连接
        storage._session_factory = AsyncMock()
        session_mock = AsyncMock()
        # 模拟查询结果，decimal_precision 已存在
        session_mock.execute = AsyncMock(return_value=AsyncMock(fetchone=AsyncMock(return_value=( -2, ))))
        storage._session_factory.__aenter__ = AsyncMock(return_value=session_mock)
        storage._db_connected = True
        
        # 调用方法
        await storage._check_and_update_decimal_precision("BTCUSDT")
        
        # 验证 Redis 没有被调用
        storage._redis_client.zrevrange.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_check_and_update_decimal_precision_not_connected(self, storage):
        """测试当 Redis 或 PostgreSQL 未连接时，跳过检查。"""
        # 模拟 Redis 未连接
        storage._redis_client = None
        storage._redis_connected = False
        storage._db_connected = True
        
        with patch('storage.logger.warning') as mock_warning:
            await storage._check_and_update_decimal_precision("BTCUSDT")
            mock_warning.assert_called_once()
        
        # 模拟 PostgreSQL 未连接
        storage._redis_client = AsyncMock()
        storage._redis_connected = True
        storage._db_connected = False
        
        with patch('storage.logger.warning') as mock_warning:
            await storage._check_and_update_decimal_precision("BTCUSDT")
            mock_warning.assert_called_once()
    
    def test_decimal_precision_calculation(self):
        """测试价格精度计算逻辑。"""
        from decimal import Decimal
        
        # 测试不同价格格式的精度计算
        test_cases = [
            ("95000", 0),          # 0位小数
            ("95000.1", 1),        # 1位小数
            ("95000.12", 2),       # 2位小数
            ("95000.123", 3),      # 3位小数
            ("95000.1234", 4),     # 4位小数
            ("95000.12345", 5),    # 5位小数
            ("95000.123456", 6),   # 6位小数
            ("95000.1234567", 7),  # 7位小数
            ("95000.12345678", 8), # 8位小数
        ]
        
        for price_str, expected_places in test_cases:
            # 使用 Decimal 数据类型获取精度
            price_decimal = Decimal(price_str)
            
            # 获取 Decimal 的指数，指数的负值即为小数位数
            exponent = price_decimal.as_tuple().exponent
            decimal_places = abs(exponent) if exponent < 0 else 0
            
            # 对应的 decimal_precision 值为 -decimal_places
            precision = -decimal_places
            
            assert decimal_places == expected_places, f"价格 '{price_str}' 的小数位数计算错误: 预期 {expected_places}, 实际 {decimal_places}"
            assert precision == -expected_places, f"价格 '{price_str}' 的精度计算错误: 预期 {-expected_places}, 实际 {precision}"
    
    @pytest.mark.asyncio
    async def test_store_and_publish_creates_task(self, storage):
        """测试 store_and_publish 方法创建精度检查任务。"""
        from decimal import Decimal
        from datetime import datetime, timezone
        
        # 创建测试数据
        sample_price_data = PriceData(
            symbol="BTCUSDT",
            price=Decimal("95000.12"),
            real_price=Decimal("94500.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=True
        )
        
        # 模拟 Redis 连接
        storage._redis_client = AsyncMock()
        storage._redis_connected = True
        
        # 模拟 PostgreSQL 连接
        storage._session_factory = AsyncMock()
        session_mock = AsyncMock()
        storage._session_factory.__aenter__ = AsyncMock(return_value=session_mock)
        storage._db_connected = True
        
        # 模拟存储与发布方法（store_to_redis 不应被调用）
        storage.store_to_redis = AsyncMock(return_value=True)
        storage.store_to_price_history = AsyncMock(return_value=True)
        storage.publish_update = AsyncMock(return_value=True)
        
        with patch('asyncio.create_task') as mock_create_task:
            
            results = await storage.store_and_publish(sample_price_data)
            
            # 验证结果
            assert results["redis_stored"] is False
            assert results["price_history_stored"] is True
            assert results["published"] is True
            assert results["postgres_stored"] is True
            storage.store_to_redis.assert_not_called()
            
            # 验证创建了两个后台任务：PostgreSQL 存储和精度检查
            assert mock_create_task.call_count == 2
