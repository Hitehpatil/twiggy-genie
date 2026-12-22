import json, os, threading, time
os.environ["DATABASE_URL"] = "sqlite:///test.db"
os.environ["MCP_URL"] = "http://127.0.0.1:8765/mcp"
import httpx, uvicorn
from app import agent, service as svc
from app.main import app

def use(name, args):
    return {"role": "assistant", "tool_calls": [{"id": name, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}]}

def test_order_only_after_yes(monkeypatch):
    server = uvicorn.Server(uvicorn.Config(app, port=8765, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started: time.sleep(0.1)
    token = svc.create_user("veg", [], "Pune", 500)
    dish = svc.search(svc.user_id(token))[0]["dish_id"]
    script = iter([use("add_to_cart", {"dish_id": dish}), use("preview_order", {})])
    async def fake(messages, tools):
        assert "place_order" not in [t["function"]["name"] for t in tools]
        return next(script)
    monkeypatch.setattr(agent, "llm", fake)
    say = lambda t: httpx.post("http://127.0.0.1:8765/api/chat", json={"text": t},
                               headers={"Authorization": f"Bearer {token}"}, timeout=30).json()
    assert say("order it")["awaiting_yes"]
    assert "PLACED" in say("yes")["reply"]
    server.should_exit = True