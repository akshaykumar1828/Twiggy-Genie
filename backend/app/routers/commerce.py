import logging
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.app.database import SessionLocal, get_db
from backend.app.models import Order, OrderStatusHistory, Restaurant, User
from backend.app.schemas import AddCartItemRequest, PlaceOrderRequest, UpdateCartItemRequest
from backend.app.security import get_current_user
from backend.app.services.commerce import (
    ORDER_FLOW,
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

router = APIRouter(prefix="/api", tags=["commerce"])


def _handle(fn):
    try:
        return fn()
    except CommerceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/options")
def get_options(db: Session = Depends(get_db)):
    cities = [r[0] for r in db.query(Restaurant.city).distinct().order_by(Restaurant.city).all()]
    cuisines = [r[0] for r in db.query(Restaurant.cuisine).distinct().order_by(Restaurant.cuisine).all()]
    return {
        "status": "ok",
        "cities": cities,
        "cuisines": cuisines,
        "diets": ["veg", "jain", "eggetarian", "nonveg"],
    }


@router.get("/restaurants")
def search_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    max_price: int | None = Query(default=None, ge=0),
    max_eta: int | None = Query(default=None, ge=1),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    open_only: bool = True,
    limit: int = Query(default=15, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _handle(
        lambda: search_restaurants_service(
            db, user, query, cuisine, city, max_price, max_eta,
            min_rating, min_spice, max_spice, open_only, None, limit
        )
    )


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    include_restricted: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _handle(lambda: get_menu_service(db, user, restaurant_id, include_restricted))


@router.get("/cart")
def view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _handle(lambda: view_cart_service(db, user))


@router.post("/cart/items")
def add_cart_item(
    payload: AddCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _handle(
        lambda: add_to_cart_service(db, user, payload.dish_id, payload.quantity, payload.extra_allergens)
    )


@router.put("/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _handle(lambda: update_cart_item_service(db, user, dish_id, payload.quantity))


@router.delete("/cart")
def clear_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _handle(lambda: clear_cart_service(db, user))


@router.post("/orders/preview")
def preview_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _handle(lambda: preview_order_service(db, user))


@router.post("/orders")
def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return place_order_service(db, user, payload.confirmation_id, payload.confirm_high_value)
    except CommerceError as exc:
        if exc.code == "high_value_confirmation_required":
            return {"second_approval_required": True}
        raise HTTPException(status_code=exc.status_code,
                            detail={"code": exc.code, "message": exc.message}) from exc


@router.get("/orders")
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"orders": order_history_service(db, user)}


@router.get("/orders/{order_id}")
def track_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _handle(lambda: track_order_service(db, user, order_id))


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _handle(lambda: cancel_order_service(db, user, order_id))


@router.get("/orders/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    uid = user.id
    # Release the authentication connection before starting a long-lived stream.
    db.close()

    async def event_generator():
        previous = None
        while True:
            with SessionLocal() as db:
                status = db.query(Order.status).filter_by(id=order_id, user_id=uid).scalar()
            if not status:
                yield 'event: error\ndata: {"message":"Order not found"}\n\n'
                return
            if status != previous:
                payload = {"order_id": order_id, "status": status}
                yield f"data: {json.dumps(payload)}\n\n"
                previous = status
            else:
                yield ": keepalive\n\n"
            if status in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(3)

    return StreamingResponse(event_generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def run_order_simulator():
    """Background task advancing active orders every 15 seconds."""
    while True:
        await asyncio.sleep(15)
        try:
            with SessionLocal() as db:
                active = db.query(Order).filter(
                    Order.status.in_(ORDER_FLOW[:-1])
                ).with_for_update(skip_locked=True).all()
                for order in active:
                    idx = ORDER_FLOW.index(order.status)
                    next_status = ORDER_FLOW[idx + 1]
                    order.status = next_status
                    db.add(
                        OrderStatusHistory(
                            order_id=order.id,
                            status=next_status,
                            note=f"Simulator advanced order to {next_status}",
                        )
                    )
                if active:
                    db.commit()
        except Exception as exc:
            logging.error("Order simulation failed: %s", type(exc).__name__)
