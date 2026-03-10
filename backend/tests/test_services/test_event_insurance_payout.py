
import pytest
import pytest_asyncio
from decimal import Decimal, ROUND_DOWN
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from unittest.mock import patch, AsyncMock

from models.position import Position
from models.user import User
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from models.user_balance import UserBalance
from services.settlement_service import SettlementService
from services.data_dictionary_service import DataDictionaryService
from utils.constants import Constants

@pytest.mark.asyncio
class TestEventInsurancePayout:
    """
    测试事件合约保险赔付逻辑
    """

    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        user = User(
            wallet_address="0x" + "a" * 40,
            user_level=1
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 为用户创建初始余额
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            balance=Decimal("1000.00"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        
        return user

    async def _expected_investment_quantity(
        self,
        test_session: AsyncSession,
        loss_amount: Decimal,
    ) -> Decimal:
        compensate_ratio = await DataDictionaryService().get_data_dictionary_value(
            session=test_session,
            name="INSURANCE_COMPENSATE_RATIO",
            default=Decimal("0.9"),
        )
        investment_ratio = await DataDictionaryService().get_data_dictionary_value(
            session=test_session,
            name="INSURANCE_COMPENSATE_INVESTMENT_RATIO",
            default=Decimal("0.2"),
        )
        return (loss_amount * compensate_ratio * investment_ratio).quantize(
            Decimal("0.000000000000000001"),
            rounding=ROUND_DOWN,
        )

    @pytest.mark.asyncio
    async def test_check_event_insurance_payout_success(
        self,
        test_session: AsyncSession,
        test_user: User
    ):
        """
        测试事件合约保险赔付成功场景：亏损额直接转为投资记录，不增加用户余额
        """
        service = SettlementService()
        
        # 1. 创建一个符合条件的仓位 (type=0, token_symbol=TAKER, 亏损)
        # 亏损 100 TAKER
        loss_amount = Decimal("100.00")
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("44000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            type=0, # 事件合约
            settlement_time=datetime.now(timezone.utc),
            profit_loss=-loss_amount
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # 2. 创建对应的保险扣费记录
        log = UserInsuranceWalletLog(
            user_id=test_user.id,
            trade_type=1, # 支出
            trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
            value=Decimal("5.00"),
            before_balance=Decimal("10.00"),
            after_balance=Decimal("5.00"),
            title="Insurance premium deduction (Event)",
            source_id=position.id
        )
        test_session.add(log)
        await test_session.commit()

        # 3. 记录执行前的余额
        from sqlalchemy import select
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance_before = res.scalar_one().balance

        # 4. 执行检查（应该触发赔付，即记录投资）
        await service.check_event_insurance_conditions(
            db=test_session,
            position=position
        )
        
        # 5. 验证余额未增加（新需求：不再直接给用户余额）
        await test_session.refresh(test_user)
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance_after = res.scalar_one().balance
        assert balance_after == balance_before
        
        # 6. 验证没有生成余额日志
        from models.user_balance_log import UserBalanceLog
        res = await test_session.execute(
            select(UserBalanceLog).where(
                UserBalanceLog.user_id == test_user.id,
                UserBalanceLog.trade_item == Constants.TRADE_ITEM["INSURANCE_COMPENSATION"]
            )
        )
        balance_log = res.scalars().all()
        assert len(balance_log) == 0

        # 7. 验证 UserInvestment 记录
        from models.user_investment import UserInvestment
        expected_investment_quantity = await self._expected_investment_quantity(
            test_session=test_session,
            loss_amount=loss_amount,
        )
        res = await test_session.execute(
            select(UserInvestment).where(
                UserInvestment.user_id == test_user.id,
                UserInvestment.token_quantity == expected_investment_quantity
            )
        )
        investment = res.scalar_one_or_none()
        assert investment is not None
        assert investment.status == 1

        # 8. 验证 DistributionHandleQueue 记录
        from models.distribution_handle_queue import DistributionHandleQueue
        res = await test_session.execute(
            select(DistributionHandleQueue).where(
                DistributionHandleQueue.source_id == investment.id,
                DistributionHandleQueue.type == Constants.HANDLE_TYPE["PURCHASE_FUND"]
            )
        )
        queue_item = res.scalar_one_or_none()
        assert queue_item is not None
        assert queue_item.handle_status == Constants.HANDLE_STATUS["UNPROCESSED"]

    @pytest.mark.asyncio
    async def test_check_event_insurance_payout_no_deduction(
        self,
        test_session: AsyncSession,
        test_user: User
    ):
        """
        测试事件合约保险赔付失败场景：没有扣费记录，不应赔付
        """
        service = SettlementService()
        
        # 1. 创建一个符合条件的仓位，但没有扣费记录
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("44000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            type=0,
            settlement_time=datetime.now(timezone.utc),
            profit_loss=-Decimal("100.00")
        )
        test_session.add(position)
        await test_session.commit()

        # 2. 记录执行前的余额
        from sqlalchemy import select
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance_before = res.scalar_one().balance

        # 3. 执行检查
        await service.check_event_insurance_conditions(
            db=test_session,
            position=position
        )
        
        # 4. 验证余额未变
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance_after = res.scalar_one().balance
        assert balance_after == balance_before

    @pytest.mark.asyncio
    async def test_check_event_insurance_payout_amount_exceeds_10_percent(
        self,
        test_session: AsyncSession,
        test_user: User
    ):
        """
        测试事件合约保险赔付失败场景：下单金额超过下单时可用余额的10%
        """
        service = SettlementService()

        # 设置用户结算后余额：总余额 900，冻结 0
        # 假设亏损 100，那么下单时余额 = 900 + 100 = 1000
        # 下单时可用余额 = 1000
        # 10% 可用余额 = 100
        # 下单金额 150 > 100，应该失败
        from sqlalchemy import select
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance = res.scalar_one()
        balance.balance = Decimal("900.00")  # 结算后余额
        balance.frozen_balance = Decimal("0.00")
        await test_session.commit()

        # 创建一个下单金额为 150 的仓位
        loss_amount = Decimal("100.00")
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("44000.00"),
            amount=Decimal("150.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            type=0,
            settlement_time=datetime.now(timezone.utc),
            profit_loss=-loss_amount  # 亏损 100
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # 创建保险扣费记录
        log = UserInsuranceWalletLog(
            user_id=test_user.id,
            trade_type=1,
            trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
            value=Decimal("5.00"),
            before_balance=Decimal("10.00"),
            after_balance=Decimal("5.00"),
            title="Insurance premium deduction (Event)",
            source_id=position.id
        )
        test_session.add(log)
        await test_session.commit()

        # 执行检查
        await service.check_event_insurance_conditions(
            db=test_session,
            position=position
        )

        # 验证没有生成 UserInvestment 记录（因为下单金额超过下单时可用余额的10%）
        from models.user_investment import UserInvestment
        res = await test_session.execute(
            select(UserInvestment).where(UserInvestment.user_id == test_user.id)
        )
        investments = res.scalars().all()
        assert len(investments) == 0

    @pytest.mark.asyncio
    async def test_check_event_insurance_payout_amount_equals_10_percent(
        self,
        test_session: AsyncSession,
        test_user: User
    ):
        """
        测试事件合约保险赔付成功场景：下单金额刚好等于下单时可用余额的10%
        """
        service = SettlementService()

        # 设置用户结算后余额：总余额 900
        # 假设亏损 100，那么下单时余额 = 900 + 100 = 1000
        # 下单时可用余额 = 1000
        # 10% 可用余额 = 100
        # 下单金额 100 == 100，应该成功
        from sqlalchemy import select
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance = res.scalar_one()
        balance.balance = Decimal("900.00")  # 结算后余额
        balance.frozen_balance = Decimal("0.00")
        await test_session.commit()

        # 创建下单金额为 100 的仓位
        loss_amount = Decimal("100.00")
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("44000.00"),
            amount=Decimal("100.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            type=0,
            settlement_time=datetime.now(timezone.utc),
            profit_loss=-loss_amount
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # 创建保险扣费记录
        log = UserInsuranceWalletLog(
            user_id=test_user.id,
            trade_type=1,
            trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
            value=Decimal("5.00"),
            before_balance=Decimal("10.00"),
            after_balance=Decimal("5.00"),
            title="Insurance premium deduction (Event)",
            source_id=position.id
        )
        test_session.add(log)
        await test_session.commit()

        # 执行检查
        await service.check_event_insurance_conditions(
            db=test_session,
            position=position
        )

        # 验证生成了 UserInvestment 记录
        from models.user_investment import UserInvestment
        expected_investment_quantity = await self._expected_investment_quantity(
            test_session=test_session,
            loss_amount=loss_amount,
        )
        res = await test_session.execute(
            select(UserInvestment).where(
                UserInvestment.user_id == test_user.id,
                UserInvestment.token_quantity == expected_investment_quantity
            )
        )
        investment = res.scalar_one_or_none()
        assert investment is not None

    @pytest.mark.asyncio
    async def test_check_event_insurance_payout_with_frozen_balance(
        self,
        test_session: AsyncSession,
        test_user: User
    ):
        """
        测试事件合约保险赔付：考虑冻结余额的情况
        下单时可用余额 = 下单时总余额 - 冻结余额
        """
        service = SettlementService()

        # 设置用户结算后余额：总余额 1000，冻结 600
        # 假设亏损 100，那么下单时余额 = 1000 + 100 = 1100
        # 下单时可用余额 = 1100 - 600 = 500
        # 10% 可用余额 = 50
        # 下单金额 50 == 50，应该成功
        from sqlalchemy import select
        res = await test_session.execute(
            select(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        balance = res.scalar_one()
        balance.balance = Decimal("1000.00")  # 结算后余额
        balance.frozen_balance = Decimal("600.00")
        await test_session.commit()

        # 创建下单金额为 50 的仓位
        loss_amount = Decimal("100.00")
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            close_price=Decimal("44000.00"),
            amount=Decimal("50.00"),
            token_symbol="TAKER",
            timeframe="15m",
            status="SETTLED",
            type=0,
            settlement_time=datetime.now(timezone.utc),
            profit_loss=-loss_amount
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # 创建保险扣费记录
        log = UserInsuranceWalletLog(
            user_id=test_user.id,
            trade_type=1,
            trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
            value=Decimal("5.00"),
            before_balance=Decimal("10.00"),
            after_balance=Decimal("5.00"),
            title="Insurance premium deduction (Event)",
            source_id=position.id
        )
        test_session.add(log)
        await test_session.commit()

        # 执行检查
        await service.check_event_insurance_conditions(
            db=test_session,
            position=position
        )

        # 验证生成了 UserInvestment 记录
        from models.user_investment import UserInvestment
        expected_investment_quantity = await self._expected_investment_quantity(
            test_session=test_session,
            loss_amount=loss_amount,
        )
        res = await test_session.execute(
            select(UserInvestment).where(
                UserInvestment.user_id == test_user.id,
                UserInvestment.token_quantity == expected_investment_quantity
            )
        )
        investment = res.scalar_one_or_none()
        assert investment is not None
