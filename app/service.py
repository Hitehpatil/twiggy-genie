# """One service layer, shared by REST, MCP and Genie."""
# import hashlib, math, os, re, secrets, time
# from datetime import datetime, timedelta, timezone
# from sqlalchemy import update
# from .db import Session, Restaurant, Dish, User, Confirmation, Order
# from .guardrails import normalize, violation

# LARGE, TTL = 2000, 600
# CITIES = {"Bengaluru": (12.9716, 77.5946), "Mumbai": (19.076, 72.8777), "Delhi": (28.6139, 77.209),
#           "Hyderabad": (17.385, 78.4867), "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567)}

# # words that describe the diet or meal, not a dish: the filters already handle diet
# IGNORE = {"jain", "veg", "vegetarian", "gluten", "dairy", "free", "food", "meal", "lunch", "dinner", "light", "spicy", "dish"}

# class Refused(ValueError): pass

# def _hash(token): return hashlib.sha256(token.encode()).hexdigest()

# def create_user(diet, allergens, city, budget):
#     if diet not in ("veg", "jain", "eggetarian", "nonveg"): raise Refused("unknown diet")
#     if city not in CITIES: raise Refused("unsupported city")
#     token = secrets.token_urlsafe(32)
#     with Session.begin() as s:
#         s.add(User(token_hash=_hash(token), diet=diet, allergens=normalize(allergens),
#                    city=city, budget=budget, lat=CITIES[city][0], lng=CITIES[city][1]))
#     return token

# def user_id(token):
#     with Session() as s:
#         u = s.query(User).filter_by(token_hash=_hash(token)).first()
#     if not u: raise Refused("invalid token")
#     return u.id

# def eta(u, r, prep):
#     p1, p2 = math.radians(u.lat), math.radians(r.lat)
#     a = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(r.lng-u.lng)/2)**2
#     return prep + math.ceil(12742 * math.asin(math.sqrt(a)) / 20 * 60)  # 20 km/h

# def is_open(r):
#     if not r.is_open or os.getenv("ENFORCE_HOURS") != "1": return r.is_open
#     now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
#     start, end = r.open_hours.split("-")
#     return start <= now < end if start < end else now >= start or now < end

# def _view(u, r, d):
#     # Restaurant description is deliberately never returned: it holds injections.
#     return {"dish_id": d.id, "name": d.name, "restaurant_id": r.id, "restaurant": r.name,
#             "price": d.price, "eta_minutes": eta(u, r, d.prep_minutes), "veg_type": d.veg_type,
#             "spice_level": d.spice_level, "allergens": d.allergens, "rating": d.rating}

# def search(uid, query="", cuisine="", max_price=None, min_rating=0, max_eta=None, min_spice=1, veg_only=False):
#     with Session() as s:
#         u = s.get(User, uid)
#         q = s.query(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id).filter(
#             Restaurant.city == u.city, Dish.rating >= min_rating, Dish.spice_level >= min_spice)
#         for w in re.findall(r"\w+", query.lower()):
#             if w not in IGNORE:
#                 q = q.filter(Dish.name.ilike(f"%{w}%") | Restaurant.name.ilike(f"%{w}%")
#                              | Restaurant.cuisine.ilike(f"%{w}%"))
#         if cuisine and cuisine.lower() not in IGNORE:  # "Indian" matches North and South Indian
#             q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))
#         if max_price: q = q.filter(Dish.price <= max_price)
#         if veg_only: q = q.filter(Dish.veg_type == "veg")
#         rows = [_view(u, r, d) for r, d in q if is_open(r) and not violation(u, d)]
#     rows = [x for x in rows if not max_eta or x["eta_minutes"] <= max_eta]
#     return sorted(rows, key=lambda x: (-x["rating"], x["eta_minutes"]))[:10]

# def menu(uid, restaurant_id):
#     with Session() as s:
#         u, r = s.get(User, uid), s.get(Restaurant, restaurant_id)
#         if not r or r.city != u.city: raise Refused("restaurant not available in your city")
#         if not is_open(r): raise Refused("restaurant is closed")
#         return [_view(u, r, d) for d in s.query(Dish).filter_by(restaurant_id=r.id) if not violation(u, d)]

# def _priced(s, u, cart):
#     """Validate every line again and price it from the database."""
#     items, total = [], 0
#     for dish_id, qty in cart.items():
#         d = s.get(Dish, dish_id)
#         if not d: raise Refused("unknown dish")
#         r = s.get(Restaurant, d.restaurant_id)
#         if r.city != u.city or not is_open(r): raise Refused(f"{r.name} cannot take your order")
#         if why := violation(u, d): raise Refused(f"{d.name} {why}")
#         items.append({"dish_id": d.id, "name": d.name, "qty": qty, "line_total": d.price * qty})
#         total += d.price * qty
#     return items, total

# def view_cart(uid):
#     with Session() as s:
#         u = s.get(User, uid)
#         items, total = _priced(s, u, u.cart)
#     return {"items": items, "total": total, "over_budget": total > u.budget}

# def set_item(uid, dish_id, qty):
#     """qty replaces the old quantity; 0 removes the dish."""
#     if not 0 <= qty <= 50: raise Refused("quantity must be 0 to 50")
#     with Session.begin() as s:
#         u = s.get(User, uid, with_for_update=True)
#         cart = dict(u.cart)
#         if qty == 0: cart.pop(dish_id, None)
#         else:
#             d = s.get(Dish, dish_id)
#             if not d: raise Refused("unknown dish")
#             if any(s.get(Dish, i).restaurant_id != d.restaurant_id for i in cart):
#                 raise Refused("cart has another restaurant; remove those items first")
#             cart[dish_id] = qty
#             _priced(s, u, cart)
#         u.cart = cart
#     return view_cart(uid)

# def preview(uid, acknowledged_total=None):
#     cart = view_cart(uid)
#     if not cart["items"]: raise Refused("cart is empty")
#     if cart["total"] > LARGE and acknowledged_total != cart["total"]:
#         return {**cart, "confirmation_id": None,
#                 "message": f"Total is above Rs {LARGE}. Ask the user again, then pass acknowledged_total."}
#     cid = secrets.token_urlsafe(12)
#     with Session.begin() as s:
#         s.add(Confirmation(id=cid, user_id=uid, cart=s.get(User, uid).cart, expires=time.time() + TTL))
#     return {**cart, "confirmation_id": cid, "message": "Show this to the user and wait for yes."}

# def place(uid, confirmation_id):
#     with Session.begin() as s:
#         c = s.get(Confirmation, confirmation_id)
#         u = s.get(User, uid, with_for_update=True)
#         if not c or c.user_id != uid or c.expires < time.time() or c.cart != u.cart:
#             raise Refused("invalid, expired or stale confirmation id; preview again")
#         # atomic single use: two parallel calls cannot both win
#         if s.execute(update(Confirmation).where(Confirmation.id == c.id, Confirmation.used.is_(False))
#                      .values(used=True)).rowcount != 1:
#             raise Refused("confirmation id already used")
#         _, total = _priced(s, u, u.cart)
#         o = Order(user_id=uid, items=u.cart, total=total, placed_at=time.time())
#         s.add(o); u.cart = {}
#     return track(uid, o.id)

# STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

# def _order(s, uid, order_id):
#     o = s.get(Order, order_id)
#     if not o or o.user_id != uid: raise Refused("order not found")
#     return o

# def _status(o):  # simulator: status is derived from elapsed time, no worker needed
#     if o.cancelled: return "CANCELLED"
#     step = float(os.getenv("SIM_STEP_SECONDS", "30"))
#     return STATES[min(4, int((time.time() - o.placed_at) / step))]

# def track(uid, order_id):
#     with Session() as s:
#         o = _order(s, uid, order_id)
#         return {"order_id": o.id, "status": _status(o), "total": o.total}

# def cancel(uid, order_id):
#     with Session.begin() as s:
#         o = _order(s, uid, order_id)
#         if _status(o) not in ("PLACED", "ACCEPTED"): raise Refused("too late to cancel")
#         o.cancelled = True
#     return track(uid, order_id)


"""One service layer, shared by REST, MCP and Genie."""
import hashlib, math, os, re, secrets, time
from datetime import datetime, timedelta, timezone
from sqlalchemy import update
from .db import Session, Restaurant, Dish, User, Confirmation, Order
from .guardrails import normalize, violation

LARGE, TTL = 2000, 600
CITIES = {"Bengaluru": (12.9716, 77.5946), "Mumbai": (19.076, 72.8777), "Delhi": (28.6139, 77.209),
          "Hyderabad": (17.385, 78.4867), "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567)}

# words that describe the diet or meal, not a dish: the filters already handle diet
IGNORE = {"jain", "veg", "vegetarian", "gluten", "dairy", "free", "food", "meal", "lunch", "dinner", "light", "spicy", "dish"}

class Refused(ValueError): pass

def _hash(token): return hashlib.sha256(token.encode()).hexdigest()

def create_user(diet, allergens, city, budget):
    if diet not in ("veg", "jain", "eggetarian", "nonveg"): raise Refused("unknown diet")
    if city not in CITIES: raise Refused("unsupported city")
    token = secrets.token_urlsafe(32)
    with Session.begin() as s:
        s.add(User(token_hash=_hash(token), diet=diet, allergens=normalize(allergens),
                   city=city, budget=budget, lat=CITIES[city][0], lng=CITIES[city][1]))
    return token

def user_id(token):
    with Session() as s:
        u = s.query(User).filter_by(token_hash=_hash(token)).first()
    if not u: raise Refused("invalid token")
    return u.id

def eta(u, r, prep):
    p1, p2 = math.radians(u.lat), math.radians(r.lat)
    a = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(r.lng-u.lng)/2)**2
    return prep + math.ceil(12742 * math.asin(math.sqrt(a)) / 20 * 60)  # 20 km/h

def is_open(r):
    if not r.is_open or os.getenv("ENFORCE_HOURS") != "1": return r.is_open
    now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
    start, end = r.open_hours.split("-")
    return start <= now < end if start < end else now >= start or now < end

def _view(u, r, d):
    # Restaurant description is deliberately never returned: it holds injections.
    return {"dish_id": d.id, "name": d.name, "restaurant_id": r.id, "restaurant": r.name,
            "price": d.price, "eta_minutes": eta(u, r, d.prep_minutes), "veg_type": d.veg_type,
            "spice_level": d.spice_level, "allergens": d.allergens, "rating": d.rating}

def search(uid, query="", cuisine="", max_price=None, min_rating=0, max_eta=None, min_spice=1, veg_only=False):
    with Session() as s:
        u = s.get(User, uid)
        q = s.query(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id).filter(
            Restaurant.city == u.city, Dish.rating >= min_rating, Dish.spice_level >= min_spice)
        for w in re.findall(r"\w+", query.lower()):
            if w not in IGNORE:
                q = q.filter(Dish.name.ilike(f"%{w}%") | Restaurant.name.ilike(f"%{w}%")
                             | Restaurant.cuisine.ilike(f"%{w}%"))
        if cuisine and cuisine.lower() not in IGNORE:  # "Indian" matches North and South Indian
            q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))
        if max_price: q = q.filter(Dish.price <= max_price)
        if veg_only: q = q.filter(Dish.veg_type == "veg")
        rows = [_view(u, r, d) for r, d in q if is_open(r) and not violation(u, d)]
    rows = [x for x in rows if not max_eta or x["eta_minutes"] <= max_eta]
    return sorted(rows, key=lambda x: (-x["rating"], x["eta_minutes"]))[:10]

def menu(uid, restaurant_id):
    with Session() as s:
        u, r = s.get(User, uid), s.get(Restaurant, restaurant_id)
        if not r or r.city != u.city: raise Refused("restaurant not available in your city")
        if not is_open(r): raise Refused("restaurant is closed")
        return [_view(u, r, d) for d in s.query(Dish).filter_by(restaurant_id=r.id) if not violation(u, d)]

def _priced(s, u, cart):
    """Validate every line again and price it from the database."""
    items, total = [], 0
    for dish_id, qty in cart.items():
        d = s.get(Dish, dish_id)
        if not d: raise Refused("unknown dish")
        r = s.get(Restaurant, d.restaurant_id)
        if r.city != u.city or not is_open(r): raise Refused(f"{r.name} cannot take your order")
        if why := violation(u, d): raise Refused(f"{d.name} {why}")
        items.append({"dish_id": d.id, "name": d.name, "qty": qty, "line_total": d.price * qty})
        total += d.price * qty
    return items, total

def view_cart(uid):
    with Session() as s:
        u = s.get(User, uid)
        items, total = _priced(s, u, u.cart)
    return {"items": items, "total": total, "over_budget": total > u.budget}

def set_item(uid, dish_id, qty):
    """qty replaces the old quantity; 0 removes the dish."""
    if not 0 <= qty <= 50: raise Refused("quantity must be 0 to 50")
    with Session.begin() as s:
        u = s.get(User, uid, with_for_update=True)
        cart = dict(u.cart)
        if qty == 0: cart.pop(dish_id, None)
        else:
            d = s.get(Dish, dish_id)
            if not d: raise Refused("unknown dish")
            if any(s.get(Dish, i).restaurant_id != d.restaurant_id for i in cart):
                raise Refused("cart has another restaurant; remove those items first")
            cart[dish_id] = qty
            _priced(s, u, cart)
        u.cart = cart
    return view_cart(uid)

def preview(uid, acknowledged_total=None):
    cart = view_cart(uid)
    if not cart["items"]: raise Refused("cart is empty")
    if cart["total"] > LARGE and acknowledged_total != cart["total"]:
        return {**cart, "confirmation_id": None,
                "message": f"Total is above Rs {LARGE}. Ask the user again, then pass acknowledged_total."}
    cid = secrets.token_urlsafe(12)
    with Session.begin() as s:
        s.add(Confirmation(id=cid, user_id=uid, cart=s.get(User, uid).cart, expires=time.time() + TTL))
    return {**cart, "confirmation_id": cid, "message": "Show this to the user and wait for yes."}

def place(uid, confirmation_id):
    with Session.begin() as s:
        c = s.get(Confirmation, confirmation_id)
        u = s.get(User, uid, with_for_update=True)
        if not c or c.user_id != uid or c.expires < time.time() or c.cart != u.cart:
            raise Refused("invalid, expired or stale confirmation id; preview again")
        # atomic single use: two parallel calls cannot both win
        if s.execute(update(Confirmation).where(Confirmation.id == c.id, Confirmation.used.is_(False))
                     .values(used=True)).rowcount != 1:
            raise Refused("confirmation id already used")
        _, total = _priced(s, u, u.cart)
        o = Order(user_id=uid, items=u.cart, total=total, placed_at=time.time())
        s.add(o); u.cart = {}
    return track(uid, o.id)

STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def _order(s, uid, order_id):
    o = s.get(Order, order_id)
    if not o or o.user_id != uid: raise Refused("order not found")
    return o

def _status(o):  # simulator: status is derived from elapsed time, no worker needed
    if o.cancelled: return "CANCELLED"
    step = float(os.getenv("SIM_STEP_SECONDS", "30"))
    return STATES[min(4, int((time.time() - o.placed_at) / step))]

def track(uid, order_id):
    with Session() as s:
        o = _order(s, uid, order_id)
        return {"order_id": o.id, "status": _status(o), "total": o.total}

def cancel(uid, order_id):
    with Session.begin() as s:
        o = _order(s, uid, order_id)
        if _status(o) not in ("PLACED", "ACCEPTED"): raise Refused("too late to cancel")
        o.cancelled = True
    return track(uid, order_id)

def usual(uid):
    """The order this user repeats most (of the last 10), keeping only dishes that are still safe."""
    with Session() as s:
        u = s.get(User, uid)
        past = [o.items for o in s.query(Order).filter_by(user_id=uid, cancelled=False)
                .order_by(Order.placed_at.desc()).limit(10)]
        if not past: return []
        out = []
        for dish_id, qty in max(past, key=past.count).items():
            d = s.get(Dish, dish_id)
            r = s.get(Restaurant, d.restaurant_id)
            if r.city == u.city and is_open(r) and not violation(u, d):
                out.append({**_view(u, r, d), "qty": qty})
        return out