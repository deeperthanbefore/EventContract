"""
将 external_users 表中有 wallet_address 的用户迁移到 users 系统。

纯 SQL 独立脚本，不依赖项目代码，只需要 asyncpg。
按层级顺序处理（上级先、下级后），确保 referrer 关系正确建立。

用法：
    python scripts/migrate_external_users.py \
        --db-url "postgresql://user:pass@host:5432/dbname"

    # 试运行（不实际写入）：
    python scripts/migrate_external_users.py --dry-run \
        --db-url "postgresql://user:pass@host:5432/dbname"
"""

import asyncio
import argparse
import secrets
import string
from collections import defaultdict

import asyncpg


PLATFORM_TOKEN_SYMBOL = "TAKER"
TRADE_ITEM_REGISTER_GIFT = 6
HANDLE_TYPE_REGISTER = 0
HANDLE_STATUS_UNPROCESSED = 0
DEFAULT_REGISTER_GIFT = 6  # 默认注册赠送数量


def generate_referrer_code() -> str:
    """生成 6 位随机邀请码"""
    chars = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(chars) for _ in range(6))


async def migrate(db_url: str, dry_run: bool = False):
    # asyncpg 用 postgresql:// 格式
    url = db_url.replace("postgresql+asyncpg://", "postgresql://")
    if not url.startswith("postgresql://"):
        url = "postgresql://" + url

    print(f"连接数据库...")
    conn = await asyncpg.connect(url, statement_cache_size=0)

    try:
        # 1. 获取所有有 wallet_address 的外部用户
        external_users = await conn.fetch(
            "SELECT uid, parent_uid, wallet_address, user_level, user_level_type "
            "FROM external_users WHERE wallet_address IS NOT NULL"
        )
        print(f"共 {len(external_users)} 个外部用户有 wallet_address")

        if not external_users:
            print("没有需要迁移的用户")
            return

        # 2. 拓扑排序（BFS，上级先处理）
        uid_map = {eu['uid']: eu for eu in external_users}
        children = defaultdict(list)
        roots = []
        for eu in external_users:
            if eu['parent_uid'] is None or eu['parent_uid'] not in uid_map:
                roots.append(eu)
            else:
                children[eu['parent_uid']].append(eu)

        sorted_users = []
        queue = list(roots)
        while queue:
            current = queue.pop(0)
            sorted_users.append(current)
            for child in children.get(current['uid'], []):
                queue.append(child)

        print(f"拓扑排序完成，共 {len(sorted_users)} 个用户待处理")

        # 3. 查出已存在的 users
        existing = await conn.fetch("SELECT id, lower(wallet_address) as wallet FROM users")
        existing_wallet_to_id = {row['wallet']: row['id'] for row in existing}
        print(f"系统中已有 {len(existing_wallet_to_id)} 个用户")

        # 获取注册赠送数量
        gift_row = await conn.fetchrow(
            "SELECT value FROM data_dictionary WHERE name = 'REGISTER_GIFT_AMOUNT'"
        )
        register_gift = float(gift_row['value']) if gift_row else DEFAULT_REGISTER_GIFT

        # uid -> user_id 映射
        uid_to_user_id = {}
        # uid -> referrer_code 映射
        uid_to_referrer_code = {}

        # 先映射已存在的用户
        for eu in sorted_users:
            wallet = eu['wallet_address'].lower()
            if wallet in existing_wallet_to_id:
                uid_to_user_id[eu['uid']] = existing_wallet_to_id[wallet]
                # 查 referrer_code
                rc = await conn.fetchval(
                    "SELECT referrer_code FROM users WHERE id = $1",
                    existing_wallet_to_id[wallet]
                )
                uid_to_referrer_code[eu['uid']] = rc

        created = 0
        skipped = 0
        errors = 0

        for eu in sorted_users:
            wallet = eu['wallet_address'].lower()

            if eu['uid'] in uid_to_user_id:
                skipped += 1
                continue

            # 上级的 user_id
            referrer_id = None
            if eu['parent_uid'] is not None and eu['parent_uid'] in uid_to_user_id:
                referrer_id = uid_to_user_id[eu['parent_uid']]

            referrer_code = generate_referrer_code()

            if dry_run:
                parent_info = f", referrer_id={referrer_id}" if referrer_id else ""
                print(f"  [DRY-RUN] 将创建: uid={eu['uid']}, wallet={wallet}{parent_info}")
                uid_to_user_id[eu['uid']] = -1  # placeholder
                uid_to_referrer_code[eu['uid']] = referrer_code
                created += 1
                continue

            try:
                async with conn.transaction():
                    # 创建用户
                    user_id = await conn.fetchval(
                        "INSERT INTO users (wallet_address, user_level, user_level_type, "
                        "referrer_id, referrer_code) "
                        "VALUES ($1, $2, $3, $4, $5) RETURNING id",
                        wallet,
                        eu['user_level'] or 0,
                        eu['user_level_type'] or 0,
                        referrer_id,
                        referrer_code,
                    )

                    # 注册赠送余额
                    # 先确保 user_balance 记录存在
                    existing_balance = await conn.fetchval(
                        "SELECT id FROM user_balance WHERE user_id=$1 AND chain_id=0 "
                        "AND token_symbol=$2 AND token_address IS NULL",
                        user_id, PLATFORM_TOKEN_SYMBOL,
                    )
                    if existing_balance is None:
                        await conn.execute(
                            "INSERT INTO user_balance (user_id, chain_id, token_symbol, "
                            "token_address, balance, frozen_balance, release_frozen_balance) "
                            "VALUES ($1, 0, $2, NULL, $3, 0, 0)",
                            user_id, PLATFORM_TOKEN_SYMBOL, register_gift,
                        )
                    else:
                        await conn.execute(
                            "UPDATE user_balance SET balance = balance + $1 "
                            "WHERE user_id=$2 AND chain_id=0 AND token_symbol=$3 "
                            "AND token_address IS NULL",
                            register_gift, user_id, PLATFORM_TOKEN_SYMBOL,
                        )

                    # 余额日志
                    await conn.execute(
                        "INSERT INTO user_balance_log (user_id, chain_id, token_symbol, "
                        "token_address, trade_type, trade_item, title, value, source_id) "
                        "VALUES ($1, 0, $2, NULL, 0, $3, 'Register gift', $4, $5)",
                        user_id, PLATFORM_TOKEN_SYMBOL,
                        TRADE_ITEM_REGISTER_GIFT, register_gift, user_id,
                    )

                    # 用户统计
                    await conn.execute(
                        "INSERT INTO user_statistics (user_id) VALUES ($1) "
                        "ON CONFLICT DO NOTHING",
                        user_id,
                    )

                    # 算力钱包
                    await conn.execute(
                        "INSERT INTO user_power_wallet (user_id, value, level, level_type, "
                        "effective_status, total_income, acceleration_quota) "
                        "VALUES ($1, 0, 0, 0, 0, 0, 0) ON CONFLICT DO NOTHING",
                        user_id,
                    )

                    # TeamPath
                    if referrer_id is not None:
                        inviter_path = await conn.fetchval(
                            "SELECT all_parent_id FROM team_path WHERE user_id = $1",
                            referrer_id,
                        )
                        if inviter_path is None:
                            all_parent_id = f"/{referrer_id}/"
                        else:
                            all_parent_id = f"/{referrer_id}{inviter_path}"

                        await conn.execute(
                            "INSERT INTO team_path (user_id, parent_id, all_parent_id) "
                            "VALUES ($1, $2, $3)",
                            user_id, referrer_id, all_parent_id,
                        )

                        # 分销队列
                        await conn.execute(
                            "INSERT INTO distribution_handle_queue "
                            "(source_id, type, handle_status) VALUES ($1, $2, $3)",
                            user_id, HANDLE_TYPE_REGISTER, HANDLE_STATUS_UNPROCESSED,
                        )

                uid_to_user_id[eu['uid']] = user_id
                uid_to_referrer_code[eu['uid']] = referrer_code
                created += 1

                if created % 100 == 0:
                    print(f"  进度: 已创建 {created} 个用户...")

            except Exception as e:
                errors += 1
                print(f"  [ERROR] uid={eu['uid']}, wallet={wallet}: {e}")

        print(f"\n迁移完成:")
        print(f"  新建: {created}")
        print(f"  跳过（已存在）: {skipped}")
        print(f"  失败: {errors}")

    finally:
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="迁移 external_users 到 users 系统")
    parser.add_argument("--db-url", type=str, required=True, help="数据库连接地址")
    parser.add_argument("--dry-run", action="store_true", help="试运行，不实际写入数据库")
    args = parser.parse_args()

    asyncio.run(migrate(db_url=args.db_url, dry_run=args.dry_run))
