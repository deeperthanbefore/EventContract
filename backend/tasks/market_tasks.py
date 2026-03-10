import asyncio
import logging
import httpx
from decimal import Decimal
from typing import Dict, Any
from sqlalchemy import select, update
from celery import Task
from celery_app import celery_app
from database import AsyncSessionLocal
from models.data_dictionary import DataDictionary

logger = logging.getLogger(__name__)

class DatabaseTask(Task):
    """
    自定义任务基类，用于管理数据库连接
    """
    
    def run_async(self, coro):
        """
        在同步任务中运行异步协程
        """
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        try:
            return loop.run_until_complete(coro)
        finally:
            pass

@celery_app.task(
    bind=True,
    base=DatabaseTask,
    name="tasks.market_tasks.update_unx_price_task",
    max_retries=3,
    default_retry_delay=5,
    autoretry_for=(Exception,),
)
def update_unx_price_task(self) -> Dict[str, Any]:
    """
    定时更新UNX币种实时价格
    每5秒执行一次
    """
    try:
        async def _update_price():
            # 1. 从 price.taker.network 获取最新价格
            url = "https://price.taker.network/price"
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "application/json, text/plain, */*",
            }
            async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
                response = await client.get(url)
                response.raise_for_status()
                data = response.json()
                
                # 响应格式: {"code":200,"message":"success","source":"gate","data":{"current_price":"0.01588"}}
                if data.get("code") != 200:
                    logger.error(f"Failed to get TAKER price: {data}")
                    return {
                        "status": "failed",
                        "message": f"API returned non-200 code: {data}"
                    }

                price_data = data.get("data")
                if not price_data or "current_price" not in price_data:
                    logger.error(f"No price data found: {data}")
                    return {
                        "status": "failed",
                        "message": "No price data found"
                    }

                price_str = price_data.get("current_price")
                try:
                    price = Decimal(str(price_str))
                except (ValueError, TypeError, Decimal.InvalidOperation):
                    logger.error(f"Invalid price format: {price_str}")
                    return {
                        "status": "failed",
                        "message": f"Invalid price format: {price_str}"
                    }

                # 3. 更新数据库
                async with AsyncSessionLocal() as session:
                    stmt = select(DataDictionary).where(DataDictionary.name == "TAKER_CURRENT_PRICE")
                    result = await session.execute(stmt)
                    record = result.scalar_one_or_none()

                    if record:
                        record.value = str(price)
                    else:
                        record = DataDictionary(
                            name="TAKER_CURRENT_PRICE",
                            value=str(price),
                            comment="TAKER当前价格",
                            show_status=1
                        )
                        session.add(record)

                    await session.commit()
                    logger.info(f"Updated TAKER_CURRENT_PRICE to {price}")

            return {
                "status": "success",
                "price": str(price)
            }

        return self.run_async(_update_price())
        
    except httpx.HTTPStatusError as exc:
        logger.error(f"HTTP error updating UNX price: {exc.response.status_code} - {exc.response.text}")
        return {
            "status": "failed",
            "message": f"HTTP error: {exc}"
        }
    except httpx.RequestError as exc:
        logger.error(f"Network error updating UNX price: {exc}")
        return {
            "status": "failed",
            "message": f"Network error: {exc}"
        }
    except Exception as exc:
        logger.error(f"Update UNX price task failed: {exc}", exc_info=True)
        raise self.retry(exc=exc)
