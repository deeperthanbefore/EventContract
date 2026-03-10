"""
用户服务测试模块

测试 UserService 的各项功能
"""
import pytest
from eth_account import Account

import sys
sys.path.insert(0, '/app')

from services.user_service import UserService
from models.user import User


class TestUserService:
    """用户服务测试类"""
    
    @pytest.fixture
    def user_service(self):
        """创建用户服务实例"""
        return UserService()
    
    @pytest.fixture
    def test_wallet(self):
        """创建测试钱包"""
        account = Account.create()
        return {
            "address": account.address,
            "private_key": account.key.hex()
        }
    
    @pytest.mark.asyncio
    async def test_get_user_by_id_exists(
        self,
        user_service,
        test_session,
        test_wallet
    ):
        """测试根据 ID 查询存在的用户"""
        # 创建用户
        user = await user_service.create_user(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 查询用户
        found_user = await user_service.get_user_by_id(user.id, test_session)
        
        assert found_user is not None
        assert found_user.id == user.id
        assert found_user.wallet_address == user.wallet_address
    
    @pytest.mark.asyncio
    async def test_get_user_by_id_not_exists(
        self,
        user_service,
        test_session
    ):
        """测试根据 ID 查询不存在的用户"""
        found_user = await user_service.get_user_by_id(99999, test_session)
        assert found_user is None
    
    @pytest.mark.asyncio
    async def test_get_user_by_wallet_exists(
        self,
        user_service,
        test_session,
        test_wallet
    ):
        """测试根据钱包地址查询存在的用户"""
        # 创建用户
        user = await user_service.create_user(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 查询用户
        found_user = await user_service.get_user_by_wallet(
            test_wallet["address"],
            test_session
        )
        
        assert found_user is not None
        assert found_user.id == user.id
        assert found_user.wallet_address.lower() == test_wallet["address"].lower()
    
    @pytest.mark.asyncio
    async def test_get_user_by_wallet_case_insensitive(
        self,
        user_service,
        test_session,
        test_wallet
    ):
        """测试钱包地址查询不区分大小写"""
        # 创建用户
        user = await user_service.create_user(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 使用大写地址查询
        found_user = await user_service.get_user_by_wallet(
            test_wallet["address"].upper(),
            test_session
        )
        
        assert found_user is not None
        assert found_user.id == user.id
    
    @pytest.mark.asyncio
    async def test_get_user_by_wallet_not_exists(
        self,
        user_service,
        test_session
    ):
        """测试根据钱包地址查询不存在的用户"""
        found_user = await user_service.get_user_by_wallet(
            "0x0000000000000000000000000000000000000000",
            test_session
        )
        assert found_user is None
    
    @pytest.mark.asyncio
    async def test_create_user_without_referrer(
        self,
        user_service,
        test_session,
        test_wallet
    ):
        """测试创建没有邀请人的用户"""
        user = await user_service.create_user(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        
        assert user is not None
        assert user.id is not None
        assert user.wallet_address.lower() == test_wallet["address"].lower()
        assert user.user_level == 0
        assert user.referrer_id is None
    
    @pytest.mark.asyncio
    async def test_create_user_with_valid_referrer(
        self,
        user_service,
        test_session
    ):
        """测试创建有有效邀请人的用户"""
        # 创建邀请人
        referrer_account = Account.create()
        referrer = await user_service.create_user(
            wallet_address=referrer_account.address,
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 创建被邀请用户
        new_account = Account.create()
        new_user = await user_service.create_user(
            wallet_address=new_account.address,
            referrer_code=referrer.referrer_code,
            session=test_session
        )
        
        assert new_user.referrer_id == referrer.id
    
    @pytest.mark.asyncio
    async def test_create_user_with_invalid_referrer(
        self,
        user_service,
        test_session,
        test_wallet
    ):
        """测试创建用户时使用无效的邀请码"""
        user = await user_service.create_user(
            wallet_address=test_wallet["address"],
            referrer_code="INVALID",  # 不存在的邀请码
            session=test_session
        )
        
        # 应该忽略无效的邀请码
        assert user.referrer_id is None
    
    @pytest.mark.asyncio
    async def test_get_referrals_empty(
        self,
        user_service,
        test_session,
        test_wallet
    ):
        """测试获取空的邀请列表"""
        # 创建用户
        user = await user_service.create_user(
            wallet_address=test_wallet["address"],
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 获取邀请列表
        referrals, total = await user_service.get_referrals(
            user_id=user.id,
            page=1,
            page_size=20,
            session=test_session
        )
        
        assert len(referrals) == 0
        assert total == 0
    
    @pytest.mark.asyncio
    async def test_get_referrals_with_data(
        self,
        user_service,
        test_session
    ):
        """测试获取有数据的邀请列表"""
        # 创建邀请人
        referrer_account = Account.create()
        referrer = await user_service.create_user(
            wallet_address=referrer_account.address,
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 创建 3 个被邀请用户
        for _ in range(3):
            new_account = Account.create()
            await user_service.create_user(
                wallet_address=new_account.address,
                referrer_code=referrer.referrer_code,
                session=test_session
            )
        await test_session.commit()
        
        # 获取邀请列表
        referrals, total = await user_service.get_referrals(
            user_id=referrer.id,
            page=1,
            page_size=20,
            session=test_session
        )
        
        assert len(referrals) == 3
        assert total == 3
        # 验证所有被邀请用户的 referrer_id 都是邀请人的 ID
        for referral in referrals:
            assert referral.referrer_id == referrer.id
    
    @pytest.mark.asyncio
    async def test_get_referrals_pagination(
        self,
        user_service,
        test_session
    ):
        """测试邀请列表分页"""
        # 创建邀请人
        referrer_account = Account.create()
        referrer = await user_service.create_user(
            wallet_address=referrer_account.address,
            referrer_code=None,
            session=test_session
        )
        await test_session.commit()
        
        # 创建 5 个被邀请用户
        for _ in range(5):
            new_account = Account.create()
            await user_service.create_user(
                wallet_address=new_account.address,
                referrer_code=referrer.referrer_code,
                session=test_session
            )
        await test_session.commit()
        
        # 获取第一页（每页 2 条）
        referrals_page1, total = await user_service.get_referrals(
            user_id=referrer.id,
            page=1,
            page_size=2,
            session=test_session
        )
        
        assert len(referrals_page1) == 2
        assert total == 5
        
        # 获取第二页
        referrals_page2, _ = await user_service.get_referrals(
            user_id=referrer.id,
            page=2,
            page_size=2,
            session=test_session
        )
        
        assert len(referrals_page2) == 2
        
        # 获取第三页
        referrals_page3, _ = await user_service.get_referrals(
            user_id=referrer.id,
            page=3,
            page_size=2,
            session=test_session
        )
        
        assert len(referrals_page3) == 1
