import os
os.environ["DATABASE_URL"] = "sqlite:///test.db"
from fastapi.testclient import TestClient
from app.db import init_db
from app.main import app

def test_table_protects_each_guest_and_orders_once():
    init_db()
    c = TestClient(app)
    def guest(diet):
        t = c.post("/api/eval/token", json={"diet": diet, "city": "Pune"}).json()["token"]
        return {"Authorization": f"Bearer {t}"}
    host, friend = guest("nonveg"), guest("veg")
    code = c.post("/api/party", headers=host).json()["code"]
    meat = next(d for d in c.get("/api/search?query=chicken", headers=host).json())
    url = f"/api/party/{code}"
    assert c.post(f"{url}/add?dish_id={meat['dish_id']}&who=A", headers=friend).status_code == 400
    assert c.post(f"{url}/add?dish_id={meat['dish_id']}&who=H", headers=host).status_code == 200
    assert c.post(f"{url}/preview", headers=friend).status_code == 400
    cid = c.post(f"{url}/preview", headers=host).json()["confirmation_id"]
    assert c.post(f"{url}/place?confirmation_id={cid}", headers=host).json()["status"] == "PLACED"
    assert c.post(f"{url}/place?confirmation_id={cid}", headers=host).status_code == 400