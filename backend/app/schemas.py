from typing import Literal
from pydantic import BaseModel, Field

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(default="Twiggy User", min_length=1, max_length=120)
    city: str = Field(default="Bengaluru", min_length=2, max_length=80)
    address: str = Field(default="Central City", min_length=2, max_length=300)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, gt=0, le=50000)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    address: str | None = Field(default=None, min_length=2, max_length=300)
    diet: DietType | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, gt=0, le=50000)


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, gt=0, le=50000)


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)
    extra_allergens: list[str] = Field(default_factory=list)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=20)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = Field(default=False, strict=True)
