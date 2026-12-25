
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class MenuItem(TimestampMixin, Base):
    __tablename__ = "menu_items"
    __table_args__ = (
        CheckConstraint("price_paise > 0", name="menu_item_price_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"),
        index=True,
    )

    name: Mapped[str] = mapped_column(String(160))

    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    price_paise: Mapped[int] = mapped_column(BigInteger)

    is_available: Mapped[bool] = mapped_column(
        server_default=text("true"),
    )
