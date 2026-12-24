import logging
from genie import contracts
from contextvars import ContextVar
from typing import Annotated
from pydantic import Field

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from urllib.parse import urlsplit
from backend.app.config import get_settings

from backend.app.database import SessionLocal
from backend.app.models import User
from backend.app.services.commerce import (
    CommerceError,
    add_to_cart_service,
    cancel_order_service,
    clear_cart_service,
    get_menu_service,
    order_history_service,
    place_order_service,
    preview_order_service,
    replace_cart_item_service,
    search_restaurants_service,
    track_order_service,
    update_cart_item_service,
    view_cart_service,
)

# Populated per HTTP request by the /mcp Bearer auth middleware in main.py
current_user_id: ContextVar[str] = ContextVar("current_user_id", default="")

mcp = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", urlsplit(get_settings().public_origin).netloc],
        allowed_origins=[get_settings().public_origin],
    ),
    streamable_http_path="/",
)


def _get_user(db) -> User:
    uid = current_user_id.get()
    if not uid:
        raise CommerceError("Authentication required.", "unauthorized", 401)
    user = db.get(User, uid)
    if not user:
        raise CommerceError("Authenticated user not found.", "unauthorized", 401)
    return user


def _run(fn) -> dict:
    with SessionLocal() as db:
        try:
            user = _get_user(db)
            return fn(db, user)
        except CommerceError as exc:
            raise ValueError(f"{exc.code}: {exc.message}") from None
        except Exception as exc:
            logging.error("Commerce failure: %s", type(exc).__name__)
            raise ValueError("Commerce temporarily unavailable") from None


@mcp.tool()
def search_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    max_price: int | None = None,
    max_eta: int | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    open_only: bool = True,
    extra_allergens: list[str] | None = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    dish_terms: Annotated[list[str], Field(max_length=16)] | None = None,
) -> contracts.Search:
    """Search eligible open restaurants and dishes filtered by the user's diet, allergens, price, spice, and ETA. All dish_terms must occur in the dish name."""
    return _run(
        lambda db, user: search_restaurants_service(
            db, user, query, cuisine, city, max_price, max_eta,
            min_rating, min_spice, max_spice, open_only, extra_allergens, limit, dish_terms
        )
    )


@mcp.tool()
def get_menu(restaurant_id: str, include_restricted: bool = False) -> contracts.Menu:
    """Get the menu for a restaurant. Automatically filters out dishes violating the user's diet or allergens unless include_restricted=True."""
    return _run(lambda db, user: get_menu_service(db, user, restaurant_id, include_restricted))


@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    extra_allergens: list[str] | None = None,
) -> contracts.Cart:
    """Add a dish to the user's cart. Enforces diet, allergen, open-restaurant, and quantity guardrails in code."""
    return _run(lambda db, user: add_to_cart_service(db, user, dish_id, quantity, extra_allergens))


@mcp.tool()
def update_cart_item(dish_id: str, quantity: int) -> contracts.Cart:
    """Set the quantity of a dish in the cart (0 removes the item)."""
    return _run(lambda db, user: update_cart_item_service(db, user, dish_id, quantity))


@mcp.tool()
def clear_cart() -> contracts.Cart:
    """Remove all items from the user's cart."""
    return _run(lambda db, user: clear_cart_service(db, user))


@mcp.tool()
def view_cart() -> contracts.Cart:
    """View the authenticated user's current cart, subtotal, delivery fee, total, and ETA."""
    return _run(lambda db, user: view_cart_service(db, user))


@mcp.tool()
def preview_order() -> contracts.Preview:
    """Validate the cart and generate a short-lived, single-use confirmation_id required by place_order."""
    return _run(lambda db, user: preview_order_service(db, user))


@mcp.tool()
def place_order(confirmation_id: str, confirm_high_value: Annotated[bool, Field(strict=True)] = False) -> contracts.Order:
    """Place the order using a valid confirmation_id from preview_order. First call with confirm_high_value=False. Above Rs 2000 ask again before repeating with True."""
    return _run(lambda db, user: place_order_service(db, user, confirmation_id, confirm_high_value))


@mcp.tool()
def track_order(order_id: str) -> contracts.Order:
    """Track the current status and history of an order belonging to the authenticated user."""
    return _run(lambda db, user: track_order_service(db, user, order_id))


@mcp.tool()
def cancel_order(order_id: str) -> contracts.Order:
    """Cancel an order if it is still in PLACED or ACCEPTED status."""
    return _run(lambda db, user: cancel_order_service(db, user, order_id))


@mcp.tool()
def order_history() -> contracts.History:
    """List the user's recent orders."""
    return _run(lambda db, user: {"orders": order_history_service(db, user)})


@mcp.tool()
def replace_cart_item(dish_id: str, replacement_id: str, milder: bool = False) -> contracts.Cart:
    """Swap a line for an eligible same-restaurant dish, keeping quantity. Set milder for less spice."""
    return _run(lambda db, user: replace_cart_item_service(db, user, dish_id, replacement_id, milder))
