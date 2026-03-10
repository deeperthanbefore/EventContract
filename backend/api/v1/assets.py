"""
资产相关的 API 端点

提供用户资产查询接口
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from decimal import Decimal
import re
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, desc, func
import logging

from api.deps import get_db, get_current_user, get_redis_client
from redis_client import RedisClient
from schemas.asset import (
    UserAssetsResponse,
    AssetResponse,
    FlashSwapRequest,
    WithdrawApplyRequest,
    RechargeCallbackRequest,
    UserAccelerationQuotaLogListResponse,
    UserAccelerationQuotaLogItem,
)
from schemas.user import UserBalanceLogListResponse, UserBalanceLogItem
from schemas.response import SuccessResponse, ErrorCode
from services.balance_service import BalanceService
from services.coingecko_service import CoinGeckoService
from services.data_dictionary_service import DataDictionaryService
from models.flash_swap_record import FlashSwapRecord
from models.withdraw_record import WithdrawRecord
from config import settings
from models.user import User
from models.recharge_record import RechargeRecord
from models.user_balance_log import UserBalanceLog
from models.user_acceleration_quota_log import UserAccelerationQuotaLog
from utils.constants import Constants
from utils.aes_encryption import decrypt
from services.user_service import UserService

# 配置日志
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["资产"])


@router.get(
    "/assets",
    response_model=SuccessResponse[UserAssetsResponse],
    status_code=status.HTTP_200_OK,
    summary="获取用户资产列表",
    operation_id="get_user_assets_from_assets_api",
    description="""
    获取用户所有资产，包括数据库中的真实余额和热门币种信息。
    
    ## 功能说明
    
    本接口返回用户在平台上的所有资产信息，包括：
    - **平台币 TAKER**：存储在数据库中的平台内部代币
    - **多链资产**：支持 Ethereum、BSC、Polygon、Arbitrum、Optimism 等多条区块链
    - **热门币种**：集成 CoinGecko API，展示市场前 10 热门币种
    
    ## 业务逻辑
    
    1. 查询用户数据库中的所有非零余额资产
    2. 调用 CoinGecko API 获取前 10 个热门币种（含价格和图标）
    3. 合并数据：
       - 用户持有的币种显示真实余额（balance、frozen_balance、available_balance）
       - 用户未持有的热门币种显示余额为 0
    4. 计算总资产价值（折合 USDT）
    5. 返回统一格式的资产列表
    
    ## 降级策略
    
    当 CoinGecko API 调用失败时，接口会自动降级，仅返回用户数据库中的资产数据，
    确保核心功能不受外部服务影响。
    
    ## 认证要求
    
    需要在请求头中携带有效的 JWT Token：
    ```
    Authorization: Bearer <your_jwt_token>
    ```
    
    ## 响应示例
    
    ### 成功响应 (200 OK)
    
    ```json
    {
      "success": true,
      "data": {
        "total_balance_usdt": "15500.75",
        "assets": [
          {
            "chain_id": 0,
            "token_symbol": "TAKER",
            "token_address": null,
            "balance": "1000.500000000000000000",
            "frozen_balance": "0.000000000000000000",
            "available_balance": "1000.500000000000000000",
            "balance_usdt": "1000.50",
            "icon": "https://tse3.mm.bing.net/th/id/OIP.nwxRXqvWlNS1Hs2_GP4bowHaHa",
            "current_price": 1.0,
            "price_change_24h": 0.0
          },
          {
            "chain_id": 1,
            "token_symbol": "ETH",
            "token_address": "0x0",
            "balance": "2.500000000000000000",
            "frozen_balance": "0.100000000000000000",
            "available_balance": "2.400000000000000000",
            "balance_usdt": "5000.00",
            "icon": "https://assets.coingecko.com/coins/images/279/large/ethereum.png",
            "current_price": 2000.0,
            "price_change_24h": 2.35
          },
          {
            "chain_id": 1,
            "token_symbol": "USDT",
            "token_address": "0xdac17f958d2ee523a2206206994597c13d831ec7",
            "balance": "500.250000000000000000",
            "frozen_balance": "50.000000000000000000",
            "available_balance": "450.250000000000000000",
            "balance_usdt": "500.25",
            "icon": "https://assets.coingecko.com/coins/images/325/large/Tether.png",
            "current_price": 1.0,
            "price_change_24h": 0.05
          }
        ]
      },
      "message": "Operation successful"
    }
    ```
    
    ### 错误响应
    
    #### 401 Unauthorized - 未授权
    
    ```json
    {
      "success": false,
      "error": {
        "code": "UNAUTHORIZED",
        "message": "Unauthorized access",
        "details": null
      }
    }
    ```
    
    **原因**：
    - JWT Token 无效或已过期
    - 请求头中未携带 Authorization
    - 用户不存在
    
    #### 500 Internal Server Error - 数据库错误
    
    ```json
    {
      "success": false,
      "error": {
        "code": "DATABASE_ERROR",
        "message": "Failed to query assets",
        "details": null
      }
    }
    ```
    
    **原因**：
    - 数据库连接失败
    - 查询超时
    - 数据完整性错误
    
    #### 500 Internal Server Error - 内部错误
    
    ```json
    {
      "success": false,
      "error": {
        "code": "INTERNAL_ERROR",
        "message": "Failed to retrieve asset list",
        "details": null
      }
    }
    ```
    
    **原因**：
    - 服务器内部异常
    - 数据处理错误
    
    ## 字段说明
    
    ### UserAssetsResponse
    
    | 字段 | 类型 | 说明 |
    |------|------|------|
    | total_balance_usdt | string | 总资产折合 USDT 价值 |
    | assets | AssetResponse[] | 资产列表 |
    
    ### AssetResponse
    
    | 字段 | 类型 | 说明 |
    |------|------|------|
    | chain_id | int | 链 ID（0=平台内部, 1=Ethereum, 56=BSC, 137=Polygon, 42161=Arbitrum, 10=Optimism） |
    | token_symbol | string | 代币符号（如 TAKER, ETH, USDT） |
    | token_address | string \\| null | 代币合约地址（平台币为 null，native token 为 "0x0"） |
    | balance | string | 总余额（18 位小数精度） |
    | frozen_balance | string | 冻结余额（因提现、交易等操作暂时锁定） |
    | available_balance | string | 可用余额（= balance - frozen_balance） |
    | balance_usdt | string | 折合 USDT 价值 |
    | icon | string | 代币图标 URL |
    | current_price | float | 当前价格（USD） |
    | price_change_24h | float | 24小时价格变化百分比 |
    
    ## 错误码说明
    
    | 错误码 | HTTP 状态码 | 说明 | 解决方案 |
    |--------|-------------|------|----------|
    | UNAUTHORIZED | 401 | 未授权访问 | 检查 JWT Token 是否有效，重新登录获取新 Token |
    | DATABASE_ERROR | 500 | 数据库查询失败 | 检查数据库连接，稍后重试 |
    | INTERNAL_ERROR | 500 | 服务器内部错误 | 联系技术支持 |
    
    ## 注意事项
    
    1. **精度处理**：余额字段使用字符串类型返回，保证 18 位小数精度不丢失
    2. **TAKER 价格**：平台币 TAKER 固定价格为 1.00 USDT
    3. **外部 API**：CoinGecko API 失败不影响核心功能，会自动降级
    4. **性能优化**：建议前端缓存资产数据，避免频繁请求
    5. **余额更新**：余额变更后需重新调用接口获取最新数据
    """,
    responses={
        200: {
            "description": "Asset list retrieved successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": {
                            "total_balance_usdt": "15500.75",
                            "assets": [
                                {
                                    "chain_id": 0,
                                    "token_symbol": "TAKER",
                                    "token_address": None,
                                    "balance": "1000.500000000000000000",
                                    "frozen_balance": "0.000000000000000000",
                                    "available_balance": "1000.500000000000000000",
                                    "balance_usdt": "1000.50",
                                    "icon": "https://tse3.mm.bing.net/th/id/OIP.nwxRXqvWlNS1Hs2_GP4bowHaHa",
                                    "current_price": 1.0,
                                    "price_change_24h": 0.0
                                },
                                {
                                    "chain_id": 1,
                                    "token_symbol": "ETH",
                                    "token_address": "0x0",
                                    "balance": "2.500000000000000000",
                                    "frozen_balance": "0.100000000000000000",
                                    "available_balance": "2.400000000000000000",
                                    "balance_usdt": "5000.00",
                                    "icon": "https://assets.coingecko.com/coins/images/279/large/ethereum.png",
                                    "current_price": 2000.0,
                                    "price_change_24h": 2.35
                                }
                            ]
                        },
                        "message": "Operation successful"
                    }
                }
            }
        },
        401: {
            "description": "Unauthorized access",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "error": {
                            "code": "UNAUTHORIZED",
                            "message": "Unauthorized access",
                            "details": None
                        }
                    }
                }
            }
        },
        500: {
            "description": "Internal server error",
            "content": {
                "application/json": {
                    "examples": {
                        "database_error": {
                            "summary": "Database error",
                            "value": {
                                "success": False,
                                "error": {
                                    "code": "DATABASE_ERROR",
                                    "message": "Failed to query assets",
                                    "details": None
                                }
                            }
                        },
                        "internal_error": {
                            "summary": "Internal error",
                            "value": {
                                "success": False,
                                "error": {
                                    "code": "INTERNAL_ERROR",
                                    "message": "Failed to retrieve asset list",
                                    "details": None
                                }
                            }
                        }
                    }
                }
            }
        }
    }
)
async def get_user_assets(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """
    获取用户资产列表端点
    
    Args:
        current_user: 当前认证用户（从 JWT Token 中提取）
        session: 数据库会话（依赖注入）
    
    Returns:
        SuccessResponse[UserAssetsResponse]: 包含资产列表和总价值的成功响应
    
    Raises:
        HTTPException:
            - 401 UNAUTHORIZED: Token 无效或用户不存在
            - 500 INTERNAL_SERVER_ERROR: 数据库错误或服务器内部错误
    """
    balance_service = BalanceService()
    coingecko_service = CoinGeckoService()
    
    try:
        # 获取热门币种列表（实现降级策略）
        top_coins = []
        try:
            top_coins = await coingecko_service.get_top_coins(limit=10)
            logger.info(f"成功获取 {len(top_coins)} 个热门币种")
        except Exception as e:
            logger.warning(f"CoinGecko API 调用失败，将仅返回用户资产: {str(e)}")
            # 降级：继续执行，仅返回用户持有的资产
        
        # 合并用户资产和热门币种数据
        assets_response = await balance_service.merge_assets_with_top_coins(
            user_id=current_user.id,
            top_coins=top_coins,
            session=session
        )
        
        return SuccessResponse(data=assets_response)
        
    except SQLAlchemyError as e:
        logger.error(f"数据库查询失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to query assets",
                    "details": None
                }
            }
        )
    except Exception as e:
        logger.error(f"获取用户资产失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve asset list",
                    "details": None
                }
            }
        )


@router.post(
    "/flash-swap",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="闪兑：USDT 与 平台币按实时价格兑换",
    description="""
    闪兑：USDT 与 平台币按 TAKER_CURRENT_PRICE 实时价格兑换
    - 0: USDT兑换为平台币（到账数量 = USDT数量 / TAKER价格）
    - 1: 平台币兑换为USDT（到账数量 = TAKER数量 × TAKER价格 - 手续费）
    平台币兑换为USDT时，需要扣除相应的手续费
    """
)
async def flash_swap(
    req: FlashSwapRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client),
):
    balance_service = BalanceService()
    data_dictionary_service = DataDictionaryService()

    lock_key = f"lock:flash_swap:{current_user.id}"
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

        if req.swap_type not in (0, 1):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INVALID_PARAMS,
                        "message": "swap_type only supports 0 or 1",
                        "details": {"swap_type": req.swap_type}
                    }
                }
            )

        quantity = req.quantity_decimal
        if quantity <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INVALID_AMOUNT,
                        "message": "Amount must be greater than 0",
                        "details": {"quantity": req.quantity}
                    }
                }
            )

        platform_symbol = Constants.PLATFORM_TOKEN_SYMBOL
        usdt_symbol = "USDT"
        poundage = Decimal("0")

        # 获取 TAKER 实时价格
        taker_price = await data_dictionary_service.get_data_dictionary_value(
            session=session,
            name="TAKER_CURRENT_PRICE",
            default=Decimal("1"),
        )
        if taker_price <= 0:
            taker_price = Decimal("1")

        # 查询数据字典获取手续费率（两个方向统一收费）
        poundage_rate = await data_dictionary_service.get_data_dictionary_value(
            session=session,
            name="FLASH_SWAP_POUNDAGE_RATE",
            default=Decimal("0.008"),
        )

        if req.swap_type == 0:
            # USDT → TAKER: 扣 quantity USDT，得 quantity / taker_price TAKER（扣手续费）
            from_chain_id = 1
            to_chain_id = 0
            from_symbol = usdt_symbol
            to_symbol = platform_symbol
            expense_amount = quantity
            raw_income = quantity / taker_price
            poundage = raw_income * poundage_rate
            income_amount = raw_income - poundage
            expense_title, income_title = "Flash swap expense (USDT→Platform Token)", "Flash swap income (USDT→Platform Token)"
        else:
            # TAKER → USDT: 扣 quantity TAKER，得 quantity * taker_price USDT（扣手续费）
            from_chain_id = 0
            to_chain_id = 1
            from_symbol = platform_symbol
            to_symbol = usdt_symbol
            expense_amount = quantity
            usdt_value = quantity * taker_price
            poundage = usdt_value * poundage_rate
            income_amount = usdt_value - poundage
            expense_title, income_title = "Flash swap expense (Platform Token→USDT)", "Flash swap income (Platform Token→USDT)"

        after_value = income_amount

        # 校验可用余额
        from_balance = await balance_service.get_or_create_balance(
            user_id=current_user.id,
            chain_id=from_chain_id,
            token_symbol=from_symbol,
            token_address=None,
            session=session,
            for_update=True
        )
        available = from_balance.balance - from_balance.frozen_balance
        if available < quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INSUFFICIENT_BALANCE,
                        "message": "Insufficient balance, unable to swap",
                        "details": {
                            "required": str(quantity),
                            "symbol": from_symbol,
                            "available": str(available)
                        }
                    }
                }
            )

        # 记录闪兑流水
        record = FlashSwapRecord(
            user_id=current_user.id,
            swap_type=req.swap_type,
            before_value=str(quantity),
            after_value=str(after_value),
            poundage=poundage,
        )
        session.add(record)
        await session.flush()
        await session.refresh(record)

        # 按实时价格扣减与增加
        await balance_service.deduct_user_balance(
            user_id=current_user.id,
            chain_id=from_chain_id,
            token_symbol=from_symbol,
            trade_item=Constants.TRADE_ITEM["FLASH_SWAP"],
            title=expense_title,
            amount=expense_amount,
            source_id=record.id,
            session=session,
        )

        await balance_service.add_user_balance(
            user_id=current_user.id,
            chain_id=to_chain_id,
            token_symbol=to_symbol,
            trade_item=Constants.TRADE_ITEM["FLASH_SWAP"],
            title=income_title,
            amount=income_amount,
            source_id=record.id,
            session=session,
        )

        await session.commit()
        await redis_client.release_lock(lock_key)

        return SuccessResponse(data={"record_id": record.id})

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
                    "message": "Swap failed",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/balance-logs",
    response_model=SuccessResponse[UserBalanceLogListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取余额日志记录",
    description="查询当前用户余额日志记录，支持分页和交易项目筛选"
)
async def get_balance_logs(
    trade_item: int = Query(-1, description="交易项目： -1全部，0充值，1提现，4算力铸造，6团队奖励， 13购买权限， 14注册赠送， 15保险赔付"),
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        # 构建查询
        query = select(UserBalanceLog).where(
            UserBalanceLog.user_id == current_user.id
        )
        
        # 交易项目筛选
        if trade_item != -1:
            query = query.where(UserBalanceLog.trade_item == trade_item)
        else:
            # 当查询全部时，过滤掉管理员调节的日志 (ADMIN_ADJUSTMENT = 19)
            query = query.where(UserBalanceLog.trade_item != Constants.TRADE_ITEM["ADMIN_ADJUSTMENT"])
            
        # 获取总数
        count_query = select(func.count()).select_from(query.subquery())
        total = await session.scalar(count_query) or 0
        
        # 分页查询
        query = query.order_by(desc(UserBalanceLog.created_at), desc(UserBalanceLog.id))
        query = query.offset((page - 1) * limit).limit(limit)
        
        result = await session.execute(query)
        logs = result.scalars().all()
        
        items = [
            UserBalanceLogItem(
                token_symbol=log.token_symbol,
                trade_type=log.trade_type,
                trade_item=log.trade_item,
                value=str(log.value * Decimal("0.8")) if log.trade_item == 4 else str(log.value),
                title=re.sub(r'Level \d+ ', '', log.title),
                created_at=log.created_at,
            )
            for log in logs
        ]
        
        return SuccessResponse(
            data=UserBalanceLogListResponse(
                total=total,
                page=page,
                page_size=limit,
                items=items
            )
        )
        
    except Exception as e:
        logger.error(f"获取余额日志记录失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve balance log records",
                    "details": str(e)
                }
            }
        )

@router.post(
    "/withdraw/apply",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="提现申请",
    description="用户申请提现，支持USDT和TAKER提现，提现金额需要扣除相应的手续费",
)
async def withdraw_apply(
    req: WithdrawApplyRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client)
):
    balance_service = BalanceService()
    user_service = UserService()

    lock_key = f"lock:withdraw_apply:{current_user.id}"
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

        quantity = req.quantity_decimal
        if quantity <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INTERNAL_ERROR,
                        "message": "Amount must be greater than 0",
                        "details": {"quantity": req.quantity}
                    }
                }
            )

        # 校验币种
        token_symbol = req.token_symbol.upper()
        if token_symbol not in ("USDT", "TAKER"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INVALID_PARAMS,
                        "message": "token_symbol only supports USDT or TAKER",
                        "details": {"token_symbol": req.token_symbol}
                    }
                }
            )

        # 校验最小提币数量
        min_amount = settings.MIN_WITHDRAW_USDT if token_symbol == "USDT" else settings.MIN_WITHDRAW_TAKER
        if quantity < min_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INVALID_PARAMS,
                        "message": f"{token_symbol} minimum withdrawal amount is {min_amount}",
                        "details": {"min_amount": str(min_amount), "quantity": str(quantity)}
                    }
                }
            )

        # USDT: chain_id=1, TAKER: chain_id=0
        chain_id = 1 if token_symbol == "USDT" else 0

        # 校验可用余额
        user_balance = await balance_service.get_or_create_balance(
            user_id=current_user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            token_address=None,
            session=session,
            for_update=True
        )
        available = user_balance.balance - user_balance.frozen_balance
        if available < quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INTERNAL_ERROR,
                        "message": "Insufficient balance, unable to withdraw",
                        "details": {
                            "required": str(quantity),
                            "symbol": token_symbol,
                            "available": str(available)
                        }
                    }
                }
            )

        # 冻结余额
        await balance_service.freeze_balance(
            user_id=current_user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            token_address=None,
            amount=quantity,
            session=session,
        )

        # 计算手续费（与 WithdrawContract 合约保持一致）
        poundage_quantity = Decimal(
            settings.WITHDRAW_FEE_USDT if token_symbol == "USDT" else settings.WITHDRAW_FEE_TAKER
        )

        user = await user_service.get_user_by_id(
            user_id=current_user.id,
            session=session,
        )

        # 写入提现记录
        record = WithdrawRecord(
            user_id=current_user.id,
            address=user.wallet_address,
            token_symbol=token_symbol,
            value=quantity,
            poundage=poundage_quantity,
            actual_value=quantity - poundage_quantity,
            hash=None,
            audit_status=0,
            hash_status=0,
        )
        session.add(record)
        await session.flush()
        await session.refresh(record)
        await session.commit()
        await redis_client.release_lock(lock_key)

        return SuccessResponse(data={"record_id": record.id})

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
                    "message": "Withdrawal request failed",
                    "details": str(e)
                }
            }
        )

@router.post(
    "/recharge/callback",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="充值回调方法",
    description="用户充值成功后，会回调该接口，通知用户充值成功",
)
async def recharge_callback(
    req: RechargeCallbackRequest,
    session: AsyncSession = Depends(get_db)
):
    balance_service = BalanceService()
    data_dictionary_service = DataDictionaryService()

    try:

        # 获取接口密码信息
        password = await data_dictionary_service.get_data_dictionary_string(
            session=session,
            name="INTERFACE_PASSWORD",
        )

        # 校验密码
        if decrypt(req.password) != password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INTERNAL_ERROR,
                        "message": "Incorrect password",
                        "details": None
                    }
                }
            )

        # 判断hash是否在RechargeRecord中存在
        # 如果不存在写入记录
        # 如果存在，返回记录ID
        record = await session.scalar(
            select(RechargeRecord).where(RechargeRecord.hash == req.hash)
        )

        if record:
            return SuccessResponse(data={"record_id": record.id})
        
        # 使用user_id查询用户是否存在
        user = await session.scalar(
            select(User).where(User.id == int(req.user_id))
        )
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INTERNAL_ERROR,
                        "message": "User not found",
                        "details": None
                    }
                }
            )

        if not record:
            record = RechargeRecord(
                user_id=user.id,
                hash=req.hash,
                from_address=req.from_address,
                to_address=req.to_address,
                token_symbol=req.token_symbol,
                value=req.amount_decimal,
                status=1,
            )
            session.add(record)
            await session.flush()
            await session.refresh(record)

        # 增加用户余额
        chain_id = 0 if req.token_symbol == "TAKER" else 1
        await balance_service.add_user_balance(
            user_id=user.id,
            chain_id=chain_id,
            token_symbol=req.token_symbol,
            trade_item=Constants.TRADE_ITEM["DEPOSIT"],
            title=f"Recharge",
            amount=req.amount_decimal,
            source_id=record.id,
            session=session
        )

        session.commit()

        return SuccessResponse(data={"record_id": record.id})

    except HTTPException:
        raise
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Deposit callback failed",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/acceleration-quota-logs",
    response_model=SuccessResponse[UserAccelerationQuotaLogListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取用户加速配额日志",
    description="分页获取当前用户的加速配额变动日志"
)
async def get_acceleration_quota_logs(
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    query = select(UserAccelerationQuotaLog).where(
        UserAccelerationQuotaLog.user_id == current_user.id
    ).order_by(desc(UserAccelerationQuotaLog.created_at))

    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query) or 0

    result = await session.execute(
        query.offset((page - 1) * limit).limit(limit)
    )
    logs = result.scalars().all()

    items = [
        UserAccelerationQuotaLogItem(
            trade_type=log.trade_type,
            trade_item=log.trade_item,
            value=str(log.value),
            title=log.title,
            created_at=log.created_at
        ) for log in logs
    ]

    return SuccessResponse(
        data=UserAccelerationQuotaLogListResponse(
            total=total,
            items=items
        )
    )
