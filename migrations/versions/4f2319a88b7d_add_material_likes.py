"""Add material likes and profile images.

Revision ID: 4f2319a88b7d
Revises: 0a3026dd3c7e
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4f2319a88b7d"
down_revision: Union[str, Sequence[str], None] = "0a3026dd3c7e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "profiles",
        sa.Column("image_url", sa.String(length=500), nullable=True),
    )
    op.create_table(
        "material_likes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "material_id",
            "profile_id",
            name="uq_material_like_material_profile",
        ),
    )
    op.create_index(
        op.f("ix_material_likes_material_id"),
        "material_likes",
        ["material_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_material_likes_profile_id"),
        "material_likes",
        ["profile_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_material_likes_profile_id"), table_name="material_likes")
    op.drop_index(op.f("ix_material_likes_material_id"), table_name="material_likes")
    op.drop_table("material_likes")
    op.drop_column("profiles", "image_url")
