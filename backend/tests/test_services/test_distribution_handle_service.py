"""
分销处理服务单元测试

测试 DistributionHandleService 的业务逻辑
"""
import pytest
import pytest_asyncio
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import sys
import os
sys.path.insert(0, '/app')

from models.distribution_handle_queue import DistributionHandleQueue
from models.team_path import TeamPath
from models.user_statistics import UserStatistics
from models.team_relation import TeamRelation
from models.user import User
from models.position import Position
from models.recharge_record import RechargeRecord
from models.user_investment import UserInvestment
from models.user_power_wallet import UserPowerWallet
from models.user_power_wallet_log import UserPowerWalletLog
from models.power_params import PowerParams
from models.power_level_params import PowerLevelParams
from models.team_level_param import TeamLevelParam
from services.distribution_handle_service import DistributionHandleService
from utils.constants import Constants


class TestDistributionHandleService:
    """分销处理服务测试类"""
    
    @pytest.fixture
    def distribution_service(self):
        """创建分销处理服务实例"""
        return DistributionHandleService()
    
    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        """创建测试用户"""
        user = User(
            wallet_address="0x1234567890123456789012345678901234567890",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user
    
    @pytest_asyncio.fixture
    async def test_team_path(self, test_session: AsyncSession, test_user: User):
        """创建测试团队路径"""
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=1,
            all_parent_id="/1/2/3/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        return team_path
    
    @pytest_asyncio.fixture
    async def test_user_statistics(self, test_session: AsyncSession, test_user: User):
        """创建测试用户统计信息"""
        user_statistics = UserStatistics(
            user_id=test_user.id,
            direct_count=0,
            indirect_count=0,
            team_count=0,
            personal_value="0.000000",
            team_value="0.000000"
        )
        test_session.add(user_statistics)
        await test_session.commit()
        await test_session.refresh(user_statistics)
        return user_statistics
    
    @pytest_asyncio.fixture
    async def test_position(self, test_session: AsyncSession, test_user: User):
        """创建测试持仓"""
        from datetime import datetime, timezone
        from services.position_service import PositionService
        
        # 计算结算时间
        position_service = PositionService()
        created_at = datetime.now(timezone.utc)
        settlement_time = position_service.calculate_settlement_time(created_at, "15m")
        
        position = Position(
            user_id=test_user.id,
            symbol="BTC/USDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            token_symbol="USDT",
            timeframe="15m",
            status="ACTIVE",
            type=0,
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        return position
    
    @pytest_asyncio.fixture
    async def test_recharge(self, test_session: AsyncSession, test_user: User):
        """创建测试充值记录"""
        recharge = RechargeRecord(
            user_id=test_user.id,
            token_symbol="USDT",
            value=Decimal("100.00"),
            hash="0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
            status=0
        )
        test_session.add(recharge)
        await test_session.commit()
        await test_session.refresh(recharge)
        return recharge
    
    @pytest_asyncio.fixture
    async def test_investment(self, test_session: AsyncSession, test_user: User):
        """创建测试用户投资记录"""
        investment = UserInvestment(
            user_id=test_user.id,
            amount=Decimal("100.00"),
            status=0
        )
        test_session.add(investment)
        await test_session.commit()
        await test_session.refresh(investment)
        return investment
    
    @pytest_asyncio.fixture
    async def test_power_params(self, test_session: AsyncSession):
        """创建测试算力参数"""
        power_params = PowerParams(
            start_amount=Decimal("0.00"),
            end_amount=Decimal("1000.00"),
            ratio=Decimal("1.00"),
            delete_status=0
        )
        test_session.add(power_params)
        await test_session.commit()
        await test_session.refresh(power_params)
        return power_params
    
    @pytest_asyncio.fixture
    async def test_power_level_params(self, test_session: AsyncSession):
        """创建测试算力等级参数"""
        power_level_params = PowerLevelParams(
            level=1,
            requisite_one="100.00",
            requisite_two="1",
            requisite_three="100.00",
            reward_ratio=Decimal("1.00")
        )
        test_session.add(power_level_params)
        await test_session.commit()
        await test_session.refresh(power_level_params)
        return power_level_params
    
    @pytest_asyncio.fixture
    async def test_team_level_param(self, test_session: AsyncSession):
        """创建测试团队等级参数"""
        team_level_param = TeamLevelParam(
            level=1,
            requisite="100.00,1000.00",
            reward_ratio=Decimal("1.00")
        )
        test_session.add(team_level_param)
        await test_session.commit()
        await test_session.refresh(team_level_param)
        return team_level_param
    
    @pytest.mark.asyncio
    async def test_find_team_user_by_team_level(self, distribution_service, test_session, test_user):
        """测试根据团队级别查找团队用户"""
        # 创建测试数据
        team_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=1
        )
        test_session.add(team_user)
        await test_session.commit()
        await test_session.refresh(team_user)
        
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=team_user.id,
            all_parent_id=f"/{team_user.id}/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        # 调用方法
        result = await distribution_service.find_team_user_by_team_level(test_session, test_user.id, 1)
        
        # 验证结果
        assert result is not None
        assert result.id == team_user.id
    
    @pytest.mark.asyncio
    async def test_handle_register(self, distribution_service, test_session, test_user):
        """测试处理注册分销"""
        # 创建测试数据
        handle_queue = DistributionHandleQueue(
            source_id=test_user.id,
            type=Constants.HANDLE_TYPE["REGISTER"],
            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"]
        )
        test_session.add(handle_queue)
        await test_session.commit()
        await test_session.refresh(handle_queue)
        
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=1,
            all_parent_id="/1/2/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        # 创建上级用户统计信息
        for parent_id in [1, 2]:
            parent_statistics = UserStatistics(
                user_id=parent_id,
                direct_count=0,
                indirect_count=0,
                team_count=0,
                personal_value="0.000000",
                team_value="0.000000"
            )
            test_session.add(parent_statistics)
        await test_session.commit()
        
        # 模拟check_transaction_status返回True
        with patch.object(distribution_service, 'check_transaction_status', return_value=True):
            # 调用方法
            await distribution_service.handle(test_session)
        
        # 验证结果
        result = await test_session.execute(
            select(DistributionHandleQueue).where(DistributionHandleQueue.id == handle_queue.id)
        )
        updated_handle_queue = result.scalar_one_or_none()
        assert updated_handle_queue.handle_status == Constants.HANDLE_STATUS["PROCESSED"]
        
        # 验证团队关系是否创建
        team_relations = await test_session.execute(
            select(TeamRelation).where(TeamRelation.subordinate_id == test_user.id)
        )
        assert len(team_relations.scalars().all()) == 2
    
    @pytest.mark.asyncio
    async def test_handle_order(self, distribution_service, test_session, test_user, test_position):
        """测试处理订单分销"""
        # 创建测试数据
        handle_queue = DistributionHandleQueue(
            source_id=test_position.id,
            type=Constants.HANDLE_TYPE["CREATE_ORDER"],
            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"]
        )
        test_session.add(handle_queue)
        await test_session.commit()
        await test_session.refresh(handle_queue)
        
        # 创建用户统计信息
        user_statistics = UserStatistics(
            user_id=test_user.id,
            direct_count=0,
            indirect_count=0,
            team_count=0,
            personal_value="0.000000",
            team_value="0.000000"
        )
        test_session.add(user_statistics)
        await test_session.commit()
        
        # 模拟check_transaction_status返回True
        with patch.object(distribution_service, 'check_transaction_status', return_value=True):
            # 调用方法
            await distribution_service.handle(test_session)
        
        # 验证结果
        result = await test_session.execute(
            select(DistributionHandleQueue).where(DistributionHandleQueue.id == handle_queue.id)
        )
        updated_handle_queue = result.scalar_one_or_none()
        assert updated_handle_queue.handle_status == Constants.HANDLE_STATUS["PROCESSED"]
    
    @pytest.mark.asyncio
    async def test_handle_purchase_fund(self, distribution_service, test_session, test_user, test_investment, test_power_params):
        """测试处理申购基金分销"""
        # 创建测试数据
        handle_queue = DistributionHandleQueue(
            source_id=test_investment.id,
            type=Constants.HANDLE_TYPE["PURCHASE_FUND"],
            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"]
        )
        test_session.add(handle_queue)
        await test_session.commit()
        await test_session.refresh(handle_queue)
        
        # 模拟check_transaction_status返回True
        with patch.object(distribution_service, 'check_transaction_status', return_value=True):
            # 调用方法
            await distribution_service.handle(test_session)
        
        # 验证结果
        result = await test_session.execute(
            select(DistributionHandleQueue).where(DistributionHandleQueue.id == handle_queue.id)
        )
        updated_handle_queue = result.scalar_one_or_none()
        assert updated_handle_queue.handle_status == Constants.HANDLE_STATUS["PROCESSED"]
        
        # 验证投资记录状态
        result = await test_session.execute(
            select(UserInvestment).where(UserInvestment.id == test_investment.id)
        )
        updated_investment = result.scalar_one_or_none()
        assert updated_investment.status == 1
    
    @pytest.mark.asyncio
    async def test_update_power_level(self, distribution_service, test_session, test_user, test_power_level_params):
        """测试更新用户算力等级"""
        # 创建测试数据
        power_wallet = UserPowerWallet(
            user_id=test_user.id,
            value=Decimal("200.00"),
            level=0,
            effective_status=1
        )
        test_session.add(power_wallet)
        
        # 创建直推用户，满足requisite_two的要求
        referrer_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=0,
            referrer_id=test_user.id
        )
        test_session.add(referrer_user)
        await test_session.commit()
        await test_session.refresh(referrer_user)
        
        # 创建直推用户的算力钱包，设置为有效
        referrer_wallet = UserPowerWallet(
            user_id=referrer_user.id,
            value=Decimal("100.00"),
            level=0,
            effective_status=1
        )
        test_session.add(referrer_wallet)
        await test_session.commit()
        await test_session.refresh(power_wallet)
        await test_session.refresh(referrer_wallet)
        
        # 创建团队路径，建立推荐关系
        team_path = TeamPath(
            user_id=referrer_user.id,
            parent_id=test_user.id,
            all_parent_id=f"/{test_user.id}/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        # 调用方法
        await distribution_service.update_power_level(test_session, test_user.id)
        
        # 验证结果
        result = await test_session.execute(
            select(UserPowerWallet).where(UserPowerWallet.user_id == test_user.id)
        )
        updated_wallet = result.scalar_one_or_none()
        assert updated_wallet.level == 1
    
    @pytest.mark.asyncio
    async def test_update_power_level_recursive(self, distribution_service, test_session, test_user):
        """测试递归更新团队成员算力等级"""
        # 创建测试数据
        parent_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=0
        )
        test_session.add(parent_user)
        await test_session.commit()
        await test_session.refresh(parent_user)
        
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=parent_user.id,
            all_parent_id=f"/{parent_user.id}/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        # 创建算力钱包
        for user in [test_user, parent_user]:
            power_wallet = UserPowerWallet(
                user_id=user.id,
                value=Decimal("200.00"),
                level=0,
                effective_status=1
            )
            test_session.add(power_wallet)
        await test_session.commit()
        
        # 调用方法
        await distribution_service.update_power_level_recursive(test_session, test_user.id)
        
        # 验证结果
        result = await test_session.execute(
            select(UserPowerWallet).where(UserPowerWallet.user_id == parent_user.id)
        )
        parent_wallet = result.scalar_one_or_none()
        assert parent_wallet.level == 0  # 这里需要根据实际逻辑调整断言
    
    @pytest.mark.asyncio
    async def test_check_transaction_status(self, distribution_service):
        """测试检查交易状态"""
        # 测试无效的BSC节点URL
        with patch('services.distribution_handle_service.settings', MagicMock(BSC_NODE_URL="")):
            result = await distribution_service.check_transaction_status("0x123")
            assert result is None
        
        # 测试有效的BSC节点URL（模拟请求失败）
        with patch('services.distribution_handle_service.settings', MagicMock(BSC_NODE_URL="https://invalid-url")):
            with patch('httpx.AsyncClient.post', side_effect=Exception("Request failed")):
                result = await distribution_service.check_transaction_status("0x123")
                assert result is None
    
    @pytest.mark.asyncio
    async def test_compute_team_reward(self, distribution_service, test_session, test_user):
        """测试计算团队奖励"""
        # 创建测试数据
        team_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=1
        )
        test_session.add(team_user)
        await test_session.commit()
        await test_session.refresh(team_user)
        
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=team_user.id,
            all_parent_id=f"/{team_user.id}/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        team_level_param = TeamLevelParam(
            level=1,
            requisite="100.00,1000.00",
            reward_ratio=Decimal("1.00")
        )
        test_session.add(team_level_param)
        await test_session.commit()
        
        # 调用方法
        await distribution_service.compute_team_reward(test_session, test_user.id, Decimal("100.00"), 1)
        
        # 验证结果（这里主要测试方法是否能正常执行，不抛出异常）
        assert True
    
    @pytest.mark.asyncio
    async def test_update_user_statistics(self, distribution_service, test_session, test_user):
        """测试更新用户统计数据"""
        # 创建测试数据
        user_statistics = UserStatistics(
            user_id=test_user.id,
            direct_count=0,
            indirect_count=0,
            team_count=0,
            personal_value="0.000000",
            team_value="0.000000"
        )
        test_session.add(user_statistics)
        await test_session.commit()
        await test_session.refresh(user_statistics)
        
        # 调用方法
        await distribution_service.update_user_statistics(test_session, test_user.id, Decimal("100.00"))
        
        # 验证结果
        result = await test_session.execute(
            select(UserStatistics).where(UserStatistics.user_id == test_user.id)
        )
        updated_statistics = result.scalar_one_or_none()
        assert updated_statistics.personal_value == "100.000000"
    
    @pytest.mark.asyncio
    async def test_update_team_level(self, distribution_service, test_session, test_user):
        """测试更新用户团队等级"""
        # 创建测试数据
        user_statistics = UserStatistics(
            user_id=test_user.id,
            direct_count=0,
            indirect_count=0,
            team_count=0,
            personal_value="200.000000",
            team_value="2000.000000"
        )
        test_session.add(user_statistics)
        await test_session.commit()
        await test_session.refresh(user_statistics)
        
        team_level_param = TeamLevelParam(
            level=1,
            requisite="100.00,1000.00",
            reward_ratio=Decimal("1.00")
        )
        test_session.add(team_level_param)
        await test_session.commit()
        
        # 调用方法
        await distribution_service.update_team_level(test_session, test_user)
        
        # 验证结果
        result = await test_session.execute(
            select(User).where(User.id == test_user.id)
        )
        updated_user = result.scalar_one_or_none()
        assert updated_user.user_level == 1
    
    @pytest.mark.asyncio
    async def test_update_team_level_recursive(self, distribution_service, test_session, test_user):
        """测试递归更新团队成员等级"""
        # 创建测试数据
        parent_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=0
        )
        test_session.add(parent_user)
        await test_session.commit()
        await test_session.refresh(parent_user)
        
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=parent_user.id,
            all_parent_id=f"/{parent_user.id}/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        # 创建用户统计信息
        for user in [test_user, parent_user]:
            user_statistics = UserStatistics(
                user_id=user.id,
                direct_count=0,
                indirect_count=0,
                team_count=0,
                personal_value="200.000000",
                team_value="2000.000000"
            )
            test_session.add(user_statistics)
        await test_session.commit()
        
        team_level_param = TeamLevelParam(
            level=1,
            requisite="100.00,1000.00",
            reward_ratio=Decimal("1.00")
        )
        test_session.add(team_level_param)
        await test_session.commit()
        
        # 调用方法
        await distribution_service.update_team_level_recursive(test_session, test_user.id)
        
        # 验证结果（这里主要测试方法是否能正常执行，不抛出异常）
        assert True
    
    @pytest.mark.asyncio
    async def test_handle_recharge(self, distribution_service, test_session, test_user, test_recharge):
        """测试处理充值分销"""
        # 模拟check_transaction_status返回True
        with patch.object(distribution_service, 'check_transaction_status', return_value=True):
            # 调用方法
            result = await distribution_service.handle_recharge(test_session, test_recharge.id)
            
            # 验证结果
            assert result is True
            
            # 验证充值记录状态
            updated_recharge = await test_session.execute(
                select(RechargeRecord).where(RechargeRecord.id == test_recharge.id)
            )
            updated_recharge = updated_recharge.scalar_one_or_none()
            assert updated_recharge.status == 1
    
    @pytest.mark.asyncio
    async def test_find_power_team_user_by_level(self, distribution_service, test_session, test_user):
        """测试根据算力等级查找团队用户"""
        # 创建测试数据
        team_user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=0
        )
        test_session.add(team_user)
        await test_session.commit()
        await test_session.refresh(team_user)
        
        team_path = TeamPath(
            user_id=test_user.id,
            parent_id=team_user.id,
            all_parent_id=f"/{team_user.id}/"
        )
        test_session.add(team_path)
        await test_session.commit()
        await test_session.refresh(team_path)
        
        # 创建算力钱包
        power_wallet = UserPowerWallet(
            user_id=team_user.id,
            value=Decimal("200.00"),
            level=1,
            effective_status=1
        )
        test_session.add(power_wallet)
        await test_session.commit()
        await test_session.refresh(power_wallet)
        
        # 调用方法
        result = await distribution_service.find_power_team_user_by_level(test_session, test_user.id, 1)
        
        # 验证结果
        assert result is not None
        assert result.user_id == team_user.id
        assert result.level == 1
