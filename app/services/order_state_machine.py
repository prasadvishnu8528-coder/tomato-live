
from app.models.enums import OrderStatus


ALLOWED_TRANSITIONS = {
    OrderStatus.PENDING_PAYMENT: {
        OrderStatus.PLACED,
        OrderStatus.CANCELLED,
    },
    OrderStatus.PLACED: {
        OrderStatus.ACCEPTED,
        OrderStatus.CANCELLED,
    },
    OrderStatus.ACCEPTED: {
        OrderStatus.PREPARING,
        OrderStatus.CANCELLED,
    },
    OrderStatus.PREPARING: {
        OrderStatus.READY,
        OrderStatus.CANCELLED,
    },
    OrderStatus.READY: {
        OrderStatus.PICKED_UP,
        OrderStatus.CANCELLED,
    },
    OrderStatus.PICKED_UP: {
        OrderStatus.DELIVERED,
    },
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


def can_transition(
    current_status: OrderStatus,
    new_status: OrderStatus,
) -> bool:
    return new_status in ALLOWED_TRANSITIONS[current_status]


def transition_order(
    current_status: OrderStatus,
    new_status: OrderStatus,
) -> OrderStatus:
    if not can_transition(current_status, new_status):
        raise ValueError(
            f"Invalid order transition: "
            f"{current_status.value} -> {new_status.value}"
        )

    return new_status
