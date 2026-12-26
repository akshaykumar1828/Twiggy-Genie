"""Structured MCP results. Domain failures use the protocol's isError flag."""
from pydantic import BaseModel


class Dish(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    eta_minutes: int
    rating: float


class MenuDish(Dish):
    eligible: bool
    restriction_reason: str | None


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str


class Match(Restaurant):
    price_band: int
    matching_dishes: list[Dish]


class Search(BaseModel):
    city: str
    count: int
    restaurants: list[Match]


class Menu(BaseModel):
    restaurant: Restaurant
    dish_count: int
    dishes: list[MenuDish]


class Line(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartLine(Line):
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]


class Totals(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: int


class Cart(Totals):
    items: list[CartLine]
    requires_high_value_confirm: bool
    is_open: bool
    restaurant_city: str | None = None
    restaurant_lat: float | None = None
    restaurant_lng: float | None = None
    distance_km: float | None = None


class Preview(BaseModel):
    confirmation_id: str
    expires_at: str
    requires_high_value_confirm: bool
    high_value_threshold: int
    delivery_address: str
    cart: Cart


class Event(BaseModel):
    status: str
    note: str | None
    timestamp: str


class Order(Totals):
    order_id: str
    status: str
    history: list[Event]
    items: list[Line]
    delivery_address: str
    created_at: str


class History(BaseModel):
    orders: list[Order]
