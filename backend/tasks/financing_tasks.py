"""
会员理财结算处理相关的 Celery 任务

包含：
1. settle_member_financing_daily - 每日结算会员理财信息（每天凌晨2点执行）
"""

import logging
import asyncio
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from celery import Task
from celery_app import celery_app
from database import AsyncSessionLocal
from models.member_financing import MemberFinancing
from services.balance_service import BalanceService
from utils.constants import Constants


logger = logging.getLogger(__name__)


class DatabaseTask(Task):
    def run_async(self, coro):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        if loop.is_running():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        return loop.run_until_complete(coro)


async def _run(session: AsyncSession):
    balance_service = BalanceService()
    stmt = select(MemberFinancing).where(MemberFinancing.status == 1)
    result = await session.execute(stmt)
    records = result.scalars().all()

    # 每天发放3次，每次发放日收益的 1/3
    times_per_day = Decimal("3")
    income_per_time = Decimal("0.01") / times_per_day  # 每次发放比例

    for record in records:
        # output_day 记录发放次数，到期条件：发放次数 >= 周期天数 × 每天3次
        total_times = record.period * 3
        if record.output_day >= total_times:
            record.status = 0
            continue
        # 每次发放：金额 × 日化收益率 × (1/100) ÷ 3
        income = Decimal(record.amount) * Decimal(record.income_ratio) * income_per_time
        record.output_amount = Decimal(record.output_amount) + income

        # 增加用户余额
        await balance_service.add_user_balance(
            user_id=record.user_id,
            chain_id=0,
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            trade_item=Constants.TRADE_ITEM["FINANCING_INCOME"],
            title="Financing Income",
            amount=income,
            source_id=record.id,
            session=session,
        )

        # 每次发放后，发放次数 +1
        record.output_day = record.output_day + 1
        if record.output_day >= total_times:
            record.status = 0

            # 退还用户本金
            await balance_service.add_user_balance(
                user_id=record.user_id,
                chain_id=0,
                token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                trade_item=Constants.TRADE_ITEM["FINANCING_PRINCIPAL"],
                title="Financing Principal Return",
                amount=Decimal(record.amount),
                source_id=record.id,
                session=session,
            )

    await session.commit()


async def settle_member_financing_daily_async():
    # 复用全局连接池，避免每次任务都销毁连接导致客户端抖动
    logger.info("Using existing database engine pool for financing settlement task")
    async with AsyncSessionLocal() as session:
        try:
            await _run(session)
            logger.info("Member financing daily settlement completed")
        except Exception as e:
            await session.rollback()
            logger.error(f"Member financing settlement failed: {e}")


@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.financing_tasks.settle_member_financing_daily",
)
def settle_member_financing_daily(self):
    return self.run_async(settle_member_financing_daily_async())
