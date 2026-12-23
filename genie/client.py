"""Use the public MCP protocol inside the existing ASGI process."""
from contextlib import asynccontextmanager
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def connect(app, token):
    # No network hop, forwarded cookies or configurable token destination.
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        headers={"Authorization": f"Bearer {token}"},
        trust_env=False,
    ) as client:
        async with streamable_http_client(
            "http://127.0.0.1:8080/mcp", http_client=client
        ) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session
