"""
UserBalance 模型单元测试

测试用户余额模型的创建、约束和关系功能
"""
import pytest
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User
from models.user_balance import UserBalance


class TestUserBalanceModel:
    """UserBalance 模型测试类"""
    
    @pytest.mark.asyncio
    async def test_create_user_balance(self, test_session: AsyncSession):
        """
        测试创建用户余额记录
        
        验证需求: 2.1, 2.2, 2.3
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建 TAKER 余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.5"),
            frozen_balance=Decimal("100.0")
        )
        test_session.add(balance)
        await test_session.commit()
        await test_session.refresh(balance)
        
        # 验证余额记录创建成功
        assert balance.id is not None
        assert balance.user_id == user.id
        assert balance.chain_id == 0
        assert balance.token_symbol == "TAKER"
        assert balance.token_address is None
        assert balance.balance == Decimal("1000.5")
        assert balance.frozen_balance == Decimal("100.0")
        assert balance.created_at is not None
        assert balance.updated_at is not None
    
    @pytest.mark.asyncio
    async def test_balance_non_negative_constraint(self, test_session: AsyncSession):
        """
        测试余额非负约束
        
        验证需求: 2.3, 3.4
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建负余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("-100.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_frozen_balance_non_negative_constraint(self, test_session: AsyncSession):
        """
        测试冻结余额非负约束
        
        验证需求: 2.3, 3.4
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建负冻结余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address="0xdac17f958d2ee523a2206206994597c13d831ec7",
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("-50.0")
        )
        test_session.add(balance)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_frozen_not_exceed_balance_constraint(self, test_session: AsyncSession):
        """
        测试冻结余额不超过总余额约束
        
        验证需求: 2.4, 3.4, 3.5
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 尝试创建冻结余额超过总余额的记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="USDC",
            token_address="0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
            balance=Decimal("100.0"),
            frozen_balance=Decimal("150.0")
        )
        test_session.add(balance)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_unique_constraint(self, test_session: AsyncSession):
        """
        测试唯一约束 (user_id, chain_id, token_symbol, token_address)
        
        验证需求: 2.5
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建第一条余额记录
        balance1 = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("10.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance1)
        await test_session.commit()
        
        # 尝试创建相同的余额记录
        balance2 = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("20.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance2)
        
        # 验证唯一性约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_user_relationship(self, test_session: AsyncSession):
        """
        测试用户关系
        
        验证需求: 2.1
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("500.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        await test_session.refresh(balance)
        
        # 查询余额记录及其关联用户
        stmt = select(UserBalance).where(UserBalance.id == balance.id)
        result = await test_session.execute(stmt)
        queried_balance = result.scalar_one()
        await test_session.refresh(queried_balance, ["user"])
        
        # 验证用户关系
        assert queried_balance.user.id == user.id
        assert queried_balance.user.wallet_address == user.wallet_address
    
    @pytest.mark.asyncio
    async def test_user_balances_relationship(self, test_session: AsyncSession):
        """
        测试用户的多个余额记录关系
        
        验证需求: 2.1
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建多个余额记录
        balance1 = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        balance2 = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("5.5"),
            frozen_balance=Decimal("1.0")
        )
        balance3 = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address="0xdac17f958d2ee523a2206206994597c13d831ec7",
            balance=Decimal("2000.0"),
            frozen_balance=Decimal("500.0")
        )
        test_session.add_all([balance1, balance2, balance3])
        await test_session.commit()
        
        # 查询用户及其所有余额记录
        stmt = select(User).where(User.id == user.id)
        result = await test_session.execute(stmt)
        queried_user = result.scalar_one()
        await test_session.refresh(queried_user, ["balances"])
        
        # 验证余额记录列表
        assert len(queried_user.balances) == 3
        symbols = {b.token_symbol for b in queried_user.balances}
        assert "TAKER" in symbols
        assert "ETH" in symbols
        assert "USDT" in symbols
    
    @pytest.mark.asyncio
    async def test_default_values(self, test_session: AsyncSession):
        """
        测试默认值
        
        验证需求: 2.3, 3.5
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建余额记录，不指定 balance 和 frozen_balance
        balance = UserBalance(
            user_id=user.id,
            chain_id=1,
            token_symbol="BNB",
            token_address="0x0"
        )
        test_session.add(balance)
        await test_session.commit()
        await test_session.refresh(balance)
        
        # 验证默认值
        assert balance.balance == Decimal("0")
        assert balance.frozen_balance == Decimal("0")
    
    @pytest.mark.asyncio
    async def test_cascade_delete(self, test_session: AsyncSession):
        """
        测试级联删除：删除用户时自动删除其余额记录
        
        验证需求: 2.1
        """
        # 创建测试用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建余额记录
        balance = UserBalance(
            user_id=user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()
        balance_id = balance.id
        
        # 删除用户
        await test_session.delete(user)
        await test_session.commit()
        
        # 验证余额记录也被删除
        stmt = select(UserBalance).where(UserBalance.id == balance_id)
        result = await test_session.execute(stmt)
        deleted_balance = result.scalar_one_or_none()
        assert deleted_balance is None
