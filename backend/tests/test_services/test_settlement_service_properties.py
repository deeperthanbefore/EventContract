"""
结算服务属性测试

使用 Hypothesis 进行属性测试，验证结算服务的正确性属性
"""
import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from hypothesis import given, strategies as st, settings, HealthCheck
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete

import sys
sys.path.insert(0, '/app')

from models.user import User
from models.user_balance import UserBalance
from models.position import Position
from models.price_snapshot import PriceSnapshot
from services.settlement_service import (
    SettlementService,
    PositionAlreadySettledError,
    SettlementResult,
)


# 配置 Hypothesis 设置
settings.register_profile(
    "ci",
    max_examples=100,  # 运行 100 次迭代
    suppress_health_check=[HealthCheck.function_scoped_fixture]
)
settings.load_profile("ci")


class TestSettlementServiceProperties:
    """结算服务属性测试类"""
    
    @pytest_asyncio.fixture(autouse=True)
    async def cleanup_test_data(self, test_user: User, test_session: AsyncSession):
        """
        每个测试前清理测试用户相关的数据
        确保测试隔离
        """
        user_id = test_user.id
        # 清理该用户相关的数据
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == user_id
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == user_id)
        )
        # 清理该用户的价格快照
        await test_session.execute(
            delete(PriceSnapshot).where(PriceSnapshot.position_id.in_(
                select(Position.id).where(Position.user_id == user_id)
            ))
        )
        await test_session.commit()
        yield
        # 测试后再次清理
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == user_id
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == user_id)
        )
        await test_session.commit()
    
    @pytest.fixture
    def settlement_service(self):
        """创建结算服务实例"""
        return SettlementService()
    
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

    
    # ==================== Property 5: 盈亏判断逻辑 ====================
    
    @given(
        direction=st.sampled_from(["LONG", "SHORT"]),
        open_price=st.decimals(
            min_value=Decimal("100.0"),
            max_value=Decimal("100000.0"),
            places=2
        ),
        close_price=st.decimals(
            min_value=Decimal("100.0"),
            max_value=Decimal("100000.0"),
            places=2
        ),
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("10000.0"),
            places=2
        )
    )
    @settings(max_examples=100)
    def test_property_profit_loss_logic(
        self,
        settlement_service: SettlementService,
        direction: str,
        open_price: Decimal,
        close_price: Decimal,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 6: 盈亏判断逻辑**
        
        对于任意的持仓，如果方向为看涨且平仓价大于开仓价，或方向为看跌且平仓价小于开仓价，
        则应该判定为盈利；否则判定为亏损
        
        **验证需求: 2.6**
        """
        is_profit, profit_loss = settlement_service.calculate_profit_loss(
            direction=direction,
            open_price=open_price,
            close_price=close_price,
            amount=amount
        )
        
        # 验证盈亏判断逻辑
        if direction == "LONG":
            # 看涨：平仓价 > 开仓价 = 盈利
            expected_profit = close_price > open_price
        else:  # SHORT
            # 看跌：平仓价 < 开仓价 = 盈利
            expected_profit = close_price < open_price
        
        assert is_profit == expected_profit, \
            f"Profit logic error: direction={direction}, " \
            f"open={open_price}, close={close_price}, " \
            f"expected_profit={expected_profit}, got={is_profit}"

    
    # ==================== Property 7: 盈利金额计算 ====================
    
    @given(
        direction=st.sampled_from(["LONG", "SHORT"]),
        open_price=st.decimals(
            min_value=Decimal("200.0"),  # 提高最小值，避免 SHORT 时 close_price 为负
            max_value=Decimal("100000.0"),
            places=2
        ),
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("10000.0"),
            places=2
        )
    )
    @settings(max_examples=100)
    def test_property_profit_amount_calculation(
        self,
        settlement_service: SettlementService,
        direction: str,
        open_price: Decimal,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 7: 盈利金额计算**
        
        对于任意判定为盈利的持仓，盈利金额应该等于持仓金额的 80%
        
        **验证需求: 2.8**
        """
        # 构造盈利场景
        if direction == "LONG":
            # 看涨盈利：平仓价 > 开仓价
            close_price = open_price + Decimal("100.0")
        else:  # SHORT
            # 看跌盈利：平仓价 < 开仓价
            # 确保 close_price 为正数且小于 open_price
            close_price = open_price - Decimal("100.0")
            if close_price <= 0:
                close_price = open_price * Decimal("0.5")  # 使用开仓价的 50%
        
        is_profit, profit_loss = settlement_service.calculate_profit_loss(
            direction=direction,
            open_price=open_price,
            close_price=close_price,
            amount=amount
        )
        
        # 验证是盈利
        assert is_profit is True, \
            f"Should be profit: direction={direction}, " \
            f"open={open_price}, close={close_price}"
        
        # 验证盈利金额 = 持仓金额 × 80%
        expected_profit = amount * Decimal("0.8")
        assert profit_loss == expected_profit, \
            f"Profit amount should be {expected_profit}, got {profit_loss}"

    
    # ==================== Property 8: 盈利时余额变化 ====================
    
    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        )
    )
    @settings(max_examples=50)
    @pytest.mark.asyncio
    async def test_property_profit_balance_change(
        self,
        settlement_service: SettlementService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 8: 盈利时余额变化**

        对于任意判定为盈利的持仓结算，用户对应代币的冻结余额应该减少持仓金额，
        总余额应该增加盈利金额（持仓金额 × 80%）

        **验证需求: 2.9**
        """
        # 清理之前的记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == test_user.id)
        )
        await test_session.commit()

        # 创建用户余额
        initial_balance = Decimal("1000.0")
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=initial_balance,
            frozen_balance=amount  # 冻结持仓金额
        )
        test_session.add(balance)
        await test_session.commit()

        # 创建活跃持仓（看涨）
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=amount,
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            created_at=datetime.now(timezone.utc),
            settlement_time=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # Mock 获取平仓价格（盈利场景：价格上涨）
        # 注意：settle_position 使用 get_redis_close_price 获取价格
        with patch.object(
            settlement_service,
            'get_redis_close_price',
            new_callable=AsyncMock
        ) as mock_get_close_price:
            mock_get_close_price.return_value = (Decimal("45500.00"), "REDIS_CACHE")

            # 执行结算
            result = await settlement_service.settle_position(
                db=test_session,
                position_id=position.id,
                trigger_type="CELERY_TASK"
            )

            await test_session.commit()

        # 验证结算结果是盈利
        assert result.is_profit is True, "Should be profit"

        # 验证余额变化
        await test_session.refresh(balance)

        # 冻结余额应该减少持仓金额
        assert balance.frozen_balance == Decimal("0"), \
            f"Frozen balance should be 0, got {balance.frozen_balance}"

        # 总余额应该增加盈利金额（持仓金额 × 80%）
        expected_profit = amount * Decimal("0.8")
        expected_balance = initial_balance + expected_profit
        assert balance.balance == expected_balance, \
            f"Balance should be {expected_balance}, got {balance.balance}"

    
    # ==================== Property 9: 亏损时余额变化 ====================
    
    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        )
    )
    @settings(max_examples=50)
    @pytest.mark.asyncio
    async def test_property_loss_balance_change(
        self,
        settlement_service: SettlementService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 9: 亏损时余额变化**

        对于任意判定为亏损的持仓结算，用户对应代币的冻结余额应该减少持仓金额，
        总余额应该减少持仓金额

        **验证需求: 2.10**
        """
        # 清理之前的记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == test_user.id)
        )
        await test_session.commit()

        # 创建用户余额
        initial_balance = Decimal("1000.0")
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=initial_balance,
            frozen_balance=amount  # 冻结持仓金额
        )
        test_session.add(balance)
        await test_session.commit()

        # 创建活跃持仓（看涨）
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=amount,
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            created_at=datetime.now(timezone.utc),
            settlement_time=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # Mock 获取平仓价格（亏损场景：价格下跌）
        # 注意：settle_position 使用 get_redis_close_price 获取价格
        with patch.object(
            settlement_service,
            'get_redis_close_price',
            new_callable=AsyncMock
        ) as mock_get_close_price:
            mock_get_close_price.return_value = (Decimal("44500.00"), "REDIS_CACHE")

            # 执行结算
            result = await settlement_service.settle_position(
                db=test_session,
                position_id=position.id,
                trigger_type="CELERY_TASK"
            )

            await test_session.commit()

        # 验证结算结果是亏损
        assert result.is_profit is False, "Should be loss"

        # 验证余额变化
        await test_session.refresh(balance)

        # 冻结余额应该减少持仓金额
        assert balance.frozen_balance == Decimal("0"), \
            f"Frozen balance should be 0, got {balance.frozen_balance}"

        # 总余额应该减少持仓金额
        expected_balance = initial_balance - amount
        assert balance.balance == expected_balance, \
            f"Balance should be {expected_balance}, got {balance.balance}"

    
    # ==================== Property 10: 结算幂等性 ====================
    
    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        )
    )
    @settings(max_examples=50)
    @pytest.mark.asyncio
    async def test_property_settlement_idempotency(
        self,
        settlement_service: SettlementService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 10: 结算幂等性**

        对于任意持仓，多次调用结算函数应该只执行一次结算操作，
        后续调用不应该改变持仓状态或用户余额

        **验证需求: 2.13**
        """
        # 清理之前的记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == test_user.id)
        )
        await test_session.commit()

        # 创建用户余额
        initial_balance = Decimal("1000.0")
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=initial_balance,
            frozen_balance=amount
        )
        test_session.add(balance)
        await test_session.commit()

        # 创建活跃持仓
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=amount,
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            created_at=datetime.now(timezone.utc),
            settlement_time=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # Mock 获取平仓价格
        # 注意：settle_position 使用 get_redis_close_price 获取价格
        with patch.object(
            settlement_service,
            'get_redis_close_price',
            new_callable=AsyncMock
        ) as mock_get_close_price:
            mock_get_close_price.return_value = (Decimal("45500.00"), "REDIS_CACHE")

            # 第一次结算
            result1 = await settlement_service.settle_position(
                db=test_session,
                position_id=position.id,
                trigger_type="CELERY_TASK"
            )

            await test_session.commit()

            # 记录第一次结算后的状态
            await test_session.refresh(balance)
            balance_after_first = balance.balance
            frozen_after_first = balance.frozen_balance

            await test_session.refresh(position)
            status_after_first = position.status
            close_price_after_first = position.close_price
            profit_loss_after_first = position.profit_loss

            # 第二次结算（应该不改变任何状态）
            result2 = await settlement_service.settle_position(
                db=test_session,
                position_id=position.id,
                trigger_type="SCAN_TASK"
            )

            await test_session.commit()

            # 记录第二次结算后的状态
            await test_session.refresh(balance)
            balance_after_second = balance.balance
            frozen_after_second = balance.frozen_balance

            await test_session.refresh(position)
            status_after_second = position.status
            close_price_after_second = position.close_price
            profit_loss_after_second = position.profit_loss

        # 验证两次结算返回相同结果
        assert result1.position_id == result2.position_id, \
            "Position ID should be the same"
        assert result1.is_profit == result2.is_profit, \
            "Profit status should be the same"
        assert result1.profit_loss == result2.profit_loss, \
            "Profit/loss amount should be the same"
        assert result1.close_price == result2.close_price, \
            "Close price should be the same"

        # 验证余额没有变化
        assert balance_after_first == balance_after_second, \
            f"Balance should not change: {balance_after_first} vs {balance_after_second}"
        assert frozen_after_first == frozen_after_second, \
            f"Frozen balance should not change: {frozen_after_first} vs {frozen_after_second}"

        # 验证持仓状态没有变化
        assert status_after_first == status_after_second == "SETTLED", \
            "Position status should remain SETTLED"
        assert close_price_after_first == close_price_after_second, \
            "Close price should not change"
        assert profit_loss_after_first == profit_loss_after_second, \
            "Profit/loss should not change"

    
    # ==================== Property 12: 平仓价格快照 ====================

    @given(
        amount=st.decimals(
            min_value=Decimal("1.0"),
            max_value=Decimal("1000.0"),
            places=2
        ),
        close_price=st.decimals(
            min_value=Decimal("100.0"),
            max_value=Decimal("100000.0"),
            places=2
        )
    )
    @settings(max_examples=50)
    @pytest.mark.asyncio
    async def test_property_close_price_snapshot(
        self,
        settlement_service: SettlementService,
        test_user: User,
        test_session: AsyncSession,
        amount: Decimal,
        close_price: Decimal
    ):
        """
        **Feature: instant-contract-trading, Property 12: 平仓价格快照**

        对于任意结算的持仓，结算服务应该尝试创建平仓价格快照
        注：价格快照在独立会话中异步创建，这里验证结算流程正常执行

        **验证需求: 3.4**
        """
        # 清理之前的记录
        await test_session.execute(
            delete(UserBalance).where(
                UserBalance.user_id == test_user.id,
                UserBalance.token_symbol == "TAKER"
            )
        )
        await test_session.execute(
            delete(Position).where(Position.user_id == test_user.id)
        )
        await test_session.commit()

        # 创建用户余额
        balance = UserBalance(
            user_id=test_user.id,
            chain_id=0,
            token_symbol="TAKER",
            token_address=None,
            balance=Decimal("1000.0"),
            frozen_balance=amount
        )
        test_session.add(balance)
        await test_session.commit()

        # 创建活跃持仓
        position = Position(
            user_id=test_user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=amount,
            token_symbol="TAKER",
            timeframe="15m",
            status="ACTIVE",
            created_at=datetime.now(timezone.utc),
            settlement_time=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)

        # Mock 获取平仓价格
        with patch.object(
            settlement_service,
            'get_redis_close_price',
            new_callable=AsyncMock
        ) as mock_get_close_price:
            mock_get_close_price.return_value = (close_price, "REDIS_CACHE")

            # 执行结算（会触发创建价格快照的异步任务）
            result = await settlement_service.settle_position(
                db=test_session,
                position_id=position.id,
                trigger_type="CELERY_TASK"
            )

            await test_session.commit()

        # 验证结算成功执行
        assert result.position_id == position.id, \
            f"Result position_id should be {position.id}, got {result.position_id}"
        assert result.close_price == close_price, \
            f"Close price should be {close_price}, got {result.close_price}"

        # 验证持仓状态已更新为结算
        await test_session.refresh(position)
        assert position.status == "SETTLED", \
            f"Position status should be SETTLED, got {position.status}"
        assert position.close_price == close_price, \
            f"Position close_price should be {close_price}, got {position.close_price}"

    
    # ==================== Property 14: 持仓结算事务原子性 ====================
    
    @pytest.mark.asyncio
    async def test_property_settlement_transaction_atomicity(
        self,
        settlement_service: SettlementService,
        test_user: User,
        test_session: AsyncSession
    ):
        """
        **Feature: instant-contract-trading, Property 14: 持仓结算事务原子性**
        
        对于任意持仓结算操作，如果结算状态更新失败，则用户余额不应该被更新；
        如果余额更新失败，则持仓状态不应该被更新
        
        **验证需求: 3.6**
        
        Note: 这个测试不使用 @given 装饰器，因为它需要访问 test_user.id，
        而 Hypothesis 在打印失败示例时会触发 SQLAlchemy 的懒加载，导致 MissingGreenlet 错误
        """
        # 获取 user_id（避免在 Hypothesis 错误报告中访问）
        user_id = test_user.id
        
        # 测试多个金额值
        test_amounts = [
            Decimal("10.0"),
            Decimal("100.0"),
            Decimal("500.0")
        ]
        
        for amount in test_amounts:
            # 清理之前的记录
            await test_session.execute(
                delete(UserBalance).where(
                    UserBalance.user_id == user_id,
                    UserBalance.token_symbol == "TAKER"
                )
            )
            await test_session.execute(
                delete(Position).where(Position.user_id == user_id)
            )
            await test_session.commit()
            
            # 创建用户余额
            initial_balance = Decimal("1000.0")
            balance = UserBalance(
                user_id=user_id,
                chain_id=0,
                token_symbol="TAKER",
                token_address=None,
                balance=initial_balance,
                frozen_balance=amount
            )
            test_session.add(balance)
            await test_session.commit()
            
            # 创建活跃持仓
            position = Position(
                user_id=user_id,
                symbol="BTCUSDT",
                direction="LONG",
                open_price=Decimal("45000.00"),
                amount=amount,
                token_symbol="TAKER",
                timeframe="15m",
                status="ACTIVE",
                created_at=datetime.now(timezone.utc),
                settlement_time=datetime.now(timezone.utc) + timedelta(minutes=15)
            )
            test_session.add(position)
            await test_session.commit()
            await test_session.refresh(position)
            
            # 记录初始状态
            await test_session.refresh(balance)
            initial_total = balance.balance
            initial_frozen = balance.frozen_balance
            initial_status = position.status
            
            # 测试场景1: 模拟余额更新失败
            with patch.object(
                settlement_service.balance_service,
                'update_balance',
                side_effect=Exception("Simulated balance update failure")
            ):
                # Mock 获取平仓价格
                with patch.object(
                    settlement_service,
                    'get_redis_close_price',
                    new_callable=AsyncMock
                ) as mock_get_close_price:
                    mock_get_close_price.return_value = (Decimal("45500.00"), "REDIS_CACHE")

                    # 尝试结算（应该失败）
                    with pytest.raises(Exception, match="Simulated balance update failure"):
                        await settlement_service.settle_position(
                            db=test_session,
                            position_id=position.id,
                            trigger_type="CELERY_TASK"
                        )

                    # 回滚事务
                    await test_session.rollback()
            
            # 验证余额没有变化
            await test_session.refresh(balance)
            assert balance.balance == initial_total, \
                f"Balance should not change when settlement fails (amount={amount})"
            assert balance.frozen_balance == initial_frozen, \
                f"Frozen balance should not change when settlement fails (amount={amount})"
            
            # 验证持仓状态没有变化
            await test_session.refresh(position)
            assert position.status == initial_status, \
                f"Position status should not change when settlement fails (amount={amount})"
            assert position.close_price is None, \
                f"Close price should not be set when settlement fails (amount={amount})"
            assert position.profit_loss is None, \
                f"Profit/loss should not be set when settlement fails (amount={amount})"

            # 测试场景2: 正常结算（验证事务成功提交）
            with patch.object(
                settlement_service,
                'get_redis_close_price',
                new_callable=AsyncMock
            ) as mock_get_close_price:
                mock_get_close_price.return_value = (Decimal("45500.00"), "REDIS_CACHE")

                # 执行结算（应该成功）
                result = await settlement_service.settle_position(
                    db=test_session,
                    position_id=position.id,
                    trigger_type="CELERY_TASK"
                )

                await test_session.commit()

            # 验证余额和持仓状态都已更新
            await test_session.refresh(balance)
            await test_session.refresh(position)

            assert position.status == "SETTLED", \
                f"Position should be settled (amount={amount})"
            assert position.close_price is not None, \
                f"Close price should be set (amount={amount})"
            assert position.profit_loss is not None, \
                f"Profit/loss should be set (amount={amount})"
            
            # 验证余额已更新（盈利场景）
            expected_profit = amount * Decimal("0.8")
            expected_balance = initial_total + expected_profit
            assert balance.balance == expected_balance, \
                f"Balance should be updated to {expected_balance} (amount={amount})"
            assert balance.frozen_balance == Decimal("0"), \
                f"Frozen balance should be 0 (amount={amount})"
