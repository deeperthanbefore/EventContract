"""
BalanceService 服务层单元测试

测试余额服务的业务逻辑
"""
import pytest
import pytest_asyncio
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

import sys
sys.path.insert(0, '/app')

from models.user import User
from models.user_balance import UserBalance
from services.balance_service import BalanceService


class TestBalanceService:
    """BalanceService 测试类"""
    
    @pytest.fixture
    def balance_service(self):
        """创建余额服务实例"""
        return BalanceService()
    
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
    
    @pytest.mark.asyncio
    async def test_get_user_assets_empty(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取用户资产（无资产）
        
        验证需求: 1.1
        """
        assets = await balance_service.get_user_assets(test_user.id, test_session)
        
        assert isinstance(assets, list)
        assert len(assets) == 0
    
    @pytest.mark.asyncio
    async def test_get_user_assets_with_balances(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取用户资产（有资产）
        
        验证需求: 1.1, 3.1
        """
        # 创建多个余额记录
        balance1 = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        balance2 = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("5.5"),
            frozen_balance=Decimal("1.0")
        )
        balance3 = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address="0xdac17f958d2ee523a2206206994597c13d831ec7",
            balance=Decimal("2000.0"),
            frozen_balance=Decimal("500.0")
        )
        test_session.add_all([balance1, balance2, balance3])
        await test_session.commit()
        
        # 获取用户资产
        assets = await balance_service.get_user_assets(test_user.id, test_session)
        
        # 验证返回结果
        assert len(assets) == 3
        symbols = {asset.token_symbol for asset in assets}
        assert "TAKER" in symbols
        assert "ETH" in symbols
        assert "USDT" in symbols
        
        # 验证按余额降序排列
        assert assets[0].balance >= assets[1].balance >= assets[2].balance
    
    @pytest.mark.asyncio
    async def test_get_user_assets_excludes_zero_balance(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取用户资产（排除零余额）
        
        验证需求: 1.1
        """
        # 创建零余额和非零余额记录
        balance1 = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("0"),
            frozen_balance=Decimal("0")
        )
        balance2 = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("1.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add_all([balance1, balance2])
        await test_session.commit()
        
        # 获取用户资产
        assets = await balance_service.get_user_assets(test_user.id, test_session)
        
        # 验证只返回非零余额
        assert len(assets) == 1
        assert assets[0].token_symbol == "ETH"
    
    @pytest.mark.asyncio
    async def test_get_or_create_balance_existing(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取或创建余额（已存在）
        
        验证需求: 3.1
        """
        # 创建余额记录
        existing_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("10.0"),
            frozen_balance=Decimal("2.0")
        )
        test_session.add(existing_balance)
        await test_session.commit()
        existing_id = existing_balance.id
        
        # 获取余额
        balance = await balance_service.get_or_create_balance(
            test_user.id, 1, "ETH", "0x0", test_session
        )
        
        # 验证返回的是已存在的记录
        assert balance.id == existing_id
        assert balance.balance == Decimal("10.0")
        assert balance.frozen_balance == Decimal("2.0")
    
    @pytest.mark.asyncio
    async def test_get_or_create_balance_new(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试获取或创建余额（不存在，创建新记录）
        
        验证需求: 3.1
        """
        # 获取不存在的余额
        balance = await balance_service.get_or_create_balance(
            test_user.id, 0, "TAKER", None, test_session
        )
        
        # 验证创建了新记录
        assert balance.id is not None
        assert balance.user_id == test_user.id
        assert balance.chain_id == 0
        assert balance.token_symbol == "TAKER"
        assert balance.token_address is None
        assert balance.balance == Decimal("0")
        assert balance.frozen_balance == Decimal("0")
    
    @pytest.mark.asyncio
    async def test_update_balance_increase(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试更新余额（增加）
        
        验证需求: 3.2
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address="0xdac17f958d2ee523a2206206994597c13d831ec7",
            balance=Decimal("100.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 增加余额
        updated_balance = await balance_service.update_balance(
            test_user.id, 1, "USDT", "0xdac17f958d2ee523a2206206994597c13d831ec7",
            Decimal("50.0"), test_session
        )
        
        # 验证余额增加
        assert updated_balance.balance == Decimal("150.0")
    
    @pytest.mark.asyncio
    async def test_update_balance_decrease(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试更新余额（减少）
        
        验证需求: 3.2
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("10.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 减少余额
        updated_balance = await balance_service.update_balance(
            test_user.id, 1, "ETH", "0x0",
            Decimal("-3.0"), test_session
        )
        
        # 验证余额减少
        assert updated_balance.balance == Decimal("7.0")
    
    @pytest.mark.asyncio
    async def test_update_balance_insufficient(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试更新余额（余额不足）
        
        验证需求: 3.2, 3.4
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("5.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 尝试减少超过余额的金额
        with pytest.raises(ValueError, match="余额不足"):
            await balance_service.update_balance(
                test_user.id, 1, "ETH", "0x0",
                Decimal("-10.0"), test_session
            )
    
    @pytest.mark.asyncio
    async def test_update_balance_creates_if_not_exists(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试更新余额（不存在时自动创建）
        
        验证需求: 3.1, 3.2
        """
        # 更新不存在的余额
        updated_balance = await balance_service.update_balance(
            test_user.id, 0, "TAKER", None,
            Decimal("100.0"), test_session
        )
        
        # 验证创建了新记录并更新了余额
        assert updated_balance.id is not None
        assert updated_balance.balance == Decimal("100.0")
    
    @pytest.mark.asyncio
    async def test_freeze_balance_success(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试冻结余额（成功）
        
        验证需求: 3.3
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address="0xdac17f958d2ee523a2206206994597c13d831ec7",
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 冻结余额
        updated_balance = await balance_service.freeze_balance(
            test_user.id, 1, "USDT", "0xdac17f958d2ee523a2206206994597c13d831ec7",
            Decimal("300.0"), test_session
        )
        
        # 验证冻结成功
        assert updated_balance.frozen_balance == Decimal("300.0")
        assert updated_balance.balance == Decimal("1000.0")
    
    @pytest.mark.asyncio
    async def test_freeze_balance_insufficient(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试冻结余额（可用余额不足）
        
        验证需求: 3.3, 3.4
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("10.0"),
            frozen_balance=Decimal("8.0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 尝试冻结超过可用余额的金额
        with pytest.raises(ValueError, match="可用余额不足"):
            await balance_service.freeze_balance(
                test_user.id, 1, "ETH", "0x0",
                Decimal("5.0"), test_session
            )
    
    @pytest.mark.asyncio
    async def test_freeze_balance_negative_amount(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试冻结余额（负数金额）
        
        验证需求: 3.4
        """
        # 尝试冻结负数金额
        with pytest.raises(ValueError, match="冻结金额必须为正数"):
            await balance_service.freeze_balance(
                test_user.id, 1, "ETH", "0x0",
                Decimal("-10.0"), test_session
            )
    
    @pytest.mark.asyncio
    async def test_unfreeze_balance_success(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试解冻余额（成功）
        
        验证需求: 3.3
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address="0xdac17f958d2ee523a2206206994597c13d831ec7",
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("500.0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 解冻余额
        updated_balance = await balance_service.unfreeze_balance(
            test_user.id, 1, "USDT", "0xdac17f958d2ee523a2206206994597c13d831ec7",
            Decimal("200.0"), test_session
        )
        
        # 验证解冻成功
        assert updated_balance.frozen_balance == Decimal("300.0")
        assert updated_balance.balance == Decimal("1000.0")
    
    @pytest.mark.asyncio
    async def test_unfreeze_balance_insufficient_clamping(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试解冻余额（冻结余额不足时，校正为 0）
        
        验证需求: 冻结余额非负校正
        """
        # 创建初始余额
        initial_balance = UserBalance(
            user_id=test_user.id,
            chain_id=1,
            token_symbol="ETH",
            token_address="0x0",
            balance=Decimal("10.0"),
            frozen_balance=Decimal("3.0")
        )
        test_session.add(initial_balance)
        await test_session.commit()
        
        # 解冻超过冻结余额的金额
        updated_balance = await balance_service.unfreeze_balance(
            test_user.id, 1, "ETH", "0x0",
            Decimal("5.0"), test_session
        )
        
        # 验证冻结余额被校正为 0
        assert updated_balance.frozen_balance == Decimal("0")
        assert updated_balance.balance == Decimal("10.0")
    
    @pytest.mark.asyncio
    async def test_unfreeze_balance_negative_amount(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试解冻余额（负数金额）
        
        验证需求: 3.4
        """
        # 尝试解冻负数金额
        with pytest.raises(ValueError, match="解冻金额必须为正数"):
            await balance_service.unfreeze_balance(
                test_user.id, 1, "ETH", "0x0",
                Decimal("-10.0"), test_session
            )


class TestBalanceServiceIdentityMap:
    """测试 SQLAlchemy Identity Map 缓存刷新逻辑"""

    @pytest.fixture
    def balance_service(self):
        return BalanceService()

    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        user = User(
            wallet_address="0x9999999999999999999999999999999999999999",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user

    @pytest.mark.asyncio
    async def test_populate_existing_refreshes_cache(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试 populate_existing 能刷新 identity map 中的旧数据
        
        场景：
        1. Session A 读取了余额对象（存入 identity map）
        2. Session B 修改了数据库中的余额并提交
        3. Session A 再次使用 get_or_create_balance(for_update=True)
        4. 验证 Session A 获取到的是 Session B 修改后的最新值，而不是内存中的旧值
        """
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
        import os
        from sqlalchemy import update

        user_id = test_user.id
        db_url = os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+asyncpg://postgres:orje13cr3nc7cqnaq0sk9no2s2dsqb6u@postgres:5432/instantcontract_test"
        )
        
        # 1. 准备初始数据
        balance = UserBalance(
            user_id=user_id,
            chain_id=0,
            token_symbol="TEST",
            token_address=None,
            balance=Decimal("100.0"),
            frozen_balance=Decimal("50.0")
        )
        test_session.add(balance)
        await test_session.commit()

        # 2. Session A: 读取该对象到 identity map
        balance_a = await balance_service.get_or_create_balance(
            user_id, 0, "TEST", None, test_session, for_update=False
        )
        assert balance_a.balance == Decimal("100.0")

        # 3. Session B: 在另一个引擎/会话中修改数据库
        engine_b = create_async_engine(db_url)
        session_maker_b = async_sessionmaker(engine_b, class_=AsyncSession)
        async with session_maker_b() as session_b:
            await session_b.execute(
                update(UserBalance)
                .where(UserBalance.id == balance_a.id)
                .values(balance=Decimal("200.0"), frozen_balance=Decimal("0.0"))
            )
            await session_b.commit()
        await engine_b.dispose()

        # 4. Session A: 再次读取，启用 for_update (内部触发 populate_existing)
        balance_a_refreshed = await balance_service.get_or_create_balance(
            user_id, 0, "TEST", None, test_session, for_update=True
        )

        # 5. 验证：balance_a 应该被更新为数据库中的最新值 (200.0)
        # 注意：SQLAlchemy 会更新同一个内存对象
        assert balance_a_refreshed.balance == Decimal("200.0")
        assert balance_a_refreshed.frozen_balance == Decimal("0.0")
        assert balance_a is balance_a_refreshed  # 确认是同一个 identity map 对象


class TestBalanceServiceConcurrency:
    """BalanceService 并发测试类"""

    @pytest.fixture
    def balance_service(self):
        """创建余额服务实例"""
        return BalanceService()

    @pytest_asyncio.fixture
    async def test_user(self, test_session: AsyncSession):
        """创建测试用户"""
        user = User(
            wallet_address="0xabcdef1234567890abcdef1234567890abcdef12",
            user_level=0
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user

    @pytest_asyncio.fixture
    async def user_with_frozen_balance(
        self, test_user: User, test_session: AsyncSession
    ):
        """创建带有冻结余额的用户"""
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="USDT",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=Decimal("500.0")  # 冻结 500，模拟 5 个持仓各冻结 100
        )
        test_session.add(balance)
        await test_session.commit()
        await test_session.refresh(balance)
        return test_user, balance

    @pytest.mark.asyncio
    async def test_concurrent_unfreeze_with_row_lock(
        self,
        balance_service: BalanceService,
        user_with_frozen_balance,
        test_session: AsyncSession
    ):
        """
        测试并发解冻余额（使用行级锁）

        模拟场景：5 个持仓同时结算，每个解冻 100 USDT
        预期结果：所有解冻操作都应该成功，最终冻结余额为 0

        验证需求: 并发安全性
        """
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
        import os

        test_user, initial_balance = user_with_frozen_balance
        user_id = test_user.id

        # 获取数据库 URL
        db_url = os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+asyncpg://postgres:orje13cr3nc7cqnaq0sk9no2s2dsqb6u@postgres:5432/instantcontract_test"
        )

        # 创建独立的引擎用于并发测试
        engine = create_async_engine(db_url, echo=False)
        session_maker = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

        async def unfreeze_task(amount: Decimal, task_id: int):
            """单个解冻任务"""
            service = BalanceService()
            async with session_maker() as session:
                try:
                    await service.unfreeze_balance(
                        user_id=user_id,
                        chain_id=0,
                        token_symbol="USDT",
                        token_address=None,
                        amount=amount,
                        session=session
                    )
                    await session.commit()
                    return {"task_id": task_id, "success": True, "error": None}
                except Exception as e:
                    await session.rollback()
                    return {"task_id": task_id, "success": False, "error": str(e)}

        # 先提交初始数据，确保其他会话可见
        await test_session.commit()

        # 并发执行 5 个解冻任务，每个解冻 100
        tasks = [
            unfreeze_task(Decimal("100.0"), i)
            for i in range(5)
        ]
        results = await asyncio.gather(*tasks)

        # 验证所有任务都成功
        success_count = sum(1 for r in results if r["success"])
        failed_tasks = [r for r in results if not r["success"]]

        # 使用行级锁后，所有 5 个任务都应该成功
        assert success_count == 5, (
            f"Expected 5 successful unfreeze operations, got {success_count}. "
            f"Failed tasks: {failed_tasks}"
        )

        # 验证最终冻结余额为 0
        async with session_maker() as verify_session:
            from sqlalchemy import select
            result = await verify_session.execute(
                select(UserBalance).where(
                    UserBalance.user_id == user_id,
                    UserBalance.chain_id == 0,
                    UserBalance.token_symbol == "USDT"
                )
            )
            final_balance = result.scalar_one()
            assert final_balance.frozen_balance == Decimal("0"), (
                f"Expected frozen_balance=0, got {final_balance.frozen_balance}"
            )
            assert final_balance.balance == Decimal("1000.0"), (
                f"Total balance should remain unchanged, got {final_balance.balance}"
            )

        await engine.dispose()

    @pytest.mark.asyncio
    async def test_concurrent_freeze_with_row_lock(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试并发冻结余额（使用行级锁）

        模拟场景：用户有 500 可用余额，5 个开仓请求同时尝试各冻结 100
        预期结果：所有冻结操作都应该成功

        验证需求: 并发安全性
        """
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
        import os

        # 创建初始余额
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="USDT",
            token_address=None,
            balance=Decimal("500.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()

        user_id = test_user.id

        db_url = os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+asyncpg://postgres:orje13cr3nc7cqnaq0sk9no2s2dsqb6u@postgres:5432/instantcontract_test"
        )

        engine = create_async_engine(db_url, echo=False)
        session_maker = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

        async def freeze_task(amount: Decimal, task_id: int):
            """单个冻结任务"""
            service = BalanceService()
            async with session_maker() as session:
                try:
                    await service.freeze_balance(
                        user_id=user_id,
                        chain_id=0,
                        token_symbol="USDT",
                        token_address=None,
                        amount=amount,
                        session=session
                    )
                    await session.commit()
                    return {"task_id": task_id, "success": True, "error": None}
                except Exception as e:
                    await session.rollback()
                    return {"task_id": task_id, "success": False, "error": str(e)}

        # 并发执行 5 个冻结任务，每个冻结 100
        tasks = [
            freeze_task(Decimal("100.0"), i)
            for i in range(5)
        ]
        results = await asyncio.gather(*tasks)

        success_count = sum(1 for r in results if r["success"])
        failed_tasks = [r for r in results if not r["success"]]

        # 所有 5 个任务都应该成功（总共冻结 500，刚好等于可用余额）
        assert success_count == 5, (
            f"Expected 5 successful freeze operations, got {success_count}. "
            f"Failed tasks: {failed_tasks}"
        )

        # 验证最终状态
        async with session_maker() as verify_session:
            from sqlalchemy import select
            result = await verify_session.execute(
                select(UserBalance).where(
                    UserBalance.user_id == user_id,
                    UserBalance.chain_id == 0,
                    UserBalance.token_symbol == "USDT"
                )
            )
            final_balance = result.scalar_one()
            assert final_balance.frozen_balance == Decimal("500.0"), (
                f"Expected frozen_balance=500, got {final_balance.frozen_balance}"
            )
            assert final_balance.balance == Decimal("500.0"), (
                f"Total balance should remain unchanged, got {final_balance.balance}"
            )

        await engine.dispose()

    @pytest.mark.asyncio
    async def test_concurrent_freeze_exceeds_available(
        self,
        balance_service: BalanceService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        测试并发冻结余额（超出可用余额）

        模拟场景：用户有 300 可用余额，5 个开仓请求同时尝试各冻结 100
        预期结果：只有 3 个成功，2 个因余额不足失败

        验证需求: 并发安全性、余额校验
        """
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
        import os

        # 创建初始余额（只有 300 可用）
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="USDT",
            token_address=None,
            balance=Decimal("300.0"),
            frozen_balance=Decimal("0")
        )
        test_session.add(balance)
        await test_session.commit()

        user_id = test_user.id

        db_url = os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+asyncpg://postgres:orje13cr3nc7cqnaq0sk9no2s2dsqb6u@postgres:5432/instantcontract_test"
        )

        engine = create_async_engine(db_url, echo=False)
        session_maker = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

        async def freeze_task(amount: Decimal, task_id: int):
            """单个冻结任务"""
            service = BalanceService()
            async with session_maker() as session:
                try:
                    await service.freeze_balance(
                        user_id=user_id,
                        chain_id=0,
                        token_symbol="USDT",
                        token_address=None,
                        amount=amount,
                        session=session
                    )
                    await session.commit()
                    return {"task_id": task_id, "success": True, "error": None}
                except Exception as e:
                    await session.rollback()
                    return {"task_id": task_id, "success": False, "error": str(e)}

        # 并发执行 5 个冻结任务，每个冻结 100
        tasks = [
            freeze_task(Decimal("100.0"), i)
            for i in range(5)
        ]
        results = await asyncio.gather(*tasks)

        success_count = sum(1 for r in results if r["success"])
        failed_count = sum(1 for r in results if not r["success"])

        # 只有 3 个应该成功（300 / 100 = 3）
        assert success_count == 3, (
            f"Expected 3 successful freeze operations, got {success_count}"
        )
        assert failed_count == 2, (
            f"Expected 2 failed freeze operations, got {failed_count}"
        )

        # 验证失败原因是余额不足
        for r in results:
            if not r["success"]:
                assert "可用余额不足" in r["error"], (
                    f"Expected '可用余额不足' error, got: {r['error']}"
                )

        # 验证最终状态
        async with session_maker() as verify_session:
            from sqlalchemy import select
            result = await verify_session.execute(
                select(UserBalance).where(
                    UserBalance.user_id == user_id,
                    UserBalance.chain_id == 0,
                    UserBalance.token_symbol == "USDT"
                )
            )
            final_balance = result.scalar_one()
            assert final_balance.frozen_balance == Decimal("300.0"), (
                f"Expected frozen_balance=300, got {final_balance.frozen_balance}"
            )

        await engine.dispose()
