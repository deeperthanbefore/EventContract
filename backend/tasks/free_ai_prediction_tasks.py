"""
免费AI预测相关的Celery任务

包含：
1. free_ai_prediction_producer - 免费AI预测生产任务
2. schedule_free_ai_prediction_tasks - 调度免费AI预测任务
"""

import sys
sys.path.insert(0, '/app')

import asyncio
import logging
import redis.asyncio as redis
from datetime import datetime, timezone, time, timedelta
from typing import Dict, Any, List, Optional
from celery import Task
from sqlalchemy import select
import msgspec

from celery_app import celery_app
from database import AsyncSessionLocal
from models.ai_prediction_config import AIPredictionConfig
from services.ai_prediction_service import AIPredictionService
from config import settings

logger = logging.getLogger(__name__)
logger.info("free_ai_prediction_tasks JSON backend selected: msgspec")

# Redis 键前缀
FREE_PREDICTION_SUBSCRIPTION_COUNT_KEY = "free_prediction_subscription_count:{symbol}"
FREE_PREDICTION_CHANNEL = "free_prediction:{symbol}"
FREE_PREDICTION_LOCK_KEY = "free_prediction_lock:{symbol}:{timestamp}"


def _json_dumps(payload: Any) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class DatabaseTask(Task):
    """
    自定义任务基类，用于管理数据库连接
    
    每个任务执行时自动创建和关闭数据库会话
    """

    def run_async(self, coro):
        """
        在同步任务中运行异步协程
        
        Args:
            coro: 异步协程对象
            
        Returns:
            协程的返回值
            
        Note:
            在测试环境中，如果事件循环已关闭，会创建新的事件循环
        """
        try:
            loop = asyncio.get_event_loop()
            # 检查事件循环是否已关闭
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)
        except RuntimeError:
            # 如果无法获取事件循环，创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)


def get_redis_client() -> redis.Redis:
    """
    获取Redis客户端
    
    Returns:
        redis.Redis: Redis客户端
    """
    redis_url = getattr(settings, 'PRICE_ENGINE_REDIS_URL', 'redis://redis:6379/2')

    return redis.from_url(
        redis_url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=getattr(settings, "REDIS_CONNECTION_TIMEOUT", 5),
        socket_timeout=getattr(settings, "REDIS_OPERATION_TIMEOUT", 5),
        max_connections=getattr(settings, "REDIS_MAX_CONNECTIONS", 50),
        health_check_interval=getattr(settings, "REDIS_HEALTH_CHECK_INTERVAL", 30),
    )


async def _close_async_redis_client(redis_client: redis.Redis) -> None:
    """兼容不同 redis-py 版本的异步关闭接口。"""
    try:
        await redis_client.aclose()
    except AttributeError:
        await redis_client.close()


async def get_ai_prediction_configs(session) -> Dict[str, Any]:
    """
    获取AI预测配置
    
    Args:
        session: 数据库会话
        
    Returns:
        Dict[str, Any]: AI预测配置
    """
    ai_prediction_service = AIPredictionService()
    return await ai_prediction_service.get_all_configs(session)


async def get_subscribed_symbols() -> List[str]:
    """
    获取所有有客户端订阅的市场符号
    
    Returns:
        List[str]: 有订阅的市场符号列表
    """
    redis_client = get_redis_client()
    try:
        # 使用 SCAN 逐步遍历，避免 KEYS 在大 keyspace 下阻塞 Redis
        pattern = FREE_PREDICTION_SUBSCRIPTION_COUNT_KEY.format(symbol="*")
        subscribed_symbols = []
        async for key in redis_client.scan_iter(match=pattern, count=200):
            # 提取符号
            symbol = key.split(":")[1]
            # 检查订阅数量是否大于0
            count = await redis_client.get(key)
            if count and int(count) > 0:
                subscribed_symbols.append(symbol)

        return subscribed_symbols
    finally:
        await _close_async_redis_client(redis_client)


async def get_total_daily_predictions(configs: Dict[str, Any]) -> int:
    """
    计算当日总免费预测次数
    
    Args:
        configs: AI预测配置
        
    Returns:
        int: 当日总免费预测次数
    """
    launch_times = configs.get("free_ai_prediction_launch_time", ["12:30:00", "19:30:00"])
    count_per_release = configs.get("free_ai_prediction_count_per_release", 15)
    return len(launch_times) * count_per_release


async def start_prediction(symbol: str, user_id: int = 0, is_free_prediction: bool = False, prediction_kline_time: Optional[datetime] = None) -> Dict[str, Any]:
    """
    启动AI预测，调用服务层获取预测结果
    
    Args:
        symbol: 市场符号
        user_id: 用户ID，默认为0（系统用户）
        is_free_prediction: 是否为免费预测
        prediction_kline_time: 预测对应的K线时间
        
    Returns:
        Dict[str, Any]: 预测结果
    """
    async with AsyncSessionLocal() as session:
        ai_prediction_service = AIPredictionService()
        result = await ai_prediction_service.start_prediction(user_id=user_id, symbol=symbol, tz="UTC", session=session,
                                                              is_free_prediction=is_free_prediction,
                                                              prediction_kline_time=prediction_kline_time)
        # 提交事务，确保免费预测数据被持久化到数据库
        await session.commit()
        return result


async def publish_prediction_to_redis(symbol: str, prediction_data: Dict[str, Any]):
    """
    将预测结果发布到Redis频道
    
    Args:
        symbol: 市场符号
        prediction_data: 预测结果数据
    """
    redis_client = get_redis_client()
    try:
        channel = FREE_PREDICTION_CHANNEL.format(symbol=symbol)
        await redis_client.publish(channel, _json_dumps(prediction_data))
        logger.info(f"Published free AI prediction to channel {channel}: {prediction_data}")
    finally:
        await _close_async_redis_client(redis_client)


async def process_free_ai_prediction(symbol: str, total_daily_predictions: int, current_index: int, exact_publish_time: datetime):
    """
    处理单个免费AI预测
    
    Args:
        symbol: 市场符号
        total_daily_predictions: 当日总免费预测次数
        current_index: 当前预测索引
        exact_publish_time: 准确发布时间
    """
    logger.info(f"开始处理免费AI预测: {symbol}, 索引: {current_index}/{total_daily_predictions}")
    
    try:
        # 计算预测对应的K线时间
        # 免费预测发布后，预测的是下一个K线的走势
        # 假设K线周期为1分钟，所以预测的是下一个完整分钟的K线
        prediction_kline_time = exact_publish_time.replace(second=0, microsecond=0) + timedelta(minutes=1)
        
        # 调用AI预测服务获取预测结果（设置is_free_prediction=True，不受可用次数限制）
        prediction_result = await start_prediction(symbol, user_id=0, is_free_prediction=True, prediction_kline_time=prediction_kline_time)

        if prediction_result.get("success"):
            # 构建发布数据
            publish_data = {
                **prediction_result["data"],
                "total_daily_predictions": total_daily_predictions,
                "current_prediction_index": current_index,
                "timestamp": exact_publish_time.isoformat()
            }

            # 计算等待时间，确保在准确时间点发布
            now = datetime.now(timezone.utc)
            wait_time = (exact_publish_time - now).total_seconds()

            if wait_time > 0:
                logger.info(f"等待到准确发布时间: {exact_publish_time.isoformat()} (UTC), 还需等待 {wait_time:.2f} 秒")
                import time
                time.sleep(wait_time)

            # 发布到Redis频道
            await publish_prediction_to_redis(symbol, publish_data)
            logger.info(f"成功发布免费AI预测: {symbol}, 索引: {current_index}/{total_daily_predictions}")
        else:
            logger.error(f"Failed to get AI prediction for {symbol}: {prediction_result.get('message')}")
    except Exception as e:
        logger.error(f"处理免费AI预测失败: {symbol}, 索引: {current_index}, 错误: {str(e)}", exc_info=True)


@celery_app.task(base=DatabaseTask, name="tasks.free_ai_prediction_tasks.free_ai_prediction_producer", bind=True)
def free_ai_prediction_producer(self, exact_launch_time_str):
    """
    免费AI预测生产者任务
    
    每隔指定时间间隔检测客户端订阅数量，若大于0则生产AI预测数据
    
    任务逻辑：
    1. 获取AI预测配置
    2. 计算当日总免费预测次数
    3. 执行free_ai_prediction_count_per_release次预测
    4. 每次预测在准确时间点发布
    5. 若订阅数量大于0，则调用AI预测接口获取预测数据
    6. 将数据在准确时间点发布到Redis频道
    """
    logger.info("Starting free AI prediction producer task")
    
    # 使用分布式锁防止重复执行（兜底保护）
    import redis
    
    broker_url = settings.CELERY_BROKER_URL
    lock_redis = redis.from_url(broker_url)
    lock_key = f"free_prediction_running:{exact_launch_time_str}"
    
    # 尝试获取锁，锁有效期设为任务最大执行时间（2小时）
    lock_acquired = lock_redis.set(lock_key, self.request.id, nx=True, ex=7200)
    if not lock_acquired:
        existing_task_id = lock_redis.get(lock_key)
        existing_task_id = existing_task_id.decode('utf-8') if isinstance(existing_task_id, bytes) else existing_task_id
        logger.warning(
            f"另一个实例正在执行此任务，跳过执行。"
            f"当前 task_id={self.request.id}, 已存在 task_id={existing_task_id}, "
            f"launch_time={exact_launch_time_str}"
        )
        lock_redis.close()
        return {
            "success": True,
            "message": f"Skipped - another instance ({existing_task_id}) is already running"
        }
    
    logger.info(f"成功获取执行锁: {lock_key}, task_id={self.request.id}")

    def run_coro(coro):
        return self.run_async(coro)

    try:
        # 解析准确发布时间
        exact_launch_time = datetime.fromisoformat(exact_launch_time_str)
        logger.info(f"Exact launch time received: {exact_launch_time.isoformat()} (UTC)")

        # 获取数据库会话
        async def get_configs():
            async with AsyncSessionLocal() as session:
                return await get_ai_prediction_configs(session)

        configs = run_coro(get_configs())

        # 提取配置
        count_per_release = configs.get("free_ai_prediction_count_per_release", 15)
        interval = configs.get("free_ai_prediction_interval", 60)

        logger.info(f"Free AI prediction producer configs: count_per_release={count_per_release}, interval={interval}")

        # 计算当日总免费预测次数
        total_daily_predictions = run_coro(get_total_daily_predictions(configs))
        logger.info(f"Total daily free predictions: {total_daily_predictions}")

        # 执行当前批次的预测生产
        for i in range(count_per_release):
            # 预测索引直接使用当前迭代索引
            prediction_index = i

            # 计算当前迭代的准确发布时间
            current_publish_time = exact_launch_time + timedelta(seconds=i * interval)
            logger.info(f"Processing free AI prediction #{prediction_index}, scheduled publish time: {current_publish_time.isoformat()} (UTC)")

            # 获取有订阅的市场符号
            subscribed_symbols = run_coro(get_subscribed_symbols())

            if subscribed_symbols:
                logger.info(f"Processing free AI prediction #{prediction_index} for symbols: {subscribed_symbols}")

                # 并发处理每个符号的预测
                tasks = []
                for symbol in subscribed_symbols:
                    tasks.append(process_free_ai_prediction(
                        symbol,
                        total_daily_predictions,
                        prediction_index,
                        current_publish_time
                    ))

                # 运行所有任务
                run_coro(asyncio.gather(*tasks))
            else:
                logger.info(f"No clients subscribed for free AI prediction #{prediction_index}")

            # 计算并等待到下一次迭代的合适时间点，修复间隔不准确问题
            if i < count_per_release - 1:  # 不是最后一次
                # 计算下一次迭代的开始时间
                next_iteration_time = exact_launch_time + timedelta(seconds=(i + 1) * interval) - timedelta(seconds=0)
                # 计算等待时间
                wait_time = (next_iteration_time - datetime.now(timezone.utc)).total_seconds()

                if wait_time > 0:
                    logger.info(f"Waiting {wait_time:.2f} seconds for next iteration preparation")
                    import time
                    time.sleep(wait_time)

        logger.info("Free AI prediction producer task completed")
        return {
            "success": True,
            "message": "Free AI prediction producer task completed"
        }
    except Exception as e:
        logger.error(f"Error in free AI prediction producer task: {e}", exc_info=True)
        return {
            "success": False,
            "message": f"Error: {str(e)}"
        }
    finally:
        # 释放分布式锁
        try:
            lock_redis.delete(lock_key)
            lock_redis.close()
            logger.info(f"已释放执行锁: {lock_key}")
        except Exception as e:
            logger.error(f"释放执行锁失败: {e}")


def _clear_pending_free_prediction_tasks_from_redis(exclude_task_ids: set = None) -> int:
    """
    从 Redis 中清除所有待执行的 free_ai_prediction_producer 任务
    
    Celery 使用 Redis 作为 broker 时，任务存储在多个位置：
    1. 普通队列（list）: celery, default 等
    2. unacked 队列（hash）: unacked, unacked_index
    3. 任务结果（string）: celery-task-meta-*
    
    Args:
        exclude_task_ids: 要排除的 task_id 集合，这些任务不会被清除
    
    Returns:
        int: 清除的任务数量
    """
    import redis
    
    if exclude_task_ids is None:
        exclude_task_ids = set()
    
    broker_url = settings.CELERY_BROKER_URL
    redis_client = redis.from_url(broker_url)
    
    revoked_count = 0
    task_id_prefix = "free_prediction_producer_"
    
    try:
        # 1. 清除普通队列中的任务（list 类型）
        queue_names = ["celery", "default", "settlement", "distribution"]
        
        for queue_name in queue_names:
            try:
                queue_len = redis_client.llen(queue_name)
                if queue_len == 0:
                    continue
                    
                messages = redis_client.lrange(queue_name, 0, -1)
                
                for msg in messages:
                    try:
                        msg_str = msg.decode('utf-8') if isinstance(msg, bytes) else msg
                        if task_id_prefix in msg_str:
                            # 检查是否在排除列表中
                            should_exclude = False
                            for exclude_id in exclude_task_ids:
                                if exclude_id in msg_str:
                                    should_exclude = True
                                    logger.info(f"保留队列任务（在新配置中）: {exclude_id}")
                                    break
                            
                            if not should_exclude:
                                removed = redis_client.lrem(queue_name, 0, msg)  # 0 = 删除所有匹配项
                                if removed > 0:
                                    revoked_count += removed
                                    logger.info(f"从队列 {queue_name} 中删除 {removed} 条任务消息")
                    except Exception as e:
                        logger.debug(f"解析消息失败: {e}")
                        
            except Exception as e:
                logger.debug(f"处理队列 {queue_name} 失败: {e}")
        
        # 2. 清除 unacked 队列中的任务（hash 类型）
        try:
            unacked_keys = redis_client.hkeys("unacked")
            for key in unacked_keys:
                try:
                    value = redis_client.hget("unacked", key)
                    if value:
                        value_str = value.decode('utf-8') if isinstance(value, bytes) else value
                        if task_id_prefix in value_str:
                            # 检查是否在排除列表中
                            should_exclude = False
                            for exclude_id in exclude_task_ids:
                                if exclude_id in value_str:
                                    should_exclude = True
                                    logger.info(f"保留 unacked 任务（在新配置中）: {exclude_id}")
                                    break
                            
                            if not should_exclude:
                                redis_client.hdel("unacked", key)
                                redis_client.zrem("unacked_index", key)
                                revoked_count += 1
                                logger.info(f"从 unacked 队列中删除任务: {key}")
                except Exception as e:
                    logger.debug(f"处理 unacked 任务失败: {e}")
        except Exception as e:
            logger.debug(f"处理 unacked 队列失败: {e}")
        
        # 3. 扫描所有可能的 Celery 相关 key（只删除不在排除列表中的）
        try:
            cursor = 0
            while True:
                cursor, keys = redis_client.scan(cursor, match=f"*{task_id_prefix}*", count=100)
                for key in keys:
                    try:
                        key_str = key.decode('utf-8') if isinstance(key, bytes) else key
                        if 'celery-task-meta' in key_str:
                            # 检查是否在排除列表中
                            should_exclude = False
                            for exclude_id in exclude_task_ids:
                                if exclude_id in key_str:
                                    should_exclude = True
                                    break
                            
                            if not should_exclude:
                                redis_client.delete(key)
                                logger.info(f"删除任务元数据: {key_str}")
                    except Exception as e:
                        logger.debug(f"删除 key 失败: {e}")
                if cursor == 0:
                    break
        except Exception as e:
            logger.debug(f"扫描 Redis keys 失败: {e}")
        
    except Exception as e:
        logger.error(f"清除 Redis 中的任务失败: {e}", exc_info=True)
    finally:
        redis_client.close()
    
    return revoked_count


@celery_app.task(base=DatabaseTask, name="tasks.free_ai_prediction_tasks.schedule_free_ai_prediction_tasks", bind=True)
def schedule_free_ai_prediction_tasks(self):
    """
    调度免费AI预测任务
    
    每日从配置的启动时间前0秒开始执行免费AI预测生产任务
    """
    logger.info("Scheduling free AI prediction tasks")

    def run_coro(coro):
        return self.run_async(coro)

    # 先获取新配置，确定要调度的任务
    try:
        async def get_configs():
            async with AsyncSessionLocal() as session:
                return await get_ai_prediction_configs(session)

        configs = run_coro(get_configs())
        launch_times = configs.get("free_ai_prediction_launch_time", ["12:30:00", "19:30:00"])
        
        # 计算新配置中的 task_id 列表
        now_utc = datetime.now(timezone.utc)
        new_task_ids = set()
        for launch_time_str in launch_times:
            launch_time = datetime.strptime(launch_time_str, "%H:%M:%S").time()
            execute_time = datetime.combine(now_utc.date(), launch_time, tzinfo=timezone.utc)
            countdown = (execute_time - now_utc).total_seconds()
            if countdown > 0:  # 只考虑未来的任务
                task_id = f"free_prediction_producer_{execute_time.isoformat()}"
                new_task_ids.add(task_id)
        
        logger.info(f"新配置的任务 ID: {new_task_ids}")
    except Exception as e:
        logger.error(f"获取配置失败: {e}", exc_info=True)
        new_task_ids = set()

    # 清除旧任务逻辑 - 只清除不在新配置中的任务
    try:
        logger.info("开始清除旧的免费AI预测任务...")
        
        # 1. 首先清除 Redis 队列中的待执行任务（排除新配置中的任务）
        redis_revoked = _clear_pending_free_prediction_tasks_from_redis(exclude_task_ids=new_task_ids)
        logger.info(f"从 Redis 队列中清除了 {redis_revoked} 个待执行任务")
        
        # 2. 使用 Celery Control API 清除已被 worker 预取的任务和正在执行的任务
        control = self.app.control
        inspect = control.inspect()
        
        # 检查所有worker的计划任务（已被预取的 countdown/eta 任务）
        scheduled_tasks = inspect.scheduled() or {}
        revoked_count = 0
        
        for worker_name, tasks in scheduled_tasks.items():
            for task in tasks:
                try:
                    request = task.get('request', {})
                    task_name = request.get('name', '') or task.get('name', '')
                    task_id = request.get('id', '') or task.get('id', '')
                    # 只撤销不在新配置中的任务
                    if (task_name == 'tasks.free_ai_prediction_tasks.free_ai_prediction_producer' or 
                        task_id.startswith('free_prediction_producer_')):
                        if task_id not in new_task_ids:
                            control.revoke(task_id, terminate=True, signal='SIGKILL')
                            logger.info(f"已撤销预取任务: {task_id} (worker: {worker_name})")
                            revoked_count += 1
                        else:
                            logger.info(f"保留预取任务（在新配置中）: {task_id}")
                except Exception as e:
                    logger.error(f"处理任务时出错: {e}, 任务详情: {task}")
        
        # 检查所有worker的活跃任务（正在执行的任务）
        active_tasks = inspect.active() or {}
        for worker_name, tasks in active_tasks.items():
            for task in tasks:
                try:
                    request = task.get('request', {})
                    task_name = request.get('name', '') or task.get('name', '')
                    task_id = request.get('id', '') or task.get('id', '')
                    # 只撤销不在新配置中的任务
                    if (task_name == 'tasks.free_ai_prediction_tasks.free_ai_prediction_producer' or 
                        task_id.startswith('free_prediction_producer_')):
                        if task_id not in new_task_ids:
                            control.revoke(task_id, terminate=True, signal='SIGKILL')
                            logger.info(f"已撤销活跃任务: {task_id} (worker: {worker_name})")
                            revoked_count += 1
                        else:
                            logger.info(f"保留活跃任务（在新配置中）: {task_id}")
                except Exception as e:
                    logger.error(f"处理活跃任务时出错: {e}, 任务详情: {task}")
        
        logger.info(f"共撤销 {revoked_count} 个 worker 任务，Redis 队列清除 {redis_revoked} 个")
    except Exception as e:
        logger.error(f"清除旧任务失败: {e}", exc_info=True)

    try:
        # 获取数据库会话
        async def get_configs():
            async with AsyncSessionLocal() as session:
                return await get_ai_prediction_configs(session)

        configs = run_coro(get_configs())
        launch_times = configs.get("free_ai_prediction_launch_time", ["12:30:00", "19:30:00"])

        logger.info(f"Scheduling free AI prediction tasks for launch times: {launch_times}")

        # 使用UTC时间
        now_utc = datetime.now(timezone.utc)

        # 为每个启动时间调度任务，提前0秒执行
        for launch_time_str in launch_times:
            # 解析启动时间
            launch_time = datetime.strptime(launch_time_str, "%H:%M:%S").time()

            # 使用UTC时间创建执行时间（提前0秒）
            execute_time = datetime.combine(now_utc.date(), launch_time, tzinfo=timezone.utc) - timedelta(seconds=0)

            # 计算准确的发布时间（无0秒提前）
            exact_launch_time = datetime.combine(now_utc.date(), launch_time, tzinfo=timezone.utc)

            # 计算倒计时秒数
            countdown = (execute_time - now_utc).total_seconds()

            # 跳过已过执行时间的任务，不自动安排到次日
            if countdown <= 0:
                logger.info(f"跳过已过执行时间的任务: {execute_time.isoformat()} (UTC)")
                continue

            logger.info(f"Scheduling free AI prediction producer task for {execute_time.isoformat()} (UTC), countdown: {countdown} seconds")
            logger.info(f"Exact launch time for predictions: {exact_launch_time.isoformat()} (UTC)")

            # 生成唯一任务ID - 移除时间戳，使用固定格式确保相同execute_time的任务只有一个
            task_id = f"free_prediction_producer_{execute_time.isoformat()}"

            # 直接创建新任务，不检查任务状态
            # Celery会自动处理重复task_id的情况，如果任务已存在则会忽略
            # 计算任务所需的超时时间
            count_per_release = configs.get("free_ai_prediction_count_per_release", 15)
            interval = configs.get("free_ai_prediction_interval", 60)
            
            # 计算单次任务最大执行时间：(count_per_release次 * interval秒) + 300秒缓冲
            task_execution_time = (count_per_release * interval) + 300
            soft_time_limit = task_execution_time
            time_limit = task_execution_time + 60  # 硬超时比软超时多60秒
            
            logger.info(f"计算任务超时时间: soft={soft_time_limit}s, hard={time_limit}s (based on count_per_release={count_per_release}, interval={interval}s)")
            
            logger.info(f"创建新任务: {task_id}, countdown: {countdown} seconds")
            free_ai_prediction_producer.apply_async(
                args=[exact_launch_time.isoformat()],
                countdown=countdown,
                task_id=task_id,
                soft_time_limit=soft_time_limit,
                time_limit=time_limit
            )

        logger.info("Free AI prediction tasks scheduled successfully")
        return {
            "success": True,
            "message": "Free AI prediction tasks scheduled successfully"
        }
    except Exception as e:
        logger.error(f"Error in scheduling free AI prediction tasks: {e}", exc_info=True)
        return {
            "success": False,
            "message": f"Error: {str(e)}"
        }
