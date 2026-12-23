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
                "SELECT u.id, p.city, p.allergens, p.diet from twiggy.users u \
                JOIN twiggy.profiles p ON \
                    u.id = p.id \
                WHERE email = $1", token["email"]
            )
            if user is None:
                raise HTTPException(
                    status_code = 401,
                    detail = "Could not validate user"
                )
            restaurant = await conn.fetchrow(
                "SELECT r.is_open, r.city, d.allergens, d.veg_type, d.jain_friendly from twiggy.restaurants r \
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
                "INSERT INTO twiggy.cart (user_id, dish_id, quantity) \
                VALUES($1, $2, $3) \
                ON CONFLICT (user_id, dish_id) \
                DO UPDATE SET quantity = cart.quantity + EXCLUDED.quantity \
                RETURNING quantity", user["id"], cart.dish_id, cart.quantity
            )
    return {"dish_id": cart.dish_id, "quantity": quantity}

@cart_router.get("")
async def get_cart(token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        cart = await conn.fetch(
            "SELECT c.dish_id, c.quantity FROM twiggy.cart c \
            JOIN twiggy.users u ON \
              u.id = c.user_id \
            where u.email = $1", token["email"]
        )
    return [dict(row) for row in cart]
