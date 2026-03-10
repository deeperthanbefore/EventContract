"""
团队路径模型模块

定义团队成员之间的推荐关系模型，包括用户ID、推荐人ID和所有上级ID
"""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class TeamPath(BaseModel):
    """
    团队路径模型
    
    表示团队成员之间的推荐关系，包括用户ID、推荐人ID和所有上级ID
    
    字段:
        user_id: 用户ID
        parent_id: 推荐人ID
        all_parent_id: 所有上级ID（格式: /1001/1002/1003/）
    """
    
    __tablename__ = "team_paths"
    
    # 用户ID字段
    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        unique=True,
        comment="用户ID"
    )
    
    # 推荐人ID字段
    parent_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="推荐人ID"
    )
    
    # 所有上级ID字段
    all_parent_id: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
        comment="所有上级ID（格式: /1001/1002/1003/）"
    )
    
    __table_args__ = (
        {"comment": "团队路径表"},
    )