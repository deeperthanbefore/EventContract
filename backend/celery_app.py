"""
Celery 应用配置

配置 Celery 用于异步任务处理，包括：
- 持仓结算延迟任务
"""

import logging
from celery import Celery
from celery.schedules import crontab
from kombu import Exchange, Queue

from config import settings
from utils.logging_config import setup_logging


setup_logging()

logger = logging.getLogger(__name__)


def _build_redbeat_url_from_broker(broker_url: str) -> str:
    """根据 broker URL 推导 RedBeat Redis URL（默认使用 DB 3）。"""
    # 把末尾的 /0 或 /1 等替换为 /3
    if "/" in broker_url.rsplit(":", 1)[-1]:
        return broker_url.rsplit("/", 1)[0] + "/3"
    return broker_url + "/3"


CELERY_BROKER_URL = settings.CELERY_BROKER_URL
CELERY_RESULT_BACKEND = settings.CELERY_RESULT_BACKEND
REDBEAT_REDIS_URL = settings.REDBEAT_REDIS_URL or _build_redbeat_url_from_broker(CELERY_BROKER_URL)

logger.info(
    "Celery config loaded: broker=%s, backend=%s, redbeat=%s",
    CELERY_BROKER_URL,
    CELERY_RESULT_BACKEND,
    REDBEAT_REDIS_URL,
)

# 创建 Celery 应用实例
celery_app = Celery(
    "instant_contract_tasks",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=[
        "tasks.settlement_tasks",
        "tasks.distribution_handle_task",
        "tasks.financing_tasks",
        "tasks.free_ai_prediction_tasks",
        "tasks.insurance_pool_tasks",
        "tasks.power_yield_tasks",
        "tasks.market_tasks",
    ],
)

# RedBeat 配置：将调度状态存储到 Redis 3，解决容器重启丢失 schedule 的问题
# Redis 0=broker, 1=test, 2=price_engine, 3=redbeat

# Celery 配置
celery_app.conf.update(
    # 任务序列化
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    # RedBeat 调度器配置
    redbeat_redis_url=REDBEAT_REDIS_URL,
    redbeat_lock_timeout=30,  # Beat 锁超时 30 秒，防止多实例冲突

    # 任务结果配置
    result_expires=3600,  # 结果保留 1 小时
    result_backend_transport_options={
        "master_name": "mymaster",
        "visibility_timeout": 3600,
    },
    
    # 任务执行配置
    task_acks_late=True,  # 任务完成后才确认
    task_reject_on_worker_lost=True,  # Worker 丢失时拒绝任务
    task_track_started=True,  # 跟踪任务开始状态
    
    # 任务重试配置
    task_default_retry_delay=60,  # 默认重试延迟 60 秒
    task_max_retries=3,  # 最多重试 3 次
    
    # 任务超时配置
    task_soft_time_limit=300,  # 软超时 5 分钟（发送异常）
    task_time_limit=360,  # 硬超时 6 分钟（强制终止）
    
    # Worker 配置
    worker_prefetch_multiplier=4,  # 每个 worker 预取 4 个任务
    worker_max_tasks_per_child=1000,  # 每个 worker 子进程最多执行 1000 个任务后重启
    worker_disable_rate_limits=False,
    
    # 队列配置
    task_default_queue="default",
    task_default_exchange="default",
    task_default_routing_key="default",
    
    # 定义队列
    task_queues=(
        Queue(
            "default",
            Exchange("default"),
            routing_key="default",
        ),
        Queue(
            "settlement",
            Exchange("settlement"),
            routing_key="settlement.#",
            queue_arguments={"x-max-priority": 10},  # 支持优先级
        ),
        Queue(
            "distribution",
            Exchange("distribution"),
            routing_key="distribution.#",
            queue_arguments={"x-max-priority": 10},  # 支持优先级
        ),
    ),
    
    # 任务路由
    task_routes={
        "tasks.settlement_tasks.settle_position_task": {
            "queue": "settlement",
            "routing_key": "settlement.position",
        },
        "tasks.settlement_tasks.scan_pending_settlements_task": {
            "queue": "settlement",
            "routing_key": "settlement.scan",
        },
        "tasks.distribution_handle_task.distribution_handle_task": {
            "queue": "distribution",
            "routing_key": "distribution.handle",
        },
    },
    
    # Beat 定时任务配置
    beat_schedule={
        # 每 10 秒处理一次分销队列
        "distribution-handle": {
            "task": "tasks.distribution_handle_task.distribution_handle_task",
            "schedule": 10.0,  # 每 10 秒执行一次
            "options": {
                "queue": "distribution",
                "priority": 5,  # 中等优先级
            },
        },
        "block-interval-scan": {
            "task": "tasks.distribution_handle_task.block_interval_scan_task",
            "schedule": 10.0,
            "options": {
                "queue": "default",
                "priority": 5,
            },
        },
        "settle-member-financing-daily": {
            "task": "tasks.financing_tasks.settle_member_financing_daily",
            "schedule": crontab(hour="16,0,8", minute=0),  # UTC 16/0/8 = UTC+8 0/8/16，每天3次
            "options": {
                "queue": "default",
                "priority": 5,
            },
        },
        # 每天 00:00 调度免费AI预测任务
        "schedule-free-ai-prediction-tasks": {
            "task": "tasks.free_ai_prediction_tasks.schedule_free_ai_prediction_tasks",
            "schedule": crontab(hour=0, minute=0),  # 每天 00:00 执行一次
            "options": {
                "queue": "default",
                "priority": 5,  # 中等优先级
            },
        },
        # 每小时递增保险池金额
        "increase-insurance-pool-hourly": {
            "task": "tasks.insurance_pool_tasks.increase_insurance_pool_task",
            "schedule": crontab(minute=0),  # 每小时的第 0 分钟执行
            "options": {
                "queue": "default",
                "priority": 5,
            },
        },
        "power-yield-task": {
            "task": "tasks.power_yield_tasks.power_yield_task",
            "schedule": crontab(hour=16, minute=0),  # 每天 UTC 16:00 = UTC+8 00:00
            "options": {
                "queue": "default",
                "priority": 5,
            },
        },
        # 每5秒更新一次UNX价格
        "update-unx-price": {
            "task": "tasks.market_tasks.update_unx_price_task",
            "schedule": 5.0,  # 每5秒执行一次
            "options": {
                "queue": "default",
                "priority": 5,
            },
        },
    },
    
    # 监控配置
    worker_send_task_events=True,
    task_send_sent_event=True,
)

# 配置日志
celery_app.conf.update(
    worker_log_format="[%(asctime)s: %(levelname)s/%(processName)s] %(message)s",
    worker_task_log_format="[%(asctime)s: %(levelname)s/%(processName)s] [%(task_name)s(%(task_id)s)] %(message)s",
)


# Celery 信号处理（可选，用于监控和日志）
from celery.signals import task_prerun, task_postrun, task_failure


@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, **extra):
    """任务开始前的处理"""
    logger.info(f"Task {task.name}[{task_id}] starting with args={args}, kwargs={kwargs}")


@task_postrun.connect
def task_postrun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, retval=None, **extra):
    """任务完成后的处理"""
    logger.info(f"Task {task.name}[{task_id}] completed successfully")


@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, args=None, kwargs=None, traceback=None, einfo=None, **extra):
    """任务失败时的处理"""
    logger.error(
        f"Task {sender.name}[{task_id}] failed with exception: {exception}",
        exc_info=einfo,
        extra={
            "task_id": task_id,
            "task_name": sender.name,
            "task_args": args,
            "task_kwargs": kwargs,
        }
    )


if __name__ == "__main__":
    celery_app.start()
