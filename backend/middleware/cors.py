"""CORS 中间件配置"""

from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI
from config import settings


def setup_cors(app: FastAPI) -> None:
    """
    配置 CORS 中间件
    
    Args:
        app: FastAPI 应用实例
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "Accept",
            "Origin",
            "X-Requested-With",
        ],
        expose_headers=["Content-Length", "Content-Type"],
        max_age=600,  # 预检请求缓存时间（秒）
    )
