from fastapi import FastAPI
from apis.routes.cart import cart_router
from database_config import database
from contextlib import asynccontextmanager
from apis.routes.auth import auth_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.connect()
    try:
        yield
    finally:
        await database.disconnect()

app = FastAPI(lifespan = lifespan)
app.include_router(auth_router, prefix = "/auth")
app.include_router(cart_router, prefix = "/cart")

@app.get("/health")
async def health():
    count = await database.get_pool().fetchval("SELECT COUNT(*) FROM twiggy.users")
    return {"status": "ok", "users": count}
