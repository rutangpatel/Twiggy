import json
from fastapi import APIRouter, Depends, HTTPException
from apis.routes.auth import get_current_user
from apis.schema import Order, PlaceOrder
from database_config.database import get_pool
from core.eta import travel_minutes
from core.simulator import advance_orders

order_router = APIRouter(tags = ["order"])

@order_router.post("/preview")
async def order_preview(order: Order, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            budget = await conn.fetchval(
                "SELECT budget FROM twiggy.profiles WHERE id = $1 FOR UPDATE", token["user_id"]
            )
            rows = await conn.fetch(
                "SELECT c.dish_id, c.restaurant_id, c.quantity, d.name, d.price, \
                    d.prep_minutes, r.name AS restaurant_name \
                FROM twiggy.cart c \
                JOIN twiggy.dishes d ON d.id = c.dish_id \
                JOIN twiggy.restaurants r ON r.id = c.restaurant_id \
                WHERE c.user_id = $1 AND c.restaurant_id = $2 \
                ORDER BY c.restaurant_id, c.dish_id", token["user_id"], order.restaurant_id
            )

            if not rows:
                raise HTTPException(
                    status_code = 400,
                    detail = "Cart is empty"
                )

            dishes = [dict(row) for row in rows]
            total = sum(dish["quantity"] * dish["price"] for dish in dishes)

            if order.max_total is not None and total > order.max_total:
                raise HTTPException(
                    status_code = 409,
                    detail = f"Total ₹{total} is over your limit of ₹{order.max_total}"
                )

            restaurant = await conn.fetchrow(
                "SELECT city, lat, lng FROM twiggy.restaurants WHERE id = $1", order.restaurant_id
            )
            prep = max(dish["prep_minutes"] for dish in dishes)
            travel = travel_minutes(restaurant["city"], restaurant["lat"], restaurant["lng"])

            await conn.execute(
                "UPDATE twiggy.confirmation SET expires_at = now() \
                WHERE user_id = $1 AND restaurant_id = $2 AND expires_at > now()", token["user_id"], order.restaurant_id
            )

            confirmation = await conn.fetchrow(
                "INSERT INTO twiggy.confirmation (user_id, restaurant_id, dishes, total, prep_minutes, travel_minutes) \
                VALUES($1, $2, $3, $4, $5, $6) RETURNING id, expires_at", token["user_id"], order.restaurant_id, json.dumps(dishes), total, prep, travel
            )
    return {
        "confirmation_id": confirmation["id"],
        "expires_at": confirmation["expires_at"],
        "dishes": dishes,
        "total": total,
        "eta_minutes": prep + travel,
        "budget": budget,
        "over_budget": total > budget
    }

@order_router.post("")
async def order_creation(order: PlaceOrder, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT id FROM twiggy.profiles WHERE id = $1 FOR UPDATE", token["user_id"]
            )
            confirmation = await conn.fetchrow(
                "SELECT restaurant_id, dishes, total, expires_at > clock_timestamp() AS is_valid \
                FROM twiggy.confirmation \
                WHERE id = $1 AND user_id = $2", order.confirmation_id, token["user_id"]
            )
            if confirmation is None:
                raise HTTPException(
                    status_code = 404,
                    detail = "Confirmation not found"
                )
            existing = await conn.fetchrow(
                "SELECT id AS order_id, status, total FROM twiggy.orders \
                WHERE confirmation_id = $1", order.confirmation_id
            )
            if existing:
                return dict(existing)

            if not confirmation["is_valid"]:
                raise HTTPException(
                    status_code = 409,
                    detail = "Confirmation expired, preview again"
                )

            if confirmation["total"] > 2000 and not order.confirm_above_2000:
                raise HTTPException(
                    status_code = 409,
                    detail = f"Total is ₹{confirmation['total']}, above ₹2000. Ask the user to confirm again."
                )

            removed = await conn.fetch(
                "DELETE FROM twiggy.cart WHERE user_id = $1 AND restaurant_id = $2 \
                RETURNING dish_id, quantity", token["user_id"], confirmation["restaurant_id"]
            )
            in_cart = {row["dish_id"]: row["quantity"] for row in removed}
            previewed = {dish["dish_id"]: dish["quantity"] for dish in json.loads(confirmation["dishes"])}
            if in_cart != previewed:
                raise HTTPException(
                    status_code = 409,
                    detail = "Cart changed, preview again"
                )

            final_order = await conn.fetchrow(
                "INSERT INTO twiggy.orders (user_id, restaurant_id, dishes, total, confirmation_id) \
                VALUES ($1, $2, $3, $4, $5) RETURNING id AS order_id, status, total",
                token["user_id"], confirmation["restaurant_id"], confirmation["dishes"],
                confirmation["total"], order.confirmation_id
            )
    return dict(final_order)

@order_router.get("/{order_id}")
async def get_status(order_id: int, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        await advance_orders(conn, token["user_id"])
        status = await conn.fetchrow(
            "SELECT o.id AS order_id, o.status, c.prep_minutes + c.travel_minutes AS eta_minutes \
            FROM twiggy.orders o \
            JOIN twiggy.confirmation c ON c.id = o.confirmation_id \
            WHERE o.user_id = $1 AND o.id = $2", token["user_id"], order_id
        )
        if not status:
            raise HTTPException(
                status_code = 404,
                detail = "No order of this order id"
            )
    return dict(status)

@order_router.post("/{order_id}/cancel")
async def cancel_order(order_id: int, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await advance_orders(conn, token["user_id"])
            cancelled = await conn.fetchrow(
                "UPDATE twiggy.orders \
                SET status = 'CANCELLED' \
                WHERE user_id = $1 AND id = $2 AND status IN ('PLACED', 'ACCEPTED', 'PREPARING') \
                RETURNING id AS order_id, status", token["user_id"], order_id
            )
            if cancelled:
                return dict(cancelled)
            status = await conn.fetchval(
                "SELECT status FROM twiggy.orders \
                WHERE user_id = $1 AND id = $2", token["user_id"], order_id
            )
        if status is None:
            raise HTTPException(status_code = 404, detail = "Order doesn't exist")
        raise HTTPException(status_code = 409, detail = f"Order is already {status}")
