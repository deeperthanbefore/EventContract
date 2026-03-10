"""
持仓结算相关的 Celery 任务

包含：
1. settle_position_task - 延迟结算任务（在创建持仓时调度）
2. scan_pending_settlements_task - 定时扫描任务（每1分钟执行，兜底机制）
"""

import sys
sys.path.insert(0, '/app')

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any

from celery import Task
from sqlalchemy import select

from celery_app import celery_app
from database import AsyncSessionLocal
from models.position import Position
from services.settlement_service import settlement_service
from services.market_subscription_service import (
    get_market_redis_client,
    handle_subscribe,
    handle_unsubscribe
)

logger = logging.getLogger(__name__)


class DatabaseTask(Task):
    """
    自定义任务基类，用于管理数据库连接
    
    每个任务执行时自动创建和关闭数据库会话
    """
    
    def run_async(self, coro):
        """
        在同步任务中运行异步协程
        
        Args:
            coro: 异步协程对象
            
        Returns:
            协程的返回值
            
        Note:
            在测试环境中，如果事件循环已关闭，会创建新的事件循环
        """
        try:
            loop = asyncio.get_event_loop()
            # 检查事件循环是否已关闭
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
        except RuntimeError:
            # 如果没有事件循环，创建新的
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        if loop.is_running():
            # 如果事件循环已在运行，创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        try:
            return loop.run_until_complete(coro)
        finally:
            # 不关闭事件循环，因为可能被其他任务使用
            pass


@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.settlement_tasks.subscribe_market_data_task",
    max_retries=3,
    default_retry_delay=5,
)
def subscribe_market_data_task(self, symbol: str) -> Dict[str, Any]:
    """
    订阅市场数据任务
    
    在结算前 10 秒执行，向价格引擎发送订阅请求，确保结算时有实时价格数据
    
    Args:
        :param symbol: 交易对符号
        :param self:
    """
    try:
        logger.info(
            f"[SUBSCRIBE_TASK_START] Starting market data subscription task",
            extra={"symbol": symbol, "task_id": self.request.id}
        )
        
        async def _subscribe():
            try:
                client = await get_market_redis_client()
                if not client:
                    raise Exception("Failed to get Redis client")
                    
                async with client:
                    count = await handle_subscribe(client, symbol)
                    logger.info(
                        f"[SUBSCRIBE_TASK_COMPLETED] Market data subscribed",
                        extra={"symbol": symbol, "count": count}
                    )
            except Exception as e:
                logger.error(f"[SUBSCRIBE_TASK_ERROR] Failed to subscribe: {e}")
                raise
        
        return self.run_async(_subscribe())
        
    except Exception as exc:
        logger.error(f"[SUBSCRIBE_TASK_FAILED] Subscription task failed: {exc}")
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        raise


@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.settlement_tasks.unsubscribe_market_data_task",
    max_retries=3,
    default_retry_delay=5,
)
def unsubscribe_market_data_task(self, symbol: str) -> Dict[str, Any]:
    """
    取消订阅市场数据任务
    
    在结算完成后执行，向价格引擎发送取消订阅请求
    
    Args:
        :param symbol: 交易对符号
        :param self:
    """
    try:
        logger.info(
            f"[UNSUBSCRIBE_TASK_START] Starting market data unsubscription task",
            extra={"symbol": symbol, "task_id": self.request.id}
        )
        
        async def _unsubscribe():
            try:
                client = await get_market_redis_client()
                if not client:
                    raise Exception("Failed to get Redis client")

                async with client:
                    count = await handle_unsubscribe(client, symbol)
                    logger.info(
                        f"[UNSUBSCRIBE_TASK_COMPLETED] Market data unsubscribed",
                        extra={"symbol": symbol, "count": count}
                    )
            except Exception as e:
                logger.error(f"[UNSUBSCRIBE_TASK_ERROR] Failed to unsubscribe: {e}")
                raise
        
        return self.run_async(_unsubscribe())
        
    except Exception as exc:
        logger.error(f"[UNSUBSCRIBE_TASK_FAILED] Unsubscription task failed: {exc}")
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        raise


@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.settlement_tasks.settle_position_task",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def settle_position_task(self, position_id: int, settlement_phase: str = "FIRST") -> Dict[str, Any]:
    """
    延迟结算任务（支持两次结算机制）

    在持仓创建时调度，延迟到下一个 K 线周期开始时执行
    第一次结算使用Redis实时价格，第二次结算使用K线close价

    Args:
        position_id: 持仓 ID
        settlement_phase: 结算阶段（"FIRST"=第一次快速结算, "FINAL"=最终严格结算）

    Returns:
        dict: 结算结果，包含：
            - position_id: 持仓 ID
            - status: 结算状态（"success" 或 "failed"）
            - is_profit: 是否盈利
            - profit_loss: 盈亏金额
            - close_price: 平仓价格
            - new_balance: 结算后的新余额
            - settlement_phase: 结算阶段
            - message: 结算消息

    Raises:
        Exception: 结算失败时抛出异常并自动重试
        :param position_id:
        :param settlement_phase:
        :param self:
    """
    try:
        # 获取 delivery_info，处理可能为 None 的情况
        delivery_info = getattr(self.request, 'delivery_info', {})
        logger.info(
            f"[CELERY_SETTLEMENT_TASK_START] Starting settlement task",
            extra={
                "position_id": position_id,
                "task_id": self.request.id,
                "trigger_type": "CELERY_TASK",
                "settlement_phase": settlement_phase,
                "retries": self.request.retries,
                "max_retries": self.max_retries,
                "queue": delivery_info.get('routing_key') if delivery_info else None,
                "priority": delivery_info.get('priority') if delivery_info else None
            }
        )

        # 定义异步结算函数
        async def _settle():
            logger.info(
                f"[CELERY_SETTLEMENT_DB_SESSION_START] Creating DB session for position {position_id}, phase={settlement_phase}"
            )
            symbol = None
            async with AsyncSessionLocal() as db:
                try:
                    # 先查询 symbol 用于后续取消订阅
                    try:
                        symbol_result = await db.execute(
                            select(Position.symbol).where(Position.id == position_id)
                        )
                        symbol = symbol_result.scalar_one_or_none()
                    except Exception as e:
                        logger.error(f"[CELERY_SETTLEMENT_GET_SYMBOL_ERROR] Failed to get symbol: {e}")

                    logger.info(
                        f"[CELERY_SETTLEMENT_CALL_SERVICE] Calling settlement service for position {position_id}, phase={settlement_phase}"
                    )
                    # 调用结算服务
                    result = await settlement_service.settle_position(
                        db=db,
                        position_id=position_id,
                        trigger_type="CELERY_TASK",
                        settlement_phase=settlement_phase
                    )

                    logger.info(
                        f"[CELERY_SETTLEMENT_COMMIT_TRANSACTION] Committing transaction for position {position_id}"
                    )
                    # 提交事务
                    await db.commit()

                    logger.info(
                        f"[CELERY_SETTLEMENT_COMPLETE] Settlement completed successfully",
                        extra={
                            "position_id": position_id,
                            "settlement_phase": settlement_phase,
                            "is_profit": result.is_profit,
                            "profit_loss": str(result.profit_loss),
                            "close_price": str(result.close_price),
                            "new_balance": str(result.new_balance),
                            "task_id": self.request.id
                        }
                    )

                    return {
                        "position_id": result.position_id,
                        "status": "success",
                        "settlement_phase": settlement_phase,
                        "is_profit": result.is_profit,
                        "profit_loss": str(result.profit_loss),
                        "close_price": str(result.close_price),
                        "new_balance": str(result.new_balance),
                        "message": f"Settlement ({settlement_phase}) completed successfully"
                    }
                    
                except Exception as e:
                    # 回滚事务
                    logger.error(
                        f"[CELERY_SETTLEMENT_ROLLBACK_TRANSACTION] Rolling back transaction for position {position_id}: {e}",
                        exc_info=True
                    )
                    await db.rollback()
                    raise
                finally:
                    # 结算完成后取消订阅
                    if symbol:
                        try:
                            # 检查持仓状态是否已结算
                            # 注意：db session 在 finally 块中仍然有效，但如果之前的事务已提交或回滚，
                            # 执行新的查询会自动开始新的（隐式）事务
                            status_result = await db.execute(
                                select(Position.status).where(Position.id == position_id)
                            )
                            current_status = status_result.scalar_one_or_none()

                            if current_status == "SETTLED":
                                unsubscribe_market_data_task.delay(symbol)
                                logger.info(f"[CELERY_SETTLEMENT_UNSUBSCRIBE] Scheduled unsubscribe task for {symbol}")
                            else:
                                logger.info(
                                    f"[CELERY_SETTLEMENT_SKIP_UNSUBSCRIBE] Position {position_id} status is {current_status}, skipping unsubscribe"
                                )
                        except Exception as e:
                            logger.error(f"[CELERY_SETTLEMENT_UNSUBSCRIBE_ERROR] Failed to schedule unsubscribe: {e}")

                    logger.info(
                        f"[CELERY_SETTLEMENT_DB_SESSION_END] Closing DB session for position {position_id}"
                    )

        # 在同步任务中运行异步代码
        logger.info(
            f"[CELERY_SETTLEMENT_RUN_ASYNC] Running async settlement function for position {position_id}"
        )
        return self.run_async(_settle())
        
    except Exception as exc:
        # 获取 delivery_info，处理可能为 None 的情况
        delivery_info = getattr(self.request, 'delivery_info', {})
        logger.error(
            f"[CELERY_SETTLEMENT_TASK_ERROR] Settlement task failed",
            exc_info=True,
            extra={
                "position_id": position_id,
                "task_id": self.request.id,
                "retries": self.request.retries,
                "max_retries": self.max_retries,
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "queue": delivery_info.get('routing_key') if delivery_info else None
            }
        )
        
        # 如果还有重试次数，则重试
        if self.request.retries < self.max_retries:
            retry_count = self.request.retries + 1
            logger.warning(
                f"[CELERY_SETTLEMENT_RETRY] Retrying settlement task",
                extra={
                    "position_id": position_id,
                    "task_id": self.request.id,
                    "current_retry": self.request.retries,
                    "next_retry": retry_count,
                    "max_retries": self.max_retries,
                    "retry_delay": self.default_retry_delay,
                    "error_type": type(exc).__name__
                }
            )
            raise self.retry(exc=exc)
        else:
            logger.critical(
                f"[CELERY_SETTLEMENT_MAX_RETRIES] Max retries reached, settlement failed permanently",
                extra={
                    "position_id": position_id,
                    "task_id": self.request.id,
                    "max_retries": self.max_retries,
                    "total_attempts": self.max_retries + 1,
                    "error_type": type(exc).__name__
                }
            )
            raise


@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.settlement_tasks.scan_pending_settlements_task",
    max_retries=3,
    default_retry_delay=60,
)
def scan_pending_settlements_task(self) -> Dict[str, Any]:
    """
    定时扫描待结算持仓任务（兜底机制，始终使用close价）

    每 1 分钟执行一次，查找以下两类持仓：
    1. 状态为 ACTIVE 且结算时间早于当前时间 1 分钟以上的持仓（使用close价一步结算）
    2. 状态为 SETTLED 但 final_close_price 为空的持仓（使用close价完成最终结算）

    两类持仓都使用 K线 close 价结算，确保兜底任务的可靠性。

    Returns:
        dict: 扫描和结算结果统计，包含：
            - status: 扫描状态（"success" 或 "failed"）
            - first_phase_scanned: 扫描到的待第一阶段结算持仓数量
            - first_phase_settled: 成功完成第一阶段结算的持仓数量
            - final_phase_scanned: 扫描到的待最终结算持仓数量
            - final_phase_settled: 成功完成最终结算的持仓数量
            - failed: 结算失败的持仓数量
            - failed_positions: 失败的持仓 ID 列表
            - message: 扫描消息
    """
    try:
        # 获取 delivery_info，处理可能为 None 的情况
        delivery_info = getattr(self.request, 'delivery_info', {})
        logger.info(
            "[SCAN_TASK_START] Starting pending settlements scan (two-phase)",
            extra={
                "task_id": self.request.id,
                "trigger_type": "SCAN_TASK",
                "retries": self.request.retries,
                "max_retries": self.max_retries,
                "queue": delivery_info.get('routing_key') if delivery_info else None
            }
        )

        # 定义异步扫描函数
        async def _scan():
            logger.info(
                "[SCAN_DB_SESSION_START] Creating DB session for scan task"
            )
            async with AsyncSessionLocal() as db:
                try:
                    # ==================== 第一阶段：扫描待最终结算的持仓（使用close价） ====================
                    logger.info("[SCAN_FIRST_PHASE_START] Scanning for positions needing final settlement (using close price)")
                    cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=1)

                    stmt_first = select(Position).where(
                        Position.status == "ACTIVE",
                        Position.settlement_time <= cutoff_time
                    ).order_by(Position.settlement_time.asc())

                    result_first = await db.execute(stmt_first)
                    first_phase_positions = list(result_first.scalars().all())
                    first_phase_scanned = len(first_phase_positions)

                    logger.info(
                        f"[SCAN_FIRST_PHASE_FOUND] Found {first_phase_scanned} positions for final settlement (using close price)",
                        extra={
                            "first_phase_scanned": first_phase_scanned,
                            "cutoff_time": cutoff_time.isoformat()
                        }
                    )

                    # ==================== 第二阶段：扫描待最终结算的持仓 ====================
                    logger.info("[SCAN_FINAL_PHASE_START] Scanning for final settlement phase")

                    # 查找已进行第一次结算但未进行最终结算的持仓
                    # 条件：status=SETTLED 且 first_close_price IS NOT NULL 且 final_close_price IS NULL
                    # 且第一次结算时间超过30秒（给正常调度的最终结算任务留出时间）
                    final_cutoff_time = datetime.now(timezone.utc) - timedelta(seconds=30)

                    stmt_final = select(Position).where(
                        Position.status == "SETTLED",
                        Position.first_close_price.is_not(None),
                        Position.final_close_price.is_(None),
                        Position.first_settled_at <= final_cutoff_time
                    ).order_by(Position.first_settled_at.asc())

                    result_final = await db.execute(stmt_final)
                    final_phase_positions = list(result_final.scalars().all())
                    final_phase_scanned = len(final_phase_positions)

                    logger.info(
                        f"[SCAN_FINAL_PHASE_FOUND] Found {final_phase_scanned} positions for final settlement",
                        extra={
                            "final_phase_scanned": final_phase_scanned,
                            "final_cutoff_time": final_cutoff_time.isoformat()
                        }
                    )

                    # ==================== 批量结算处理 ====================
                    first_phase_settled = 0
                    final_phase_settled = 0
                    failed_count = 0
                    failed_positions = []
                    settlement_results = []

                    # 获取Redis连接用于取消订阅
                    redis_client = await get_market_redis_client()
                    if not redis_client:
                        logger.error("[SCAN_REDIS_ERROR] Failed to get Redis client for unsubscription")

                    try:
                        # 处理第一阶段最终结算
                        if first_phase_positions:
                            logger.info("[SCAN_FIRST_PHASE_LOOP_START] Starting final settlement process (using close price)")
                            for i, position in enumerate(first_phase_positions, 1):
                                current_pos_id = position.id
                                current_symbol = position.symbol

                                logger.info(
                                    f"[SCAN_FIRST_SETTLEMENT_START] Final settling position {current_pos_id} ({i}/{first_phase_scanned})",
                                    extra={
                                        "position_id": current_pos_id,
                                        "settlement_time": position.settlement_time.isoformat(),
                                        "direction": position.direction,
                                        "symbol": current_symbol
                                    }
                                )

                                try:
                                    # 调用结算服务 - 使用FINAL阶段直接用close价一步结算
                                    result = await settlement_service.settle_position(
                                        db=db,
                                        position_id=current_pos_id,
                                        trigger_type="SCAN_TASK",
                                        settlement_phase="FINAL"
                                    )

                                    await db.commit()
                                    first_phase_settled += 1
                                    settlement_results.append({
                                        "position_id": current_pos_id,
                                        "phase": "FINAL",
                                        "status": "success",
                                        "is_profit": result.is_profit,
                                        "close_price": str(result.close_price)
                                    })

                                    logger.info(
                                        f"[SCAN_FIRST_SETTLEMENT_SUCCESS] Position {current_pos_id} final settlement completed (using close price)",
                                        extra={
                                            "position_id": current_pos_id,
                                            "is_profit": result.is_profit,
                                            "close_price": str(result.close_price)
                                        }
                                    )

                                except Exception as e:
                                    await db.rollback()
                                    failed_count += 1
                                    failed_positions.append(current_pos_id)
                                    settlement_results.append({
                                        "position_id": current_pos_id,
                                        "phase": "FINAL",
                                        "status": "failed",
                                        "error": str(e)
                                    })
                                    logger.error(
                                        f"[SCAN_FIRST_SETTLEMENT_FAILED] Position {current_pos_id} final settlement failed: {e}",
                                        extra={"position_id": current_pos_id, "error_type": type(e).__name__}
                                    )

                        # 处理最终结算
                        if final_phase_positions:
                            logger.info("[SCAN_FINAL_PHASE_LOOP_START] Starting final settlement process")
                            for i, position in enumerate(final_phase_positions, 1):
                                current_pos_id = position.id
                                current_symbol = position.symbol

                                logger.info(
                                    f"[SCAN_FINAL_SETTLEMENT_START] Settling position {current_pos_id} ({i}/{final_phase_scanned})",
                                    extra={
                                        "position_id": current_pos_id,
                                        "first_close_price": str(position.first_close_price),
                                        "symbol": current_symbol
                                    }
                                )

                                try:
                                    # 调用结算服务 - 最终结算
                                    result = await settlement_service.settle_position(
                                        db=db,
                                        position_id=current_pos_id,
                                        trigger_type="SCAN_TASK",
                                        settlement_phase="FINAL"
                                    )

                                    await db.commit()
                                    final_phase_settled += 1
                                    settlement_results.append({
                                        "position_id": current_pos_id,
                                        "phase": "FINAL",
                                        "status": "success",
                                        "is_profit": result.is_profit,
                                        "close_price": str(result.close_price)
                                    })

                                    logger.info(
                                        f"[SCAN_FINAL_SETTLEMENT_SUCCESS] Position {current_pos_id} final settlement completed",
                                        extra={
                                            "position_id": current_pos_id,
                                            "is_profit": result.is_profit,
                                            "close_price": str(result.close_price)
                                        }
                                    )

                                    # 结算成功后取消订阅
                                    if redis_client:
                                        try:
                                            await handle_unsubscribe(redis_client, current_symbol)
                                            logger.info(f"[SCAN_UNSUBSCRIBED] Unsubscribed from {current_symbol} for position {current_pos_id}")
                                        except Exception as e:
                                            logger.error(f"[SCAN_UNSUBSCRIBE_ERROR] Failed to unsubscribe from {current_symbol}: {e}")

                                except Exception as e:
                                    await db.rollback()
                                    failed_count += 1
                                    failed_positions.append(current_pos_id)
                                    settlement_results.append({
                                        "position_id": current_pos_id,
                                        "phase": "FINAL",
                                        "status": "failed",
                                        "error": str(e)
                                    })
                                    logger.error(
                                        f"[SCAN_FINAL_SETTLEMENT_FAILED] Position {current_pos_id} final settlement failed: {e}",
                                        extra={"position_id": current_pos_id, "error_type": type(e).__name__}
                                    )

                    finally:
                        if redis_client:
                            await redis_client.close()

                    logger.info(
                        "[SCAN_SETTLEMENT_LOOP_END] Batch settlement process completed",
                        extra={
                            "first_phase_scanned": first_phase_scanned,
                            "first_phase_settled": first_phase_settled,
                            "final_phase_scanned": final_phase_scanned,
                            "final_phase_settled": final_phase_settled,
                            "total_failed": failed_count,
                            "failed_positions": failed_positions
                        }
                    )

                    logger.info(
                        f"[SCAN_TASK_COMPLETE] Pending settlements scan completed",
                        extra={
                            "first_phase_scanned": first_phase_scanned,
                            "first_phase_settled": first_phase_settled,
                            "final_phase_scanned": final_phase_scanned,
                            "final_phase_settled": final_phase_settled,
                            "failed": failed_count,
                            "failed_positions": failed_positions,
                            "settlement_results": settlement_results
                        }
                    )

                    return {
                        "status": "success",
                        "first_phase_scanned": first_phase_scanned,
                        "first_phase_settled": first_phase_settled,
                        "final_phase_scanned": final_phase_scanned,
                        "final_phase_settled": final_phase_settled,
                        "failed": failed_count,
                        "failed_positions": failed_positions,
                        "message": f"Scan completed: first={first_phase_settled}/{first_phase_scanned}, final={final_phase_settled}/{final_phase_scanned}"
                    }

                except Exception as e:
                    logger.error(
                        f"[SCAN_TASK_INTERNAL_ERROR] Scan task internal error",
                        exc_info=True
                    )
                    raise
                finally:
                    logger.info("[SCAN_DB_SESSION_END] Closing DB session for scan task")
        
        # 在同步任务中运行异步代码
        logger.info("[SCAN_RUN_ASYNC] Running async scan function")
        return self.run_async(_scan())
        
    except Exception as exc:
        # 获取 delivery_info，处理可能为 None 的情况
        delivery_info = getattr(self.request, 'delivery_info', {})
        logger.error(
            f"[SCAN_TASK_ERROR] Pending settlements scan task failed",
            exc_info=True,
            extra={
                "task_id": self.request.id,
                "retries": self.request.retries,
                "max_retries": self.max_retries,
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "queue": delivery_info.get('routing_key') if delivery_info else None
            }
        )
        
        # 如果还有重试次数，则重试
        if self.request.retries < self.max_retries:
            retry_count = self.request.retries + 1
            logger.warning(
                f"[SCAN_TASK_RETRY] Retrying scan task",
                extra={
                    "task_id": self.request.id,
                    "current_retry": self.request.retries,
                    "next_retry": retry_count,
                    "max_retries": self.max_retries,
                    "retry_delay": self.default_retry_delay,
                    "error_type": type(exc).__name__
                }
            )
            raise self.retry(exc=exc)
        else:
            logger.critical(
                f"[SCAN_TASK_MAX_RETRIES] Max retries reached, scan task failed permanently",
                extra={
                    "task_id": self.request.id,
                    "max_retries": self.max_retries,
                    "total_attempts": self.max_retries + 1
                }
            )
            raise


@celery_app.task(
    name="tasks.settlement_tasks.schedule_settlement_task",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def schedule_settlement_task(position_id: int, settlement_time_str: str, symbol: str) -> Dict[str, Any]:
    """
    后台调度延迟结算任务（支持两次结算机制）

    作为 Celery 任务在后台执行，避免阻塞 API 请求。
    调度两次结算任务：
    1. 第一次结算（FIRST）：在结算时间点执行，使用Redis实时价格
    2. 第二次结算（FINAL）：在结算时间点后30秒执行，使用K线close价

    Args:
        position_id: 持仓 ID
        settlement_time_str: 结算时间（UTC，ISO格式字符串）
        symbol: 交易对符号

    Returns:
        dict: 包含两次结算任务ID
            - first_task_id: 第一次结算任务ID
            - final_task_id: 最终结算任务ID
    """
    # 解析结算时间
    settlement_time = datetime.fromisoformat(settlement_time_str)

    logger.info(
        f"[SCHEDULE_SETTLEMENT_START] Starting settlement scheduling (two-phase)",
        extra={
            "position_id": position_id,
            "settlement_time": settlement_time_str,
            "symbol": symbol
        }
    )

    # 计算延迟时间（秒）
    now = datetime.now(timezone.utc)
    delay_seconds = (settlement_time - now).total_seconds()

    # 确保延迟时间为正数
    if delay_seconds < 0:
        delay_seconds = 0

    # 1. 调度订阅任务（提前 10 秒）
    # 如果延迟时间小于 10 秒，则立即订阅
    subscribe_delay = max(0, delay_seconds - 10)

    logger.info(
        f"[SCHEDULE_SUBSCRIBE_TASK] Scheduling market data subscription",
        extra={
            "position_id": position_id,
            "symbol": symbol,
            "subscribe_delay": subscribe_delay
        }
    )

    subscribe_market_data_task.apply_async(
        args=[symbol],
        countdown=subscribe_delay,
        priority=9  # 比结算任务优先级更高
    )

    logger.info(
        f"[SCHEDULE_DELAY_CALC] Calculated delay: position={position_id}, "
        f"now={now.isoformat()}, settlement_time={settlement_time_str}, "
        f"delay_seconds={delay_seconds}"
    )

    # 2. 调度第一次结算任务（FIRST）
    logger.info(
        f"[SCHEDULE_FIRST_PHASE] Scheduling first settlement phase",
        extra={
            "position_id": position_id,
            "delay_seconds": delay_seconds,
            "priority": 8
        }
    )

    first_result = settle_position_task.apply_async(
        args=[position_id, "FIRST"],
        countdown=delay_seconds,
        priority=8,  # 高优先级
    )

    # 3. 调度第二次结算任务（FINAL）- 延迟10秒
    final_delay = delay_seconds + 10

    logger.info(
        f"[SCHEDULE_FINAL_PHASE] Scheduling final settlement phase",
        extra={
            "position_id": position_id,
            "final_delay": final_delay,
            "priority": 7
        }
    )

    final_result = settle_position_task.apply_async(
        args=[position_id, "FINAL"],
        countdown=final_delay,
        priority=7,  # 稍低优先级
    )

    logger.info(
        f"[SCHEDULE_SUCCESS] Settlement tasks scheduled successfully",
        extra={
            "position_id": position_id,
            "first_task_id": first_result.id,
            "final_task_id": final_result.id,
            "settlement_time": settlement_time_str,
            "first_delay": delay_seconds,
            "final_delay": final_delay,
            "first_eta": (now + timedelta(seconds=delay_seconds)).isoformat(),
            "final_eta": (now + timedelta(seconds=final_delay)).isoformat()
        }
    )

    return {
        "first_task_id": first_result.id,
        "final_task_id": final_result.id
    }
