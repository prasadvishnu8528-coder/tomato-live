"""Importing this package registers every table on Base.metadata."""

from app.models.base import Base
from app.models.menu_item import MenuItem
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.payment import Payment
from app.models.restaurant import Restaurant
from app.models.rider import Rider
from app.models.rider_offer import RiderOffer
from app.models.user import User

__all__ = [
    "Base",
    "MenuItem",
    "Order",
    "OrderItem",
    "Payment",
    "Restaurant",
    "Rider",
    "RiderOffer",
    "User",
]
