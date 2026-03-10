"""
Priority Queue Manager Tests

测试优先队列管理器的核心功能：
- 优先队列排序不变性
- 过期目标自动清理
- 获取下一个有效目标
- 检查是否存在未来目标

需求：3.1-3.6, 26.1-26.6
"""

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from hypothesis import given, settings as hypothesis_settings, strategies as st

from priority_queue import (
    PriceTarget,
    PriorityQueueManager,
    priority_queue_manager,
)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def queue_manager():
    """创建一个新的优先队列管理器实例。"""
    manager = PriorityQueueManager()
    yield manager
    # 清理
    manager.clear()


@pytest.fixture
def sample_targets():
    """创建示例价格目标列表。"""
    now = datetime.now(timezone.utc)
    return [
        PriceTarget(
            id=1,
            symbol="BTC/TAKER",
            target_time=now + timedelta(hours=1),
            target_price=Decimal("95000.00"),
        ),
        PriceTarget(
            id=2,
            symbol="BTC/TAKER",
            target_time=now + timedelta(hours=2),
            target_price=Decimal("96000.00"),
        ),
        PriceTarget(
            id=3,
            symbol="ETH/TAKER",
            target_time=now + timedelta(hours=1),
            target_price=Decimal("3500.00"),
        ),
    ]


# ============================================================================
# Unit Tests
# ============================================================================

class TestPriceTarget:
    """PriceTarget 数据类测试。"""
    
    def test_price_target_creation(self):
        """测试价格目标创建。"""
        now = datetime.now(timezone.utc)
        target = PriceTarget(
            id=1,
            symbol="BTC/TAKER",
            target_time=now,
            target_price=Decimal("95000.00"),
        )
        
        assert target.id == 1
        assert target.symbol == "BTC/TAKER"
        assert target.target_time == now
        assert target.target_price == Decimal("95000.00")
        assert target.is_active is True
    
    def test_price_target_ordering(self):
        """测试价格目标按 target_time 排序。"""
        now = datetime.now(timezone.utc)
        
        target1 = PriceTarget(
            id=1,
            symbol="BTC/TAKER",
            target_time=now + timedelta(hours=2),
            target_price=Decimal("96000.00"),
        )
        target2 = PriceTarget(
            id=2,
            symbol="BTC/TAKER",
            target_time=now + timedelta(hours=1),
            target_price=Decimal("95000.00"),
        )
        
        # target2 应该小于 target1（因为 target_time 更早）
        assert target2 < target1
    
    def test_price_target_timezone_awareness(self):
        """测试价格目标时区感知。"""
        # 创建无时区的 datetime
        naive_time = datetime(2025, 11, 25, 10, 0, 0)
        target = PriceTarget(
            id=1,
            symbol="BTC/TAKER",
            target_time=naive_time,
            target_price=Decimal("95000.00"),
        )
        
        # 应该自动添加 UTC 时区
        assert target.target_time.tzinfo is not None


class TestPriorityQueueManager:
    """优先队列管理器测试。"""
    
    def test_load_targets(self, queue_manager, sample_targets):
        """测试加载价格目标。"""
        queue_manager.load_targets(sample_targets)
        
        # 验证队列创建
        assert "BTC/TAKER" in queue_manager.get_all_symbols()
        assert "ETH/TAKER" in queue_manager.get_all_symbols()
        
        # 验证队列大小
        assert queue_manager.get_queue_size("BTC/TAKER") == 2
        assert queue_manager.get_queue_size("ETH/TAKER") == 1
    
    def test_get_next_target(self, queue_manager, sample_targets):
        """测试获取下一个有效目标。"""
        queue_manager.load_targets(sample_targets)
        
        # 获取 BTC/TAKER 的下一个目标
        next_target = queue_manager.get_next_target("BTC/TAKER")
        
        assert next_target is not None
        assert next_target.symbol == "BTC/TAKER"
        # 应该是时间最早的目标（id=1）
        assert next_target.id == 1
    
    def test_get_next_target_nonexistent_symbol(self, queue_manager):
        """测试获取不存在交易对的下一个目标。"""
        next_target = queue_manager.get_next_target("NONEXISTENT/TAKER")
        assert next_target is None
    
    def test_has_future_targets(self, queue_manager, sample_targets):
        """测试检查是否存在未来目标。"""
        queue_manager.load_targets(sample_targets)
        
        assert queue_manager.has_future_targets("BTC/TAKER") is True
        assert queue_manager.has_future_targets("ETH/TAKER") is True
        assert queue_manager.has_future_targets("NONEXISTENT/TAKER") is False
    
    def test_update_target(self, queue_manager):
        """测试更新指定交易对的目标队列。"""
        now = datetime.now(timezone.utc)
        
        # 初始加载
        initial_targets = [
            PriceTarget(
                id=1,
                symbol="BTC/TAKER",
                target_time=now + timedelta(hours=1),
                target_price=Decimal("95000.00"),
            ),
        ]
        queue_manager.load_targets(initial_targets)
        assert queue_manager.get_queue_size("BTC/TAKER") == 1
        
        # 更新队列
        new_targets = [
            PriceTarget(
                id=2,
                symbol="BTC/TAKER",
                target_time=now + timedelta(hours=2),
                target_price=Decimal("96000.00"),
            ),
            PriceTarget(
                id=3,
                symbol="BTC/TAKER",
                target_time=now + timedelta(hours=3),
                target_price=Decimal("97000.00"),
            ),
        ]
        queue_manager.update_target("BTC/TAKER", new_targets)
        
        # 验证更新
        assert queue_manager.get_queue_size("BTC/TAKER") == 2
        next_target = queue_manager.get_next_target("BTC/TAKER")
        assert next_target.id == 2
    
    def test_remove_target(self, queue_manager, sample_targets):
        """测试移除指定的价格目标。"""
        queue_manager.load_targets(sample_targets)
        
        # 移除 id=1 的目标
        result = queue_manager.remove_target("BTC/TAKER", 1)
        assert result is True
        assert queue_manager.get_queue_size("BTC/TAKER") == 1
        
        # 下一个目标应该是 id=2
        next_target = queue_manager.get_next_target("BTC/TAKER")
        assert next_target.id == 2
    
    def test_remove_nonexistent_target(self, queue_manager, sample_targets):
        """测试移除不存在的目标。"""
        queue_manager.load_targets(sample_targets)
        
        result = queue_manager.remove_target("BTC/TAKER", 999)
        assert result is False
    
    def test_cleanup_expired(self, queue_manager):
        """测试清理过期目标。"""
        now = datetime.now(timezone.utc)
        
        # 创建包含过期目标的列表
        targets = [
            PriceTarget(
                id=1,
                symbol="BTC/TAKER",
                target_time=now - timedelta(hours=1),  # 过期
                target_price=Decimal("94000.00"),
            ),
            PriceTarget(
                id=2,
                symbol="BTC/TAKER",
                target_time=now + timedelta(hours=1),  # 未过期
                target_price=Decimal("95000.00"),
            ),
        ]
        
        # 直接设置队列（绕过 load_targets 的过滤）
        import heapq
        queue_manager._queues["BTC/TAKER"] = []
        for t in targets:
            heapq.heappush(queue_manager._queues["BTC/TAKER"], t)
        
        # 清理过期目标
        cleaned = queue_manager.cleanup_expired()
        
        assert cleaned == 1
        assert queue_manager.get_queue_size("BTC/TAKER") == 1
        
        # 剩余的应该是未过期的目标
        next_target = queue_manager.get_next_target("BTC/TAKER")
        assert next_target.id == 2
    
    def test_clear(self, queue_manager, sample_targets):
        """测试清空所有队列。"""
        queue_manager.load_targets(sample_targets)
        assert queue_manager.get_total_targets_count() > 0
        
        queue_manager.clear()
        
        assert queue_manager.get_total_targets_count() == 0
        assert len(queue_manager.get_all_symbols()) == 0


class TestExpiredTargetAutoCleanup:
    """过期目标自动清理测试。"""
    
    def test_get_next_target_auto_cleanup(self, queue_manager):
        """测试 get_next_target 自动清理过期目标。"""
        now = datetime.now(timezone.utc)
        
        # 创建包含过期目标的列表
        targets = [
            PriceTarget(
                id=1,
                symbol="BTC/TAKER",
                target_time=now - timedelta(hours=2),  # 过期
                target_price=Decimal("93000.00"),
            ),
            PriceTarget(
                id=2,
                symbol="BTC/TAKER",
                target_time=now - timedelta(hours=1),  # 过期
                target_price=Decimal("94000.00"),
            ),
            PriceTarget(
                id=3,
                symbol="BTC/TAKER",
                target_time=now + timedelta(hours=1),  # 未过期
                target_price=Decimal("95000.00"),
            ),
        ]
        
        # 直接设置队列
        import heapq
        queue_manager._queues["BTC/TAKER"] = []
        for t in targets:
            heapq.heappush(queue_manager._queues["BTC/TAKER"], t)
        
        # 调用 get_next_target 应该自动清理过期目标
        next_target = queue_manager.get_next_target("BTC/TAKER")
        
        # 应该返回未过期的目标
        assert next_target is not None
        assert next_target.id == 3
        
        # 队列中应该只剩下一个目标
        assert queue_manager.get_queue_size("BTC/TAKER") == 1
    
    def test_has_future_targets_auto_cleanup(self, queue_manager):
        """测试 has_future_targets 自动清理过期目标。"""
        now = datetime.now(timezone.utc)
        
        # 创建只有过期目标的列表
        targets = [
            PriceTarget(
                id=1,
                symbol="BTC/TAKER",
                target_time=now - timedelta(hours=1),  # 过期
                target_price=Decimal("94000.00"),
            ),
        ]
        
        # 直接设置队列
        import heapq
        queue_manager._queues["BTC/TAKER"] = []
        for t in targets:
            heapq.heappush(queue_manager._queues["BTC/TAKER"], t)
        
        # 调用 has_future_targets 应该返回 False（因为所有目标都过期了）
        assert queue_manager.has_future_targets("BTC/TAKER") is False


# ============================================================================
# Property-Based Tests
# ============================================================================

# Hypothesis 策略：生成有效的价格目标
@st.composite
def price_target_strategy(draw):
    """生成随机价格目标的策略。"""
    now = datetime.now(timezone.utc)
    
    # 生成未来的时间偏移（1 分钟到 24 小时）
    offset_minutes = draw(st.integers(min_value=1, max_value=1440))
    target_time = now + timedelta(minutes=offset_minutes)
    
    # 生成价格（0.01 到 1000000）
    price_str = draw(st.decimals(
        min_value=Decimal("0.01"),
        max_value=Decimal("1000000"),
        places=8,
        allow_nan=False,
        allow_infinity=False,
    ))
    
    # 生成 ID
    target_id = draw(st.integers(min_value=1, max_value=1000000))
    
    return PriceTarget(
        id=target_id,
        symbol="BTC/TAKER",
        target_time=target_time,
        target_price=price_str,
    )


@st.composite
def price_target_list_strategy(draw, min_size=1, max_size=20):
    """生成价格目标列表的策略。"""
    size = draw(st.integers(min_value=min_size, max_value=max_size))
    targets = []
    
    now = datetime.now(timezone.utc)
    
    for i in range(size):
        # 生成未来的时间偏移（1 分钟到 24 小时）
        offset_minutes = draw(st.integers(min_value=1, max_value=1440))
        target_time = now + timedelta(minutes=offset_minutes)
        
        # 生成价格
        price_str = draw(st.decimals(
            min_value=Decimal("0.01"),
            max_value=Decimal("1000000"),
            places=8,
            allow_nan=False,
            allow_infinity=False,
        ))
        
        targets.append(PriceTarget(
            id=i + 1,
            symbol="BTC/TAKER",
            target_time=target_time,
            target_price=price_str,
        ))
    
    return targets


class TestPriorityQueueProperties:
    """
    优先队列属性测试。
    
    **Feature: managed-market-price-engine, Property 1: 优先队列排序不变性**
    **Validates: Requirements 3.2**
    """
    
    @given(targets=price_target_list_strategy(min_size=1, max_size=20))
    @hypothesis_settings(max_examples=100)
    def test_priority_queue_ordering_invariant(self, targets):
        """
        属性 1：优先队列排序不变性
        
        *对于任意*价格目标列表，加载到优先队列后，队列中的目标应按 
        target_time 升序排序，且队首元素应是时间最早的目标。
        
        **Feature: managed-market-price-engine, Property 1: 优先队列排序不变性**
        **Validates: Requirements 3.2**
        """
        manager = PriorityQueueManager()
        manager.load_targets(targets)
        
        # 获取队列中的所有目标（按顺序弹出）
        symbol = "BTC/TAKER"
        queue = manager._queues.get(symbol, [])
        
        if not queue:
            return  # 空队列，跳过
        
        # 验证排序：每个元素的 target_time 应该 <= 下一个元素的 target_time
        import heapq
        sorted_targets = []
        temp_queue = queue.copy()
        
        while temp_queue:
            sorted_targets.append(heapq.heappop(temp_queue))
        
        for i in range(len(sorted_targets) - 1):
            assert sorted_targets[i].target_time <= sorted_targets[i + 1].target_time, \
                f"Queue not sorted: {sorted_targets[i].target_time} > {sorted_targets[i + 1].target_time}"
        
        # 验证队首是时间最早的
        first_target = manager.get_next_target(symbol)
        if first_target:
            min_time = min(t.target_time for t in targets if t.target_time >= datetime.now(timezone.utc))
            assert first_target.target_time == min_time or first_target.target_time <= min_time + timedelta(seconds=1), \
                f"First target time {first_target.target_time} is not the minimum {min_time}"


class TestExpiredTargetCleanupProperties:
    """
    过期目标清理属性测试。
    
    **Feature: managed-market-price-engine, Property 6: 过期目标自动清理**
    **Validates: Requirements 3.6, 26.2, 26.3**
    """
    
    @given(
        future_count=st.integers(min_value=0, max_value=10),
        expired_count=st.integers(min_value=0, max_value=10),
    )
    @hypothesis_settings(max_examples=100)
    def test_expired_target_auto_cleanup(self, future_count, expired_count):
        """
        属性 6：过期目标自动清理
        
        *对于任意*包含过期目标（target_time < 当前时间）的优先队列，
        调用查询函数后返回的目标应始终是未来的有效目标，
        且队列中不应包含过期目标。
        
        **Feature: managed-market-price-engine, Property 6: 过期目标自动清理**
        **Validates: Requirements 3.6, 26.2, 26.3**
        """
        if future_count == 0 and expired_count == 0:
            return  # 跳过空测试
        
        manager = PriorityQueueManager()
        now = datetime.now(timezone.utc)
        
        # 创建过期目标
        expired_targets = []
        for i in range(expired_count):
            expired_targets.append(PriceTarget(
                id=i + 1,
                symbol="BTC/TAKER",
                target_time=now - timedelta(hours=i + 1),
                target_price=Decimal("90000.00") + Decimal(str(i * 1000)),
            ))
        
        # 创建未来目标
        future_targets = []
        for i in range(future_count):
            future_targets.append(PriceTarget(
                id=expired_count + i + 1,
                symbol="BTC/TAKER",
                target_time=now + timedelta(hours=i + 1),
                target_price=Decimal("95000.00") + Decimal(str(i * 1000)),
            ))
        
        # 直接设置队列（包含过期和未来目标）
        import heapq
        manager._queues["BTC/TAKER"] = []
        for t in expired_targets + future_targets:
            heapq.heappush(manager._queues["BTC/TAKER"], t)
        
        # 调用 get_next_target（会自动清理过期目标）
        next_target = manager.get_next_target("BTC/TAKER")
        
        # 验证结果
        if future_count == 0:
            # 如果没有未来目标，应该返回 None
            assert next_target is None, \
                f"Expected None when no future targets, got {next_target}"
        else:
            # 如果有未来目标，返回的目标应该是未来的
            assert next_target is not None, \
                "Expected a future target, got None"
            assert next_target.target_time >= now, \
                f"Returned target is expired: {next_target.target_time} < {now}"
        
        # 验证队列中没有过期目标
        queue = manager._queues.get("BTC/TAKER", [])
        for target in queue:
            assert target.target_time >= now, \
                f"Queue contains expired target: {target.target_time} < {now}"


# ============================================================================
# Async Tests
# ============================================================================

class TestAsyncOperations:
    """异步操作测试。"""
    
    @pytest.mark.asyncio
    async def test_start_and_stop_cleanup_task(self, queue_manager):
        """测试启动和停止清理任务。"""
        # 启动清理任务
        await queue_manager.start_cleanup_task()
        assert queue_manager._cleanup_task is not None
        
        # 等待一小段时间
        await asyncio.sleep(0.1)
        
        # 停止清理任务
        await queue_manager.stop_cleanup_task()
        assert queue_manager._cleanup_task is None
    
    @pytest.mark.asyncio
    async def test_cleanup_task_duplicate_start(self, queue_manager):
        """测试重复启动清理任务。"""
        await queue_manager.start_cleanup_task()
        task1 = queue_manager._cleanup_task
        
        # 再次启动应该不会创建新任务
        await queue_manager.start_cleanup_task()
        task2 = queue_manager._cleanup_task
        
        assert task1 is task2
        
        # 清理
        await queue_manager.stop_cleanup_task()
