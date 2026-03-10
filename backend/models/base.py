"""
基础模型类模块

定义所有 ORM 模型共享的基础字段和方法
"""
from datetime import datetime
from typing import Any, Dict

from sqlalchemy import DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from database import Base


class BaseModel(Base):
    """
    所有 ORM 模型的基类
    
    提供通用字段：
    - id: 主键
    - created_at: 创建时间戳
    - updated_at: 更新时间戳
    
    提供通用方法：
    - to_dict(): 将模型实例转换为字典
    - __repr__(): 字符串表示
    """
    
    __abstract__ = True  # 标记为抽象类，不会创建对应的数据库表
    
    # 主键字段
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
        comment="主键ID"
    )
    
    # 创建时间戳
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="创建时间"
    )
    
    # 更新时间戳
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="更新时间"
    )
    
    def to_dict(self) -> Dict[str, Any]:
        """
        将模型实例转换为字典
        
        Returns:
            Dict[str, Any]: 包含所有字段的字典
        """
        result = {}
        for column in self.__table__.columns:
            value = getattr(self, column.name)
            # 处理 datetime 类型，转换为 ISO 格式字符串
            if isinstance(value, datetime):
                result[column.name] = value.isoformat()
            else:
                result[column.name] = value
        return result
    
    def __repr__(self) -> str:
        """
        字符串表示，用于调试输出
        
        Returns:
            str: 模型的字符串表示
        """
        class_name = self.__class__.__name__
        # 获取所有列的键值对
        attrs = []
        for column in self.__table__.columns:
            value = getattr(self, column.name, None)
            attrs.append(f"{column.name}={value!r}")
        
        return f"{class_name}({', '.join(attrs)})"
