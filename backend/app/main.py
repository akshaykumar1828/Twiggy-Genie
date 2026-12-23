import asyncio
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().public_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def mcp_auth_middleware(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin != get_settings().public_origin and request.method not in ("GET", "OPTIONS", "HEAD"):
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
