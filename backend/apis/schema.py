from typing import Annotated
from uuid import UUID
from typing_extensions import Literal
from pydantic import AfterValidator, BaseModel, EmailStr, Field

Diet = Literal["veg", "nonveg", "jain", "eggetarian"]
Allergen = Literal["egg", "soy", "tree_nut", "gluten", "shellfish", "peanut", "dairy"]
Cities = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"]
Cuisine = Literal['South Indian', 'Chinese', 'Biryani', 'Street Food', 'Healthy', 'Desserts', 'North Indian', 'Seafood']
Email = Annotated[EmailStr, AfterValidator(str.lower)]

class ProfileBase(BaseModel):
    diet: Diet
    allergens: list[Allergen]
    city: Cities

class ProfileUpdate(ProfileBase):
    name: str
    address: str
    budget: int = Field(gt = 0)

class SignupModel(ProfileUpdate):
    email: Email
    password: str = Field(min_length = 8, max_length = 128)

class EvalTokenRequest(ProfileBase):
    budget: int = Field(gt = 0)

class LoginModel(BaseModel):
    email: Email
    password: str

class Cart(BaseModel):
    dish_id: str
    quantity: int = Field(gt = 0, le = 50)

class Order(BaseModel):
    restaurant_id: str | None = None
    max_total: int | None = Field(default = None, gt = 0)

class PlaceOrder(BaseModel):
    confirmation_id: UUID
    confirm_above_2000: bool = False

class RestaurantFilter(BaseModel):
    name: str | None = Field(default = None, min_length = 2, max_length = 50)
    cuisine: Cuisine | None = None
    diet: Diet | None = None
    price: int | None = Field(default = None, gt = 0)
    rating: float | None = Field(default = None, ge = 0, le = 5)
    eta: int | None = Field(default = None, gt = 0)
    min_spice: int | None = Field(default = None, ge = 0, le = 5)

class Chat(BaseModel):
    chat_id: UUID
    prompt: str = Field(min_length = 1, max_length = 2000)
