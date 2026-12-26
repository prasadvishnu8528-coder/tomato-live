import pytest

from app.models.enums import OrderStatus
from app.services.order_state_machine import (
    can_transition,
    transition_order,
)


def test_valid_transition():
    result = transition_order(
        OrderStatus.PLACED,
        OrderStatus.ACCEPTED,
    )

    assert result == OrderStatus.ACCEPTED


def test_invalid_transition():
    with pytest.raises(ValueError):
        transition_order(
            OrderStatus.PLACED,
            OrderStatus.DELIVERED,
        )


def test_delivered_order_is_terminal():
    assert not can_transition(
        OrderStatus.DELIVERED,
        OrderStatus.CANCELLED,
    )


def test_cancelled_order_is_terminal():
    assert not can_transition(
        OrderStatus.CANCELLED,
        OrderStatus.PLACED,
    )
