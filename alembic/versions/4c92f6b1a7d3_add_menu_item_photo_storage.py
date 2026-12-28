"""add menu item photo storage

Revision ID: 4c92f6b1a7d3
Revises: 937c05705923
"""
import sqlalchemy as sa
from alembic import op

revision = "4c92f6b1a7d3"
down_revision = "937c05705923"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("menu_items", sa.Column("photo_data", sa.LargeBinary(), nullable=True))
    op.add_column("menu_items", sa.Column("photo_content_type", sa.String(length=50), nullable=True))


def downgrade() -> None:
    op.drop_column("menu_items", "photo_content_type")
    op.drop_column("menu_items", "photo_data")
