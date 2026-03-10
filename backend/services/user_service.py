"""
用户服务模块

提供用户相关的业务逻辑处理
"""
from typing import List, Optional, Tuple
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from decimal import Decimal
from models.user import User
from models.user_statistics import UserStatistics
from models.team_path import TeamPath
from models.distribution_handle_queue import DistributionHandleQueue
from utils.constants import Constants
from services.balance_service import BalanceService
from services.data_dictionary_service import DataDictionaryService
from models.user_power_wallet import UserPowerWallet

class UserService:
    """用户服务类，处理用户相关的业务逻辑"""
    
    async def get_user_by_id(
        self,
        user_id: int,
        session: AsyncSession
    ) -> Optional[User]:
        """
        根据用户 ID 查询用户
        
        Args:
            user_id: 用户 ID
            session: 数据库会话
        
        Returns:
            Optional[User]: 用户对象，如果不存在则返回 None
        """
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def get_user_by_wallet(
        self,
        wallet_address: str,
        session: AsyncSession
    ) -> Optional[User]:
        """
        根据钱包地址查询用户
        
        Args:
            wallet_address: 钱包地址（不区分大小写）
            session: 数据库会话
        
        Returns:
            Optional[User]: 用户对象，如果不存在则返回 None
        """
        # 将钱包地址转换为小写进行查询
        normalized_address = wallet_address.lower()
        result = await session.execute(
            select(User).where(
                func.lower(User.wallet_address) == normalized_address
            )
        )
        return result.scalar_one_or_none()
    

    async def get_user_by_referrer_code(
        self,
        referrer_code: str,
        session: AsyncSession
    ) -> Optional[User]:
        """
        根据邀请码查询用户
        
        Args:
            referrer_code: 邀请码
            session: 数据库会话
        
        Returns:
            Optional[User]: 用户对象，如果不存在则返回 None
        """
        result = await session.execute(
            select(User).where(User.referrer_code == referrer_code)
        )
        return result.scalar_one_or_none()


    async def create_user(
        self,
        wallet_address: str,
        referrer_code: Optional[str],
        session: AsyncSession
    ) -> User:
        """
        创建新用户
        
        Args:
            wallet_address: 钱包地址
            referrer_code: 邀请码（可选）
            session: 数据库会话
        
        Returns:
            User: 创建的用户对象
        
        Note:
            - 如果提供了 referrer_code，会验证邀请人是否存在
            - 如果邀请人不存在或 referrer_code 无效，将设置为 None
            - 确保 referrer_code 不能指向用户自己（虽然新用户还没有 ID）
        """

        balance_service = BalanceService()
        data_dictionary_service = DataDictionaryService()

        # 验证邀请人是否存在
        validated_referrer_id = None
        if referrer_code is not None:
            referrer = await self.get_user_by_referrer_code(referrer_code, session)
            if referrer is not None:
                validated_referrer_id = referrer.id
        
        # 生成邀请码
        new_user_referrer_code = await self.generate_referrer_code(session)

        # 创建新用户，钱包地址转换为小写
        new_user = User(
            wallet_address=wallet_address.lower(),
            user_level=0,  # 默认等级为 0（新用户不参与分成）
            referrer_id=validated_referrer_id,
            referrer_code=new_user_referrer_code
        )
        
        session.add(new_user)
        await session.flush()  # 刷新以获取生成的 ID
        await session.refresh(new_user)  # 刷新对象以获取所有字段

        # 新用户注册赠送TAKER
        # 从数据字典表获取新用户注册赠送TAKER的数量
        register_gift_amount = await data_dictionary_service.get_data_dictionary_value(
            session=session,
            name="REGISTER_GIFT_AMOUNT",
            default=Decimal("6"),
        )

        # 给新用户添加TAKER余额
        await balance_service.add_user_balance(
            user_id=new_user.id,
            chain_id=0,
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            trade_item=Constants.TRADE_ITEM["REGISTER_GIFT"],
            title=f"Register gift",
            amount=Decimal(register_gift_amount),
            source_id=new_user.id,
            session=session,
        )

        # 创建用户统计记录
        user_statistics = UserStatistics(
            user_id=new_user.id
        )
        session.add(user_statistics)# 

        # 创建用户算力表
        user_power_wallet = UserPowerWallet(
            user_id=new_user.id,
            value=Decimal("0"),
            level=0,
            level_type=0,
            effective_status=0,
            total_income=Decimal("0"),
            acceleration_quota=Decimal("0"),
        )
        session.add(user_power_wallet)

        if validated_referrer_id is not None:

                result = await session.execute(
                    select(TeamPath).where(TeamPath.user_id == validated_referrer_id)
                )
                inviter_team_path = result.scalar_one_or_none()

                if inviter_team_path is None:
                    all_parent_id = "/" + str(validated_referrer_id) + "/"
                else:
                    all_parent_id = "/"  + str(validated_referrer_id) +  inviter_team_path.all_parent_id

                # 创建teamPath表
                team_path = TeamPath(
                    user_id=new_user.id,
                    parent_id=validated_referrer_id,
                    all_parent_id=all_parent_id
                )
                session.add(team_path)

                # 创建分销处理队列表
                distribution_handle_queue = DistributionHandleQueue(
                    source_id=new_user.id,
                    type=Constants.HANDLE_TYPE["REGISTER"],
                    handle_status=Constants.HANDLE_STATUS["UNPROCESSED"]
                )
                session.add(distribution_handle_queue)    
        
        return new_user

    async def get_referrals(
        self,
        user_id: int,
        page: int,
        page_size: int,
        session: AsyncSession
    ) -> Tuple[List[User], int]:
        """
        获取用户的邀请列表（支持分页）
        
        Args:
            user_id: 用户 ID
            page: 页码（从 1 开始）
            page_size: 每页数量
            session: 数据库会话
        
        Returns:
            Tuple[List[User], int]: (用户列表, 总数)
        """
        # 计算偏移量
        offset = (page - 1) * page_size
        
        # 查询总数
        count_result = await session.execute(
            select(func.count(User.id)).where(User.referrer_id == user_id)
        )
        total = count_result.scalar_one()
        
        # 查询分页数据
        result = await session.execute(
            select(User)
            .where(User.referrer_id == user_id)
            .order_by(User.created_at.desc())  # 按创建时间倒序
            .limit(page_size)
            .offset(offset)
        )
        users = result.scalars().all()
        
        return list(users), total

    async def generate_referrer_code(
        self,
        session: AsyncSession,
    ) -> str:
        """
        生成唯一的 6 位邀请码（A-Z + 1-9），并确保数据库中不重复
        """
        import secrets

        model = "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789"
        chars = list(model)

        while True:
            code = "".join(secrets.choice(chars) for _ in range(6))
            result = await session.execute(select(User).where(User.referrer_code == code))
            exists = result.scalar_one_or_none()
            if exists is None:
                return code
