"""Exercise a running service over HTTP. Creates one evaluation account, no purchase."""
import argparse
import asyncio
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

REQUIRED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
            "preview_order", "place_order", "track_order", "cancel_order"}


async def check(base):
    address = urlsplit(base)
    if address.scheme != "https" and address.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Use HTTPS for a remote service")
    profile = dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=500)
    async with httpx.AsyncClient(base_url=base, timeout=90, trust_env=False) as client:
        assert (await client.get("/healthz")).raise_for_status().json()["status"] == "ok"
        assert "/assets/" in (await client.get("/")).raise_for_status().text
        assert len((await client.get("/api/options")).json()["cities"]) == 6
        assert (await client.post("/mcp")).status_code == 401
        token = (await client.post("/api/eval/token", json=profile)).raise_for_status().json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        async with streamable_http_client(base + "/mcp", http_client=client) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name: t for t in (await session.list_tools()).tools}
                assert REQUIRED <= tools.keys()
                assert all(t.inputSchema and t.outputSchema for t in tools.values())

                async def call(name, **args):
                    result = await session.call_tool(name, args)
                    assert not result.isError, name
                    return result.structuredContent

                menu = await call("get_menu", restaurant_id="R001")
                assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in menu["dishes"])
                assert (await session.call_tool("add_to_cart", {"dish_id": "D0002"})).isError
                await call("add_to_cart", dish_id="D0001")
                preview = await call("preview_order")
                assert preview["cart"]["total"] == 368 and preview["confirmation_id"]
                assert (await session.call_tool("place_order", {"confirmation_id": "invalid"})).isError
                await call("clear_cart")
                assert not (await call("view_cart"))["items"]
    print("Web, health, catalogue, bearer auth, MCP schemas, dietary block and preview passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8080")
    asyncio.run(check(parser.parse_args().base.rstrip("/")))
