import asyncio
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.database import Base, engine
from backend.app.config import get_settings
from starlette.routing import Route
from backend.app.security import decode_token
from genie.mcp_server import current_user_id, mcp
from backend.app.routers import auth, chat, commerce, eval as eval_router
mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    sim_task = asyncio.create_task(commerce.run_order_simulator())
    async with mcp.session_manager.run():
        try:
            yield
        finally:
            sim_task.cancel()


app = FastAPI(title="Twiggy Genie API", version="1.0.0", lifespan=lifespan)

# Per-worker burst limits. Never trust a client-supplied forwarding header here.
_windows = OrderedDict()


def limited(request):
    path = request.url.path.rstrip("/")
    if request.method != "POST":
        return False
    if path in ("/api/auth/login", "/api/auth/signup"):
        group, maximum = "auth", 20
    elif path == "/api/eval/token":
        group, maximum = "eval", 90
    elif path in ("/api/chat", "/api/chat/stream"):
        group, maximum = "chat", 90
    else:
        return False
    key = (group, request.client.host if request.client else "unknown")
    now = time.monotonic()
    window = _windows.setdefault(key, deque())
    _windows.move_to_end(key)
    if len(_windows) > 4096:
        _windows.popitem(last=False)
    while window and window[0] <= now - 60:
        window.popleft()
    if len(window) >= maximum:
        return True
    window.append(now)
    return False


origins = [get_settings().public_origin]
if get_settings().dev_origin:
    origins.append(get_settings().dev_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def mcp_auth_middleware(request: Request, call_next):
    if limited(request):
        return JSONResponse({"error": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})
    origin = request.headers.get("origin")
    if origin and origin not in origins and request.method not in ("GET", "OPTIONS", "HEAD"):
        return JSONResponse(status_code=403, content={"error": "Forbidden origin"})
    if request.url.path.rstrip("/") == "/mcp":
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(
                status_code=401,
                content={"error": "Missing Bearer token for /mcp"},
            )
        token = auth_header[7:].strip()
        try:
            uid = decode_token(token)
        except HTTPException:
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid or expired Bearer token"},
            )
        ctx_token = current_user_id.set(uid)
        try:
            return await call_next(request)
        finally:
            current_user_id.reset(ctx_token)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(eval_router.router)
app.include_router(commerce.router)
app.include_router(chat.router)


class MCPTransport:
    async def __call__(self, scope, receive, send):
        await mcp.session_manager.handle_request(scope, receive, send)


for path in ("/mcp", "/mcp/"):
    app.router.routes.append(Route(path, MCPTransport(), methods=["GET", "POST", "DELETE"]))
