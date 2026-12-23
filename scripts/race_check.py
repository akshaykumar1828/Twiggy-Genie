"""Use only with an isolated test database. Creates a simulated order."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import os

import httpx


def main():
    base = "http://127.0.0.1:" + os.environ.get("PORT", "8080")
    with httpx.Client(base_url=base, trust_env=False, timeout=25) as client:
        token = client.post("/api/eval/token", json={}).raise_for_status().json()["token"]
        client.headers["Authorization"] = f"Bearer {token}"
        client.post("/api/cart/items", json={"dish_id": "D0001"}).raise_for_status()
        key = client.post("/api/orders/preview").raise_for_status().json()["confirmation_id"]
        ready = Barrier(2, timeout=10)

        def place(_):
            ready.wait()
            return client.post("/api/orders", json={"confirmation_id": key}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(place, range(2)))
        assert codes == [200, 409], codes
        orders = client.get("/api/orders").raise_for_status().json()["orders"]
        assert len(orders) == 1 and orders[0]["total"] == 368
        print("Concurrent checkout created exactly one order")


if __name__ == "__main__":
    main()
