"""
分销处理相关的 Celery 任务

包含：
1. distribution_handle_task - 定时处理分销队列任务（每10秒执行）
"""

import sys
sys.path.insert(0, '/app')

import asyncio
import logging
from decimal import Decimal
from typing import Dict, Any

import httpx
from celery import Task
from sqlalchemy import select, update

from celery_app import celery_app
from config import settings
from database import AsyncSessionLocal
from models.data_dictionary import DataDictionary
from models.recharge_record import RechargeRecord
from models.distribution_handle_queue import DistributionHandleQueue
from models.user_investment import UserInvestment
from services.distribution_handle_service import DistributionHandleService
from services.user_service import UserService
from utils.constants import Constants
from redis_client import redis_client

distribution_handle_service = DistributionHandleService()
user_service = UserService()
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
        """
        loop = asyncio.get_event_loop()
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
    name="tasks.distribution_handle_task.distribution_handle_task",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def distribution_handle_task(self) -> Dict[str, Any]:
    """
    定时处理分销队列任务
    
    每10秒执行一次，处理分销队列中的待处理项
    
    Returns:
        dict: 处理结果，包含：
            - status: 处理状态（"success" 或 "failed"）
            - message: 处理消息
    """
    try:
        logger.info(
            "Starting distribution handle task",
            extra={
                "task_id": self.request.id,
            }
        )
        
        # 定义异步处理函数
        async def _handle_logic():
            async with AsyncSessionLocal() as db:
                try:
                    # 调用分销处理服务
                    await distribution_handle_service.handle(db)
                    
                    logger.info(
                        "Distribution handle task completed successfully"
                    )
                    
                    return {
                        "status": "success",
                        "message": "Distribution handle completed successfully"
                    }
                    
                except Exception as e:
                    # 回滚事务
                    await db.rollback()
                    logger.error(
                        f"Distribution handle task failed: {e}",
                        exc_info=True
                    )
                    raise
        
        async def _handle():
            if not redis_client.is_connected:
                await redis_client.connect()
            
            lock_key = "lock:distribution_handle_task"
            if not await redis_client.acquire_lock(lock_key, ttl_seconds=1200):
                logger.info(
                    "[DISTRIBUTION_HANDLE_SKIPPED] Task locked (another instance is running)",
                    extra={"task_id": getattr(self.request, "id", None)}
                )
                return {
                    "status": "skipped",
                    "message": "Task locked"
                }
            
            try:
                return await _handle_logic()
            finally:
                await redis_client.release_lock(lock_key)
        
        # 在同步任务中运行异步代码
        return self.run_async(_handle())
        
    except Exception as exc:
        logger.error(
            f"Distribution handle task failed: {exc}",
            exc_info=True,
            extra={
                "task_id": self.request.id,
                "retries": self.request.retries,
                "max_retries": self.max_retries,
            }
        )
        
        # 如果还有重试次数，则重试
        if self.request.retries < self.max_retries:
            retry_count = self.request.retries + 1
            logger.info(
                f"Retrying distribution handle task (attempt {retry_count}/{self.max_retries})"
            )
            raise self.retry(exc=exc)
        else:
            logger.error(
                "Max retries reached for distribution handle task, giving up",
                extra={"task_id": self.request.id}
            )
            raise


@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.distribution_handle_task.block_interval_scan_task",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def block_interval_scan_task(self) -> Dict[str, Any]:
    try:
        async def _scan_logic():
            logger.info("[BLOCK_SCAN_START] Block interval scan task start", extra={"task_id": getattr(self.request, "id", None)})
            bsc_node_url = getattr(settings, "BSC_NODE_URL", "")
            if not bsc_node_url:
                logger.warning("[BLOCK_SCAN_SKIPPED] BSC_NODE_URL not configured", extra={"task_id": getattr(self.request, "id", None)})
                return {
                    "status": "skipped",
                    "message": "BSC_NODE_URL not configured",
                }

            async with AsyncSessionLocal() as db:
                logger.info("[BLOCK_SCAN_DB_SESSION] DB session created")
                async with httpx.AsyncClient(timeout=10.0) as client:
                    logger.info("[BLOCK_SCAN_RPC] Request eth_blockNumber")
                    request = {
                        "jsonrpc": "2.0",
                        "method": "eth_blockNumber",
                        "params": [],
                        "id": 83,
                    }
                    response = await client.post(bsc_node_url, json=request)
                    if response.status_code != 200:
                        logger.error(f"[BLOCK_SCAN_RPC_ERROR] eth_blockNumber status={response.status_code}")
                        return {
                            "status": "failed",
                            "message": f"eth_blockNumber status {response.status_code}",
                        }

                    json_object = response.json()
                    result_hex = json_object.get("result")
                    if not isinstance(result_hex, str):
                        logger.error("[BLOCK_SCAN_RPC_ERROR] eth_blockNumber missing result")
                        return {
                            "status": "failed",
                            "message": "eth_blockNumber missing result",
                        }

                    try:
                        current_block = int(result_hex.replace("0x", ""), 16)
                    except ValueError:
                        logger.error("[BLOCK_SCAN_PARSE_ERROR] invalid block number format", extra={"result_hex": result_hex})
                        return {
                            "status": "failed",
                            "message": "invalid block number format",
                        }

                    logger.info(f"[BLOCK_SCAN_CURRENT] current_block={current_block}")
                    result = await db.execute(
                        select(DataDictionary).where(DataDictionary.name == "LAST_UPDATE_BLOCK")
                    )
                    dictionary = result.scalar_one_or_none()
                    if not dictionary:
                        logger.error("[BLOCK_SCAN_DICT_MISSING] LAST_UPDATE_BLOCK not found")
                        return {
                            "status": "failed",
                            "message": "last_update_block dictionary not found",
                        }

                    try:
                        last_update_block = int(dictionary.value)
                    except (TypeError, ValueError):
                        logger.error("[BLOCK_SCAN_DICT_INVALID] invalid last_update_block value", extra={"value": dictionary.value})
                        return {
                            "status": "failed",
                            "message": "invalid last_update_block value",
                        }

                    logger.info(f"[BLOCK_SCAN_LAST_UPDATE] last_update_block={last_update_block}")
                    request["method"] = "eth_getBlockByNumber"
                    request["id"] = 1

                    if current_block > last_update_block:
                        logger.info(f"[BLOCK_SCAN_RANGE] scanning blocks ({last_update_block + 1} -> {current_block})")
                        for k in range(last_update_block + 1, current_block + 1):
                            logger.info(f"[BLOCK_SCAN_FETCH] fetching block={k}")
                            params = [f"0x{format(k, 'x')}", True]
                            request["params"] = params
                            resp_block = await client.post(bsc_node_url, json=request)
                            if resp_block.status_code != 200:
                                logger.warning(f"[BLOCK_SCAN_FETCH_FAILED] block={k} status={resp_block.status_code}")
                                continue

                            block_obj = resp_block.json()
                            result_obj = block_obj.get("result")
                            if not isinstance(result_obj, dict):
                                logger.warning(f"[BLOCK_SCAN_NO_RESULT] block={k}")
                                continue

                            transactions = result_obj.get("transactions") or []
                            if not isinstance(transactions, list):
                                logger.warning(f"[BLOCK_SCAN_TX_INVALID] block={k}")
                                continue

                            project_address = getattr(settings, "PROJECT_CONTRACT_ADDRESS", "")
                            recharge_method_signature = "0xc460a13f"
                            join_method_signature = "0xb2a3ad7c"

                            logger.info(f"[BLOCK_SCAN_TX_COUNT] block={k} tx_count={len(transactions)}")
                            logger.info(f"[BLOCK_SCAN_SIGNATURES] project_address={project_address} recharge_sig={recharge_method_signature} join_sig={join_method_signature}")
                            for tx in transactions:
                                if not isinstance(tx, dict):
                                    continue

                                hash_value = tx.get("hash")
                                from_address = tx.get("from")
                                to_address = tx.get("to")
                                input_data = tx.get("input") or ""

                                if isinstance(from_address, str):
                                    from_address = from_address.lower()

                                if not isinstance(to_address, str):
                                    continue
                                if not project_address:
                                    continue
                                if to_address.lower() != project_address.lower():
                                    continue

                                if not isinstance(input_data, str) or len(input_data) < 10:
                                    continue

                                selector = input_data[:10].lower()

                                if selector == recharge_method_signature.lower():
                                    logger.info(f"[BLOCK_SCAN_MATCH_RECHARGE] hash={hash_value} from={from_address}")
                                    result_recharge = await db.execute(
                                        select(RechargeRecord).where(
                                            RechargeRecord.from_address == from_address,
                                            RechargeRecord.hash == hash_value,
                                        )
                                    )
                                    recharge = result_recharge.scalar_one_or_none()

                                    if recharge is None:
                                        logger.info(f"[BLOCK_SCAN_RECHARGE_CREATE] creating user/recharge for from={from_address}")
                                        user = await user_service.get_user_by_wallet(
                                            wallet_address=from_address,
                                            session=db,
                                        )
                                        if user is None:
                                            logger.info(f"[BLOCK_SCAN_USER_CREATE] create user wallet={from_address}")
                                            user = await user_service.create_user(
                                                wallet_address=from_address,
                                                referrer_code=None,
                                                session=db,
                                            )

                                        # 解析参数: amount (index 0), tokenId (index 1)
                                        # input_data: selector(10) + amount(64) + tokenId(64)
                                        data_hex = input_data[10:]
                                        if len(data_hex) < 128:
                                            logger.error(f"[BLOCK_SCAN_RECHARGE_DATA_ERROR] insufficient hex length hash={hash_value}, len={len(data_hex)}")
                                            continue

                                        amount_hex = data_hex[:64]
                                        token_id_hex = data_hex[64:128]
                                        
                                        try:
                                            amount_int = int(amount_hex, 16)
                                            token_id_int = int(token_id_hex, 16)
                                        except ValueError:
                                            logger.error(f"[BLOCK_SCAN_RECHARGE_AMOUNT_ERROR] invalid hex, hash={hash_value}")
                                            continue

                                        value = Decimal(amount_int) / Decimal("1e18")
                                        
                                        # tokenId: 0 -> USDT, 1 -> PLATFORM_TOKEN
                                        if token_id_int == 0:
                                            token_symbol = "USDT"
                                        elif token_id_int == 1:
                                            token_symbol = Constants.PLATFORM_TOKEN_SYMBOL
                                        else:
                                            logger.warning(f"[BLOCK_SCAN_RECHARGE_UNKNOWN_TOKEN] tokenId={token_id_int} hash={hash_value}")
                                            token_symbol = "UNKNOWN"

                                        logger.info(f"[BLOCK_SCAN_RECHARGE_SAVE] symbol={token_symbol} value={value} hash={hash_value}")
                                        recharge = RechargeRecord(
                                            user_id=user.id,
                                            from_address=from_address,
                                            to_address=to_address,
                                            token_symbol=token_symbol,
                                            value=value,
                                            hash=hash_value,
                                            status=0,
                                        )
                                        db.add(recharge)
                                        await db.flush()

                                        logger.info(f"[BLOCK_SCAN_RECHARGE_QUEUE] enqueue distribution handle, recharge_id={recharge.id}")
                                        handle_queue = DistributionHandleQueue(
                                            source_id=recharge.id,
                                            type=Constants.HANDLE_TYPE["RECHARGE"],
                                            handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                                        )
                                        db.add(handle_queue)

                                elif selector == join_method_signature.lower():
                                    logger.info(f"[BLOCK_SCAN_MATCH_JOIN] hash={hash_value} from={from_address}")

                                    # 检查是否存在重复的 hash
                                    result_investment = await db.execute(
                                        select(UserInvestment).where(
                                            UserInvestment.hash == hash_value
                                        )
                                    )
                                    existing_investment = result_investment.scalar_one_or_none()
                                    if existing_investment:
                                        logger.info(f"[BLOCK_SCAN_JOIN_DUPLICATE] hash={hash_value} already exists")
                                        continue

                                    user = await user_service.get_user_by_wallet(
                                        wallet_address=from_address,
                                        session=db,
                                    )
                                    if user is None:
                                        logger.info(f"[BLOCK_SCAN_USER_CREATE] create user wallet={from_address}")
                                        user = await user_service.create_user(
                                            wallet_address=from_address,
                                            referrer_code=None,
                                            session=db,
                                        )

                                    data_hex = input_data[10:]
                                    if len(data_hex) < 64:
                                        logger.error(f"[BLOCK_SCAN_JOIN_DATA_ERROR] insufficient hex length hash={hash_value}, len={len(data_hex)}")
                                        continue

                                    segments = [data_hex[i:i+64] for i in range(0, len(data_hex), 64)]
                                    if len(segments) < 3:
                                        logger.error(f"[BLOCK_SCAN_JOIN_DATA_ERROR] not enough segments for amount/unx/usdt hash={hash_value}, seg_count={len(segments)}")
                                        continue

                                    amount_hex = segments[0]
                                    unx_hex = segments[1]
                                    usdt_hex = segments[2]

                                    try:
                                        amount_int = int(amount_hex, 16)
                                        unx_int = int(unx_hex, 16)
                                        usdt_int = int(usdt_hex, 16)
                                    except ValueError:
                                        logger.error(f"[BLOCK_SCAN_JOIN_PARSE_ERROR] invalid hex values hash={hash_value}")
                                        continue

                                    amount = Decimal(amount_int) / Decimal("1e18")
                                    token_quantity = Decimal(unx_int) / Decimal("1e18")
                                    usdt_quantity = Decimal(usdt_int) / Decimal("1e18")

                                    logger.info(f"[BLOCK_SCAN_JOIN_SAVE] amount={amount} unx={token_quantity} usdt={usdt_quantity} hash={hash_value}")
                                    investment = UserInvestment(
                                        user_id=user.id,
                                        amount=amount,
                                        usdt_quantity=usdt_quantity,
                                        token_quantity=token_quantity,
                                        power_ratio=Decimal("0"),
                                        power_value=Decimal("0"),
                                        source_type=0, # 0->合约入金
                                        hash=hash_value,
                                        status=0,
                                    )
                                    db.add(investment)
                                    await db.flush()

                                    logger.info(f"[BLOCK_SCAN_JOIN_QUEUE] enqueue distribution handle, investment_id={investment.id}")
                                    handle_queue = DistributionHandleQueue(
                                        source_id=investment.id,
                                        type=Constants.HANDLE_TYPE["PURCHASE_FUND"],
                                        handle_status=Constants.HANDLE_STATUS["UNPROCESSED"],
                                    )
                                    db.add(handle_queue)

                        upd = update(DataDictionary).where(
                            DataDictionary.name == "LAST_UPDATE_BLOCK"
                        ).values(value=str(current_block))
                        result_upd = await db.execute(upd)
                        await db.commit()
                        logger.info(f"[BLOCK_SCAN_COMPLETE] last_update_block updated to {current_block}, rowcount={getattr(result_upd, 'rowcount', None)}")
                    else:
                        logger.info("[BLOCK_SCAN_NO_NEW_BLOCKS] No new blocks to scan")

                    return {
                        "status": "success",
                        "current_block": current_block,
                        "last_update_block": last_update_block,
                    }

        async def _scan():
            if not redis_client.is_connected:
                await redis_client.connect()

            lock_key = "lock:block_interval_scan_task"
            if not await redis_client.acquire_lock(lock_key, ttl_seconds=60):
                logger.warning("[BLOCK_SCAN_SKIPPED] Task locked (another instance is running)", extra={"task_id": getattr(self.request, "id", None)})
                return {
                    "status": "skipped",
                    "message": "Task locked"
                }

            try:
                return await _scan_logic()
            finally:
                await redis_client.release_lock(lock_key)

        return self.run_async(_scan())
    except Exception as exc:
        logger.error(
            f"block_interval_scan_task failed: {exc}",
            exc_info=True,
            extra={
                "task_id": self.request.id,
                "retries": self.request.retries,
                "max_retries": self.max_retries,
            },
        )
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        raise
