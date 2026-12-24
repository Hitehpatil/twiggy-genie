# from contextlib import asynccontextmanager
# from fastapi import FastAPI, HTTPException
# from fastapi.responses import JSONResponse
# from pydantic import BaseModel
# from . import service as svc
# from .api import router
# from .party import router as party_router
# from .db import init_db
# from .mcp_server import mcp
# from pathlib import Path
# from fastapi.responses import FileResponse
# mcp_app = mcp.streamable_http_app()  # serves /mcp

# @asynccontextmanager
# async def lifespan(app):
#     init_db()
#     async with mcp.session_manager.run():
#         yield

# app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

# class Profile(BaseModel):
#     diet: str
#     allergens: list[str] = []
#     city: str
#     budget: int = 500

# @app.post("/api/eval/token")
# def eval_token(p: Profile):
#     try:
#         return {"token": svc.create_user(p.diet, p.allergens, p.city, p.budget)}
#     except svc.Refused as e:
#         raise HTTPException(400, str(e))

# @app.api_route("/health", methods=["GET", "HEAD"])
# def health():
#     return {"ok": True}

# @app.get("/")
# def home():
#     return FileResponse(Path(__file__).parent / "static" / "index.html")


# @app.get("/table")
# def table():
#     return FileResponse(Path(__file__).parent / "static" / "party.html")

# app.include_router(party_router)


# app.include_router(router)

# @app.exception_handler(svc.Refused)
# def refused(request, e):
#     return JSONResponse({"detail": str(e)}, status_code=400)

# app.mount("/", mcp_app)  # keep last





# gemin test


from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from . import service as svc
from .api import router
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

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")

app.include_router(router)

@app.exception_handler(svc.Refused)
def refused(request, e):
    return JSONResponse({"detail": str(e)}, status_code=400)

app.mount("/", mcp_app)  # keep last