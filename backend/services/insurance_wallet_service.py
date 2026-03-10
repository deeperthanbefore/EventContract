import logging
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.user_insurance_wallet import UserInsuranceWallet
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from utils.constants import Constants


logger = logging.getLogger(__name__)


class InsuranceWalletService:
    async def get_or_create_wallet(
        self,
        user_id: int,
        session: AsyncSession,
        for_update: bool = False,
    ) -> UserInsuranceWallet:
        query = select(UserInsuranceWallet).where(UserInsuranceWallet.user_id == user_id)
        if for_update:
            query = query.with_for_update()
        result = await session.execute(query)
        wallet = result.scalar_one_or_none()
        if wallet is None:
            wallet = UserInsuranceWallet(user_id=user_id, balance=Decimal("0"), locked_balance=Decimal("0"), switch=0)
            session.add(wallet)
            await session.flush()
            await session.refresh(wallet)
        return wallet

    async def add_balance(
        self,
        user_id: int,
        amount: Decimal,
        title: str,
        trade_item: int,
        source_id: int,
        session: AsyncSession,
    ) -> UserInsuranceWallet:
        if amount <= 0:
            raise ValueError(f"增加金额必须大于0，当前值：{amount}")

        wallet = await self.get_or_create_wallet(user_id=user_id, session=session, for_update=True)
        before_balance = wallet.balance
        wallet.balance = before_balance + amount
        await session.flush()
        await session.refresh(wallet)

        log = UserInsuranceWalletLog(
            user_id=user_id,
            wallet_type=Constants.INSURANCE_WALLET_TYPE["BALANCE"],
            trade_type=Constants.TRADE_TYPE["INCOME"],
            trade_item=trade_item,
            value=amount,
            before_balance=before_balance,
            after_balance=wallet.balance,
            title=title,
            note="",
            source_id=source_id,
        )
        session.add(log)
        await session.flush()
        await session.refresh(log)

        logger.info(
            f"Insurance wallet add: user_id={user_id}, amount={amount}, after={wallet.balance}"
        )
        return wallet

    async def deduct_balance(
        self,
        user_id: int,
        amount: Decimal,
        title: str,
        trade_item: int,
        source_id: int,
        session: AsyncSession,
    ) -> UserInsuranceWallet:
        if amount <= 0:
            raise ValueError(f"减少金额必须大于0，当前值：{amount}")

        wallet = await self.get_or_create_wallet(user_id=user_id, session=session, for_update=True)
        if wallet.balance < amount:
            raise ValueError(
                f"保险钱包余额不足：当前余额 {wallet.balance}，尝试扣减 {amount}"
            )

        before_balance = wallet.balance
        wallet.balance = before_balance - amount
        await session.flush()
        await session.refresh(wallet)

        log = UserInsuranceWalletLog(
            user_id=user_id,
            wallet_type=Constants.INSURANCE_WALLET_TYPE["BALANCE"],
            trade_type=Constants.TRADE_TYPE["EXPENSE"],
            trade_item=trade_item,
            value=amount,
            before_balance=before_balance,
            after_balance=wallet.balance,
            title=title,
            note="",
            source_id=source_id,
        )
        session.add(log)
        await session.flush()
        await session.refresh(log)

        logger.info(
            f"Insurance wallet deduct: user_id={user_id}, amount={amount}, after={wallet.balance}"
        )
        return wallet

    async def add_locked_balance(
        self,
        user_id: int,
        amount: Decimal,
        title: str,
        trade_item: int,
        source_id: int,
        session: AsyncSession,
    ) -> UserInsuranceWallet:
        if amount <= 0:
            raise ValueError(f"增加金额必须大于0，当前值：{amount}")

        wallet = await self.get_or_create_wallet(user_id=user_id, session=session, for_update=True)
        before_balance = wallet.locked_balance
        wallet.locked_balance = before_balance + amount
        await session.flush()
        await session.refresh(wallet)

        log = UserInsuranceWalletLog(
            user_id=user_id,
            wallet_type=Constants.INSURANCE_WALLET_TYPE["LOCKED_BALANCE"],
            trade_type=Constants.TRADE_TYPE["INCOME"],
            trade_item=trade_item,
            value=amount,
            before_balance=before_balance,
            after_balance=wallet.locked_balance,
            title=title,
            note="",
            source_id=source_id,
        )
        session.add(log)
        await session.flush()
        await session.refresh(log)

        logger.info(
            f"Insurance wallet add locked: user_id={user_id}, amount={amount}, after={wallet.locked_balance}"
        )
        return wallet


