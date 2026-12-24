from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from asyncpg import UniqueViolationError
from fastapi import APIRouter, HTTPException, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from apis.schema import SignupModel, LoginModel
from core.config import setting
from database_config.database import get_pool


auth_router = APIRouter(tags = ["auth"])
password_hasher = PasswordHasher()
token_algorithm = "HS256"
bearer = HTTPBearer()

def create_access_token(email, id):
    expiry_delta = timedelta(hours = 24)
    expires = datetime.now(timezone.utc) + expiry_delta
    encode = {"email": email, "user_id": id, "exp": expires}
    return jwt.encode(encode, algorithm = token_algorithm, key = setting.SECRET_KEY)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, setting.SECRET_KEY, algorithms = [token_algorithm])
        email: str = payload.get("email")
        user_id: int = payload.get("user_id")
        if user_id is None:
            raise HTTPException(
                status_code = 401,
                detail = "Could not validate user"
            )
        return {"email": email, "user_id": user_id, "token": token, "exp": payload.get("exp")}
    except JWTError:
        raise HTTPException(
            status_code = 401,
            detail = "Could not validate user"
        )

@auth_router.post("/signup")
async def signup(user: SignupModel):
    hash_password = await run_in_threadpool(password_hasher.hash, user.password)
    try:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                id = await conn.fetchval(
                    "INSERT INTO twiggy.users (email, password, is_eval) \
                    VALUES($1, $2, $3) RETURNING id", user.email, hash_password, False
                )
                await conn.execute(
                    "INSERT INTO twiggy.profiles(id, name, address, city, diet, allergens, budget)\
                    VALUES($1, $2, $3, $4, $5, $6, $7)", id, user.name, user.address, user.city, user.diet, user.allergens, user.budget
                )
    except UniqueViolationError:
        raise HTTPException(
            status_code = 409,
            detail = "Email already registered"
        )
    return {"token": create_access_token(user.email, id)}

@auth_router.post("/login")
async def login(user: LoginModel):
    async with get_pool().acquire() as conn:
        fetched_val = await conn.fetchrow(
            "SELECT id, password FROM twiggy.users \
            WHERE email = $1", user.email
        )
    if not fetched_val or not fetched_val["password"]:
        raise HTTPException(
            status_code = 401,
            detail = "Invalid email or password"
        )
    try:
        await run_in_threadpool(password_hasher.verify, fetched_val["password"], user.password)
    except VerifyMismatchError:
        raise HTTPException(
            status_code = 401,
            detail = "Invalid email or password"
        )
    return {"token": create_access_token(user.email, fetched_val["id"])}
