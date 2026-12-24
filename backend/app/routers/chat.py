import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.app.models import User
from backend.app.security import extract_bearer_token, get_current_user
from genie.agent import clear_conversation, run_genie

router = APIRouter(prefix="/api/chat", tags=["chat"])
FAILURE = "Chat temporarily unavailable. Check your cart before retrying."


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000, pattern=r"\S")


def arguments(request, user, payload):
    return request.app, user.id, user.city, extract_bearer_token(request), payload.message


@router.post("")
async def chat(request: Request, payload: ChatRequest, user: User = Depends(get_current_user)):
    calls = []

    async def trace(event):
        calls.append(event)

    try:
        result = await run_genie(*arguments(request, user, payload), trace)
        return {**result, "tool_calls": calls}
    except Exception as exc:
        logging.error("Chat failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail=FAILURE) from None


@router.post("/stream")
async def chat_stream(request: Request, payload: ChatRequest, user: User = Depends(get_current_user)):
    args = arguments(request, user, payload)

    async def event_gen():
        queue = asyncio.Queue()

        async def trace(event):
            await queue.put(("tool", event))

        async def process():
            try:
                result = await run_genie(*args, trace)
                await queue.put(("cart", result["cart"]))
                await queue.put(("reply", {"reply": result["reply"], "suggestions": result["suggestions"]}))
            except Exception as exc:
                logging.error("Chat failed: %s", type(exc).__name__)
                await queue.put(("error", {"message": FAILURE}))
            finally:
                await queue.put(("done", {}))

        task = asyncio.create_task(process())
        try:
            while True:
                kind, data = await queue.get()
                yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                if kind == "done":
                    break
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(event_gen(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@router.post("/reset")
def reset_chat(user: User = Depends(get_current_user)):
    clear_conversation(user.id)
    return {"ok": True}
