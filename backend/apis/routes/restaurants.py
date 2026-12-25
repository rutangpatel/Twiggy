from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Annotated
from apis.routes.auth import get_current_user
from apis.schema import RestaurantFilter
from core.eta import travel_minutes
from core.suitability import unsuitable_reason
from database_config.database import get_pool

restaurant_router = APIRouter(tags = ["restaurant"])

@restaurant_router.get("")
async def search_restaurants(filters: Annotated[RestaurantFilter, Query()], token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        user = await conn.fetchrow(
            "SELECT city, diet, allergens, budget FROM twiggy.profiles WHERE id = $1", token["user_id"]
        )

        if user is None:
            raise HTTPException(status_code = 401, detail = "Could not validate user")
        rows = await conn.fetch(
            "SELECT r.id AS restaurant_id, r.name AS restaurant_name, r.cuisine, r.city, r.lat, r.lng, \
                r.rating AS restaurant_rating, d.id AS dish_id, d.name, d.veg_type, d.jain_friendly, \
                d.spice_level, d.allergens, d.price, d.prep_minutes, d.rating \
            FROM twiggy.restaurants r \
            JOIN twiggy.dishes d ON d.restaurant_id = r.id \
            WHERE r.city = $1 AND r.is_open \
                AND ($2::text IS NULL OR r.cuisine = $2)\
                AND ($3::int IS NULL OR d.price <= $3)\
                AND ($4::float8 IS NULL OR r.rating >= $4) \
                AND ($5::int IS NULL OR d.spice_level >= $5) \
            ORDER BY r.rating DESC, r.id, d.rating DESC, d.id",
            user["city"], filters.cuisine, filters.price, filters.rating, filters.min_spice
        )
    restaurants = {}
    for row in rows:
        eta = row["prep_minutes"] + travel_minutes(row["city"], row["lat"], row["lng"])
        if filters.eta and filters.eta < eta:
            continue
        if unsuitable_reason(user, row):
            continue
        if filters.diet and unsuitable_reason({"diet": filters.diet, "allergens": []}, row):
            continue
        restaurant = restaurants.setdefault(row["restaurant_id"], {
            "restaurant_id": row["restaurant_id"], "name": row["restaurant_name"],
            "cuisine": row["cuisine"], "rating": row["restaurant_rating"], "dishes": []
        })

        restaurant["dishes"].append({
            "dish_id": row["dish_id"], "name": row["name"], "price": row["price"],
            "spice_level": row["spice_level"], "rating": row["rating"], "eta_minutes": eta
        })
    return {"budget": user["budget"], "restaurants": list(restaurants.values())}

@restaurant_router.get("/{restaurant_id}/menu")
async def get_menu(restaurant_id: str, token = Depends(get_current_user)):
    async with get_pool().acquire() as conn:
        user = await conn.fetchrow(
            "SELECT diet, allergens FROM twiggy.profiles \
            WHERE id = $1", token["user_id"]
        )

        rows = await conn.fetch(
            "SELECT id AS dish_id, name, veg_type, jain_friendly, spice_level, \
                allergens, price, prep_minutes, rating \
            FROM twiggy.dishes WHERE restaurant_id = $1 ORDER BY id", restaurant_id
        )
    if user is None:
        raise HTTPException(
            status_code = 401,
            detail = "Could not validate user"
        )
    if not rows:
        raise HTTPException(
            status_code = 404,
            detail = "Restaurant not found"
        )
    return [{**dict(row), "unsuitable_reason": unsuitable_reason(user, row)} for row in rows]
