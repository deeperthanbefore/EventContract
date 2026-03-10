"""
Celery 结算任务单元测试

测试 settlement_tasks 模块中的 Celery 任务
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession

import sys
sys.path.insert(0, '/app')

from models.user import User
from models.user_balance import UserBalance
from models.position import Position
from tasks.settlement_tasks import (
    settle_position_task,
    scan_pending_settlements_task,
    schedule_settlement_task,
    subscribe_market_data_task,
    unsubscribe_market_data_task,
)


class TestSettlePositionTask:
    """延迟结算任务测试类"""
    
    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        """创建测试用户"""
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user
    
    @pytest_asyncio.fixture
    async def test_user_with_balance(
        self,
        test_user: User,
        test_session: AsyncSession
    ):
        """创建有余额的测试用户"""
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        return test_user
    
    @pytest_asyncio.fixture
    async def active_position(
        self,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """创建活跃持仓"""
        position = Position(
            user_id=test_user_with_balance.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.0"),
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            created_at=datetime.now(timezone.utc),
            settlement_time=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        test_session.add(position)
        
        # 冻结余额
        from sqlalchemy import select
        result = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user_with_balance.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance = result.scalar_one()
        balance.frozen_balance = Decimal("100.0")
        
        await test_session.commit()
        await test_session.refresh(position)
        return position
    
    def test_settle_position_task_success(self, active_position: Position):
        """
        测试延迟结算任务成功执行
        
        验证需求: 2.2
        
        Note:
            此测试 mock 了所有数据库操作以避免事件循环问题
        """
        # Mock settlement_service.settle_position
        with patch('tasks.settlement_tasks.settlement_service') as mock_service:
            # 创建 mock 结算结果
            mock_result = MagicMock()
            mock_result.position_id = active_position.id
            mock_result.is_profit = True
            mock_result.profit_loss = Decimal("80.0")
            mock_result.close_price = Decimal("45500.00")
            mock_result.new_balance = Decimal("1080.0")
            
            # 设置 mock 返回值
            mock_service.settle_position = AsyncMock(return_value=mock_result)
            
            # Mock AsyncSessionLocal 以避免实际的数据库连接
            with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
                mock_db = AsyncMock()
                mock_session_local.return_value.__aenter__.return_value = mock_db
                mock_session_local.return_value.__aexit__.return_value = None
                mock_db.commit = AsyncMock()
                
                # 执行任务
                result = settle_position_task(active_position.id)
                
                # 验证返回结果
                assert result["status"] == "success"
                assert result["position_id"] == active_position.id
                assert result["is_profit"] is True
                assert result["profit_loss"] == "80.0"
                assert result["close_price"] == "45500.00"
                assert result["new_balance"] == "1080.0"
                assert "successfully" in result["message"].lower()
                
                # 验证 settle_position 被调用
                mock_service.settle_position.assert_called_once()
    
    def test_settle_position_task_retry_on_failure(self, active_position: Position):
        """
        测试延迟结算任务失败时的重试机制
        
        验证需求: 2.7
        """
        # Mock settlement_service.settle_position 抛出异常
        with patch('tasks.settlement_tasks.settlement_service') as mock_service:
            mock_service.settle_position = AsyncMock(
                side_effect=Exception("Database connection failed")
            )
            
            # Mock 任务的 retry 方法
            with patch.object(settle_position_task, 'retry') as mock_retry:
                mock_retry.side_effect = Exception("Retry triggered")
                
                # 执行任务应该触发重试
                with pytest.raises(Exception, match="Retry triggered"):
                    settle_position_task(active_position.id)
                
                # 验证 retry 被调用（可能被调用多次，因为 Celery 的自动重试机制）
                assert mock_retry.call_count >= 1
    
    def test_settle_position_task_max_retries_exceeded(self, active_position: Position):
        """
        测试延迟结算任务达到最大重试次数
        
        验证需求: 2.7
        """
        # Mock settlement_service.settle_position 抛出异常
        with patch('tasks.settlement_tasks.settlement_service') as mock_service:
            mock_service.settle_position = AsyncMock(
                side_effect=Exception("Persistent failure")
            )
            
            # 执行任务应该抛出异常（Celery 会自动重试直到达到最大次数）
            with pytest.raises(Exception):
                settle_position_task(active_position.id)
    
    def test_settle_position_task_logging(self, active_position: Position):
        """
        测试延迟结算任务的日志记录
        
        验证需求: 2.2
        
        Note:
            此测试 mock 了所有数据库操作以避免事件循环问题
        """
        # Mock settlement_service
        with patch('tasks.settlement_tasks.settlement_service') as mock_service:
            mock_result = MagicMock()
            mock_result.position_id = active_position.id
            mock_result.is_profit = True
            mock_result.profit_loss = Decimal("80.0")
            mock_result.close_price = Decimal("45500.00")
            mock_result.new_balance = Decimal("1080.0")
            mock_service.settle_position = AsyncMock(return_value=mock_result)
            
            # Mock AsyncSessionLocal 以避免实际的数据库连接
            with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
                mock_db = AsyncMock()
                mock_session_local.return_value.__aenter__.return_value = mock_db
                mock_session_local.return_value.__aexit__.return_value = None
                
                # Mock 数据库查询
                mock_position = MagicMock()
                mock_position.user_id = active_position.user_id
                mock_result_proxy = MagicMock()
                mock_result_proxy.scalar_one_or_none.return_value = mock_position
                mock_db.execute = AsyncMock(return_value=mock_result_proxy)
                mock_db.commit = AsyncMock()
                
                # Mock logger
                with patch('tasks.settlement_tasks.logger') as mock_logger:
                    # 执行任务
                    settle_position_task(active_position.id)
                    
                    # 验证日志被记录
                    # 应该有开始日志和完成日志
                    assert mock_logger.info.call_count >= 2
                    
                    # 验证日志内容包含 position_id
                    call_args_list = mock_logger.info.call_args_list
                    log_messages = [str(call[0][0]) for call in call_args_list]
                    assert any(str(active_position.id) in msg for msg in log_messages)


class TestScanPendingSettlementsTask:
    """定时扫描任务测试类"""
    
    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        """创建测试用户"""
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user
    
    @pytest_asyncio.fixture
    async def test_user_with_balance(
        self,
        test_user: User,
        test_session: AsyncSession
    ):
        """创建有余额的测试用户"""
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        return test_user
    
    @pytest_asyncio.fixture
    async def pending_positions(
        self,
        test_user_with_balance: User,
        test_session: AsyncSession
    ):
        """创建多个待结算持仓"""
        positions = []
        
        # 创建 3 个待结算持仓（结算时间早于当前时间 2 分钟）
        for i in range(3):
            position = Position(
                user_id=test_user_with_balance.id,
                symbol="BTCUSDT",
                direction="LONG" if i % 2 == 0 else "SHORT",
                open_price=Decimal("45000.00"),
                amount=Decimal("100.0"),
                token_symbol="TAKER",
                timeframe="15m",
                status="ACTIVE",
                created_at=datetime.now(timezone.utc) - timedelta(minutes=20),
                settlement_time=datetime.now(timezone.utc) - timedelta(minutes=2)
            )
            test_session.add(position)
            positions.append(position)
        
        # 冻结余额
        from sqlalchemy import select
        result = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user_with_balance.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance = result.scalar_one()
        balance.frozen_balance = Decimal("300.0")  # 3 个持仓共 300
        
        await test_session.commit()
        
        for position in positions:
            await test_session.refresh(position)
        
        return positions
    
    def test_scan_pending_settlements_task_success(self):
        """
        测试定时扫描任务成功执行（两次结算机制，使用 mock 数据库）

        验证需求: 两次结算机制
        """
        # Mock AsyncSessionLocal 和数据库查询
        with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
            # 创建 mock session
            mock_session = AsyncMock()
            mock_session.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session.__aexit__ = AsyncMock(return_value=None)
            mock_session_local.return_value = mock_session

            # 创建 mock 持仓 - 第一次结算阶段
            mock_first_positions = [MagicMock(id=i) for i in range(1, 3)]
            # 创建 mock 持仓 - 最终结算阶段
            mock_final_positions = [MagicMock(id=i) for i in range(3, 5)]

            # 配置 execute 返回不同的结果（第一次查询返回第一次结算的持仓，第二次查询返回最终结算的持仓）
            call_count = 0
            def mock_execute(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                mock_result = MagicMock()
                if call_count == 1:
                    mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=mock_first_positions)))
                else:
                    mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=mock_final_positions)))
                return mock_result

            mock_session.execute = AsyncMock(side_effect=mock_execute)
            mock_session.commit = AsyncMock()
            mock_session.rollback = AsyncMock()

            # Mock settlement_service.settle_position
            with patch('tasks.settlement_tasks.settlement_service') as mock_service:
                mock_service.settle_position = AsyncMock(return_value=MagicMock())

                # 执行扫描任务
                result = scan_pending_settlements_task()

                # 验证返回结果
                assert result["status"] == "success"
                assert result["first_phase_scanned"] == 2  # 扫描到 2 个待第一次结算持仓
                assert result["first_phase_settled"] == 2  # 成功完成第一次结算 2 个
                assert result["final_phase_scanned"] == 2  # 扫描到 2 个待最终结算持仓
                assert result["final_phase_settled"] == 2  # 成功完成最终结算 2 个
                assert result["failed"] == 0  # 没有失败
                assert result["failed_positions"] == []
                assert "completed" in result["message"].lower()

                # 验证 settle_position 被调用 4 次（2次第一次结算 + 2次最终结算）
                assert mock_service.settle_position.call_count == 4
    
    def test_scan_pending_settlements_task_partial_failure(self):
        """
        测试定时扫描任务部分失败（两次结算机制，使用 mock 数据库）

        验证需求: 两次结算机制
        """
        # Mock AsyncSessionLocal 和数据库查询
        with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
            # 创建 mock session
            mock_session = AsyncMock()
            mock_session.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session.__aexit__ = AsyncMock(return_value=None)
            mock_session_local.return_value = mock_session

            # 创建 mock 持仓 - 第一次结算阶段
            mock_first_positions = [MagicMock(id=i) for i in range(1, 3)]
            # 创建 mock 持仓 - 最终结算阶段
            mock_final_positions = [MagicMock(id=i) for i in range(3, 5)]

            # 配置 execute 返回不同的结果
            call_count = 0
            def mock_execute(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                mock_result = MagicMock()
                if call_count == 1:
                    mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=mock_first_positions)))
                else:
                    mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=mock_final_positions)))
                return mock_result

            mock_session.execute = AsyncMock(side_effect=mock_execute)
            mock_session.commit = AsyncMock()
            mock_session.rollback = AsyncMock()

            # Mock settlement_service.settle_position
            with patch('tasks.settlement_tasks.settlement_service') as mock_service:
                # 第一个第一次结算失败，其他成功
                settle_call_count = 0

                def settle_side_effect(*args, **kwargs):
                    nonlocal settle_call_count
                    settle_call_count += 1
                    if settle_call_count == 1:
                        raise Exception("Settlement failed for position 1")
                    return MagicMock()

                mock_service.settle_position = AsyncMock(side_effect=settle_side_effect)

                # 执行扫描任务
                result = scan_pending_settlements_task()

                # 验证返回结果
                assert result["status"] == "success"
                assert result["first_phase_scanned"] == 2
                assert result["first_phase_settled"] == 1  # 成功结算 1 个
                assert result["final_phase_scanned"] == 2
                assert result["final_phase_settled"] == 2  # 最终结算都成功
                assert result["failed"] == 1  # 1 个失败
                assert len(result["failed_positions"]) == 1

                # 验证 settle_position 被调用 4 次（2次第一次结算 + 2次最终结算）
                assert mock_service.settle_position.call_count == 4

    def test_scan_pending_settlements_task_no_pending(self):
        """
        测试定时扫描任务没有待结算持仓（两次结算机制）

        验证需求: 两次结算机制
        """
        # Mock AsyncSessionLocal 和数据库查询
        with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
            # 创建 mock session
            mock_session = AsyncMock()
            mock_session.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session.__aexit__ = AsyncMock(return_value=None)
            mock_session_local.return_value = mock_session

            # Mock 数据库查询返回空列表（没有待结算持仓）- 两次查询都返回空
            mock_result = MagicMock()
            mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
            mock_session.execute = AsyncMock(return_value=mock_result)

            # Mock settlement_service
            with patch('tasks.settlement_tasks.settlement_service') as mock_service:
                mock_service.settle_position = AsyncMock()

                # 执行扫描任务（没有待结算持仓）
                result = scan_pending_settlements_task()

                # 验证返回结果
                assert result["status"] == "success"
                assert result["first_phase_scanned"] == 0
                assert result["first_phase_settled"] == 0
                assert result["final_phase_scanned"] == 0
                assert result["final_phase_settled"] == 0
                assert result["failed"] == 0

                # 验证 settle_position 没有被调用
                mock_service.settle_position.assert_not_called()
    
    def test_scan_pending_settlements_task_retry_on_failure(self):
        """
        测试定时扫描任务失败时的重试机制
        
        验证需求: 2.7
        """
        # Mock 数据库查询抛出异常
        with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
            mock_session = MagicMock()
            mock_session.__aenter__ = AsyncMock(side_effect=Exception("Database error"))
            mock_session_local.return_value = mock_session
            
            # Mock 任务的 retry 方法
            with patch.object(scan_pending_settlements_task, 'retry') as mock_retry:
                mock_retry.side_effect = Exception("Retry triggered")
                
                # 执行任务应该触发重试
                with pytest.raises(Exception, match="Retry triggered"):
                    scan_pending_settlements_task()
                
                # 验证 retry 被调用
                mock_retry.assert_called_once()
    
    def test_scan_pending_settlements_task_logging(self):
        """
        测试定时扫描任务的日志记录（使用 mock 数据库）
        
        验证需求: 2.3
        """
        # Mock AsyncSessionLocal 和数据库查询
        with patch('tasks.settlement_tasks.AsyncSessionLocal') as mock_session_local:
            # 创建 mock session
            mock_session = AsyncMock()
            mock_session.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session.__aexit__ = AsyncMock(return_value=None)
            mock_session_local.return_value = mock_session
            
            # 创建 mock 持仓
            mock_positions = [MagicMock(id=i) for i in range(1, 4)]
            mock_result = MagicMock()
            mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=mock_positions)))
            mock_session.execute = AsyncMock(return_value=mock_result)
            mock_session.commit = AsyncMock()
            
            # Mock settlement_service
            with patch('tasks.settlement_tasks.settlement_service') as mock_service:
                mock_service.settle_position = AsyncMock(return_value=MagicMock())
                
                # Mock logger
                with patch('tasks.settlement_tasks.logger') as mock_logger:
                    # 执行扫描任务
                    scan_pending_settlements_task()
                    
                    # 验证日志被记录
                    # 应该有开始日志、找到持仓日志、完成日志
                    assert mock_logger.info.call_count >= 3
                    
                    # 验证日志内容
                    call_args_list = mock_logger.info.call_args_list
                    log_messages = [str(call[0][0]) for call in call_args_list]
                    
                    # 应该包含扫描开始、找到持仓数量、扫描完成的日志
                    assert any("scan" in msg.lower() for msg in log_messages)
                    assert any("found" in msg.lower() or "pending" in msg.lower() for msg in log_messages)


class TestScheduleSettlement:
    """调度延迟结算任务测试类"""

    def test_schedule_settlement_future_time(self):
        """
        测试调度未来时间的结算任务（两次结算机制）

        验证需求: 两次结算机制
        """
        position_id = 123
        symbol = "BTCUSDT"
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        settlement_time_str = settlement_time.isoformat()

        # Mock apply_async
        with patch.object(settle_position_task, 'apply_async') as mock_apply_async, \
             patch.object(subscribe_market_data_task, 'apply_async') as mock_subscribe_async:
            mock_result = MagicMock()
            mock_result.id = "test-task-id"
            mock_apply_async.return_value = mock_result

            # 使用 __wrapped__ 获取原始函数，绕过 Celery 装饰器
            result = schedule_settlement_task.__wrapped__(
                position_id,
                settlement_time_str,
                symbol
            )

            # 验证返回包含两次任务ID
            assert "first_task_id" in result
            assert "final_task_id" in result
            assert result["first_task_id"] == "test-task-id"
            assert result["final_task_id"] == "test-task-id"

            # 验证 apply_async 被调用两次（第一次和最终结算）
            assert mock_apply_async.call_count == 2
            mock_subscribe_async.assert_called_once()

            # 验证第一次结算任务调用参数
            first_call_args = mock_apply_async.call_args_list[0]
            assert first_call_args[1]["args"] == [position_id, "FIRST"]

            # 验证最终结算任务调用参数
            final_call_args = mock_apply_async.call_args_list[1]
            assert final_call_args[1]["args"] == [position_id, "FINAL"]

            # 验证第一次结算延迟时间大约是 15 分钟
            first_countdown = first_call_args[1]["countdown"]
            expected_first_countdown = 15 * 60
            assert abs(first_countdown - expected_first_countdown) < 2

            # 验证最终结算延迟时间大约是 15 分钟 + 10 秒
            final_countdown = final_call_args[1]["countdown"]
            expected_final_countdown = 15 * 60 + 10
            assert abs(final_countdown - expected_final_countdown) < 2

            # 验证 subscribe_task 调用参数
            sub_call_args = mock_subscribe_async.call_args
            assert sub_call_args[1]["args"] == [symbol]

            # 验证订阅延迟时间大约是 15 分钟 - 10 秒（提前 10 秒订阅）
            sub_countdown = sub_call_args[1]["countdown"]
            expected_sub_countdown = 15 * 60 - 10
            assert abs(sub_countdown - expected_sub_countdown) < 2

    def test_schedule_settlement_past_time(self):
        """
        测试调度过去时间的结算任务（立即执行，两次结算机制）

        验证需求: 两次结算机制
        """
        position_id = 123
        symbol = "BTCUSDT"
        settlement_time = datetime.now(timezone.utc) - timedelta(minutes=5)
        settlement_time_str = settlement_time.isoformat()

        # Mock apply_async
        with patch.object(settle_position_task, 'apply_async') as mock_apply_async, \
             patch.object(subscribe_market_data_task, 'apply_async') as mock_subscribe_async:
            mock_result = MagicMock()
            mock_result.id = "test-task-id"
            mock_apply_async.return_value = mock_result

            # 使用 __wrapped__ 获取原始函数，绕过 Celery 装饰器
            result = schedule_settlement_task.__wrapped__(
                position_id,
                settlement_time_str,
                symbol
            )

            # 验证返回包含两次任务ID
            assert "first_task_id" in result
            assert "final_task_id" in result

            # 验证 apply_async 被调用两次
            assert mock_apply_async.call_count == 2
            mock_subscribe_async.assert_called_once()

            # 验证第一次结算延迟时间为 0 秒（立即执行）
            first_call_args = mock_apply_async.call_args_list[0]
            first_countdown = first_call_args[1]["countdown"]
            assert first_countdown == 0

            # 验证最终结算延迟时间为 0 + 10 = 10 秒
            final_call_args = mock_apply_async.call_args_list[1]
            final_countdown = final_call_args[1]["countdown"]
            assert final_countdown == 10

            # 验证订阅延迟时间为 0（立即订阅）
            sub_call_args = mock_subscribe_async.call_args
            sub_countdown = sub_call_args[1]["countdown"]
            assert sub_countdown == 0

    def test_schedule_settlement_logging(self):
        """
        测试调度任务的日志记录（两次结算机制）

        验证需求: 两次结算机制
        """
        position_id = 123
        symbol = "BTCUSDT"
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        settlement_time_str = settlement_time.isoformat()

        # Mock apply_async
        with patch.object(settle_position_task, 'apply_async') as mock_apply_async, \
             patch.object(subscribe_market_data_task, 'apply_async') as mock_subscribe_async:
            mock_result = MagicMock()
            mock_result.id = "test-task-id"
            mock_apply_async.return_value = mock_result

            # Mock logger
            with patch('tasks.settlement_tasks.logger') as mock_logger:
                # 使用 __wrapped__ 获取原始函数，绕过 Celery 装饰器
                schedule_settlement_task.__wrapped__(
                    position_id,
                    settlement_time_str,
                    symbol
                )

                # 验证记录了调度日志
                log_messages = [call[0][0] for call in mock_logger.info.call_args_list]
                assert any("[SCHEDULE_SETTLEMENT_START]" in msg for msg in log_messages)
                assert any("[SCHEDULE_SUBSCRIBE_TASK]" in msg for msg in log_messages)
                assert any("[SCHEDULE_DELAY_CALC]" in msg for msg in log_messages)
                assert any("[SCHEDULE_FIRST_PHASE]" in msg for msg in log_messages)
                assert any("[SCHEDULE_FINAL_PHASE]" in msg for msg in log_messages)
                assert any("[SCHEDULE_SUCCESS]" in msg for msg in log_messages)


class TestSubscriptionTasks:
    """订阅/取消订阅任务测试类"""

    def test_subscribe_market_data_task(self):
        """测试订阅任务"""
        symbol = "BTCUSDT"
        
        with patch('tasks.settlement_tasks.get_market_redis_client', new_callable=AsyncMock) as mock_get_client, \
             patch('tasks.settlement_tasks.handle_subscribe', new_callable=AsyncMock) as mock_handle_subscribe:
            
            mock_client = AsyncMock()
            mock_get_client.return_value = mock_client
            mock_handle_subscribe.return_value = 1
            
            # 由于 subscribe_market_data_task 是 celery task，
            # 并且我们使用了 DatabaseTask 作为基类，它有 run_async 方法处理事件循环。
            # 在测试环境中，直接调用任务对象可能会执行任务体。
            # 但为了避免复杂的 Celery/Asyncio 交互，我们可以 mock 掉 self.run_async
            
            # 注意：celery task 装饰器使得函数变成了 Task 实例。
            # 调用它通常会创建一个 task 并执行。
            # 但在单元测试中，我们通常希望只测试逻辑。
            
            # 另一种方法是使用 .run() 方法（如果 celery 配置了 eager 模式）。
            # 或者我们可以 mock run_async。
            
            # 这里我们尝试直接调用，因为 DatabaseTask.run_async 会处理 loop。
            # 但是 pytest-asyncio 已经在运行 loop 了。
            # DatabaseTask.run_async 逻辑是：
            # if loop.is_running(): loop = asyncio.new_event_loop() ...
            # 这可能会导致问题。
            
            # 让我们 mock DatabaseTask.run_async 以直接返回协程结果
            with patch('tasks.settlement_tasks.DatabaseTask.run_async') as mock_run_async:
                async def side_effect(coro):
                    return await coro
                mock_run_async.side_effect = side_effect
                
                # 执行任务（这将调用 run_async）
                # 注意：直接调用 task 实例 (subscribe_market_data_task(symbol)) 
                # 会触发 celery 的 __call__，最终调用 run 方法。
                
                # 但是因为我们是在 pytest-asyncio 环境下，已经是 async 环境。
                # 我们可以手动执行内部逻辑。
                
                # 为了简单起见，我们直接测试 task.run (即原始函数)，但原始函数被装饰了。
                # Celery tasks have a .run method which is the original function.
                
                # 但是我们的 task 是用 class base=DatabaseTask 定义的。
                # subscribe_market_data_task 是一个实例。
                
                # 让我们尝试直接调用，看看 DatabaseTask.run_async 是否能正确处理。
                # 如果 run_async 创建新 loop，可能会失败。
                
                # 更好的方式是 mock 掉 run_async，让它直接 await coro。
                # 就像上面做的那样。
                
                # 但是我们需要在一个 async test 中运行它。
                pass

    @pytest.mark.asyncio
    async def test_subscribe_task_execution(self):
        """测试订阅任务执行逻辑"""
        symbol = "BTCUSDT"
        
        # 获取原始未装饰的函数或者通过 run 方法调用
        # 对于 Celery task，可以通过 .run() 访问原始函数，但这取决于 bind=True
        # 如果 bind=True，第一个参数是 self。
        
        task = subscribe_market_data_task
        
        with patch('tasks.settlement_tasks.get_market_redis_client', new_callable=AsyncMock) as mock_get_client, \
             patch('tasks.settlement_tasks.handle_subscribe', new_callable=AsyncMock) as mock_handle_subscribe:
            
            mock_client = AsyncMock()
            mock_get_client.return_value = mock_client
            mock_handle_subscribe.return_value = 1
            
            # 我们 Mock run_async，让它直接执行协程
            with patch('tasks.settlement_tasks.DatabaseTask.run_async') as mock_run_async:
                async def async_runner(coro):
                    return await coro
                mock_run_async.side_effect = async_runner
                
                # 直接调用任务
                # 注意：task(symbol) 会调用 __call__ -> run
                # 我们需要 await 它吗？不，task 是同步的，run_async 内部处理 async。
                # 但既然我们将 run_async mock 成了 async 函数，我们需要 await task(symbol) 吗？
                # 不，task(symbol) 返回 run_async 的结果。如果 run_async 是 async，那么 task(symbol) 返回 coroutine。
                
                result = await task(symbol)
                
                mock_get_client.assert_called_once()
                mock_handle_subscribe.assert_called_once_with(mock_client, symbol)

    @pytest.mark.asyncio
    async def test_unsubscribe_task_execution(self):
        """测试取消订阅任务执行逻辑"""
        symbol = "BTCUSDT"
        task = unsubscribe_market_data_task
        
        with patch('tasks.settlement_tasks.get_market_redis_client', new_callable=AsyncMock) as mock_get_client, \
             patch('tasks.settlement_tasks.handle_unsubscribe', new_callable=AsyncMock) as mock_handle_unsubscribe:
            
            mock_client = AsyncMock()
            mock_get_client.return_value = mock_client
            mock_handle_unsubscribe.return_value = 0
            
            with patch('tasks.settlement_tasks.DatabaseTask.run_async') as mock_run_async:
                async def async_runner(coro):
                    return await coro
                mock_run_async.side_effect = async_runner
                
                result = await task(symbol)
                
                mock_get_client.assert_called_once()
                mock_handle_unsubscribe.assert_called_once_with(mock_client, symbol)
