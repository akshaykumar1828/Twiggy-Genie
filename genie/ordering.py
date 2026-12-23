"""Local cart commands and a small, explicitly limited no-provider ordering path."""
import re
from backend.app.services.commerce import DELIVERY

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "ek": 1, "do": 2, "teen": 3}
LESS = re.compile(r"less spicy|milder|kam (?:teekha|tikha|spicy)")
SPICY = re.compile(r"\b(?:spicy|teekha|tikha)\b")


def number(value):
    return int(value) if value.isdigit() else NUMBERS.get(value)


async def edit(text, cart, budget, call, preview):
    items = cart["items"]
    qty = re.fullmatch(r"(?:make (?:it|that)|quantity) (\w+)(?: kar do)?|(?:isko )?(\w+) kar do", text)
    if qty and (amount := number(qty[1] or qty[2])):
        if len(items) != 1:
            return "Which dish should I set that quantity for?"
        await call("update_cart_item", {"dish_id": items[0]["dish_id"], "quantity": amount})
        return await preview()
    if not LESS.search(text) or not re.search(r"swap|replace|change|badal|make it|kar do", text):
        return None
    matches = [i for i in items if set(i["name"].lower().split()) & set(text.split())]
    choices = matches or items
    if len(choices) != 1:
        return "Which cart item should I make milder?"
    old = choices[0]
    menu = await call("get_menu", {"restaurant_id": cart["restaurant_id"]})
    available = budget - cart["total"] + old["line_total"]
    candidates = [d for d in menu["dishes"] if d["eligible"]
                  and d["spice_level"] < old["spice_level"]
                  and d["id"] not in {i["dish_id"] for i in items}
                  and d["price"] * old["quantity"] <= available]
    if not candidates:
        return "No milder match fits your limits here. Your cart is unchanged."
    best = max(candidates, key=lambda d: (d["rating"], -d["price"]))
    await call("replace_cart_item", {"dish_id": old["dish_id"], "replacement_id": best["id"], "milder": True})
    return await preview()


async def local_order(text, cart, budget, call, preview):
    """Only support clear, bounded requests when Groq is not configured."""
    venue = re.fullmatch(r"(?:order|get food) from ([^,]{2,80})(?:,.*)?", text)
    if venue:
        result = await call("search_restaurants", {"query": venue[1].strip()})
        found = [v for v in result["restaurants"] if v["name"].casefold() == venue[1].strip()]
        if len(found) != 1:
            return "No eligible restaurant matches that name. Which other restaurant should I check?"
        options = ", ".join(d["name"] for d in found[0]["matching_dishes"][:3])
        return f"Which dish would you like from this menu: {options}?"
    if cart["items"] or re.search(r"\b(?:don't|never|cancel|avoid|instead|show|list|recommend|from|not)\b", text):
        return "Language ordering is offline. Which dish would you like to review in Browse?"
    filters = {}
    eta = re.search(r"(\d+)\s*min", text)
    if eta:
        filters["max_eta"] = int(eta[1])
    if LESS.search(text) or "mild" in text:
        filters["max_spice"] = 2
    elif SPICY.search(text):
        filters["min_spice"] = 4
    if "dessert" in text:
        filters["cuisine"] = "Desserts"
    elif "chinese" in text:
        filters["cuisine"] = "Chinese"
    request = re.sub(r"\b(?:biryanis)\b", "biryani", text)
    dish = re.search(r"\b(?:(?:chicken|paneer|veg|egg|prawn|masala) )?(?:biryani|fried rice|curry|dosa|idli|pizza|burger|thali)\b", request)
    if dish:
        filters["query"] = dish[0]
    elif not ("cuisine" in filters or re.search(r"\b(?:lunch|dinner|food|something|kuch|meal)\b", text)
              and re.search(r"\b(?:veg|jain|vegetarian|mild|spicy|teekha|tikha)\b", text)):
        return "Which dish or cuisine would you like?"
    qty = re.search(r"\b(?:for|order|get|want) (\d+|one|two|three|four)\b", text)
    count = number(qty[1]) if qty else 1
    if not 1 <= count <= 20:
        return "How many servings between 1 and 20 would you like?"
    filters["max_price"] = max(0, (budget - DELIVERY) // count)
    filters["limit"] = 30
    result = await call("search_restaurants", filters)
    choices = [d for r in result["restaurants"] for d in r["matching_dishes"]
               if filters.get("query", "") in d["name"].casefold()]
    if not choices:
        return "No eligible match fits those limits. Your cart is unchanged."
    best = max(choices, key=lambda d: (d["rating"], -d["eta_minutes"], -d["price"]))
    await call("add_to_cart", {"dish_id": best["id"], "quantity": count})
    return await preview()
