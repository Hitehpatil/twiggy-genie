import os, uuid
os.environ["DATABASE_URL"] = "sqlite:///test.db"
from fastapi.testclient import TestClient
from app.db import init_db
from app.main import app

def test_signup_login_and_isolation():
    init_db()
    c = TestClient(app)  # no "with": the MCP server can start only once per process
    body = {"email": f"{uuid.uuid4().hex}@x.com", "password": "secret123", "diet": "veg", "city": "Pune"}
    old = c.post("/api/signup", json=body).json()["token"]
    assert c.post("/api/signup", json=body).status_code == 400
    new = c.post("/api/login", json=body).json()["token"]
    auth = lambda t: {"Authorization": f"Bearer {t}"}
    assert c.get("/api/profile", headers=auth(old)).status_code == 401
    assert c.get("/api/profile", headers=auth(new)).json()["city"] == "Pune"
    assert c.get("/api/orders/999999", headers=auth(new)).status_code == 400