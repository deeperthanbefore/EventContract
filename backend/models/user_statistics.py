"""
用户统计模型模块

定义用户的统计数据模型，包括直推人数、间推人数、团队人数、个人业绩和团队业绩
"""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UserStatistics(BaseModel):
    """
    用户统计模型
    
    表示用户的统计数据，包括直推人数、间推人数、团队人数、个人业绩和团队业绩
    
    字段:
        user_id: 用户ID
        direct_count: 直推人数
        indirect_count: 间推人数
        team_count: 团队人数
        personal_value: 个人业绩
        team_value: 团队业绩
    """
    
    __tablename__ = "user_statistics"
    
    # 用户ID
    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户ID"
    )
    
    # 直推人数字段
    direct_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="直推人数"
    )
    
    # 间推人数字段
    indirect_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="间推人数"
    )
    
    # 团队人数字段
    team_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="团队人数"
    )
    
    # 个人业绩字段
    personal_value: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="0",
        comment="个人业绩"
    )
    
    # 团队业绩字段
    team_value: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="0",
        comment="团队业绩"
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 用户统计的字符串表示
        """
        return (
            f"UserStatistics(id={self.id!r}, "
            f"user_id={self.user_id!r}, "
            f"direct_count={self.direct_count!r}, "
            f"indirect_count={self.indirect_count!r}, "
            f"team_count={self.team_count!r}, "
            f"personal_value={self.personal_value!r}, "
            f"team_value={self.team_value!r})"
        )