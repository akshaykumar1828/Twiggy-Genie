import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, joinedload

from backend.app.models import (
    CheckoutState,
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
)
from backend.app.services.guardrails import (
    CONFIRMATION_TTL_MINUTES,
    HIGH_VALUE_THRESHOLD,
    compute_cart_hash,
    estimate_eta_minutes,
    find_allergen_conflicts,
    haversine_km,
    is_dish_diet_allowed,
    normalize_allergens,
    within_hours,
)

from backend.app.services.constraints import limits, lock_user

DELIVERY = 25
ORDER_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}


class CommerceError(Exception):
    def __init__(self, message: str, code: str = "commerce_error", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_or_create_cart(db: Session, user_id: str) -> Cart:
    lock_user(db, user_id)
    cart = (
        db.query(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish))
        .filter(Cart.user_id == user_id)
        .first()
    )
    if not cart:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
        db.refresh(cart)
    return cart


def search_restaurants_service(
    db: Session,
    user: User,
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
    dish_terms: list[str] | None = None,
) -> dict:
    target_city = (city or user.city).strip()
    budget, diet, blocked_allergens = limits(db, user)
    blocked_allergens |= normalize_allergens(extra_allergens)
    effective_budget = min(budget - DELIVERY, max_price if max_price is not None else budget)

    q = db.query(Restaurant).filter(Restaurant.city.ilike(target_city))
    if open_only:
        q = q.filter(Restaurant.is_open.is_(True))
    if cuisine:
        q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        q = q.filter(Restaurant.rating >= min_rating)

    restaurants = q.order_by(Restaurant.rating.desc()).all()
    if open_only:
        restaurants = [r for r in restaurants if within_hours(r.open_hours)]
    _FILTER_WORDS = {
        "spicy", "hot", "mild", "veg", "vegetarian", "nonveg", "jain",
        "eggetarian", "cheap", "fast", "quick", "healthy", "food", "dish", "something",
    }
    required = {word for term in dish_terms or [] for word in re.findall(r"\w+", term.casefold())}
    raw_q = query.strip().lower() if query else ""
    meal_terms = {
        "breakfast": ("dosa", "idli", "poha", "upma", "paratha", "uttapam", "omelette", "vada", "puri"),
        "lunch": ("rice", "thali", "biryani", "curry", "roti", "dal ", "rajma"),
        "dinner": ("biryani", "curry", "thali", "paneer", "rice", "noodles", "pizza"),
    }.get(raw_q)
    q_text = "" if raw_q in _FILTER_WORDS else raw_q

    results = []
    by_venue = {r.id: [] for r in restaurants}
    for dish in db.query(Dish).filter(Dish.restaurant_id.in_(list(by_venue))):
        by_venue[dish.restaurant_id].append(dish)
    for rest in restaurants:
        dishes = by_venue[rest.id]
        matched_dishes = []
        for d in dishes:
            if not is_dish_diet_allowed(diet, d.veg_type, d.jain_friendly):
                continue
            if find_allergen_conflicts(blocked_allergens, d.allergens):
                continue
            if effective_budget is not None and d.price > effective_budget:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            eta = estimate_eta_minutes(d.prep_minutes, user.lat, user.lng, rest.lat, rest.lng)
            if max_eta is not None and eta > max_eta:
                continue
            if required and not required.issubset(re.findall(r"\w+", d.name.casefold())):
                continue
            if meal_terms:
                if not any(term.strip() in d.name.casefold().split() for term in meal_terms):
                    continue
            elif q_text and q_text not in d.name.lower() and q_text not in rest.name.lower() and q_text not in rest.cuisine.lower():
                continue
            matched_dishes.append(
                {
                    "id": d.id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": d.allergens,
                    "price": d.price,
                    "prep_minutes": d.prep_minutes,
                    "eta_minutes": eta,
                    "rating": d.rating,
                }
            )

        if not matched_dishes:
            continue

        matched_dishes.sort(key=lambda x: (-x["rating"], x["price"]))
        results.append(
            {
                "id": rest.id,
                "name": rest.name,
                "city": rest.city,
                "cuisine": rest.cuisine,
                "rating": rest.rating,
                "open_hours": rest.open_hours,
                "is_open": rest.is_open,
                "price_band": rest.price_band,
                "open_now": rest.is_open and within_hours(rest.open_hours),
                "distance_km": round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 1),
                "min_price": min(d["price"] for d in matched_dishes),
                "matching_dishes": matched_dishes[:5],
            }
        )
        if len(results) >= limit:
            break

    return {"city": target_city, "count": len(results), "restaurants": results}


def get_menu_service(
    db: Session,
    user: User,
    restaurant_id: str,
    include_restricted: bool = False,
) -> dict:
    rest = db.get(Restaurant, restaurant_id)
    if not rest:
        raise CommerceError(f"Restaurant '{restaurant_id}' not found.", "not_found", 404)

    budget, diet, blocked = limits(db, user)
    dishes = db.query(Dish).filter(Dish.restaurant_id == rest.id).order_by(Dish.rating.desc()).all()

    menu = []
    for d in dishes:
        diet_ok = is_dish_diet_allowed(diet, d.veg_type, d.jain_friendly)
        conflicts = find_allergen_conflicts(blocked, d.allergens)
        if not include_restricted and (not diet_ok or conflicts):
            continue
        eta = estimate_eta_minutes(d.prep_minutes, user.lat, user.lng, rest.lat, rest.lng)
        menu.append(
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "eta_minutes": eta,
                "rating": d.rating,
                "eligible": diet_ok and not conflicts,
                "restriction_reason": (
                    f"Not compatible with diet '{diet}'" if not diet_ok
                    else (f"Contains allergen(s): {', '.join(conflicts)}" if conflicts else None)
                ),
            }
        )

    return {
        "restaurant": {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "rating": rest.rating,
            "is_open": rest.is_open,
            "open_hours": rest.open_hours,
        },
        "dish_count": len(menu),
        "dishes": menu,
    }


def check_budget(total, budget):
    if total > budget:
        raise CommerceError(f"Total ₹{total} including delivery exceeds ₹{budget}.", "over_budget")


def serialize_cart(db: Session, user: User, cart: Cart) -> dict:
    rest = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    items = []
    subtotal = 0
    max_eta = 0

    for ci in cart.items:
        dish = ci.dish or db.get(Dish, ci.dish_id)
        if not dish:
            continue
        line_total = dish.price * ci.quantity
        subtotal += line_total
        eta = (
            estimate_eta_minutes(dish.prep_minutes, user.lat, user.lng, rest.lat, rest.lng)
            if rest
            else dish.prep_minutes + 15
        )
        max_eta = max(max_eta, eta)
        items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "unit_price": dish.price,
                "quantity": ci.quantity,
                "line_total": line_total,
            }
        )

    delivery_fee = 0 if subtotal == 0 else DELIVERY
    total = subtotal + delivery_fee
    return {
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": rest.name if rest else None,
        "restaurant_city": rest.city if rest else None,
        "restaurant_lat": rest.lat if rest else None,
        "restaurant_lng": rest.lng if rest else None,
        "distance_km": round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 1) if rest else None,
        "is_open": rest.is_open if rest else True,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "eta_minutes": max_eta if items else 0,
        "requires_high_value_confirm": total > HIGH_VALUE_THRESHOLD,
    }


def invalidate_previews(db, uid):
    db.query(OrderConfirmation).filter_by(user_id=uid, used_at=None).update(
        {"used_at": datetime.now(timezone.utc)}, synchronize_session=False
    )


def eligible_dish(db, user, dish_id, extra_allergens=None):
    dish = db.get(Dish, dish_id)
    if not dish:
        raise CommerceError(f"Dish '{dish_id}' not found.", "not_found", 404)

    rest = db.get(Restaurant, dish.restaurant_id)
    if not rest or not rest.is_open or not within_hours(rest.open_hours):
        raise CommerceError(
            f"Restaurant '{rest.name if rest else dish.restaurant_id}' is currently closed.",
            "restaurant_closed",
        )

    budget, diet, blocked = limits(db, user)
    if rest.city.casefold() != user.city.casefold():
        raise CommerceError("Outside delivery city.", "wrong_city")
    if not is_dish_diet_allowed(diet, dish.veg_type, dish.jain_friendly):
        raise CommerceError(
            f"Blocked by diet guardrail: '{dish.name}' ({dish.veg_type}, jain={dish.jain_friendly}) is not allowed for diet '{diet}'.",
            "diet_violation",
        )

    # Hard code-enforced allergen guardrail
    blocked |= normalize_allergens(extra_allergens)
    conflicts = find_allergen_conflicts(blocked, dish.allergens)
    if conflicts:
        raise CommerceError(
            f"Blocked by allergen guardrail: '{dish.name}' contains {', '.join(conflicts)}.",
            "allergen_violation",
        )

    return dish, budget


def replace_cart_item_service(db, user, dish_id, replacement_id, milder=False):
    """Replace in place under the same user lock. Never commit a partial swap."""
    cart = get_or_create_cart(db, user.id)
    line = next((item for item in cart.items if item.dish_id == dish_id), None)
    if not line:
        raise CommerceError("Choose a dish already in your cart.", "not_in_cart")
    dish, budget = eligible_dish(db, user, replacement_id)
    if dish.restaurant_id != cart.restaurant_id:
        raise CommerceError("Choose a dish at the same restaurant.", "restaurant_conflict")
    if any(item.dish_id == replacement_id for item in cart.items):
        raise CommerceError("That dish is already in your cart.", "duplicate_item")
    if milder and dish.spice_level >= line.dish.spice_level:
        raise CommerceError("Choose a less spicy dish.", "not_milder")
    total = serialize_cart(db, user, cart)["total"]
    check_budget(total + line.quantity * (dish.price - line.dish.price), budget)
    line.dish = dish
    invalidate_previews(db, user.id)
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def add_to_cart_service(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    extra_allergens: list[str] | None = None,
) -> dict:
    if quantity <= 0 or quantity > 20:
        raise CommerceError("Quantity must be between 1 and 20.", "invalid_quantity")

    cart = get_or_create_cart(db, user.id)
    dish, budget = eligible_dish(db, user, dish_id, extra_allergens)
    if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id and cart.items:
        raise CommerceError(
            "Cart already contains items from another restaurant. Clear the cart first before switching restaurants.",
            "restaurant_conflict",
            409,
        )

    check_budget(serialize_cart(db, user, cart)["subtotal"] + dish.price * quantity + DELIVERY, budget)
    cart.restaurant_id = dish.restaurant_id
    existing = next((ci for ci in cart.items if ci.dish_id == dish.id), None)
    if existing:
        new_qty = existing.quantity + quantity
        if new_qty > 20:
            raise CommerceError("Maximum quantity per dish is 20.", "invalid_quantity")
        existing.quantity = new_qty
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

    invalidate_previews(db, user.id)
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def update_cart_item_service(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity < 0 or quantity > 20:
        raise CommerceError("Quantity must be between 0 and 20.", "invalid_quantity")
    cart = get_or_create_cart(db, user.id)
    existing = next((ci for ci in cart.items if ci.dish_id == dish_id), None)
    if not existing:
        raise CommerceError(f"Dish '{dish_id}' is not in your cart.", "not_found", 404)

    if quantity > existing.quantity:
        budget, diet, blocked = limits(db, user)
        dish = existing.dish
        if not is_dish_diet_allowed(diet, dish.veg_type, dish.jain_friendly) or find_allergen_conflicts(blocked, dish.allergens):
            raise CommerceError("Dish conflicts with current restrictions.", "restricted")
        check_budget(serialize_cart(db, user, cart)["total"] + (quantity - existing.quantity) * dish.price, budget)
    if quantity == 0:
        if len(cart.items) == 1:
            cart.restaurant_id = None
        db.delete(existing)
    else:
        existing.quantity = quantity
    invalidate_previews(db, user.id)
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def clear_cart_service(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user.id)
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    db.query(CheckoutState).filter_by(user_id=user.id).delete()
    invalidate_previews(db, user.id)
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, user, cart)


def view_cart_service(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user.id)
    return serialize_cart(db, user, cart)


def preview_order_service(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user.id)
    if not cart.items:
        raise CommerceError("Your cart is empty. Add items before previewing an order.", "empty_cart")

    rest = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    if not rest or not rest.is_open or not within_hours(rest.open_hours):
        raise CommerceError("The restaurant in your cart is currently closed.", "restaurant_closed")

    budget, diet, blocked = limits(db, user)
    hash_items = []
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if not dish:
            raise CommerceError(f"Dish '{ci.dish_id}' no longer exists.", "not_found", 404)
        if not is_dish_diet_allowed(diet, dish.veg_type, dish.jain_friendly):
            raise CommerceError(f"Diet guardrail violation on '{dish.name}'.", "diet_violation")
        conflicts = find_allergen_conflicts(blocked, dish.allergens)
        if conflicts:
            raise CommerceError(
                f"Allergen guardrail violation on '{dish.name}': {', '.join(conflicts)}.",
                "allergen_violation",
            )
        hash_items.append((dish.id, ci.quantity, dish.price))

    summary = serialize_cart(db, user, cart)
    check_budget(summary["total"], budget)
    if rest.city.casefold() != user.city.casefold():
        raise CommerceError("Outside delivery city.", "wrong_city")
    cart_hash = compute_cart_hash(cart.restaurant_id, hash_items)
    requires_high = summary["total"] > HIGH_VALUE_THRESHOLD
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_TTL_MINUTES)

    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_hash=cart_hash,
        total_amount=summary["total"],
        requires_high_value_confirm=requires_high,
        expires_at=expires_at,
    )
    invalidate_previews(db, user.id)
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return {
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at.isoformat(),
        "requires_high_value_confirm": requires_high,
        "high_value_threshold": HIGH_VALUE_THRESHOLD,
        "delivery_address": user.address,
        "cart": summary,
    }


def place_order_service(
    db: Session,
    user: User,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> dict:
    if not confirmation_id:
        raise CommerceError("A valid confirmation_id from preview_order is required.", "missing_confirmation")

    lock_user(db, user.id)
    conf = db.get(OrderConfirmation, confirmation_id, with_for_update=True)
    if not conf or conf.user_id != user.id:
        raise CommerceError("Invalid confirmation_id.", "invalid_confirmation", 403)
    if conf.used_at is not None:
        raise CommerceError("This confirmation_id has already been used.", "confirmation_reused", 409)
    if _utc(conf.expires_at) < datetime.now(timezone.utc):
        raise CommerceError("This confirmation_id has expired. Please call preview_order again.", "confirmation_expired", 409)

    cart = get_or_create_cart(db, user.id)
    if not cart.items:
        raise CommerceError("Your cart is empty.", "empty_cart")

    rest = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    if not rest or not rest.is_open or not within_hours(rest.open_hours):
        raise CommerceError("Restaurant is closed and cannot accept orders.", "restaurant_closed")

    budget, diet, blocked = limits(db, user)
    hash_items = []
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if not dish:
            raise CommerceError("Dish in cart not found.", "not_found", 404)
        if not is_dish_diet_allowed(diet, dish.veg_type, dish.jain_friendly):
            raise CommerceError(f"Diet guardrail violation on '{dish.name}'.", "diet_violation")
        conflicts = find_allergen_conflicts(blocked, dish.allergens)
        if conflicts:
            raise CommerceError(f"Allergen guardrail violation on '{dish.name}'.", "allergen_violation")
        hash_items.append((dish.id, ci.quantity, dish.price))

    current_hash = compute_cart_hash(cart.restaurant_id, hash_items)
    if current_hash != conf.cart_hash:
        raise CommerceError(
            "Cart changed after preview. Please call preview_order again.",
            "cart_modified",
            409,
        )

    summary = serialize_cart(db, user, cart)
    check_budget(summary["total"], budget)
    if rest.city.casefold() != user.city.casefold():
        raise CommerceError("Outside delivery city.", "wrong_city")
    state = db.get(CheckoutState, user.id)
    if summary["total"] != conf.total_amount:
        raise CommerceError("Total changed. Preview again.", "cart_modified", 409)
    if summary["total"] > HIGH_VALUE_THRESHOLD:
        if confirm_high_value:
            if not state or state.first_approval != conf.id:
                raise CommerceError("First confirmation required.", "first_confirmation_required", 409)
        else:
            if not state:
                state = CheckoutState(user_id=user.id)
                db.add(state)
            state.first_approval = conf.id
            db.commit()
            raise CommerceError("Confirm the high total again.", "high_value_confirmation_required", 409)
    if state:
        db.delete(state)

    order = Order(
        user_id=user.id,
        restaurant_id=rest.id,
        restaurant_name=rest.name,
        status="PLACED",
        subtotal=summary["subtotal"],
        delivery_fee=summary["delivery_fee"],
        total_amount=summary["total"],
        eta_minutes=summary["eta_minutes"],
        delivery_address=user.address,
        confirmation_id=conf.id,
    )
    db.add(order)
    db.flush()

    for item in summary["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
            )
        )
    db.add(OrderStatusHistory(order_id=order.id, status="PLACED", note="Order placed successfully"))

    conf.used_at = datetime.now(timezone.utc)
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None

    db.commit()
    db.refresh(order)
    return serialize_order(order)


def serialize_order(order: Order) -> dict:
    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "delivery_address": order.delivery_address,
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "dish_id": i.dish_id,
                "name": i.dish_name,
                "unit_price": i.unit_price,
                "quantity": i.quantity,
                "line_total": i.unit_price * i.quantity,
            }
            for i in order.items
        ],
        "history": [
            {"status": h.status, "note": h.note, "timestamp": h.created_at.isoformat()}
            for h in order.history
        ],
    }


def track_order_service(db: Session, user: User, order_id: str) -> dict:
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.history))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", "not_found", 404)
    return serialize_order(order)


def cancel_order_service(db: Session, user: User, order_id: str) -> dict:
    order = (
        db.query(Order)
        .with_for_update()
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", "not_found", 404)
    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            f"Order cannot be cancelled while in status '{order.status}'.",
            "cannot_cancel",
            409,
        )

    order.status = "CANCELLED"
    db.add(OrderStatusHistory(order_id=order.id, status="CANCELLED", note="Cancelled by user"))
    db.commit()
    db.refresh(order)
    return serialize_order(order)


def order_history_service(db: Session, user: User) -> list[dict]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.history))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(20)
        .all()
    )
    return [serialize_order(o) for o in orders]
