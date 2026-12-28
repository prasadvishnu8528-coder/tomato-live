"""merge menu photo and order idempotency migration heads

Revision ID: b7e2c91a4f60
Revises: 4c92f6b1a7d3, a81d4e6c2f10
"""

revision = "b7e2c91a4f60"
down_revision = ("4c92f6b1a7d3", "a81d4e6c2f10")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Merge-only revision: both parent migrations are applied independently.
    pass


def downgrade() -> None:
    # No schema changes are introduced by this merge revision.
    pass
