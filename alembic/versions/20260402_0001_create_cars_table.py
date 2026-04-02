"""create cars table

Revision ID: 20260402_0001
Revises: None
Create Date: 2026-04-02 00:00:00

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260402_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cars",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("mileage_km", sa.Integer(), nullable=True),
        sa.Column("price_krw", sa.Integer(), nullable=True),
        sa.Column("photo_url", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cars_source_id", "cars", ["source_id"], unique=True)
    op.create_index("ix_cars_brand", "cars", ["brand"], unique=False)
    op.create_index("ix_cars_title", "cars", ["title"], unique=False)
    op.create_index("ix_cars_year", "cars", ["year"], unique=False)
    op.create_index("ix_cars_is_active", "cars", ["is_active"], unique=False)
    op.create_index("ix_cars_last_seen_at", "cars", ["last_seen_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cars_last_seen_at", table_name="cars")
    op.drop_index("ix_cars_is_active", table_name="cars")
    op.drop_index("ix_cars_year", table_name="cars")
    op.drop_index("ix_cars_title", table_name="cars")
    op.drop_index("ix_cars_brand", table_name="cars")
    op.drop_index("ix_cars_source_id", table_name="cars")
    op.drop_table("cars")
