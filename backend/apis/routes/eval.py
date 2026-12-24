from database_config.database import get_pool
from fastapi import APIRouter
from apis.routes.auth import create_access_token
from apis.schema import EvalTokenRequest

eval_router = APIRouter(tags = ["eval"])

@eval_router.post("/token")
async def eval_token(profile: EvalTokenRequest):
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            id = await conn.fetchval(
                "INSERT INTO twiggy.users (is_eval) \
                VALUES(true) RETURNING id"
            )

            await conn.execute(
                "INSERT INTO twiggy.profiles(id, diet, allergens, city, budget) \
                VALUES($1, $2, $3, $4, $5)", id, profile.diet, profile.allergens, profile.city, profile.budget
            )

    return {"token": create_access_token(id)}
