import os
from fastapi import Depends, FastAPI
from fastapi_mcp import AuthConfig
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from apis.routes.cart import cart_router
from apis.routes.chat import chat_router
from apis.routes.eval import eval_router
from apis.routes.order import order_router
from apis.routes.restaurants import restaurant_router
from core.config import setting
from core.mcp_server import TwiggyMCP
from database_config import database
from contextlib import asynccontextmanager
from apis.routes.auth import auth_router, get_current_user
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.store.postgres.aio import AsyncPostgresStore

@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.connect()
    try:
        async with AsyncConnectionPool(
            setting.DATABASE_URL, min_size = 0, max_size = 5,
            check = AsyncConnectionPool.check_connection,
            kwargs = {"autocommit": True, "prepare_threshold": None, "row_factory": dict_row}
        ) as pool:
            app.state.checkpointer = AsyncPostgresSaver(pool)
            app.state.store = AsyncPostgresStore(pool)
            await app.state.checkpointer.setup()
            await app.state.store.setup()
            yield
    finally:
        await database.disconnect()

on_render = os.environ.get("RENDER") is not None

if on_render:
    app = FastAPI(lifespan = lifespan, docs_url = None, redoc_url = None, openapi_url = None)
else:
    app = FastAPI(lifespan = lifespan)

app.include_router(auth_router, prefix = "/api/auth")
app.include_router(cart_router, prefix = "/api/cart")
app.include_router(order_router, prefix = "/api/order")
app.include_router(eval_router, prefix = "/api/eval")
app.include_router(restaurant_router, prefix = "/api/restaurants")
app.include_router(chat_router, prefix = "/api/chat")

mcp = TwiggyMCP(
    app,
    name = "Twiggy",
    include_tags = ["order", "restaurant", "cart"],
    auth_config = AuthConfig(dependencies = [Depends(get_current_user)])
)
mcp.mount_http()

@app.api_route("/health", methods = ["GET", "HEAD"])
async def health():
    return {"status": "ok"}
