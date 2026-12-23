from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.services.commerce import invalidate_previews
from backend.app.services.constraints import lock_user
from backend.app.database import get_db
from backend.app.models import User
from backend.app.schemas import LoginRequest, ProfileUpdateRequest, SignupRequest
from backend.app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.app.services.guardrails import CITY_CENTERS, normalize_allergens

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "city": user.city,
        "address": user.address,
        "diet": user.diet,
        "allergens": user.allergens,
        "default_budget": user.default_budget,
    }


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="twiggy_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.token_expire_minutes * 60,
    )


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered.")

    lat, lng = CITY_CENTERS.get(payload.city.strip().lower(), (12.9716, 77.5946))
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        city=payload.city.strip(),
        address=payload.address.strip(),
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=sorted(normalize_allergens(payload.allergens)),
        default_budget=payload.default_budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    _set_cookie(response, token)
    return {"token": token, "user": _serialize_user(user)}


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_access_token(user.id)
    _set_cookie(response, token)
    return {"token": token, "user": _serialize_user(user)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("twiggy_token")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": _serialize_user(user)}


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lock_user(db, user.id)
    invalidate_previews(db, user.id)
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.city is not None:
        user.city = payload.city.strip()
        user.lat, user.lng = CITY_CENTERS.get(user.city.lower(), (user.lat, user.lng))
    if payload.address is not None:
        user.address = payload.address.strip()
    if payload.diet is not None:
        user.diet = payload.diet
    if payload.allergens is not None:
        user.allergens = sorted(normalize_allergens(payload.allergens))
    if payload.default_budget is not None:
        user.default_budget = payload.default_budget

    db.commit()
    db.refresh(user)
    return {"user": _serialize_user(user)}
