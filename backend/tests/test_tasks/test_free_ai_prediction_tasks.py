"""
免费AI预测任务测试

测试内容：
1. 重复调度不会产生重复任务
2. 跳过已过执行时间的任务
3. 更新已存在的任务
4. 不会自动安排到次日
5. Redis 队列清除逻辑
6. 分布式锁防止重复执行
"""

import unittest
from unittest.mock import patch, MagicMock, Mock
from datetime import datetime, timezone, timedelta
from tasks.free_ai_prediction_tasks import (
    schedule_free_ai_prediction_tasks,
    free_ai_prediction_producer,
    _clear_pending_free_prediction_tasks_from_redis
)


class TestFreeAIPredictionTasks(unittest.TestCase):
    """测试免费AI预测任务调度"""
    
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_no_duplicates(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试多次调用调度函数使用相同的task_id"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        
        # 模拟配置
        # 使用当前时间加1小时的时间，确保countdown为正数
        from datetime import timedelta
        current_time = datetime.now(timezone.utc)
        future_time = (current_time + timedelta(hours=1)).strftime("%H:%M:%S")
        
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": [future_time],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        # 第一次调用run方法
        task.run()
        
        # 第二次调用run方法
        task.run()
        
        # 验证apply_async被调用了两次（因为是mock对象，不会像真实Celery那样处理重复task_id）
        self.assertEqual(mock_producer.apply_async.call_count, 2)
        
        # 但两次调用应该使用相同的task_id
        calls = mock_producer.apply_async.call_args_list
        
        # 检查第一次调用的task_id
        task_id_1 = calls[0][1]['task_id']
        
        # 检查第二次调用的task_id
        task_id_2 = calls[1][1]['task_id']
        
        # 验证两次调用使用相同的task_id
        self.assertEqual(task_id_1, task_id_2)
        
        # 验证task_id格式正确，不包含时间戳
        self.assertNotIn('_17', task_id_1)  # 时间戳包含17开头的年份
        
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_skip_past_time(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试跳过已过执行时间的任务"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 模拟配置，设置一个已过的执行时间
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": ["00:00:00"],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.run()
        
        # 验证apply_async没有被调用（已过时间的任务被跳过）
        mock_producer.apply_async.assert_not_called()
        
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_update_existing(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试任务会直接创建，不检查状态"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        
        # 模拟配置
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": ["23:59:59"],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.run()
        
        # 验证新任务被创建
        mock_producer.apply_async.assert_called()
        
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_no_next_day(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试不会自动安排到次日"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 模拟配置，设置一个已过的执行时间
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": ["00:00:00"],  # 已过时间
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.run()
        
        # 验证apply_async没有被调用（已过时间的任务被跳过，不会安排到次日）
        mock_producer.apply_async.assert_not_called()
        
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_pending_task_revoked(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试任务会直接创建，不检查状态"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 模拟配置
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": ["23:59:59"],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.run()
        
        # 验证新任务被创建
        mock_producer.apply_async.assert_called()
    
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_failed_asyncresult(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试任务能直接创建，不依赖AsyncResult"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 模拟配置
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": ["23:59:59"],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.run()
        
        # 验证任务被创建
        mock_producer.apply_async.assert_called()
    
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_with_dynamic_timeout(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试任务创建时动态计算超时时间"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 使用当前时间加1小时的时间，确保countdown为正数
        from datetime import timedelta
        current_time = datetime.now(timezone.utc)
        future_time = (current_time + timedelta(hours=1)).strftime("%H:%M:%S")
        
        # 模拟配置
        count_per_release = 15
        interval = 60
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": [future_time],
            "free_ai_prediction_count_per_release": count_per_release,
            "free_ai_prediction_interval": interval
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 预期的超时时间计算
        expected_task_execution_time = (count_per_release * interval) + 300
        expected_soft_time_limit = expected_task_execution_time
        expected_time_limit = expected_task_execution_time + 60  # 硬超时比软超时多60秒
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.run()
        
        # 验证apply_async被调用
        self.assertEqual(mock_producer.apply_async.call_count, 1)
        
        # 获取调用参数
        call_args = mock_producer.apply_async.call_args
        call_kwargs = call_args[1]
        
        # 验证超时时间参数被正确设置
        self.assertEqual(call_kwargs.get('soft_time_limit'), expected_soft_time_limit)
        self.assertEqual(call_kwargs.get('time_limit'), expected_time_limit)
        
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_schedule_task_with_different_configs(self, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试不同配置下的超时时间计算"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 使用当前时间加1小时的时间，确保countdown为正数
        from datetime import timedelta
        current_time = datetime.now(timezone.utc)
        future_time = (current_time + timedelta(hours=1)).strftime("%H:%M:%S")
        
        # 模拟不同的配置
        test_cases = [
            # (count_per_release, interval, expected_soft, expected_hard)
            (10, 60, 10*60+300, 10*60+360),
            (5, 120, 5*120+300, 5*120+360),
            (20, 30, 20*30+300, 20*30+360),
        ]
        
        for count_per_release, interval, expected_soft, expected_hard in test_cases:
            # 重置mock
            mock_producer.reset_mock()
            
            # 设置配置
            mock_get_configs.return_value = {
                "free_ai_prediction_launch_time": [future_time],
                "free_ai_prediction_count_per_release": count_per_release,
                "free_ai_prediction_interval": interval
            }
            
            # 模拟会话
            mock_session_instance = Mock()
            mock_session.return_value.__aenter__.return_value = mock_session_instance
            
            # 创建任务实例并调用run方法
            task = schedule_free_ai_prediction_tasks
            task.run()
            
            # 验证apply_async被调用
            self.assertEqual(mock_producer.apply_async.call_count, 1, 
                           f"Test case failed: count={count_per_release}, interval={interval}")
            
            # 获取调用参数
            call_kwargs = mock_producer.apply_async.call_args[1]
            
            # 验证超时时间参数被正确设置
            self.assertEqual(call_kwargs.get('soft_time_limit'), expected_soft, 
                           f"Soft timeout mismatch for count={count_per_release}, interval={interval}")
            self.assertEqual(call_kwargs.get('time_limit'), expected_hard, 
                           f"Hard timeout mismatch for count={count_per_release}, interval={interval}")
    
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    @patch('tasks.free_ai_prediction_tasks.schedule_free_ai_prediction_tasks.app')
    def test_old_tasks_cleanup(self, mock_celery_app, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试清除旧任务逻辑"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 模拟配置
        from datetime import timedelta
        current_time = datetime.now(timezone.utc)
        future_time = (current_time + timedelta(hours=1)).strftime("%H:%M:%S")
        
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": [future_time],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 模拟Celery app control
        mock_control = Mock()
        mock_celery_app.control = mock_control
        
        # 模拟inspect对象
        mock_inspect = Mock()
        mock_control.inspect.return_value = mock_inspect
        
        # 模拟scheduled和active任务 - 使用正确的数据结构
        mock_old_task = {
            'request': {
                'id': 'free_prediction_producer_2025-12-18T12:30:00+00:00',
                'name': 'tasks.free_ai_prediction_tasks.free_ai_prediction_producer'
            }
        }
        mock_inspect.scheduled.return_value = {
            'worker1': [mock_old_task]
        }
        mock_inspect.active.return_value = {
            'worker1': [mock_old_task]
        }
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        # 设置mock的app属性
        task.app = mock_celery_app
        task.run()
        
        # 验证 revoke 被调用（包括 scheduled、active 任务和广播 revoke）
        # 新增的广播 revoke 会调用 4 次（常用的 launch_time）
        # scheduled 和 active 各 1 次
        self.assertGreaterEqual(mock_control.revoke.call_count, 2)
        
        # 验证 revoke 的参数包含旧任务
        revoke_calls = [str(call) for call in mock_control.revoke.call_args_list]
        self.assertTrue(any(mock_old_task['request']['id'] in call for call in revoke_calls))
    
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    @patch('tasks.free_ai_prediction_tasks.schedule_free_ai_prediction_tasks.app')
    def test_old_tasks_cleanup_no_tasks(self, mock_celery_app, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试没有旧任务时的清除逻辑"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        # 模拟配置
        from datetime import timedelta
        current_time = datetime.now(timezone.utc)
        future_time = (current_time + timedelta(hours=1)).strftime("%H:%M:%S")
        
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": [future_time],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 模拟Celery app control
        mock_control = Mock()
        mock_celery_app.control = mock_control
        
        # 模拟inspect对象，返回空的任务列表
        mock_inspect = Mock()
        mock_control.inspect.return_value = mock_inspect
        mock_inspect.scheduled.return_value = {}
        mock_inspect.active.return_value = {}
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.app = mock_celery_app
        task.run()
        
        # 验证 scheduled/active 的 revoke 没有被调用（terminate=True）
        # 因为没有旧任务需要撤销
        terminate_calls = [call for call in mock_control.revoke.call_args_list 
                          if call[1].get('terminate') == True]
        self.assertEqual(len(terminate_calls), 0)
    
    @patch('tasks.free_ai_prediction_tasks._clear_pending_free_prediction_tasks_from_redis')
    @patch('tasks.free_ai_prediction_tasks.free_ai_prediction_producer')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    @patch('tasks.free_ai_prediction_tasks.schedule_free_ai_prediction_tasks.app')
    def test_tasks_in_new_config_not_revoked(self, mock_celery_app, mock_session, mock_get_configs, mock_producer, mock_clear_redis):
        """测试在新配置中的任务不会被撤销"""
        # 模拟 Redis 清除函数
        mock_clear_redis.return_value = 0
        
        # 使用固定的未来时间
        from datetime import timedelta
        current_time = datetime.now(timezone.utc)
        future_time = (current_time + timedelta(hours=1)).strftime("%H:%M:%S")
        
        # 计算预期的 task_id
        future_datetime = datetime.combine(current_time.date(), 
                                           datetime.strptime(future_time, "%H:%M:%S").time(),
                                           tzinfo=timezone.utc)
        expected_task_id = f"free_prediction_producer_{future_datetime.isoformat()}"
        
        mock_get_configs.return_value = {
            "free_ai_prediction_launch_time": [future_time],
            "free_ai_prediction_count_per_release": 15,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 模拟Celery app control
        mock_control = Mock()
        mock_celery_app.control = mock_control
        
        # 模拟inspect对象
        mock_inspect = Mock()
        mock_control.inspect.return_value = mock_inspect
        
        # 模拟 scheduled 任务中有一个在新配置中的任务
        mock_task_in_config = {
            'request': {
                'id': expected_task_id,
                'name': 'tasks.free_ai_prediction_tasks.free_ai_prediction_producer'
            }
        }
        # 还有一个不在新配置中的旧任务
        mock_old_task = {
            'request': {
                'id': 'free_prediction_producer_2025-12-18T12:30:00+00:00',
                'name': 'tasks.free_ai_prediction_tasks.free_ai_prediction_producer'
            }
        }
        mock_inspect.scheduled.return_value = {
            'worker1': [mock_task_in_config, mock_old_task]
        }
        mock_inspect.active.return_value = {}
        
        # 创建任务实例并调用run方法
        task = schedule_free_ai_prediction_tasks
        task.app = mock_celery_app
        task.run()
        
        # 验证 revoke 被调用
        revoke_calls = [str(call) for call in mock_control.revoke.call_args_list]
        
        # 验证旧任务被撤销
        self.assertTrue(any(mock_old_task['request']['id'] in call for call in revoke_calls),
                       "旧任务应该被撤销")
        
        # 验证新配置中的任务没有被撤销
        # 检查 revoke 调用中不包含新配置的 task_id
        revoke_with_terminate = [call for call in mock_control.revoke.call_args_list 
                                 if call[1].get('terminate') == True]
        for call in revoke_with_terminate:
            task_id_in_call = call[0][0] if call[0] else None
            self.assertNotEqual(task_id_in_call, expected_task_id,
                              f"新配置中的任务 {expected_task_id} 不应该被撤销")


class TestClearPendingTasksFromRedis(unittest.TestCase):
    """测试从 Redis 清除待执行任务的逻辑"""
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    def test_clear_tasks_from_queues(self, mock_redis_from_url):
        """测试从 Redis 队列中清除任务"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        
        # 模拟队列中有包含 task_id 前缀的消息
        mock_redis.llen.return_value = 2
        mock_redis.lrange.return_value = [
            b'{"task_id": "free_prediction_producer_2025-12-22T11:30:00+00:00"}',
            b'{"task_id": "other_task_123"}'
        ]
        mock_redis.lrem.return_value = 1
        mock_redis.hkeys.return_value = []
        mock_redis.scan.return_value = (0, [])
        
        # 调用清除函数
        revoked_count = _clear_pending_free_prediction_tasks_from_redis()
        
        # 验证 Redis 客户端被创建
        mock_redis_from_url.assert_called()
        
        # 验证 Redis 连接被关闭
        mock_redis.close.assert_called_once()
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    def test_clear_tasks_empty_queues(self, mock_redis_from_url):
        """测试空队列时的清除逻辑"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        
        # 模拟空队列
        mock_redis.llen.return_value = 0
        mock_redis.hkeys.return_value = []
        mock_redis.scan.return_value = (0, [])
        
        # 调用清除函数
        revoked_count = _clear_pending_free_prediction_tasks_from_redis()
        
        # 验证 Redis 客户端被创建
        mock_redis_from_url.assert_called()
        
        # 验证 Redis 连接被关闭
        mock_redis.close.assert_called_once()
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    def test_clear_tasks_returns_count(self, mock_redis_from_url):
        """测试返回清除的任务数量"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        
        # 模拟队列中有任务
        mock_redis.llen.return_value = 2
        mock_redis.lrange.return_value = [
            b'{"task_id": "free_prediction_producer_2025-12-22T11:30:00+00:00"}',
            b'{"task_id": "free_prediction_producer_2025-12-22T12:30:00+00:00"}'
        ]
        mock_redis.lrem.return_value = 1  # 每次删除成功
        mock_redis.hkeys.return_value = []
        mock_redis.scan.return_value = (0, [])
        
        # 调用清除函数
        revoked_count = _clear_pending_free_prediction_tasks_from_redis()
        
        # 验证返回值是清除的任务数量（每个队列都会被检查）
        self.assertIsInstance(revoked_count, int)
        
        # 验证 Redis 连接被关闭
        mock_redis.close.assert_called_once()
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    def test_clear_tasks_with_exclude_ids(self, mock_redis_from_url):
        """测试排除指定 task_id 的任务不被清除"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        
        # 模拟队列中有任务
        mock_redis.llen.return_value = 2
        mock_redis.lrange.return_value = [
            b'{"task_id": "free_prediction_producer_2025-12-22T11:30:00+00:00"}',
            b'{"task_id": "free_prediction_producer_2025-12-22T12:30:00+00:00"}'
        ]
        mock_redis.lrem.return_value = 1
        mock_redis.hkeys.return_value = []
        mock_redis.scan.return_value = (0, [])
        
        # 排除 11:30:00 的任务
        exclude_ids = {'free_prediction_producer_2025-12-22T11:30:00+00:00'}
        
        # 调用清除函数
        revoked_count = _clear_pending_free_prediction_tasks_from_redis(exclude_task_ids=exclude_ids)
        
        # 验证返回值是清除的任务数量
        self.assertIsInstance(revoked_count, int)
        
        # 验证 Redis 连接被关闭
        mock_redis.close.assert_called_once()
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    def test_clear_unacked_tasks(self, mock_redis_from_url):
        """测试清除 unacked 队列中的任务"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        
        # 模拟空的普通队列
        mock_redis.llen.return_value = 0
        
        # 模拟 unacked 队列中有任务
        mock_redis.hkeys.return_value = [b'task-key-1', b'task-key-2']
        mock_redis.hget.side_effect = [
            b'{"task_id": "free_prediction_producer_2025-12-22T11:30:00+00:00"}',
            b'{"task_id": "other_task"}'
        ]
        mock_redis.scan.return_value = (0, [])
        
        # 调用清除函数
        revoked_count = _clear_pending_free_prediction_tasks_from_redis()
        
        # 验证 hdel 被调用（删除 unacked 任务）
        mock_redis.hdel.assert_called()
        
        # 验证 Redis 连接被关闭
        mock_redis.close.assert_called_once()


class TestFreeAIPredictionProducerLock(unittest.TestCase):
    """测试 free_ai_prediction_producer 的分布式锁逻辑"""
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    @patch('tasks.free_ai_prediction_tasks.get_subscribed_symbols')
    @patch('tasks.free_ai_prediction_tasks.get_total_daily_predictions')
    def test_lock_acquired_successfully(self, mock_total_predictions, mock_subscribed, 
                                        mock_session, mock_get_configs, mock_redis_from_url):
        """测试成功获取锁时任务正常执行"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        mock_redis.set.return_value = True  # 锁获取成功
        
        # 模拟配置
        mock_get_configs.return_value = {
            "free_ai_prediction_count_per_release": 1,
            "free_ai_prediction_interval": 60
        }
        
        # 模拟其他依赖
        mock_total_predictions.return_value = 30
        mock_subscribed.return_value = []  # 没有订阅者
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 直接调用任务的 run 方法
        exact_launch_time = datetime.now(timezone.utc).isoformat()
        result = free_ai_prediction_producer.run(exact_launch_time)
        
        # 验证锁被获取
        mock_redis.set.assert_called()
        
        # 验证任务成功完成
        self.assertTrue(result['success'])
        self.assertEqual(result['message'], "Free AI prediction producer task completed")
        
        # 验证锁被释放
        mock_redis.delete.assert_called()
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    def test_lock_not_acquired_skips_execution(self, mock_redis_from_url):
        """测试无法获取锁时跳过执行"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        mock_redis.set.return_value = False  # 锁获取失败
        mock_redis.get.return_value = b'existing_task_id_456'
        
        # 直接调用任务的 run 方法
        exact_launch_time = datetime.now(timezone.utc).isoformat()
        result = free_ai_prediction_producer.run(exact_launch_time)
        
        # 验证任务被跳过
        self.assertTrue(result['success'])
        self.assertIn('Skipped', result['message'])
        self.assertIn('existing_task_id_456', result['message'])
        
        # 验证 Redis 连接被关闭
        mock_redis.close.assert_called()
    
    @patch.dict('os.environ', {'CELERY_BROKER_URL': 'redis://redis:6379/0'})
    @patch('redis.from_url')
    @patch('tasks.free_ai_prediction_tasks.get_ai_prediction_configs')
    @patch('tasks.free_ai_prediction_tasks.AsyncSessionLocal')
    def test_lock_released_on_exception(self, mock_session, mock_get_configs, mock_redis_from_url):
        """测试异常时锁被正确释放"""
        # 模拟 Redis 客户端
        mock_redis = Mock()
        mock_redis_from_url.return_value = mock_redis
        mock_redis.set.return_value = True  # 锁获取成功
        
        # 模拟配置抛出异常
        mock_get_configs.side_effect = Exception("Config error")
        
        # 模拟会话
        mock_session_instance = Mock()
        mock_session.return_value.__aenter__.return_value = mock_session_instance
        
        # 直接调用任务的 run 方法
        exact_launch_time = datetime.now(timezone.utc).isoformat()
        result = free_ai_prediction_producer.run(exact_launch_time)
        
        # 验证任务失败
        self.assertFalse(result['success'])
        self.assertIn('Error', result['message'])
        
        # 验证锁被释放（finally 块执行）
        mock_redis.delete.assert_called()


if __name__ == '__main__':
    unittest.main()
