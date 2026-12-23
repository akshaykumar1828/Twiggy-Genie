from contextvars import ContextVar

from mcp.server.fastmcp import FastMCP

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
            return {"error": True, "code": exc.code, "message": exc.message}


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
    limit: int = 10,
) -> dict:
    """Search eligible open restaurants and dishes filtered by the user's diet, allergens, price, spice, and ETA."""
    return _run(
        lambda db, user: search_restaurants_service(
            db, user, query, cuisine, city, max_price, max_eta,
            min_rating, min_spice, max_spice, open_only, extra_allergens, limit
        )
    )


@mcp.tool()
def get_menu(restaurant_id: str, include_restricted: bool = False) -> dict:
    """Get the menu for a restaurant. Automatically filters out dishes violating the user's diet or allergens unless include_restricted=True."""
    return _run(lambda db, user: get_menu_service(db, user, restaurant_id, include_restricted))


@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    extra_allergens: list[str] | None = None,
) -> dict:
    """Add a dish to the user's cart. Enforces diet, allergen, open-restaurant, and quantity guardrails in code."""
    return _run(lambda db, user: add_to_cart_service(db, user, dish_id, quantity, extra_allergens))


@mcp.tool()
def update_cart_item(dish_id: str, quantity: int) -> dict:
    """Set the quantity of a dish in the cart (0 removes the item)."""
    return _run(lambda db, user: update_cart_item_service(db, user, dish_id, quantity))


@mcp.tool()
def clear_cart() -> dict:
    """Remove all items from the user's cart."""
    return _run(lambda db, user: clear_cart_service(db, user))


@mcp.tool()
def view_cart() -> dict:
    """View the authenticated user's current cart, subtotal, delivery fee, total, and ETA."""
    return _run(lambda db, user: view_cart_service(db, user))


@mcp.tool()
def preview_order() -> dict:
    """Validate the cart and generate a short-lived, single-use confirmation_id required by place_order."""
    return _run(lambda db, user: preview_order_service(db, user))


@mcp.tool()
def place_order(confirmation_id: str, confirm_high_value: bool = False) -> dict:
    """Place the order using a valid confirmation_id from preview_order. Orders above Rs 2000 require confirm_high_value=True."""
    return _run(lambda db, user: place_order_service(db, user, confirmation_id, confirm_high_value))


@mcp.tool()
def track_order(order_id: str) -> dict:
    """Track the current status and history of an order belonging to the authenticated user."""
    return _run(lambda db, user: track_order_service(db, user, order_id))


@mcp.tool()
def cancel_order(order_id: str) -> dict:
    """Cancel an order if it is still in PLACED or ACCEPTED status."""
    return _run(lambda db, user: cancel_order_service(db, user, order_id))


@mcp.tool()
def order_history() -> dict:
    """List the user's recent orders."""
    return _run(lambda db, user: {"orders": order_history_service(db, user)})