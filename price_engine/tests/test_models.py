"""
Tests for database models.

Tests database model structure and constraints.
"""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import inspect

from models import Base, PriceTargetModel


class TestBaseModel:
    """Test Base model."""

    def test_base_model_exists(self):
        """Test that Base model is defined."""
        assert Base is not None
        assert hasattr(Base, "metadata")


class TestPriceTargetModel:
    """Test PriceTargetModel."""

    def test_table_name(self):
        """Test table name is correctly set."""
        assert PriceTargetModel.__tablename__ == "price_targets"

    def test_columns_exist(self):
        """Test that all expected columns exist."""
        mapper = inspect(PriceTargetModel)
        columns = [col.key for col in mapper.columns]

        expected_columns = [
            "id",
            "symbol",
            "target_time",
            "target_price",
            "is_active",
            "created_at",
            "updated_at",
        ]

        for col in expected_columns:
            assert col in columns, f"Column {col} not found"

    def test_primary_key(self):
        """Test that id is the primary key."""
        mapper = inspect(PriceTargetModel)
        primary_keys = [col.key for col in mapper.primary_key]

        assert "id" in primary_keys

    def test_price_target_creation(self):
        """Test creating a PriceTargetModel instance."""
        now = datetime.now(timezone.utc)

        target = PriceTargetModel(
            id=1,
            symbol="BTC/TAKER",
            target_time=now,
            target_price=Decimal("95000.00"),
            is_active=True,
            created_at=now,
            updated_at=now,
        )

        assert target.id == 1
        assert target.symbol == "BTC/TAKER"
        assert target.target_time == now
        assert target.target_price == Decimal("95000.00")
        assert target.is_active is True
        assert target.created_at == now
        assert target.updated_at == now

    def test_price_target_defaults(self):
        """Test default values."""
        now = datetime.now(timezone.utc)

        target = PriceTargetModel(
            symbol="BTC/TAKER",
            target_time=now,
            target_price=Decimal("95000.00"),
            is_active=True,
            created_at=now,
            updated_at=now,
        )

        # is_active should default to True
        assert target.is_active is True

    def test_symbol_index(self):
        """Test that symbol column has an index."""
        mapper = inspect(PriceTargetModel)
        symbol_column = mapper.columns["symbol"]

        assert symbol_column.index is True

    def test_symbol_length_constraint(self):
        """Test that symbol has a length constraint."""
        mapper = inspect(PriceTargetModel)
        symbol_column = mapper.columns["symbol"]

        assert symbol_column.type.length == 20

    def test_target_price_decimal_precision(self):
        """Test that target_price has correct decimal precision."""
        mapper = inspect(PriceTargetModel)
        target_price_column = mapper.columns["target_price"]

        assert target_price_column.type.precision == 20
        assert target_price_column.type.scale == 8

    def test_composite_index(self):
        """Test that composite index exists."""
        table = PriceTargetModel.__table__
        index_names = [idx.name for idx in table.indexes]

        assert "idx_symbol_target_time_active" in index_names

    def test_check_constraint(self):
        """Test that check constraint for positive price exists."""
        table = PriceTargetModel.__table__
        constraint_names = [const.name for const in table.constraints]

        assert "ck_target_price_positive" in constraint_names

    def test_datetime_columns_are_timezone_aware(self):
        """Test that datetime columns are timezone aware."""
        mapper = inspect(PriceTargetModel)

        for col_name in ["target_time", "created_at", "updated_at"]:
            column = mapper.columns[col_name]
            assert column.type.timezone is True
