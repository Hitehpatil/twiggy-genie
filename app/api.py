# """REST endpoints. All rules stay in service.py and accounts.py."""
# import asyncio, json, logging
# from fastapi.responses import StreamingResponse
# from fastapi import APIRouter, Depends, Header, HTTPException
# from pydantic import BaseModel
# from . import accounts, agent, service as svc

# router = APIRouter(prefix="/api")

# def me(authorization: str = Header("")) -> int:
#     try:
#         return svc.user_id(authorization.removeprefix("Bearer "))
#     except svc.Refused as e:
#         raise HTTPException(401, str(e))

# class Profile(BaseModel):
#     address: str = ""
#     diet: str
#     allergens: list[str] = []
#     city: str
#     budget: int = 500

# class Signup(Profile):
#     email: str
#     password: str

# class Login(BaseModel):
#     email: str
#     password: str

# class Item(BaseModel):
#     dish_id: str
#     quantity: int

# @router.post("/signup")
# def signup(b: Signup):
#     return {"token": accounts.signup(b.email, b.password, b.address, b.diet, b.allergens, b.city, b.budget)}

# @router.post("/login")
# def login(b: Login):
#     return {"token": accounts.login(b.email, b.password)}

# @router.get("/profile")
# def get_profile(uid: int = Depends(me)):
#     return accounts.profile(uid)

# @router.put("/profile")
# def put_profile(b: Profile, uid: int = Depends(me)):
#     return accounts.update_profile(uid, b.address, b.diet, b.allergens, b.city, b.budget)

# @router.get("/search")
# def search(query: str = "", cuisine: str = "", max_price: int | None = None, min_rating: float = 0,
#            max_eta: int | None = None, min_spice: int = 1, veg_only: bool = False, uid: int = Depends(me)):
#     return svc.search(uid, query, cuisine, max_price, min_rating, max_eta, min_spice, veg_only)

# @router.get("/restaurants/{rid}/menu")
# def menu(rid: str, uid: int = Depends(me)):
#     return svc.menu(uid, rid)

# @router.get("/cart")
# def cart(uid: int = Depends(me)):
#     return svc.view_cart(uid)

# @router.put("/cart")
# def set_item(b: Item, uid: int = Depends(me)):
#     return svc.set_item(uid, b.dish_id, b.quantity)

# @router.post("/orders/preview")
# def preview(acknowledged_total: int | None = None, uid: int = Depends(me)):
#     return svc.preview(uid, acknowledged_total)

# @router.post("/orders")
# def place(confirmation_id: str, uid: int = Depends(me)):
#     return svc.place(uid, confirmation_id)

# @router.get("/orders/{oid}")
# def track(oid: int, uid: int = Depends(me)):
#     return svc.track(uid, oid)

# @router.post("/orders/{oid}/cancel")
# def cancel(oid: int, uid: int = Depends(me)):
#     return svc.cancel(uid, oid)

# class Message(BaseModel):
#     text: str

# @router.post("/chat")
# async def chat(b: Message, authorization: str = Header(""), uid: int = Depends(me)):
#     return await agent.chat(authorization.removeprefix("Bearer "), uid, b.text[:1000])

# def sse(events):
#     async def lines():
#         async for e in events:
#             yield f"data: {json.dumps(e)}\n\n"
#     return StreamingResponse(lines(), media_type="text/event-stream")

# @router.post("/chat/stream")
# async def chat_stream(b: Message, authorization: str = Header(""), uid: int = Depends(me)):
#     queue = asyncio.Queue()
#     async def run():
#         try:
#             done = await agent.chat(authorization.removeprefix("Bearer "), uid, b.text[:1000], queue.put_nowait)
#         except Exception:
#             logging.exception("chat failed")
#             done = {"reply": "Genie is busy right now. Please try again in a minute."}
#         queue.put_nowait({"done": done})
#     async def events():
#         task = asyncio.create_task(run())
#         while True:
#             e = await queue.get()
#             yield e
#             if "done" in e: break
#     return sse(events())

# @router.get("/orders/{oid}/events")
# async def order_events(oid: int, uid: int = Depends(me)):
#     svc.track(uid, oid)  # fail early if it is not this user's order
#     async def events():
#         last = None
#         while last not in ("DELIVERED", "CANCELLED"):
#             o = svc.track(uid, oid)
#             if o["status"] != last:
#                 last = o["status"]
#                 yield o
#             await asyncio.sleep(3)
#     return sse(events())

# @router.get("/usual")
# def usual(uid: int = Depends(me)):
#     return svc.usual(uid)

# @router.get("/restaurants")
# def restaurants(uid: int = Depends(me)):
#     with svc.Session() as s:
#         u = s.get(svc.User, uid)
#         out = []
#         for r in s.query(svc.Restaurant).filter_by(city=u.city):
#             safe = [d for d in s.query(svc.Dish).filter_by(restaurant_id=r.id) if not svc.violation(u, d)]
#             if svc.is_open(r) and safe:
#                 out.append({"id": r.id, "name": r.name, "cuisine": r.cuisine, "rating": r.rating,
#                             "eta": svc.eta(u, r, min(d.prep_minutes for d in safe)),
#                             "from": min(d.price for d in safe), "safe": len(safe)})
#     return sorted(out, key=lambda x: -x["rating"])

# @router.get("/orders")
# def history(uid: int = Depends(me)):
#     with svc.Session() as s:
#         rows = s.query(svc.Order).filter_by(user_id=uid).order_by(svc.Order.placed_at.desc()).limit(20)
#         return [{"id": o.id, "total": o.total, "status": svc._status(o), "at": o.placed_at,
#                  "items": [f"{q} x {s.get(svc.Dish, d).name}" for d, q in o.items.items()]} for o in rows]

# @router.get("/plan")
# def plan(budget: int = 1500, days: int = 7, shuffle: int = 0, uid: int = Depends(me)):
#     """Week Autopilot: safe, non-repeating dinners whose total stays inside the budget."""
#     days = max(1, min(days, 7))
#     with svc.Session() as s:
#         u = s.get(svc.User, uid)
#         q = s.query(svc.Restaurant, svc.Dish).join(svc.Dish, svc.Dish.restaurant_id == svc.Restaurant.id)
#         pool = [svc._view(u, r, d) for r, d in q.filter(svc.Restaurant.city == u.city, svc.Restaurant.cuisine != "Desserts")
#                 if svc.is_open(r) and not svc.violation(u, d)]
#     pool.sort(key=lambda x: (-x["rating"], x["eta_minutes"], x["dish_id"]))
#     pool = pool[shuffle * 7 % max(1, len(pool)):] + pool[:shuffle * 7 % max(1, len(pool))]
#     cheap = min((x["price"] for x in pool), default=0)
#     picks, used, left = [], set(), budget
#     for day in range(days):
#         limit = max(cheap, left // (days - day))  # share what is left over the remaining days
#         for x in pool:
#             name = x["name"].split(" (")[0]
#             if name not in used and x["price"] <= min(limit, left):
#                 picks.append(x); used.add(name); left -= x["price"]
#                 break
#     return {"meals": picks, "total": budget - left, "left": left, "days": days}



"""REST endpoints. All rules stay in service.py and accounts.py."""
import asyncio, json, logging
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from . import accounts, agent, service as svc

router = APIRouter(prefix="/api")

def me(authorization: str = Header("")) -> int:
    try:
        return svc.user_id(authorization.removeprefix("Bearer "))
    except svc.Refused as e:
        raise HTTPException(401, str(e))

class Profile(BaseModel):
    address: str = ""
    diet: str
    allergens: list[str] = []
    city: str
    budget: int = 500

class Signup(Profile):
    email: str
    password: str

class Login(BaseModel):
    email: str
    password: str

class Item(BaseModel):
    dish_id: str
    quantity: int

@router.post("/signup")
def signup(b: Signup):
    return {"token": accounts.signup(b.email, b.password, b.address, b.diet, b.allergens, b.city, b.budget)}

@router.post("/login")
def login(b: Login):
    return {"token": accounts.login(b.email, b.password)}

@router.get("/profile")
def get_profile(uid: int = Depends(me)):
    return accounts.profile(uid)

@router.put("/profile")
def put_profile(b: Profile, uid: int = Depends(me)):
    return accounts.update_profile(uid, b.address, b.diet, b.allergens, b.city, b.budget)

@router.get("/search")
def search(query: str = "", cuisine: str = "", max_price: int | None = None, min_rating: float = 0,
           max_eta: int | None = None, min_spice: int = 1, veg_only: bool = False, uid: int = Depends(me)):
    return svc.search(uid, query, cuisine, max_price, min_rating, max_eta, min_spice, veg_only)

@router.get("/restaurants/{rid}/menu")
def menu(rid: str, uid: int = Depends(me)):
    return svc.menu(uid, rid)

@router.get("/cart")
def cart(uid: int = Depends(me)):
    return svc.view_cart(uid)

@router.put("/cart")
def set_item(b: Item, uid: int = Depends(me)):
    return svc.set_item(uid, b.dish_id, b.quantity)

@router.post("/orders/preview")
def preview(acknowledged_total: int | None = None, uid: int = Depends(me)):
    return svc.preview(uid, acknowledged_total)

@router.post("/orders")
def place(confirmation_id: str, uid: int = Depends(me)):
    return svc.place(uid, confirmation_id)

@router.get("/orders/{oid}")
def track(oid: int, uid: int = Depends(me)):
    return svc.track(uid, oid)

@router.post("/orders/{oid}/cancel")
def cancel(oid: int, uid: int = Depends(me)):
    return svc.cancel(uid, oid)

class Message(BaseModel):
    text: str

@router.post("/chat")
async def chat(b: Message, authorization: str = Header(""), uid: int = Depends(me)):
    return await agent.chat(authorization.removeprefix("Bearer "), uid, b.text[:1000])

def sse(events):
    async def lines():
        async for e in events:
            yield f"data: {json.dumps(e)}\n\n"
    return StreamingResponse(lines(), media_type="text/event-stream")

@router.post("/chat/stream")
async def chat_stream(b: Message, authorization: str = Header(""), uid: int = Depends(me)):
    queue = asyncio.Queue()
    async def run():
        try:
            done = await agent.chat(authorization.removeprefix("Bearer "), uid, b.text[:1000], queue.put_nowait)
        except Exception:
            logging.exception("chat failed")
            done = {"reply": "Genie is busy right now. Please try again in a minute."}
        queue.put_nowait({"done": done})
    async def events():
        task = asyncio.create_task(run())
        while True:
            e = await queue.get()
            yield e
            if "done" in e: break
    return sse(events())

@router.get("/orders/{oid}/events")
async def order_events(oid: int, uid: int = Depends(me)):
    svc.track(uid, oid)  # fail early if it is not this user's order
    async def events():
        last = None
        while last not in ("DELIVERED", "CANCELLED"):
            o = svc.track(uid, oid)
            if o["status"] != last:
                last = o["status"]
                yield o
            await asyncio.sleep(3)
    return sse(events())

@router.get("/usual")
def usual(uid: int = Depends(me)):
    return svc.usual(uid)

@router.get("/restaurants")
def restaurants(uid: int = Depends(me)):
    with svc.Session() as s:
        u = s.get(svc.User, uid)
        menu = {}
        q = s.query(svc.Dish).join(svc.Restaurant, svc.Dish.restaurant_id == svc.Restaurant.id)
        for d in q.filter(svc.Restaurant.city == u.city):
            if not svc.violation(u, d): menu.setdefault(d.restaurant_id, []).append(d)
        out = []
        for r in s.query(svc.Restaurant).filter_by(city=u.city):
            if safe := menu.get(r.id):
                out.append({"id": r.id, "name": r.name, "cuisine": r.cuisine, "rating": r.rating,
                            "open": svc.is_open(r), "eta": svc.eta(u, r, min(d.prep_minutes for d in safe)),
                            "km": round((svc.eta(u, r, 0)) / 3, 1), "from": min(d.price for d in safe),
                            "dishes": sorted({d.name for d in safe})})
    return sorted(out, key=lambda x: -x["rating"])

@router.get("/orders/{oid}/detail")
def detail(oid: int, uid: int = Depends(me)):
    svc.track(uid, oid)  # ownership check
    with svc.Session() as s:
        o, u = s.get(svc.Order, oid), s.get(svc.User, uid)
        account = s.get(accounts.Account, uid)
        dishes = [(s.get(svc.Dish, d), q) for d, q in o.items.items()]
        r = s.get(svc.Restaurant, dishes[0][0].restaurant_id)
        prep = max(d.prep_minutes for d, _ in dishes)
        return {"id": o.id, "restaurant": r.name, "total": o.total, "at": o.placed_at, "status": svc._status(o),
                "step": float(svc.os.getenv("SIM_STEP_SECONDS", "30")), "prep": prep, "eta": svc.eta(u, r, prep),
                "address": (account.address if account else "") or u.city,
                "items": [{"name": d.name, "qty": q, "price": d.price * q} for d, q in dishes]}

@router.get("/orders")
def history(uid: int = Depends(me)):
    with svc.Session() as s:
        rows = s.query(svc.Order).filter_by(user_id=uid).order_by(svc.Order.placed_at.desc()).limit(20)
        return [{"id": o.id, "total": o.total, "status": svc._status(o), "at": o.placed_at,
                 "items": [f"{q} x {s.get(svc.Dish, d).name}" for d, q in o.items.items()]} for o in rows]

@router.get("/plan")
def plan(budget: int = 1500, days: int = 7, shuffle: int = 0, uid: int = Depends(me)):
    """Week Autopilot: safe, non-repeating dinners whose total stays inside the budget."""
    days = max(1, min(days, 7))
    with svc.Session() as s:
        u = s.get(svc.User, uid)
        q = s.query(svc.Restaurant, svc.Dish).join(svc.Dish, svc.Dish.restaurant_id == svc.Restaurant.id)
        pool = [svc._view(u, r, d) for r, d in q.filter(svc.Restaurant.city == u.city, svc.Restaurant.cuisine != "Desserts")
                if svc.is_open(r) and not svc.violation(u, d)]
    pool.sort(key=lambda x: (-x["rating"], x["eta_minutes"], x["dish_id"]))
    pool = pool[shuffle * 7 % max(1, len(pool)):] + pool[:shuffle * 7 % max(1, len(pool))]
    cheap = min((x["price"] for x in pool), default=0)
    picks, used, left = [], set(), budget
    for day in range(days):
        limit = max(cheap, left // (days - day))  # share what is left over the remaining days
        for x in pool:
            name = x["name"].split(" (")[0]
            if name not in used and x["price"] <= min(limit, left):
                picks.append(x); used.add(name); left -= x["price"]
                break
    return {"meals": picks, "total": budget - left, "left": left, "days": days}