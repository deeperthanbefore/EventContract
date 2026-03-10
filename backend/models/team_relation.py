"""
团队关系模型模块

定义团队成员之间的层级关系模型，包括用户ID、下级会员ID和所属层级
"""

from sqlalchemy import Integer
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.schema import UniqueConstraint

from models.base import BaseModel


class TeamRelation(BaseModel):
    """
    团队关系模型
    
    表示团队成员之间的层级关系，包括用户ID、下级会员ID和所属层级
    
    字段:
        user_id: 用户ID
        subordinate_id: 下级会员ID
        level: 所属层级
    """
    
    __tablename__ = "team_relations"
    
    # 用户ID字段
    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户ID"
    )
    
    # 下级会员ID字段
    subordinate_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="下级会员ID"
    )
    
    # 所属层级字段
    level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="所属层级"
    )
    
    # 添加唯一约束，确保一个用户在同一层级只能有一个特定的下级
    __table_args__ = (
        UniqueConstraint('user_id', 'subordinate_id', name='uq_team_relations_user_subordinate'),
        {"comment": "团队关系表"},
    )