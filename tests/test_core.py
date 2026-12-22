import os
os.environ["DATABASE_URL"] = "sqlite:///test.db"
import pytest
from app import service as svc
from app.db import init_db

init_db()

def user(diet="veg", allergens=(), city="Bengaluru"):
    return svc.user_id(svc.create_user(diet, list(allergens), city, 500))

def test_search_respects_allergen_and_diet():
    rows = svc.search(user(allergens=["peanuts"]), max_price=300)
    assert rows and all("peanut" not in r["allergens"] and r["veg_type"] == "veg" for r in rows)

def test_order_needs_single_use_confirmation():
    u = user()
    svc.set_item(u, svc.search(u)[0]["dish_id"], 1)
    with pytest.raises(svc.Refused): svc.place(u, "made-up")
    cid = svc.preview(u)["confirmation_id"]
    assert svc.place(u, cid)["status"] == "PLACED"
    with pytest.raises(svc.Refused): svc.place(u, cid)

def test_large_order_asks_again():
    u = user()
    svc.set_item(u, svc.search(u)[0]["dish_id"], 50)
    p = svc.preview(u)
    assert p["confirmation_id"] is None
    assert svc.preview(u, p["total"])["confirmation_id"]