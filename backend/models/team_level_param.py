"""
团队等级参数模型模块

定义团队等级的参数模型，包括等级、升级条件和奖励比例
"""

from sqlalchemy import Integer, String, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class TeamLevelParam(BaseModel):
    """
    团队等级参数模型
    
    表示团队等级的参数配置，包括等级、升级条件和奖励比例
    
    字段:
        level: 等级
        requisite: 升级条件
        reward_ratio: 奖励比例
    """
    
    __tablename__ = "team_level_params"
    
    # 等级字段
    level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        unique=True,
        comment="等级"
    )
    
    # 升级条件字段
    requisite: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="升级条件"
    )
    
    # 奖励比例字段
    reward_ratio: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        comment="奖励比例"
    )
    
    __table_args__ = (
        {"comment": "团队等级参数表"},
    )