"""
AI预测API模块

实现AI预测相关的API接口，包括特权购买和免费AI预测SSE等功能
"""
import asyncio
import logging
from datetime import datetime, timezone, time
from typing import Optional, Any
import pytz
import msgspec

from fastapi import APIRouter, Depends, HTTPException, Request, status, Header
from fastapi.responses import StreamingResponse
import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_user, get_current_user_claims
from config import settings
from database import AsyncSessionLocal
from models.user import User
from services.ai_prediction_service import AIPredictionService
from schemas.response import SuccessResponse, ErrorResponse
from schemas.ai_prediction import AIPrivilegeConfigResponse

logger = logging.getLogger(__name__)

def _json_loads(payload: str | bytes) -> Any:
    return msgspec.json.decode(payload)


def _json_dumps(payload: Any) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


_JSON_DECODE_ERROR = msgspec.DecodeError
_JSON_BACKEND = "msgspec"

logger.info(f"AI prediction API JSON backend selected: {_JSON_BACKEND}")

router = APIRouter(prefix="/ai-prediction", tags=["AI预测"])

# Redis 键前缀
FREE_PREDICTION_SUBSCRIPTION_COUNT_KEY = "free_prediction_subscription_count:{symbol}"
FREE_PREDICTION_CHANNEL = "free_prediction:{symbol}"


async def get_redis_client() -> Optional[redis.Redis]:
    """
    获取 Redis 客户端用于免费AI预测 SSE
    
    使用 DB 2 用于价格引擎通信（DB 0 用于 Celery，DB 1 用于缓存）
    
    Returns:
        Optional[redis.Redis]: Redis 客户端，连接失败返回 None
    """
    try:
        redis_url = settings.PRICE_ENGINE_REDIS_URL

        client = redis.from_url(
            redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=None,  # Pub/Sub 需要长连接，不设置超时
            max_connections=getattr(settings, "REDIS_MAX_CONNECTIONS", 50),
            health_check_interval=getattr(settings, "REDIS_HEALTH_CHECK_INTERVAL", 30),
        )
        await client.ping()
        return client
    except Exception as e:
        logger.error(f"Failed to connect to Redis for free AI prediction SSE: {e}")
        return None


async def increment_free_prediction_subscription_count(
        redis_client: redis.Redis,
        symbol: str
) -> int:
    """
    增加免费AI预测订阅计数
    
    Args:
        redis_client: Redis 客户端
        symbol: 平台市场符号（如 BTC/TAKER）
    
    Returns:
        int: 增加后的订阅计数
    """
    key = FREE_PREDICTION_SUBSCRIPTION_COUNT_KEY.format(symbol=symbol)
    count = await redis_client.incr(key)
    logger.info(f"Free AI prediction subscription count incremented for {symbol}: {count}")
    return count


async def decrement_free_prediction_subscription_count(
        redis_client: redis.Redis,
        symbol: str
) -> int:
    """
    减少免费AI预测订阅计数
    
    Args:
        redis_client: Redis 客户端
        symbol: 平台市场符号（如 BTC/TAKER）
    
    Returns:
        int: 减少后的订阅计数
    """
    key = FREE_PREDICTION_SUBSCRIPTION_COUNT_KEY.format(symbol=symbol)
    count = await redis_client.decr(key)
    # 确保计数不会小于 0
    if count < 0:
        await redis_client.set(key, 0)
        count = 0
    logger.info(f"Free AI prediction subscription count decremented for {symbol}: {count}")
    return count


def validate_symbol(symbol: str) -> bool:
    """
    验证平台市场符号格式
    
    Args:
        symbol: 市场符号
    
    Returns:
        bool: 是否有效
    """
    return bool(symbol)


@router.post("/privilege/purchase")
async def purchase_ai_prediction_privilege(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_db),
        timezone: str = Header(default="Asia/Shanghai", description="用户时区，如Asia/Shanghai")
):
    """
    购买AI预测特权
    
    购买AI预测特权，扣除用户对应token数量，每日有购买次数限制
    
    Args:
        current_user: 当前认证用户
        session: 数据库会话
        timezone: 用户时区，默认东八区
        
    Returns:
        dict: 购买结果
        
    Raises:
        HTTPException: 购买失败时抛出异常
    """
    try:
        ai_prediction_service = AIPredictionService()

        # 调用服务层处理购买逻辑
        result = await ai_prediction_service.purchase_privilege(user_id=current_user.id, tz=timezone, session=session)

        if result["success"]:
            return {
                "success": True,
                "data": {
                    "user_id": current_user.id,
                    "timezone": timezone,
                    "message": result["message"]
                }
            }
        else:
            return {
                "success": False,
                "error": {
                    "code": "AI_PREDICTION_001_BALANCE_NOT_ENOUGH",
                    "message": result["message"],
                    "details": None
                }
            }
    except Exception as e:
        logger.error(f"购买AI预测特权失败: {str(e)}")
        return {
            "success": False,
            "error": {
                "code": "AI_PREDICTION_999",
                "message": f"Purchase failed: {str(e)}",
                "details": None
            }
        }


@router.post("/start", deprecated=True)
async def start_ai_prediction(
        symbol: str,
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_db),
        timezone: str = Header(default="Asia/Shanghai", description="用户时区，如Asia/Shanghai")
):
    """
    启动AI预测
    
    启动AI预测，调用外部API获取预测结果，消耗用户当天的可用预测次数
    
    Args:
        symbol: 市场符号（如BTC/TAKER）
        current_user: 当前认证用户
        session: 数据库会话
        timezone: 用户时区，默认东八区
        
    Returns:
        dict: 预测结果
        
    Raises:
        HTTPException: 预测失败时抛出异常
        
    Deprecated:
        此接口已弃用，请使用 /api/v1/ai-prediction/start/sse/{symbol} 接口
    """
    try:
        ai_prediction_service = AIPredictionService()

        # 调用服务层处理预测逻辑
        result = await ai_prediction_service.start_prediction(user_id=current_user.id, symbol=symbol, tz=timezone,
                                                              session=session)

        if result["success"]:
            return {
                "success": True,
                "data": result["data"]
            }
        else:
            return {
                "success": False,
                "error": {
                    "code": "AI_PREDICTION_002",
                    "message": result["message"],
                    "details": None
                }
            }
    except Exception as e:
        logger.error(f"启动AI预测失败: {str(e)}")
        return {
            "success": False,
            "error": {
                "code": "AI_PREDICTION_999",
                "message": f"Prediction failed: {str(e)}",
                "details": None
            }
        }


@router.get(
    "/start/sse/{symbol:path}",
    summary="手动AI预测SSE流",
    description="建立SSE连接，获取指定交易对的手动AI预测结果。系统将在指定时间执行预测并返回结果。",
    responses={
        200: {
            "description": "SSE connection established successfully",
            "content": {
                "text/event-stream": {
                    "example": "event: prediction_time\ndata: {\"symbol\": \"BTC/TAKER\", \"prediction_kline_time\": \"2025-12-15T10:30:00+00:00\", \"execute_time\": \"2025-12-15T10:29:45+00:00\", \"return_time\": \"2025-12-15T10:30:00+00:00\"}\n\nevent: prediction_result\ndata: {\"symbol\": \"BTC/TAKER\", \"prediction_result\": \"bullish\", \"bullish\": \"0.75\", \"bearish\": \"0.25\", \"prediction_kline_time\": \"2025-12-15T10:30:00+00:00\"}"
                }
            }
        }
    }
)
async def start_ai_prediction_sse(
        symbol: str,
        request: Request,
        current_user: dict = Depends(get_current_user_claims),
        timezone: str = Header(default="Asia/Shanghai", description="用户时区，如Asia/Shanghai")
):
    """
    手动AI预测SSE流端点
    
    建立Server-Sent Events (SSE)连接，用于获取指定交易对的手动AI预测结果。
    系统将按照以下流程执行：
    1. 检查用户当天的可用预测次数
    2. 计算预测的K线时间（当前分钟的最后15秒前预测下个K线，否则预测下下个K线）
    3. 等待到当前分钟或下个分钟的45秒时执行预测
    4. 等待到预测K线时间的开始时刻返回数据
    5. 结束SSE连接
    
    Args:
        symbol: 市场符号（如BTC/TAKER）
        request: FastAPI请求对象（用于检测客户端断开）
        current_user: 当前认证用户信息（来自 Authorization Header）
        timezone: 用户时区，默认东八区
        
    Returns:
        StreamingResponse: SSE流式响应
        
    Raises:
        HTTPException:
            - 400: 无效的交易对符号
            - 401: 未授权访问
            - 500: 服务器内部错误
    """
    import asyncio
    from datetime import timedelta

    try:
        user_id = current_user["id"]

        # 验证符号格式
        if not validate_symbol(symbol):
            # 返回错误响应
            error_data = {
                "success": False,
                "error": {
                    "code": "INVALID_SYMBOL",
                    "message": "Invalid trading pair symbol",
                    "details": {"symbol": symbol}
                }
            }

            async def error_event_generator():
                yield f"event: error\ndata: {_json_dumps(error_data)}\n\n"

            return StreamingResponse(
                error_event_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no"
                }
            )

        ai_prediction_service = AIPredictionService()

        # 步骤0：检查用户当天的可用预测次数
        async with AsyncSessionLocal() as session:
            available_predictions = await ai_prediction_service.get_daily_available_predictions(
                user_id=user_id,
                tz=timezone,
                session=session
            )

        if available_predictions <= 0:
            # 返回错误响应
            error_data = {
                "success": False,
                "error": {
                    "code": "AI_PREDICTION_002",
                    "message": "Daily available prediction count exhausted",
                    "details": None
                }
            }

            async def error_event_generator():
                yield f"event: error\ndata: {_json_dumps(error_data)}\n\n"

            return StreamingResponse(
                error_event_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no"
                }
            )

        async def event_generator():
            try:
                # 获取当前UTC时间
                from datetime import timezone as dt_timezone
                now_utc = datetime.now(dt_timezone.utc)
                current_second = now_utc.second

                # 步骤1：计算预测的K线时间
                if current_second < 45:  # 当前分钟的最后15秒之前
                    # 预测下个K线（当前分钟+1）
                    prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
                else:
                    # 预测下下个K线（当前分钟+2）
                    prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)

                # 计算执行预测的时间（当前分钟或下个分钟的45秒）
                execute_time = now_utc.replace(second=45, microsecond=0)
                if current_second >= 45:
                    execute_time += timedelta(minutes=1)

                # 计算返回数据的时间（下个分钟的开头）
                return_time = prediction_kline_time

                # 发送预测时间信息
                prediction_time_data = {
                    "symbol": symbol,
                    "prediction_kline_time": prediction_kline_time.isoformat(),
                    "execute_time": execute_time.isoformat(),
                    "return_time": return_time.isoformat()
                }
                yield f"event: prediction_time\ndata: {_json_dumps(prediction_time_data)}\n\n"

                # 检查客户端是否断开连接
                if await request.is_disconnected():
                    logger.info(f"Client disconnected before prediction: symbol={symbol}, user_id={user_id}")
                    return

                # 步骤2：等待到执行预测的时间
                wait_time_seconds = (execute_time - now_utc).total_seconds()
                if wait_time_seconds > 0:
                    logger.info(f"Waiting {wait_time_seconds:.2f} seconds to execute prediction for {symbol}")
                    # 每1秒检查一次客户端是否断开连接
                    for _ in range(int(wait_time_seconds)):
                        if await request.is_disconnected():
                            logger.info(f"Client disconnected during wait: symbol={symbol}, user_id={user_id}")
                            return
                        await asyncio.sleep(1)
                    # 等待剩余时间
                    await asyncio.sleep(wait_time_seconds - int(wait_time_seconds))

                # 检查客户端是否断开连接
                if await request.is_disconnected():
                    logger.info(
                        f"Client disconnected before prediction execution: symbol={symbol}, user_id={user_id}")
                    return

                # 执行预测逻辑
                logger.info(f"Executing prediction for {symbol} at {datetime.now(dt_timezone.utc)}")
                async with AsyncSessionLocal() as session:
                    result = await ai_prediction_service.start_prediction(
                        user_id=user_id,
                        symbol=symbol,
                        tz=timezone,
                        session=session,
                        prediction_kline_time=prediction_kline_time
                    )
                    await session.commit()

                if not result["success"]:
                    # 返回错误响应
                    error_data = {
                        "success": False,
                        "error": {
                            "code": "AI_PREDICTION_002",
                            "message": result["message"],
                            "details": None
                        }
                    }
                    yield f"event: error\ndata: {_json_dumps(error_data)}\n\n"
                    return

                # 步骤3：等待到返回数据的时间
                now_after_prediction = datetime.now(dt_timezone.utc)
                wait_time_seconds = (return_time - now_after_prediction).total_seconds()
                if wait_time_seconds > 0:
                    logger.info(f"Waiting {wait_time_seconds:.2f} seconds to return prediction result for {symbol}")
                    # 每1秒检查一次客户端是否断开连接
                    for _ in range(int(wait_time_seconds)):
                        if await request.is_disconnected():
                            logger.info(
                                f"Client disconnected during result wait: symbol={symbol}, user_id={user_id}")
                            return
                        await asyncio.sleep(1)
                    # 等待剩余时间
                    await asyncio.sleep(wait_time_seconds - int(wait_time_seconds))

                # 检查客户端是否断开连接
                if await request.is_disconnected():
                    logger.info(f"Client disconnected before result return: symbol={symbol}, user_id={user_id}")
                    return

                # 返回预测结果
                prediction_data = result["data"].copy()
                prediction_data["prediction_kline_time"] = prediction_kline_time.isoformat()

                yield f"event: prediction_result\ndata: {_json_dumps(prediction_data)}\n\n"
                logger.info(f"Prediction result returned for {symbol}: {prediction_data}")

            except asyncio.CancelledError:
                logger.info(f"Prediction task cancelled: symbol={symbol}, user_id={user_id}")
            except Exception as e:
                logger.error(f"Error in AI prediction SSE: {str(e)}")
                # 返回错误响应
                error_data = {
                    "success": False,
                    "error": {
                        "code": "AI_PREDICTION_999",
                        "message": f"Prediction failed: {str(e)}",
                        "details": None
                    }
                }
                yield f"event: error\ndata: {_json_dumps(error_data)}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"
            }
        )

    except Exception as e:
        logger.error(f"启动AI预测SSE失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": "AI_PREDICTION_999",
                    "message": f"Prediction failed: {str(e)}",
                    "details": None
                }
            }
        )


@router.get("/configs/free-prediction")
async def get_free_prediction_configs(
        session: AsyncSession = Depends(get_db),
        timezone: str = Header(default="Asia/Shanghai", description="用户时区，如Asia/Shanghai")
):
    """
    获取免费AI预测配置
    
    获取免费AI预测的相关配置，包括启动时间、每次释放的次数和时间间隔
    
    Args:
        session: 数据库会话
        timezone: 用户时区，默认东八区
        
    Returns:
        dict: 免费AI预测配置，包含格式化的时间值
    """
    try:
        ai_prediction_service = AIPredictionService()

        # 调用服务层获取免费预测配置
        configs = await ai_prediction_service.get_free_prediction_configs(tz=timezone, session=session)

        return {
            "success": True,
            "data": configs
        }
    except Exception as e:
        logger.error(f"获取免费AI预测配置失败: {str(e)}")
        return {
            "success": False,
            "error": {
                "code": "AI_PREDICTION_999",
                "message": f"Failed to retrieve configuration: {str(e)}",
                "details": None
            }
        }


@router.get(
    "/configs/privilege",
    response_model=SuccessResponse[AIPrivilegeConfigResponse],
    status_code=status.HTTP_200_OK,
    summary="获取AI预测特权配置",
    description="获取AI预测特权相关的配置参数，用于前端展示和业务逻辑判断"
)
async def get_privilege_configs(
        session: AsyncSession = Depends(get_db)
):
    """
    获取AI预测特权配置
    
    获取AI预测特权相关的配置参数，用于前端展示和业务逻辑判断。
    这些参数不是免费AI预测方面的数据，而是付费特权预测相关的配置。
    
    Args:
        session: 数据库会话（自动注入）
    
    Returns:
        SuccessResponse[AIPrivilegeConfigResponse]: AI预测特权配置响应
    
    Raises:
        HTTPException: 当数据库查询失败时，返回500错误
    """
    try:
        ai_prediction_service = AIPredictionService()

        # 调用服务层获取所有配置
        all_configs = await ai_prediction_service.get_all_configs(session)

        # 过滤出需要的三个特权配置参数
        privilege_configs = {
            "privilege_price": all_configs.get("privilege_price"),
            "daily_purchase_limit": all_configs.get("daily_purchase_limit"),
            "privilege_prediction_count": all_configs.get("privilege_prediction_count")
        }

        return SuccessResponse(data=privilege_configs)
    except Exception as e:
        logger.error(f"获取AI预测特权配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": "AI_PREDICTION_999",
                    "message": f"Failed to retrieve configuration: {str(e)}",
                    "details": None
                }
            }
        )


@router.get(
    "/daily-prediction-stats",
    summary="获取用户当天AI预测次数统计",
    description="获取用户当天（以用户时区为准）总的可用预测次数与当前已用预测次数"
)
async def get_daily_prediction_stats(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_db),
        timezone: str = Header(default="Asia/Shanghai", description="用户时区，如Asia/Shanghai")
):
    """
    获取用户当天AI预测次数统计
    
    获取用户当天（以用户时区为准）总的可用预测次数与当前已用预测次数
    
    Args:
        current_user: 当前认证用户
        session: 数据库会话
        timezone: 用户时区，默认东八区
        
    Returns:
        dict: 包含总可用次数、已用次数和剩余可用次数的响应
    """
    try:
        ai_prediction_service = AIPredictionService()

        # 调用服务层获取预测次数统计
        stats = await ai_prediction_service.get_daily_prediction_stats(user_id=current_user.id, tz=timezone,
                                                                       session=session)

        return {
            "success": True,
            "data": {
                "user_id": current_user.id,
                "timezone": timezone,
                "total_available": stats["total_available"],
                "used_count": stats["used_count"],
                "remaining_available": stats["remaining_available"]
            }
        }
    except Exception as e:
        logger.error(f"获取用户当天AI预测次数统计失败: {str(e)}")
        return {
            "success": False,
            "error": {
                "code": "AI_PREDICTION_999",
                "message": f"Failed to retrieve prediction statistics: {str(e)}",
                "details": None
            }
        }


@router.get(
    "/free-prediction/sse/{symbol:path}",
    summary="免费AI预测SSE流",
    description="建立SSE连接，接收指定交易对的免费AI预测更新。支持通过X-Timezone请求头传递时区信息，服务端将根据用户时区计算准确的推送序号。",
    responses={
        200: {
            "description": "SSE connection established successfully",
            "content": {
                "text/event-stream": {
                    "example": "event: prediction_update\ndata: {\"symbol\": \"BTC/TAKER\", \"prediction_result\": \"bullish\", \"bullish\": \"0.68687977\", \"bearish\": \"0.31312023\", \"total_daily_predictions\": 30, \"current_prediction_index\": 16, \"timestamp\": \"2025-12-11T06:53:41.645741+00:00\"}\n\nevent: connected\ndata: {\"symbol\": \"BTC/TAKER\", \"timestamp\": \"2025-12-11T06:53:41.645741+00:00\"}\n\n"
                }
            }
        }
    }
)
async def free_ai_prediction_stream(
        symbol: str,
        request: Request,
        current_user: dict = Depends(get_current_user_claims),
        X_Timezone: Optional[str] = Header(None, alias="X-Timezone")
):
    """
    免费AI预测SSE流端点
    
    建立Server-Sent Events (SSE)连接，用于实时推送免费AI预测更新。
    
    支持认证方式：
    1. Authorization头中的Bearer Token

    支持通过X-Timezone请求头传递时区信息，服务端将根据用户时区计算准确的推送序号：
    - 序号计算公式：free_ai_prediction_count_per_release*(n-1)+current_prediction_index+1
    - 其中n是用户处于第n个推送时段
    - 例如：用户处于第2个推送时段，current_prediction_index=0，则序号为15*(2-1)+0+1=16
    
    SSE消息格式：
    ```
    event: prediction_update
    data: {"symbol": "BTC/TAKER", "prediction_result": "bullish", "bullish": "0.68687977", "bearish": "0.31312023", "total_daily_predictions": 30, "current_prediction_index": 16, "timestamp": "2025-12-11T06:53:41.645741+00:00"}

    event: connected
    data: {"symbol": "BTC/TAKER", "timestamp": "2025-12-11T06:53:41.645741+00:00"}
    ```
    
    Args:
        symbol: 平台市场符号（如BTC/TAKER）
        request: FastAPI请求对象（用于检测客户端断开）
        current_user: 当前认证用户信息（来自 Authorization Header）
        X_Timezone: 用户时区（通过请求头X-Timezone传递，默认Asia/Shanghai）
        
    Returns:
        StreamingResponse: SSE流式响应
        
    Raises:
        HTTPException:
            - 400: 无效的交易对符号
            - 401: 未授权访问
            - 503: Redis服务不可用
    """
    user_id = current_user["id"]
    logger.info(f"Free AI prediction SSE connection request: symbol={symbol}, user_id={user_id}")

    # 验证符号格式
    if not validate_symbol(symbol):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "INVALID_SYMBOL",
                    "message": "Invalid trading pair symbol",
                    "details": {"symbol": symbol}
                }
            }
        )

    # 获取Redis客户端
    redis_conn_task = asyncio.create_task(get_redis_client())

    # 获取AI预测配置
    ai_prediction_service = AIPredictionService()
    ai_configs_cache = {
        "free_ai_prediction_launch_time": ["02:30:00", "11:30:00"],
        "free_ai_prediction_count_per_release": 15,
    }
    last_config_refresh_ts = 0.0
    config_refresh_interval_seconds = 300.0

    # 创建SSE消息队列
    queue = asyncio.Queue()

    if not (redis_conn := await redis_conn_task):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Free AI prediction service is temporarily unavailable",
                    "details": None
                }
            }
        )
    # 增加订阅计数（若失败需立刻关闭连接，避免泄漏）
    try:
        count = await increment_free_prediction_subscription_count(redis_conn, symbol)
        logger.info(f"Free AI prediction subscription count for {symbol}: {count}")
    except Exception as e:
        logger.error(f"Failed to increment free prediction subscription count for {symbol}: {e}")
        try:
            await redis_conn.aclose()
        except AttributeError:
            await redis_conn.close()
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Free AI prediction service is temporarily unavailable",
                    "details": None
                }
            }
        )

    async def refresh_ai_configs(force: bool = False):
        nonlocal last_config_refresh_ts, ai_configs_cache
        now_ts = asyncio.get_running_loop().time()
        if not force and now_ts - last_config_refresh_ts < config_refresh_interval_seconds:
            return
        try:
            async with AsyncSessionLocal() as session:
                ai_configs = await ai_prediction_service.get_all_configs(session)
                ai_configs_cache["free_ai_prediction_launch_time"] = ai_configs.get(
                    "free_ai_prediction_launch_time",
                    ai_configs_cache["free_ai_prediction_launch_time"],
                )
                ai_configs_cache["free_ai_prediction_count_per_release"] = ai_configs.get(
                    "free_ai_prediction_count_per_release",
                    ai_configs_cache["free_ai_prediction_count_per_release"],
                )
                last_config_refresh_ts = now_ts
                logger.info(
                    "Refreshed AI prediction SSE configs: launch_times=%s count_per_release=%s",
                    ai_configs_cache["free_ai_prediction_launch_time"],
                    ai_configs_cache["free_ai_prediction_count_per_release"],
                )
        except Exception as cfg_e:
            logger.warning(f"Failed to refresh AI prediction SSE configs, using cache/defaults: {cfg_e}")

    async def event_generator():
        """
        SSE事件生成器
        
        持续从队列中读取消息并格式化为SSE格式，
        同时监听Redis频道接收免费AI预测更新
        """
        pubsub = None
        redis_listener_task = None

        try:
            # 发送连接成功消息
            connected_msg = _json_dumps({
                "symbol": symbol,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            yield f"event: connected\ndata: {connected_msg}\n\n"

            # 创建Redis Pub/Sub订阅
            pubsub = redis_conn.pubsub()
            channel = FREE_PREDICTION_CHANNEL.format(symbol=symbol)
            await pubsub.subscribe(channel)
            logger.info(f"Subscribed to Redis channel: {channel}")

            # 启动Redis消息监听任务
            async def redis_listener():
                """监听Redis频道并将消息放入队列"""
                try:
                    async for message in pubsub.listen():
                        if message["type"] == "message":
                            try:
                                data = _json_loads(message["data"])
                                await queue.put({
                                    "event": "prediction_update",
                                    "data": data
                                })
                            except _JSON_DECODE_ERROR as e:
                                logger.warning(
                                    "Invalid JSON from Redis for free prediction, "
                                    f"backend={_JSON_BACKEND}, error={e}"
                                )
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.error(f"Redis listener error for free prediction: {e}")

            redis_listener_task = asyncio.create_task(redis_listener())

            # 心跳配置
            last_activity = asyncio.get_event_loop().time()
            heartbeat_interval = 30  # 30秒心跳间隔

            # 时区处理
            user_timezone = X_Timezone or "Asia/Shanghai"
            try:
                # 验证时区有效性
                tz = pytz.timezone(user_timezone)
            except pytz.exceptions.UnknownTimeZoneError:
                logger.warning(f"Invalid timezone: {user_timezone}, using default timezone Asia/Shanghai")
                tz = pytz.timezone("Asia/Shanghai")
                user_timezone = "Asia/Shanghai"

            logger.info(f"Using timezone for free AI prediction: {user_timezone}")
            await refresh_ai_configs(force=True)

            while True:
                # 检查客户端是否断开连接
                if await request.is_disconnected():
                    logger.info(f"Client disconnected (detected): symbol={symbol}, user_id={user_id}")
                    break

                try:
                    # 等待消息，超时时间为1秒
                    message = await asyncio.wait_for(queue.get(), timeout=1.0)

                    # 格式化SSE消息
                    event_type = message.get("event", "message")
                    data = message.get("data", {})

                    # 如果是预测更新，计算用户角度的推送序号
                    if event_type == "prediction_update":
                        await refresh_ai_configs()
                        # 获取当前时间并转换为用户时区
                        now_utc = datetime.now(timezone.utc)
                        now_user_time = now_utc.astimezone(tz)
                        now_user_time_only = now_user_time.time()

                        # 获取当前预测索引
                        current_prediction_index = data.get("current_prediction_index", 0)
                        # 提取关键配置
                        free_ai_prediction_launch_time = ai_configs_cache.get(
                            "free_ai_prediction_launch_time",
                            ["02:30:00", "11:30:00"],
                        )
                        free_ai_prediction_count_per_release = ai_configs_cache.get(
                            "free_ai_prediction_count_per_release",
                            15,
                        )
                        # 解析配置的推送时间（UTC时间）并转换为用户时区的时间，然后排序
                        # 1. 先将所有UTC时间转换为用户时区时间
                        # 2. 然后对用户时区时间进行排序
                        # 3. 最后根据排序后的时间列表确定当前时段
                        launch_times_user_with_utc = []
                        for time_str in free_ai_prediction_launch_time:
                            # 将配置的时间字符串解析为时间对象
                            utc_time = datetime.strptime(time_str, "%H:%M:%S").time()
                            # 创建完整的UTC日期时间
                            utc_datetime = datetime.combine(now_utc.date(), utc_time, tzinfo=timezone.utc)
                            # 转换为用户时区
                            user_datetime = utc_datetime.astimezone(tz)
                            # 存储用户时区时间和对应的UTC时间
                            launch_times_user_with_utc.append({
                                "user_time": user_datetime.time(),
                                "utc_time": utc_time
                            })

                        # 2. 按用户时区时间进行排序
                        launch_times_user_with_utc.sort(key=lambda x: x["user_time"])

                        # 3. 提取排序后的用户时区时间列表
                        launch_times_user = [item["user_time"] for item in launch_times_user_with_utc]

                        # 遍历launch_times_user，找到第一个大于当前用户时间的时段
                        i = -1
                        for i, launch_time in enumerate(launch_times_user):
                            if now_user_time_only < launch_time:
                                break
                        else:
                            i += 1
                        i -= 1
                        # else:
                        #     # 当前时间在所有时段之后，使用最后一个时段
                        #     n = len(launch_times_user)

                        # 计算用户角度的推送序号
                        user_prediction_index = free_ai_prediction_count_per_release * i + current_prediction_index + 1

                        logger.debug(
                            f"User prediction index calculation: current_prediction_index={current_prediction_index}, count_per_release={free_ai_prediction_count_per_release}, user_index={user_prediction_index}")

                        # 更新data中的current_prediction_index
                        data["current_prediction_index"] = user_prediction_index

                    event_data = _json_dumps(data)

                    yield f"event: {event_type}\ndata: {event_data}\n\n"

                    # 更新活动时间
                    last_activity = asyncio.get_event_loop().time()

                    logger.debug(f"Free AI prediction SSE message sent: symbol={symbol}, event={event_type}")

                except asyncio.TimeoutError:
                    # 超时，检查是否需要发送心跳
                    current_time = asyncio.get_event_loop().time()
                    if current_time - last_activity >= heartbeat_interval:
                        # 发送心跳（使用SSE注释行）
                        yield ": heartbeat\n\n"
                        last_activity = current_time
                        logger.debug(f"Heartbeat sent for free prediction symbol={symbol}")

                except GeneratorExit:
                    # 客户端断开连接时会触发GeneratorExit
                    logger.info(f"Client disconnected (GeneratorExit): symbol={symbol}, user_id={user_id}")
                    break

                except Exception as e:
                    logger.error(f"Error in free AI prediction SSE event generator: {e}")
                    break

        finally:
            # 清理资源
            logger.info(f"Cleaning up free AI prediction SSE connection: symbol={symbol}, user_id={user_id}")

            # 取消Redis监听任务
            if redis_listener_task:
                redis_listener_task.cancel()
                try:
                    await redis_listener_task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.error(f"Error cancelling free prediction Redis listener: {e}")

            if pubsub:
                try:
                    await pubsub.unsubscribe()
                except Exception as e:
                    logger.error(f"Error unsubscribing free prediction pubsub: {e}")
                try:
                    await pubsub.aclose()
                except AttributeError:
                    await pubsub.close()
                except Exception as e:
                    logger.error(f"Error closing free prediction pubsub: {e}")

            try:
                await decrement_free_prediction_subscription_count(redis_conn, symbol)
            except Exception as e:
                logger.error(f"Error decrementing free prediction subscription count: {e}")
            finally:
                try:
                    await redis_conn.aclose()
                except AttributeError:
                    await redis_conn.close()
                except Exception as e:
                    logger.error(f"Error closing free prediction Redis connection: {e}")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
