from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Annotated
from apis.routes.auth import get_current_user
from apis.response_model import MenuDish, SearchResponse
from apis.schema import RestaurantFilter
from core.eta import travel_minutes
from core.suitability import unsuitable_reason
from database_config.database import get_pool

restaurant_router = APIRouter(tags = ["restaurant"])

@restaurant_router.get(
    "",
    operation_id = "search_restaurants",
    response_model = SearchResponse,
    summary = "Find dishes the user can order, grouped by restaurant",
    description = (
        "Start here when the user wants food. Returns open restaurants in the user's city with their matching dishes. "
        "Dishes that break the user's allergens or diet are already left out. All filters are optional; combine them. "
        "Filters: name = part of a dish or restaurant name, always use it when the user names one (biryani, fried rice, Spice House); cuisine; diet (only to narrow further, e.g. a nonveg user asking for veg food); "
        "price = maximum price of one dish in rupees; rating = minimum restaurant rating, 0 to 5; "
        "eta = maximum delivery time in minutes; min_spice = minimum spice level, 0 to 5 (use 3 or more for 'spicy'). "
        "If nothing matches, relax a filter and tell the user. "
        "`left_out` counts matching dishes that were hidden, with the reason. If what the user asked for is there, tell them that reason. "
        "Shows the 10 best rated restaurants with at most 5 dishes each. If total_matches is higher, use get_menu to see the rest. "
        "`budget` in the result is the user's usual limit for a whole order. Follow it only if they did not mention a price."
    )
)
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
                AND ($6::text IS NULL OR d.name ILIKE '%' || $6 || '%' OR r.name ILIKE '%' || $6 || '%') \
            ORDER BY r.rating DESC, r.id, d.rating DESC, d.id",
            user["city"], filters.cuisine, filters.price, filters.rating, filters.min_spice, filters.name
        )
    restaurants = {}
    left_out = {}
    for row in rows:
        eta = row["prep_minutes"] + travel_minutes(row["city"], row["lat"], row["lng"])
        if filters.eta and filters.eta < eta:
            continue
        reason = unsuitable_reason(user, row)
        if reason:
            left_out[reason] = left_out.get(reason, 0) + 1
            continue
        if filters.diet and unsuitable_reason({"diet": filters.diet, "allergens": []}, row):
            continue
        restaurant = restaurants.setdefault(row["restaurant_id"], {
            "restaurant_id": row["restaurant_id"], "name": row["restaurant_name"],
            "cuisine": row["cuisine"], "rating": row["restaurant_rating"], "dishes": [], "total_matches": 0
        })
        restaurant["total_matches"] += 1
        if len(restaurant["dishes"]) < 5:
            restaurant["dishes"].append({
                "dish_id": row["dish_id"], "name": row["name"], "price": row["price"],
                "spice_level": row["spice_level"], "rating": row["rating"], "eta_minutes": eta
            })
    note = None
    if left_out and not restaurants:
        note = "These dishes exist but are not safe for this user. Tell them the reason, then search for something similar."
    elif not restaurants:
        note = f"Nothing in {user['city']} matches. Tell the user it is not available, then search again with fewer filters and offer the closest dish."
    return {
        "budget": user["budget"],
        "left_out": left_out,
        "note": note,
        "restaurants": list(restaurants.values())[:10]
    }

@restaurant_router.get(
    "/{restaurant_id}/menu",
    operation_id = "get_menu",
    response_model = list[MenuDish],
    summary = "Get every dish of one restaurant",
    description = (
        "Use this to see a restaurant's full menu, or to explain why a dish is not suitable. "
        "restaurant_id looks like R001 and comes from search_restaurants. "
        "If `unsuitable_reason` is not null, the dish breaks the user's allergens or diet: do not offer it, "
        "tell the user the reason and suggest another dish. Prices are in rupees, spice_level is 0 to 5."
    )
)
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
