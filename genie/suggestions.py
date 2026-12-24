"""Read-only shortcuts for simple discovery requests."""
import re

from genie.ordering import SPICY, DELIVERY

BROWSE = re.compile(
    r"(?:(?:please )?(?:i need|i want|show me|suggest|recommend|find|show|list) )?"
    r"(?:(?:some|a|vegetarian|veg|jain|spicy|mild|quick) )*"
    r"(breakfast|lunch|dinner|nashta|dosa|masala dosa|idli|biryani|pizza|thali|burger)"
    r"(?: options)?(?: (?:under|below|within|in) ₹?\d+(?: mins?| minutes?| rupees)?)?[?!.]*"
)


async def discover(text, cart, budget, call, cards):
    match = BROWSE.fullmatch(text)
    if not match:
        return None
    query = match[1]
    filters = {"query": "breakfast" if query == "nashta" else query, "limit": 30}
    filters["max_price"] = max(0, budget - DELIVERY - cart["subtotal"])
    eta = re.search(r"(\d+) min", text)
    if eta:
        filters["max_eta"] = int(eta[1])
    if SPICY.search(text):
        filters["min_spice"] = 4
    elif "mild" in text:
        filters["max_spice"] = 2
    result = await call("search_restaurants", filters)
    options = [
        dict(d, restaurant=r["name"]) for r in result["restaurants"]
        if not cart["items"] or r["id"] == cart["restaurant_id"]
        for d in r["matching_dishes"]
    ]
    options.sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["price"]))
    cards.extend(options[:3])
    if not cards:
        return "No matching dishes for this search and cart. Which other dish should I check?"
    return "Here are my picks. Prices exclude delivery. Which would you like to add?"
