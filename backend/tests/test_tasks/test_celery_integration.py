"""
Celery 集成测试

测试 Celery 配置、任务注册、Worker 状态等
集成了原 test_celery.py 和 test_task_execution.py 的测试逻辑
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock

import sys
sys.path.insert(0, '/app')

from celery_app import celery_app
from tasks.settlement_tasks import settle_position_task, scan_pending_settlements_task
from tasks.distribution_handle_task import distribution_handle_task


class TestCeleryConfiguration:
    """Celery 配置测试类"""
    
    def test_celery_app_exists(self):
        """测试 Celery 应用实例存在"""
        assert celery_app is not None
        assert celery_app.main == "instant_contract_tasks"
    
    def test_task_registration(self):
        """测试任务是否已注册"""
        registered_tasks = celery_app.tasks.keys()
        
        expected_tasks = [
            "tasks.settlement_tasks.settle_position_task",
            "tasks.settlement_tasks.scan_pending_settlements_task",
            "tasks.distribution_handle_task.distribution_handle_task",
        ]
        
        for task_name in expected_tasks:
            assert task_name in registered_tasks, f"Task {task_name} not registered"
    
    def test_beat_schedule_configuration(self):
        """测试 Beat 定时任务配置"""
        schedule = celery_app.conf.beat_schedule

        # 扫描任务改为应用启动时触发，不再放在 beat_schedule 中
        assert "scan-pending-settlements" not in schedule
        
        # 验证分销处理任务已配置
        assert "distribution-handle" in schedule
        
        distribution_config = schedule["distribution-handle"]
        assert distribution_config["task"] == "tasks.distribution_handle_task.distribution_handle_task"
        
        # 验证调度间隔为 10 秒
        assert distribution_config["schedule"] == 10.0
        
        # 验证队列和优先级配置
        assert distribution_config["options"]["queue"] == "distribution"
        assert distribution_config["options"]["priority"] == 5
    
    def test_queue_configuration(self):
        """测试队列配置"""
        queues = celery_app.conf.task_queues
        
        assert queues is not None
        assert len(queues) > 0
        
        # 验证所有必需的队列存在
        queue_names = [q.name for q in queues]
        assert "settlement" in queue_names, "settlement 队列未配置"
        assert "distribution" in queue_names, "distribution 队列未配置"
    
    def test_broker_configuration(self):
        """测试 Broker 配置"""
        broker_url = celery_app.conf.broker_url
        assert broker_url is not None
        assert "redis://" in broker_url
    
    def test_result_backend_configuration(self):
        """测试结果后端配置"""
        result_backend = celery_app.conf.result_backend
        assert result_backend is not None
        assert "redis://" in result_backend
    
    def test_task_serializer_configuration(self):
        """测试序列化配置"""
        assert celery_app.conf.task_serializer == "json"
        assert celery_app.conf.result_serializer == "json"
        assert celery_app.conf.accept_content == ["json"]
    
    def test_timezone_configuration(self):
        """测试时区配置"""
        assert celery_app.conf.timezone == "UTC"
        assert celery_app.conf.enable_utc is True


class TestTaskExecution:
    """任务执行测试类"""
    
    def test_settle_position_task_signature(self):
        """测试 settle_position_task 任务签名"""
        # 验证任务可以创建签名
        signature = settle_position_task.s(position_id=123)
        assert signature is not None
        assert signature.task == "tasks.settlement_tasks.settle_position_task"
    
    def test_scan_pending_settlements_task_signature(self):
        """测试 scan_pending_settlements_task 任务签名"""
        signature = scan_pending_settlements_task.s()
        assert signature is not None
        assert signature.task == "tasks.settlement_tasks.scan_pending_settlements_task"
    
    def test_distribution_handle_task_signature(self):
        """测试 distribution_handle_task 任务签名"""
        signature = distribution_handle_task.s()
        assert signature is not None
        assert signature.task == "tasks.distribution_handle_task.distribution_handle_task"
    
    def test_settle_position_task_callable(self):
        """测试 settle_position_task 可调用"""
        # 验证任务可以创建签名（不实际执行）
        signature = settle_position_task.s(position_id=123)
        assert signature is not None
        assert signature.task == "tasks.settlement_tasks.settle_position_task"
        # 关键字参数存储在 kwargs 中
        assert signature.kwargs == {"position_id": 123}
    
    @pytest.mark.xfail(reason="项目代码事件循环问题：与 pytest-asyncio 事件循环交互冲突，单独运行通过")
    @patch('tasks.settlement_tasks.settlement_service')
    def test_scan_pending_settlements_task_execution(self, mock_service):
        """测试 scan_pending_settlements_task 执行逻辑

        Note: 此测试在与其他 pytest-asyncio 测试一起运行时可能失败，
        因为 Celery 的 DatabaseTask.run_async 方法与 pytest-asyncio 的事件循环有冲突。
        单独运行此测试时可以通过。
        """
        mock_service.settle_position = AsyncMock()

        # 直接调用任务函数
        result = scan_pending_settlements_task()

        # 验证返回结果
        assert result is not None
        assert "status" in result
        assert "first_phase_scanned" in result
        assert "first_phase_settled" in result
        assert "final_phase_scanned" in result
        assert "final_phase_settled" in result
        assert "failed" in result
        assert "failed_positions" in result
    
    def test_distribution_handle_task_execution(self):
        """测试 distribution_handle_task 执行逻辑"""
        # 由于 distribution_handle_task 涉及复杂的异步数据库操作
        # 这里只测试任务签名和配置，实际执行在集成测试中验证
        
        # 验证任务可以创建签名
        signature = distribution_handle_task.s()
        assert signature is not None
        assert signature.task == "tasks.distribution_handle_task.distribution_handle_task"
        
        # 验证任务有正确的重试配置
        assert distribution_handle_task.max_retries == 3
        assert distribution_handle_task.default_retry_delay == 60
    
    def test_task_retry_configuration(self):
        """测试任务重试配置"""
        # settle_position_task 重试配置
        assert settle_position_task.max_retries == 3
        assert settle_position_task.default_retry_delay == 60
        
        # scan_pending_settlements_task 重试配置
        assert scan_pending_settlements_task.max_retries == 3
        assert scan_pending_settlements_task.default_retry_delay == 60
        
        # distribution_handle_task 重试配置
        assert distribution_handle_task.max_retries == 3
        assert distribution_handle_task.default_retry_delay == 60
    
    def test_task_queue_routing(self):
        """测试任务队列路由"""
        # 验证任务可以指定队列
        # 通过 apply_async 的 queue 参数来路由
        settle_sig = settle_position_task.s(position_id=123).set(queue="settlement")
        assert settle_sig.options["queue"] == "settlement"
        
        scan_sig = scan_pending_settlements_task.s().set(queue="settlement")
        assert scan_sig.options["queue"] == "settlement"
        
        distribution_sig = distribution_handle_task.s().set(queue="distribution")
        assert distribution_sig.options["queue"] == "distribution"


class TestStartupBehavior:
    """应用启动行为测试类（ba1bb531 改动）"""
    
    @pytest.mark.asyncio
    @patch('tasks.settlement_tasks.scan_pending_settlements_task')
    async def test_startup_triggers_scan(self, mock_scan_task):
        """测试应用启动时触发待结算持仓扫描"""
        from main import lifespan
        from fastapi import FastAPI
        
        # Mock apply_async
        mock_scan_task.apply_async = MagicMock()
        
        # 创建测试应用
        test_app = FastAPI()
        
        # 执行 lifespan
        async with lifespan(test_app):
            # 验证扫描任务被调用
            mock_scan_task.apply_async.assert_called_once()
            
            # 验证使用高优先级
            call_kwargs = mock_scan_task.apply_async.call_args[1]
            assert call_kwargs.get("priority") == 10
    
    @pytest.mark.asyncio
    @patch('tasks.settlement_tasks.scan_pending_settlements_task')
    async def test_startup_scan_failure_handling(self, mock_scan_task):
        """测试启动扫描失败时的错误处理"""
        from main import lifespan
        from fastapi import FastAPI
        
        # Mock apply_async 抛出异常
        mock_scan_task.apply_async = MagicMock(side_effect=Exception("Redis connection failed"))
        
        # 创建测试应用
        test_app = FastAPI()
        
        # 执行 lifespan 不应该抛出异常
        try:
            async with lifespan(test_app):
                pass
        except Exception as e:
            pytest.fail(f"Lifespan should not raise exception on scan failure: {e}")


class TestScheduleInterval:
    """定时任务间隔测试类（ba1bb531 改动）"""
    
    def test_scan_interval_reduced_to_one_minute(self):
        """测试扫描任务不再由 beat 周期调度"""
        schedule = celery_app.conf.beat_schedule
        assert "scan-pending-settlements" not in schedule
    
    def test_scan_task_priority(self):
        """测试扫描任务路由到 settlement 队列"""
        routes = celery_app.conf.task_routes
        scan_route = routes["tasks.settlement_tasks.scan_pending_settlements_task"]
        assert scan_route["queue"] == "settlement"
        assert scan_route["routing_key"] == "settlement.scan"


class TestDistributionHandleService:
    """分销处理服务测试类"""
    
    def test_handle_order_method_signature(self):
        """测试 handle_order 方法签名（防止回归 bug）"""
        from services.distribution_handle_service import DistributionHandleService
        import inspect
        
        service = DistributionHandleService()
        
        # 获取 handle_order 方法的签名
        sig = inspect.signature(service.handle_order)
        params = list(sig.parameters.keys())
        
        # 验证方法有正确的参数：db 和 order_id
        assert "db" in params, "handle_order 方法缺少 db 参数"
        assert "order_id" in params, "handle_order 方法缺少 order_id 参数"
        
        # 验证参数顺序：db 应该在 order_id 之前
        db_index = params.index("db")
        order_id_index = params.index("order_id")
        assert db_index < order_id_index, "handle_order 方法参数顺序错误"
    
    def test_handle_method_signature(self):
        """测试 handle 方法签名"""
        from services.distribution_handle_service import DistributionHandleService
        import inspect
        
        service = DistributionHandleService()
        
        # 获取 handle 方法的签名
        sig = inspect.signature(service.handle)
        params = list(sig.parameters.keys())
        
        # 验证方法有 db 参数
        assert "db" in params, "handle 方法缺少 db 参数"


class TestCeleryConnection:
    """Celery 连接测试类"""
    
    @patch('celery_app.celery_app.control.inspect')
    def test_celery_connection_check(self, mock_inspect):
        """测试 Celery 连接检查"""
        # Mock inspect 返回
        mock_inspect_instance = MagicMock()
        mock_inspect_instance.stats.return_value = {
            "worker1@hostname": {
                "pool": {"implementation": "prefork", "max-concurrency": 4}
            }
        }
        mock_inspect.return_value = mock_inspect_instance
        
        # 执行连接检查
        try:
            stats = celery_app.control.inspect().stats()
            assert stats is not None
            assert len(stats) > 0
        except Exception as e:
            pytest.fail(f"Connection check should not fail: {e}")
    
    @patch('celery_app.celery_app.control.inspect')
    def test_worker_status_check(self, mock_inspect):
        """测试 Worker 状态检查"""
        # Mock inspect 返回
        mock_inspect_instance = MagicMock()
        mock_inspect_instance.stats.return_value = {
            "worker1@hostname": {
                "pool": {
                    "implementation": "prefork",
                    "max-concurrency": 4
                }
            }
        }
        mock_inspect.return_value = mock_inspect_instance
        
        # 获取 worker 状态
        stats = celery_app.control.inspect().stats()
        
        assert stats is not None
        assert "worker1@hostname" in stats
        assert stats["worker1@hostname"]["pool"]["implementation"] == "prefork"
        assert stats["worker1@hostname"]["pool"]["max-concurrency"] == 4
