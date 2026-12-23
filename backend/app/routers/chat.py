import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import User
from backend.app.security import get_current_user
from backend.app.services.commerce import view_cart_service
from genie.agent import clear_conversation, run_genie

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@router.post("")
def chat(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = run_genie(user, payload.message)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent error: {exc}") from exc

    return {
        "reply": result["reply"],
        "tool_calls": result["tool_calls"],
        "cart": view_cart_service(db, user),
    }


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    async def event_gen():
        try:
            result = await asyncio.to_thread(run_genie, user, payload.message)
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"
            return

        for tc in result["tool_calls"]:
            yield f"event: tool\ndata: {json.dumps(tc, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.05)

        cart = view_cart_service(db, user)
        yield f"event: cart\ndata: {json.dumps(cart, ensure_ascii=False)}\n\n"
        yield f"event: reply\ndata: {json.dumps({'reply': result['reply']}, ensure_ascii=False)}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.post("/reset")
def reset_chat(user: User = Depends(get_current_user)):
    clear_conversation(user.id)
    return {"ok": True}