from pydantic import BaseModel, Field


class AdminOverviewResponse(BaseModel):
    total_users: int = Field(...)
    today_users: int = Field(...)
    total_unilive_bound_users: int = Field(...)
    total_recharge_usdt: str = Field(...)
    today_recharge_usdt: str = Field(...)
    total_recharge_taker: str = Field(...)
    today_recharge_taker: str = Field(...)
    total_withdraw_usdt: str = Field(...)
    today_withdraw_usdt: str = Field(...)
    total_withdraw_taker: str = Field(...)
    today_withdraw_taker: str = Field(...)
    total_investment_contract: str = Field(...)
    total_investment_insurance: str = Field(...)
    total_investment_internal: str = Field(...)
    total_turnover: str = Field(...)
    today_turnover: str = Field(...)
    total_profit: str = Field(...)
    today_profit: str = Field(...)
