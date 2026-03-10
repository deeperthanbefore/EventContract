#!/usr/bin/env python3
"""
算力等级从 L0 升级到 L9 的完整脚本

按完整二叉树结构创建 1022 个子用户，加上主用户共 1023 人。
全程通过 handle_purchase_fund（理财入金）触发，不产生任何交易订单。

算力条件（对应图片）：
  L1: 个人>=100,   直推分支>=2, 团队>=2,000,000
  L2: 个人>=1000,  2分支达L1,   团队>=10,000
  L3: 个人>=1000,  2分支达L2,   团队>=50,000
  L4: 个人>=3000,  2分支达L3,   团队>=150,000
  L5: 个人>=3000,  2分支达L4,   团队>=500,000
  L6: 个人>=5000,  2分支达L5,   团队>=1,500,000
  L7: 个人>=10000, 2分支达L6,   团队>=5,000,000
  L8: 个人>=10000, 2分支达L7,   团队>=15,000,000
  L9: 个人>=30000, 2分支达L8,   团队>=50,000,000

每人投资 62500 USDT = 62500 算力，满足所有条件：
  个人算力 62500 >= L9 要求 30000
  主用户团队 1022×62500=63,875,000 >= L9 要求 50,000,000

树结构（深度 → 目标算力等级）：
  深度 0 (主用户):   目标 L9   1 人
  深度 1:            目标 L8   2 人
  深度 2:            目标 L7   4 人
  深度 3:            目标 L6   8 人
  深度 4:            目标 L5  16 人
  深度 5:            目标 L4  32 人
  深度 6:            目标 L3  64 人
  深度 7:            目标 L2 128 人
  深度 8:            目标 L1 256 人
  深度 9 (叶子):     L0 有效  512 人
  ─────────────────────────────────
  合计                        1023 人

处理顺序：自下而上（叶子 → 根），确保每层投资时子树已就绪。

用法（在 backend 容器内）：
  python scripts/upgrade_power_l0_to_l9.py <wallet_address>
"""

import asyncio
import random
import string
import sys

sys.path.insert(0, "/app")

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from models.power_level_params import PowerLevelParams
from models.power_params import PowerParams
from models.team_path import TeamPath
from models.user import User
from models.user_investment import UserInvestment
from models.user_power_wallet import UserPowerWallet
from services.distribution_handle_service import DistributionHandleService

DB_URL = "postgresql+asyncpg://postgres:LqGTOJFgQZScilFZSjFJlsGekJMgtroI@yamabiko.proxy.rlwy.net:13056/railway"

INVEST_AMOUNT = Decimal("62500")  # 每人投资金额（即算力值，满足所有等级条件）
TREE_DEPTH    = 9                  # 二叉树深度（叶子层深度）


# ─── 工具函数 ────────────────────────────────────────────

def rand_wallet() -> str:
    return "0x" + "".join(random.choices("0123456789abcdef", k=40))


def rand_code() -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=8))


# ─── 参数初始化 ──────────────────────────────────────────

async def ensure_power_level_params(session: AsyncSession):
    """创建/更新 PowerLevelParams L1-L9（对应图片中的算力等级升级条件）"""
    # (level, requisite_one=个人算力, requisite_two=直推分支数, requisite_three=团队算力, reward_ratio=极差收益%)
    PARAMS = [
        (1,  "100",   "2", "2000",       Decimal("10")),
        (2,  "1000",  "2", "10000",      Decimal("18")),
        (3,  "1000",  "2", "50000",      Decimal("25")),
        (4,  "3000",  "2", "150000",     Decimal("35")),
        (5,  "3000",  "2", "500000",     Decimal("42")),
        (6,  "5000",  "2", "1500000",    Decimal("50")),
        (7,  "10000", "2", "5000000",    Decimal("56")),
        (8,  "10000", "2", "15000000",   Decimal("66")),
        (9,  "30000", "2", "50000000",   Decimal("75")),
    ]
    for level, req1, req2, req3, ratio in PARAMS:
        result = await session.execute(
            select(PowerLevelParams).where(PowerLevelParams.level == level)
        )
        existing = result.scalar_one_or_none()
        if existing:
            existing.requisite_one   = req1
            existing.requisite_two   = req2
            existing.requisite_three = req3
            existing.reward_ratio    = ratio
        else:
            session.add(PowerLevelParams(
                level=level,
                requisite_one=req1,
                requisite_two=req2,
                requisite_three=req3,
                reward_ratio=ratio,
            ))
    await session.commit()
    print("✓ PowerLevelParams L1-L9 已就绪（按图片实际条件）")


async def ensure_power_params(session: AsyncSession):
    """创建兜底 PowerParams（所有金额 ratio=1）"""
    result = await session.execute(
        select(PowerParams).where(PowerParams.delete_status == 0)
    )
    if not result.scalars().first():
        session.add(PowerParams(
            start_amount=Decimal("0"),
            end_amount=Decimal("999999999"),
            ratio=Decimal("1"),
            delete_status=0,
        ))
        await session.commit()
        print("✓ PowerParams (catch-all ratio=1) 已就绪")


# ─── 用户 & 关系创建 ─────────────────────────────────────

async def create_user_with_path(
    session: AsyncSession,
    parent_id: int,
    ancestors: list[int],   # 从根到直接父级的顺序
) -> User:
    user = User(
        wallet_address=rand_wallet(),
        user_level=0,
        referrer_id=parent_id,
        referrer_code=rand_code(),
    )
    session.add(user)
    await session.flush()

    # all_parent_id 格式：/root/.../direct_parent/（根节点在前）
    # update_power_level 分支检测依赖此顺序，不可 reversed
    all_parent_id = "/" + "/".join(str(a) for a in ancestors) + "/"
    session.add(TeamPath(
        user_id=user.id,
        parent_id=parent_id,
        all_parent_id=all_parent_id,
    ))
    await session.flush()
    await session.refresh(user)
    return user


async def invest(
    session: AsyncSession,
    svc: DistributionHandleService,
    user_id: int,
    amount: Decimal,
    label: str,
):
    """创建 UserInvestment 并调用 handle_purchase_fund"""
    inv = UserInvestment(
        user_id=user_id,
        amount=amount,
        usdt_quantity=amount,
        token_quantity=amount,
        power_ratio=Decimal("0"),
        power_value=Decimal("0"),
        source_type=1,   # 1=保险赔付，跳过链上 hash 校验
        hash=None,
        status=0,
    )
    session.add(inv)
    await session.flush()
    await session.refresh(inv)

    await svc.handle_purchase_fund(session, inv.id)
    await session.commit()
    print(f"  {label}")


# ─── 主流程 ──────────────────────────────────────────────

async def main():
    if len(sys.argv) < 2:
        print("用法: python scripts/upgrade_power_l0_to_l9.py <wallet_address>")
        sys.exit(1)

    wallet = sys.argv[1]

    print("=" * 65)
    print(f"目标钱包: {wallet}")
    print(f"目标算力等级: L9")
    print(f"树深度: {TREE_DEPTH}，预计创建用户: {2 ** (TREE_DEPTH + 1) - 1} 人")
    print("=" * 65)

    engine = create_async_engine(DB_URL, echo=False)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    svc = DistributionHandleService()

    async with session_maker() as session:
        # 1. 参数初始化
        await ensure_power_level_params(session)
        await ensure_power_params(session)

        # 2. 找到主用户
        result = await session.execute(
            select(User).where(User.wallet_address.ilike(wallet))
        )
        main_user = result.scalar_one_or_none()
        if not main_user:
            print("❌ 未找到主用户")
            return

        # 确保主用户有 TeamPath
        tp = await session.execute(
            select(TeamPath).where(TeamPath.user_id == main_user.id)
        )
        if not tp.scalar_one_or_none():
            session.add(TeamPath(
                user_id=main_user.id,
                parent_id=main_user.id,
                all_parent_id="/",
            ))
            await session.commit()

        print(f"\n主用户: id={main_user.id}, 当前算力 level={0}")

        # 3. 自上而下建树（创建所有用户和 TeamPath）
        #    users_by_depth[d] = [(user_id, ancestors), ...]
        print(f"\n── 第一阶段：建树（共 {2**(TREE_DEPTH+1)-2} 个子用户）──")


        users_by_depth: dict[int, list[tuple[int, list[int]]]] = {
            0: [(main_user.id, [])]
        }

        total_created = 0
        for depth in range(1, TREE_DEPTH + 1):
            users_by_depth[depth] = []
            for parent_id, parent_ancestors in users_by_depth[depth - 1]:
                ancestors = parent_ancestors + [parent_id]
                for _ in range(2):
                    child = await create_user_with_path(session, parent_id, ancestors)
                    users_by_depth[depth].append((child.id, ancestors))
                    total_created += 1

            await session.commit()
            print(f"  深度 {depth:2d}：创建 {len(users_by_depth[depth]):4d} 个用户"
                  f"（累计 {total_created}）")

        print(f"\n✓ 建树完成，共创建 {total_created} 个子用户")

        # 4. 自下而上投资（叶子 → 根）
        print(f"\n── 第二阶段：自下而上投资（共 {total_created + 1} 笔）──")

        for depth in range(TREE_DEPTH, -1, -1):
            users_at_depth = users_by_depth[depth]
            target_level = TREE_DEPTH - depth  # 深度 9→L0, 深度 8→L1, ..., 深度 0→L9

            print(f"\n  深度 {depth:2d}（目标 L{target_level}）"
                  f"，共 {len(users_at_depth)} 人投资 {INVEST_AMOUNT}：")

            for idx, (uid, _) in enumerate(users_at_depth, 1):
                label = (
                    f"id={uid:<8} 深度{depth} [{idx}/{len(users_at_depth)}]"
                    if depth < TREE_DEPTH
                    else f"id={uid:<8} 叶子    [{idx}/{len(users_at_depth)}]"
                )
                await invest(session, svc, uid, INVEST_AMOUNT, label)

        # 5. 主用户投资
        print(f"\n  深度  0（目标 L9），主用户投资：")
        await invest(session, svc, main_user.id, INVEST_AMOUNT, f"id={main_user.id:<8} 主用户")

        # 6. 查看结果
        await session.refresh(main_user)
        wallet_result = await session.execute(
            select(UserPowerWallet).where(UserPowerWallet.user_id == main_user.id)
        )
        pw = wallet_result.scalar_one_or_none()

        print("\n" + "=" * 65)
        print("✓ 完成！主用户最终算力状态：")
        print(f"  power level  = {pw.level if pw else 'N/A'}")
        print(f"  power value  = {pw.value if pw else 'N/A'}")
        print(f"  effective    = {pw.effective_status if pw else 'N/A'}")
        print("=" * 65)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
