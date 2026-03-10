"""
User 模型单元测试

测试用户模型的创建、约束和关系功能
"""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User


class TestUserModel:
    """User 模型测试类"""
    
    @pytest.mark.asyncio
    async def test_create_user(self, test_session: AsyncSession):
        """
        测试创建用户
        
        验证需求: 1.1, 1.2, 1.4
        """
        # 创建用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=-1
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 验证用户创建成功
        assert user.id is not None
        assert user.wallet_address == "0x1234567890123456789012345678901234567890"
        assert user.user_level == -1
        assert user.referrer_id is None
        assert user.created_at is not None
        assert user.updated_at is not None
    
    @pytest.mark.asyncio
    async def test_wallet_address_unique_constraint(self, test_session: AsyncSession):
        """
        测试钱包地址唯一性约束
        
        验证需求: 1.5, 5.2
        """
        # 创建第一个用户
        user1 = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user1)
        await test_session.commit()
        
        # 尝试创建具有相同钱包地址的第二个用户
        user2 = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=1
        )
        test_session.add(user2)
        
        # 验证唯一性约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_user_level_valid_constraint(self, test_session: AsyncSession):
        """
        测试用户级别有效性约束（>= -1）
        
        验证需求: 1.2, 5.3
        """
        # 尝试创建级别小于 -1 的用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=-2
        )
        test_session.add(user)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_user_level_default_value(self, test_session: AsyncSession):
        """
        测试用户级别默认值
        
        验证需求: 1.2
        """
        # 创建用户时不指定级别
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 验证默认级别为 0
        assert user.user_level == 0
    
    @pytest.mark.asyncio
    async def test_referrer_relationship(self, test_session: AsyncSession):
        """
        测试邀请人关系（多对一）
        
        验证需求: 1.3, 4.1, 4.2
        """
        # 创建邀请人
        referrer = User(
            wallet_address="0x1111111111111111111111111111111111111111",
            user_level=1
        )
        test_session.add(referrer)
        await test_session.commit()
        await test_session.refresh(referrer)
        
        # 创建被邀请用户
        user = User(
            wallet_address="0x2222222222222222222222222222222222222222",
            user_level=-1,
            referrer_id=referrer.id
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 查询用户及其邀请人
        stmt = select(User).where(User.id == user.id)
        result = await test_session.execute(stmt)
        queried_user = result.scalar_one()
        
        # 验证邀请关系
        assert queried_user.referrer_id == referrer.id
        await test_session.refresh(queried_user, ["referrer"])
        assert queried_user.referrer.id == referrer.id
        assert queried_user.referrer.wallet_address == referrer.wallet_address
    
    @pytest.mark.asyncio
    async def test_referrals_relationship(self, test_session: AsyncSession):
        """
        测试被邀请用户关系（一对多）
        
        验证需求: 4.2
        """
        # 创建邀请人
        referrer = User(
            wallet_address="0x1111111111111111111111111111111111111111",
            user_level=2
        )
        test_session.add(referrer)
        await test_session.commit()
        await test_session.refresh(referrer)
        
        # 创建多个被邀请用户
        user1 = User(
            wallet_address="0x2222222222222222222222222222222222222222",
            user_level=-1,
            referrer_id=referrer.id
        )
        user2 = User(
            wallet_address="0x3333333333333333333333333333333333333333",
            user_level=0,
            referrer_id=referrer.id
        )
        test_session.add_all([user1, user2])
        await test_session.commit()
        
        # 查询邀请人及其所有被邀请用户
        stmt = select(User).where(User.id == referrer.id)
        result = await test_session.execute(stmt)
        queried_referrer = result.scalar_one()
        await test_session.refresh(queried_referrer, ["referrals"])
        
        # 验证被邀请用户列表
        assert len(queried_referrer.referrals) == 2
        wallet_addresses = {r.wallet_address for r in queried_referrer.referrals}
        assert "0x2222222222222222222222222222222222222222" in wallet_addresses
        assert "0x3333333333333333333333333333333333333333" in wallet_addresses
    
    @pytest.mark.asyncio
    async def test_referrer_nullable(self, test_session: AsyncSession):
        """
        测试邀请人字段可为空（顶级用户）
        
        验证需求: 4.3
        """
        # 创建没有邀请人的顶级用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=5
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 验证邀请人为空
        assert user.referrer_id is None
        await test_session.refresh(user, ["referrer"])
        assert user.referrer is None
    
    @pytest.mark.asyncio
    async def test_invalid_referrer_id(self, test_session: AsyncSession):
        """
        测试无效的邀请人 ID（外键约束）
        
        验证需求: 5.5
        """
        # 尝试创建具有不存在的邀请人 ID 的用户
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=-1,
            referrer_id=99999  # 不存在的 ID
        )
        test_session.add(user)
        
        # 验证外键约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_user_repr(self, test_session: AsyncSession):
        """
        测试用户字符串表示
        """
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=3
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 验证字符串表示
        repr_str = repr(user)
        assert "User" in repr_str
        assert "0x1234567890123456789012345678901234567890" in repr_str
        assert "user_level=3" in repr_str
