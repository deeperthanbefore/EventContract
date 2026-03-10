"""
测试脚本：查询用户统计、团队路径和分销处理队列表的数据

用法：
    python query_tables_test.py
"""
import asyncio
import sys
import os

# 将backend目录添加到Python路径，以便正确导入模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# 导入数据库相关模块 - 使用绝对导入
from database import AsyncSessionLocal

# 导入需要查询的模型
from models.user_statistics import UserStatistics
from models.team_path import TeamPath
from models.distribution_handle_queue import DistributionHandleQueue
from models.user import User  # 导入用户模型用于关联查询
from utils.constants import Constants  # 导入常量以解析处理类型和状态


async def get_db() -> AsyncSession:
    """获取数据库会话"""
    async with AsyncSessionLocal() as session:
        return session


def format_user_statistics(stat: UserStatistics) -> dict:
    """格式化用户统计数据"""
    return {
        'id': stat.id,
        'user_id': stat.user_id,
        'direct_count': stat.direct_count,
        'indirect_count': stat.indirect_count,
        'team_count': stat.team_count,
        'personal_value': stat.personal_value,
        'team_value': stat.team_value,
        'created_at': stat.created_at.isoformat() if stat.created_at else None,
        'updated_at': stat.updated_at.isoformat() if stat.updated_at else None
    }


def format_team_path(path: TeamPath) -> dict:
    """格式化团队路径数据"""
    return {
        'id': path.id,
        'user_id': path.user_id,
        'parent_id': path.parent_id,
        'all_parent_id': path.all_parent_id,
        'created_at': path.created_at.isoformat() if path.created_at else None
    }


def format_distribution_queue(queue_item: DistributionHandleQueue) -> dict:
    """格式化分销处理队列数据"""
    # 获取处理类型和状态的可读名称
    handle_type_name = "未知"  
    handle_status_name = "未知"
    
    if hasattr(Constants, 'HANDLE_TYPE'):
        # 反转字典以根据值查找键
        type_reverse = {v: k for k, v in Constants.HANDLE_TYPE.items()}
        handle_type_name = type_reverse.get(queue_item.type, "未知")
    
    if hasattr(Constants, 'HANDLE_STATUS'):
        status_reverse = {v: k for k, v in Constants.HANDLE_STATUS.items()}
        handle_status_name = status_reverse.get(queue_item.handle_status, "未知")
    
    return {
        'id': queue_item.id,
        'source_id': queue_item.source_id,
        'type': queue_item.type,
        'type_name': handle_type_name,
        'handle_status': queue_item.handle_status,
        'status_name': handle_status_name,
        'created_at': queue_item.created_at.isoformat() if queue_item.created_at else None,
        'updated_at': queue_item.updated_at.isoformat() if queue_item.updated_at else None
    }


async def query_user_statistics(session: AsyncSession):
    """查询用户统计表"""
    print("\n=== 用户统计表 (user_statistics) ===")
    
    # 查询所有用户统计记录
    result = await session.execute(
        select(UserStatistics).order_by(UserStatistics.user_id)
    )
    stats_list = result.scalars().all()
    
    if not stats_list:
        print("没有找到用户统计记录")
        return
    
    print(f"共找到 {len(stats_list)} 条记录")
    
    # 获取前5条记录进行详细展示
    for i, stat in enumerate(stats_list[:50]):
        print(f"\n记录 {i+1}:")
        formatted_stat = format_user_statistics(stat)
        for key, value in formatted_stat.items():
            print(f"  {key}: {value}")
    
    # 如果记录超过5条，提示省略
    if len(stats_list) > 50:
        print(f"\n... 省略 {len(stats_list) - 50} 条记录 ...")


async def query_team_path(session: AsyncSession):
    """查询团队路径表"""
    print("\n=== 团队路径表 (team_path) ===")
    
    # 查询所有团队路径记录
    result = await session.execute(
        select(TeamPath).order_by(TeamPath.user_id)
    )
    paths_list = result.scalars().all()
    
    if not paths_list:
        print("没有找到团队路径记录")
        return
    
    print(f"共找到 {len(paths_list)} 条记录")
    
    # 获取前5条记录进行详细展示
    for i, path in enumerate(paths_list[:50]):
        print(f"\n记录 {i+1}:")
        formatted_path = format_team_path(path)
        for key, value in formatted_path.items():
            print(f"  {key}: {value}")
    
    # 如果记录超过5条，提示省略
    if len(paths_list) > 50:
        print(f"\n... 省略 {len(paths_list) - 50} 条记录 ...")


async def query_distribution_queue(session: AsyncSession):
    """查询分销处理队列表"""
    print("\n=== 分销处理队列表 (distribution_handle_queue) ===")
    
    # 查询所有分销处理队列记录
    result = await session.execute(
        select(DistributionHandleQueue).order_by(DistributionHandleQueue.created_at.desc())
    )
    queue_list = result.scalars().all()
    
    if not queue_list:
        print("没有找到分销处理队列记录")
        return
    
    print(f"共找到 {len(queue_list)} 条记录")
    
    # 获取前5条记录进行详细展示
    for i, queue_item in enumerate(queue_list[:50]):
        print(f"\n记录 {i+1}:")
        formatted_item = format_distribution_queue(queue_item)
        for key, value in formatted_item.items():
            print(f"  {key}: {value}")
    
    # 如果记录超过5条，提示省略
    if len(queue_list) > 50:
        print(f"\n... 省略 {len(queue_list) - 50} 条记录 ...")


async def query_team_user_relations(session: AsyncSession):
    """查询团队用户关系数据，关联用户信息"""
    print("\n=== 团队用户关系详情 ===")
    
    # 查询有团队路径的用户及其邀请人信息
    stmt = (
        select(TeamPath, User, User)
        .join(User, TeamPath.user_id == User.id, isouter=True)
        .join(User, TeamPath.parent_id == User.id, isouter=True)
        .order_by(TeamPath.user_id)
    )
    
    # 修复版本：使用正确的别名方式
    from sqlalchemy.orm import aliased
    
    # 为User表创建两个不同的别名
    user_alias = aliased(User)
    parent_alias = aliased(User)
    
    # 使用别名重写SQL语句
    stmt = (
        select(TeamPath, user_alias, parent_alias)
        .join(user_alias, TeamPath.user_id == user_alias.id, isouter=True)
        .join(parent_alias, TeamPath.parent_id == parent_alias.id, isouter=True)
        .order_by(TeamPath.user_id)
    )
    
    result = await session.execute(stmt)
    relations = result.all()
    
    if not relations:
        print("没有找到团队关系记录")
        return
    
    print(f"共找到 {len(relations)} 条团队关系记录")
    
    # 展示前5条关联记录
    for i, (team_path, user, parent) in enumerate(relations[:50]):
        print(f"\n关系 {i+1}:")
        print(f"  用户ID: {user.id if user else 'N/A'}")
        print(f"  用户钱包地址: {user.wallet_address if user else 'N/A'}")
        print(f"  邀请人ID: {parent.id if parent else 'N/A'}")
        print(f"  邀请人钱包地址: {parent.wallet_address if parent else 'N/A'}")
        print(f"  团队路径: {team_path.all_parent_id}")
    
    if len(relations) > 50:
        print(f"\n... 省略 {len(relations) - 50} 条记录 ...")


async def main():
    """主函数"""
    print("开始查询数据表...")
    
    try:
        # 获取数据库会话
        session = await get_db()
        
        # 执行各项查询
        await query_user_statistics(session)
        await query_team_path(session)
        await query_distribution_queue(session)
        await query_team_user_relations(session)
        
        print("\n查询完成！")
        
    except Exception as e:
        print(f"\n查询过程中出错: {str(e)}")
    finally:
        # 关闭会话
        if 'session' in locals():
            await session.close()


if __name__ == "__main__":
    # 运行主函数
    asyncio.run(main())