"""
市场价格相关的 API 端点

提供市场价格 SSE 流和 K 线数据查询接口

需求：10.3-10.11, 11.1-11.4, 25.1-25.7
"""
import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List, Any, Union, Dict
from enum import Enum

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import redis.asyncio as redis
import msgspec

from api.deps import get_current_user, get_current_user_claims, get_db
from models.user import User
from services.base_data_source import DataSourceAPIError, PriceDataUnavailableError
from services.kline_mixing_service import kline_mixing_service
from sqlalchemy.ext.asyncio import AsyncSession
from services.price_service import PriceService
from services.market_subscription_service import (
    get_market_redis_client,
    increment_subscription_count,
    decrement_subscription_count,
    publish_subscription_request,
    publish_subscription_cancel,
    MARKET_UPDATE_CHANNEL
)

# 配置日志
logger = logging.getLogger(__name__)
logger.info("Market API JSON backend selected: msgspec")


def _json_loads(payload: str | bytes) -> Any:
    return msgspec.json.decode(payload)


def _json_dumps(payload: Any) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


_JSON_DECODE_ERROR = msgspec.DecodeError

router = APIRouter(prefix="/market", tags=["市场"])


async def get_redis_client() -> Optional[redis.Redis]:
    """
    获取 Redis 客户端用于市场 SSE
    
    Delegates to market_subscription_service
    """
    return await get_market_redis_client()


def validate_symbol(symbol: str) -> bool:
    """
    验证市场符号格式
    
    Args:
        symbol: 市场符号
    
    Returns:
        bool: 是否有效
    """
    if not symbol:
        return False
    return True


@router.get(
    "/stream/{symbol:path}",
    summary="市场价格 SSE 流",
    description="建立 SSE 连接，接收指定交易对的实时价格更新。支持通过逗号分隔的方式请求多个交易对，如 /stream/BTC/TAKER,ETH/TAKER"
)
async def market_price_stream(
        symbol: str,
        request: Request,
        current_user: Dict[str, Any] = Depends(get_current_user_claims)
):
    """
    市场价格 SSE 流端点
    
    建立 Server-Sent Events (SSE) 连接，用于实时推送市场价格更新。
    支持通过逗号分隔的方式请求多个交易对，如 /stream/BTC/TAKER,ETH/TAKER。
    
    SSE 消息格式：
    ```
    event: price_update
    data: {"symbol": "BTC/TAKER", "price": "94500.00", "timestamp": "2025-11-24T10:00:00Z"}
    
    event: connected
    data: {"symbol": "BTC/TAKER", "timestamp": "2025-11-24T10:00:00Z"}
    ```
    
    Args:
        symbol: 平台市场符号（如 BTC/TAKER、BTCUSDT、XAUUSD），支持逗号分隔的多个符号
        request: FastAPI 请求对象（用于检测客户端断开）
        current_user: 当前认证用户信息（来自 Authorization Header）
    
    Returns:
        StreamingResponse: SSE 流式响应
    
    Raises:
        HTTPException:
            - 400: 无效的交易对符号
            - 401: 未授权访问
            - 503: Redis 服务不可用
    
    需求：10.3-10.11, 25.1-25.7
    """
    # 将 symbol 参数处理为多个 symbol 列表
    symbols = [s.strip() for s in symbol.split(',') if s.strip()]

    # 验证符号列表非空
    if not symbols:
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

    user_id = current_user["id"]
    logger.info(f"Market SSE connection request: symbols={symbols}, user_id={user_id}")

    # 验证所有符号格式
    for s in symbols:
        if not validate_symbol(s):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": "INVALID_SYMBOL",
                        "message": "Invalid trading pair symbol",
                        "details": {"symbol": s}
                    }
                }
            )

    # 获取 Redis 客户端
    redis_conn = await get_redis_client()
    if not redis_conn:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Market data service is temporarily unavailable",
                    "details": None
                }
            }
        )

    # 为每个 symbol 增加订阅计数，并记录初始计数
    initial_counts = {}
    try:
        for s in symbols:
            count = await increment_subscription_count(redis_conn, s)
            initial_counts[s] = count

            # 如果是第一个订阅者，发布订阅请求
            if count == 1:
                await publish_subscription_request(redis_conn, s)
    except Exception as e:
        logger.error(f"Failed to initialize market SSE subscriptions: symbols={symbols}, error={e}")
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
                    "message": "Market data service is temporarily unavailable",
                    "details": None
                }
            }
        )

    async def event_generator():
        """
        SSE 事件生成器
        
        持续从队列中读取消息并格式化为 SSE 格式，
        同时监听 Redis 频道接收价格更新
        """
        pubsubs = []
        redis_listener_tasks = []
        last_prices_sent = {s: None for s in symbols}  # 用于存储每个 symbol 上次发送的价格
        open_prices = {s: None for s in symbols}  # 用于存储每个 symbol 的当日开盘价
        last_day = datetime.now(timezone.utc).date()

        # 获取 PriceService 实例
        price_service = await PriceService.create_instance()

        # 初始获取所有 symbol 的当日开盘价
        for s in symbols:
            open_prices[s] = await price_service.get_daily_open_price(s)
            logger.debug(f"Initial daily open price for {s}: {open_prices[s]}")

        # 创建 SSE 消息队列
        queue = asyncio.Queue()

        # 启动 Redis 消息监听任务
        async def redis_listener(ps):
            """监听 Redis 频道并将消息放入队列"""
            try:
                async for message in ps.listen():
                    if message["type"] == "message":
                        try:
                            data = _json_loads(message["data"])
                            await queue.put({
                                "event": "price_update",
                                "data": data
                            })
                        except _JSON_DECODE_ERROR as e:
                            logger.warning(f"Invalid JSON from Redis, backend=msgspec: {e}")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"Redis listener error: {e}")

        try:
            # 发送连接成功消息
            for s in symbols:
                connected_msg = _json_dumps({
                    "symbol": s,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
                yield f"event: connected\ndata: {connected_msg}\n\n"

            # 创建 Redis Pub/Sub 订阅并启动监听任务
            for s in symbols:
                pubsub = redis_conn.pubsub()
                channel = MARKET_UPDATE_CHANNEL.format(symbol=s)
                await pubsub.subscribe(channel)
                pubsubs.append(pubsub)
                logger.info(f"Subscribed to Redis channel: {channel}")

                redis_listener_task = asyncio.create_task(redis_listener(pubsub))
                redis_listener_tasks.append(redis_listener_task)

            # 心跳配置
            last_activity = asyncio.get_event_loop().time()
            heartbeat_interval = 30  # 30 秒心跳间隔

            while True:
                # 检查客户端是否断开连接
                if await request.is_disconnected():
                    logger.info(f"Client disconnected (detected): symbols={symbols}, user_id={user_id}")
                    break

                try:
                    # 检查是否跨天，如果跨天则刷新开盘价
                    current_day = datetime.now(timezone.utc).date()
                    if current_day != last_day:
                        logger.info(f"Day rollover detected ({last_day} -> {current_day}), refreshing open prices")
                        for s in symbols:
                            open_prices[s] = await price_service.get_daily_open_price(s, force_update=True)
                        last_day = current_day

                    # 等待消息，超时时间为 1 秒
                    message = await asyncio.wait_for(queue.get(), timeout=1.0)

                    # 格式化 SSE 消息
                    event_type = message.get("event", "message")
                    data = message.get("data", {})

                    # 获取当前 symbol 和价格用于比较
                    current_symbol = data.get("symbol")
                    current_price = data.get("price")

                    # 如果是价格更新事件，且价格与上次相同，则跳过推送
                    if event_type == "price_update" and current_price is not None and current_symbol:
                        if last_prices_sent.get(current_symbol) is not None and str(
                                last_prices_sent[current_symbol]) == str(current_price):
                            # 价格没有变化，跳过推送
                            logger.debug(f"Price unchanged ({current_price}), skipping push for {current_symbol}")
                            continue
                        else:
                            # 更新最后发送的价格
                            last_prices_sent[current_symbol] = current_price

                        # 计算当日涨幅比例
                        open_p = open_prices.get(current_symbol)
                        if open_p and current_price:
                            try:
                                curr_p = Decimal(str(current_price))
                                # 计算涨幅比例: (当前价 - 开盘价) / 开盘价
                                daily_change = (curr_p - open_p) / open_p
                                # 保留 4 位小数并转为字符串
                                data["daily_change"] = str(daily_change.quantize(Decimal("0.0001")))
                            except Exception as e:
                                logger.error(f"Failed to calculate daily change for {current_symbol}: {e}")

                    if "real_price" in data:
                        data.pop("real_price")
                    if "is_mixed" in data:
                        data.pop("is_mixed")
                    event_data = _json_dumps(data)

                    yield f"event: {event_type}\ndata: {event_data}\n\n"

                    # 更新活动时间
                    last_activity = asyncio.get_event_loop().time()

                    logger.debug(
                        f"Market SSE message sent: symbol={current_symbol}, event={event_type}, price={current_price}")

                except asyncio.TimeoutError:
                    # 超时，检查是否需要发送心跳
                    current_time = asyncio.get_event_loop().time()
                    if current_time - last_activity >= heartbeat_interval:
                        # 发送心跳（使用 SSE 注释行）
                        yield ": heartbeat\n\n"
                        last_activity = current_time
                        logger.debug(f"Heartbeat sent for symbols={symbols}")

                except GeneratorExit:
                    # 客户端断开连接时会触发 GeneratorExit
                    logger.info(f"Client disconnected (GeneratorExit): symbols={symbols}, user_id={user_id}")
                    break

                except Exception as e:
                    logger.error(f"Error in market SSE event generator: {e}")
                    break

        finally:
            # 清理资源
            logger.info(f"Cleaning up market SSE connection: symbols={symbols}, user_id={user_id}")

            # 取消 Redis 监听任务
            for task in redis_listener_tasks:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.error(f"Error cancelling Redis listener task: {e}")
            try:
                tasks = []
                # 关闭 Redis Pub/Sub 连接
                for pubsub in pubsubs:
                    tasks.append(asyncio.create_task(pubsub.unsubscribe()))
                    tasks.append(asyncio.create_task(pubsub.aclose()))

                # 减少订阅计数（在后台任务中执行，避免阻塞）
                async def cleanup_subscription_counts(symbols_list):
                    """后台清理订阅计数"""
                    try:
                        new_redis = redis_conn
                        if new_redis:
                            try:
                                for s in symbols_list:
                                    count = await decrement_subscription_count(new_redis, s)
                                    logger.info(f"Decremented subscription count for {s}: {count}")

                                    # 如果是最后一个订阅者，发布取消订阅请求
                                    if count == 0:
                                        await publish_subscription_cancel(new_redis, s)
                            except Exception as e2:
                                logger.error(f"Error decrementing subscription count: {e2}")
                        else:
                            logger.error(f"Failed to create Redis connection for cleanup: {symbols_list}")
                    except Exception as e:
                        logger.error(f"Error in subscription count cleanup: {e}")

                # 创建后台任务执行清理
                tasks.append(asyncio.create_task(cleanup_subscription_counts(symbols)))
                await asyncio.gather(*tasks)
            finally:
                try:
                    await redis_conn.aclose()
                except AttributeError:
                    await redis_conn.close()

    # 返回 SSE 流式响应
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
            "Content-Type": "text/event-stream; charset=utf-8",
            "Transfer-Encoding": "chunked",
            "Access-Control-Allow-Origin": "*",
        }
    )


# K 线时间间隔枚举
class KlineInterval(str, Enum):
    """
    K 线时间间隔枚举
    
    支持的时间间隔：1m、5m、15m、1h、4h、1d
    """
    ONE_MINUTE = "1m"
    FIVE_MINUTES = "5m"
    FIFTEEN_MINUTES = "15m"
    ONE_HOUR = "1h"
    FOUR_HOURS = "4h"
    ONE_DAY = "1d"


# K 线数据响应模型
class KlineData(BaseModel):
    """
    单根 K 线数据模型
    """
    open_time: int = Field(..., description="开盘时间（毫秒时间戳）")
    open: str = Field(..., description="开盘价")
    high: str = Field(..., description="最高价")
    low: str = Field(..., description="最低价")
    close: str = Field(..., description="收盘价")
    volume: str = Field(..., description="成交量")
    close_time: int = Field(..., description="收盘时间（毫秒时间戳）")
    quote_volume: str = Field(..., description="成交额")
    trades: int = Field(..., description="成交笔数")
    taker_buy_volume: str = Field(..., description="主动买入成交量")
    taker_buy_quote_volume: str = Field(..., description="主动买入成交额")


class KlineResponse(BaseModel):
    """
    K 线数据响应模型
    """
    success: bool = Field(default=True, description="是否成功")
    data: List[KlineData] = Field(..., description="K 线数据列表")
    symbol: str = Field(..., description="交易对符号（平台格式）")
    interval: str = Field(..., description="时间间隔")
    count: int = Field(..., description="返回的 K 线数量")


@router.get(
    "/klines/{symbol:path}",
    response_model=KlineResponse,
    summary="获取 K 线数据",
    description="获取指定交易对的 K 线数据，支持多种周期"
)
async def get_klines(
        symbol: str,
        interval: KlineInterval = Query(
            default=KlineInterval.ONE_MINUTE,
            description="K 线时间间隔（1m/5m/15m/1h/4h/1d）"
        ),
        limit: int = Query(
            default=500,
            ge=1,
            le=1000,
            description="返回的 K 线数量（1-1000）"
        ),
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db)
):
    """
    获取 K 线数据端点
    
    获取指定交易对的历史 K 线数据。
    - 1m 周期：将币安原始 K 线与 price_snapshots 表中的价格记录进行融合
    - 其他周期：直接返回币安原始 K 线数据
    
    Args:
        symbol: 市场符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）
        interval: K 线时间间隔（1m/5m/15m/1h/4h/1d）
        limit: 返回的 K 线数量（默认 500，最大 1000）
        current_user: 当前认证用户
        db: 数据库会话
    
    Returns:
        KlineResponse: K 线数据响应
    
    Raises:
        HTTPException:
            - 400: 无效的交易对符号
            - 401: 未授权访问
            - 503: 数据源 API 服务不可用
    
    Note:
        - 1m 周期经过混合服务处理，其他周期返回币安原始数据
        - K 线混合服务异常时降级返回币安原始数据
        - K 线数据按时间升序排列
    """
    logger.info(
        f"Klines request: symbol={symbol}, interval={interval.value}, "
        f"limit={limit}, user_id={current_user.id}"
    )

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

    try:
        # 1m 周期使用混合服务
        if interval == KlineInterval.ONE_MINUTE:
            # 调用 K 线混合服务获取融合数据
            klines = await kline_mixing_service.get_mixed_klines(
                session=db,
                symbol=symbol,
                limit=limit
            )
        else:
            # 非 1m 周期直接从数据源获取原始数据
            klines = await (await PriceService.create_instance()).get_klines(
                symbol=symbol,
                interval=interval.value,
                limit=limit
            )

        # 转换为响应模型
        kline_data = [
            KlineData(
                open_time=kline["open_time"],
                open=kline["open"],
                high=kline["high"],
                low=kline["low"],
                close=kline["close"],
                volume=kline["volume"],
                close_time=kline["close_time"],
                quote_volume=kline["quote_volume"],
                trades=kline["trades"],
                taker_buy_volume=kline["taker_buy_volume"],
                taker_buy_quote_volume=kline["taker_buy_quote_volume"]
            )
            for kline in klines
        ]

        logger.info(
            f"Klines response: symbol={symbol}, interval={interval.value}, count={len(kline_data)}"
        )

        return KlineResponse(
            success=True,
            data=kline_data,
            symbol=symbol,
            interval=interval.value,
            count=len(kline_data)
        )

    except DataSourceAPIError as e:
        # 数据源 API 调用失败，返回 503 错误 (Requirement 7.1)
        logger.error(f"Binance API error for {symbol}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "DataSourceAPIError",
                    "message": "Data source API service is temporarily unavailable, please try again later",
                    "details": {"symbol": symbol}
                }
            }
        )
    except PriceDataUnavailableError as e:
        logger.error(f"Price data unavailable for {symbol}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "PRICE_DATA_UNAVAILABLE",
                    "message": "Kline data is temporarily unavailable, please try again later",
                    "details": {"symbol": symbol}
                }
            }
        )
    except Exception as e:
        logger.error(f"Kline service error for {symbol}, falling back to Source: {e}")
        try:
            klines = await (await PriceService.create_instance()).get_klines(
                symbol=symbol,
                interval=interval.value,
                limit=limit
            )

            kline_data = [
                KlineData(
                    open_time=kline["open_time"],
                    open=kline["open"],
                    high=kline["high"],
                    low=kline["low"],
                    close=kline["close"],
                    volume=kline["volume"],
                    close_time=kline["close_time"],
                    quote_volume=kline["quote_volume"],
                    trades=kline["trades"],
                    taker_buy_volume=kline["taker_buy_volume"],
                    taker_buy_quote_volume=kline["taker_buy_quote_volume"]
                )
                for kline in klines
            ]

            logger.info(
                f"Klines fallback response: symbol={symbol}, count={len(kline_data)}"
            )

            return KlineResponse(
                success=True,
                data=kline_data,
                symbol=symbol,
                interval=interval.value,
                count=len(kline_data)
            )
        except Exception as fallback_error:
            logger.error(f"Fallback also failed for {symbol}: {fallback_error}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "success": False,
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "Internal server error",
                        "details": None
                    }
                }
            )


# 价格历史响应模型
class PriceHistoryItem(BaseModel):
    """单条价格历史记录"""
    symbol: str = Field(..., description="交易对符号")
    price: str = Field(..., description="价格")
    timestamp: str = Field(..., description="时间戳（ISO格式）")


class PriceHistoryResponse(BaseModel):
    """价格历史响应"""
    success: bool = Field(default=True, description="是否成功")
    data: List[PriceHistoryItem] = Field(..., description="价格历史数据列表，按时间降序排列")
    symbol: str = Field(..., description="交易对符号")
    count: int = Field(..., description="返回的记录数量")


@router.get(
    "/price-history/{symbol:path}",
    response_model=PriceHistoryResponse,
    summary="获取价格历史数据",
    description="查询指定交易对的价格历史数据，支持时间范围过滤，返回最新的limit条记录"
)
async def get_price_history(
        symbol: str,
        start_time: Optional[Union[str, int]] = Query(None, description="开始时间（ISO格式或时间戳）"),
        end_time: Optional[Union[str, int]] = Query(None, description="结束时间（ISO格式或时间戳）"),
        limit: int = Query(100, ge=1, le=1000, description="返回数量限制，返回最新的limit条记录")
):
    """实现价格历史查询逻辑，返回最新的limit条记录"""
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

    # 获取Redis客户端 - 使用配置文件中的PRICE_ENGINE_REDIS_URL
    try:
        redis_conn = await get_market_redis_client()
        if redis_conn:
            logger.info(f"Connected to Redis for price history")
        else:
            raise Exception("Failed to get Redis client")
    except Exception as e:
        logger.error(f"Failed to connect to Redis for price history: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Market data service is temporarily unavailable",
                    "details": None
                }
            }
        )

    try:
        # 处理时间参数
        min_score = "-inf"
        max_score = "+inf"

        # 辅助函数：将时间参数转换为毫秒级时间戳
        def convert_to_ms_timestamp(time_param) -> int:
            """将时间参数转换为毫秒级时间戳"""
            if isinstance(time_param, int):
                # 整数类型：直接转换为毫秒级时间戳
                return int(time_param * 1000)
            elif isinstance(time_param, str):
                try:
                    # 尝试将字符串转换为整数时间戳
                    timestamp = int(time_param)
                    return int(timestamp * 1000)
                except ValueError:
                    # 字符串不是整数：尝试解析为ISO格式
                    dt = datetime.fromisoformat(time_param.replace("Z", "+00:00"))
                    return int(dt.timestamp() * 1000)
            return 0

        # 转换开始时间
        if start_time:
            min_score = convert_to_ms_timestamp(start_time)

        # 转换结束时间
        if end_time:
            max_score = convert_to_ms_timestamp(end_time)

        # 查询Redis有序集合
        key = f"price_history:{symbol}"

        # 使用ZREVRANGEBYSCORE从新到旧排序，然后取前limit条
        # 这将返回时间最大（最新）的limit条记录
        records = await redis_conn.zrevrangebyscore(
            key,
            max=max_score,
            min=min_score,
            start=0,
            num=limit
        )

        # 处理查询结果
        price_history = []
        for record in records:
            try:
                data = _json_loads(record)
                # 剔除不需要的字段
                data.pop("real_price", None)
                data.pop("is_mixed", None)
                price_history.append(PriceHistoryItem(**data))
            except (_JSON_DECODE_ERROR, TypeError) as e:
                logger.warning(f"Invalid price history record, backend=msgspec: {e}")
                continue

        logger.info(
            f"Price history requested: symbol={symbol}, start_time={start_time}, "
            f"end_time={end_time}, limit={limit}, returned={len(price_history)}"
        )

        return PriceHistoryResponse(
            success=True,
            data=price_history,
            symbol=symbol,
            count=len(price_history)
        )

    except redis.RedisError as e:
        logger.error(f"Redis error fetching price history: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": "REDIS_ERROR",
                    "message": "Failed to retrieve price history data",
                    "details": None
                }
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error fetching price history: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Internal server error",
                    "details": None
                }
            }
        )
    finally:
        if redis_conn:
            try:
                await redis_conn.aclose()
            except AttributeError:
                await redis_conn.close()
            except Exception:
                pass


# 导出路由
__all__ = ["router"]
