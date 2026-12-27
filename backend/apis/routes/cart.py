from apis.response_model import CartClearedResponse, CartItem, CartRemovedResponse
from apis.schema import Cart
from apis.routes.auth import get_current_user
from core.suitability import unsuitable_reason
from database_config.database import get_pool
from fastapi import APIRouter, Depends, HTTPException

cart_router = APIRouter(tags = ["cart"])

@cart_router.post(
    "",
    operation_id = "add_to_cart",
    response_model = Cart,
    summary = "Add a dish to the user's cart",
    description = (
        "dish_id looks like D0001 and comes from search_restaurants or get_menu. "
        "quantity is how many to ADD: if the dish is already in the cart, it is added to the current quantity. "
        "To set an exact quantity instead, use update_cart. "
        "The result shows the new quantity in the cart. "
        "Refused if the dish has the user's allergen, breaks their diet, is in another city or the restaurant is closed. "
        "If refused, do not retry the same dish: tell the user the reason and suggest another one."
    )
)
async def add_to_cart(cart: Cart, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        async with conn.transaction():

            user = await conn.fetchrow(
                "SELECT city, allergens, diet from twiggy.profiles \
                WHERE id = $1", token["user_id"]
            )
            if user is None:
                raise HTTPException(
                    status_code = 401,
                    detail = "Could not validate user"
                )

            restaurant = await conn.fetchrow(
                "SELECT r.id, r.is_open, r.city, d.allergens, d.veg_type, d.jain_friendly from twiggy.restaurants r \
                JOIN twiggy.dishes d ON \
                  d.restaurant_id = r.id \
                WHERE d.id = $1", cart.dish_id
            )

            if restaurant is None:
                raise HTTPException(
                    status_code = 404,
                    detail = "Dish not found"
                )
            if user["city"] != restaurant["city"]:
                raise HTTPException(
                    status_code = 400,
                    detail = "Restaurant not in same city"
                )
            if not restaurant["is_open"]:
                raise HTTPException(
                    status_code = 409,
                    detail = "Restaurant is closed"
                )

            reason = unsuitable_reason(user, restaurant)
            if reason:
                raise HTTPException(
                    status_code = 409,
                    detail = reason
                )

            quantity = await conn.fetchval(
                "INSERT INTO twiggy.cart (user_id, dish_id, quantity, restaurant_id) \
                VALUES($1, $2, $3, $4) \
                ON CONFLICT (user_id, dish_id) \
                DO UPDATE SET quantity = cart.quantity + EXCLUDED.quantity \
                WHERE cart.quantity + EXCLUDED.quantity <= 50 \
                RETURNING quantity", token["user_id"], cart.dish_id, cart.quantity, restaurant["id"]
            )
            if quantity is None:
                raise HTTPException(
                    status_code = 409,
                    detail = "You can order at most 50 of one dish"
                )
    return {"dish_id": cart.dish_id, "quantity": quantity}

@cart_router.get(
    "",
    operation_id = "view_cart",
    response_model = list[CartItem],
    summary = "See what is in the user's cart",
    description = (
        "Returns each dish with its dish_id, quantity and restaurant_id. An empty list means the cart is empty. "
        "Use it to check quantities and to get the restaurant_id for preview_order. "
        "It shows no prices: use preview_order for the total."
    )
)
async def get_cart(token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        cart = await conn.fetch(
            "SELECT r.id AS restaurant_id, r.name AS restaurant_name, c.dish_id, d.name AS dish_name, c.quantity FROM twiggy.cart c \
            JOIN twiggy.restaurants r ON \
              r.id = c.restaurant_id \
            JOIN twiggy.dishes d ON \
              d.id = c.dish_id \
            where c.user_id = $1 \
            ORDER BY c.restaurant_id", token["user_id"]
        )
    return [dict(row) for row in cart]

@cart_router.patch(
    "",
    operation_id = "update_cart",
    response_model = Cart,
    summary = "Set the exact quantity of a dish already in the cart",
    description = (
        "Use this for requests like 'make it two' or 'one less'. "
        "quantity is the NEW total for that dish, not the change: to go from 3 to 2, send 2. It must be at least 1. "
        "To remove the dish completely, use remove_from_cart. "
        "Fails if the dish is not in the cart; use add_to_cart for a new dish."
    )
)
async def update_cart(cart: Cart, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        quantity = await conn.fetchval(
            "UPDATE twiggy.cart SET quantity = $3 \
            WHERE user_id = $1  AND dish_id = $2 \
            RETURNING quantity", token["user_id"], cart.dish_id, cart.quantity
        )
        if quantity is None:
            raise HTTPException(status_code = 404, detail = "Dish not in cart")
    return {"dish_id": cart.dish_id, "quantity": quantity}

@cart_router.delete(
    "",
    operation_id = "clear_cart",
    response_model = CartClearedResponse,
    summary = "Remove everything from the cart",
    description = (
        "Use this only when the user clearly asks to empty the cart or start over. "
        "It removes the dishes of every restaurant and cannot be undone. "
        "To remove one dish, use remove_from_cart."
    )
)
async def clear_cart(token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        await conn.execute(
            "DELETE FROM twiggy.cart c \
            WHERE c.user_id = $1", token["user_id"]
        )
    return {"cart":"cleared"}

@cart_router.delete(
    "/{dish_id}",
    operation_id = "remove_from_cart",
    response_model = CartRemovedResponse,
    summary = "Remove one dish from the cart",
    description = (
        "Removes the dish completely, whatever its quantity. dish_id comes from view_cart. "
        "To swap a dish, first find a suitable replacement, then remove the old dish and add the new one. "
        "To only lower the quantity, use update_cart."
    )
)
async def remove_from_cart(dish_id: str, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        removed = await conn.fetchval(
            "DELETE FROM twiggy.cart \
            WHERE user_id = $1 and dish_id = $2 \
            RETURNING dish_id", token["user_id"], dish_id
        )

    if removed is None:
        raise HTTPException(
            status_code = 404,
            detail = "Dish not in cart"
        )
    return {"removed": removed}
