"""
随机验证 external_users 表中 1000 条数据的上下级关系是否正确。

用法：
    DATABASE_URL="postgresql+asyncpg://user:pass@host:5432/dbname" \\
        python scripts/verify_external_users.py
"""

import sys
import os
import csv
import asyncio
import random

import asyncpg


SAMPLE_SIZE = 1000

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
UID_CSV = os.path.join(BASE_DIR, 'uid.csv')
TEAM_CSV = os.path.join(BASE_DIR, 'team.csv')


def get_dsn() -> str:
    url = os.getenv("DATABASE_URL", "")
    url = url.replace("postgresql+asyncpg://", "postgresql://")
    url = url.replace("postgres+asyncpg://", "postgresql://")
    if not url:
        print("错误：请设置环境变量 DATABASE_URL")
        sys.exit(1)
    return url


def read_uid_set(path: str) -> set:
    uids = set()
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.reader(f):
            if row and row[0].strip():
                uids.add(int(row[0].strip()))
    return uids


def read_team_map(path: str) -> dict:
    """返回 {uid: parent_uid}"""
    mapping = {}
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].strip() and row[1].strip():
                mapping[int(row[0].strip())] = int(row[1].strip())
    return mapping


async def main() -> None:
    print("读取本地 CSV 文件...")
    all_uids = read_uid_set(UID_CSV)
    team_map = read_team_map(TEAM_CSV)
    print(f"  uid.csv: {len(all_uids)} 条")
    print(f"  team.csv: {len(team_map)} 条关系")

    dsn = get_dsn()
    print("\n连接数据库...")
    conn = await asyncpg.connect(dsn, statement_cache_size=0)

    try:
        # 从数据库随机取 1000 条有 parent_uid 的记录
        rows = await conn.fetch("""
            SELECT uid, parent_uid
            FROM external_users
            WHERE parent_uid IS NOT NULL
            ORDER BY random()
            LIMIT $1
        """, SAMPLE_SIZE)

        print(f"\n开始验证 {len(rows)} 条记录...\n")

        ok = 0
        errors = []

        for row in rows:
            uid = row['uid']
            db_parent = row['parent_uid']
            csv_parent = team_map.get(uid)

            # 检查1：team.csv 中是否有这条关系
            if csv_parent is None:
                errors.append(f"uid={uid}: 数据库有 parent_uid={db_parent}，但 team.csv 中无此关系")
                continue

            # 检查2：parent_uid 是否与 team.csv 一致
            if db_parent != csv_parent:
                errors.append(f"uid={uid}: 数据库 parent_uid={db_parent}，team.csv 中为 {csv_parent}，不一致")
                continue

            # 检查3：parent_uid 是否在 external_users 表中存在
            exists = await conn.fetchval(
                "SELECT 1 FROM external_users WHERE uid = $1", db_parent
            )
            if not exists:
                errors.append(f"uid={uid}: parent_uid={db_parent} 在 external_users 表中不存在")
                continue

            ok += 1

        # 另外随机取 200 条 parent_uid 为 NULL 的，验证它们确实不在 team.csv 里
        null_rows = await conn.fetch("""
            SELECT uid FROM external_users
            WHERE parent_uid IS NULL
            ORDER BY random()
            LIMIT 200
        """)

        null_ok = 0
        for row in null_rows:
            uid = row['uid']
            if uid in team_map:
                errors.append(f"uid={uid}: 数据库 parent_uid=NULL，但 team.csv 中有上级 {team_map[uid]}")
            else:
                null_ok += 1

        # 输出结果
        print(f"=== 验证结果 ===")
        print(f"有上级的记录：{ok}/{len(rows)} 正确")
        print(f"无上级的记录：{null_ok}/200 正确（确实不在 team.csv 中）")

        if errors:
            print(f"\n发现 {len(errors)} 条异常：")
            for e in errors[:20]:
                print(f"  ✗ {e}")
            if len(errors) > 20:
                print(f"  ... 共 {len(errors)} 条，仅显示前 20 条")
        else:
            print("\n全部验证通过，数据关系正确！")

    finally:
        await conn.close()


if __name__ == '__main__':
    asyncio.run(main())
