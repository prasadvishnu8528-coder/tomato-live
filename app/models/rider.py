from sqlalchemy import CheckConstraint, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, str_enum
from app.models.enums import RiderStatus


class Rider(TimestampMixin, Base):
    """Live location lives in Redis GEO; capacity is enforced here."""

    __tablename__ = "riders"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="capacity_positive"),
        CheckConstraint(
            "active_orders >= 0 AND active_orders <= capacity", name="within_capacity"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    status: Mapped[RiderStatus] = mapped_column(
        str_enum(RiderStatus, "status"), server_default=text("'offline'"), index=True
    )
    capacity: Mapped[int] = mapped_column(server_default=text("1"))
    active_orders: Mapped[int] = mapped_column(server_default=text("0"))
