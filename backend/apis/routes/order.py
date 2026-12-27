import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from apis.routes.auth import get_current_user
from apis.response_model import CancelOrderResponse, PlacedOrderResponse, PreviewResponse, TrackOrderResponse
from apis.schema import Order, PlaceOrder
from database_config.database import get_pool
from core.eta import travel_minutes
from core.simulator import advance_orders

order_router = APIRouter(tags = ["order"])

async def still_in_cart(conn, user_id):
    rows = await conn.fetch(
        "SELECT r.id, r.name, string_agg(c.quantity || ' x ' || d.name, ', ' ORDER BY d.id) AS dishes \
        FROM twiggy.cart c \
        JOIN twiggy.restaurants r ON r.id = c.restaurant_id \
        JOIN twiggy.dishes d ON d.id = c.dish_id \
        WHERE c.user_id = $1 GROUP BY r.id, r.name ORDER BY r.id", user_id
    )
    return [f"{row['name']} ({row['id']}): {row['dishes']}" for row in rows]

@order_router.post(
    "/preview",
    operation_id = "preview_order",
    response_model = PreviewResponse,
    summary = "Show the final order and get a confirmation_id",
    description = (
        "Always call this before place_order. It does not place an order. "
        "restaurant_id is optional when all cart dishes are from one restaurant. "
        "If the cart has several restaurants it is required: preview and place each one separately. "
        "If the user gave a price limit for the order, always pass it as max_total (rupees). "
        "Then show the user the dishes, total and eta_minutes, and WAIT for a clear yes. "
        "If over_budget is true, mention that it is above their usual budget. "
        "The confirmation_id expires after 10 minutes, and stops working if the cart changes or a newer preview is made."
    )
)
async def order_preview(order: Order = Order(), token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            budget = await conn.fetchval(
                "SELECT budget FROM twiggy.profiles WHERE id = $1 FOR UPDATE", token["user_id"]
            )
            restaurant_id = order.restaurant_id
            if restaurant_id is None:
                in_cart = await conn.fetch(
                    "SELECT DISTINCT r.id, r.name FROM twiggy.cart c \
                    JOIN twiggy.restaurants r ON r.id = c.restaurant_id \
                    WHERE c.user_id = $1 ORDER BY r.id", token["user_id"]
                )
                if not in_cart:
                    raise HTTPException(
                        status_code = 400,
                        detail = "Cart is empty"
                    )
                if len(in_cart) > 1:
                    names = ", ".join(f"{row['id']} ({row['name']})" for row in in_cart)
                    raise HTTPException(
                        status_code = 409,
                        detail = f"Your cart has several restaurants: {names}. Preview one at a time using restaurant_id"
                    )
                restaurant_id = in_cart[0]["id"]

            rows = await conn.fetch(
                "SELECT c.dish_id, c.restaurant_id, c.quantity, d.name, d.price, \
                    d.prep_minutes, r.name AS restaurant_name \
                FROM twiggy.cart c \
                JOIN twiggy.dishes d ON d.id = c.dish_id \
                JOIN twiggy.restaurants r ON r.id = c.restaurant_id \
                WHERE c.user_id = $1 AND c.restaurant_id = $2 \
                ORDER BY c.restaurant_id, c.dish_id", token["user_id"], restaurant_id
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
                "SELECT city, lat, lng FROM twiggy.restaurants WHERE id = $1", restaurant_id
            )
            prep = max(dish["prep_minutes"] for dish in dishes)
            travel = travel_minutes(restaurant["city"], restaurant["lat"], restaurant["lng"])

            await conn.execute(
                "UPDATE twiggy.confirmation SET expires_at = now() \
                WHERE user_id = $1 AND restaurant_id = $2 AND expires_at > now()", token["user_id"], restaurant_id
            )

            confirmation = await conn.fetchrow(
                "INSERT INTO twiggy.confirmation (user_id, restaurant_id, dishes, total, prep_minutes, travel_minutes) \
                VALUES($1, $2, $3, $4, $5, $6) RETURNING id, expires_at", token["user_id"], restaurant_id, json.dumps(dishes), total, prep, travel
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

@order_router.post(
    "",
    operation_id = "place_order",
    response_model = PlacedOrderResponse,
    summary = "Place the order after the user says yes",
    description = (
        "Call this only after the user saw the preview and clearly agreed. "
        "confirmation_id must come from preview_order; never make one up. "
        "Leave confirm_above_2000 as false. If this order plus the user's orders from the last 5 minutes is above 2000 rupees, it is refused: "
        "tell the user the total, ask them again, and only after a second yes call again with the same confirmation_id "
        "and confirm_above_2000 = true. Sending the same confirmation_id twice returns the same order, so retrying is safe. "
        "still_in_cart lists dishes from other restaurants that are NOT ordered yet. If it is not empty, "
        "name them and ask the user whether to order them too; on a yes, preview that restaurant. "
        "If it says expired or cart changed, call preview_order again and ask the user again."
    )
)
async def order_creation(order: PlaceOrder, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT id FROM twiggy.profiles WHERE id = $1 FOR UPDATE", token["user_id"]
            )
            confirmation = await conn.fetchrow(
                "SELECT restaurant_id, dishes, total, asked_again, expires_at > clock_timestamp() AS is_valid \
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
                return {**existing, "still_in_cart": await still_in_cart(conn, token["user_id"])}

            if not confirmation["is_valid"]:
                raise HTTPException(
                    status_code = 409,
                    detail = "Confirmation expired, preview again"
                )

            # Recent orders count too, so splitting across restaurants cannot skip the limit
            recent = await conn.fetchval(
                "SELECT COALESCE(SUM(total), 0) FROM twiggy.orders \
                WHERE user_id = $1 AND status <> 'CANCELLED' \
                    AND created_at > now() - interval '5 minutes'", token["user_id"]
            )
            spending = recent + confirmation["total"]
            confirmed_twice = confirmation["asked_again"] and order.confirm_above_2000
            if spending > 2000 and not confirmed_twice:
                await conn.execute(
                    "UPDATE twiggy.confirmation SET asked_again = true WHERE id = $1", order.confirmation_id
                )
                message = f"Order total is ₹{confirmation['total']}, which brings orders in the last 5 minutes to ₹{spending}, above ₹2000. Ask the user to confirm again."
                return JSONResponse(
                    status_code = 409,
                    content = {"detail": message}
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
            remaining = await still_in_cart(conn, token["user_id"])
    return {**final_order, "still_in_cart": remaining}

@order_router.get(
    "/{order_id}",
    operation_id = "track_order",
    response_model = TrackOrderResponse,
    summary = "Check the status of an order",
    description = (
        "order_id is the number returned by place_order. "
        "status is PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED. "
        "eta_minutes is the total delivery time counted from when the order was placed, not the minutes left."
    )
)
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

@order_router.post(
    "/{order_id}/cancel",
    operation_id = "cancel_order",
    response_model = CancelOrderResponse,
    summary = "Cancel an order",
    description = (
        "Call this only when the user asks to cancel. order_id is the number returned by place_order. "
        "Works while the order is PLACED, ACCEPTED or PREPARING. "
        "Refused once it is OUT_FOR_DELIVERY, DELIVERED or already CANCELLED: tell the user why. "
        "Cancelling does not put the dishes back in the cart."
    )
)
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
