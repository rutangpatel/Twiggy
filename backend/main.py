from fastapi import FastAPI
from apis.routes.cart import cart_router
from apis.routes.eval import eval_router
from apis.routes.order import order_router
from apis.routes.restaurants import restaurant_router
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
app.include_router(auth_router, prefix = "/api/auth")
app.include_router(cart_router, prefix = "/api/cart")
app.include_router(order_router, prefix = "/api/order")
app.include_router(eval_router, prefix = "/api/eval")
app.include_router(restaurant_router, prefix = "/api/restaurants")

@app.get("/health")
async def health():
    return {"status": "ok"}
