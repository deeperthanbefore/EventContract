"""
PriceSnapshot 模型单元测试

测试价格快照模型的创建、约束、索引和关系功能
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy import select, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.price_snapshot import PriceSnapshot
from models.position import Position
from models.user import User


class TestPriceSnapshotModel:
    """PriceSnapshot 模型测试类"""
    
    @pytest.mark.asyncio
    async def test_create_price_snapshot(self, test_session: AsyncSession):
        """
        测试创建价格快照
        
        验证需求: 3.2
        """
        # 创建价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.50"),
            source="SOURCE_TICKER"
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 验证价格快照创建成功
        assert snapshot.id is not None
        assert snapshot.symbol == "BTCUSDT"
        assert snapshot.price == Decimal("45000.50")
        assert snapshot.source == "SOURCE_TICKER"
        assert snapshot.timestamp is not None
        assert snapshot.position_id is None
        assert snapshot.created_at is not None
        assert snapshot.updated_at is not None
    
    @pytest.mark.asyncio
    async def test_price_snapshot_with_position(self, test_session: AsyncSession):
        """
        测试创建关联持仓的价格快照
        
        验证需求: 3.2
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="15m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 创建关联持仓的价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.00"),
            source="SOURCE_TICKER",
            position_id=position.id
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 验证价格快照与持仓的关联
        assert snapshot.position_id == position.id
    
    @pytest.mark.asyncio
    async def test_price_snapshot_source_constraint(self, test_session: AsyncSession):
        """
        测试价格来源约束（必须是有效值）
        
        验证需求: 3.2
        """
        # 尝试创建无效来源的价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.00"),
            source="INVALID_SOURCE"  # 无效来源
        )
        test_session.add(snapshot)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_source_valid" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_price_snapshot_price_positive_constraint(self, test_session: AsyncSession):
        """
        测试价格必须大于 0 的约束
        
        验证需求: 3.2
        """
        # 尝试创建价格为 0 的快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("0.00"),  # 无效价格
            source="SOURCE_TICKER"
        )
        test_session.add(snapshot)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_price_positive" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_price_snapshot_negative_price_constraint(self, test_session: AsyncSession):
        """
        测试价格不能为负数的约束
        
        验证需求: 3.2
        """
        # 尝试创建负价格的快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("-100.00"),  # 负价格
            source="SOURCE_TICKER"
        )
        test_session.add(snapshot)
        
        # 验证检查约束违反
        with pytest.raises(IntegrityError) as exc_info:
            await test_session.commit()
        assert "ck_price_positive" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_price_snapshot_position_foreign_key(self, test_session: AsyncSession):
        """
        测试持仓外键关系
        
        验证需求: 3.2
        """
        # 尝试创建引用不存在持仓的价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.00"),
            source="SOURCE_TICKER",
            position_id=99999  # 不存在的持仓 ID
        )
        test_session.add(snapshot)
        
        # 验证外键约束违反
        with pytest.raises(IntegrityError):
            await test_session.commit()
    
    @pytest.mark.asyncio
    async def test_price_snapshot_position_relationship(self, test_session: AsyncSession):
        """
        测试价格快照与持仓的关系
        
        验证需求: 3.2
        """
        # 创建测试用户
        user = User(wallet_address="0x1234567890123456789012345678901234567890")
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        
        # 创建持仓
        settlement_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        position = Position(
            user_id=user.id,
            symbol="BTCUSDT",
            direction="LONG",
            open_price=Decimal("45000.00"),
            amount=Decimal("100.00"),
            timeframe="15m",
            settlement_time=settlement_time
        )
        test_session.add(position)
        await test_session.commit()
        await test_session.refresh(position)
        
        # 创建价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.00"),
            source="SOURCE_TICKER",
            position_id=position.id
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 查询价格快照及其持仓
        stmt = select(PriceSnapshot).where(PriceSnapshot.id == snapshot.id)
        result = await test_session.execute(stmt)
        queried_snapshot = result.scalar_one()
        
        # 验证持仓关系
        assert queried_snapshot.position_id == position.id
        await test_session.refresh(queried_snapshot, ["position"])
        assert queried_snapshot.position.id == position.id
        assert queried_snapshot.position.symbol == position.symbol
    
    @pytest.mark.asyncio
    async def test_price_snapshot_nullable_position(self, test_session: AsyncSession):
        """
        测试价格快照的持仓字段可为空
        
        验证需求: 3.2
        """
        # 创建不关联持仓的价格快照
        snapshot = PriceSnapshot(
            symbol="ETHUSDT",
            price=Decimal("3000.00"),
            source="SOURCE_KLINE"
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 验证持仓字段为空
        assert snapshot.position_id is None
        await test_session.refresh(snapshot, ["position"])
        assert snapshot.position is None
    
    @pytest.mark.asyncio
    async def test_price_snapshot_indexes_exist(self, test_session: AsyncSession):
        """
        测试价格快照表索引是否创建
        
        验证需求: 3.2
        """
        # 获取表的索引信息
        def get_indexes(sync_conn):
            from sqlalchemy import inspect as sync_inspect
            inspector = sync_inspect(sync_conn)
            return inspector.get_indexes("price_snapshots")
        
        conn = await test_session.connection()
        indexes = await conn.run_sync(get_indexes)
        
        # 提取索引名称
        index_names = {idx["name"] for idx in indexes}
        
        # 验证必需的索引存在
        assert "idx_symbol_timestamp" in index_names
    
    @pytest.mark.asyncio
    async def test_price_snapshot_binance_ticker_source(self, test_session: AsyncSession):
        """
        测试 SOURCE_TICKER 来源的价格快照
        
        验证需求: 3.2
        """
        # 创建实时价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45123.45"),
            source="SOURCE_TICKER"
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 验证来源
        assert snapshot.source == "SOURCE_TICKER"
    
    @pytest.mark.asyncio
    async def test_price_snapshot_binance_kline_source(self, test_session: AsyncSession):
        """
        测试 SOURCE_KLINE 来源的价格快照
        
        验证需求: 3.2
        """
        # 创建 K 线收盘价快照
        snapshot = PriceSnapshot(
            symbol="ETHUSDT",
            price=Decimal("3050.75"),
            source="SOURCE_KLINE"
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 验证来源
        assert snapshot.source == "SOURCE_KLINE"
    
    @pytest.mark.asyncio
    async def test_price_snapshot_multiple_for_same_symbol(self, test_session: AsyncSession):
        """
        测试同一交易对可以有多个价格快照
        
        验证需求: 3.2
        """
        # 创建多个相同交易对的价格快照
        snapshot1 = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.00"),
            source="SOURCE_TICKER"
        )
        snapshot2 = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45100.00"),
            source="SOURCE_TICKER"
        )
        snapshot3 = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45050.00"),
            source="SOURCE_KLINE"
        )
        
        test_session.add_all([snapshot1, snapshot2, snapshot3])
        await test_session.commit()
        
        # 查询所有 BTCUSDT 的快照
        stmt = select(PriceSnapshot).where(PriceSnapshot.symbol == "BTCUSDT")
        result = await test_session.execute(stmt)
        snapshots = result.scalars().all()
        
        # 验证可以创建多个快照
        assert len(snapshots) == 3
    
    @pytest.mark.asyncio
    async def test_price_snapshot_timestamp_auto_set(self, test_session: AsyncSession):
        """
        测试时间戳自动设置
        
        验证需求: 3.2
        """
        # 记录创建前的时间
        before_create = datetime.now(timezone.utc)
        
        # 创建价格快照（不指定 timestamp）
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.00"),
            source="SOURCE_TICKER"
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 记录创建后的时间
        after_create = datetime.now(timezone.utc)
        
        # 验证时间戳自动设置且在合理范围内
        assert snapshot.timestamp is not None
        assert before_create <= snapshot.timestamp <= after_create
    
    @pytest.mark.asyncio
    async def test_price_snapshot_repr(self, test_session: AsyncSession):
        """
        测试价格快照字符串表示
        """
        # 创建价格快照
        snapshot = PriceSnapshot(
            symbol="BTCUSDT",
            price=Decimal("45000.50"),
            source="SOURCE_TICKER"
        )
        test_session.add(snapshot)
        await test_session.commit()
        await test_session.refresh(snapshot)
        
        # 验证字符串表示
        repr_str = repr(snapshot)
        assert "PriceSnapshot" in repr_str
        assert "BTCUSDT" in repr_str
        assert "45000.50" in repr_str
        assert "SOURCE_TICKER" in repr_str
