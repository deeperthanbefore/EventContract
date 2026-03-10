"""
AI预测服务模块

实现AI预测相关的业务逻辑，包括配置管理和特权购买等功能
"""
import logging
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional, Dict, Any
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from models.ai_prediction_config import AIPredictionConfig
from models.ai_prediction_privilege_purchase import AIPredictionPrivilegePurchase
from models.ai_prediction_api_call import AIPredictionAPICall
from services.balance_service import BalanceService

logger = logging.getLogger(__name__)


class AIPredictionService:
    """
    AI预测服务类
    
    提供AI预测相关的业务逻辑，包括配置管理、特权购买等功能
    """

    def __init__(self):
        """
        初始化AI预测服务
        """
        self.balance_service = BalanceService()

    async def get_config(self, config_key: str, session: AsyncSession) -> Optional[Dict[str, Any]]:
        """
        获取指定的AI预测配置
        
        Args:
            config_key: 配置键
            session: 数据库会话
            
        Returns:
            Optional[Dict[str, Any]]: 配置值，如果不存在则返回None
        """
        try:
            result = await session.execute(
                select(AIPredictionConfig).where(AIPredictionConfig.config_key == config_key)
            )
            config = result.scalar_one_or_none()
            return config.config_value if config else None
        except Exception as e:
            logger.error(f"获取AI预测配置失败: {config_key}, 错误: {str(e)}")
            return None

    async def get_all_configs(self, session: AsyncSession) -> Dict[str, Any]:
        """
        获取所有AI预测配置
        
        Args:
            session: 数据库会话
            
        Returns:
            Dict[str, Any]: 所有配置的字典，键为配置键，值为配置值
        """
        try:
            result = await session.execute(select(AIPredictionConfig))
            configs = result.scalars().all()
            return {config.config_key: config.config_value for config in configs}
        except Exception as e:
            logger.error(f"获取所有AI预测配置失败: {str(e)}")
            return {}

    async def get_free_prediction_configs(self, tz: str, session: AsyncSession) -> Dict[str, Any]:
        """
        获取免费AI预测配置，包括处理时区转换
        
        Args:
            tz: 用户时区
            session: 数据库会话
            
        Returns:
            Dict[str, Any]: 免费AI预测配置，包含格式化的时间值
        """
        try:
            # 获取所有配置
            all_configs = await self.get_all_configs(session)

            # 提取免费预测相关配置
            free_prediction_configs = {
                "free_ai_prediction_launch_time": all_configs.get("free_ai_prediction_launch_time",
                                                                  ["12:30:00", "19:30:00"]),
                "free_ai_prediction_count_per_release": all_configs.get("free_ai_prediction_count_per_release", 15),
                "free_ai_prediction_interval": all_configs.get("free_ai_prediction_interval", 60)
            }

            # 处理时区转换，格式化时间值
            import pytz
            from datetime import datetime

            try:
                tz = pytz.timezone(tz) if tz else pytz.timezone("Asia/Shanghai")
            except pytz.UnknownTimeZoneError:
                logger.warning(f"无效的时区: {tz}，使用默认时区 Asia/Shanghai")
                tz = pytz.timezone("Asia/Shanghai")

            # 格式化时间值，添加时区信息
            formatted_times = []
            from datetime import timezone
            for time_str in free_prediction_configs["free_ai_prediction_launch_time"]:
                # 解析时间字符串
                time_obj = datetime.strptime(time_str, "%H:%M:%S").time()
                # 创建当前日期的datetime对象
                now = datetime.now(timezone.utc)
                dt_obj = datetime.combine(now.date(), time_obj)
                # 添加UTC时区
                utc_dt = pytz.utc.localize(dt_obj)
                # 转换为用户时区
                local_dt = utc_dt.astimezone(tz)
                # 格式化为带时区的字符串
                formatted_time = local_dt.strftime("%H:%M:%S%z")
                # 转换为ISO格式的时区表示（如+08:00）
                formatted_time = f"{formatted_time[:-2]}:{formatted_time[-2:].lower()}"
                formatted_times.append(formatted_time)

            # 更新配置中的时间值
            free_prediction_configs["free_ai_prediction_launch_time"] = formatted_times

            return free_prediction_configs
        except Exception as e:
            logger.error(f"获取免费AI预测配置失败: {str(e)}")
            # 返回默认配置
            return {
                "free_ai_prediction_launch_time": ["12:30:00+08:00", "19:30:00+08:00"],
                "free_ai_prediction_count_per_release": 15,
                "free_ai_prediction_interval": 60
            }

    async def check_daily_limit(self, user_id: int, tz: str, session: AsyncSession) -> bool:
        """
        检查用户每日购买AI预测特权的次数是否超过上限
        
        Args:
            user_id: 用户ID
            tz: 用户时区
            session: 数据库会话
            
        Returns:
            bool: True表示未超过上限，False表示已超过上限
        """
        import pytz

        try:
            # 获取每日购买上限配置
            limit_config = await self.get_config("daily_purchase_limit", session)
            daily_limit = int(limit_config) if limit_config else 1

            # 获取用户时区对象，默认使用东八区
            try:
                tz = pytz.timezone(tz) if tz else pytz.timezone("Asia/Shanghai")
            except pytz.UnknownTimeZoneError:
                logger.warning(f"无效的时区: {tz}，使用默认时区 Asia/Shanghai")
                tz = pytz.timezone("Asia/Shanghai")

            # 获取当前时间，并转换为用户时区
            now_utc = datetime.now(timezone.utc)
            now = now_utc.astimezone(tz)

            # 计算用户时区当天的起始和结束时间（UTC）
            start_of_day_local = tz.localize(datetime(now.year, now.month, now.day, 0, 0, 0))
            start_of_day = start_of_day_local.astimezone(pytz.utc)
            end_of_day = start_of_day + timedelta(days=1)

            # 查询当天购买次数
            result = await session.execute(
                select(func.count(AIPredictionPrivilegePurchase.id))
                .where(AIPredictionPrivilegePurchase.user_id == user_id)
                .where(AIPredictionPrivilegePurchase.purchase_time >= start_of_day)
                .where(AIPredictionPrivilegePurchase.purchase_time < end_of_day)
            )
            purchase_count = result.scalar()

            logger.info(f"用户 {user_id} 在时区 {tz} 当天已购买 {purchase_count} 次，上限为 {daily_limit}")

            return purchase_count < daily_limit
        except Exception as e:
            logger.error(f"检查用户每日购买上限失败: {str(e)}")
            # 发生错误时，默认允许购买，避免影响用户体验
            return True

    async def purchase_privilege(self, user_id: int, tz: str, session: AsyncSession) -> Dict[str, Any]:
        """
        处理AI预测特权购买逻辑
        
        Args:
            user_id: 用户ID
            tz: 用户时区
            session: 数据库会话
            
        Returns:
            Dict[str, Any]: 购买结果，包含success和message字段
        """
        from utils.constants import Constants

        try:
            # 获取特权价格配置
            price_config = await self.get_config("privilege_price", session)
            if not price_config:
                logger.error("AI预测特权价格配置不存在")
                return {"success": False, "message": "AI prediction privilege price configuration not found"}

            amount = Decimal(str(price_config["amount"]))
            token_symbol = price_config["token_symbol"]

            # 检查每日购买上限
            if not await self.check_daily_limit(user_id, tz, session):
                return {"success": False, "message": "Daily purchase limit reached"}

            # 扣除用户余额
            try:
                await self.balance_service.deduct_user_balance(
                    user_id=user_id,
                    chain_id=0,  # 平台内部代币
                    token_symbol=token_symbol,
                    trade_item=Constants.TRADE_ITEM["PURCHASE_PRIVILEGE"],
                    title="Purchase AI prediction privilege",
                    amount=amount,
                    source_id=0,  # 新的交易，source_id为0
                    session=session
                )
            except ValueError as e:
                logger.error(f"扣除用户余额失败: {str(e)}")
                return {"success": False, "message": f"Insufficient balance: {str(e)}"}
            except Exception as e:
                logger.error(f"扣除用户余额失败: {str(e)}")
                return {"success": False, "message": f"Purchase failed: {str(e)}"}

            # 记录购买记录
            purchase_record = AIPredictionPrivilegePurchase(
                user_id=user_id,
                amount=amount,
                token_symbol=token_symbol,
                timezone=tz
            )
            session.add(purchase_record)
            await session.flush()

            logger.info(f"用户 {user_id} 成功购买AI预测特权，金额: {amount} {token_symbol}，时区: {tz}")

            return {"success": True, "message": "Purchase successful"}
        except Exception as e:
            logger.error(f"购买AI预测特权失败: {str(e)}")
            return {"success": False, "message": f"Purchase failed: {str(e)}"}

    async def get_daily_available_predictions(self, user_id: int, tz: str, session: AsyncSession) -> int:
        """
        计算用户当天的可用预测次数
        
        计算公式：可用预测次数 = 购买次数 × 特权包含的预测次数 - 已调用成功次数
        
        Args:
            user_id: 用户ID
            tz: 用户时区
            session: 数据库会话
            
        Returns:
            int: 当天可用的预测次数
        """
        import pytz

        try:
            # 获取特权包含的预测次数配置
            prediction_count_config = await self.get_config("privilege_prediction_count", session)
            privilege_prediction_count = int(prediction_count_config) if prediction_count_config else 1

            # 获取用户时区对象，默认使用东八区
            try:
                tz = pytz.timezone(tz) if tz else pytz.timezone("Asia/Shanghai")
            except pytz.UnknownTimeZoneError:
                logger.warning(f"无效的时区: {tz}，使用默认时区 Asia/Shanghai")
                tz = pytz.timezone("Asia/Shanghai")

            # 获取当前时间，并转换为用户时区
            now_utc = datetime.now(timezone.utc)
            now = now_utc.astimezone(tz)

            # 计算用户时区当天的起始和结束时间（UTC）
            start_of_day_local = tz.localize(datetime(now.year, now.month, now.day, 0, 0, 0))
            start_of_day = start_of_day_local.astimezone(pytz.utc)
            end_of_day = start_of_day + timedelta(days=1)

            # 查询当天购买次数
            purchase_result = await session.execute(
                select(func.count(AIPredictionPrivilegePurchase.id))
                .where(AIPredictionPrivilegePurchase.user_id == user_id)
                .where(AIPredictionPrivilegePurchase.purchase_time >= start_of_day)
                .where(AIPredictionPrivilegePurchase.purchase_time < end_of_day)
            )
            purchase_count = purchase_result.scalar()

            # 查询当天已成功调用次数
            call_result = await session.execute(
                select(func.count(AIPredictionAPICall.id))
                .where(AIPredictionAPICall.user_id == user_id)
                .where(AIPredictionAPICall.success == True)
                .where(AIPredictionAPICall.created_at >= start_of_day)
                .where(AIPredictionAPICall.created_at < end_of_day)
            )
            call_count = call_result.scalar()

            # 计算可用预测次数
            available_predictions = (purchase_count * privilege_prediction_count) + 10 - call_count #免费手动次数10 todo 放进数据库

            logger.info(f"用户 {user_id} 在时区 {tz} 当天可用预测次数: {available_predictions}")

            return available_predictions
        except Exception as e:
            logger.error(f"计算用户当天可用预测次数失败: {str(e)}")
            # 发生错误时，返回0，防止用户无限调用
            return 0

    async def get_daily_prediction_stats(self, user_id: int, tz: str, session: AsyncSession) -> Dict[str, Any]:
        """
        获取用户当天的AI预测次数统计信息
        
        Args:
            user_id: 用户ID
            tz: 用户时区
            session: 数据库会话
            
        Returns:
            Dict[str, Any]: 包含总可用次数、已用次数和剩余可用次数的字典
        """
        import pytz

        try:
            # 获取特权包含的预测次数配置
            prediction_count_config = await self.get_config("privilege_prediction_count", session)
            privilege_prediction_count = int(prediction_count_config) if prediction_count_config else 1

            # 获取用户时区对象，默认使用东八区
            try:
                tz = pytz.timezone(tz) if tz else pytz.timezone("Asia/Shanghai")
            except pytz.UnknownTimeZoneError:
                logger.warning(f"无效的时区: {tz}，使用默认时区 Asia/Shanghai")
                tz = pytz.timezone("Asia/Shanghai")

            # 获取当前时间，并转换为用户时区
            now_utc = datetime.now(timezone.utc)
            now = now_utc.astimezone(tz)

            # 计算用户时区当天的起始和结束时间（UTC）
            start_of_day_local = tz.localize(datetime(now.year, now.month, now.day, 0, 0, 0))
            start_of_day = start_of_day_local.astimezone(pytz.utc)
            end_of_day = start_of_day + timedelta(days=1)

            # 查询当天购买次数
            purchase_result = await session.execute(
                select(func.count(AIPredictionPrivilegePurchase.id))
                .where(AIPredictionPrivilegePurchase.user_id == user_id)
                .where(AIPredictionPrivilegePurchase.purchase_time >= start_of_day)
                .where(AIPredictionPrivilegePurchase.purchase_time < end_of_day)
            )
            purchase_count = purchase_result.scalar()

            # 计算总可用预测次数
            total_available = purchase_count * privilege_prediction_count + 10  # 免费手动次数 todo 放进数据库

            # 查询当天已成功调用次数（已用次数）
            call_result = await session.execute(
                select(func.count(AIPredictionAPICall.id))
                .where(AIPredictionAPICall.user_id == user_id)
                .where(AIPredictionAPICall.success == True)
                .where(AIPredictionAPICall.created_at >= start_of_day)
                .where(AIPredictionAPICall.created_at < end_of_day)
            )
            used_count = call_result.scalar()

            # 计算剩余可用预测次数
            remaining_available = total_available - used_count

            logger.info(
                f"用户 {user_id} 在时区 {tz} 当天预测次数统计: 总可用={total_available}, 已用={used_count}, 剩余={remaining_available}")

            return {
                "total_available": total_available,
                "used_count": used_count,
                "remaining_available": remaining_available
            }
        except Exception as e:
            logger.error(f"获取用户当天AI预测次数统计失败: {str(e)}")
            # 发生错误时，返回默认值
            return {
                "total_available": 0,
                "used_count": 0,
                "remaining_available": 0
            }

    async def start_prediction(self, user_id: int, symbol: str, tz: str, session: AsyncSession,
                               is_free_prediction: bool = False, prediction_kline_time: Optional[datetime] = None) -> \
    Dict[str, Any]:
        """
        启动AI预测，随机生成预测结果
        
        Args:
            user_id: 用户ID
            symbol: 市场符号（如BTC/TAKER）
            tz: 用户时区
            session: 数据库会话
            is_free_prediction: 是否为免费预测
            prediction_kline_time: 预测对应的K线时间
            
        Returns:
            Dict[str, Any]: 预测结果，包含success、message和data字段
        """
        try:
            # 判断是否为免费预测：user_id=0（系统用户）或is_free_prediction=True
            is_free = is_free_prediction or user_id == 0

            # 免费预测跳过可用次数检查
            if not is_free:
                # 检查用户当天的可用预测次数
                available_predictions = await self.get_daily_available_predictions(user_id, tz, session)
                if available_predictions <= 0:
                    logger.error(f"用户 {user_id} 当天可用预测次数已用完")
                    return {"success": False, "message": "No available predictions remaining for today"}

            # 随机生成预测结果（等几率）
            is_bullish = random.choice([True, False])
            prediction_result = "bullish" if is_bullish else "bearish"

            # 生成0.6-1.0的概率值
            bullish_probability = round(random.uniform(0.6, 1.0), 8)
            bearish_probability = round(Decimal("1.0") - Decimal(str(bullish_probability)), 8)

            # 如果预测结果是bearish，则交换概率
            if not is_bullish:
                bullish_probability, bearish_probability = bearish_probability, bullish_probability

            # 5. 记录接口调用记录（免费预测和手动预测都记录）
            # 处理免费预测和系统用户的情况，将user_id设置为None
            db_user_id = None if (user_id == 0 or is_free) else user_id
            api_call = AIPredictionAPICall(
                user_id=db_user_id,  # 免费预测时user_id设为None
                symbol=symbol,
                kline_data={},  # 简化后不再获取K线数据
                api_response={},  # 简化后不再调用外部API
                prediction_result=prediction_result,
                bullish_probability=Decimal(str(bullish_probability)),
                bearish_probability=Decimal(str(bearish_probability)),
                success=True,
                prediction_kline_time=prediction_kline_time
            )
            session.add(api_call)
            await session.flush()

            if not is_free:
                logger.info(f"用户 {user_id} 成功调用AI预测API，符号: {symbol}，结果: {prediction_result}")
            else:
                logger.info(f"免费AI预测成功，符号: {symbol}，结果: {prediction_result}")

            # 6. 返回预测结果
            return {
                "success": True,
                "message": "Prediction successful",
                "data": {
                    "symbol": symbol,
                    "prediction_result": prediction_result,
                    "bullish": str(bullish_probability),
                    "bearish": str(bearish_probability)
                }
            }
        except Exception as e:
            logger.error(f"启动AI预测失败: {str(e)}")

            # 记录失败的调用记录（仅非免费预测）
            if not is_free:
                try:
                    api_call = AIPredictionAPICall(
                        user_id=user_id,
                        symbol=symbol,
                        kline_data={},  # 简化后不再获取K线数据
                        api_response={},  # 简化后不再调用外部API
                        success=False,
                        error_message=str(e)
                    )
                    session.add(api_call)
                    await session.flush()
                except Exception as log_error:
                    logger.error(f"记录API调用失败记录失败: {str(log_error)}")

            return {"success": False, "message": f"Prediction failed: {str(e)}"}
