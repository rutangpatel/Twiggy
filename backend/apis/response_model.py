from datetime import datetime
from uuid import UUID
from typing_extensions import Literal
from pydantic import BaseModel
from apis.schema import Allergen, Cuisine

OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]

class DishMatch(BaseModel):
    dish_id: str
    name: str
    price: int
    spice_level: int
    rating: float
    eta_minutes: int

class RestaurantMatch(BaseModel):
    restaurant_id: str
    name: str
    cuisine: Cuisine
    rating: float
    dishes: list[DishMatch]
    total_matches: int

class SearchResponse(BaseModel):
    budget: int
    left_out: dict[str, int]
    note: str | None
    restaurants: list[RestaurantMatch]

class MenuDish(BaseModel):
    dish_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[Allergen]
    price: int
    prep_minutes: int
    rating: float
    unsuitable_reason: str | None

class CartItem(BaseModel):
    restaurant_id: str
    restaurant_name: str
    dish_id: str
    dish_name: str
    quantity: int

class CartClearedResponse(BaseModel):
    cart: str

class CartRemovedResponse(BaseModel):
    removed: str

class PreviewDish(BaseModel):
    dish_id: str
    restaurant_id: str
    quantity: int
    name: str
    price: int
    prep_minutes: int
    restaurant_name: str

class PreviewResponse(BaseModel):
    confirmation_id: UUID
    expires_at: datetime
    dishes: list[PreviewDish]
    total: int
    eta_minutes: int
    budget: int
    over_budget: bool

class PlacedOrderResponse(BaseModel):
    order_id: int
    status: OrderStatus
    total: int
    still_in_cart: list[str]

class TrackOrderResponse(BaseModel):
    order_id: int
    status: OrderStatus
    eta_minutes: int

class CancelOrderResponse(BaseModel):
    order_id: int
    status: OrderStatus
