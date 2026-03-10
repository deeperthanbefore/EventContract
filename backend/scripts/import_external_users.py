"""
导入外部用户数据

从 uid.csv 和 team.csv 批量导入数据到 external_users 表。

用法：
    DATABASE_URL="postgresql+asyncpg://user:pass@host:5432/dbname" \\
        python scripts/import_external_users.py

文件格式：
    uid.csv  : 每行一个 uid（外部雪花 ID）
    team.csv : 每行 uid,parent_uid（子级在前，父级在后）
"""

import sys
import os
import csv
import time
import asyncio
from datetime import datetime, timezone

import asyncpg


UPDATE_BATCH_SIZE = 500

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
UID_CSV = os.path.join(BASE_DIR, 'uid.csv')
TEAM_CSV = os.path.join(BASE_DIR, 'team.csv')


def get_dsn() -> str:
    url = os.getenv("DATABASE_URL", "")
    # asyncpg 使用 postgresql:// 格式，去掉 +asyncpg
    url = url.replace("postgresql+asyncpg://", "postgresql://")
    url = url.replace("postgres+asyncpg://", "postgresql://")
    if not url:
        print("错误：请设置环境变量 DATABASE_URL")
        sys.exit(1)
    return url


def read_uids(path: str) -> list:
    uids = []
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.reader(f):
            if not row:
                continue
            val = row[0].strip()
            if val:
                uids.append(int(val))
    return uids


def read_team(path: str) -> list:
    pairs = []
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.reader(f):
            if len(row) < 2:
                continue
            uid_val = row[0].strip()
            parent_val = row[1].strip()
            if uid_val and parent_val:
                pairs.append((int(uid_val), int(parent_val)))
    return pairs


async def import_uids(conn: asyncpg.Connection, uids: list) -> None:
    """用 COPY 协议批量插入，速度极快"""
    total = len(uids)
    print(f"开始导入 uid，共 {total} 条（使用 COPY 协议）...")

    now = datetime.now(timezone.utc)

    # 先建临时表
    await conn.execute("""
        CREATE TEMP TABLE tmp_uids (uid BIGINT PRIMARY KEY)
        ON COMMIT PRESERVE ROWS
    """)

    # COPY 写入临时表
    await conn.copy_records_to_table(
        'tmp_uids',
        records=[(uid,) for uid in uids],
        columns=['uid'],
    )
    print(f"  临时表写入完成，开始合并到 external_users...")

    # 从临时表插入，冲突跳过
    result = await conn.execute(f"""
        INSERT INTO external_users (uid, created_at, updated_at)
        SELECT uid, $1, $1 FROM tmp_uids
        ON CONFLICT (uid) DO NOTHING
    """, now)

    await conn.execute("DROP TABLE tmp_uids")

    count = int(result.split()[-1])
    print(f"uid 导入完成，实际插入 {count} 条（跳过已存在）")


async def update_parent_uids(conn: asyncpg.Connection, pairs: list) -> None:
    """分小批次更新 parent_uid，避免长连接被断"""
    total = len(pairs)
    print(f"\n开始更新 parent_uid，共 {total} 条...")
    updated = 0

    now = datetime.now(timezone.utc)

    for i in range(0, total, UPDATE_BATCH_SIZE):
        batch = pairs[i: i + UPDATE_BATCH_SIZE]
        # 用 unnest 批量更新
        uids = [p[0] for p in batch]
        parent_uids = [p[1] for p in batch]
        await conn.execute("""
            UPDATE external_users eu
            SET parent_uid = t.parent_uid, updated_at = $3
            FROM (
                SELECT unnest($1::bigint[]) AS uid,
                       unnest($2::bigint[]) AS parent_uid
            ) t
            WHERE eu.uid = t.uid
        """, uids, parent_uids, now)

        updated += len(batch)
        if updated % 10000 == 0 or updated == total:
            print(f"  parent_uid 进度: {updated}/{total}")

    print(f"parent_uid 更新完成")


async def main() -> None:
    t0 = time.time()

    print(f"读取 {UID_CSV}...")
    uids = read_uids(UID_CSV)
    print(f"  共 {len(uids)} 条 uid")

    print(f"读取 {TEAM_CSV}...")
    pairs = read_team(TEAM_CSV)
    print(f"  共 {len(pairs)} 条上下级关系")

    dsn = get_dsn()
    print(f"\n连接数据库...")
    conn = await asyncpg.connect(dsn, statement_cache_size=0)

    try:
        await import_uids(conn, uids)
        await update_parent_uids(conn, pairs)
    finally:
        await conn.close()

    elapsed = time.time() - t0
    print(f"\n全部完成，耗时 {elapsed:.1f}s")


if __name__ == '__main__':
    asyncio.run(main())
