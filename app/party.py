"""Table Mode: friends add dishes by link; each dish is checked against the person who adds it."""
import secrets, time
from fastapi import APIRouter, Depends
from sqlalchemy import JSON, update
from sqlalchemy.orm import Mapped, mapped_column
from .api import me
from .db import Base, Session, User, Dish, Restaurant, Confirmation, Order
from .guardrails import violation
from .service import Refused, LARGE, TTL, is_open, track

router = APIRouter(prefix="/api/party")

class Party(Base):
    __tablename__ = "parties"
    code: Mapped[str] = mapped_column(primary_key=True)
    host_id: Mapped[int]; city: Mapped[str]
    lines: Mapped[list] = mapped_column(JSON, default=list)
    order_id: Mapped[int | None]

def _get(s, code, uid, lock=False):
    p, u = s.get(Party, code, with_for_update=lock), s.get(User, uid)
    if not p or p.city != u.city: raise Refused("table not found in your city")
    return p, u

def _check(s, p, line):
    d = s.get(Dish, line["dish_id"])
    if not d: raise Refused("unknown dish")
    r, u = s.get(Restaurant, d.restaurant_id), s.get(User, line["user_id"])
    if r.city != p.city or not is_open(r): raise Refused("restaurant cannot take orders")
    if why := violation(u, d): raise Refused(f"{d.name} {why} ({line['who']})")
    return d

def _view(s, p, uid):
    out = []
    for i, line in enumerate(p.lines):
        d = s.get(Dish, line["dish_id"])
        out.append({"index": i, "who": line["who"], "name": d.name, "price": d.price, "mine": line["user_id"] == uid})
    return {"code": p.code, "host": p.host_id == uid, "lines": out,
            "total": sum(x["price"] for x in out), "order_id": p.order_id}

@router.post("")
def create(uid: int = Depends(me)):
    with Session.begin() as s:
        p = Party(code=secrets.token_urlsafe(8), host_id=uid, city=s.get(User, uid).city, lines=[])
        s.add(p)
    return {"code": p.code, "city": p.city}

@router.get("/{code}/city")
def city(code: str):
    with Session() as s:
        p = s.get(Party, code)
        if not p: raise Refused("table not found")
        return {"city": p.city}

@router.get("/{code}")
def show(code: str, uid: int = Depends(me)):
    with Session() as s:
        return _view(s, _get(s, code, uid)[0], uid)

@router.post("/{code}/add")
def add(code: str, dish_id: str, who: str, uid: int = Depends(me)):
    with Session.begin() as s:
        p, _ = _get(s, code, uid, lock=True)
        if p.order_id or len(p.lines) >= 30: raise Refused("table is closed or full")
        line = {"user_id": uid, "who": who[:20], "dish_id": dish_id}
        d = _check(s, p, line)
        if p.lines and s.get(Dish, p.lines[0]["dish_id"]).restaurant_id != d.restaurant_id:
            raise Refused("this table is ordering from another restaurant")
        p.lines = p.lines + [line]
        return _view(s, p, uid)

@router.post("/{code}/remove")
def remove(code: str, index: int, uid: int = Depends(me)):
    with Session.begin() as s:
        p, _ = _get(s, code, uid, lock=True)
        if p.order_id or not 0 <= index < len(p.lines) or uid not in (p.host_id, p.lines[index]["user_id"]):
            raise Refused("you cannot remove that")
        p.lines = p.lines[:index] + p.lines[index + 1:]
        return _view(s, p, uid)

def _host(s, code, uid):
    p, _ = _get(s, code, uid, lock=True)
    if p.host_id != uid or p.order_id or not p.lines: raise Refused("only the host can order an open, filled table")
    total = sum(_check(s, p, line).price for line in p.lines)
    return p, total

@router.post("/{code}/preview")
def preview(code: str, acknowledged_total: int | None = None, uid: int = Depends(me)):
    with Session.begin() as s:
        p, total = _host(s, code, uid)
        if total > LARGE and acknowledged_total != total:
            return {"total": total, "confirmation_id": None}
        c = Confirmation(id=secrets.token_urlsafe(12), user_id=uid, cart={"party": code, "lines": p.lines},
                         expires=time.time() + TTL)
        s.add(c)
    return {"total": total, "confirmation_id": c.id}

@router.post("/{code}/place")
def place(code: str, confirmation_id: str, uid: int = Depends(me)):
    with Session.begin() as s:
        p, total = _host(s, code, uid)
        c = s.get(Confirmation, confirmation_id)
        if not c or c.user_id != uid or c.expires < time.time() or c.cart != {"party": code, "lines": p.lines}:
            raise Refused("table changed or confirmation expired; preview again")
        if s.execute(update(Confirmation).where(Confirmation.id == c.id, Confirmation.used.is_(False))
                     .values(used=True)).rowcount != 1:
            raise Refused("already ordered")
        items = {}
        for line in p.lines: items[line["dish_id"]] = items.get(line["dish_id"], 0) + 1
        o = Order(user_id=uid, items=items, total=total, placed_at=time.time())
        s.add(o); s.flush(); p.order_id = o.id
    return track(uid, o.id)