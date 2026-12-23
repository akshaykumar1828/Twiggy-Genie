import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import User
from backend.app.schemas import EvalTokenRequest
from backend.app.security import create_access_token, hash_password
from backend.app.services.guardrails import CITY_CENTERS, normalize_allergens

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token")
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    suffix = uuid.uuid4().hex[:10]
    city = payload.city.strip()
    lat, lng = CITY_CENTERS.get(city.lower(), (12.9716, 77.5946))

    user = User(
        email=f"eval_{suffix}@twiggy.local",
        name=f"Eval User {suffix}",
        password_hash=hash_password(uuid.uuid4().hex),
        city=city,
        address=f"Eval Address, {city}",
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=sorted(normalize_allergens(payload.allergens)),
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return {"token": token}