"""
根据 external_users 的层级关系，为已绑定地址的用户补建 team_paths 和 team_relations。

纯 SQL 独立脚本，不依赖项目代码，只需要 asyncpg。
按层级顺序处理（上级先、下级后），跳过已有记录，仅补缺。

用法：
    # 试运行（默认），只打印不写入：
    python scripts/build_team_relations.py \
        --db-url "postgresql://user:pass@host:5432/dbname"

    # 实际写入：
    python scripts/build_team_relations.py \
        --db-url "postgresql://user:pass@host:5432/dbname" --commit
"""

import asyncio
import argparse
from collections import defaultdict

import asyncpg


async def build(db_url: str, commit: bool = False):
    url = db_url.replace("postgresql+asyncpg://", "postgresql://")
    if not url.startswith("postgresql://"):
        url = "postgresql://" + url

    print("连接数据库...")
    conn = await asyncpg.connect(url, statement_cache_size=0)

    try:
        # ── 1. 查询数据 ──────────────────────────────────────────────
        external_users = await conn.fetch(
            "SELECT uid, parent_uid, wallet_address "
            "FROM external_users WHERE wallet_address IS NOT NULL"
        )
        print(f"external_users（有地址）: {len(external_users)}")

        if not external_users:
            print("没有需要处理的用户")
            return

        # users 表: lower(wallet_address) → user_id
        user_rows = await conn.fetch(
            "SELECT id, lower(wallet_address) AS wallet FROM users"
        )
        wallet_to_user_id = {r["wallet"]: r["id"] for r in user_rows}
        print(f"users 表记录数: {len(wallet_to_user_id)}")

        # 已有 team_paths: user_id set
        existing_tp_rows = await conn.fetch(
            "SELECT user_id, parent_id, all_parent_id FROM team_paths"
        )
        existing_tp = {r["user_id"]: r for r in existing_tp_rows}
        print(f"已有 team_paths: {len(existing_tp)}")

        # 已有 team_relations: (user_id, subordinate_id) set
        existing_tr_rows = await conn.fetch(
            "SELECT user_id, subordinate_id FROM team_relations"
        )
        existing_tr = {(r["user_id"], r["subordinate_id"]) for r in existing_tr_rows}
        print(f"已有 team_relations: {len(existing_tr)}")

        # 已有 user_statistics: user_id set
        existing_us_rows = await conn.fetch(
            "SELECT user_id FROM user_statistics"
        )
        existing_us = {r["user_id"] for r in existing_us_rows}

        # ── 2. uid → user_id 映射 ────────────────────────────────────
        uid_to_user_id = {}
        for eu in external_users:
            wallet = eu["wallet_address"].lower()
            if wallet in wallet_to_user_id:
                uid_to_user_id[eu["uid"]] = wallet_to_user_id[wallet]

        print(f"external uid 能映射到 user_id: {len(uid_to_user_id)}")

        # ── 3. 拓扑排序（BFS） ───────────────────────────────────────
        uid_map = {eu["uid"]: eu for eu in external_users}
        children = defaultdict(list)
        roots = []
        for eu in external_users:
            uid = eu["uid"]
            if uid not in uid_to_user_id:
                continue  # 无对应 user，跳过
            parent_uid = eu["parent_uid"]
            if parent_uid is None or parent_uid not in uid_to_user_id:
                roots.append(uid)
            else:
                children[parent_uid].append(uid)

        sorted_uids = []
        queue = list(roots)
        while queue:
            current = queue.pop(0)
            sorted_uids.append(current)
            for child_uid in children.get(current, []):
                queue.append(child_uid)

        print(f"拓扑排序: {len(sorted_uids)} 个用户待处理")

        # ── 4/5/6. 补建 TeamPath / TeamRelation / UserStatistics ─────
        # 运行时维护 user_id → all_parent_id 缓存（已有 + 新建）
        tp_cache = {r["user_id"]: r["all_parent_id"] for r in existing_tp_rows}

        new_tp = 0
        new_tr = 0
        new_referrer = 0
        stats_direct = defaultdict(int)
        stats_indirect = defaultdict(int)
        stats_team = defaultdict(int)

        for uid in sorted_uids:
            user_id = uid_to_user_id[uid]
            eu = uid_map[uid]
            parent_uid = eu["parent_uid"]

            # 确定 parent_user_id
            parent_user_id = None
            if parent_uid is not None and parent_uid in uid_to_user_id:
                parent_user_id = uid_to_user_id[parent_uid]

            if parent_user_id is None:
                # 根节点，无需建 team_path
                continue

            # ── TeamPath ──
            if user_id not in existing_tp:
                # 构建 all_parent_id
                parent_path = tp_cache.get(parent_user_id)
                if parent_path is None:
                    all_parent_id = f"/{parent_user_id}/"
                else:
                    all_parent_id = f"/{parent_user_id}{parent_path}"

                tp_cache[user_id] = all_parent_id

                print(f"  [TeamPath] user_id={user_id}, parent_id={parent_user_id}, "
                      f"all_parent_id={all_parent_id}")

                if commit:
                    await conn.execute(
                        "INSERT INTO team_paths (user_id, parent_id, all_parent_id) "
                        "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                        user_id, parent_user_id, all_parent_id,
                    )
                new_tp += 1
            else:
                # 已有，缓存中应该已有
                tp_cache.setdefault(user_id, existing_tp[user_id]["all_parent_id"])
                all_parent_id = tp_cache[user_id]

            # ── 更新 users.referrer_id ──
            if commit:
                updated = await conn.execute(
                    "UPDATE users SET referrer_id = $1 "
                    "WHERE id = $2 AND referrer_id IS NULL",
                    parent_user_id, user_id,
                )
                if "UPDATE 1" in updated:
                    new_referrer += 1
                    print(f"  [Referrer] user_id={user_id} → referrer_id={parent_user_id}")
            else:
                # dry-run: 查一下是否需要更新
                current_ref = await conn.fetchval(
                    "SELECT referrer_id FROM users WHERE id = $1", user_id
                )
                if current_ref is None:
                    new_referrer += 1
                    print(f"  [Referrer] user_id={user_id} → referrer_id={parent_user_id}")

            # ── TeamRelation ──
            # 解析 all_parent_id 获取所有祖先
            path_inner = all_parent_id[1:-1]  # 去除首尾 '/'
            if not path_inner:
                continue

            ancestor_ids = [int(x) for x in path_inner.split("/") if x]

            for i, ancestor_id in enumerate(ancestor_ids):
                if (ancestor_id, user_id) in existing_tr:
                    continue

                level = i + 1
                print(f"  [TeamRelation] ancestor={ancestor_id}, "
                      f"subordinate={user_id}, level={level}")

                if commit:
                    await conn.execute(
                        "INSERT INTO team_relations (user_id, subordinate_id, level) "
                        "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                        ancestor_id, user_id, level,
                    )
                new_tr += 1
                existing_tr.add((ancestor_id, user_id))

                # 统计更新
                if i == 0:
                    stats_direct[ancestor_id] += 1
                elif i == 1:
                    stats_indirect[ancestor_id] += 1
                stats_team[ancestor_id] += 1

        # ── 6. 更新 UserStatistics ──
        stats_updated = 0
        all_ancestors = set(stats_direct) | set(stats_indirect) | set(stats_team)
        for ancestor_id in all_ancestors:
            d = stats_direct.get(ancestor_id, 0)
            ind = stats_indirect.get(ancestor_id, 0)
            t = stats_team.get(ancestor_id, 0)

            print(f"  [Statistics] user_id={ancestor_id}: "
                  f"direct+{d}, indirect+{ind}, team+{t}")

            if commit:
                if ancestor_id in existing_us:
                    await conn.execute(
                        "UPDATE user_statistics SET "
                        "direct_count = direct_count + $1, "
                        "indirect_count = indirect_count + $2, "
                        "team_count = team_count + $3 "
                        "WHERE user_id = $4",
                        d, ind, t, ancestor_id,
                    )
                else:
                    await conn.execute(
                        "INSERT INTO user_statistics "
                        "(user_id, direct_count, indirect_count, team_count) "
                        "VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING",
                        ancestor_id, d, ind, t,
                    )
            stats_updated += 1

        # ── 汇总 ──
        mode = "COMMIT" if commit else "DRY-RUN"
        print(f"\n[{mode}] 完成:")
        print(f"  新增 TeamPath: {new_tp}")
        print(f"  新增 TeamRelation: {new_tr}")
        print(f"  更新 referrer_id: {new_referrer}")
        print(f"  更新 Statistics 用户数: {stats_updated}")

    finally:
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="根据 external_users 补建 team_paths / team_relations"
    )
    parser.add_argument("--db-url", type=str, required=True, help="数据库连接地址")
    parser.add_argument("--commit", action="store_true", help="实际写入（默认 dry-run）")
    args = parser.parse_args()

    asyncio.run(build(db_url=args.db_url, commit=args.commit))
