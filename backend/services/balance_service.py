"""
余额服务模块

提供用户资产余额相关的业务逻辑处理
"""
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from models.user_balance import UserBalance
from models.user_balance_log import UserBalanceLog
from services.coingecko_service import CoinGeckoService
from utils.constants import Constants

logger = logging.getLogger(__name__)


class BalanceService:
    """余额服务类，处理用户资产余额相关的业务逻辑"""
    
    def __init__(self, redis_client=None):
        """
        初始化余额服务
        
        Args:
            redis_client: Redis 客户端实例（可选），用于缓存
        """
        self.coingecko_service = CoinGeckoService(redis_client=redis_client)
    
    async def get_user_assets(
        self,
        user_id: int,
        session: AsyncSession
    ) -> List[UserBalance]:
        """
        获取用户所有非零余额资产
        
        Args:
            user_id: 用户 ID
            session: 数据库会话
        
        Returns:
            List[UserBalance]: 用户的非零余额资产列表
        """
        result = await session.execute(
            select(UserBalance)
            .where(
                UserBalance.user_id == user_id,
                UserBalance.balance > 0
            )
            .order_by(UserBalance.balance.desc())
        )
        return list(result.scalars().all())
    
    async def get_or_create_balance(
        self,
        user_id: int,
        chain_id: int,
        token_symbol: str,
        token_address: Optional[str],
        session: AsyncSession,
        for_update: bool = False
    ) -> UserBalance:
        """
        获取或创建余额记录
        
        如果余额记录不存在，则创建一个初始余额为 0 的记录
        
        Args:
            user_id: 用户 ID
            chain_id: 链 ID
            token_symbol: 代币符号
            token_address: 代币合约地址（可选）
            session: 数据库会话
            for_update: 是否使用行级锁（用于并发安全的余额操作）
        
        Returns:
            UserBalance: 余额记录对象
        """
        # 构建查询
        query = select(UserBalance).where(
            UserBalance.user_id == user_id,
            UserBalance.chain_id == chain_id,
            UserBalance.token_symbol == token_symbol,
            UserBalance.token_address == token_address
        )
        
        # 如果需要行级锁，添加 FOR UPDATE
        if for_update:
            query = query.with_for_update()
            # 确保获取到的是数据库中最新的数据，防止 identity map 中的旧数据
            result = await session.execute(query, execution_options={"populate_existing": True})
        else:
            result = await session.execute(query)
        
        balance = result.scalar_one_or_none()
        
        # 如果不存在则创建
        if balance is None:
            balance = UserBalance(
                user_id=user_id,
                chain_id=chain_id,
                token_symbol=token_symbol,
                token_address=token_address,
                balance=Decimal("0"),
                frozen_balance=Decimal("0"),
                release_frozen_balance=Decimal("0")
            )
            session.add(balance)
            await session.flush()
            await session.refresh(balance)
        
        return balance
    
    async def update_balance(
        self,
        user_id: int,
        chain_id: int,
        token_symbol: str,
        token_address: Optional[str],
        amount: Decimal,
        session: AsyncSession
    ) -> UserBalance:
        """
        更新用户余额
        
        将指定金额添加到用户余额中（可以是正数或负数）
        
        Args:
            user_id: 用户 ID
            chain_id: 链 ID
            token_symbol: 代币符号
            token_address: 代币合约地址（可选）
            amount: 变更金额（正数为增加，负数为减少）
            session: 数据库会话
        
        Returns:
            UserBalance: 更新后的余额记录
        
        Raises:
            ValueError: 如果余额不足或操作导致余额为负
        """
        # 获取或创建余额记录（使用行级锁防止并发问题）
        balance = await self.get_or_create_balance(
            user_id, chain_id, token_symbol, token_address, session,
            for_update=True
        )
        
        # 计算新余额
        new_balance = balance.balance + amount
        
        # 检查余额是否为负
        if new_balance < 0:
            raise ValueError(
                f"余额不足：当前余额 {balance.balance}，"
                f"尝试变更 {amount}，结果为 {new_balance}"
            )
        
        # 检查冻结余额是否超过新余额
        if balance.frozen_balance > new_balance:
            raise ValueError(
                f"冻结余额 {balance.frozen_balance} 超过新余额 {new_balance}"
            )
        
        # 更新余额
        balance.balance = new_balance
        await session.flush()
        await session.refresh(balance)
        
        return balance
    
    async def freeze_balance(
        self,
        user_id: int,
        chain_id: int,
        token_symbol: str,
        token_address: Optional[str],
        amount: Decimal,
        session: AsyncSession
    ) -> UserBalance:
        """
        冻结指定金额的余额
        
        Args:
            user_id: 用户 ID
            chain_id: 链 ID
            token_symbol: 代币符号
            token_address: 代币合约地址（可选）
            amount: 冻结金额（必须为正数）
            session: 数据库会话
        
        Returns:
            UserBalance: 更新后的余额记录
        
        Raises:
            ValueError: 如果金额为负数、可用余额不足或冻结后超过总余额
        """
        if amount <= 0:
            raise ValueError(f"冻结金额必须为正数，当前值：{amount}")
        
        # 获取余额记录（使用行级锁防止并发问题）
        balance = await self.get_or_create_balance(
            user_id, chain_id, token_symbol, token_address, session,
            for_update=True
        )
        
        # 计算可用余额
        available_balance = balance.balance - balance.frozen_balance
        
        # 检查可用余额是否足够
        if available_balance < amount:
            raise ValueError(
                f"可用余额不足：可用余额 {available_balance}，"
                f"尝试冻结 {amount}"
            )
        
        # 更新冻结余额
        balance.frozen_balance += amount
        await session.flush()
        await session.refresh(balance)
        
        return balance
    
    async def unfreeze_balance(
        self,
        user_id: int,
        chain_id: int,
        token_symbol: str,
        token_address: Optional[str],
        amount: Decimal,
        session: AsyncSession
    ) -> UserBalance:
        """
        解冻指定金额的余额
        
        Args:
            user_id: 用户 ID
            chain_id: 链 ID
            token_symbol: 代币符号
            token_address: 代币合约地址（可选）
            amount: 解冻金额（必须为正数）
            session: 数据库会话
        
        Returns:
            UserBalance: 更新后的余额记录
        
        Raises:
            ValueError: 如果金额为负数或冻结余额不足
        """
        if amount <= 0:
            raise ValueError(f"解冻金额必须为正数，当前值：{amount}")
        
        # 获取余额记录（使用行级锁防止并发问题）
        balance = await self.get_or_create_balance(
            user_id, chain_id, token_symbol, token_address, session,
            for_update=True
        )
        
        # 更新冻结余额
        if balance.frozen_balance < amount:
            logger.warning(
                f"用户 {user_id} 解冻金额 {amount} 超过当前冻结余额 {balance.frozen_balance}，将其校正为 0"
            )
            balance.frozen_balance = Decimal("0")
        else:
            balance.frozen_balance -= amount
        await session.flush()
        await session.refresh(balance)
        
        return balance

    
    async def merge_assets_with_top_coins(
        self,
        user_id: int,
        top_coins: List[Dict],
        session: AsyncSession
    ):
        """
        合并用户资产和热门币种数据
        
        业务逻辑：
        1. 查询用户数据库中的所有非零余额资产
        2. 使用传入的热门币种列表
        3. 合并数据：
           - 用户持有的币种显示真实余额
           - 用户未持有的热门币种显示余额为 0
        4. 计算总资产价值（折合 USDT）
        5. 为 TAKER 添加固定图标和价格
        
        Args:
            user_id: 用户 ID
            top_coins: 热门币种列表（来自 CoinGecko）
            session: 数据库会话
        
        Returns:
            UserAssetsResponse: 包含资产列表和总价值的响应对象
        """
        from schemas.asset import UserAssetsResponse, AssetResponse
        # 1. 查询用户资产
        user_assets = await self.get_user_assets(user_id, session)
        
        # 构建用户资产映射：(chain_id, token_symbol) -> UserBalance
        user_assets_map: Dict[Tuple[int, str], UserBalance] = {}
        for asset in user_assets:
            key = (asset.chain_id, asset.token_symbol)
            user_assets_map[key] = asset
        
        # 2. 添加平台币到热门列表（如果不在列表中）
        taker_coin = self.coingecko_service.get_taker_coin_data()
        # 从数据字典读取 TAKER 实时价格
        from services.data_dictionary_service import DataDictionaryService
        taker_price = await DataDictionaryService().get_data_dictionary_value(
            session=session,
            name="TAKER_CURRENT_PRICE",
            default=Decimal("1"),
        )
        taker_coin["current_price"] = float(round(taker_price, 4))
        has_taker = any(coin["symbol"] == "TAKER" for coin in top_coins)
        if not has_taker:
            # 将平台币插入到列表开头
            top_coins.insert(0, taker_coin)
        
        # 3. 合并数据
        asset_responses = []
        total_balance_usdt = Decimal("0")
        
        # 处理热门币种
        for coin in top_coins:
            symbol = coin["symbol"]
            chain_id, token_address = self.coingecko_service.map_symbol_to_chain(symbol)
            
            # 查找用户是否持有该币种
            key = (chain_id, symbol)
            user_balance = user_assets_map.get(key)
            
            if user_balance:
                # 用户持有该币种，使用真实余额
                balance = user_balance.balance
                frozen_balance = user_balance.frozen_balance
                available_balance = balance - frozen_balance
                
                # 计算 USDT 价值
                current_price = Decimal(str(coin["current_price"]))
                balance_usdt = balance * current_price
                
                asset_responses.append(AssetResponse(
                    chain_id=chain_id,
                    token_symbol=symbol,
                    token_address=token_address,
                    balance=str(balance),
                    frozen_balance=str(frozen_balance),
                    available_balance=str(available_balance),
                    balance_usdt=str(balance_usdt),
                    icon=coin["image"],
                    current_price=coin["current_price"],
                    price_change_24h=coin.get("price_change_percentage_24h") or 0.0
                ))

                total_balance_usdt += balance_usdt

                # 从映射中移除已处理的资产
                user_assets_map.pop(key, None)
            else:
                # 用户未持有该币种，显示余额为 0
                asset_responses.append(AssetResponse(
                    chain_id=chain_id,
                    token_symbol=symbol,
                    token_address=token_address,
                    balance="0",
                    frozen_balance="0",
                    available_balance="0",
                    balance_usdt="0",
                    icon=coin["image"],
                    current_price=coin["current_price"],
                    price_change_24h=coin.get("price_change_percentage_24h") or 0.0
                ))
        
        # 4. 添加用户持有但不在热门列表中的资产
        for asset in user_assets_map.values():
            available_balance = asset.balance - asset.frozen_balance
            
            # 对于不在热门列表中的币种，价格设为 0（无法获取价格）
            asset_responses.append(AssetResponse(
                chain_id=asset.chain_id,
                token_symbol=asset.token_symbol,
                token_address=asset.token_address,
                balance=str(asset.balance),
                frozen_balance=str(asset.frozen_balance),
                available_balance=str(available_balance),
                balance_usdt="0",  # 无价格信息
                icon="",  # 无图标
                current_price=0.0,
                price_change_24h=0.0
            ))
        
        logger.info(
            f"用户 {user_id} 资产合并完成：{len(asset_responses)} 个币种，"
            f"总价值 {total_balance_usdt} USDT"
        )
        
        # 返回 UserAssetsResponse 对象
        return UserAssetsResponse(
            total_balance_usdt=str(total_balance_usdt),
            assets=asset_responses
        )

    async def add_user_balance(
        self,
        user_id: int,
        chain_id: int,
        token_symbol: str,
        trade_item: int,
        title: str,
        amount: Decimal,
        source_id: int,
        session: AsyncSession
    ) -> UserBalance:
        """
        增加用户余额
        
        Args:
            user_id: 用户 ID
            chain_id: 链 ID
            token_symbol: 代币符号
            trade_item: 交易项目
            title: 交易标题
            amount: 增加的金额（必须为正数）
            source_id: 交易来源 ID
            session: 数据库会话
        
        Returns:
            UserBalance: 更新后的余额记录
        
        Raises:
            ValueError: 如果增加的金额小于等于0
        """
        if amount <= 0:
            raise ValueError(f"增加的金额必须大于0，当前值：{amount}")
        
        # 获取余额记录
        balance = await self.get_or_create_balance(
            user_id, chain_id, token_symbol, None, session
        )
        
        # 更新余额
        before_balance = balance.balance
        balance.balance += amount
        await session.flush()
        await session.refresh(balance)

        # 记录用户余额日志
        user_balance_log = UserBalanceLog(
            user_id=user_id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            trade_type=Constants.TRADE_TYPE["INCOME"],  # 交易类型: 0->收入
            trade_item=trade_item,
            value=amount,
            before_balance=before_balance,
            after_balance=balance.balance,
            title=title,
            note="",
            source_id=source_id
        )
        session.add(user_balance_log)
        await session.flush()
        await session.refresh(user_balance_log)

        return balance

    async def deduct_user_balance(
        self,
        user_id: int,
        chain_id: int,
        token_symbol: str,
        trade_item: int,
        title: str,
        amount: Decimal,
        source_id: int,
        session: AsyncSession
    ) -> UserBalance:
        """
        减少用户余额
        
        Args:
            user_id: 用户 ID
            chain_id: 链 ID
            token_symbol: 代币符号
            trade_item: 交易项目
            title: 交易标题
            amount: 减少的金额（必须为正数）
            source_id: 交易来源 ID
            session: 数据库会话
        
        Returns:
            UserBalance: 更新后的余额记录
        
        Raises:
            ValueError: 如果减少的金额小于等于0
        """
        if amount <= 0:
            raise ValueError(f"减少的金额必须大于0，当前值：{amount}")
        
        # 获取余额记录
        balance = await self.get_or_create_balance(
            user_id, chain_id, token_symbol, None, session
        )
        
        # 更新余额
        before_balance = balance.balance
        balance.balance -= amount
        await session.flush()
        await session.refresh(balance)

        # 记录用户余额日志
        user_balance_log = UserBalanceLog(
            user_id=user_id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            trade_type=Constants.TRADE_TYPE["EXPENSE"],  # 交易类型: 1->支出
            trade_item=trade_item,
            value=amount,
            before_balance=before_balance,
            after_balance=balance.balance,
            title=title,
            note="",
            source_id=source_id
        )
        session.add(user_balance_log)
        await session.flush()
        await session.refresh(user_balance_log)

        return balance