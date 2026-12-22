import asyncpg
from core.config import setting

pool: asyncpg.Pool | None = None

async def connect():
    global pool
    pool = await asyncpg.create_pool(
        setting.DATABASE_URL,
        min_size = 0,
        max_size = 10,
        max_inactive_connection_lifetime = 240,
        command_timeout = 30,
        statement_cache_size = 0
    )

async def disconnect():
    global pool
    if pool is not None:
        await pool.close()
        pool = None

def get_pool():
    if pool is None:
        raise RuntimeError("Database pool is not ready. Run connect() first")
    return pool
