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
#         menu = {}
#         q = s.query(svc.Dish).join(svc.Restaurant, svc.Dish.restaurant_id == svc.Restaurant.id)
#         for d in q.filter(svc.Restaurant.city == u.city):
#             if not svc.violation(u, d): menu.setdefault(d.restaurant_id, []).append(d)
#         out = []
#         for r in s.query(svc.Restaurant).filter_by(city=u.city):
#             if safe := menu.get(r.id):
#                 out.append({"id": r.id, "name": r.name, "cuisine": r.cuisine, "rating": r.rating,
#                             "open": svc.is_open(r), "eta": svc.eta(u, r, min(d.prep_minutes for d in safe)),
#                             "km": round((svc.eta(u, r, 0)) / 3, 1), "from": min(d.price for d in safe),
#                             "dishes": sorted({d.name for d in safe})})
#     return sorted(out, key=lambda x: -x["rating"])

# @router.get("/orders/{oid}/detail")
# def detail(oid: int, uid: int = Depends(me)):
#     svc.track(uid, oid)  # ownership check
#     with svc.Session() as s:
#         o, u = s.get(svc.Order, oid), s.get(svc.User, uid)
#         account = s.get(accounts.Account, uid)
#         dishes = [(s.get(svc.Dish, d), q) for d, q in o.items.items()]
#         r = s.get(svc.Restaurant, dishes[0][0].restaurant_id)
#         prep = max(d.prep_minutes for d, _ in dishes)
#         return {"id": o.id, "restaurant": r.name, "total": o.total, "at": o.placed_at, "status": svc._status(o),
#                 "step": float(svc.os.getenv("SIM_STEP_SECONDS", "30")), "prep": prep, "eta": svc.eta(u, r, prep),
#                 "address": (account.address if account else "") or u.city,
#                 "items": [{"name": d.name, "qty": q, "price": d.price * q} for d, q in dishes]}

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



# checking geming code
"""REST endpoints. All rules stay in service.py and accounts.py."""
import asyncio, json, logging, re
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
        limit = max(cheap, left // (days - day))
        for x in pool:
            name = x["name"].split(" (")[0]
            if name not in used and x["price"] <= min(limit, left):
                picks.append(x); used.add(name); left -= x["price"]
                break
    return {"meals": picks, "total": budget - left, "left": left, "days": days}

# ---------- SafeSwap: rule-based closest safe substitute (0-100 honest score) ----------
def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", (text or "").lower()) if len(w) > 2}

@router.get("/safeswap")
def safeswap(query: str = "", uid: int = Depends(me)):
    """Rule-based matching: pair blocked dishes with closest open safe dish by cuisine, name, spice, price, rating, ETA."""
    q_words = _tokens(query)
    with svc.Session() as s:
        u = s.get(svc.User, uid)
        rows = s.query(svc.Restaurant, svc.Dish).join(svc.Dish, svc.Dish.restaurant_id == svc.Restaurant.id) \
                .filter(svc.Restaurant.city == u.city).all()
        safe_pool, blocked_pool = [], []
        for r, d in rows:
            why = svc.violation(u, d)
            if why:
                blocked_pool.append((r, d, why))
            elif svc.is_open(r):
                safe_pool.append((r, d, svc._view(u, r, d)))

        if q_words:
            def hit(r, d):
                text = f"{d.name} {r.name} {r.cuisine}"
                return len(q_words & _tokens(text)) or any(w in text.lower() for w in q_words)
            matched = [(r, d, why) for r, d, why in blocked_pool if hit(r, d)]
            matched.sort(key=lambda x: (not svc.is_open(x[0]), -len(q_words & _tokens(x[1].name)), -x[1].rating))
        else:
            matched = sorted(blocked_pool, key=lambda x: (not svc.is_open(x[0]), -x[1].rating))

        pairs = []
        used_safe_ids = set()
        for br, bd, why in matched[:4]:
            b_words = _tokens(bd.name)
            best, best_score, best_reasons = None, -1.0, []
            for sr, sd, sv in safe_pool:
                if sd.id in used_safe_ids:
                    continue
                # Honest 0-100 weighted sum (no artificial floor):
                # 35 cuisine + 20 word overlap + 20 spice + 15 price + 6 rating + 4 speed = 100
                score = 0.0
                reasons = []
                if sr.cuisine == br.cuisine:
                    score += 35
                    reasons.append(f"Same cuisine ({sr.cuisine})")
                overlap = len(b_words & _tokens(sd.name))
                if overlap:
                    score += min(20, overlap * 10)
                    reasons.append("Similar dish")
                spice_gap = abs((sd.spice_level or 1) - (bd.spice_level or 1))
                score += max(0, 20 - spice_gap * 6)
                if spice_gap == 0:
                    reasons.append("Same spice level")
                price_gap = abs(sd.price - bd.price)
                score += max(0, 15 - price_gap / 25)
                if sd.price < bd.price:
                    reasons.append(f"₹{bd.price - sd.price} cheaper")
                elif price_gap <= 40:
                    reasons.append("Similar price")
                score += min(6, (sd.rating or 0) * 1.2)
                score += max(0, 4 - sv["eta_minutes"] / 15)
                if score > best_score:
                    best, best_score, best_reasons = sv, score, reasons

            if best:
                used_safe_ids.add(best["dish_id"])
            pairs.append({
                "blocked": {
                    "dish_id": bd.id, "name": bd.name, "restaurant": br.name,
                    "cuisine": br.cuisine, "price": bd.price, "veg_type": bd.veg_type,
                    "spice_level": bd.spice_level, "allergens": bd.allergens,
                    "rating": bd.rating, "reason": str(why),
                },
                "swap": best,
                "match_score": int(round(max(0, min(100, best_score)))) if best else 0,
                "match_reasons": best_reasons[:3] or ["Verified safe", "Top rated nearby"],
            })

        return {
            "query": query,
            "diet": u.diet,
            "allergens": u.allergens,
            "pairs": pairs,
            "total_blocked_in_city": len(blocked_pool),
            "total_safe_open": len(safe_pool),
        }

# ---------- Fixed-template Kitchen Safety Card (5 languages; not sent automatically) ----------
_LANG_META = {
    "en": ("English", "en-IN"),
    "hi": ("हिन्दी", "hi-IN"),
    "mr": ("मराठी", "mr-IN"),
    "ta": ("தமிழ்", "ta-IN"),
    "kn": ("ಕನ್ನಡ", "kn-IN"),
}
_ALG_TR = {
    "peanut":    {"en": "peanut",    "hi": "मूंगफली (peanut)",         "mr": "शेंगदाणे (peanut)",         "ta": "வேர்க்கடலை (peanut)",     "kn": "ಶೇಂಗಾ (peanut)"},
    "tree_nut":  {"en": "tree nuts", "hi": "मेवे (nuts/cashew)",        "mr": "सुकामेवा (nuts/cashew)",    "ta": "கொட்டைகள் (tree nuts)",    "kn": "ಒಣಹಣ್ಣುಗಳು (tree nuts)"},
    "dairy":     {"en": "dairy",     "hi": "दूध/घी/पनीर (dairy)",       "mr": "दुग्धजन्य पदार्थ (dairy)",  "ta": "பால் பொருட்கள் (dairy)",   "kn": "ಹಾಲಿನ ಉತ್ಪನ್ನಗಳು (dairy)"},
    "egg":       {"en": "egg",       "hi": "अंडा (egg)",                "mr": "अंडे (egg)",                "ta": "முட்டை (egg)",             "kn": "ಮೊಟ್ಟೆ (egg)"},
    "gluten":    {"en": "gluten",    "hi": "ग्लूटेन/मैदा (gluten)",     "mr": "ग्लूटेन/मैदा (gluten)",     "ta": "குளூட்டன்/மைதா (gluten)",  "kn": "ಗ್ಲುಟನ್/ಮೈದಾ (gluten)"},
    "soy":       {"en": "soy",       "hi": "सोया (soy)",                "mr": "सोया (soy)",                "ta": "சோயா (soy)",               "kn": "ಸೋಯಾ (soy)"},
    "shellfish": {"en": "shellfish", "hi": "शेलफिश/झींगा (shellfish)",  "mr": "कोळंबी/शेलफिश (shellfish)", "ta": "இறால்/கடல் உணவு (shellfish)", "kn": "ಸಿಗಡಿ/ಚಿಪ್ಪುಮೀನು (shellfish)"},
}
_DIET_LINE = {
    "jain": {
        "en": "STRICT JAIN PREP: No onion, no garlic, no root vegetables. Use clean utensils.",
        "hi": "सख्त जैन तैयारी: प्याज़, लहसुन और जड़ वाली सब्ज़ी बिल्कुल न डालें। अलग बर्तन इस्तेमाल करें।",
        "mr": "कडक जैन पद्धत: कांदा, लसूण आणि कंदमुळे अजिबात वापरू नका. वेगळे भांडे वापरा.",
        "ta": "கண்டிப்பான ஜெயின் உணவு: வெங்காயம், பூண்டு, கிழங்கு வகைகள் சேர்க்க வேண்டாம். தனிப் பாத்திரம் பயன்படுத்தவும்.",
        "kn": "ಕಟ್ಟುನಿಟ್ಟಾದ ಜೈನ್ ಆಹಾರ: ಈರುಳ್ಳಿ, ಬೆಳ್ಳುಳ್ಳಿ, ಗೆಡ್ಡೆ ತರಕಾರಿಗಳನ್ನು ಬಳಸಬೇಡಿ. ಬೇರೆ ಪಾತ್ರೆ ಬಳಸಿ.",
    },
    "veg": {
        "en": "PURE VEGETARIAN: No meat, fish, or egg. Keep separate from non-veg prep.",
        "hi": "शुद्ध शाकाहारी: मांस, मछली या अंडा न डालें। नॉन-वेज से अलग पकाएं।",
        "mr": "शुद्ध शाकाहारी: मांस, मासे किंवा अंडी वापरू नका. नॉन-वेजपासून वेगळे शिजवा.",
        "ta": "சுத்த சைவம்: இறைச்சி, மீன், முட்டை சேர்க்க வேண்டாம். அசைவத்திலிருந்து தனியாக சமைக்கவும்.",
        "kn": "ಶುದ್ಧ ಸಸ್ಯಾಹಾರಿ: ಮಾಂಸ, ಮೀನು, ಮೊಟ್ಟೆ ಬಳಸಬೇಡಿ. ಮಾಂಸಾಹಾರದಿಂದ ಬೇರೆ ಬೇಯಿಸಿ.",
    },
    "eggetarian": {
        "en": "EGGETARIAN: Eggs allowed, strictly no meat or seafood.",
        "hi": "एगेटेरियन: अंडा ठीक है, मांस या मछली बिल्कुल न डालें।",
        "mr": "अंडाहारी: अंडे चालतील, मांस किंवा मासे अजिबात वापरू नका.",
        "ta": "முட்டை மட்டும்: முட்டை சேர்க்கலாம், இறைச்சி அல்லது மீன் சேர்க்க வேண்டாம்.",
        "kn": "ಮೊಟ್ಟೆ ಮಾತ್ರ: ಮೊಟ್ಟೆ ಬಳಸಬಹುದು, ಮಾಂಸ ಅಥವಾ ಮೀನು ಬೇಡ.",
    },
    "nonveg": {
        "en": "No dietary restriction beyond allergies listed below.",
        "hi": "नीचे दी गई एलर्जी के अलावा कोई अन्य डाइट पाबंदी नहीं है।",
        "mr": "खालील अ‍ॅलर्जीशिवाय इतर कोणतेही आहार निर्बंध नाहीत.",
        "ta": "கீழே உள்ள ஒவ்வாமை தவிர வேறு உணவு கட்டுப்பாடு இல்லை.",
        "kn": "ಕೆಳಗಿನ ಅಲರ್ಜಿ ಹೊರತುಪಡಿಸಿ ಬೇರೆ ಆಹಾರ ನಿರ್ಬಂಧ ಇಲ್ಲ.",
    },
}
_ALG_TMPL = {
    "en": ("KITCHEN SAFETY CARD", "STRICT ALLERGY ALERT: Absolutely NO {list}.", "Use a clean pan, separate oil, and wash hands/ladles to prevent cross-contamination.", "Thank you for keeping this meal safe!"),
    "hi": ("रसोई सुरक्षा कार्ड", "सख्त एलर्जी चेतावनी: खाने में {list} बिल्कुल न डालें।", "क्रॉस-कंटैमिनेशन से बचने के लिए साफ कढ़ाई, अलग तेल और अलग चम्मच का उपयोग करें।", "सुरक्षित भोजन बनाने के लिए धन्यवाद!"),
    "mr": ("स्वयंपाकघर सुरक्षा कार्ड", "कडक अ‍ॅलर्जी सूचना: अन्नात {list} अजिबात वापरू नका.", "मिश्रण टाळण्यासाठी स्वच्छ कढई, वेगळे तेल आणि वेगळा चमचा वापरा.", "सुरक्षित जेवणासाठी धन्यवाद!"),
    "ta": ("சமையலறை பாதுகாப்பு அட்டை", "கடுமையான ஒவ்வாமை எச்சரிக்கை: {list} முற்றிலும் சேர்க்க வேண்டாம்.", "கலப்பைத் தவிர்க்க சுத்தமான வாணலி, தனி எண்ணெய் மற்றும் தனி கரண்டி பயன்படுத்தவும்.", "பாதுகாப்பான உணவுக்கு நன்றி!"),
    "kn": ("ಅಡುಗೆಮನೆ ಸುರಕ್ಷತಾ ಕಾರ್ಡ್", "ಕಟ್ಟುನಿಟ್ಟಾದ ಅಲರ್ಜಿ ಎಚ್ಚರಿಕೆ: {list} ಖಂಡಿತವಾಗಿ ಬಳಸಬೇಡಿ.", "ಮಿಶ್ರಣ ತಪ್ಪಿಸಲು ಸ್ವಚ್ಛ ಬಾಣಲೆ, ಬೇರೆ ಎಣ್ಣೆ ಮತ್ತು ಬೇರೆ ಸೌಟು ಬಳಸಿ.", "ಸುರಕ್ಷಿತ ಊಟಕ್ಕಾಗಿ ಧನ್ಯವಾದಗಳು!"),
}

@router.get("/safety-card")
def safety_card(lang: str = "en", uid: int = Depends(me)):
    """Build a copyable kitchen note from fixed translated templates using the user's saved profile."""
    code = lang if lang in _LANG_META else "en"
    with svc.Session() as s:
        u = s.get(svc.User, uid)
        diet, allergens, city = u.diet, list(u.allergens or []), u.city
    title, alg_fmt, clean_line, thanks = _ALG_TMPL[code]
    lines = [_DIET_LINE.get(diet, _DIET_LINE["veg"])[code]]
    if allergens:
        names = ", ".join(_ALG_TR.get(a, {}).get(code, a) for a in allergens)
        lines.append(alg_fmt.format(list=names))
        lines.append(clean_line)
    note_text = f"[{title}]\n" + "\n".join(f"• {ln}" for ln in lines) + f"\n{thanks}"
    return {
        "lang": code,
        "lang_name": _LANG_META[code][0],
        "speech_lang": _LANG_META[code][1],
        "title": title,
        "diet": diet,
        "allergens": allergens,
        "city": city,
        "lines": lines,
        "footer": thanks,
        "copy_text": note_text,
        "note": "Copy or show this note — it is not sent to the restaurant automatically.",
        "langs": [{"code": k, "name": v[0]} for k, v in _LANG_META.items()],
    }