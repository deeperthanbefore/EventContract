"""
用户级别场景测试

测试不同用户级别的业务场景
"""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User


class TestUserLevelScenarios:
    """用户级别场景测试类"""

    @pytest.mark.asyncio
    async def test_new_user_has_level_zero(self, test_session: AsyncSession):
        """
        测试新用户默认级别为 0

        验证：新注册用户应该是 level = 0
        """
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)

        assert user.user_level == 0

    @pytest.mark.asyncio
    async def test_different_level_users_in_referral_chain(
        self, test_session: AsyncSession
    ):
        """
        测试邀请链中不同级别的用户

        验证：邀请链可以包含不同级别的用户
        - 邀请人可以是任意级别（-1, 0-8）
        - 被邀请人默认是 0
        """
        # 创建不同级别的邀请人
        referrer_level_0 = User(
            wallet_address="0x1111111111111111111111111111111111111111", user_level=0
        )
        referrer_level_5 = User(
            wallet_address="0x2222222222222222222222222222222222222222", user_level=5
        )
        referrer_level_minus_1 = User(
            wallet_address="0x3333333333333333333333333333333333333333", user_level=-1
        )

        test_session.add_all(
            [referrer_level_0, referrer_level_5, referrer_level_minus_1]
        )
        await test_session.commit()
        await test_session.refresh(referrer_level_0)
        await test_session.refresh(referrer_level_5)
        await test_session.refresh(referrer_level_minus_1)

        # 创建被邀请用户
        invited_by_0 = User(
            wallet_address="0x4444444444444444444444444444444444444444",
            referrer_id=referrer_level_0.id,
        )
        invited_by_5 = User(
            wallet_address="0x5555555555555555555555555555555555555555",
            referrer_id=referrer_level_5.id,
        )
        invited_by_minus_1 = User(
            wallet_address="0x6666666666666666666666666666666666666666",
            referrer_id=referrer_level_minus_1.id,
        )

        test_session.add_all([invited_by_0, invited_by_5, invited_by_minus_1])
        await test_session.commit()

        # 验证所有被邀请用户都是 level = 0（默认值）
        await test_session.refresh(invited_by_0)
        await test_session.refresh(invited_by_5)
        await test_session.refresh(invited_by_minus_1)

        assert invited_by_0.user_level == 0
        assert invited_by_5.user_level == 0
        assert invited_by_minus_1.user_level == 0

        # 验证邀请关系正确
        assert invited_by_0.referrer_id == referrer_level_0.id
        assert invited_by_5.referrer_id == referrer_level_5.id
        assert invited_by_minus_1.referrer_id == referrer_level_minus_1.id

    @pytest.mark.asyncio
    async def test_user_can_have_any_valid_level(self, test_session: AsyncSession):
        """
        测试用户可以拥有任意有效级别

        验证：用户可以被设置为 -1 到 8 的任意级别
        """
        users = []
        for level in range(-1, 9):
            user = User(
                wallet_address=f"0x{str(level).zfill(40)}",
                user_level=level,
            )
            users.append(user)

        test_session.add_all(users)
        await test_session.commit()

        # 验证所有用户都创建成功
        for user in users:
            await test_session.refresh(user)
            assert user.id is not None
