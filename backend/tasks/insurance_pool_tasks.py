"""
保险池递增相关的 Celery 任务

包含：
1. increase_insurance_pool_task - 每小时递增保险池金额，并记录日志
"""

import sys
import os
sys.path.insert(0, '/app')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import logging
from decimal import Decimal
import random

from celery_app import celery_app
import importlib
from models.insurance_pool import InsurancePool
from models.insurance_pool_log import InsurancePoolLog
from tasks.settlement_tasks import DatabaseTask


logger = logging.getLogger(__name__)


async def _increase_insurance_pool(session) -> dict:
    pool = await session.get(InsurancePool, 1)
    if pool is None:
        return {"status": "success", "updated": 0, "increment": "0", "rate": "0"}
    rate = Decimal(str(random.uniform(0.00005, 0.0002)))
    before_balance = pool.amount or Decimal("0")
    increment = (before_balance * rate).quantize(Decimal("0.000001"))
    pool.amount = before_balance + increment
    await session.flush()
    after_balance = pool.amount or Decimal("0")
    log = InsurancePoolLog(
        trade_type=0,
        value=increment,
        before_balance=before_balance,
        after_balance=after_balance,
        title="每小时递增",
        source_id=1,
    )
    session.add(log)
    await session.commit()
    return {
        "status": "success",
        "updated": 1,
        "increment": str(increment),
        "rate": str(rate),
    }

@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.insurance_pool_tasks.increase_insurance_pool_task",
    max_retries=3,
    default_retry_delay=60,
)
def increase_insurance_pool_task(self) -> dict:
    """
    每小时递增保险池金额，并写入保险池日志。

    递增规则：对每条 `insurance_pool.amount` 按随机比例递增，比例范围为万分之 0.5 到 2
    即：[0.00005, 0.0002]。
    """
    logger.info(
        "Starting hourly insurance pool increment",
        extra={
            "task_id": self.request.id,
            "trigger_type": "CRON",
        }
    )

    async def _run():
        SessionLocal = importlib.import_module("database").AsyncSessionLocal
        async with SessionLocal() as session:
            result = await _increase_insurance_pool(session)
            return result

    return self.run_async(_run())

