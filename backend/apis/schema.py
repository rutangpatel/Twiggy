from typing_extensions import Literal
from pydantic import BaseModel, EmailStr, Field

Diet = Literal["veg", "nonveg", "jain", "eggetarian"]
Allergen = Literal["egg", "soy", "tree_nut", "gluten", "shellfish", "peanut", "dairy"]

class ProfileBase(BaseModel):
    diet: Diet
    allergens: list[Allergen]
    city: str

class ProfileUpdate(BaseModel):
    name: str
    address: str
    budget: int = Field(gt = 0)

class SignupModel(ProfileUpdate):
    email: EmailStr
    password: str = Field(min_length = 8, max_length = 128)

class EvalTokenRequest(ProfileBase):
    budget: int = Field(gt = 0)

class LoginModel(BaseModel):
    email: EmailStr
    password: str
