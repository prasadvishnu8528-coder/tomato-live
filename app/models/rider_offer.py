from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, str_enum
from app.models.enums import OfferStatus


class RiderOffer(TimestampMixin, Base):
    __tablename__ = "rider_offers"
    __table_args__ = (
        # At most one accepted rider per order, even with concurrent workers.
        Index(
            "uq_rider_offers_accepted_order",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'accepted'"),
        ),
        Index(
            "uq_rider_offers_pending_order_rider",
            "order_id",
            "rider_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(None, "rider_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    rider_id: Mapped[int] = mapped_column(ForeignKey("riders.id"))
    status: Mapped[OfferStatus] = mapped_column(
        str_enum(OfferStatus, "status"), server_default=text("'pending'")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
