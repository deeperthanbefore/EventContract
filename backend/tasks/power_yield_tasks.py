from decimal import Decimal, ROUND_DOWN
from typing import List
import asyncio


from celery_app import celery_app
from celery import Task
from sqlalchemy import select, func

from database import AsyncSessionLocal
from models.user_power_wallet import UserPowerWallet
from models.user_investment import UserInvestment
from models.power_release_params import PowerReleaseParams
from services.balance_service import BalanceService
from services.data_dictionary_service import DataDictionaryService
from services.distribution_handle_service import DistributionHandleService
from utils.constants import Constants
from models.user_balance_log import UserBalanceLog
from models.user_release_frozen_balance_log import UserReleaseFrozenBalanceLog
from models.user_acceleration_quota_log import UserAccelerationQuotaLog


import logging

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


@celery_app.task(name="tasks.power_yield_tasks.power_yield_task", bind=True, base=DatabaseTask)
def power_yield_task(self) -> None:
    logger.info("Starting power_yield_task...")
    self.run_async(run_power_yield_task())
    logger.info("Finished power_yield_task.")




async def run_power_yield_task() -> None:
    logger.info("Executing run_power_yield_task logic...")
    try:
        # 复用全局连接池，避免每次任务都销毁连接导致客户端抖动
        logger.info("Using existing database engine pool for power_yield_task")

        logger.info("Creating database session...")
        async with AsyncSessionLocal() as session:
            logger.info("Session created. Getting TAKER_CURRENT_PRICE...")
            taker_price = await DataDictionaryService().get_data_dictionary_value(
                session=session,
                name="TAKER_CURRENT_PRICE",
                default=Decimal("0"),
            )
            logger.info(f"Current TAKER_CURRENT_PRICE: {taker_price}")
            if taker_price is None or taker_price <= 0:
                logger.warning("TAKER_CURRENT_PRICE is invalid or not set. Task aborting.")
                return

            logger.info("Getting POWER_OUTPUT_INTO_BALANCE_RATIO...")
            balance_ratio = await DataDictionaryService().get_data_dictionary_value(
                session=session,
                name="POWER_OUTPUT_INTO_BALANCE_RATIO",
                default=Decimal("0.7"),
            )
            
            logger.info("Querying UserPowerWallet...")
            result = await session.execute(
                select(UserPowerWallet).where(
                    UserPowerWallet.value > 0,
                    UserPowerWallet.effective_status == 1,
                )
            )
            wallets: List[UserPowerWallet] = list(result.scalars().all())
            logger.info(f"Found {len(wallets)} wallets to process.")

            balance_service = BalanceService()
            distribution_service = DistributionHandleService()

            for wallet in wallets:
                power_value = wallet.value or Decimal("0")
                if power_value <= 0:
                    continue

                release_result = await session.execute(
                    select(PowerReleaseParams).where(
                        PowerReleaseParams.start_amount <= power_value,
                        PowerReleaseParams.end_amount > power_value,
                        PowerReleaseParams.delete_status == 0,
                    )
                )
                release_param = release_result.scalar_one_or_none()
                release_ratio = release_param.ratio if release_param else Decimal("1")

                yield_value = (power_value * (release_ratio / Decimal("100"))).quantize(
                    Decimal("0.000000000000000001"),
                    rounding=ROUND_DOWN,
                )
                if yield_value <= 0:
                    continue

                taker_amount = (yield_value / taker_price).quantize(
                    Decimal("0.000000000000000001"),
                    rounding=ROUND_DOWN,
                )

                if taker_amount <= 0:
                    continue

                # 增加TAKER加速释放逻辑
                acceleration_quota = wallet.acceleration_quota or Decimal("0")
                if acceleration_quota > 0:
                    extra_amount = taker_amount
                    if acceleration_quota < extra_amount:
                        extra_amount = acceleration_quota
                    
                    wallet.acceleration_quota = acceleration_quota - extra_amount
                    taker_amount += extra_amount

                    # 写入用户加加速配额日志
                    quota_log = UserAccelerationQuotaLog(
                        user_id=wallet.user_id,
                        trade_type=Constants.TRADE_TYPE["EXPENSE"],  # 支出
                        trade_item=Constants.TRADE_ITEM["ACCELERATION_RELEASE"],
                        value=extra_amount,
                        before_balance=acceleration_quota,
                        after_balance=wallet.acceleration_quota,
                        title="Acceleration release",
                        note=f"加速释放: {extra_amount}",
                        source_id=wallet.id
                    )
                    session.add(quota_log)

                income_usdt = (taker_amount * taker_price).quantize(
                    Decimal("0.000000000000000001"),
                    rounding=ROUND_DOWN,
                )

                wallet.total_income = (
                    (wallet.total_income or Decimal("0")) + income_usdt
                ).quantize(Decimal("0.000000000000000001"), rounding=ROUND_DOWN)

                available_amount = (taker_amount * balance_ratio).quantize(
                    Decimal("0.000000000000000001"),
                    rounding=ROUND_DOWN,
                )
                frozen_amount = taker_amount - available_amount

                balance = await balance_service.get_or_create_balance(
                    user_id=wallet.user_id,
                    chain_id=0,
                    token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                    token_address=None,
                    session=session,
                    for_update=True,
                )
                
                before_balance = balance.balance
                before_release_frozen_balance = balance.release_frozen_balance
                balance.balance += available_amount
                balance.release_frozen_balance += frozen_amount

                # 记录用户余额日志
                user_balance_log = UserBalanceLog(
                    user_id=wallet.user_id,
                    chain_id=0,
                    token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                    trade_type=Constants.TRADE_TYPE["INCOME"],  # 交易类型: 0->收入
                    trade_item=Constants.TRADE_ITEM["FINANCING_INCOME"],
                    value=taker_amount,
                    before_balance=before_balance,
                    after_balance=balance.balance,
                    title="Power Mint",
                    note="",
                    source_id=wallet.id,
                )

                # 记录用户释放冻结余额日志
                user_release_frozen_balance_log = UserReleaseFrozenBalanceLog(
                    user_id=wallet.user_id,
                    chain_id=0,
                    token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                    trade_type=Constants.TRADE_TYPE["INCOME"],  # 交易类型: 0->收入
                    trade_item=Constants.TRADE_ITEM["FINANCING_INCOME"],
                    value=frozen_amount,
                    before_balance=before_release_frozen_balance,
                    after_balance=balance.release_frozen_balance,
                    title="Power Mint",
                    note="",
                    source_id=wallet.id,
                )

                session.add(user_balance_log)
                await session.flush()
                await session.refresh(user_balance_log)

                session.add(user_release_frozen_balance_log)
                await session.flush()
                await session.refresh(user_release_frozen_balance_log)
                    

                deposit_result = await session.execute(
                    select(func.coalesce(func.sum(UserInvestment.amount), 0)).where(
                        UserInvestment.user_id == wallet.user_id,
                        UserInvestment.status == 1,
                    )
                )
                total_deposit = deposit_result.scalar() or Decimal("0")

                if (wallet.total_income or Decimal("0")) >= total_deposit * Decimal("3"):
                    wallet.effective_status = 0

                await distribution_service.compute_power_team_reward(
                    db=session,
                    user_id=wallet.user_id,
                    base_amount=taker_amount,
                    source_id=wallet.user_id,
                )

            logger.info("Committing session...")
            await session.commit()
            logger.info("Task completed successfully.")
    except Exception as e:
        logger.error(f"Error in run_power_yield_task: {e}", exc_info=True)
