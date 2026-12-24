from apis.schema import Cart
from apis.routes.auth import get_current_user
from database_config.database import get_pool
from fastapi import APIRouter, Depends, HTTPException

cart_router = APIRouter(tags = ["cart"])

@cart_router.post("")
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
            unsafe = set(user["allergens"]) & set(restaurant["allergens"])
            if unsafe:
                raise HTTPException(
                    status_code = 409,
                    detail = f"Dish contains your allergens: {', '.join(sorted(unsafe))}"
                )

            allowed = {
                "veg": restaurant["veg_type"] == "veg",
                "jain": restaurant["jain_friendly"],
                "eggetarian": restaurant["veg_type"] in ("veg", "egg"),
                "nonveg": True
            }

            if not allowed[user["diet"]]:
                raise HTTPException(
                    status_code = 409,
                    detail = f"Dish does not match your {user['diet']} diet"
                )

            quantity = await conn.fetchval(
                "INSERT INTO twiggy.cart (user_id, dish_id, quantity, restaurant_id) \
                VALUES($1, $2, $3, $4) \
                ON CONFLICT (user_id, dish_id) \
                DO UPDATE SET quantity = cart.quantity + EXCLUDED.quantity \
                RETURNING quantity", token["user_id"], cart.dish_id, cart.quantity, restaurant["id"]
            )
    return {"dish_id": cart.dish_id, "quantity": quantity}

@cart_router.get("")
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

@cart_router.patch("")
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

@cart_router.delete("")
async def clear_cart(token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        await conn.execute(
            "DELETE FROM twiggy.cart c \
            WHERE c.user_id = $1", token["user_id"]
        )
    return {"cart":"cleared"}

@cart_router.delete("/{dish_id}")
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
