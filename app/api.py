"""REST endpoints. All rules stay in service.py and accounts.py."""
import asyncio, json, logging
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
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