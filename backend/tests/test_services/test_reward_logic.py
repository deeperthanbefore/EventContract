"""
升级 / 极差奖励 / 平级超越奖励 全面测试

根据规则表：
| 等级 | 个人算力 | 团队总算力  | 极差收益 |
|------|---------|-----------|---------|
| L1   | ≥ 100   | ≥ 2,000   | 10%     |
| L2   | ≥ 1,000 | ≥ 10,000  | 18%     |
| L3   | ≥ 1,000 | ≥ 50,000  | 25%     |
| L4   | ≥ 3,000 | ≥ 150,000 | 35%     |
| L5   | ≥ 3,000 | ≥ 500,000 | 42%     |
| L6   | ≥ 5,000 | ≥ 1,500,000 | 50%  |
| L7   | ≥ 10,000| ≥ 5,000,000 | 56%  |
| L8   | ≥ 10,000| ≥ 15,000,000 | 66% |
| L9   | ≥ 30,000| ≥ 50,000,000 | 75% |

平级/超越：L4+ 触发，向上找等级≥触发者等级的祖先，最多三代 5%/3%/2%。

运行方式：
  # 全部测试
  docker-compose run --rm backend python -m pytest tests/test_services/test_reward_logic.py -v -s

  # 查看详细报错
  docker-compose run --rm backend python -m pytest tests/test_services/test_reward_logic.py -v -s --tb=short

  # 只跑某一类
  docker-compose run --rm backend python -m pytest tests/test_services/test_reward_logic.py::TestLevelUpgrade -v -s
  docker-compose run --rm backend python -m pytest tests/test_services/test_reward_logic.py::TestTeamLevelDiffReward -v -s
  docker-compose run --rm backend python -m pytest tests/test_services/test_reward_logic.py::TestFlatAndSurpassReward -v -s
  docker-compose run --rm backend python -m pytest tests/test_services/test_reward_logic.py::TestCombinedScenarios -v -s
"""
import pytest
import pytest_asyncio
from decimal import Decimal
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

import sys
sys.path.insert(0, '/app')

from models.user import User
from models.team_path import TeamPath
from models.user_statistics import UserStatistics
from models.team_level_param import TeamLevelParam
from models.user_balance_log import UserBalanceLog
from services.distribution_handle_service import DistributionHandleService
from utils.constants import Constants

# ──────────────────────────────────────────────
# 常量
# ──────────────────────────────────────────────
# 九个等级参数：(level, personal_threshold, team_threshold, reward_ratio)
LEVEL_PARAMS = [
    (1,  "100",    "2000",       Decimal("10")),
    (2,  "1000",   "10000",      Decimal("18")),
    (3,  "1000",   "50000",      Decimal("25")),
    (4,  "3000",   "150000",     Decimal("35")),
    (5,  "3000",   "500000",     Decimal("42")),
    (6,  "5000",   "1500000",    Decimal("50")),
    (7,  "10000",  "5000000",    Decimal("56")),
    (8,  "10000",  "15000000",   Decimal("66")),
    (9,  "30000",  "50000000",   Decimal("75")),
]

PERCENT = Decimal("0.01")  # reward_ratio 的单位是"百分比"


# ──────────────────────────────────────────────
# 辅助函数
# ──────────────────────────────────────────────
async def create_team_level_params(session: AsyncSession):
    """向数据库插入全部九个等级参数"""
    for level, p, t, ratio in LEVEL_PARAMS:
        param = TeamLevelParam(
            level=level,
            requisite=f"{p},{t}",
            reward_ratio=ratio,
        )
        session.add(param)
    await session.commit()


async def make_user(session: AsyncSession, wallet_suffix: str, user_level: int = 0) -> User:
    """创建用户并提交"""
    user = User(
        wallet_address=f"0x{wallet_suffix.zfill(40)}",
        user_level=user_level,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def make_statistics(
    session: AsyncSession,
    user_id: int,
    personal: str = "0.000000",
    team: str = "0.000000",
):
    """为用户创建统计记录"""
    stat = UserStatistics(
        user_id=user_id,
        direct_count=0,
        indirect_count=0,
        team_count=0,
        personal_value=personal,
        team_value=team,
    )
    session.add(stat)
    await session.commit()
    return stat


async def make_chain(session: AsyncSession, levels: list[int]) -> list[User]:
    """
    按 levels 列表创建从根到叶的用户链。
    levels[0] 是链顶（根），levels[-1] 是最底层（下单者）。
    返回用户列表，顺序同 levels。
    """
    users = []
    for i, lvl in enumerate(levels):
        suffix = f"chain{i}"
        u = await make_user(session, suffix, lvl)
        users.append(u)

    # 构建 TeamPath：all_parent_id 从直接上级到根
    for i, u in enumerate(users):
        ancestors = users[:i]          # 从根到直接父级
        if ancestors:
            parent_id = ancestors[-1].id
            # all_parent_id 格式："/直接父/祖父/.../根/"
            all_parent_id = "/" + "/".join(str(a.id) for a in reversed(ancestors)) + "/"
        else:
            # 链顶用户：parent_id 用自身 ID（NOT NULL，无外键约束）
            parent_id = u.id
            all_parent_id = "/"
        tp = TeamPath(
            user_id=u.id,
            parent_id=parent_id,
            all_parent_id=all_parent_id,
        )
        session.add(tp)
    await session.commit()
    return users


async def get_balance_logs(
    session: AsyncSession,
    user_id: int,
    trade_item: int,
) -> list[UserBalanceLog]:
    """查询某用户特定 trade_item 的余额日志"""
    result = await session.execute(
        select(UserBalanceLog).where(
            UserBalanceLog.user_id == user_id,
            UserBalanceLog.trade_item == trade_item,
        )
    )
    return result.scalars().all()


async def get_total_reward(
    session: AsyncSession,
    user_id: int,
    trade_item: int,
) -> Decimal:
    """返回某用户特定 trade_item 的奖励总金额"""
    logs = await get_balance_logs(session, user_id, trade_item)
    return sum((log.value for log in logs), Decimal("0"))



# ──────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────
@pytest.fixture
def svc():
    return DistributionHandleService()


# ══════════════════════════════════════════════
# 一、升级逻辑
# ══════════════════════════════════════════════
class TestLevelUpgrade:
    """测试 update_team_level —— 九个等级的边界条件"""

    @pytest.mark.asyncio
    async def test_no_stats_stays_level0(self, svc, test_session):
        """没有统计记录时，用户保持 L0"""
        await create_team_level_params(test_session)
        user = await make_user(test_session, "u01", 0)
        await svc.update_team_level(test_session, user)
        assert user.user_level == 0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("level,personal,team", [
        (1,  "100",    "2000"),
        (2,  "1000",   "10000"),
        (3,  "1000",   "50000"),
        (4,  "3000",   "150000"),
        (5,  "3000",   "500000"),
        (6,  "5000",   "1500000"),
        (7,  "10000",  "5000000"),
        (8,  "10000",  "15000000"),
        (9,  "30000",  "50000000"),
    ])
    async def test_exact_threshold_upgrades(self, svc, test_session, level, personal, team):
        """恰好满足阈值时，应升到对应等级"""
        await create_team_level_params(test_session)
        user = await make_user(test_session, f"u{level}exact", 0)
        await make_statistics(test_session, user.id, personal, team)
        await svc.update_team_level(test_session, user)
        assert user.user_level == level, f"L{level}: personal={personal}, team={team}"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("level,personal,team", [
        (1,  "99.999999",  "2000"),
        (1,  "100",        "1999.999999"),
        (4,  "2999.999999","150000"),
        (4,  "3000",       "149999.999999"),
        (9,  "29999.999999","50000000"),
        (9,  "30000",      "49999999.999999"),
    ])
    async def test_below_threshold_no_upgrade(self, svc, test_session, level, personal, team):
        """低于阈值时不应升到该等级"""
        await create_team_level_params(test_session)
        user = await make_user(test_session, f"u{level}below", 0)
        await make_statistics(test_session, user.id, personal, team)
        await svc.update_team_level(test_session, user)
        assert user.user_level < level, f"L{level}: personal={personal}, team={team}"

    @pytest.mark.asyncio
    async def test_highest_level_wins(self, svc, test_session):
        """满足多个等级时取最高"""
        await create_team_level_params(test_session)
        user = await make_user(test_session, "uhighest", 0)
        # 满足 L5 条件
        await make_statistics(test_session, user.id, "3000", "500000")
        await svc.update_team_level(test_session, user)
        assert user.user_level == 5

    @pytest.mark.asyncio
    async def test_no_degradation_with_protection(self, svc, test_session):
        """user_level_type=1 时不允许降级"""
        await create_team_level_params(test_session)
        user = await make_user(test_session, "uprot", 0)
        user.user_level = 3
        user.user_level_type = 1  # 保护等级
        # 统计不满足 L3
        await make_statistics(test_session, user.id, "100", "2000")
        await svc.update_team_level(test_session, user)
        # 应该停留在 L3（因为只满足 L1，但有保护）
        assert user.user_level == 3

    @pytest.mark.asyncio
    async def test_degradation_without_protection(self, svc, test_session):
        """没有保护时，业绩下滑会导致降级"""
        await create_team_level_params(test_session)
        user = await make_user(test_session, "udegrade", 0)
        user.user_level = 3
        user.user_level_type = 0  # 无保护
        # 只满足 L1
        await make_statistics(test_session, user.id, "100", "2000")
        await svc.update_team_level(test_session, user)
        assert user.user_level == 1


# ══════════════════════════════════════════════
# 二、极差奖励
# ══════════════════════════════════════════════
class TestTeamLevelDiffReward:
    """测试 compute_team_reward / compute_level_reward 的极差计算"""

    @pytest.mark.asyncio
    async def test_no_ancestor_no_reward(self, svc, test_session):
        """上级均为 L0 时，无极差奖励"""
        await create_team_level_params(test_session)
        # 链：A(L0) → B(L0) → target(L0)
        users = await make_chain(test_session, [0, 0, 0])
        target = users[-1]

        await svc.compute_team_reward(test_session, target.id, Decimal("1000"), 999)

        for u in users[:-1]:
            total = await get_total_reward(test_session, u.id, Constants.TRADE_ITEM["TEAM_REWARD"])
            assert total == Decimal("0"), f"用户 {u.id} 不应获得奖励"

    @pytest.mark.asyncio
    async def test_single_l1_ancestor(self, svc, test_session):
        """单个 L1 上级：获得 10% * base_amount"""
        await create_team_level_params(test_session)
        # 链：A(L1) → target(L0)
        users = await make_chain(test_session, [1, 0])
        a, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        reward_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        expected = Decimal("10") * PERCENT * base  # 10%
        assert reward_a == expected, f"L1 应得 {expected}，实得 {reward_a}"

    @pytest.mark.asyncio
    async def test_l1_then_l2_diff_reward(self, svc, test_session):
        """L1 上级 + L2 更高级：L1 得10%，L2 得差值(18%-10%)=8%"""
        await create_team_level_params(test_session)
        # 链：A(L2) → B(L1) → target(L0)
        users = await make_chain(test_session, [2, 1, 0])
        a, b, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        reward_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        reward_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])

        assert reward_b == Decimal("10") * PERCENT * base, f"L1 应得10%，实得 {reward_b}"
        assert reward_a == Decimal("8") * PERCENT * base,  f"L2 应得(18-10)%=8%，实得 {reward_a}"

    @pytest.mark.asyncio
    async def test_l2_no_l1_below_gets_full(self, svc, test_session):
        """L2 直接在下单者上方（无 L1 中间），获得 18% 全额（range_reward=None）"""
        await create_team_level_params(test_session)
        # 链：A(L2) → target(L0)
        users = await make_chain(test_session, [2, 0])
        a, target = users

        base = Decimal("500")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        reward_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        assert reward_a == Decimal("18") * PERCENT * base

    @pytest.mark.asyncio
    async def test_l1_l2_l3_diff_chain(self, svc, test_session):
        """L1→L2→L3 完整三级极差"""
        await create_team_level_params(test_session)
        # 链：A(L3) → B(L2) → C(L1) → target(L0)
        users = await make_chain(test_session, [3, 2, 1, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        rc = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        rb = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        ra = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])

        assert rc == Decimal("10") * PERCENT * base, f"L1 应得10%，实得 {rc}"
        assert rb == Decimal("8")  * PERCENT * base, f"L2 应得8%，实得 {rb}"
        assert ra == Decimal("7")  * PERCENT * base, f"L3 应得(25-18)%=7%，实得 {ra}"

    @pytest.mark.asyncio
    async def test_l1_l3_skip_l2(self, svc, test_session):
        """L1 与 L3 之间无 L2：L1 得10%，L3 得(25-10)%=15%"""
        await create_team_level_params(test_session)
        # 链：A(L3) → B(L0) → C(L1) → target(L0)
        users = await make_chain(test_session, [3, 0, 1, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        rc = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        rb = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        ra = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])

        assert rc == Decimal("10") * PERCENT * base
        assert rb == Decimal("0")
        assert ra == Decimal("15") * PERCENT * base

    @pytest.mark.asyncio
    async def test_full_l1_to_l4_chain(self, svc, test_session):
        """完整 L1→L2→L3→L4 四级极差，每级只得差值"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L3) → C(L2) → D(L1) → target(L0)
        users = await make_chain(test_session, [4, 3, 2, 1, 0])
        a, b, c, d, target = users

        base = Decimal("2000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        rd = await get_total_reward(test_session, d.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        rc = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        rb = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        ra = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])

        assert rd == Decimal("10") * PERCENT * base  # L1: 10%
        assert rc == Decimal("8")  * PERCENT * base  # L2: 18-10=8%
        assert rb == Decimal("7")  * PERCENT * base  # L3: 25-18=7%
        assert ra == Decimal("10") * PERCENT * base  # L4: 35-25=10%

    @pytest.mark.asyncio
    async def test_same_level_ancestors_no_double_reward(self, svc, test_session):
        """相邻两个相同等级时，第二个因差值为0不得极差奖励"""
        await create_team_level_params(test_session)
        # 链：A(L2) → B(L2) → C(L1) → target(L0)
        users = await make_chain(test_session, [2, 2, 1, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        rc = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        rb = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        ra = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])

        assert rc == Decimal("10") * PERCENT * base   # L1: 10%
        assert rb == Decimal("8")  * PERCENT * base   # 第一个 L2: 8%
        # 第二个 L2 差值为 0，不得极差奖励（但可能通过其他路径得平级奖励）
        assert ra == Decimal("0")


# ══════════════════════════════════════════════
# 三、平级/超越奖励
# ══════════════════════════════════════════════
class TestFlatAndSurpassReward:
    """测试 compute_same_level_bonus —— 平级/超越奖励"""

    @pytest.mark.asyncio
    async def test_l3_trigger_no_flat_reward(self, svc, test_session):
        """L3 被极差奖励时不触发平级奖励（仅 L4+ 触发）"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L3) → target(L0)
        users = await make_chain(test_session, [4, 3, 0])
        a, b, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        # B(L3) 被极差，A 不应从 B 的平级奖励链拿到 5%（因为 L3 不触发平级）
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        # A 只通过极差获得奖励，不从 B 的平级链拿奖励
        assert flat_a == Decimal("0"), f"L3 不触发平级，A 的平级奖励应为0，实得 {flat_a}"

    @pytest.mark.asyncio
    async def test_l4_trigger_single_ancestor_same_level(self, svc, test_session):
        """L4 上级 → 触发平级，其直接上级 L4 得 5%"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L4) → target(L0)
        users = await make_chain(test_session, [4, 4, 0])
        a, b, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        assert flat_a == Decimal("0.05") * base, f"L4→L4平级，A应得5%={Decimal('0.05')*base}，实得{flat_a}"

    @pytest.mark.asyncio
    async def test_l4_trigger_three_generations(self, svc, test_session):
        """L4 触发，向上三代均为 L4：分别得 5% / 3% / 2%"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L4) → C(L4) → D(L4) → target(L0)
        users = await make_chain(test_session, [4, 4, 4, 4, 0])
        a, b, c, d, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_c = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        # D(L4) 被极差奖励 → 触发平级：C得5%，B得3%，A得2%
        assert flat_c == Decimal("0.05") * base, f"一代平级 C 应得5%，实得 {flat_c}"
        assert flat_b == Decimal("0.03") * base, f"二代平级 B 应得3%，实得 {flat_b}"
        assert flat_a == Decimal("0.02") * base, f"三代平级 A 应得2%，实得 {flat_a}"

    @pytest.mark.asyncio
    async def test_l4_trigger_four_ancestors_only_three_rewarded(self, svc, test_session):
        """四代 L4 上级，第四代不得奖励（最多三代）"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L4) → C(L4) → D(L4) → E(L4) → target(L0)
        users = await make_chain(test_session, [4, 4, 4, 4, 4, 0])
        a, b, c, d, e, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        # A 是第四代（对于 E 的平级链），不应得到奖励
        assert flat_a == Decimal("0"), f"第四代不应得奖励，实得 {flat_a}"

    @pytest.mark.asyncio
    async def test_l4_trigger_skip_l0_ancestor(self, svc, test_session):
        """L4 触发，直接上级为 L0（跳过），L0 上方的 L4 仍得第一代 5%"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L0) → C(L4) → target(L0)
        # C 被极差奖励并触发平级；C 的上级链：B(L0) → A(L4)
        # B 不满足 >= L4，跳过；A 满足，得第一代 5%
        users = await make_chain(test_session, [4, 0, 4, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert flat_b == Decimal("0"),          f"L0 不满足平级条件，B应得0，实得{flat_b}"
        assert flat_a == Decimal("0.05") * base, f"A是第一个满足的，应得5%，实得{flat_a}"

    @pytest.mark.asyncio
    async def test_l5_surpass_rewards_l4_trigger(self, svc, test_session):
        """L4 触发，直接上级 L5（超越）：L5 得 5%"""
        await create_team_level_params(test_session)
        # 链：A(L5) → B(L4) → target(L0)
        users = await make_chain(test_session, [5, 4, 0])
        a, b, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        assert flat_a == Decimal("0.05") * base, f"L5 超越 L4，应得5%，实得{flat_a}"

    @pytest.mark.asyncio
    async def test_l4_ancestor_skipped_by_l5_trigger(self, svc, test_session):
        """L5 触发平级，其上级 L4 不满足 min_level=5，被跳过"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L5) → C(L5) → target(L0)
        # C(L5) 被极差奖励并触发平级（min_level=5）
        # C 的上级链：B(L5) → A(L4)
        # B 满足 >= 5，得5%；A 是 L4 < 5，被跳过
        users = await make_chain(test_session, [4, 5, 5, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert flat_b == Decimal("0.05") * base, f"B(L5) 应得5%，实得{flat_b}"
        assert flat_a == Decimal("0"),            f"A(L4) 不满足L5，应得0，实得{flat_a}"

    @pytest.mark.asyncio
    async def test_l5_trigger_l5_l6_ancestors(self, svc, test_session):
        """L5 触发，上级分别是 L5、L6：L5得5%，L6得3%"""
        await create_team_level_params(test_session)
        # 链：A(L6) → B(L5) → C(L5) → target(L0)
        users = await make_chain(test_session, [6, 5, 5, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert flat_b == Decimal("0.05") * base, f"一代平级 B(L5)应得5%，实得{flat_b}"
        assert flat_a == Decimal("0.03") * base, f"二代超越 A(L6)应得3%，实得{flat_a}"

    @pytest.mark.asyncio
    async def test_flat_reward_is_percentage_of_order_amount(self, svc, test_session):
        """验证平级奖励是对下单金额的百分比，而非其他金额"""
        await create_team_level_params(test_session)
        # 链：A(L4) → B(L4) → target(L0)
        users = await make_chain(test_session, [4, 4, 0])
        a, b, target = users

        base = Decimal("3750")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        assert flat_a == Decimal("0.05") * base  # 5% of 3750 = 187.5


# ══════════════════════════════════════════════
# 四、复合场景
# ══════════════════════════════════════════════
class TestCombinedScenarios:
    """极差奖励与平级超越奖励同时存在的复合场景"""

    @pytest.mark.asyncio
    async def test_diff_and_flat_together(self, svc, test_session):
        """
        链：A(L5) → B(L4) → C(L0) → target(L0)

        下单 1000：
        - B(L4) 被极差：得 35% * 1000 = 350
        - B 触发平级（min_level=4）：A(L5)>=4，A 得 5% * 1000 = 50
        - A(L5) 被极差（差值=42-35=7%）：得 70
        - A 触发平级（min_level=5）：A 无上级，无奖励
        """
        await create_team_level_params(test_session)
        users = await make_chain(test_session, [5, 4, 0, 0])
        a, b, c, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        team_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        team_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert team_b == Decimal("35") * PERCENT * base, f"B(L4) 极差应得350，实得{team_b}"
        assert team_a == Decimal("7")  * PERCENT * base, f"A(L5) 极差差值应得70，实得{team_a}"
        assert flat_a == Decimal("0.05") * base,         f"A(L5) 平级应得50，实得{flat_a}"

    @pytest.mark.asyncio
    async def test_multiple_flat_triggers_in_chain(self, svc, test_session):
        """
        链：A(L4) → B(L4) → C(L4) → D(L4) → target(L0)

        D 被极差（35%=350），触发平级：C得5%，B得3%，A得2%
        C 被极差（差值=0），不触发额外极差
        """
        await create_team_level_params(test_session)
        users = await make_chain(test_session, [4, 4, 4, 4, 0])
        a, b, c, d, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        team_d = await get_total_reward(test_session, d.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        flat_c = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert team_d == Decimal("35") * PERCENT * base
        assert flat_c == Decimal("0.05") * base
        assert flat_b == Decimal("0.03") * base
        assert flat_a == Decimal("0.02") * base

    @pytest.mark.asyncio
    async def test_image_example_a_l4_b_l4_c_l5(self, svc, test_session):
        """
        还原图片说明例子：C(L5) 在链顶，A(L4) 居中，B(L4) 是 target 的直接父级。

        链（从根到叶）：C(L5) → A(L4) → B(L4) → target(L0)

        逐步执行：
        1. find_team_user_by_team_level(target, 1) → B(L4)，B 得 35%（全额，无 range_reward）
        2. B(L4) >= 4 → compute_same_level_bonus(B, min_level=4)：
           - A(L4) >= 4 → A 得第1代 5%（FLAT_REWARD）
           - C(L5) >= 4 → C 得第2代 3%（FLAT_REWARD，不影响 team_c）
        3. find_team_user_by_team_level(B, 5) → C(L5) >= 5，C 得极差差值 (42-35)% = 7%
        4. C 触发平级但无上级 → 无额外 flat
        """
        await create_team_level_params(test_session)
        # 链：C(L5) → A(L4) → B(L4) → target(L0)
        users = await make_chain(test_session, [5, 4, 4, 0])
        c, a, b, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        team_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        team_c = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        flat_a_from_b = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        # B(L4) 极差：35%
        assert team_b == Decimal("35") * PERCENT * base
        # C(L5) 极差差值：42-35=7%
        assert team_c == Decimal("7") * PERCENT * base
        # A(L4) 因 B 的平级获得 5%
        assert flat_a_from_b == Decimal("0.05") * base

    @pytest.mark.asyncio
    async def test_zero_base_amount_no_reward(self, svc, test_session):
        """下单金额为 0 时，无任何奖励"""
        await create_team_level_params(test_session)
        users = await make_chain(test_session, [4, 4, 0])
        a, b, target = users

        await svc.compute_team_reward(test_session, target.id, Decimal("0"), 999)

        team_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert team_b == Decimal("0")
        assert flat_a == Decimal("0")

    @pytest.mark.asyncio
    async def test_multiple_orders_accumulate_rewards(self, svc, test_session):
        """多次下单，奖励正确累积"""
        await create_team_level_params(test_session)
        users = await make_chain(test_session, [1, 0])
        a, target = users

        base = Decimal("500")
        # 连续下单两次
        await svc.compute_team_reward(test_session, target.id, base, 1)
        await svc.compute_team_reward(test_session, target.id, base, 2)

        total = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["TEAM_REWARD"])
        expected = Decimal("10") * PERCENT * base * 2  # 两次各10%
        assert total == expected

    @pytest.mark.asyncio
    async def test_l4_flat_only_counts_from_rewarded_ancestor(self, svc, test_session):
        """
        平级奖励的遍历起点是被极差奖励的那个祖先，而非下单者。
        链：A(L4) → B(L4) → C(L0) → D(L4) → target(L0)

        D(L4) 被第一个极差（35%），触发平级：
        - D 的上级链：C(L0) → B(L4) → A(L4)
        - C 不满足 >= L4，跳过
        - B 满足 >= L4，得 5%（第一代）
        - A 满足 >= L4，得 3%（第二代）
        """
        await create_team_level_params(test_session)
        users = await make_chain(test_session, [4, 4, 0, 4, 0])
        a, b, c, d, target = users

        base = Decimal("1000")
        await svc.compute_team_reward(test_session, target.id, base, 999)

        flat_c = await get_total_reward(test_session, c.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_b = await get_total_reward(test_session, b.id, Constants.TRADE_ITEM["FLAT_REWARD"])
        flat_a = await get_total_reward(test_session, a.id, Constants.TRADE_ITEM["FLAT_REWARD"])

        assert flat_c == Decimal("0"),           "C(L0) 不满足平级条件"
        assert flat_b == Decimal("0.05") * base, "B 是第一个满足的，得5%"
        assert flat_a == Decimal("0.03") * base, "A 是第二个满足的，得3%"
