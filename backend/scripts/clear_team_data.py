#!/usr/bin/env python3
"""
清除指定钱包地址下所有下级数据，并将主用户完整重置为 L0。

覆盖范围：
  下级用户（全部删除）：
    user_balance_log, user_balances, user_power_wallet_log,
    user_power_wallet, user_investment, positions,
    user_statistics, team_paths, users

  主用户（重置/删除）：
    users                 → user_level=0, user_level_type=0
    user_statistics       → 全部归零
    team_paths            → 重置为根节点
    user_power_wallet_log → 删除
    user_power_wallet     → 删除
    user_investment       → 删除
    positions             → 删除（upgrade_l0_to_l9 的主用户下单记录）
    user_balance_log      → 删除（team reward 流水）
    user_balances         → 删除（团队奖励余额）

运行方式（在 backend 容器内）：
  python scripts/clear_team_data.py <wallet_address>

示例：
  python scripts/clear_team_data.py 0xAfE3944Bf9eD4CE3f63d2493ffa310bf3B597e64
"""

import asyncio
import sys

import asyncpg

DB_URL = "postgresql://postgres:LqGTOJFgQZScilFZSjFJlsGekJMgtroI@yamabiko.proxy.rlwy.net:13056/railway"


async def delete_batch(conn, table: str, field: str, ids: list, label: str = None) -> int:
    """批量删除，返回实际删除行数"""
    result = await conn.execute(
        f"DELETE FROM {table} WHERE {field} = ANY($1::int[])",
        ids,
    )
    count = int(result.split()[-1])
    print(f"  ✓ 删除 {label or table:<30} {count} 条")
    return count


async def main():
    if len(sys.argv) < 2:
        print("用法: python scripts/clear_team_data.py <wallet_address>")
        sys.exit(1)

    target_wallet = sys.argv[1]

    print("=" * 65)
    print(f"目标钱包: {target_wallet}")
    print("=" * 65)

    conn = await asyncpg.connect(DB_URL, ssl=False)
    try:
        # 1. 找到主用户
        row = await conn.fetchrow(
            "SELECT id FROM users WHERE LOWER(wallet_address) = LOWER($1)",
            target_wallet,
        )
        if not row:
            print("❌ 未找到该钱包地址的用户")
            return

        main_id = row["id"]
        print(f"主用户 id={main_id}")

        # 2. 找到所有下级用户（all_parent_id 包含 main_id）
        descendants = await conn.fetch(
            "SELECT user_id FROM team_paths WHERE all_parent_id LIKE $1",
            f"%/{main_id}/%",
        )
        descendant_ids = [r["user_id"] for r in descendants]
        print(f"找到下级用户 {len(descendant_ids)} 人\n")

        # 3. 删除下级数据（按 FK 依赖顺序：先子表再主表 users）
        if descendant_ids:
            print("── 删除下级用户数据 ──")
            await delete_batch(conn, "user_balance_log",      "user_id", descendant_ids)
            await delete_batch(conn, "user_balances",          "user_id", descendant_ids)
            await delete_batch(conn, "user_power_wallet_log", "user_id", descendant_ids)
            await delete_batch(conn, "user_power_wallet",     "user_id", descendant_ids)
            await delete_batch(conn, "user_investment",       "user_id", descendant_ids)
            await delete_batch(conn, "positions",             "user_id", descendant_ids)
            await delete_batch(conn, "user_statistics",       "user_id", descendant_ids)
            await delete_batch(conn, "team_paths",            "user_id", descendant_ids)
            await delete_batch(conn, "users",                 "id",      descendant_ids)

        # 4. 重置主用户基础信息
        print(f"\n── 重置主用户 (id={main_id}) ──")

        await conn.execute(
            "UPDATE users SET user_level=0, user_level_type=0, updated_at=NOW() WHERE id=$1",
            main_id,
        )
        print("  ✓ users: user_level=0, user_level_type=0")

        updated = await conn.execute(
            """UPDATE user_statistics
               SET personal_value='0', team_value='0',
                   direct_count=0, indirect_count=0, team_count=0, updated_at=NOW()
               WHERE user_id=$1""",
            main_id,
        )
        if int(updated.split()[-1]) == 0:
            await conn.execute(
                """INSERT INTO user_statistics
                       (user_id, personal_value, team_value,
                        direct_count, indirect_count, team_count, created_at, updated_at)
                   VALUES ($1, '0', '0', 0, 0, 0, NOW(), NOW())""",
                main_id,
            )
        print("  ✓ user_statistics: 全部归零")

        await conn.execute(
            "UPDATE team_paths SET parent_id=$1, all_parent_id='/', updated_at=NOW() WHERE user_id=$2",
            main_id, main_id,
        )
        print("  ✓ team_paths: 重置为根节点")

        # 5. 清除主用户算力 / 理财数据
        r = await conn.execute("DELETE FROM user_power_wallet_log WHERE user_id=$1", main_id)
        print(f"  ✓ user_power_wallet_log: 删除 {r.split()[-1]} 条")

        r = await conn.execute("DELETE FROM user_power_wallet WHERE user_id=$1", main_id)
        print(f"  ✓ user_power_wallet: 删除 {r.split()[-1]} 条")

        r = await conn.execute("DELETE FROM user_investment WHERE user_id=$1", main_id)
        print(f"  ✓ user_investment: 删除 {r.split()[-1]} 条")

        # 6. 清除主用户交易订单 / 余额流水（upgrade_l0_to_l9 产生的 handle_order 数据）
        r = await conn.execute("DELETE FROM positions WHERE user_id=$1", main_id)
        print(f"  ✓ positions: 删除 {r.split()[-1]} 条")

        r = await conn.execute("DELETE FROM user_balance_log WHERE user_id=$1", main_id)
        print(f"  ✓ user_balance_log: 删除 {r.split()[-1]} 条")

        r = await conn.execute("DELETE FROM user_balances WHERE user_id=$1", main_id)
        print(f"  ✓ user_balances: 删除 {r.split()[-1]} 条")

        print("\n✓ 清除完成")
        print("=" * 65)

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
