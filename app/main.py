from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from . import service as svc
from .db import init_db
from .mcp_server import mcp

mcp_app = mcp.streamable_http_app()  # serves /mcp

@asynccontextmanager
async def lifespan(app):
    init_db()
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

class Profile(BaseModel):
    diet: str
    allergens: list[str] = []
    city: str
    budget: int = 500

@app.post("/api/eval/token")
def eval_token(p: Profile):
    try:
        return {"token": svc.create_user(p.diet, p.allergens, p.city, p.budget)}
    except svc.Refused as e:
        raise HTTPException(400, str(e))


@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {"ok": True}


app.mount("/", mcp_app)  # keep last