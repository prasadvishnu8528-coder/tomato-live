
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, str_enum
from app.models.enums import OrderStatus


class Order(TimestampMixin, Base):
    __tablename__ = "orders"

    __table_args__ = (
        CheckConstraint(
            "total_amount_paise > 0",
            name="amount_positive",
        ),
        CheckConstraint(
            "delivery_latitude BETWEEN -90 AND 90",
            name="latitude_range",
        ),
        CheckConstraint(
            "delivery_longitude BETWEEN -180 AND 180",
            name="longitude_range",
        ),
        UniqueConstraint(
            "customer_id",
            "idempotency_key",
            name="uq_orders_customer_idempotency_key",
        ),
        Index(None, "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    customer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        index=True,
    )
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"),
        index=True,
    )
    rider_id: Mapped[int | None] = mapped_column(
        ForeignKey("riders.id"),
        index=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )
    request_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    status: Mapped[OrderStatus] = mapped_column(
        str_enum(OrderStatus, "status"),
        server_default=text("'pending_payment'"),
    )

    total_amount_paise: Mapped[int] = mapped_column(BigInteger)
    delivery_address: Mapped[str] = mapped_column(String(500))
    delivery_latitude: Mapped[float]
    delivery_longitude: Mapped[float]
