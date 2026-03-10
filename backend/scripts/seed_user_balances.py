"""
用户余额种子数据脚本

为测试用户添加 TAKER 余额和多链资产示例数据
"""
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from models.user import User
from models.user_balance import UserBalance


async def create_test_users(session: AsyncSession) -> list[User]:
    """
    创建测试用户
    
    Args:
        session: 数据库会话
        
    Returns:
        list[User]: 创建的测试用户列表
    """
    test_users_data = [
        {"wallet_address": "0x1111111111111111111111111111111111111111", "user_level": 0},
        {"wallet_address": "0x2222222222222222222222222222222222222222", "user_level": 1},
        {"wallet_address": "0x3333333333333333333333333333333333333333", "user_level": 2},
    ]
    
    users = []
    for user_data in test_users_data:
        # 检查用户是否已存在
        result = await session.execute(
            select(User).where(User.wallet_address == user_data["wallet_address"])
        )
        existing_user = result.scalar_one_or_none()
        
        if existing_user:
            print(f"用户已存在: {user_data['wallet_address']}")
            users.append(existing_user)
        else:
            user = User(**user_data)
            session.add(user)
            users.append(user)
            print(f"创建用户: {user_data['wallet_address']}")
    
    await session.flush()
    return users


async def add_taker_balances(session: AsyncSession, users: list[User]) -> None:
    """
    为测试用户添加 TAKER 平台币余额
    
    Args:
        session: 数据库会话
        users: 用户列表
    """
    taker_balances_data = [
        {"user": users[0], "balance": Decimal("1000.500000000000000000"), "frozen_balance": Decimal("0")},
        {"user": users[1], "balance": Decimal("5000.250000000000000000"), "frozen_balance": Decimal("100.000000000000000000")},
        {"user": users[2], "balance": Decimal("10000.000000000000000000"), "frozen_balance": Decimal("500.000000000000000000")},
    ]
    
    for data in taker_balances_data:
        user = data["user"]
        
        # 检查余额记录是否已存在
        result = await session.execute(
            select(UserBalance).where(
                UserBalance.user_id == user.id,
                UserBalance.chain_id == 0,
                UserBalance.token_symbol == "TAKER"
            )
        )
        existing_balance = result.scalar_one_or_none()
        
        if existing_balance:
            print(f"TAKER 余额已存在: 用户 {user.wallet_address}")
        else:
            balance = UserBalance(
                user_id=user.id,
                chain_id=0,  # 平台内部
                token_symbol="TAKER",
                token_address=None,  # 平台币无合约地址
                balance=data["balance"],
                frozen_balance=data["frozen_balance"]
            )
            session.add(balance)
            print(f"添加 TAKER 余额: 用户 {user.wallet_address}, 余额 {data['balance']}")


async def add_multichain_assets(session: AsyncSession, users: list[User]) -> None:
    """
    为测试用户添加多链资产示例数据
    
    Args:
        session: 数据库会话
        users: 用户列表
    """
    # 多链资产数据
    multichain_assets_data = [
        # 用户 1 的资产
        {
            "user": users[0],
            "assets": [
                # Ethereum 资产
                {
                    "chain_id": 1,
                    "token_symbol": "ETH",
                    "token_address": "0x0",  # Native token
                    "balance": Decimal("2.500000000000000000"),
                    "frozen_balance": Decimal("0.100000000000000000")
                },
                {
                    "chain_id": 1,
                    "token_symbol": "USDT",
                    "token_address": "0xdac17f958d2ee523a2206206994597c13d831ec7",
                    "balance": Decimal("500.250000000000000000"),
                    "frozen_balance": Decimal("50.000000000000000000")
                },
                # BSC 资产
                {
                    "chain_id": 56,
                    "token_symbol": "BNB",
                    "token_address": "0x0",  # Native token
                    "balance": Decimal("10.000000000000000000"),
                    "frozen_balance": Decimal("0")
                },
            ]
        },
        # 用户 2 的资产
        {
            "user": users[1],
            "assets": [
                # Ethereum 资产
                {
                    "chain_id": 1,
                    "token_symbol": "ETH",
                    "token_address": "0x0",
                    "balance": Decimal("5.000000000000000000"),
                    "frozen_balance": Decimal("0")
                },
                {
                    "chain_id": 1,
                    "token_symbol": "USDC",
                    "token_address": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
                    "balance": Decimal("1000.000000000000000000"),
                    "frozen_balance": Decimal("0")
                },
                # Polygon 资产
                {
                    "chain_id": 137,
                    "token_symbol": "MATIC",
                    "token_address": "0x0",
                    "balance": Decimal("1000.000000000000000000"),
                    "frozen_balance": Decimal("100.000000000000000000")
                },
                # Arbitrum 资产
                {
                    "chain_id": 42161,
                    "token_symbol": "ETH",
                    "token_address": "0x0",
                    "balance": Decimal("1.500000000000000000"),
                    "frozen_balance": Decimal("0")
                },
            ]
        },
        # 用户 3 的资产
        {
            "user": users[2],
            "assets": [
                # Ethereum 资产
                {
                    "chain_id": 1,
                    "token_symbol": "ETH",
                    "token_address": "0x0",
                    "balance": Decimal("10.000000000000000000"),
                    "frozen_balance": Decimal("1.000000000000000000")
                },
                {
                    "chain_id": 1,
                    "token_symbol": "USDT",
                    "token_address": "0xdac17f958d2ee523a2206206994597c13d831ec7",
                    "balance": Decimal("2000.000000000000000000"),
                    "frozen_balance": Decimal("0")
                },
                # Optimism 资产
                {
                    "chain_id": 10,
                    "token_symbol": "ETH",
                    "token_address": "0x0",
                    "balance": Decimal("3.000000000000000000"),
                    "frozen_balance": Decimal("0")
                },
                # BSC 资产
                {
                    "chain_id": 56,
                    "token_symbol": "BNB",
                    "token_address": "0x0",
                    "balance": Decimal("20.000000000000000000"),
                    "frozen_balance": Decimal("2.000000000000000000")
                },
                {
                    "chain_id": 56,
                    "token_symbol": "USDT",
                    "token_address": "0x55d398326f99059ff775485246999027b3197955",
                    "balance": Decimal("5000.000000000000000000"),
                    "frozen_balance": Decimal("0")
                },
            ]
        },
    ]
    
    for user_data in multichain_assets_data:
        user = user_data["user"]
        
        for asset_data in user_data["assets"]:
            # 检查余额记录是否已存在
            result = await session.execute(
                select(UserBalance).where(
                    UserBalance.user_id == user.id,
                    UserBalance.chain_id == asset_data["chain_id"],
                    UserBalance.token_symbol == asset_data["token_symbol"],
                    UserBalance.token_address == asset_data["token_address"]
                )
            )
            existing_balance = result.scalar_one_or_none()
            
            if existing_balance:
                print(
                    f"资产已存在: 用户 {user.wallet_address}, "
                    f"链 {asset_data['chain_id']}, "
                    f"代币 {asset_data['token_symbol']}"
                )
            else:
                balance = UserBalance(
                    user_id=user.id,
                    chain_id=asset_data["chain_id"],
                    token_symbol=asset_data["token_symbol"],
                    token_address=asset_data["token_address"],
                    balance=asset_data["balance"],
                    frozen_balance=asset_data["frozen_balance"]
                )
                session.add(balance)
                print(
                    f"添加资产: 用户 {user.wallet_address}, "
                    f"链 {asset_data['chain_id']}, "
                    f"代币 {asset_data['token_symbol']}, "
                    f"余额 {asset_data['balance']}"
                )


async def seed_user_balances() -> None:
    """
    执行种子数据填充
    """
    print("开始填充用户余额种子数据...")
    
    async with AsyncSessionLocal() as session:
        try:
            # 1. 创建测试用户
            print("\n=== 创建测试用户 ===")
            users = await create_test_users(session)
            
            # 2. 添加 TAKER 平台币余额
            print("\n=== 添加 TAKER 平台币余额 ===")
            await add_taker_balances(session, users)
            
            # 3. 添加多链资产
            print("\n=== 添加多链资产 ===")
            await add_multichain_assets(session, users)
            
            # 提交事务
            await session.commit()
            print("\n✅ 种子数据填充成功！")
            
        except Exception as e:
            await session.rollback()
            print(f"\n❌ 种子数据填充失败: {e}")
            raise


if __name__ == "__main__":
    asyncio.run(seed_user_balances())
