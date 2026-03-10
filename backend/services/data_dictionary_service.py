from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.data_dictionary import DataDictionary


class DataDictionaryService:
    async def _get_raw(self, session: AsyncSession, name: str) -> Optional[str]:
        """直接查 DB 读取原始字符串值。"""
        result = await session.execute(
            select(DataDictionary).where(DataDictionary.name == name)
        )
        item = result.scalar_one_or_none()
        if item and item.value is not None:
            return str(item.value)
        return None

    async def get_data_dictionary_value(
        self,
        session: AsyncSession,
        name: str,
        default: Optional[Decimal] = None,
    ) -> Decimal:
        raw = await self._get_raw(session, name)
        if raw is None:
            return default if default is not None else Decimal("0")
        try:
            return Decimal(raw)
        except Exception:
            return default if default is not None else Decimal("0")

    async def get_data_dictionary_string(
        self,
        session: AsyncSession,
        name: str,
        default: Optional[str] = None,
    ) -> str:
        raw = await self._get_raw(session, name)
        if raw is None:
            return default if default is not None else ""
        return raw
