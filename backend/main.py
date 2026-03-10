"""
FastAPI 应用主入口

初始化 FastAPI 应用，配置中间件、异常处理器和路由
"""
import sys, os

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from jose import JWTError

from config import settings
from middleware.cors import setup_cors
from middleware.error_handler import ErrorHandlerMiddleware
from schemas.response import ErrorResponse, ErrorDetail, ErrorCode
from api.v1 import auth, users, assets, positions, exchange_rate, price_targets, market, admin_auth, \
    admin_price_targets, financing, data_dictionary, messages, coin_info, insurance_wallet, admin_slippage_configs, \
    ai_prediction, admin_data_dictionary, admin_messages, admin_financing_products, admin_users, admin_recharge_records, \
    admin_withdraw_records, admin_user_statistics, admin_positions, admin_overview, admin_ai_prediction_configs, \
    admin_upload_files, admin_coin_info, admin_balance_logs, admin_power_params, admin_power_level_params, \
    admin_investments, admin_user_power_wallets, admin_block_scan, admin_power_release_params, admin_team_level_params
import os
from utils.logging_config import setup_logging
from redis_client import redis_client

# 配置日志
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    
    启动时连接 Redis 并触发待结算持仓扫描，关闭时断开连接
    """
    # 启动时
    logger.info("应用启动中...")
    # 连接 Redis
    await redis_client.connect()

    # 使用分布式锁确保只有一个worker执行启动任务
    lock_key = "app_startup_lock"
    lock_acquired = False

    try:
        # 尝试获取锁，超时时间10秒，锁过期时间30秒
        lock_acquired = await redis_client.acquire_lock(lock_key, ttl_seconds=30)

        if lock_acquired:
            logger.info("获取启动锁成功，执行启动任务...")

            # 清理 Redis 中的订阅计数（防止服务重启后计数不准确）
            # 使用 DB 2 用于价格引擎通信
            try:
                import redis.asyncio as aioredis
                # 直接使用配置中的 PRICE_ENGINE_REDIS_URL
                price_engine_redis = aioredis.from_url(settings.PRICE_ENGINE_REDIS_URL, decode_responses=True)

                logger.info("清理 Redis 订阅计数...")
                cursor = 0
                cleaned_count = 0

                # 需要清理的键模式列表
                patterns = ["subscription_count:*", "free_prediction_subscription_count:*"]

                for pattern in patterns:
                    cursor = 0
                    while True:
                        # 使用 SCAN 命令查找匹配的键
                        cursor, keys = await price_engine_redis.scan(
                            cursor=cursor,
                            match=pattern,
                            count=100
                        )

                        # 删除找到的键
                        if keys:
                            await price_engine_redis.delete(*keys)
                            cleaned_count += len(keys)

                        # 如果 cursor 为 0，说明扫描完成
                        if cursor == 0:
                            break

                await price_engine_redis.close()
                logger.info(f"已清理 {cleaned_count} 个订阅计数键")
            except Exception as e:
                logger.error(f"清理订阅计数失败: {e}")

            # 触发一次待结算持仓扫描（处理停机期间到期的持仓）
            try:
                from tasks.settlement_tasks import scan_pending_settlements_task
                logger.info("触发启动时待结算持仓扫描...")
                scan_pending_settlements_task.apply_async(priority=10)  # 高优先级
                logger.info("启动时扫描任务已调度")
            except Exception as e:
                logger.error(f"启动时扫描任务调度失败: {e}")

            # 调度免费AI预测任务（确保系统启动时能正确调度当天的预测任务）
            try:
                from tasks.free_ai_prediction_tasks import schedule_free_ai_prediction_tasks
                logger.info("触发启动时免费AI预测任务调度...")
                schedule_free_ai_prediction_tasks.apply_async(priority=5)  # 中等优先级
                logger.info("启动时免费AI预测任务已调度")
            except Exception as e:
                logger.error(f"启动时免费AI预测任务调度失败: {e}")
        else:
            logger.info("启动锁已被其他worker获取，跳过启动任务")
    except Exception as e:
        logger.error(f"启动任务执行失败: {e}")
    finally:
        # 释放锁
        if lock_acquired:
            await redis_client.release_lock(lock_key)
            logger.info("释放启动锁")

    yield

    # 关闭时
    logger.info("应用关闭中...")
    await redis_client.close()


# 创建 FastAPI 应用实例
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="instantContract backend API service",
    docs_url="/api/buhf6wzzfcwu7d3t/docs",
    redoc_url="/api/fbdc3eukhf543v4p/redoc",
    openapi_url="/api/3pn2nh38kc5p7d5v/openapi.json",
    lifespan=lifespan
)


# ==================== 全局异常处理器 ====================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    处理请求验证错误（400）
    
    当请求参数不符合 Pydantic 模型定义时触发
    
    Args:
        request: 请求对象
        exc: 验证异常
    
    Returns:
        JSONResponse: 统一格式的错误响应
    """
    # 将错误转换为可序列化的格式
    errors = []
    for error in exc.errors():
        # 复制错误字典，确保所有值都是可序列化的
        serializable_error = {
            "loc": error.get("loc", []),
            "msg": str(error.get("msg", "")),
            "type": str(error.get("type", ""))
        }
        # 如果有 ctx，也转换为字符串
        if "ctx" in error:
            ctx = error["ctx"]
            serializable_error["ctx"] = {
                k: str(v) for k, v in ctx.items()
            } if isinstance(ctx, dict) else str(ctx)
        errors.append(serializable_error)

    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code="VALIDATION_ERROR",
                message="Request validation failed",
                details={
                    "errors": errors
                }
            )
        ).model_dump()
    )


@app.exception_handler(SQLAlchemyError)
async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    """
    处理数据库错误（500）
    
    捕获所有 SQLAlchemy 相关的数据库异常
    
    Args:
        request: 请求对象
        exc: 数据库异常
    
    Returns:
        JSONResponse: 统一格式的错误响应（不泄露敏感信息）
    """
    # 记录详细错误日志（生产环境应使用专业日志系统）
    if settings.DEBUG:
        print(f"Database error: {str(exc)}")

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code=ErrorCode.DATABASE_ERROR,
                message="Database operation failed, please try again later",
                details=None  # 不泄露数据库错误详情
            )
        ).model_dump()
    )


@app.exception_handler(JWTError)
async def jwt_exception_handler(request: Request, exc: JWTError):
    """
    处理 JWT 相关错误（401）
    
    捕获 JWT Token 解析、验证失败的异常
    
    Args:
        request: 请求对象
        exc: JWT 异常
    
    Returns:
        JSONResponse: 统一格式的错误响应
    """
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code=ErrorCode.INVALID_TOKEN,
                message="Token is invalid or expired",
                details=None
            )
        ).model_dump()
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    全局异常处理器（500）
    
    捕获所有未被其他处理器捕获的异常
    
    Args:
        request: 请求对象
        exc: 异常对象
    
    Returns:
        JSONResponse: 统一格式的错误响应（不泄露敏感信息）
    """
    # 记录详细错误日志（生产环境应使用专业日志系统）
    if settings.DEBUG:
        print(f"Unhandled exception: {type(exc).__name__}: {str(exc)}")
        import traceback
        traceback.print_exc()

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code=ErrorCode.INTERNAL_ERROR,
                message="Internal server error, please try again later",
                details=None  # 不泄露异常详情
            )
        ).model_dump()
    )


# ==================== 中间件配置 ====================

# 配置错误处理中间件
app.add_middleware(ErrorHandlerMiddleware)

# 配置 CORS 中间件（作为最外层中间件，确保错误响应也携带 CORS 头）
setup_cors(app)

# ==================== 路由注册 ====================

# 注册 API v1 路由
app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(assets.router, prefix="/api/v1")
app.include_router(positions.router, prefix="/api/v1")
app.include_router(exchange_rate.router, prefix="/api/v1")
app.include_router(price_targets.router, prefix="/api/v1")
app.include_router(market.router, prefix="/api/v1")
app.include_router(admin_auth.router, prefix="/api/v1")
app.include_router(admin_price_targets.router, prefix="/api/v1")
app.include_router(financing.router, prefix="/api/v1")
app.include_router(data_dictionary.router, prefix="/api/v1")
app.include_router(messages.router, prefix="/api/v1")
app.include_router(coin_info.router, prefix="/api/v1")
app.include_router(admin_coin_info.router, prefix="/api/v1")
app.include_router(insurance_wallet.router, prefix="/api/v1")
app.include_router(admin_slippage_configs.router, prefix="/api/v1")
app.include_router(ai_prediction.router, prefix="/api/v1")
app.include_router(admin_data_dictionary.router, prefix="/api/v1")
app.include_router(admin_messages.router, prefix="/api/v1")
app.include_router(admin_financing_products.router, prefix="/api/v1")
app.include_router(admin_users.router, prefix="/api/v1")
app.include_router(admin_recharge_records.router, prefix="/api/v1")
app.include_router(admin_withdraw_records.router, prefix="/api/v1")
app.include_router(admin_positions.router, prefix="/api/v1")
app.include_router(admin_user_statistics.router, prefix="/api/v1")
app.include_router(admin_overview.router, prefix="/api/v1")
app.include_router(admin_ai_prediction_configs.router, prefix="/api/v1")
app.include_router(admin_upload_files.router, prefix="/api/v1")
app.include_router(admin_balance_logs.router, prefix="/api/v1")
app.include_router(admin_power_level_params.router, prefix="/api/v1")
app.include_router(admin_power_params.router, prefix="/api/v1")
app.include_router(admin_power_release_params.router, prefix="/api/v1")
app.include_router(admin_investments.router, prefix="/api/v1")
app.include_router(admin_user_power_wallets.router, prefix="/api/v1")
app.include_router(admin_block_scan.router, prefix="/api/v1")
app.include_router(admin_team_level_params.router, prefix="/api/v1")


# ==================== 健康检查端点 ====================

@app.get("/health", tags=["健康检查"])
async def health_check():
    """
    健康检查端点
    
    用于容器编排系统（如 Docker、Kubernetes）检查服务状态
    
    Returns:
        dict: 服务状态信息
    """
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION
    }


@app.get("/", tags=["根路径"])
async def root():
    """
    根路径端点
    
    返回 API 基本信息
    
    Returns:
        dict: API 信息
    """
    return {
        "message": "Welcome to instantContract API",
        "version": settings.APP_VERSION,
        "docs": "/api/buhf6wzzfcwu7d3t/docs"
    }
# todo SSE改造，普通HTTP、或者websocket p2
# todo cron定时任务独立部署
# todo SSE 改造为专用实时网关（或 WebSocket 网关），API 主服务只做鉴权和订阅授权。
# ToDo 索引与查询治理：给 distribution_handle_queue(handle_status, id) 建索引；所有分页接口改 COUNT(*)。
# ToDo 可观测性：接入 OpenTelemetry + Prometheus，建立 SLO（p95 延迟、错误率、队列堆积、DB 连接占用、SSE 在线数）。
