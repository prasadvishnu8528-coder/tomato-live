from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.enums import OrderStatus, PaymentStatus, Role
from app.models.menu_item import MenuItem
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.payment import Payment
from app.models.restaurant import Restaurant
from app.models.rider import Rider
from app.models.user import User
from app.services.order_state_machine import transition_order


async def change_order_status(
    session: AsyncSession,
    order_id: int,
    new_status: OrderStatus,
    actor: User,
) -> Order:

    try:
        # 1. Fetch order and lock its database row.
        result = await session.execute(
            select(Order).where(Order.id == order_id).with_for_update()
        )
        order = result.scalar_one_or_none()

        if order is None:
            raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

        # 2. Verify permissions and ownership.
        if actor.role == Role.ADMIN:
            if (
                order.status == OrderStatus.PENDING_PAYMENT
                and new_status == OrderStatus.PLACED
            ):
                raise AppError(
                    409,
                    "PAYMENT_REQUIRED",
                    "An order cannot be placed by admin without successful payment.",
                )

        elif actor.role == Role.CUSTOMER:
            if order.customer_id != actor.id:
                raise AppError(403, "FORBIDDEN", "This is not your order")

            if new_status != OrderStatus.CANCELLED:
                raise AppError(
                    403,
                    "FORBIDDEN",
                    "Customers can only cancel orders",
                )

            if order.status not in {
                OrderStatus.PENDING_PAYMENT,
                OrderStatus.PLACED,
            }:
                raise AppError(
                    409,
                    "CANCELLATION_NOT_ALLOWED",
                    "Order cannot be cancelled now",
                )

        elif actor.role == Role.RESTAURANT:
            restaurant_result = await session.execute(
                select(Restaurant.id).where(
                    Restaurant.id == order.restaurant_id,
                    Restaurant.owner_id == actor.id,
                )
            )

            if restaurant_result.scalar_one_or_none() is None:
                raise AppError(
                    403,
                    "FORBIDDEN",
                    "You do not own this restaurant",
                )

            if new_status not in {
                OrderStatus.ACCEPTED,
                OrderStatus.PREPARING,
                OrderStatus.READY,
                OrderStatus.CANCELLED,
            }:
                raise AppError(
                    403,
                    "FORBIDDEN",
                    "Restaurant cannot perform this transition",
                )

        elif actor.role == Role.RIDER:
            rider_result = await session.execute(
                select(Rider.id).where(
                    Rider.id == order.rider_id,
                    Rider.user_id == actor.id,
                )
            )

            if rider_result.scalar_one_or_none() is None:
                raise AppError(
                    403,
                    "FORBIDDEN",
                    "This order is not assigned to you",
                )

            if new_status not in {
                OrderStatus.PICKED_UP,
                OrderStatus.DELIVERED,
            }:
                raise AppError(
                    403,
                    "FORBIDDEN",
                    "Rider cannot perform this transition",
                )

        else:
            raise AppError(
                403,
                "FORBIDDEN",
                "You cannot update this order",
            )
        # Prevent cancellation of paid orders until refunds are supported.
        if new_status == OrderStatus.CANCELLED:
            payment_result = await session.execute(
                select(Payment.status).where(
                    Payment.order_id == order.id,
                    Payment.status == PaymentStatus.SUCCEEDED,
                ).with_for_update()
            )

            if payment_result.scalar_one_or_none() is not None:
                raise AppError(
                    409,
                    "REFUND_REQUIRED",
                    "This order has a successful payment. Cancellation is blocked until a refund can be processed.",
                )
        # 3. Validate the state machine.
        try:
            transition_order(order.status, new_status)
        except ValueError as exc:
            raise AppError(
                409,
                "INVALID_ORDER_TRANSITION",
                str(exc),
            ) from exc

        # 4. Release rider capacity when delivered or cancelled.
        if (
            new_status
            in {
                OrderStatus.DELIVERED,
                OrderStatus.CANCELLED,
            }
            and order.rider_id is not None
        ):
            rider_result = await session.execute(
                select(Rider).where(Rider.id == order.rider_id).with_for_update()
            )

            rider = rider_result.scalar_one_or_none()

            if rider is None:
                raise AppError(
                    409,
                    "RIDER_NOT_FOUND",
                    "Assigned rider does not exist",
                )

            if rider.active_orders <= 0:
                raise AppError(
                    409,
                    "RIDER_CAPACITY_INCONSISTENT",
                    "Rider active order count is already zero",
                )

            rider.active_orders -= 1

        # 5. Update order and commit everything together.
        order.status = new_status

        await session.commit()
        await session.refresh(order)

        return order

    except Exception:
        await session.rollback()
        raise


async def create_order(
    session: AsyncSession,
    payload,
    customer: User,
    idempotency_key: str | None = None,
) -> Order:
    import hashlib
    import json

    from sqlalchemy.exc import IntegrityError

    # Read now: a rollback expires the object and it cannot be lazy-loaded.
    customer_id = customer.id

    # Support both Pydantic models and SimpleNamespace test objects.
    if hasattr(payload, "model_dump"):
        request_data = payload.model_dump(mode="json")
    else:
        request_data = vars(payload)

    canonical_request = json.dumps(
        request_data,
        sort_keys=True,
        separators=(",", ":"),
        default=lambda obj: vars(obj) if hasattr(obj, "__dict__") else str(obj),
    )

    request_hash = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()

    # Check idempotency key if supplied.
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()

        if not 8 <= len(idempotency_key) <= 128:
            raise AppError(
                422,
                "INVALID_IDEMPOTENCY_KEY",
                "Idempotency key must contain 8 to 128 characters",
            )

        existing_result = await session.execute(
            select(Order).where(
                Order.customer_id == customer_id,
                Order.idempotency_key == idempotency_key,
            )
        )
        existing_order = existing_result.scalar_one_or_none()

        if existing_order is not None:
            if existing_order.request_hash != request_hash:
                raise AppError(
                    409,
                    "IDEMPOTENCY_KEY_REUSED",
                    "This key was already used with a different request",
                )
            return existing_order

    try:
        # Validate restaurant.
        restaurant_result = await session.execute(
            select(Restaurant).where(Restaurant.id == payload.restaurant_id)
        )
        restaurant = restaurant_result.scalar_one_or_none()

        if restaurant is None:
            raise AppError(
                404,
                "RESTAURANT_NOT_FOUND",
                "Restaurant not found",
            )

        if not restaurant.is_open:
            raise AppError(
                409,
                "RESTAURANT_CLOSED",
                "Restaurant is currently closed",
            )

        # Validate menu items.
        item_ids = [item.menu_item_id for item in payload.items]

        if len(item_ids) != len(set(item_ids)):
            raise AppError(
                422,
                "DUPLICATE_MENU_ITEMS",
                "Each menu item should appear only once",
            )

        menu_result = await session.execute(
            select(MenuItem).where(
                MenuItem.id.in_(item_ids),
                MenuItem.restaurant_id == restaurant.id,
                MenuItem.is_available.is_(True),
            )
        )

        menu_items = {item.id: item for item in menu_result.scalars().all()}

        if len(menu_items) != len(item_ids):
            raise AppError(
                422,
                "INVALID_MENU_ITEM",
                "One or more menu items are unavailable or do not belong to this restaurant",
            )

        # Calculate total amount.
        total_amount = sum(
            menu_items[item.menu_item_id].price_paise * item.quantity
            for item in payload.items
        )

        # Create order.
        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=total_amount,
            delivery_address=payload.delivery_address,
            delivery_latitude=payload.delivery_latitude,
            delivery_longitude=payload.delivery_longitude,
            idempotency_key=idempotency_key,
            request_hash=request_hash if idempotency_key else None,
        )

        session.add(order)
        await session.flush()

        # Create order items.
        for requested_item in payload.items:
            menu_item = menu_items[requested_item.menu_item_id]

            session.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=menu_item.id,
                    item_name=menu_item.name,
                    quantity=requested_item.quantity,
                    unit_price_paise=menu_item.price_paise,
                )
            )

        await session.commit()
        await session.refresh(order)

        return order

    except IntegrityError:
        await session.rollback()

        if idempotency_key is not None:
            existing_result = await session.execute(
                select(Order).where(
                    Order.customer_id == customer_id,
                    Order.idempotency_key == idempotency_key,
                )
            )
            existing_order = existing_result.scalar_one_or_none()

            if existing_order is not None:
                if existing_order.request_hash != request_hash:
                    raise AppError(
                        409,
                        "IDEMPOTENCY_KEY_REUSED",
                        "This key was already used with a different request",
                    )

                return existing_order

        raise

    except Exception:
        await session.rollback()
        raise
