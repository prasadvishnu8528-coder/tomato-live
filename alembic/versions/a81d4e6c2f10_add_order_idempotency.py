"""add order idempotency"""

import sqlalchemy as sa

from alembic import op

revision = "a81d4e6c2f10"
down_revision = "937c05705923"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("idempotency_key", sa.String(128), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("request_hash", sa.String(64), nullable=True),
    )
    op.create_unique_constraint(
        "uq_orders_customer_idempotency_key",
        "orders",
        ["customer_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_orders_customer_idempotency_key",
        "orders",
        type_="unique",
    )
    op.drop_column("orders", "request_hash")
    op.drop_column("orders", "idempotency_key")
