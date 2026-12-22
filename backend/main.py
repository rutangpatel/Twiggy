from database_config import database
from fastapi import FastAPI
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.connect()
    try:
        yield
    finally:
        await database.disconnect()

app = FastAPI(lifespan = lifespan)

@app.get("/health")
async def health():
    count = await database.get_pool().fetchval("SELECT COUNT(*) FROM twiggy.users")
    return {"status": "ok", "users": count}
