"""
分销处理模块

提供分销相关的业务逻辑处理
"""
from typing import List, Optional, Tuple
from sqlalchemy import select, func, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession
from decimal import Decimal, ROUND_DOWN
import time
from datetime import datetime
import traceback

from models.user import User
from models.team_path import TeamPath
from models.user_statistics import UserStatistics
from models.team_level_param import TeamLevelParam
from models.team_relation import TeamRelation
from models.distribution_handle_queue import DistributionHandleQueue
from models.position import Position
from models.recharge_record import RechargeRecord
from models.user_investment import UserInvestment
from models.user_power_wallet import UserPowerWallet
from models.user_power_wallet_log import UserPowerWalletLog
from models.power_params import PowerParams
from models.power_level_params import PowerLevelParams
from models.user_balance import UserBalance
from models.user_balance_log import UserBalanceLog
from models.user_acceleration_quota_log import UserAccelerationQuotaLog
from services.balance_service import BalanceService
from services.data_dictionary_service import DataDictionaryService
from services.insurance_wallet_service import InsuranceWalletService
from utils.constants import Constants
from config import settings
import httpx

class DistributionHandleService:
    """
    分销处理服务类
    """

    async def handle(self, db: AsyncSession) -> None:
        """
        处理分销队列
        
        参数:
            db: 数据库会话
        """
        try:
            # 查询待处理的队列
            # 使用 with_for_update(skip_locked=True) 避免并发冲突
            result = await db.execute(
                select(DistributionHandleQueue)
                .where(DistributionHandleQueue.handle_status == Constants.HANDLE_STATUS["UNPROCESSED"])
                .with_for_update(skip_locked=True)
            )
            handle_queue_list = result.scalars().all()

            team_path = None
            team_relation = None
            all_parent_id_str = None
            all_parent_id = None
            user_statistics = None

            for handle_queue in handle_queue_list:

                print(f"Distribution handle sourceId: {str(handle_queue.source_id)}, type: {str(handle_queue.type)}")

                # 处理类型: 0->注册; 1->下单; 2->充值; 3->申购基金
                if handle_queue.type == Constants.HANDLE_TYPE["REGISTER"]:
                    # 查询TeamPath记录
                    result = await db.execute(
                        select(TeamPath).where(TeamPath.user_id == handle_queue.source_id)
                    )
                    team_path = result.scalar_one_or_none()

                    if team_path:
                        # 解析所有上级ID
                        all_parent_id_str = team_path.all_parent_id[1:-1]  # 去除首尾的'/'
                        all_parent_id = all_parent_id_str.split("/")

                        for i, parent_id_str in enumerate(all_parent_id):
                            parent_id = int(parent_id_str)

                            # 查询用户统计信息，并加锁防止并发更新
                            result = await db.execute(
                                select(UserStatistics)
                                .where(UserStatistics.user_id == parent_id)
                                .with_for_update()
                            )
                            user_statistics = result.scalar_one_or_none()

                            if user_statistics:
                                # 检查团队关系是否已存在
                                result = await db.execute(
                                    select(TeamRelation).where(
                                        TeamRelation.user_id == parent_id,
                                        TeamRelation.subordinate_id == team_path.user_id
                                    )
                                )
                                existing_relation = result.scalar_one_or_none()
                                if existing_relation:
                                    continue

                                if i == 0:
                                    user_statistics.direct_count += 1  # 直推人数
                                elif i == 1:
                                    user_statistics.indirect_count += 1  # 间推人数

                                user_statistics.team_count += 1  # 团队人数

                                # 创建团队关系
                                team_relation = TeamRelation()
                                team_relation.user_id = parent_id
                                team_relation.subordinate_id = team_path.user_id
                                team_relation.level = i + 1

                                db.add(team_relation)

                elif handle_queue.type == Constants.HANDLE_TYPE["CREATE_ORDER"]:
                    # 处理类型: 1->下单
                    await self.handle_order(db, handle_queue.source_id)

                elif handle_queue.type == Constants.HANDLE_TYPE["RECHARGE"]:
                    processed = await self.handle_recharge(db, handle_queue.source_id)
                    if not processed:
                        continue

                elif handle_queue.type == Constants.HANDLE_TYPE["PURCHASE_FUND"]:
                    await self.handle_purchase_fund(db, handle_queue.source_id)

                # 更新处理状态
                handle_queue.handle_status = Constants.HANDLE_STATUS["PROCESSED"]
                handle_queue.update_time = datetime.now()

                await db.commit()
        except Exception as e:
            await db.rollback()
            print(f"Distribution handle error: {str(e)}")
            import traceback
            traceback.print_exc()
            raise RuntimeError(f"Distribution handle error: {str(e)}")


    async def find_team_user_by_team_level(
        self,
        db: AsyncSession,
        user_id: int,
        level: int
    ) -> Optional[User]:
        """
        根据团队级别查找团队用户
        
        参数:
            db: 数据库会话
            user_id: 用户ID
            level: 团队级别
            
        返回:
            符合条件的用户对象，如果没有找到则返回None
        """
        # 查询TeamPath记录
        result = await db.execute(
            select(TeamPath).where(TeamPath.user_id == user_id)
        )
        team_path = result.scalar_one_or_none()

        if team_path:
            # 解析所有上级ID
            all_parent_id_str = team_path.all_parent_id[1:-1]  # 去除首尾的'/'
            if not all_parent_id_str:
                return None
            all_parent_id = all_parent_id_str.split("/")

            for parent_id_str in all_parent_id:
                parent_id = int(parent_id_str)

                # 查询成员信息
                result = await db.execute(
                    select(User).where(User.id == parent_id)
                )
                user = result.scalar_one_or_none()

                if user:
                    # 检查团队级别是否匹配
                    if user.user_level >= level:
                        return user
        return None

    async def compute_level_reward(
        self,
        db: AsyncSession,
        team_level_user: User,
        range_reward: Optional[Decimal],
        base_amount: Decimal,
        source_id: int
    ) -> None:
        """
        计算团队等级奖励
        
        参数:
            db: 数据库会话
            team_level_user: 团队等级用户
            range_reward: 范围奖励
            base_amount: 基础金额
            source_id: 源ID
        """
        if base_amount <= Decimal('0'):
            return

        percent = Decimal('0.01')

        # 获取团队等级参数
        result = await db.execute(
            select(TeamLevelParam).where(TeamLevelParam.level == team_level_user.user_level)
        )
        level_param = result.scalar_one_or_none()

        if not level_param:
            return

        team_reward = Decimal('0')

        if range_reward is not None:
            temp_big = level_param.reward_ratio - range_reward
            if temp_big <= 0:
                return
            team_reward = temp_big * percent * base_amount
        else:
            team_reward = level_param.reward_ratio * percent * base_amount

        # 查询团队关系
        result = await db.execute(
            select(TeamRelation).where(
                TeamRelation.user_id == team_level_user.id,
                TeamRelation.subordinate_id == source_id
            )
        )
        team_relation = result.scalar_one_or_none()

        if team_relation:
            title = f"Team Level {team_relation.level} Reward"
        else:
            title = f"Team Reward"

        # 调用balance_service增加用户余额
        balance_service = BalanceService()
        await balance_service.add_user_balance(
            user_id=team_level_user.id,
            chain_id=0,  # 平台内部资产
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            trade_item=Constants.TRADE_ITEM["CONTRACT_TEAM_REWARD"],
            title=title,
            amount=team_reward,
            source_id=source_id,
            session=db
        )

        # 计算平级奖励
        result_inviter = await db.execute(
            select(User).where(User.id == team_level_user.referrer_id)
        )
        inviter = result_inviter.scalar_one_or_none()
        if inviter and inviter.user_level == team_level_user.user_level:
            
            # 平级奖励比例
            flat_reward_ratio = await DataDictionaryService().get_data_dictionary_value(
                session=db,
                name="TRADE_FLAT_REWARD_RATIO",
                default=Decimal("0.1"),
            )
            # 平级奖励为上级奖励金额 * 平级奖励比例
            flat_reward = team_reward * flat_reward_ratio
            
            # 调用balance_service增加用户余额
            await balance_service.add_user_balance(
                user_id=inviter.id,
                chain_id=0,  # 平台内部资产
                token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                trade_item=Constants.TRADE_ITEM["CONTRACT_FLAT_REWARD"],
                title=f"Flat Reward",
                amount=flat_reward,
                source_id=source_id,
                session=db
            )

        # 如果等级不是最大团队等级，则递归查找更高等级
        if level_param.level != Constants.MAX_TEAM_LEVEL:
            # 查找更高级别的团队用户
            higher_level_user = await self.find_team_user_by_team_level(
                db, team_level_user.id, level_param.level + 1
            )

            if higher_level_user:
                await self.compute_level_reward(
                    db, higher_level_user, level_param.reward_ratio, base_amount, source_id
                )

    async def handle_recharge(self, db: AsyncSession, recharge_id: int) -> bool:
        recharge_result = await db.execute(
            select(RechargeRecord).where(RechargeRecord.id == recharge_id)
        )
        recharge = recharge_result.scalar_one_or_none()
        if not recharge:
            return True
        check_status = await self.check_transaction_status(recharge.hash)
        if check_status is None:
            return False
        if check_status:
            recharge.status = 1
            balance_service = BalanceService()
            
            # 根据充值记录的币种添加对应余额
            # 如果是 USDT 则加 USDT，如果是平台币则加平台币
            # chain_id: 0 -> 平台币, 1 -> USDT
            chain_id = 1 if recharge.token_symbol == "USDT" else 0
            
            await balance_service.add_user_balance(
                user_id=recharge.user_id,
                chain_id=chain_id,
                token_symbol=recharge.token_symbol,
                trade_item=Constants.TRADE_ITEM["DEPOSIT"],
                title="Recharge",
                amount=recharge.value,
                source_id=recharge.id,
                session=db,
            )
        else:
            recharge.status = 2
        db.add(recharge)
        return True

    async def update_power_level(
        self,
        db: AsyncSession,
        user_id: int
    ) -> None:
        """
        更新用户算力等级
        
        参数:
            db: 数据库会话
            user_id: 用户ID
        """
        # 查询用户算力钱包
        result = await db.execute(
            select(UserPowerWallet).where(UserPowerWallet.user_id == user_id)
        )
        wallet = result.scalar_one_or_none()

        if not wallet:
            return

        old_level = wallet.level

        # 1. 个人算力
        personal_power = wallet.value

        # 2. 团队算力 (整个下级团队用户的算力求和)
        # 查询所有下级ID
        team_power_query = select(func.sum(UserPowerWallet.value)).join(
            TeamPath, UserPowerWallet.user_id == TeamPath.user_id
        ).where(
            TeamPath.all_parent_id.like(f"%/{user_id}/%")
        )

        team_power_result = await db.execute(team_power_query)
        team_power = team_power_result.scalar() or Decimal("0")

        # 3. 获取所有等级参数
        params_result = await db.execute(
            select(PowerLevelParams).order_by(PowerLevelParams.level)
        )
        params = params_result.scalars().all()

        # 重置等级为0，重新计算
        wallet.level = 0

        for param in params:
            # 检查条件1：个人算力
            if personal_power < Decimal(param.requisite_one):
                continue

            # 检查条件3：团队算力
            if team_power < Decimal(param.requisite_three):
                continue

            # 检查条件2
            req_two_val = int(Decimal(param.requisite_two))

            if param.level == 1:
                # 升级等级为1时，用户直推有效人数
                count_query = select(func.count(User.id)).join(
                    UserPowerWallet, User.id == UserPowerWallet.user_id
                ).where(
                    User.referrer_id == user_id,
                    UserPowerWallet.effective_status == 1
                )
                count_result = await db.execute(count_query)
                count = count_result.scalar()

                if count < req_two_val:
                    continue
            else:
                # 升级等级大于1时
                target_sub_level = param.level - 1

                # 查找满足条件的直推分支数量
                # 查找所有满足等级要求的下级（包括直推和间推）
                qualified_query = select(TeamPath.all_parent_id, TeamPath.user_id).join(
                    UserPowerWallet, TeamPath.user_id == UserPowerWallet.user_id
                ).where(
                    TeamPath.all_parent_id.like(f"%/{user_id}/%"),
                    UserPowerWallet.level >= target_sub_level
                )

                qualified_result = await db.execute(qualified_query)
                qualified_rows = qualified_result.all()

                qualified_branches = set()
                user_id_str = str(user_id)

                for row in qualified_rows:
                    path_str = row.all_parent_id
                    # path_str 格式如 /1/5/10/20/30/
                    if not path_str:
                        continue
                    segments = path_str.strip("/").split("/")

                    try:
                        idx = segments.index(user_id_str)
                        # all_parent_id 格式为 /{直接父}/{祖父}/.../{根}/（底部优先）
                        # idx == 0 说明 user_id 就是 row.user_id 的直接父
                        if idx == 0:
                            qualified_branches.add(row.user_id)
                        else:
                            # user_id 左边的元素才是 user_id 的直推子
                            direct_child_id_str = segments[idx - 1]
                            qualified_branches.add(int(direct_child_id_str))
                    except ValueError:
                        continue

                if len(qualified_branches) < req_two_val:
                    continue

            # 满足所有条件，升级
            wallet.level = param.level

        # 如果手动降级保护
        if wallet.level_type == 1 and wallet.level < old_level:
            wallet.level = old_level

        db.add(wallet)
        await db.flush()

    async def update_power_level_recursive(
        self,
        db: AsyncSession,
        user_id: int
    ) -> None:
        """
        递归更新团队成员算力等级
        
        参数:
            db: 数据库会话
            user_id: 用户ID
        """
        # 查询团队路径
        result = await db.execute(
            select(TeamPath).where(TeamPath.user_id == user_id)
        )
        team_path = result.scalar_one_or_none()

        if team_path is not None:
            # 提取所有上级ID字符串（去除首尾的'/'）
            all_parent_id_str = team_path.all_parent_id[1:-1]
            if all_parent_id_str:
                all_parent_id = all_parent_id_str.split("/")

                for parent_id_str in all_parent_id:
                    parent_id = int(parent_id_str)
                    await self.update_power_level(db, parent_id)

    async def handle_purchase_fund(self, db: AsyncSession, investment_id: int) -> bool:
        investment_result = await db.execute(
            select(UserInvestment).where(UserInvestment.id == investment_id)
        )
        investment = investment_result.scalar_one_or_none()
        if not investment:
            return True

        check_status = False
        if investment.source_type == 0:
            check_status = await self.check_transaction_status(investment.hash)
            if check_status is None:
                return False
        else:
            check_status = True

        if check_status:

            power_discount_ratio = await DataDictionaryService().get_data_dictionary_value(
                session=db,
                name="POWER_DISCOUNT_RATIO",
                default=Decimal("0.8"),
            )

            value = investment.amount * power_discount_ratio
            
            if investment.source_type == 0:
                insurance_ratio = Decimal("1") - power_discount_ratio
                if insurance_ratio > 0:
                    insurance_amount = (investment.amount * insurance_ratio).quantize(
                        Decimal("0.000000000000000001"),
                        rounding=ROUND_DOWN,
                    )
                    if insurance_amount > 0:
                        insurance_service = InsuranceWalletService()
                        await insurance_service.add_locked_balance(
                            user_id=investment.user_id,
                            amount=insurance_amount,
                            title="Fund Purchase Insurance Lock",
                            trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
                            source_id=investment.id,
                            session=db,
                        )

            params_result = await db.execute(
                select(PowerParams).where(
                    PowerParams.start_amount <= value,
                    PowerParams.end_amount > value,
                    PowerParams.delete_status == 0,
                )
            )
            power_param = params_result.scalar_one_or_none()
            ratio = power_param.ratio if power_param else Decimal("1")
            power_value = (value * ratio) if ratio is not None else value
            investment.power_ratio = ratio
            investment.power_value = power_value
            investment.status = 1
            wallet_result = await db.execute(
                select(UserPowerWallet).where(UserPowerWallet.user_id == investment.user_id)
            )
            wallet = wallet_result.scalar_one_or_none()
            before_balance = Decimal("0")
            if wallet is None:
                wallet = UserPowerWallet(
                    user_id=investment.user_id,
                    value=power_value,
                    level=0,
                    effective_status=1,
                )
                db.add(wallet)
                await db.flush()
                after_balance = power_value
            else:
                before_balance = wallet.value or Decimal("0")
                wallet.value = before_balance + power_value
                wallet.effective_status = 1
                db.add(wallet)
                after_balance = wallet.value
            log = UserPowerWalletLog(
                user_id=investment.user_id,
                trade_type=Constants.TRADE_TYPE["INCOME"],
                trade_item=Constants.TRADE_ITEM["JOIN_FINANCING"],
                value=power_value,
                before_balance=before_balance,
                after_balance=after_balance,
                title="Fund Purchase Power",
                note=None,
                source_id=investment.id,
            )
            db.add(log)

            # 增加促销奖励活动
            try:
                # 读取促销奖励比例（默认为 0 表示不发放）
                invite_ratio = await DataDictionaryService().get_data_dictionary_value(
                    session=db,
                    name="INVESTMENT_INVITE_REWARD_RATIO",
                    default=Decimal("0"),
                )
                if invite_ratio is not None and invite_ratio > Decimal("0"):
                    # 查找直接推荐人
                    result_ref = await db.execute(
                        select(User.referrer_id).where(User.id == investment.user_id)
                    )
                    inviter_id = result_ref.scalar_one_or_none()
                    if inviter_id:
                        # 奖励数量 = usdt_quantity * 比例
                        base_usdt = investment.usdt_quantity or Decimal("0")
                        reward_amount = (base_usdt * invite_ratio).quantize(
                            Decimal("0.000000000000000001"),
                            rounding=ROUND_DOWN,
                        )
                        if reward_amount > Decimal("0"):
                            balance_service = BalanceService()
                            await balance_service.add_user_balance(
                                user_id=inviter_id,
                                chain_id=1,  # USDT 在链上资产，默认使用 1
                                token_symbol="USDT",
                                trade_item=Constants.TRADE_ITEM["INVITE_REWARD"],
                                title="Referral Bonus",
                                amount=reward_amount,
                                source_id=investment.id,
                                session=db,
                            )
            except Exception as e:
                print(
                    "Investment invite reward failed, "
                    f"investment_id={investment.id} user_id={investment.user_id}: {e}"
                )
                traceback.print_exc()

            await self.update_power_level(db, investment.user_id)
            await self.update_power_level_recursive(db, investment.user_id)

        else:
            investment.status = 2
        db.add(investment)
        return True

    async def compute_team_reward(
        self,
        db: AsyncSession,
        user_id: int,
        base_amount: Decimal,
        source_id: int
    ) -> None:
        """
        计算团队级差奖励
        
        参数:
            db: 数据库会话
            user_id: 用户ID
            base_amount: 基础金额
            source_id: 源ID
        """
        # 向上查询第一个满足团队等级的会员
        team_level_member = await self.find_team_user_by_team_level(db, user_id, 1)
        if team_level_member is not None:
            await self.compute_level_reward(
                db, team_level_member, None, base_amount, source_id
            )

    async def find_power_team_user_by_level(
        self,
        db: AsyncSession,
        user_id: int,
        level: int,
    ) -> Optional[UserPowerWallet]:
        result = await db.execute(
            select(TeamPath).where(TeamPath.user_id == user_id)
        )
        team_path = result.scalar_one_or_none()

        if team_path:
            all_parent_id_str = team_path.all_parent_id[1:-1]
            if not all_parent_id_str:
                return None
            all_parent_id = all_parent_id_str.split("/")

            for parent_id_str in all_parent_id:
                parent_id = int(parent_id_str)

                wallet_result = await db.execute(
                    select(UserPowerWallet).where(
                        UserPowerWallet.user_id == parent_id,
                        UserPowerWallet.effective_status == 1,
                    )
                )
                wallet = wallet_result.scalar_one_or_none()
                if wallet and wallet.level >= level:
                    return wallet

        return None

    async def compute_power_level_reward(
        self,
        db: AsyncSession,
        team_wallet: UserPowerWallet,
        range_reward: Optional[Decimal],
        base_amount: Decimal,
        source_id: int,
    ) -> Decimal:
        if base_amount <= Decimal("0"):
            return Decimal("0")

        percent = Decimal("0.01")

        level_result = await db.execute(
            select(PowerLevelParams).where(
                PowerLevelParams.level == team_wallet.level
            )
        )
        level_param = level_result.scalar_one_or_none()
        if not level_param:
            return Decimal("0")

        team_reward = Decimal("0")

        if team_wallet.effective_status == 1:

            if range_reward is not None:
                temp_big = level_param.reward_ratio - range_reward
                team_reward = temp_big * percent * base_amount
            else:
                team_reward = level_param.reward_ratio * percent * base_amount

            if team_reward <= Decimal("0"):
                return Decimal("0")

            relation_result = await db.execute(
                select(TeamRelation).where(
                    TeamRelation.user_id == team_wallet.user_id,
                    TeamRelation.subordinate_id == source_id,
                )
            )
            team_relation = relation_result.scalar_one_or_none()

            if team_relation:
                title = f"Power Team Level {team_relation.level} Reward"
            else:
                title = "Power Team Reward"

            balance_service = BalanceService()
            await balance_service.add_user_balance(
                user_id=team_wallet.user_id,
                chain_id=0,
                token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                trade_item=Constants.TRADE_ITEM["TEAM_REWARD"],
                title=title,
                amount=team_reward,
                source_id=source_id,
                session=db,
            )

            taker_price = await DataDictionaryService().get_data_dictionary_value(
                session=db,
                name="TAKER_CURRENT_PRICE",
                default=Decimal("0"),
            )
            if taker_price is not None and taker_price > 0:
                income_usdt = (team_reward * taker_price).quantize(
                    Decimal("0.000000000000000001"),
                    rounding=ROUND_DOWN,
                )

                team_wallet.total_income = (
                    (team_wallet.total_income or Decimal("0")) + income_usdt
                ).quantize(Decimal("0.000000000000000001"), rounding=ROUND_DOWN)

                deposit_result = await db.execute(
                    select(func.coalesce(func.sum(UserInvestment.amount), 0)).where(
                        UserInvestment.user_id == team_wallet.user_id,
                        UserInvestment.status == 1,
                    )
                )
                total_deposit = deposit_result.scalar() or Decimal("0")

                if total_deposit * Decimal("3") <= (team_wallet.total_income or Decimal("0")):
                    team_wallet.effective_status = 0

        if level_param.level != Constants.MAX_TEAM_LEVEL:
            higher_wallet = await self.find_power_team_user_by_level(
                db,
                team_wallet.user_id,
                level_param.level + 1,
            )
            if higher_wallet:
                await self.compute_power_level_reward(
                    db,
                    higher_wallet,
                    level_param.reward_ratio,
                    base_amount,
                    source_id,
                )

        return team_reward

    async def compute_power_team_reward(
        self,
        db: AsyncSession,
        user_id: int,
        base_amount: Decimal,
        source_id: int,
    ) -> None:
        first_wallet = await self.find_power_team_user_by_level(
            db,
            user_id,
            1,
        )
        if first_wallet is not None:
            level_reward = await self.compute_power_level_reward(
                db,
                first_wallet,
                None,
                base_amount,
                source_id,
            )
            await self.compute_power_same_level_bonus(
                db,
                user_id,
                level_reward,
                source_id,
            )

    async def compute_power_same_level_bonus(
        self,
        db: AsyncSession,
        user_id: int,
        base_amount: Decimal,
        source_id: int,
    ) -> None:
        if base_amount <= Decimal("0"):
            return

        result = await db.execute(
            select(TeamPath).where(TeamPath.user_id == user_id)
        )
        team_path = result.scalar_one_or_none()
        if not team_path or not team_path.all_parent_id:
            return

        all_parent_id_str = team_path.all_parent_id[1:-1]
        if not all_parent_id_str:
            return

        parent_ids = [int(x) for x in all_parent_id_str.split("/") if x]
        if not parent_ids:
            return

        percentages = [
            Decimal("0.07"),
            Decimal("0.05"),
            Decimal("0.03"),
        ]

        balance_service = BalanceService()

        first_wallet = None
        first_index = None

        total_parents = len(parent_ids)
        for offset, parent_id in enumerate(reversed(parent_ids)):
            idx = total_parents - 1 - offset
            wallet_result = await db.execute(
                select(UserPowerWallet).where(
                    UserPowerWallet.user_id == parent_id,
                    UserPowerWallet.effective_status == 1,
                )
            )
            wallet = wallet_result.scalar_one_or_none()
            if wallet and wallet.level >= 4:
                first_wallet = wallet
                first_index = idx
                break

        if not first_wallet or first_index is None:
            return

        target_level = first_wallet.level
        if target_level < 4:
            return

        count = 0

        reward_amount = (base_amount * percentages[count]).quantize(
            Decimal("0.000000000000000001"),
            rounding=ROUND_DOWN,
        )
        if reward_amount > 0:
            await balance_service.add_user_balance(
                user_id=first_wallet.user_id,
                chain_id=0,
                token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                trade_item=Constants.TRADE_ITEM["FLAT_REWARD"],
                title=f"Power Same Level Bonus Gen {count + 1}",
                amount=reward_amount,
                source_id=source_id,
                session=db,
            )
            count += 1

        if count >= len(percentages):
            return

        higher_parents = parent_ids[:first_index]

        for parent_id in reversed(higher_parents):
            if count >= len(percentages):
                break

            wallet_result = await db.execute(
                select(UserPowerWallet).where(
                    UserPowerWallet.user_id == parent_id,
                    UserPowerWallet.effective_status == 1,
                )
            )
            wallet = wallet_result.scalar_one_or_none()
            if not wallet:
                continue

            if wallet.level > target_level:
                break

            if wallet.level < target_level:
                continue

            reward_amount = (base_amount * percentages[count]).quantize(
                Decimal("0.000000000000000001"),
                rounding=ROUND_DOWN,
            )
            if reward_amount <= 0:
                continue

            await balance_service.add_user_balance(
                user_id=wallet.user_id,
                chain_id=0,
                token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
                trade_item=Constants.TRADE_ITEM["FLAT_REWARD"],
                title=f"Power Same Level Bonus Gen {count + 1}",
                amount=reward_amount,
                source_id=source_id,
                session=db,
            )
            count += 1

    async def update_user_statistics(
        self,
        db: AsyncSession,
        user_id: int,
        value: Decimal
    ) -> None:
        """
        更新用户统计数据
        
        参数:
            db: 数据库会话
            user_id: 用户ID
            value: 金额值
        """
        # 查询用户统计信息
        result = await db.execute(
            select(UserStatistics).where(UserStatistics.user_id == user_id)
        )
        statistics = result.scalar_one_or_none()

        if statistics:
            # 更新个人业绩，保留6位小数，使用向下取整
            current_personal = Decimal(statistics.personal_value)
            new_personal = (current_personal + value).quantize(Decimal('0.000000'), rounding=ROUND_DOWN)
            statistics.personal_value = str(new_personal)

            # 根据累计流水释放冻结余额
            await self._release_frozen_by_flow(db, user_id, new_personal)

        # 查询团队路径
        result = await db.execute(
            select(TeamPath).where(TeamPath.user_id == user_id)
        )
        team_path = result.scalar_one_or_none()

        if team_path:
            # 解析所有上级ID（去除首尾的'/'）
            all_parent_id_str = team_path.all_parent_id[1:-1]
            if all_parent_id_str:
                all_parent_id = all_parent_id_str.split("/")

                for parent_id_str in all_parent_id:
                    parent_id = int(parent_id_str)

                    # 查询上级用户统计信息
                    result = await db.execute(
                        select(UserStatistics).where(UserStatistics.user_id == parent_id)
                    )
                    parent_statistics = result.scalar_one_or_none()

                    if parent_statistics:
                        # 更新团队业绩，保留6位小数，使用向下取整
                        current_team = Decimal(parent_statistics.team_value)
                        new_team = (current_team + value).quantize(Decimal('0.000000'), rounding=ROUND_DOWN)
                        parent_statistics.team_value = str(new_team)

    async def _release_frozen_by_flow(
        self,
        db: AsyncSession,
        user_id: int,
        personal_value: Decimal,
    ) -> None:
        """
        按累计流水 / 3 计算解冻上限，扣减 release_frozen_balance
        """
        if personal_value <= 0:
            return

        # 查询历史已解冻累计
        result = await db.execute(
            select(func.coalesce(func.sum(UserBalanceLog.value), Decimal("0"))).where(
                UserBalanceLog.user_id == user_id,
                UserBalanceLog.trade_item == Constants.TRADE_ITEM["FLOW_UNFREEZE"],
            )
        )
        already_released = result.scalar() or Decimal("0")

        # 剩余可用流水 = 总流水 - 已释放对应消耗的流水（已释放 × 3）
        remaining_flow = personal_value - already_released * Decimal("3")
        if remaining_flow <= 0:
            return

        can_release = (remaining_flow / Decimal("3")).quantize(
            Decimal("0.000000000000000001"), rounding=ROUND_DOWN
        )
        if can_release <= 0:
            return

        balance_service = BalanceService()
        balance = await balance_service.get_or_create_balance(
            user_id=user_id,
            chain_id=0,
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            token_address=None,
            session=db,
            for_update=True,
        )

        release_frozen = balance.release_frozen_balance or Decimal("0")
        if release_frozen <= 0:
            return

        actual_release = min(can_release, release_frozen).quantize(
            Decimal("0.000000000000000001"), rounding=ROUND_DOWN
        )
        if actual_release <= 0:
            return

        before_balance = balance.balance
        balance.release_frozen_balance -= actual_release
        balance.balance += actual_release

        log = UserBalanceLog(
            user_id=user_id,
            chain_id=0,
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            trade_type=Constants.TRADE_TYPE["INCOME"],
            trade_item=Constants.TRADE_ITEM["FLOW_UNFREEZE"],
            value=actual_release,
            before_balance=before_balance,
            after_balance=balance.balance,
            title="Flow Unfreeze",
            note="",
            source_id=user_id,
        )
        db.add(log)

    async def update_team_level(
        self,
        db: AsyncSession,
        user: User
    ) -> None:
        """
        更新用户团队等级
        
        参数:
            db: 数据库会话
            user: 用户对象
        """

        old_level = user.user_level
        # 将用户等级初始设置为0
        user.user_level = 0

        # 查询用户统计信息
        result = await db.execute(
            select(UserStatistics).where(UserStatistics.user_id == user.id)
        )
        statistics = result.scalar_one_or_none()

        if statistics:
            # 获取个人业绩和团队业绩
            personal_value = Decimal(statistics.personal_value)
            team_value = Decimal(statistics.team_value)

            # 查询所有团队等级参数
            result = await db.execute(select(TeamLevelParam).order_by(TeamLevelParam.level))
            params = result.scalars().all()

            for param in params:
                # 解析条件值（格式："条件1,条件2"）
                conditions = param.requisite.split(",")
                one_condition = Decimal(conditions[0])
                two_condition = Decimal(conditions[1])

                # 检查是否满足条件
                if personal_value.compare(one_condition) >= 0 and team_value.compare(two_condition) >= 0:
                    user.user_level = param.level

            if (user.user_level_type == 1 and user.user_level < old_level):
                user.user_level = old_level

            await db.flush()

    async def update_team_level_recursive(
        self,
        db: AsyncSession,
        user_id: int
    ) -> None:
        """
        递归更新团队成员等级
        
        参数:
            db: 数据库会话
            user_id: 用户ID
        """
        # 查询团队路径
        result = await db.execute(
            select(TeamPath).where(TeamPath.user_id == user_id)
        )
        team_path = result.scalar_one_or_none()

        if team_path is not None:
            # 提取所有上级ID字符串（去除首尾的'/'）
            all_parent_id_str = team_path.all_parent_id[1:-1]
            if not all_parent_id_str:
                return
            all_parent_id = all_parent_id_str.split("/")

            for parent_id_str in all_parent_id:
                parent_id = int(parent_id_str)

                # 查询成员信息
                result = await db.execute(
                    select(User).where(User.id == parent_id)
                )
                user = result.scalar_one_or_none()

                if user:
                    # 调用update_team_level方法更新等级
                    await self.update_team_level(db, user)

    async def handle_order(
        self,
        db: AsyncSession,
        order_id: int
    ) -> None:
        """
        处理订单奖励
        
        参数:
            db: 数据库会话
            order_id: 订单ID
        """

        # 查询用户持仓表
        result = await db.execute(
            select(Position).where(Position.id == order_id)
        )
        position = result.scalar_one_or_none()

        if position is not None:
            # 更新团队统计信息
            await self.update_user_statistics(db, position.user_id, position.amount)

            # 先查询完整的用户对象，避免延迟加载错误
            result = await db.execute(
                select(User).where(User.id == position.user_id)
            )
            user = result.scalar_one_or_none()

            if user:
                # 更新用户等级
                await self.update_team_level(db, user)

                # 递归更新团队成员等级
                await self.update_team_level_recursive(db, position.user_id)

                # 计算团队极差奖励
                await self.compute_team_reward(db, position.user_id, position.amount, order_id)

    async def check_transaction_status(self, tx_hash: str) -> Optional[bool]:
        """
        检查交易状态
        
        参数:
            tx_hash: 交易哈希
            
        返回:
            True: 成功
            False: 失败
            None: 未确认或请求失败
        """
        bsc_node_url = getattr(settings, "BSC_NODE_URL", "")
        if not bsc_node_url:
            return None

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                payload = {
                    "jsonrpc": "2.0",
                    "method": "eth_getTransactionReceipt",
                    "params": [tx_hash],
                    "id": 1
                }
                response = await client.post(bsc_node_url, json=payload)
                if response.status_code != 200:
                    return None

                json_data = response.json()
                result = json_data.get("result")
                if not result:
                    return None

                status = result.get("status")
                # status 为 0x1 表示成功，0x0 表示失败
                if status == "0x1":
                    return True
                elif status == "0x0":
                    return False
                return None
        except Exception as e:
            print(f"Check transaction status error: {e}")
            return None


    async def insertUserInvestment(self, user_id: int, taker_quantity: Decimal, db: AsyncSession) -> None:

        if taker_quantity <= 0:
            return None

        compensate_ratio = await DataDictionaryService().get_data_dictionary_value(
            session=db,
            name="INSURANCE_COMPENSATE_RATIO",
            default=Decimal("0.9"),
        )

        taker_quantity = (taker_quantity * compensate_ratio).quantize(
            Decimal("0.000000000000000001"),
            rounding=ROUND_DOWN,
        )

        investment_ratio = await DataDictionaryService().get_data_dictionary_value(
            session=db,
            name="INSURANCE_COMPENSATE_INVESTMENT_RATIO",
            default=Decimal("0.2"),
        )

        taker_price = await DataDictionaryService().get_data_dictionary_value(
            session=db,
            name="TAKER_CURRENT_PRICE",
            default=Decimal("0"),
        )

        investment_quantity = (taker_quantity * investment_ratio).quantize(
            Decimal("0.000000000000000001"),
            rounding=ROUND_DOWN,
        )

        amount = (investment_quantity * taker_price).quantize(
            Decimal("0.000000000000000001"),
            rounding=ROUND_DOWN,
        )

        # 增加用户剩余加速额度
        wallet_result = await db.execute(
            select(UserPowerWallet).where(UserPowerWallet.user_id == user_id)
        )
        wallet = wallet_result.scalar_one_or_none()

        remaining_quota = taker_quantity - investment_quantity
        
        if wallet:
            wallet.acceleration_quota = (wallet.acceleration_quota or Decimal("0")) + remaining_quota
            db.add(wallet)
        else:
            wallet = UserPowerWallet(
                user_id=user_id,
                value=Decimal("0"),
                level=0,
                level_type=0,
                effective_status=0,
                total_income=Decimal("0"),
                acceleration_quota=remaining_quota,
            )
            db.add(wallet)

        # 写入用户加加速配额日志
        quota_log = UserAccelerationQuotaLog(
            user_id=user_id,
            trade_type=Constants.TRADE_TYPE["INCOME"],  # 收入
            trade_item=Constants.TRADE_ITEM["INSURANCE_COMPENSATION"],  # 保险赔付
            value=remaining_quota,
            before_balance=(wallet.acceleration_quota - remaining_quota),
            after_balance=wallet.acceleration_quota,
            title="Insurance Compensation",
            note=f"Insurance Compensation Add Acceleration Quota: {remaining_quota}",
            source_id=wallet.id  # 关联到算力钱包ID
        )
        db.add(quota_log)

        investment = UserInvestment(
            user_id=user_id,
            amount=amount,
            usdt_quantity=amount,
            token_quantity=investment_quantity,
            power_ratio=Decimal("0"),
            power_value=Decimal("0"),
            source_type=1, # 1->保险赔付
            hash=None,
            status=1,
        )
        db.add(investment)
        await db.flush()

        handle_queue = DistributionHandleQueue(
            source_id=investment.id,
            type=Constants.HANDLE_TYPE["PURCHASE_FUND"],
            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
        )
        db.add(handle_queue)
        await db.flush()


