"""
测试专用的 FastAPI 应用实例

移除了频率限制中间件，用于集成测试
"""
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from jose import JWTError
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from middleware.cors import setup_cors
from schemas.response import ErrorResponse, ErrorDetail, ErrorCode
from api.v1 import auth, users, assets, positions, exchange_rate, price_targets, market, admin_auth, admin_price_targets, data_dictionary, messages, coin_info, insurance_wallet, ai_prediction
from api.deps import get_db
from database import AsyncSessionLocal


# 创建测试用的 FastAPI 应用实例
test_app = FastAPI(
    title=settings.APP_NAME + " (Test)",
    version=settings.APP_VERSION,
    description="instantContract 后端 API 服务 - 测试环境",
    docs_url="/api/buhf6wzzfcwu7d3t/docs",
    redoc_url="/api/fbdc3eukhf543v4p/redoc",
    openapi_url="/api/3pn2nh38kc5p7d5v/openapi.json"
)


# ==================== 全局异常处理器 ====================

@test_app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """处理请求验证错误（400）"""
    # 将错误对象转换为可序列化的格式
    errors = []
    for error in exc.errors():
        error_dict = {
            "type": error.get("type"),
            "loc": error.get("loc"),
            "msg": error.get("msg"),
            "input": str(error.get("input")) if error.get("input") is not None else None
        }
        errors.append(error_dict)
    
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code="VALIDATION_ERROR",
                message="请求参数验证失败",
                details={
                    "errors": errors
                }
            )
        ).model_dump()
    )


@test_app.exception_handler(SQLAlchemyError)
async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    """处理数据库错误（500）"""
    if settings.DEBUG:
        print(f"Database error: {str(exc)}")
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code=ErrorCode.DATABASE_ERROR,
                message="数据库操作失败，请稍后重试",
                details=None
            )
        ).model_dump()
    )


@test_app.exception_handler(JWTError)
async def jwt_exception_handler(request: Request, exc: JWTError):
    """处理 JWT 相关错误（401）"""
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content=ErrorResponse(
            success=False,
            error=ErrorDetail(
                code=ErrorCode.INVALID_TOKEN,
                message="Token 无效或已过期",
                details=None
            )
        ).model_dump()
    )


@test_app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理器（500）"""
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
                message="服务器内部错误，请稍后重试",
                details=None
            )
        ).model_dump()
    )


# ==================== 中间件配置 ====================

# 配置 CORS 中间件
setup_cors(test_app)

# 注意：不添加频率限制中间件，用于测试


# ==================== 路由注册 ====================

# 注册 API v1 路由
test_app.include_router(auth.router, prefix="/api/v1")
test_app.include_router(users.router, prefix="/api/v1")
test_app.include_router(assets.router, prefix="/api/v1")
test_app.include_router(positions.router, prefix="/api/v1")
test_app.include_router(exchange_rate.router, prefix="/api/v1")
test_app.include_router(price_targets.router, prefix="/api/v1")
test_app.include_router(market.router, prefix="/api/v1")
test_app.include_router(admin_auth.router, prefix="/api/v1")
test_app.include_router(admin_price_targets.router, prefix="/api/v1")
test_app.include_router(data_dictionary.router, prefix="/api/v1")
test_app.include_router(messages.router, prefix="/api/v1")
test_app.include_router(coin_info.router, prefix="/api/v1")
test_app.include_router(insurance_wallet.router, prefix="/api/v1")
test_app.include_router(ai_prediction.router, prefix="/api/v1")


# ==================== 健康检查端点 ====================

@test_app.get("/health", tags=["健康检查"])
async def health_check():
    """健康检查端点"""
    return {
        "status": "healthy",
        "service": settings.APP_NAME + " (Test)",
        "version": settings.APP_VERSION
    }


@test_app.get("/", tags=["根路径"])
async def root():
    """根路径端点"""
    return {
        "message": "Welcome to instantContract API (Test)",
        "version": settings.APP_VERSION,
        "docs": "/api/buhf6wzzfcwu7d3t/docs"
    }
