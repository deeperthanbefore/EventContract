"""
保险钱包服务单元测试

测试 InsuranceWalletService 的业务逻辑
"""
import pytest
import pytest_asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

import sys
import os
sys.path.insert(0, '/app')

from models.user_insurance_wallet import UserInsuranceWallet
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from services.insurance_wallet_service import InsuranceWalletService
from utils.constants import Constants


class TestInsuranceWalletService:
    """保险钱包服务测试类"""
    
    @pytest.fixture
    def insurance_service(self):
        """创建保险钱包服务实例"""
        return InsuranceWalletService()
    
    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        """创建测试用户"""
        from models.user import User
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user
    
    @pytest.mark.asyncio
    async def test_get_or_create_wallet(self, insurance_service, test_session, test_user):
        """测试获取或创建钱包"""
        # 确保钱包不存在
        from sqlalchemy import delete
        await test_session.execute(
            delete(UserInsuranceWallet).where(UserInsuranceWallet.user_id == test_user.id)
        )
        await test_session.commit()
        
        # 首次调用，应该创建新钱包
        wallet = await insurance_service.get_or_create_wallet(test_user.id, test_session)
        assert wallet is not None
        assert wallet.user_id == test_user.id
        assert wallet.balance == Decimal("0")
        assert wallet.switch == 0
        
        # 再次调用，应该返回已存在的钱包
        wallet2 = await insurance_service.get_or_create_wallet(test_user.id, test_session)
        assert wallet2.id == wallet.id
        
        # 测试 for_update 参数
        wallet3 = await insurance_service.get_or_create_wallet(test_user.id, test_session, for_update=True)
        assert wallet3.id == wallet.id
    
    @pytest.mark.asyncio
    async def test_add_balance(self, insurance_service, test_session, test_user):
        """测试增加余额"""
        # 增加余额
        amount = Decimal("100.00")
        title = "Test Add Balance"
        trade_item = 1
        source_id = 1
        
        wallet = await insurance_service.add_balance(
            user_id=test_user.id,
            amount=amount,
            title=title,
            trade_item=trade_item,
            source_id=source_id,
            session=test_session
        )
        
        # 验证结果
        assert wallet.balance == amount
        
        # 验证日志记录
        from sqlalchemy import select
        result = await test_session.execute(
            select(UserInsuranceWalletLog).where(
                UserInsuranceWalletLog.user_id == test_user.id,
                UserInsuranceWalletLog.source_id == source_id
            )
        )
        log = result.scalar_one_or_none()
        assert log is not None
        assert log.trade_type == Constants.TRADE_TYPE["INCOME"]
        assert log.trade_item == trade_item
        assert log.value == amount
        assert log.before_balance == Decimal("0")
        assert log.after_balance == amount
        assert log.title == title
    
    @pytest.mark.asyncio
    async def test_add_balance_negative_amount(self, insurance_service, test_session, test_user):
        """测试增加负金额"""
        # 增加负金额，应该抛出 ValueError
        with pytest.raises(ValueError, match="增加金额必须大于0"):
            await insurance_service.add_balance(
                user_id=test_user.id,
                amount=Decimal("-100.00"),
                title="Test Add Negative Balance",
                trade_item=1,
                source_id=1,
                session=test_session
            )
    
    @pytest.mark.asyncio
    async def test_add_balance_zero_amount(self, insurance_service, test_session, test_user):
        """测试增加零金额"""
        # 增加零金额，应该抛出 ValueError
        with pytest.raises(ValueError, match="增加金额必须大于0"):
            await insurance_service.add_balance(
                user_id=test_user.id,
                amount=Decimal("0"),
                title="Test Add Zero Balance",
                trade_item=1,
                source_id=1,
                session=test_session
            )
    
    @pytest.mark.asyncio
    async def test_deduct_balance(self, insurance_service, test_session, test_user):
        """测试减少余额"""
        # 先增加余额
        initial_amount = Decimal("200.00")
        await insurance_service.add_balance(
            user_id=test_user.id,
            amount=initial_amount,
            title="Test Initial Balance",
            trade_item=1,
            source_id=1,
            session=test_session
        )
        
        # 减少余额
        deduct_amount = Decimal("100.00")
        title = "Test Deduct Balance"
        trade_item = 2
        source_id = 2
        
        wallet = await insurance_service.deduct_balance(
            user_id=test_user.id,
            amount=deduct_amount,
            title=title,
            trade_item=trade_item,
            source_id=source_id,
            session=test_session
        )
        
        # 验证结果
        expected_balance = initial_amount - deduct_amount
        assert wallet.balance == expected_balance
        
        # 验证日志记录
        from sqlalchemy import select
        result = await test_session.execute(
            select(UserInsuranceWalletLog).where(
                UserInsuranceWalletLog.user_id == test_user.id,
                UserInsuranceWalletLog.source_id == source_id
            )
        )
        log = result.scalar_one_or_none()
        assert log is not None
        assert log.trade_type == Constants.TRADE_TYPE["EXPENSE"]
        assert log.trade_item == trade_item
        assert log.value == deduct_amount
        assert log.before_balance == initial_amount
        assert log.after_balance == expected_balance
        assert log.title == title
    
    @pytest.mark.asyncio
    async def test_deduct_balance_negative_amount(self, insurance_service, test_session, test_user):
        """测试减少负金额"""
        # 减少负金额，应该抛出 ValueError
        with pytest.raises(ValueError, match="减少金额必须大于0"):
            await insurance_service.deduct_balance(
                user_id=test_user.id,
                amount=Decimal("-100.00"),
                title="Test Deduct Negative Balance",
                trade_item=2,
                source_id=2,
                session=test_session
            )
    
    @pytest.mark.asyncio
    async def test_deduct_balance_zero_amount(self, insurance_service, test_session, test_user):
        """测试减少零金额"""
        # 减少零金额，应该抛出 ValueError
        with pytest.raises(ValueError, match="减少金额必须大于0"):
            await insurance_service.deduct_balance(
                user_id=test_user.id,
                amount=Decimal("0"),
                title="Test Deduct Zero Balance",
                trade_item=2,
                source_id=2,
                session=test_session
            )
    
    @pytest.mark.asyncio
    async def test_deduct_balance_insufficient(self, insurance_service, test_session, test_user):
        """测试余额不足"""
        # 钱包初始余额为0，尝试减少余额，应该抛出 ValueError
        with pytest.raises(ValueError, match="保险钱包余额不足"):
            await insurance_service.deduct_balance(
                user_id=test_user.id,
                amount=Decimal("100.00"),
                title="Test Deduct Insufficient Balance",
                trade_item=2,
                source_id=2,
                session=test_session
            )
    
    @pytest.mark.asyncio
    async def test_add_and_deduct_balance_multiple_times(self, insurance_service, test_session, test_user):
        """测试多次增加和减少余额"""
        # 第一次增加
        await insurance_service.add_balance(
            user_id=test_user.id,
            amount=Decimal("100.00"),
            title="Test Add 1",
            trade_item=1,
            source_id=1,
            session=test_session
        )
        
        # 第二次增加
        await insurance_service.add_balance(
            user_id=test_user.id,
            amount=Decimal("200.00"),
            title="Test Add 2",
            trade_item=1,
            source_id=2,
            session=test_session
        )
        
        # 第一次减少
        await insurance_service.deduct_balance(
            user_id=test_user.id,
            amount=Decimal("150.00"),
            title="Test Deduct 1",
            trade_item=2,
            source_id=3,
            session=test_session
        )
        
        # 第三次增加
        await insurance_service.add_balance(
            user_id=test_user.id,
            amount=Decimal("50.00"),
            title="Test Add 3",
            trade_item=1,
            source_id=4,
            session=test_session
        )
        
        # 验证最终余额
        from sqlalchemy import select
        result = await test_session.execute(
            select(UserInsuranceWallet).where(UserInsuranceWallet.user_id == test_user.id)
        )
        wallet = result.scalar_one_or_none()
        assert wallet is not None
        assert wallet.balance == Decimal("200.00")  # 100 + 200 - 150 + 50 = 200
        
        # 验证日志数量
        log_result = await test_session.execute(
            select(UserInsuranceWalletLog).where(UserInsuranceWalletLog.user_id == test_user.id)
        )
        logs = log_result.scalars().all()
        assert len(logs) == 4
