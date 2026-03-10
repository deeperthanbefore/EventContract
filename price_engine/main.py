"""
Price Engine Main Entry Point

价格引擎主入口，负责：
- 启动 FastAPI 健康检查服务器
- 初始化所有组件（WebSocket、Redis、PostgreSQL）
- 启动主事件循环
"""

import asyncio
import logging
import signal
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from config import settings
from engine import PriceEngine
from logging_config import setup_logging

# Configure logging
setup_logging()
logger = logging.getLogger("PriceEngine")

# 全局价格引擎实例
price_engine: Optional[PriceEngine] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global price_engine

    logger.info("Price Engine starting...")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Timezone: {settings.TZ}")

    # 初始化并启动价格引擎
    price_engine = PriceEngine()

    try:
        await price_engine.start()
        logger.info("Price Engine started successfully")
    except Exception as e:
        logger.error(f"Failed to start Price Engine: {e}")
        # 即使启动失败，也让健康检查服务器运行，以便诊断问题

    yield

    # Graceful shutdown
    logger.info("Price Engine shutting down...")

    if price_engine:
        await price_engine.stop()

    logger.info("Price Engine shutdown complete")


# Create FastAPI app for health check
app = FastAPI(
    title="Price Engine",
    description="可管理市场价格引擎服务",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check() -> JSONResponse:
    """
    健康检查端点

    返回数据源、Redis、PostgreSQL 连接状态
    响应时间 < 2 秒

    需求：14.1-14.5
    """
    timestamp = datetime.now(timezone.utc).isoformat()

    # 从价格引擎获取实际状态
    if price_engine and price_engine.is_running:
        stats = price_engine.get_stats()
        components = stats.get("components", {})

        # 获取数据源信息
        data_source_manager = components.get("data_source_manager", {})
        all_data_sources = data_source_manager.get("data_sources", [])
        connected_data_sources = data_source_manager.get("connected_data_sources", [])
        
        # 检查Redis和PostgreSQL连接状态
        storage = components.get("storage", {})
        redis_connected = storage.get("redis_connected", False)
        postgres_connected = storage.get("postgres_connected", False)

        # 获取订阅信息
        subscription_manager = components.get("subscription_manager", {})
        subscribed_symbols = subscription_manager.get("subscribed_symbols", [])
    else:
        all_data_sources = []
        connected_data_sources = []
        redis_connected = False
        postgres_connected = False
        subscribed_symbols = []

    # 构建数据源连接状态
    data_source_connections = {}
    for source in all_data_sources:
        data_source_connections[source] = "connected" if source in connected_data_sources else "disconnected"
    
    # 构建整体连接状态
    connections = {
        "data_sources": data_source_connections,
        "redis": "connected" if redis_connected else "disconnected",
        "postgres": "connected" if postgres_connected else "disconnected",
    }

    subscriptions = {
        "active_symbols": subscribed_symbols,
        "total_count": len(subscribed_symbols),
    }

    # Determine overall health status
    # 健康状态：至少有一个数据源连接，且Redis和PostgreSQL都连接
    has_connected_data_source = len(connected_data_sources) > 0
    all_essential_connected = all([
        has_connected_data_source,
        redis_connected,
        postgres_connected,
    ])

    status = "healthy" if all_essential_connected else "unhealthy"
    status_code = 200 if all_essential_connected else 503

    response_data = {
        "status": status,
        "timestamp": timestamp,
        "connections": connections,
        "subscriptions": subscriptions,
        "data_sources": {
            "total": len(all_data_sources),
            "connected": len(connected_data_sources),
            "connected_list": connected_data_sources
        }
    }

    return JSONResponse(content=response_data, status_code=status_code)


if __name__ == "__main__":
    import uvicorn

    logger.info(f"Starting Price Engine on port {settings.HEALTH_CHECK_PORT}")

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.HEALTH_CHECK_PORT,
        log_level=settings.LOG_LEVEL.lower(),
    )
