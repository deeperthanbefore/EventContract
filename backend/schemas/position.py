"""
持仓相关的 Pydantic Schema 定义

用于持仓 API 的请求和响应数据验证
"""
import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class CreatePositionRequest(BaseModel):
    """
    创建持仓请求模型
    
    字段:
        symbol: 交易对符号（显示格式，如 BTC/TAKER）
        direction: 交易方向（LONG=看涨, SHORT=看跌）
        amount: 持仓金额
        token_symbol: 持仓金额的代币符号（如 TAKER, USDT）
        timeframe: 时间周期（1m, 15m, 1h, 4h, 1d, 1w）
    """

    symbol: str = Field(
        ...,
        description="交易对符号（显示格式，如 BTC/TAKER、BTCUSDT、XAUUSD）",
        examples=["BTC/TAKER", "BTCUSDT", "XAUUSD"]
    )

    direction: str = Field(
        ...,
        description="交易方向（LONG=看涨, SHORT=看跌）",
        pattern="^(LONG|SHORT)$"
    )

    amount: Decimal = Field(
        ...,
        description="持仓金额",
        gt=0,
        decimal_places=8
    )

    token_symbol: str = Field(
        default="TAKER",
        description="持仓金额的代币符号",
        examples=["TAKER", "USDT"]
    )

    timeframe: str = Field(
        ...,
        description="时间周期",
        pattern="^(1m|5m|15m|1h|4h|1d|1w)$"
    )

    type: int = Field(
        default=0,
        ge=0,
        le=1,
        description="仓位类型（0=普通/事件合约仓位, 1=AI预测仓位）"
    )

    ai_prediction_ref: str = Field(
        default="",
        description="AI预测参考，存储预测结果中概率较大的那个",
        examples=["bullish", "bearish"]
    )

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        """验证交易对符号格式"""
        # if "/" not in v:
        #     raise ValueError("交易对符号必须包含 '/' 分隔符，如 BTC/TAKER")
        # parts = v.split("/")
        # if len(parts) != 2:
        #     raise ValueError("交易对符号格式错误，应为 BASE/QUOTE 格式")
        # if not all(part.strip() for part in parts):
        #     raise ValueError("交易对符号不能包含空白部分")
        return v.upper()

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, v: str) -> str:
        """验证交易方向"""
        return v.upper()

    @field_validator("token_symbol")
    @classmethod
    def validate_token_symbol(cls, v: str) -> str:
        """验证代币符号"""
        return v.upper()

    @field_validator("timeframe")
    @classmethod
    def validate_timeframe(cls, v: str) -> str:
        """验证时间周期"""
        return v.lower()


class PositionResponse(BaseModel):
    """
    持仓响应模型
    
    字段:
        id: 持仓 ID
        symbol: 交易对符号（显示格式，如 BTC/TAKER、BTCUSDT、XAUUSD）
        direction: 交易方向
        open_price: 开仓价格
        close_price: 平仓价格（结算前为 None）
        amount: 持仓金额
        token_symbol: 持仓金额的代币符号
        timeframe: 时间周期
        status: 持仓状态
        created_at: 创建时间（UTC）
        settlement_time: 预定结算时间（UTC）
        settled_at: 实际结算完成时间（UTC，结算前为 None）
        profit_loss: 盈亏金额（结算前为 None）
        settlement_trigger: 结算触发方式（结算前为 None）
    """

    id: int = Field(..., description="持仓 ID")
    symbol: str = Field(..., description="交易对符号（显示格式）")
    direction: str = Field(..., description="交易方向")
    open_price: str = Field(..., description="开仓价格")
    close_price: Optional[str] = Field(None, description="平仓价格")
    amount: str = Field(..., description="持仓金额")
    token_symbol: str = Field(..., description="持仓金额的代币符号")
    timeframe: str = Field(..., description="时间周期")
    status: str = Field(..., description="持仓状态")
    type: int = Field(..., description="仓位类型（0=普通仓位, 1=AI预测仓位）")
    created_at: datetime = Field(..., description="创建时间（UTC）")
    settlement_time: datetime = Field(..., description="预定结算时间（UTC）")
    settled_at: Optional[datetime] = Field(None, description="实际结算完成时间（UTC）")
    profit_loss: Optional[str] = Field(None, description="盈亏金额")
    settlement_trigger: Optional[str] = Field(None, description="结算触发方式")
    ai_prediction_ref: str = Field(default="", description="AI预测参考，存储预测结果中概率较大的那个")

    class Config:
        """Pydantic 配置"""
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
        }

    @classmethod
    async def from_position(cls, position, db) -> "PositionResponse":
        """
        从 Position 模型创建响应对象
        
        Args:
            position: Position 模型实例
            db: 数据库会话
            
        Returns:
            PositionResponse: 响应对象
        """
        from services.precision_service import PrecisionService

        precision_service = PrecisionService()

        # 获取精度
        precision = await precision_service.get_precision(db, position.symbol)

        # 校准价格（仅开仓价格和平仓价格）
        open_price = precision_service.calibrate_price(position.open_price, precision)
        close_price = precision_service.calibrate_price(position.close_price, precision)

        return cls(
            id=position.id,
            symbol=position.symbol,
            direction=position.direction,
            open_price=open_price,
            close_price=close_price,
            amount=str(position.amount),
            token_symbol=position.token_symbol,
            timeframe=position.timeframe,
            status=position.status,
            type=position.type,
            created_at=position.created_at,
            settlement_time=position.settlement_time,
            settled_at=position.settled_at,
            profit_loss=str(position.profit_loss) if position.profit_loss else None,  # 盈亏金额不需要校准
            settlement_trigger=position.settlement_trigger,
            ai_prediction_ref=position.ai_prediction_ref if position.ai_prediction_ref is not None else ""
        )


class PositionListResponse(BaseModel):
    """
    持仓列表响应模型
    
    字段:
        positions: 持仓列表
        total: 总数量
    """

    positions: list[PositionResponse] = Field(
        default_factory=list,
        description="持仓列表"
    )
    total: int = Field(..., description="总数量")
    page: int = Field(..., description="当前页码")
    limit: int = Field(..., description="每页数量")

    @classmethod
    async def from_positions(
        cls,
        positions: list,
        db,
        total: Optional[int] = None,
        page: int = 1,
        limit: int = 20
    ) -> "PositionListResponse":
        """
        从 Position 模型列表创建响应对象
        
        Args:
            positions: Position 模型实例列表
            db: 数据库会话
            
        Returns:
            PositionListResponse: 响应对象
        """
        return cls(
            positions=[await task for task in
                       [asyncio.create_task(PositionResponse.from_position(p, db)) for p in positions]],
            total=len(positions) if total is None else total,
            page=page,
            limit=limit
        )
