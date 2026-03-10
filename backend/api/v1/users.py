"""
用户相关的 API 端点

提供用户邀请链接生成和邀请列表查询的接口
"""
import logging
import json
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
import httpx
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, union, or_, exists, literal, String, cast
from sqlalchemy.orm import aliased

from api.deps import get_db, get_current_user, get_redis_client, verify_api_key
from schemas.user import ReferralLinkResponse, ReferralListResponse, ReferralUser, RechargeAddressResponse, UserInvestmentListResponse, UserInvestmentItem, UserBalanceLogItem, UserBalanceLogListResponse, PurchasePayAmountResponse, CheckBindRequest, AddUserRequest, AddUserResponse, ExternalRelationRequest, ExternalRelationResponse, ExternalRelationResult, JoinInvestmentRequest, ManualInvestmentRequest
from schemas.asset import UserAssetsResponse
from schemas.response import SuccessResponse, ErrorCode, ErrorResponse
from schemas.auth import UserInfo
from services.user_service import UserService
from services.balance_service import BalanceService
from services.data_dictionary_service import DataDictionaryService
from models.distribution_handle_queue import DistributionHandleQueue
from utils.constants import Constants
from models.user import User
from models.user_statistics import UserStatistics
from models.team_path import TeamPath
from models.position import Position
from models.member_financing import MemberFinancing
from models.user_investment import UserInvestment
from models.user_balance_log import UserBalanceLog
from models.user_power_wallet import UserPowerWallet
from models.user_power_wallet_log import UserPowerWalletLog
from models.external_user import ExternalUser
from models.team_relation import TeamRelation
from redis_client import RedisClient
from config import settings
from utils.aes_encryption import encrypt
from utils.crypto import sign_contract_message
from services.data_dictionary_service import DataDictionaryService
import uuid
import traceback
import logging

logger = logging.getLogger(__name__)


router = APIRouter(prefix="/users", tags=["用户"])


@router.get(
    "/referral-link",
    response_model=SuccessResponse[ReferralLinkResponse],
    status_code=status.HTTP_200_OK,
    summary="生成邀请链接",
    description="为当前认证用户生成专属邀请链接"
)
async def get_referral_link(
    current_user: User = Depends(get_current_user)
):
    """
    生成邀请链接端点
    
    为当前认证用户生成包含其邀请码的邀请链接
    
    Args:
        current_user: 当前认证用户（从依赖注入获取）
    
    Returns:
        SuccessResponse[ReferralLinkResponse]: 包含邀请链接的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或用户不存在
    """
    # 返回用户 ID 和邀请码，前端自行生成完整链接
    response_data = ReferralLinkResponse(
        user_id=current_user.id,
        referral_code=current_user.referrer_code
    )
    
    return SuccessResponse(data=response_data)


@router.get(
    "/referrals",
    response_model=SuccessResponse[ReferralListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取邀请列表",
    description="获取当前用户邀请的所有用户列表，支持分页"
)
async def get_referrals(
    page: int = Query(default=1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页数量（1-100）"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """
    获取邀请列表端点
    
    返回当前用户邀请的所有用户列表，支持分页查询
    
    Args:
        page: 页码（从 1 开始）
        page_size: 每页数量（1-100）
        current_user: 当前认证用户（从依赖注入获取）
        session: 数据库会话
    
    Returns:
        SuccessResponse[ReferralListResponse]: 包含邀请列表和分页信息的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或用户不存在
            - 500: 服务器内部错误
    """
    user_service = UserService()
    
    try:
        # 获取邀请列表
        referrals, total = await user_service.get_referrals(
            user_id=current_user.id,
            page=page,
            page_size=page_size,
            session=session
        )
        
        # 转换为响应模型
        referral_users = [
            ReferralUser.model_validate(user) for user in referrals
        ]
        
        response_data = ReferralListResponse(
            total=total,
            page=page,
            page_size=page_size,
            items=referral_users
        )
        
        return SuccessResponse(data=response_data)
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve invitation list",
                    "details": None
                }
            }
        )

@router.get(
    "/assets",
    response_model=SuccessResponse[UserAssetsResponse],
    status_code=status.HTTP_200_OK,
    summary="获取用户资产列表",
    description="获取当前用户的所有资产，包括余额、价格和市场数据"
)
async def get_user_assets(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client)
):
    """
    获取用户资产列表端点
    
    合并用户持有的资产和热门币种数据，返回完整的资产列表
    
    业务逻辑：
    1. 从 CoinGecko 获取热门币种数据（使用 Redis 缓存）
    2. 查询用户数据库中的所有非零余额资产
    3. 合并数据：
       - 用户持有的币种显示真实余额
       - 用户未持有的热门币种显示余额为 0
    4. 计算总资产价值（折合 USDT）
    
    Args:
        current_user: 当前认证用户（从依赖注入获取）
        session: 数据库会话
        redis_client: Redis 客户端（用于缓存）
    
    Returns:
        SuccessResponse[UserAssetsResponse]: 包含资产列表和总价值的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或用户不存在
            - 500: 服务器内部错误
    
    Note:
        - 优先从 Redis 缓存获取热门币种数据（TTL: 24 小时）
        - 如果 Redis 不可用，自动降级到直接调用 CoinGecko API
        - 缓存功能不影响核心业务逻辑
    """
    try:
        # 创建带缓存的 BalanceService
        balance_service = BalanceService(redis_client=redis_client)
        
        # 获取热门币种（使用缓存）
        try:
            top_coins = await balance_service.coingecko_service.get_top_coins(limit=10)
        except Exception as e:
            # CoinGecko API 失败时降级：使用空列表
            logger.warning(f"获取热门币种失败，降级到仅显示用户资产: {e}")
            top_coins = []
        
        # 合并用户资产和热门币种
        result = await balance_service.merge_assets_with_top_coins(
            user_id=current_user.id,
            top_coins=top_coins,
            session=session
        )
        
        return SuccessResponse(
            success=True,
            data=result,
            message="Asset list retrieved successfully"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve asset list",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/my-stats",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="获取我的统计数据",
    description="个人与团队收益、理财汇总"
)
async def get_my_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        personal_value_scalar = await session.scalar(
            select(UserStatistics.personal_value).where(UserStatistics.user_id == current_user.id)
        )


        personal_profit_loss_scalar = await session.scalar(
            select(func.sum(Position.profit_loss))
            .where(
                Position.user_id == current_user.id,
                Position.profit_loss.isnot(None),
            )
        )

        team_profit_loss_scalar = await session.scalar(
            select(func.sum(UserBalanceLog.value)).where(
                UserBalanceLog.user_id == current_user.id,
                UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                UserBalanceLog.trade_item.in_([
                    Constants.TRADE_ITEM["CONTRACT_TEAM_REWARD"],
                    Constants.TRADE_ITEM["CONTRACT_FLAT_REWARD"],
                ]),
            )
        )

        personal_fund_value_scalar = await session.scalar(
            select(func.sum(UserInvestment.amount)).where(
                UserInvestment.user_id == current_user.id,
                UserInvestment.status == 1,
            )
        )

        # ------------------- 统一的团队成员 ID 获取逻辑 (TeamPath + ExternalUser) -------------------
        pattern = f"%/{current_user.id}/%"
        # 1. 构建 TeamPath 来源的用户 ID 查询
        q_teampath_ids = select(TeamPath.user_id).where(TeamPath.all_parent_id.like(pattern))

        # 2. 构建 ExternalUser 来源的用户 ID 查询
        q_ext_ids = None
        
        current_ext_uid = await session.scalar(
            select(ExternalUser.uid).where(
                func.lower(ExternalUser.wallet_address) == func.lower(current_user.wallet_address)
            )
        )

        if current_ext_uid:
            # 递归查询 ExternalUser 下级
            cte_profit = select(ExternalUser.uid, ExternalUser.wallet_address).where(
                ExternalUser.parent_uid == current_ext_uid
            ).cte(name="ext_descendants_stats", recursive=True)
            
            child_alias_profit = aliased(ExternalUser)
            cte_profit = cte_profit.union_all(
                select(child_alias_profit.uid, child_alias_profit.wallet_address).join(
                    cte_profit, child_alias_profit.parent_uid == cte_profit.c.uid
                )
            )
            
            # 查询关联的 User ID
            q_ext_ids = select(User.id.label("user_id")).join(
                cte_profit, User.wallet_address == func.lower(cte_profit.c.wallet_address)
            ).where(cte_profit.c.wallet_address.isnot(None))

        # 3. 合并并去重 ID
        if q_ext_ids is not None:
            combined_stmt = union(q_teampath_ids, q_ext_ids)
            combined_subq = combined_stmt.subquery()
            target_user_id = combined_subq.c.user_id
        else:
            combined_subq = q_teampath_ids.subquery()
            target_user_id = combined_subq.c.user_id

        team_value_scalar = await session.scalar(
            select(func.sum(Position.amount))
            .join(combined_subq, Position.user_id == target_user_id)
        )

        team_fund_value_scalar = await session.scalar(
            select(func.sum(UserInvestment.amount))
            .join(combined_subq, UserInvestment.user_id == target_user_id)
            .where(
                UserInvestment.status == 1,
            )
        )

        personal_fund_profit_loss_sum_scalar = await session.scalar(
            select(func.sum(UserBalanceLog.value)).where(
                UserBalanceLog.user_id == current_user.id,
                UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                UserBalanceLog.trade_item == Constants.TRADE_ITEM["FINANCING_INCOME"],
            )
        )

        team_fund_profit_loss_sum_scalar = await session.scalar(
            select(func.sum(UserBalanceLog.value)).where(
                UserBalanceLog.user_id == current_user.id,
                UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                UserBalanceLog.trade_item.in_([
                    Constants.TRADE_ITEM["TEAM_REWARD"],
                    Constants.TRADE_ITEM["FLAT_REWARD"],
                ]),
            )
        )


        return SuccessResponse(data={
            "personal_value": str(personal_value_scalar or Decimal("0")), # 合约交易个人流水
            "team_value": str(team_value_scalar or Decimal("0")), # 合约交易团队流水
            "personal_profit_loss_sum": str(personal_profit_loss_scalar or Decimal("0")), # 合约交易个人收益
            "team_profit_loss_sum": str(team_profit_loss_scalar or Decimal("0")), # 合约交易团队收益
            "personal_fund_value": str(personal_fund_value_scalar or Decimal("0")), # 理财个人流水
            "team_fund_value": str(team_fund_value_scalar or Decimal("0")), # 理财团队流水
            "personal_fund_profit_loss_sum": str(personal_fund_profit_loss_sum_scalar or Decimal("0")), # 理财个人收益
            "team_fund_profit_loss_sum": str(team_fund_profit_loss_sum_scalar or Decimal("0")), # 理财团队收益
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve my statistics",
                    "details": str(e)
                }
            }
        )

def _resolve_chart_period(period: str, now: datetime) -> tuple[datetime | None, str, str]:
    if period == "1d":
        return now - timedelta(hours=24), "hour", "%Y-%m-%d %H:00"
    elif period == "1w":
        return now - timedelta(days=7), "day", "%Y-%m-%d"
    elif period == "1m":
        return now - timedelta(days=30), "day", "%Y-%m-%d"
    elif period == "3m":
        return now - timedelta(days=90), "week", "%Y-%m-%d"
    elif period == "ytd":
        return now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0), "week", "%Y-%m-%d"
    elif period == "1y":
        return now - timedelta(days=365), "month", "%Y-%m"
    else:  # all
        return None, "month", "%Y-%m"


@router.get(
    "/profit-chart",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="个人收益图表",
    description="按时间周期返回个人已结算持仓的盈亏序列，用于画折线图"
)
async def get_profit_chart(
    period: str = Query(default="1w", pattern="^(1d|1w|1m|3m|ytd|1y|all)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        now = datetime.now(timezone.utc)
        start_time, trunc_unit, date_fmt = _resolve_chart_period(period, now)

        time_col = func.date_trunc(trunc_unit, Position.settled_at).label("tb")
        conditions = [
            Position.user_id == current_user.id,
            Position.status == "SETTLED",
            Position.profit_loss.isnot(None),
        ]
        if start_time is not None:
            conditions.append(Position.settled_at >= start_time)

        base_query = (
            select(time_col, func.sum(Position.profit_loss).label("pl"))
            .where(*conditions)
            .group_by(time_col)
        )

        total = await session.scalar(
            select(func.count()).select_from(base_query.subquery())
        )

        result = await session.execute(
            base_query.order_by(time_col)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = result.all()

        items = [
            {"date": row.tb.strftime(date_fmt), "profit_loss": str(row.pl)}
            for row in rows
        ]

        return SuccessResponse(data={
            "period": period,
            "total": int(total or 0),
            "page": page,
            "page_size": page_size,
            "items": items,
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve profit chart data",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/fund-profit-chart",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="个人理财收益图表",
    description="按时间周期返回个人算力钱包收益序列，用于画折线图"
)
async def get_fund_profit_chart(
    period: str = Query(default="1w", pattern="^(1d|1w|1m|3m|ytd|1y|all)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        now = datetime.now(timezone.utc)
        start_time, trunc_unit, date_fmt = _resolve_chart_period(period, now)

        time_col = func.date_trunc(trunc_unit, UserPowerWalletLog.created_at).label("tb")
        conditions = [
            UserPowerWalletLog.user_id == current_user.id,
            UserPowerWalletLog.trade_type == Constants.TRADE_TYPE["INCOME"],
        ]
        if start_time is not None:
            conditions.append(UserPowerWalletLog.created_at >= start_time)

        base_query = (
            select(time_col, func.sum(UserPowerWalletLog.value).label("pl"))
            .where(*conditions)
            .group_by(time_col)
        )

        total = await session.scalar(
            select(func.count()).select_from(base_query.subquery())
        )

        result = await session.execute(
            base_query.order_by(time_col)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = result.all()

        items = [
            {"date": row.tb.strftime(date_fmt), "profit_loss": str(row.pl)}
            for row in rows
        ]

        return SuccessResponse(data={
            "period": period,
            "total": int(total or 0),
            "page": page,
            "page_size": page_size,
            "items": items,
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve fund profit chart data",
                    "details": str(e)
                }
            }
        )


@router.post(
    "/node/purchase",
    response_model=SuccessResponse[UserInfo],
    status_code=status.HTTP_200_OK,
    summary="购买节点",
    description="用户支付固定金额，购买节点（设置 user_level=4）"
)
async def purchase_node(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client),
):
    """
    购买节点接口
    
    业务规则：
    - 扣除用户固定金额（链 ID 0，平台内部资产）
    - 成功后将用户等级设置为 4
    - 记录余额支出日志（交易项目：NODE_PURCHASE）
    
    错误处理：
    - 余额不足返回 400
    - 其他错误返回 500
    """
    balance_service = BalanceService()
    user_service = UserService()
    data_dictionary_service = DataDictionaryService()
    token_symbol = Constants.PLATFORM_TOKEN_SYMBOL
    chain_id = 0

    lock_key = f"lock:node_purchase:{current_user.id}"
    try:
        acquired = await redis_client.acquire_lock(lock_key, ttl_seconds=30)
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.RATE_LIMIT_EXCEEDED,
                        "message": "Duplicate submission, please try again later",
                        "details": None,
                    },
                },
            )

        user = await user_service.get_user_by_id(
            user_id=current_user.id,
            session=session,
        )
        
        # 判断会员当前等级，如果等级大于或者等于4级，不能购买节点
        if user.user_level >= 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INTERNAL_ERROR,
                        "message": "User level has been upgraded, node purchase is not allowed",
                        "details": None
                    }
                }
            )

        # 查询余额并校验可用余额
        balance = await balance_service.get_or_create_balance(
            user_id=user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            token_address=None,
            session=session
        )

        # 查询数据字典获取手节点支付金额
        amount = await data_dictionary_service.get_data_dictionary_value(
            session=session,
            name="NODE_PAY_AMOUNT",
            default=Decimal("1000"),
        )

        available_balance = balance.balance - balance.frozen_balance
        if available_balance < amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INSUFFICIENT_BALANCE,
                        "message": f"Insufficient balance, node purchase requires {amount} {token_symbol}",
                        "details": {
                            "required": str(amount),
                            "symbol": token_symbol,
                            "available": str(available_balance)
                        }
                    }
                }
            )

        # 扣款并记录日志
        await balance_service.deduct_user_balance(
            user_id=user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            trade_item=Constants.TRADE_ITEM["NODE_PURCHASE"],
            title="Purchase Node",
            amount=amount,
            source_id=user.id,
            session=session
        )

        # 更新用户等级为 4
        user.user_level = 4
        user.user_level_type = 1
        await session.flush()
        await session.refresh(user)
        await session.commit()

        await redis_client.release_lock(lock_key)
        return SuccessResponse(
            data=UserInfo.model_validate(user)
        )
    except HTTPException as http_exc:
        # 业务错误时释放锁（429 重复提交除外）
        if getattr(http_exc, "status_code", None) != status.HTTP_429_TOO_MANY_REQUESTS:
            await redis_client.release_lock(lock_key)
        raise
    except Exception as e:
        await session.rollback()
        await redis_client.release_lock(lock_key)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to purchase node",
                    "details": None
                }
            }
        )


@router.post(
    "/join_investment",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="参与投资",
    description="使用 USDT 和 TAKER 参与投资（内部资产入金）"
)
async def join_investment(
    req: JoinInvestmentRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client),
):
    """
    参与投资接口
    
    业务逻辑：
    1. 计算所需的 USDT 和 TAKER 数量
       - usdt_amount = amount / 2
       - taker_amount = (amount / 2) / TAKER_CURRENT_PRICE
    2. 检查用户余额是否充足
    3. 扣除余额并记录日志
    4. 创建投资记录 (source_type=2)
    5. 写入分销队列 (DistributionHandleQueue)
    """
    lock_key = f"lock:join_investment:{current_user.id}"
    try:
        acquired = await redis_client.acquire_lock(lock_key, ttl_seconds=30)
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.RATE_LIMIT_EXCEEDED,
                        "message": "Duplicate submission, please try again later",
                        "details": None,
                    },
                },
            )

        amount = Decimal(req.amount)
        if amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.PARAM_ERROR,
                        "message": "Amount must be greater than 0",
                        "details": None
                    }
                }
            )

        data_dictionary_service = DataDictionaryService()
        balance_service = BalanceService()

        # 1. 计算所需金额
        taker_price = await data_dictionary_service.get_data_dictionary_value(
            session=session,
            name="TAKER_CURRENT_PRICE",
            default=Decimal("1")
        )
        
        half_amount = amount / Decimal("2")
        usdt_amount = half_amount
        taker_amount = half_amount / (taker_price or Decimal("1"))

        # 2. 检查余额
        # 检查 USDT (Chain ID 1)
        usdt_balance = await balance_service.get_or_create_balance(
            user_id=current_user.id,
            chain_id=1,
            token_symbol="USDT",
            token_address=None,
            session=session
        )
        
        usdt_available = usdt_balance.balance - usdt_balance.frozen_balance
        if usdt_available < usdt_amount:
             raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INSUFFICIENT_BALANCE,
                        "message": "Insufficient USDT available balance",
                        "details": {
                            "required": str(usdt_amount),
                            "available": str(usdt_available),
                            "total": str(usdt_balance.balance),
                            "frozen": str(usdt_balance.frozen_balance)
                        }
                    }
                }
            )

        # 检查 TAKER (Chain ID 0)
        taker_balance = await balance_service.get_or_create_balance(
            user_id=current_user.id,
            chain_id=0,
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            token_address=None,
            session=session
        )
        
        taker_available = taker_balance.balance - taker_balance.frozen_balance
        if taker_available < taker_amount:
             raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INSUFFICIENT_BALANCE,
                        "message": "Insufficient TAKER available balance",
                        "details": {
                            "required": str(taker_amount),
                            "available": str(taker_available),
                            "total": str(taker_balance.balance),
                            "frozen": str(taker_balance.frozen_balance)
                        }
                    }
                }
            )

        # 3. 创建投资记录
        investment = UserInvestment(
            user_id=current_user.id,
            amount=amount,
            usdt_quantity=usdt_amount,
            token_quantity=taker_amount,
            power_ratio=Decimal("0"),
            power_value=Decimal("0"),
            source_type=2,  # 内部资产入金
            hash=None,
            status=1,
        )

        session.add(investment)
        await session.flush() # 获取 ID

        # 4. 扣除余额
        # 扣除 USDT
        await balance_service.deduct_user_balance(
            user_id=current_user.id,
            chain_id=1,
            token_symbol="USDT",
            trade_item=Constants.TRADE_ITEM["JOIN_FINANCING"],
            title="Join Financing (USDT)",
            amount=usdt_amount,
            source_id=investment.id,
            session=session
        )

        # 扣除 TAKER
        await balance_service.deduct_user_balance(
            user_id=current_user.id,
            chain_id=0,
            token_symbol=Constants.PLATFORM_TOKEN_SYMBOL,
            trade_item=Constants.TRADE_ITEM["JOIN_FINANCING"],
            title="Join Financing (TAKER)",
            amount=taker_amount,
            source_id=investment.id,
            session=session
        )

        # 5. 写入分销队列
        handle_queue = DistributionHandleQueue(
            source_id=investment.id,
            type=Constants.HANDLE_TYPE["PURCHASE_FUND"],
            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
        )
        session.add(handle_queue)
        
        # 提交事务
        await session.commit()

        await redis_client.release_lock(lock_key)
        return SuccessResponse(data={"id": investment.id})

    except HTTPException as http_exc:
        # 业务错误时释放锁（429 重复提交除外）
        if getattr(http_exc, "status_code", None) != status.HTTP_429_TOO_MANY_REQUESTS:
            await redis_client.release_lock(lock_key)
        raise
    except Exception as e:
        await session.rollback()
        await redis_client.release_lock(lock_key)
        logger.error(f"参与投资失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to join investment",
                    "details": str(e)
                }
            }
        )

@router.get(
    "/recharge/address",
    response_model=SuccessResponse[RechargeAddressResponse],
    status_code=status.HTTP_200_OK,
    summary="获取充值地址",
    description="用户查询充值地址"
)
async def recharge_address(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """
    获取充值地址接口
    
    业务规则：
    - 返回用户的充值地址
    
    错误处理：
    - 其他错误返回 500
    """

    data_dictionary_service = DataDictionaryService()

    try:

        # 获取接口密码信息
        password = await data_dictionary_service.get_data_dictionary_string(
            session=session,
            name="INTERFACE_PASSWORD",
        )

        #调用第三方接口获取用户充值地址
        response = await get_recharge_address(current_user.id, encrypt(password))
        if response.success:
            recharge_address = response.data
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INTERNAL_ERROR,
                        "message": "Failed to retrieve deposit address",
                        "details": response.error.details
                    }
                }
            )

        # 返回用户的充值地址
        return SuccessResponse[RechargeAddressResponse](
            data=RechargeAddressResponse(
                recharge_address=recharge_address
            )
        )
    except HTTPException:
        # 直接抛出业务异常
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve deposit address",
                    "details": str(e)
                }
            }
        )

async def get_recharge_address(user_id: int, password: str):
    url = getattr(settings, "CHAIN_SERVICE_URL", "")
    timeout = 5.0
    try:
        if url:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url + "/getUserAddress", json={
                    "userId": user_id,
                    "password": password
                })
                if resp.status_code != 200:
                    return ErrorResponse(
                        error={
                            "code": ErrorCode.INTERNAL_ERROR,
                            "message": "Third-party API call failed",
                            "details": {"status_code": resp.status_code}
                        }
                    )
                data = resp.json()
                addr = data.get("data")
                if not addr or not isinstance(addr, str):
                    return ErrorResponse(
                        error={
                            "code": ErrorCode.INTERNAL_ERROR,
                            "message": "Invalid response from third-party service",
                            "details": {"data": data}
                        }
                    )
                return SuccessResponse[str](data=addr)
        pseudo_addr = f"0xbef9e61e0370dff0761ca3a87d510670f07fcb2b"
        return SuccessResponse[str](data=pseudo_addr)
    except Exception as exc:
        return ErrorResponse(
            error={
                "code": ErrorCode.INTERNAL_ERROR,
                "message": "Third-party API exception",
                "details": {"error": str(exc)}
            }
        )


@router.get(
    "/referrals/overview",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="获取推荐人概览",
    description="用户查询推荐人概览"
)
async def get_referrals_overview(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    type: int = Query(default=0, ge=0, le=1, description="统计类型：0按持仓逻辑，1按算力钱包逻辑"),
):
    try:
        # 使用 Redis 缓存优化团队和直推人数统计
        redis_client = await get_redis_client()
        cache_key = f"referral:counts:{current_user.id}"
        cached_data = await redis_client.get(cache_key)
        
        team_count_val = 0
        direct_count_val = 0
        current_ext_uid = None  # 初始化变量
        
        if cached_data:
            try:
                data = json.loads(cached_data)
                team_count_val = data.get("team_count", 0)
                direct_count_val = data.get("direct_count", 0)
            except Exception as e:
                logger.error(f"Failed to parse referral counts cache: {e}")
                cached_data = None
        
        if not cached_data:
            # 缓存未命中，执行数据库查询计算
            
            # 公共步骤: 获取当前用户在 ExternalUser 表中的 uid
            current_ext_uid = None
            if current_user.wallet_address:
                current_ext_uid = await session.scalar(
                    select(ExternalUser.uid).where(
                        func.lower(ExternalUser.wallet_address) == func.lower(current_user.wallet_address)
                    )
                )
                
            # --- 计算团队总人数(去重逻辑) ---
            pattern_self = f"%/{current_user.id}/%"
            
            # 步骤 1: 构建 User 表来源的钱包地址查询 (User表钱包地址不为空)
            q_user_team_wallets = select(func.lower(User.wallet_address)).select_from(TeamPath).join(
                User, User.id == TeamPath.user_id
            ).where(
                TeamPath.all_parent_id.like(pattern_self),
                User.wallet_address.isnot(None)
            )
            
            # 步骤 2: 构建 User 表中没有钱包地址的下级数量
            count_user_team_no_wallet = await session.scalar(
                select(func.count(TeamPath.user_id)).select_from(TeamPath).join(
                    User, User.id == TeamPath.user_id
                ).where(
                    TeamPath.all_parent_id.like(pattern_self),
                    User.wallet_address.is_(None)
                )
            )
            
            # 步骤 3: 构建 ExternalUser 表来源的钱包地址查询 (递归查询所有下级)
            q_ext_team_wallets = None
            count_ext_team_no_wallet = 0
            
            if current_ext_uid:
                # 3.1 递归CTE查询所有 ExternalUser 下级
                cte = select(ExternalUser.uid, ExternalUser.wallet_address).where(
                    ExternalUser.parent_uid == current_ext_uid
                ).cte(name="ext_descendants", recursive=True)
                
                child_alias = aliased(ExternalUser)
                cte = cte.union_all(
                    select(child_alias.uid, child_alias.wallet_address).join(
                        cte, child_alias.parent_uid == cte.c.uid
                    )
                )
                
                # 3.2 有钱包地址的 ExternalUser 下级 (参与去重)
                q_ext_team_wallets = select(func.lower(cte.c.wallet_address)).where(
                    cte.c.wallet_address.isnot(None)
                )
                
                # 3.3 没有钱包地址的 ExternalUser 下级 (直接计数，不参与去重)
                count_ext_team_no_wallet = await session.scalar(
                    select(func.count(cte.c.uid)).where(
                        cte.c.wallet_address.is_(None)
                    )
                )
                
            # 步骤 4: 合并并计数
            count_team_wallets = 0
            if q_ext_team_wallets is not None:
                u_stmt = union(q_user_team_wallets, q_ext_team_wallets)
                subq = u_stmt.subquery()
                count_team_wallets = await session.scalar(
                    select(func.count()).select_from(subq)
                )
            else:
                count_team_wallets = await session.scalar(
                    select(func.count(func.distinct(User.wallet_address))).select_from(TeamPath).join(
                        User, User.id == TeamPath.user_id
                    ).where(
                        TeamPath.all_parent_id.like(pattern_self),
                        User.wallet_address.isnot(None)
                    )
                )
                
            team_count_val = (count_team_wallets or 0) + (count_user_team_no_wallet or 0) + (count_ext_team_no_wallet or 0)
            
            # --- 计算直推人数(去重逻辑) ---
            # 步骤 1: 构建 User 表来源的钱包地址查询 (User表钱包地址不为空)
            q_user_direct_wallets = select(func.lower(User.wallet_address)).where(
                User.referrer_id == current_user.id
            )
            
            # 步骤 2: 构建 ExternalUser 表来源的钱包地址查询 (只查询有钱包地址的)
            q_ext_direct_wallets = None
            count_ext_direct_no_wallet = 0
            
            if current_ext_uid:
                # 2.1 有钱包地址的 ExternalUser 直推下级
                q_ext_direct_wallets = select(func.lower(ExternalUser.wallet_address)).where(
                    ExternalUser.parent_uid == current_ext_uid,
                    ExternalUser.wallet_address.isnot(None)
                )
                
                # 2.2 没有钱包地址的 ExternalUser 直推下级
                count_ext_direct_no_wallet = await session.scalar(
                    select(func.count(ExternalUser.uid)).where(
                        ExternalUser.parent_uid == current_ext_uid,
                        ExternalUser.wallet_address.is_(None)
                    )
                )
                
            # 步骤 3: 合并并计数
            count_direct_wallets = 0
            if q_ext_direct_wallets is not None:
                u_direct_stmt = union(q_user_direct_wallets, q_ext_direct_wallets)
                subq_direct = u_direct_stmt.subquery()
                count_direct_wallets = await session.scalar(
                    select(func.count()).select_from(subq_direct)
                )
            else:
                count_direct_wallets = await session.scalar(
                    select(func.count(func.distinct(User.wallet_address))).where(
                        User.referrer_id == current_user.id
                    )
                )
                
            direct_count_val = (count_direct_wallets or 0) + (count_ext_direct_no_wallet or 0)
            
            # 设置缓存 (5分钟)
            await redis_client.set(
                cache_key,
                json.dumps({"team_count": team_count_val, "direct_count": direct_count_val}),
                expire=300
            )

        # ------------------- 统一的团队成员 ID 获取逻辑 (TeamPath + ExternalUser) -------------------
        pattern_self = f"%/{current_user.id}/%"
        
        # 1. 构建 TeamPath 来源的用户 ID 查询
        q_teampath_ids = select(TeamPath.user_id).where(TeamPath.all_parent_id.like(pattern_self))

        # 2. 构建 ExternalUser 来源的用户 ID 查询
        q_ext_ids = None
        
        # 重新获取 current_ext_uid (如果之前缓存命中则未获取)
        if current_ext_uid is None and current_user.wallet_address:
             current_ext_uid = await session.scalar(
                select(ExternalUser.uid).where(
                    func.lower(ExternalUser.wallet_address) == func.lower(current_user.wallet_address)
                )
            )

        if current_ext_uid:
            # 递归查询 ExternalUser 下级
            cte_profit = select(ExternalUser.uid, ExternalUser.wallet_address).where(
                ExternalUser.parent_uid == current_ext_uid
            ).cte(name="ext_descendants_profit", recursive=True)
            
            child_alias_profit = aliased(ExternalUser)
            cte_profit = cte_profit.union_all(
                select(child_alias_profit.uid, child_alias_profit.wallet_address).join(
                    cte_profit, child_alias_profit.parent_uid == cte_profit.c.uid
                )
            )
            
            # 查询关联的 User ID
            # User 表中的 wallet_address 统一为小写，直接匹配可利用索引
            q_ext_ids = select(User.id.label("user_id")).join(
                cte_profit, User.wallet_address == func.lower(cte_profit.c.wallet_address)
            ).where(cte_profit.c.wallet_address.isnot(None))

        # 3. 合并并去重 ID (得到最终的目标用户 ID 列表)
        if q_ext_ids is not None:
            combined_stmt = union(q_teampath_ids, q_ext_ids)
            combined_subq = combined_stmt.subquery()
            target_user_id = combined_subq.c.user_id
        else:
            combined_subq = q_teampath_ids.subquery()
            target_user_id = combined_subq.c.user_id
        # -----------------------------------------------------------------------------------------

        team_value_scalar = await session.scalar(
            select(UserStatistics.team_value).where(UserStatistics.user_id == current_user.id)
        )

        if type == 0:
            effective_self_scalar = await session.scalar(
                select(func.count(func.distinct(target_user_id)))
                .join(Position, Position.user_id == target_user_id)
            )
            team_profit_scalar = await session.scalar(
                select(func.sum(UserBalanceLog.value)).where(
                    UserBalanceLog.user_id == current_user.id,
                    UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                    UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                    UserBalanceLog.trade_item.in_([
                        Constants.TRADE_ITEM["CONTRACT_TEAM_REWARD"],
                        Constants.TRADE_ITEM["CONTRACT_FLAT_REWARD"],
                    ]),
                )
            )
            team_flow_scalar = team_value_scalar
            user_level_value = current_user.user_level
        else:
            # 计算有效用户数
            effective_self_scalar = await session.scalar(
                select(func.count(func.distinct(target_user_id)))
                .join(UserPowerWallet, UserPowerWallet.user_id == target_user_id)
                .where(
                    UserPowerWallet.effective_status == 1,
                )
            )

            # 计算团队收益
            team_profit_scalar = await session.scalar(
                select(func.sum(UserBalanceLog.value)).where(
                    UserBalanceLog.user_id == current_user.id,
                    UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                    UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                    UserBalanceLog.trade_item.in_([
                        Constants.TRADE_ITEM["TEAM_REWARD"],
                        Constants.TRADE_ITEM["FLAT_REWARD"],
                    ]),
                )
            )
            
            # 计算团队流水
            team_flow_scalar = await session.scalar(
                select(func.sum(UserInvestment.amount))
                .join(combined_subq, UserInvestment.user_id == target_user_id)
                .where(
                    UserInvestment.status == 1,
                )
            )
            
            user_level_self_wallet = await session.scalar(
                select(UserPowerWallet.level).where(UserPowerWallet.user_id == current_user.id)
            )
            user_level_value = int(user_level_self_wallet or 0)

        # ------------------- 构建直推列表查询 (User + ExternalUser) -------------------
        # 1. User 部分查询
        if type == 0:
             q_user_list = select(
                User.id.label("id"),
                func.lower(User.wallet_address).label("wallet_address"),
                User.user_level.label("user_level"),
                User.created_at.label("created_at")
            ).where(User.referrer_id == current_user.id)
        else:
             # type=1: 使用 UserPowerWallet.level
             q_user_list = select(
                User.id.label("id"),
                func.lower(User.wallet_address).label("wallet_address"),
                func.coalesce(UserPowerWallet.level, 0).label("user_level"),
                User.created_at.label("created_at")
            ).select_from(User).outerjoin(
                UserPowerWallet, UserPowerWallet.user_id == User.id
            ).where(User.referrer_id == current_user.id)

        # 2. ExternalUser 部分查询
        q_ext_list = None
        if current_ext_uid:
            # 子查询：检查是否存在对应的 User
            user_exists_stmt = exists(
                select(1).where(
                    func.lower(User.wallet_address) == func.lower(ExternalUser.wallet_address)
                )
            )
            
            q_ext_list = select(
                ExternalUser.uid.label("id"),
                # 如果 wallet_address 为空，优先返回 uno，如果 uno 为空才返回 uid
                func.coalesce(
                    func.lower(ExternalUser.wallet_address),
                    ExternalUser.uno,
                    cast(ExternalUser.uid, String)
                ).label("wallet_address"),
                literal(0).label("user_level"),
                ExternalUser.created_at.label("created_at")
            ).where(
                ExternalUser.parent_uid == current_ext_uid,
                or_(
                    ExternalUser.wallet_address.is_(None),
                    ~user_exists_stmt
                )
            )

        # 3. 合并查询
        if q_ext_list is not None:
            combined_stmt = union(q_user_list, q_ext_list)
        else:
            combined_stmt = q_user_list
            
        subq_list = combined_stmt.subquery()
        
        # 4. 获取总数
        count_stmt = select(func.count()).select_from(subq_list)
        total_scalar = await session.scalar(count_stmt)
        
        # 5. 获取分页列表
        list_stmt = select(
            subq_list.c.id,
            subq_list.c.wallet_address,
            subq_list.c.user_level,
            subq_list.c.created_at
        ).select_from(subq_list).order_by(
            subq_list.c.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size)
        
        result_list = await session.execute(list_stmt)
        rows = result_list.all()
        
        direct_items = []
        for row in rows:
            direct_items.append({
                "id": row.id,
                "wallet_address": row.wallet_address,
                "user_level": row.user_level,
            })

        return SuccessResponse(data={
            "user_level": user_level_value,
            "direct_count": direct_count_val,
            "team_count": team_count_val,
            "team_effective_count": int(effective_self_scalar or 0),
            "team_profit": str(team_profit_scalar or Decimal("0")),
            "team_flow": str(team_flow_scalar or Decimal("0")),
            "direct_referrals": {
                "total": int(total_scalar or 0),
                "page": page,
                "page_size": page_size,
                "items": direct_items,
            },
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve invitation list",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/referrals/member-stats",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="获取团队成员统计数据",
    description="获取指定直推用户的团队统计数据（有效人数、团队收益、团队流水），包含因断链而无法通过TeamPath统计到的下级数据"
)
async def get_referral_member_stats(
    member_id: int = Query(..., description="直推成员的用户ID"),
    type: int = Query(default=0, ge=0, le=1, description="统计类型：0按持仓逻辑，1按算力钱包逻辑"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        # 1. 获取当前用户的 external_uid (用于验证外部直推关系)
        current_ext_uid = None
        if current_user.wallet_address:
            current_ext_uid = await session.scalar(
                select(ExternalUser.uid).where(
                    func.lower(ExternalUser.wallet_address) == func.lower(current_user.wallet_address)
                )
            )

        # 2. 尝试查找 User (内部直推)
        member_user = None
        # User.id 是 int32，如果传入的 member_id 超出范围，说明不是 User ID，直接跳过
        if member_id <= 2147483647:
            stmt_user = select(User).where(
                User.id == member_id,
                User.referrer_id == current_user.id
            )
            member_user = (await session.execute(stmt_user)).scalar_one_or_none()

        # 3. 如果没找到 User，尝试查找 ExternalUser (外部直推)
        member_ext = None
        if not member_user and current_ext_uid:
            stmt_ext = select(ExternalUser).where(
                ExternalUser.uid == member_id,
                ExternalUser.parent_uid == current_ext_uid
            )
            member_ext = (await session.execute(stmt_ext)).scalar_one_or_none()

        if not member_user and not member_ext:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found or not your direct referral"
            )

        # 4. 准备基础信息
        if member_user:
            real_member_id = member_user.id
            real_wallet = member_user.wallet_address
            # 获取成员在 ExternalUser 表中的 uid
            member_ext_uid = None
            if member_user.wallet_address:
                member_ext_uid = await session.scalar(
                    select(ExternalUser.uid).where(
                        func.lower(ExternalUser.wallet_address) == func.lower(member_user.wallet_address)
                    )
                )
        else:
            # 外部用户：ID就是UID，钱包地址显示UID字符串
            real_member_id = member_ext.uid
            real_wallet = str(member_ext.uid)
            member_ext_uid = member_ext.uid

        # ------------------- 统一的团队成员 ID 获取逻辑 (TeamPath + ExternalUser) -------------------
        
        # 1. 构建 TeamPath 来源的用户 ID 查询
        q_teampath_ids = None
        if member_user:
            pattern_member = f"%/{member_user.id}/%"
            q_teampath_ids = select(TeamPath.user_id).where(TeamPath.all_parent_id.like(pattern_member))

        # 2. 构建 ExternalUser 来源的用户 ID 查询
        q_ext_ids = None
        if member_ext_uid:
            # 递归查询 ExternalUser 下级
            cte_profit = select(ExternalUser.uid, ExternalUser.wallet_address).where(
                ExternalUser.parent_uid == member_ext_uid
            ).cte(name="member_ext_descendants_stats", recursive=True)
            
            child_alias_profit = aliased(ExternalUser)
            cte_profit = cte_profit.union_all(
                select(child_alias_profit.uid, child_alias_profit.wallet_address).join(
                    cte_profit, child_alias_profit.parent_uid == cte_profit.c.uid
                )
            )
            
            # 查询关联的 User ID
            # User 表中的 wallet_address 统一为小写，直接匹配可利用索引
            q_ext_ids = select(User.id.label("user_id")).join(
                cte_profit, User.wallet_address == func.lower(cte_profit.c.wallet_address)
            ).where(cte_profit.c.wallet_address.isnot(None))

        # 3. 合并并去重 ID (得到最终的目标用户 ID 列表)
        combined_stmt = None
        if q_teampath_ids is not None and q_ext_ids is not None:
            combined_stmt = union(q_teampath_ids, q_ext_ids)
        elif q_teampath_ids is not None:
            combined_stmt = q_teampath_ids
        elif q_ext_ids is not None:
            combined_stmt = q_ext_ids
            
        # 如果两者都为空（理论上不可能，除非没有下级且没有team），但这里是构建查询对象
        if combined_stmt is not None:
            combined_subq = combined_stmt.subquery()
            target_user_id = combined_subq.c.user_id
        else:
            # 创建一个空的子查询，避免后续报错
            combined_subq = select(literal(0).label("user_id")).where(literal(False)).subquery()
            target_user_id = combined_subq.c.user_id

        # -----------------------------------------------------------------------------------------

        # 优化：team_count 使用复合查询统计 (TeamPath + ExternalUser)
        team_count = await session.scalar(
            select(func.count(func.distinct(combined_subq.c.user_id)))
        ) or 0
        
        team_value_scalar = Decimal("0")
        if member_user:
            team_value_scalar = await session.scalar(
                select(UserStatistics.team_value).where(UserStatistics.user_id == member_user.id)
            ) or Decimal("0")

        # 获取直推人数
        # 混合逻辑：User.referrer_id = member.id (TeamPath逻辑) OR ExternalUser.parent_uid = member_ext_uid (ExternalUser逻辑)
        
        # 1. TeamPath逻辑
        q_direct_tp = None
        if member_user:
            q_direct_tp = select(User.id.label("uid")).where(User.referrer_id == member_user.id)

        # 2. ExternalUser逻辑
        q_direct_ext = None
        if member_ext_uid:
            # 子查询：检查是否存在对应的 User
            user_exists_subq = exists(
                select(1).where(
                    func.lower(User.wallet_address) == func.lower(ExternalUser.wallet_address)
                )
            )
            
            q_direct_ext = select(ExternalUser.uid.label("uid")).where(
                ExternalUser.parent_uid == member_ext_uid,
                or_(
                    ExternalUser.wallet_address.is_(None),
                    ~user_exists_subq
                )
            )
        
        # 3. 合并去重
        direct_count = 0
        combined_direct_stmt = None
        
        if q_direct_tp is not None and q_direct_ext is not None:
            combined_direct_stmt = union(q_direct_tp, q_direct_ext)
        elif q_direct_tp is not None:
            combined_direct_stmt = q_direct_tp
        elif q_direct_ext is not None:
            combined_direct_stmt = q_direct_ext
            
        if combined_direct_stmt is not None:
            combined_direct_subq = combined_direct_stmt.subquery()
            direct_count = await session.scalar(select(func.count(func.distinct(combined_direct_subq.c.uid)))) or 0


        # 获取用户等级
        user_level = 0
        if member_user:
            if type == 0:
                user_level = member_user.user_level
            else:
                 user_level_wallet = await session.scalar(
                    select(UserPowerWallet.level).where(UserPowerWallet.user_id == member_user.id)
                )
                 user_level = int(user_level_wallet or 0)

        team_profit = Decimal("0")
        team_flow = Decimal("0")

        if type == 0:
            # 1. 统计下级收益
            if member_user:
                team_profit = await session.scalar(
                    select(func.sum(UserBalanceLog.value)).where(
                        UserBalanceLog.user_id == real_member_id,
                        UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                        UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                        UserBalanceLog.trade_item.in_([
                            Constants.TRADE_ITEM["CONTRACT_TEAM_REWARD"],
                            Constants.TRADE_ITEM["CONTRACT_FLAT_REWARD"],
                        ]),
                    )
                ) or Decimal("0")
            
            team_flow = team_value_scalar
        else:
            # 计算团队收益 (包含 member 自己)
            if member_user:
                team_profit = await session.scalar(
                    select(func.sum(UserBalanceLog.value)).where(
                        UserBalanceLog.user_id == real_member_id,
                        UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
                        UserBalanceLog.trade_type == Constants.TRADE_TYPE["INCOME"],
                        UserBalanceLog.trade_item.in_([
                            Constants.TRADE_ITEM["TEAM_REWARD"],
                            Constants.TRADE_ITEM["FLAT_REWARD"],
                        ]),
                    )
                ) or Decimal("0")
            
            # 计算团队流水 (包含 member 自己)
            team_flow_sub = await session.scalar(
                select(func.sum(UserInvestment.amount))
                .join(combined_subq, UserInvestment.user_id == target_user_id)
                .where(
                    UserInvestment.status == 1,
                )
            ) or Decimal("0")
            
            member_flow = Decimal("0")
            if member_user:
                member_flow = await session.scalar(
                    select(func.sum(UserInvestment.amount))
                    .where(
                        UserInvestment.user_id == member_user.id,
                        UserInvestment.status == 1
                    )
                ) or Decimal("0")
            
            team_flow = team_flow_sub + member_flow

        return SuccessResponse(data={
            "member_id": real_member_id,
            "wallet_address": real_wallet,
            "user_level": user_level,
            "team_count": team_count + 1, # 包含查询的直推用户
            "direct_count": direct_count,
            "team_profit": str(team_profit),
            "team_flow": str(team_flow)
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve member stats",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/fix-team-data",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="修复团队数据",
    description="查询users表中referrer_id不为空的用户，修复该用户在TeamPath表和team_relations表没有数据的情况"
)
async def fix_team_data(
    session: AsyncSession = Depends(get_db)
):
    try:
        # 1. 查询所有有推荐人的用户
        stmt = select(User).where(User.referrer_id.is_not(None))
        result = await session.execute(stmt)
        users = result.scalars().all()
        
        logger.info(f"Start fixing team data. Found {len(users)} users with referrer.")

        fixed_path_count = 0
        fixed_relation_count = 0
        
        # 定义递归修复 TeamPath 的函数
        # 增加 visited 集合防止循环引用
        async def ensure_team_path(target_user_id: int, visited: set = None) -> Optional[TeamPath]:
            if visited is None:
                visited = set()
            
            if target_user_id in visited:
                logger.error(f"Circular reference detected for user_id={target_user_id}, path={visited}")
                return None
            
            visited.add(target_user_id)
            
            nonlocal fixed_path_count
            
            # 1. 检查 TeamPath 是否已存在
            stmt_tp = select(TeamPath).where(TeamPath.user_id == target_user_id)
            result_tp = await session.execute(stmt_tp)
            tp = result_tp.scalar_one_or_none()
            if tp:
                return tp
                
            # 2. 获取用户信息以找到推荐人
            stmt_u = select(User).where(User.id == target_user_id)
            result_u = await session.execute(stmt_u)
            target_user = result_u.scalar_one_or_none()
            
            if not target_user or target_user.referrer_id is None:
                # 没有推荐人，属于顶层用户，通常不需要 TeamPath 或逻辑不同
                # 这里假设顶层用户不创建 TeamPath (参考 create_user 逻辑)
                return None
                
            # 3. 递归确保推荐人有 TeamPath
            parent_tp = await ensure_team_path(target_user.referrer_id, visited.copy())
            
            # 4. 创建当前用户的 TeamPath
            if parent_tp is None:
                 all_parent_id = "/" + str(target_user.referrer_id) + "/"
            else:
                 all_parent_id = "/" + str(target_user.referrer_id) + parent_tp.all_parent_id
            
            new_tp = TeamPath(
                user_id=target_user_id,
                parent_id=target_user.referrer_id,
                all_parent_id=all_parent_id
            )
            session.add(new_tp)
            await session.flush() # 确保后续查询可见
            fixed_path_count += 1
            logger.info(f"Fixed TeamPath for user_id={target_user_id}, referrer_id={target_user.referrer_id}")
            return new_tp

        for index, user in enumerate(users):
            if (index + 1) % 100 == 0:
                logger.info(f"Processing user {index + 1}/{len(users)}...")
                await session.commit() # 分批提交
                
                # Commit 后 user 对象可能会过期，重新获取一下比较保险，虽然 session 配置可能允许自动刷新
                # 但为了稳健性，我们在循环体内部只用 user.id
            
            current_user_id = user.id

            # 2. 检查并修复 TeamPath (使用递归逻辑)
            try:
                team_path = await ensure_team_path(current_user_id)
            except Exception as e:
                logger.error(f"Error processing user {current_user_id}: {str(e)}")
                continue
                
            # 3. 检查 TeamRelation
            # 解析 all_parent_id
            if team_path and team_path.all_parent_id:
                all_parent_id_str = team_path.all_parent_id.strip('/')
                if all_parent_id_str:
                    parent_ids = all_parent_id_str.split('/')
                    for i, parent_id_str in enumerate(parent_ids):
                        try:
                            parent_id = int(parent_id_str)
                        except ValueError:
                            continue
                        
                        # 检查关系是否存在
                        stmt_relation = select(TeamRelation).where(
                            TeamRelation.user_id == parent_id,
                            TeamRelation.subordinate_id == current_user_id
                        )
                        relation_result = await session.execute(stmt_relation)
                        relation = relation_result.scalar_one_or_none()
                        
                        if not relation:
                            new_relation = TeamRelation(
                                user_id=parent_id,
                                subordinate_id=current_user_id,
                                level=i + 1
                            )
                            session.add(new_relation)
                            fixed_relation_count += 1
                            logger.info(f"Fixed TeamRelation: parent={parent_id} -> sub={current_user_id} (level={i+1})")
        
        await session.commit()
        logger.info(f"Fix team data completed. Fixed paths: {fixed_path_count}, Fixed relations: {fixed_relation_count}")
        
        return SuccessResponse(
            data={
                "fixed_path_count": fixed_path_count,
                "fixed_relation_count": fixed_relation_count
            }
        )
    except Exception as e:
        logger.error(f"Fix team data failed: {str(e)}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to fix team data",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/investments",
    response_model=SuccessResponse[UserInvestmentListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取基金申购记录",
    description="获取当前用户的基金申购记录（状态为成功），支持分页"
)
async def get_user_investments(
    page: int = Query(default=1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页数量（1-100）"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """
    获取基金申购记录端点
    """
    try:
        # 计算偏移量
        offset = (page - 1) * page_size
        
        # 构建查询
        query = select(UserInvestment).where(
            UserInvestment.user_id == current_user.id,
            UserInvestment.status == 1
        )
        
        # 获取总数
        count_query = select(func.count()).select_from(query.subquery())
        total = await session.scalar(count_query)
        
        # 获取分页数据
        result = await session.execute(
            query.order_by(UserInvestment.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        investments = result.scalars().all()
        
        # 转换为响应模型
        items = [
            UserInvestmentItem(
                amount=str(inv.amount),
                usdt_quantity=str(inv.usdt_quantity),
                token_quantity=str(inv.token_quantity),
                power_ratio=str(inv.power_ratio),
                power_value=str(inv.power_value),
                type=0 if inv.source_type == 0 else 1,
                created_at=inv.created_at
            )
            for inv in investments
        ]
        
        return SuccessResponse(data=UserInvestmentListResponse(
            total=total or 0,
            page=page,
            page_size=page_size,
            items=items
        ))
    except Exception as e:
        logger.error(f"获取基金申购记录失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve fund subscription records",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/earnings",
    response_model=SuccessResponse[UserBalanceLogListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取基金收益记录",
    description="获取当前用户的基金收益记录，支持分页"
)
async def get_user_earnings(
    page: int = Query(default=1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页数量（1-100）"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        offset = (page - 1) * page_size

        query = select(UserBalanceLog).where(
            UserBalanceLog.user_id == current_user.id,
            UserBalanceLog.token_symbol == "TAKER",
            UserBalanceLog.trade_type == 0,
            UserBalanceLog.trade_item == 4,
        )

        count_query = select(func.count()).select_from(query.subquery())
        total = await session.scalar(count_query)

        result = await session.execute(
            query.order_by(UserBalanceLog.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        logs = result.scalars().all()

        items = [
            UserBalanceLogItem(
                token_symbol=log.token_symbol,
                trade_type=log.trade_type,
                trade_item=log.trade_item,
                value=str(log.value),
                title=log.title,
                created_at=log.created_at,
            )
            for log in logs
        ]

        return SuccessResponse(
            data=UserBalanceLogListResponse(
                total=total or 0,
                page=page,
                page_size=page_size,
                items=items,
            )
        )
    except Exception as e:
        logger.error(f"获取基金收益记录失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve fund income records",
                    "details": str(e),
                }
            },
        )

@router.post(
    "/manual-investment",
    response_model=SuccessResponse[str],
    status_code=status.HTTP_200_OK,
    summary="手动添加投资记录",
    description="管理员手动添加投资记录，需要验证密码"
)
async def manual_add_investment(
    request: ManualInvestmentRequest,
    session: AsyncSession = Depends(get_db)
):
    """
    手动添加投资记录端点
    
    Args:
        request: 请求参数，包含 uid, amount, password
        session: 数据库会话
        
    Returns:
        SuccessResponse: 成功响应
    """
    try:
        # 1. 验证密码
        if request.password != "planet@2017":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid password"
            )
            
        # 2. 获取外部用户信息
        external_user = await session.scalar(
            select(ExternalUser).where(ExternalUser.uid == request.uid)
        )
        if not external_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"External user with uid {request.uid} not found"
            )
            
        # 3. 关联获取内部用户信息
        # 如果 external_user 有 wallet_address，尝试通过 wallet_address 关联 User 表
        if not external_user.wallet_address:
             raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"External user {request.uid} has no wallet address"
            )
            
        user = await session.scalar(
            select(User).where(
                func.lower(User.wallet_address) == func.lower(external_user.wallet_address)
            )
        )
        
        if not user:
             raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with wallet address {external_user.wallet_address} not found"
            )
            
        # 4. 计算投资数量
        # amount/2 为 usdt_quantity
        usdt_quantity = Decimal(request.amount) / Decimal("2")
        
        # 获取 TAKER_CURRENT_PRICE
        taker_price = await DataDictionaryService().get_data_dictionary_value(
            session=session,
            name="TAKER_CURRENT_PRICE",
            default=Decimal("0")
        )
        
        if not taker_price or taker_price <= 0:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invalid TAKER_CURRENT_PRICE configuration"
            )
            
        # token_quantity = usdt_quantity / taker_price
        token_quantity = usdt_quantity / taker_price
        
        # 5. 写入 UserInvestment 表
        investment = UserInvestment(
            user_id=user.id,
            amount=Decimal(request.amount),
            usdt_quantity=usdt_quantity,
            token_quantity=token_quantity,
            power_ratio=Decimal("0"),
            power_value=Decimal("0"),
            source_type=2, # 2->内部资产入金 (或者其他合适的类型，这里假设为2表示手动/内部)
            hash=None,
            status=1,
        )
        session.add(investment)
        await session.flush() # 获取 investment.id
        
        # 6. 写入 DistributionHandleQueue 表
        handle_queue = DistributionHandleQueue(
            source_id=investment.id,
            type=Constants.HANDLE_TYPE["PURCHASE_FUND"],
            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
        )
        session.add(handle_queue)
        
        await session.commit()
        
        return SuccessResponse(data="Investment added successfully")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Manual add investment failed: {e}", exc_info=True)
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add investment: {str(e)}"
        )


@router.get(
    "/purchase/payment-amount",
    response_model=SuccessResponse[PurchasePayAmountResponse],
    status_code=status.HTTP_200_OK,
    summary="获取申购支付金额",
    description="根据传入的申购金额计算 UNX 与 USDT 的支付金额"
)
async def get_purchase_payment_amount(
    amount: Decimal = Query(..., description="申购总金额"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    计算申购支付金额：
    - unx_amount = (amount / 2) / TAKER_CURRENT_PRICE
    - usdt_amount = amount / 2
    TAKER_CURRENT_PRICE 从数据字典中读取，默认值为 1

    同时使用管理员私钥对 (amountToWei, unxAmountToWei, usdtAmountToWei, seed) 进行签名，
    前端将签名传给合约 join 函数进行链上验签。
    """
    try:
        if not settings.CONTRACT_SIGNER_PRIVATE_KEY:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.DATABASE_ERROR,
                        "message": "Contract signer not configured",
                    },
                },
            )

        data_dictionary_service = DataDictionaryService()
        unx_price = await data_dictionary_service.get_data_dictionary_value(
            session=session,
            name="TAKER_CURRENT_PRICE",
            default=Decimal("1")
        )
        half = amount / Decimal("2")
        unx_amount = half / (unx_price or Decimal("1"))
        usdt_amount = half

        # 转为 wei（18 位精度）
        amount_to_wei = int(amount * Decimal("1e18"))
        unx_amount_to_wei = int(unx_amount * Decimal("1e18"))
        usdt_amount_to_wei = int(usdt_amount * Decimal("1e18"))

        # 生成唯一 seed 防重放
        seed = str(current_user.id) + str(int(datetime.now(timezone.utc).timestamp() * 1000))

        # 签名: keccak256(abi.encodePacked(amountToWei, unxAmountToWei, usdtAmountToWei, seed))
        r, s, v = sign_contract_message(
            settings.CONTRACT_SIGNER_PRIVATE_KEY,
            ("uint256", amount_to_wei),
            ("uint256", unx_amount_to_wei),
            ("uint256", usdt_amount_to_wei),
            ("string", seed),
        )

        return SuccessResponse(
            data=PurchasePayAmountResponse(
                unx_amount=str(unx_amount),
                usdt_amount=str(usdt_amount),
                amount_to_wei=str(amount_to_wei),
                unx_amount_to_wei=str(unx_amount_to_wei),
                usdt_amount_to_wei=str(usdt_amount_to_wei),
                seed=seed,
                r=r,
                s=s,
                v=v,
            )
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取申购支付金额失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve subscription payment amount",
                    "details": str(e),
                },
            },
        )


async def _get_third_party_user_info(token: str) -> dict:
    """
    调用 UniLive 接口，根据 authCode 获取用户信息。

    接口文档：GET /uc/applet/user/info
    请求头：X-Token: <authCode>
    响应：{"code": 0, "data": {"uid": ..., "uno": ..., "uname": ..., ...}}

    Args:
        token: 用户 authCode

    Returns:
        dict: UniLive 用户信息 {"uid": str, "uno": str}

    Raises:
        HTTPException: authCode 无效或接口异常
    """
    from config import settings
    url = f"{settings.UNILIVE_API_BASE_URL}/uc/applet/user/info"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers={"X-Token": token})
            resp.raise_for_status()
            body = resp.json()
            data = body.get("data") or {}
            uid = data.get("uid")
            uno = data.get("uno")
            msg = body.get("msg")
            if uid is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "error": {
                            "code": "VALIDATION_ERROR",
                            "message": msg or "Invalid or expired token",
                            "details": None,
                        },
                    },
                )
            return {"uid": str(uid), "uno": str(uno) if uno else None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ADD_USER] UniLive API error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": str(e),
                    "details": None,
                },
            },
        )


@router.post(
    "/check-bind",
    status_code=status.HTTP_200_OK,
    summary="检查 uid 是否已绑定地址",
    description="通过第三方 token 查询 uid，返回已绑定的钱包地址或空字符串",
)
async def check_bind(
    request: CheckBindRequest,
    session: AsyncSession = Depends(get_db),
):
    try:
        # 1. 通过 token 获取 uid
        user_info = await _get_third_party_user_info(request.token)
        third_party_uid = int(user_info["uid"])

        # 2. 查询 external_user 是否已绑定地址
        result = await session.execute(
            select(ExternalUser.wallet_address).where(ExternalUser.uid == third_party_uid)
        )
        wallet_address = result.scalar_one_or_none()

        return {"success": True, "data": {"uid": third_party_uid, "wallet_address": wallet_address or ""}}
    except Exception:
        return {"success": False}


@router.post(
    "/adduser",
    response_model=SuccessResponse[AddUserResponse],
    status_code=status.HTTP_200_OK,
    summary="手动添加用户",
    description="根据 token 获取外部 uid，若 uid 在 external_users 中存在则绑定钱包地址",
)
async def add_user(
    request: AddUserRequest,
    session: AsyncSession = Depends(get_db),
):
    from services.auth_service import AuthService
    auth_service = AuthService()

    # 1. 调用第三方 API 获取外部 uid
    user_info = await _get_third_party_user_info(request.token)
    third_party_uid_str = user_info["uid"]
    third_party_uno = user_info.get("uno")
    try:
        third_party_uid = int(third_party_uid_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid uid from third-party",
                    "details": None,
                },
            },
        )
    logger.info(f"[ADD_USER] uid={third_party_uid}, address={request.address}")

    # 2. 检查 uid 是否在 external_users 中存在
    result = await session.execute(
        select(ExternalUser).where(ExternalUser.uid == third_party_uid)
    )
    external_user = result.scalar_one_or_none()
    if external_user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "UID not found",
                    "details": None,
                },
            },
        )

    # Update uno if available
    if third_party_uno and external_user.uno != third_party_uno:
        external_user.uno = third_party_uno
        session.add(external_user)

    # 3. uid 已绑定地址，直接登录返回 token
    if external_user.wallet_address is not None:
        user = await auth_service.login_or_register(
            wallet_address=external_user.wallet_address.lower(),
            referrer_code=None,
            session=session,
        )
        access_token = auth_service.create_access_token(
            user_id=user.id,
            wallet_address=user.wallet_address,
        )
        expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS * 3600
        return SuccessResponse(
            data=AddUserResponse(
                uid=external_user.uid,
                wallet_address=user.wallet_address,
                access_token=access_token,
                expires_in=expires_in,
            )
        )

    # 4. 检查地址是否已被其他 uid 绑定（wallet_address 存储时已转小写）
    addr_result = await session.execute(
        select(ExternalUser.uid).where(
            ExternalUser.wallet_address == request.address.lower(),
            ExternalUser.uid != third_party_uid,
        )
    )
    if addr_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Address already registered",
                    "details": None,
                },
            },
        )
    
    # 检查钱包地址是否在User表中存在
    user_result = await session.execute(
        select(User).where(User.wallet_address == request.address.lower())
    )
    if user_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Address already registered in User table",
                    "details": None,
                },
            },
        )

    # 5. 查找上级的邀请码（parent_uid -> User.referrer_code）
    referrer_code = None
    if external_user.parent_uid is not None:
        parent_ext = await session.execute(
            select(ExternalUser.wallet_address).where(ExternalUser.uid == external_user.parent_uid)
        )
        parent_wallet = parent_ext.scalar_one_or_none()
        if parent_wallet:
            parent_user = await session.execute(
                select(User.referrer_code).where(
                    User.wallet_address == parent_wallet.lower()
                )
            )
            referrer_code = parent_user.scalar_one_or_none()

    # 6. 走正常注册/登录流程
    wallet_address = request.address.lower()
    user = await auth_service.login_or_register(
        wallet_address=wallet_address,
        referrer_code=referrer_code,
        session=session,
    )

    # 7. 绑定 external_user 的钱包地址
    external_user.wallet_address = wallet_address

    child_wallets_result = await session.execute(
        select(ExternalUser.wallet_address).where(
            ExternalUser.parent_uid == external_user.uid,
            ExternalUser.wallet_address.isnot(None),
        )
    )
    child_wallets = [w for w in child_wallets_result.scalars().all() if w]
    if child_wallets:
        parent_team_path = await session.scalar(
            select(TeamPath.all_parent_id).where(TeamPath.user_id == user.id)
        )
        parent_all_parent_id = f"/{user.id}/" if parent_team_path is None else f"/{user.id}{parent_team_path}"

        child_wallets_lower = [w.lower() for w in child_wallets]
        child_users_result = await session.execute(
            select(User).where(User.wallet_address.in_(child_wallets_lower))
        )
        child_users = child_users_result.scalars().all()

        for child_user in child_users:
            if child_user.referrer_id is not None:
                continue

            child_user.referrer_id = user.id
            session.add(child_user)

            existing_child_team_path = await session.scalar(
                select(TeamPath).where(TeamPath.user_id == child_user.id)
            )
            if existing_child_team_path is None:
                session.add(
                    TeamPath(
                        user_id=child_user.id,
                        parent_id=user.id,
                        all_parent_id=parent_all_parent_id,
                    )
                )

                # 获取所有下级用户ID
                descendants_result = await session.execute(
                    select(TeamPath.user_id).where(
                        TeamPath.user_id != child_user.id,
                        TeamPath.all_parent_id.like(f"%/{child_user.id}/")
                    )
                )
                descendant_ids = descendants_result.scalars().all()

                await session.execute(
                    TeamPath.__table__.update()
                    .where(
                        TeamPath.user_id != child_user.id,
                        TeamPath.all_parent_id.like(f"%/{child_user.id}/"),
                    )
                    .values(
                        all_parent_id=func.replace(
                            TeamPath.all_parent_id,
                            f"/{child_user.id}/",
                            f"/{child_user.id}{parent_all_parent_id}",
                        )
                    )
                )

                # 插入分销处理队列，触发上级统计数据更新
                # 1. 为直接下级插入队列
                dist_queue = DistributionHandleQueue(
                    source_id=child_user.id,
                    type=Constants.HANDLE_TYPE["REGISTER"],
                    handle_status=Constants.HANDLE_STATUS["UNPROCESSED"]
                )
                session.add(dist_queue)

                # 2. 为所有间接下级插入队列
                for desc_id in descendant_ids:
                    session.add(DistributionHandleQueue(
                        source_id=desc_id,
                        type=Constants.HANDLE_TYPE["REGISTER"],
                        handle_status=Constants.HANDLE_STATUS["UNPROCESSED"]
                    ))

    # 8. 签发 JWT token（使用正常的 user.id）
    access_token = auth_service.create_access_token(
        user_id=user.id,
        wallet_address=user.wallet_address,
    )
    expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS * 3600

    return SuccessResponse(
        data=AddUserResponse(
            uid=external_user.uid,
            wallet_address=user.wallet_address,
            access_token=access_token,
            expires_in=expires_in,
        )
    )


@router.post(
    "/external-relations",
    response_model=SuccessResponse[ExternalRelationResponse],
    status_code=status.HTTP_200_OK,
    summary="批量添加外部用户上下级关系",
    description="向 external_users 表批量写入上下级关系，uid 和 parent_uid 必须已存在，且 uid 不能已有 parent_uid",
)
async def add_external_relations(
    request: ExternalRelationRequest,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(verify_api_key),
):
    if len(request.relations) > 500:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "relations must not exceed 500 items",
                    "details": None,
                },
            },
        )

    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from datetime import datetime, timezone

    # 查出已有 parent_uid 的 uid（防止覆盖）
    all_uids_with_parent = {rel.uid for rel in request.relations if rel.parent_uid is not None}
    existing_parent_map = {}
    if all_uids_with_parent:
        rows = await session.execute(
            select(ExternalUser.uid, ExternalUser.parent_uid).where(
                ExternalUser.uid.in_(all_uids_with_parent)
            )
        )
        existing_parent_map = {row.uid: row.parent_uid for row in rows}

    results = []
    succeeded = 0
    failed = 0
    now = datetime.now(timezone.utc)

    for rel in request.relations:
        # 1. upsert uid（已存在则跳过）
        await session.execute(
            pg_insert(ExternalUser).values(uid=rel.uid, created_at=now, updated_at=now)
            .on_conflict_do_nothing(index_elements=["uid"])
        )

        if rel.parent_uid is None:
            results.append(ExternalRelationResult(
                uid=rel.uid, parent_uid=None, status="ok", message=None,
            ))
            succeeded += 1
            continue

        # 2. upsert parent_uid（已存在则跳过）
        await session.execute(
            pg_insert(ExternalUser).values(uid=rel.parent_uid, created_at=now, updated_at=now)
            .on_conflict_do_nothing(index_elements=["uid"])
        )

        # 3. 校验 uid 尚未有 parent_uid
        if existing_parent_map.get(rel.uid) is not None:
            results.append(ExternalRelationResult(
                uid=rel.uid, parent_uid=rel.parent_uid,
                status="error", message="relation already exists",
            ))
            failed += 1
            continue

        # 4. 绑定关系
        await session.execute(
            ExternalUser.__table__.update()
            .where(ExternalUser.uid == rel.uid)
            .values(parent_uid=rel.parent_uid, updated_at=now)
        )
        existing_parent_map[rel.uid] = rel.parent_uid

        results.append(ExternalRelationResult(
            uid=rel.uid, parent_uid=rel.parent_uid, status="ok", message=None,
        ))
        succeeded += 1

    await session.commit()

    return SuccessResponse(
        data=ExternalRelationResponse(
            total=len(request.relations),
            succeeded=succeeded,
            failed=failed,
            results=results,
        )
    )

@router.post(
    "/fix-hierarchy",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="修复层级与统计数据",
    description="根据 ExternalUser 的 parent_uid 修复用户层级、统计与团队关系",
)
async def fix_hierarchy(
    session: AsyncSession = Depends(get_db),
):
    fixed = 0
    skipped_no_user = 0
    skipped_no_parent = 0
    skipped_has_relation = 0

    total = await session.scalar(
        select(func.count(ExternalUser.uid)).where(
            ExternalUser.wallet_address.isnot(None),
            ExternalUser.parent_uid.isnot(None),
        )
    ) or 0

    batch_size = 500
    processed_total = 0
    logger.info(f"[FIX_HIERARCHY_START] total={total} batch_size={batch_size}")

    try:
        while processed_total < total:
            ext_result = await session.execute(
                select(ExternalUser)
                .where(
                    ExternalUser.wallet_address.isnot(None),
                    ExternalUser.parent_uid.isnot(None),
                )
                .order_by(ExternalUser.uid.asc())
                .offset(processed_total)
                .limit(batch_size)
            )
            ext_list = ext_result.scalars().all()
            if not ext_list:
                break
            batch_fixed = 0
            batch_skipped_no_user = 0
            batch_skipped_no_parent = 0
            batch_skipped_has_relation = 0
            for ext in ext_list:
                try:
                    child_user = await session.scalar(
                        select(User).where(func.lower(User.wallet_address) == ext.wallet_address.lower())
                    )
                    if not child_user:
                        skipped_no_user += 1
                        batch_skipped_no_user += 1
                        continue

                    parent_wallet = await session.scalar(
                        select(ExternalUser.wallet_address).where(ExternalUser.uid == ext.parent_uid)
                    )
                    if not parent_wallet:
                        skipped_no_parent += 1
                        batch_skipped_no_parent += 1
                        continue

                    parent_user = await session.scalar(
                        select(User).where(func.lower(User.wallet_address) == parent_wallet.lower())
                    )
                    if not parent_user:
                        skipped_no_parent += 1
                        batch_skipped_no_parent += 1
                        continue

                    # 防止自引用
                    if child_user.id == parent_user.id:
                        logger.warning(f"Self-referencing user detected: uid={ext.uid}, user_id={child_user.id}")
                        continue

                    needs_fix = False

                    # 1. 检查 referrer_id 是否正确
                    if child_user.referrer_id != parent_user.id:
                        child_user.referrer_id = parent_user.id
                        session.add(child_user)
                        needs_fix = True

                    # 2. 检查 TeamPath 是否正确
                    parent_tp = await session.scalar(
                        select(TeamPath.all_parent_id).where(TeamPath.user_id == parent_user.id)
                    )
                    # parent_tp 是父级的 all_parent_id (例如 /857/)
                    # 当前用户的 all_parent_id 应该是 /父级ID/父级的all_parent_id (例如 /485/857/)
                    if parent_tp is None or parent_tp == "/":
                        parent_all_parent_id = f"/{parent_user.id}/"
                    else:
                        parent_all_parent_id = f"/{parent_user.id}{parent_tp}"

                    existing_child_tp = await session.scalar(
                        select(TeamPath).where(TeamPath.user_id == child_user.id)
                    )

                    # 保存旧的路径用于后续级联更新
                    original_all_parent_id = None
                    if existing_child_tp:
                        original_all_parent_id = existing_child_tp.all_parent_id

                    if existing_child_tp is None:
                        session.add(
                            TeamPath(
                                user_id=child_user.id,
                                parent_id=parent_user.id,
                                all_parent_id=parent_all_parent_id,
                            )
                        )
                        needs_fix = True
                    else:
                        if existing_child_tp.parent_id != parent_user.id:
                            existing_child_tp.parent_id = parent_user.id
                            needs_fix = True
                        if existing_child_tp.all_parent_id != parent_all_parent_id:
                            existing_child_tp.all_parent_id = parent_all_parent_id
                            needs_fix = True
                        
                        if needs_fix:
                            session.add(existing_child_tp)

                    # 3. 检查 TeamRelation 是否存在 (父子关系)
                    # 440 (subordinate) -> 485 (user)
                    existing_relation = await session.scalar(
                        select(TeamRelation.id).where(
                            TeamRelation.user_id == parent_user.id,
                            TeamRelation.subordinate_id == child_user.id
                        )
                    )
                    if not existing_relation:
                        needs_fix = True

                    if not needs_fix:
                        skipped_has_relation += 1
                        batch_skipped_has_relation += 1
                        continue

                    # 如果需要修复，更新 TeamPath 并触发统计更新
                    # 例如 child_user 是 485，all_parent_id 原为 /857/
                    # parent_all_parent_id 也是 /857/ (这是 485 的正确路径)
                    # 我们要找所有包含 /485/ 的下级路径，比如 440 的 /485/
                    # 将其替换为 /485/857/
                    
                    # 首先更新 485 的所有下级（如 440）
                    # 查找条件：all_parent_id 包含 /485/ 的
                    # 注意：此时 485 自己的 all_parent_id 尚未更新到数据库（除非 add 已经 flush），
                    # 但我们这里的逻辑是针对 *下级* 的 all_parent_id 进行字符串替换。
                    # 下级的 all_parent_id 里包含的是 /485/（旧的 485 路径部分）。
                    # 我们要把它替换成 /485/ + /857/。
                    
                    # 这里的 parent_all_parent_id 是 485 的 *新* 路径部分（即 /857/）。
                    # 实际上 440 的 all_parent_id 应该是 /485/857/。
                    # 如果 440 原来是 /485/。
                    # replace('/485/', '/485/857/') -> /485/857/。正确。
                    
                    # 但是如果 485 原来是 /X/，变成了 /Y/。
                    # 440 原来是 /485/X/。
                    # replace('/485/', '/485/Y/') -> /485/Y/X/ ?? 不对。
                    # 应该是把 /485/X/ 替换成 /485/Y/。
                    # replace 中 old_str 应该是 /485/ + 旧的parent_tp？
                    # 不，TeamPath 存储的是 *直接上级* 在最前面吗？
                    # 举例：440 -> 485 -> 857
                    # 440 all_parent_id = /485/857/
                    # 485 all_parent_id = /857/
                    
                    # 如果 485 变了，比如变成了 /999/。
                    # 440 应该变成 /485/999/。
                    # 我们的 replace 是：replace('/485/', '/485/999/')。
                    # 原串 /485/857/。
                    # 替换后 /485/999/857/。
                    # 这里的 /857/ 是旧的祖父。应该被去掉！
                    
                    # 所以简单的 replace('/child_id/', '/child_id/parent_all_parent_id') 是不对的！
                    # 它会保留旧的祖父路径，并追加新的祖父路径，导致路径无限增长或错误。
                    # 正确逻辑应该是：
                    # 440 的 all_parent_id = /485/ + (485的all_parent_id)
                    # 所以应该是 replace('/485/' + old_parent_tp, '/485/' + new_parent_tp)
                    # 但是我们不知道 old_parent_tp 是什么（对于每个下级可能不同？不，对于所有下级，485的部分是一样的）。
                    # 下级的路径格式：/直接上级/直接上级的上级/.../485/485的上级/...
                    # 等等，440 的直接上级是 485。
                    # 所以 440 的路径是 /485/ + (485的路径)。
                    # 所以我们可以直接重写 440 的路径！
                    
                    # 但是对于 440 的下级（441 -> 440 -> 485）。
                    # 441 的路径：/440/485/857/。
                    # 我们要替换的是 /485/857/ 这一部分。
                    # 也就是 replace('/485/' + (旧485路径), '/485/' + (新485路径))。
                    
                    # 获取旧的 all_parent_id
                    # 注意：child_user 是 485。
                    # existing_child_tp 是 485 的旧记录。
                    old_path_suffix = ""
                    if original_all_parent_id:
                        old_path_suffix = original_all_parent_id
                    
                    # 如果是新插入的 child_user，old_path_suffix 是空。
                    # 如果是更新，old_path_suffix 是 /旧父/旧祖父/。
                    
                    # 我们要将所有下级中的 /485/old_path_suffix 替换为 /485/parent_all_parent_id
                    
                    # 构造旧的完整片段
                    old_segment = f"/{child_user.id}{old_path_suffix}"
                    if old_path_suffix == "" or old_path_suffix == "/":
                         # 如果旧路径为空，那么下级路径里只有 /485/。
                         old_segment = f"/{child_user.id}/"
                    
                    new_segment = f"/{child_user.id}{parent_all_parent_id}"
                    
                    # 确保当前会话的更改已写入数据库，避免 select 漏掉或 update 被覆盖
                    await session.flush()

                    desc_result = await session.execute(
                        select(TeamPath.user_id).where(
                            TeamPath.user_id != child_user.id,
                            TeamPath.all_parent_id.like(f"%{old_segment}%"),
                        )
                    )
                    desc_ids = desc_result.scalars().all()

                    if desc_ids:
                        await session.execute(
                            TeamPath.__table__.update()
                            .where(
                                TeamPath.user_id.in_(desc_ids)
                            )
                            .values(
                                all_parent_id=func.replace(
                                    TeamPath.all_parent_id,
                                    old_segment,
                                    new_segment,
                                )
                            )
                        )
                        
                        # 使 Session 中的相关对象过期，防止后续 commit 覆盖 SQL 更新的结果
                        for obj in list(session.identity_map.values()):
                            if isinstance(obj, TeamPath) and obj.user_id in desc_ids:
                                session.expire(obj)
                        
                    # 队列处理...

                    session.add(
                        DistributionHandleQueue(
                            source_id=child_user.id,
                            type=Constants.HANDLE_TYPE["REGISTER"],
                            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                        )
                    )
                    for did in desc_ids:
                        session.add(
                            DistributionHandleQueue(
                                source_id=did,
                                type=Constants.HANDLE_TYPE["REGISTER"],
                                handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                            )
                        )

                    fixed += 1
                    batch_fixed += 1
                except Exception as e:
                    logger.error(f"Error processing user {ext.uid}: {e}", exc_info=True)
                    continue

            try:
                await session.commit()
                processed_total += len(ext_list)
                logger.info(
                    f"[FIX_HIERARCHY_BATCH_DONE] offset={processed_total - len(ext_list)} count={len(ext_list)} "
                    f"fixed_batch={batch_fixed} skipped_no_user={batch_skipped_no_user} "
                    f"skipped_no_parent={batch_skipped_no_parent} skipped_has_relation={batch_skipped_has_relation} "
                    f"fixed_total={fixed} processed_total={processed_total}/{total}"
                )
            except Exception as e:
                logger.error(f"Batch commit failed: {e}", exc_info=True)
                await session.rollback()
                # 如果批量提交失败，尝试单条提交或直接跳过该批次
                processed_total += len(ext_list) # 跳过该批次，避免死循环
    except Exception as e:
        logger.error(f"Fix hierarchy failed: {e}", exc_info=True)
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed, please try again later"
        )

    logger.info(
        f"[FIX_HIERARCHY_DONE] total={total} fixed={fixed} "
        f"skipped_no_user={skipped_no_user} skipped_no_parent={skipped_no_parent} "
        f"skipped_has_relation={skipped_has_relation}"
    )

    return SuccessResponse(data={
        "total": total,
        "processed": processed_total,
        "fixed": fixed,
        "skipped_no_user": skipped_no_user,
        "skipped_no_parent": skipped_no_parent,
        "skipped_has_relation": skipped_has_relation,
    })
