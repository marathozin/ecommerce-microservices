from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.auth.router import router as auth_router
from app.categories.router import router as categories_router
from app.orders.router import router as orders_router
from app.products.router import router as products_router
from app.users.router import router as users_router

from app.redis import redis_client

app = FastAPI()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    yield
    # Shutdown
    await redis_client.aclose()


app = FastAPI(lifespan=lifespan)

API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(categories_router, prefix=API_PREFIX)
app.include_router(orders_router, prefix=API_PREFIX)
app.include_router(products_router, prefix=API_PREFIX)
app.include_router(users_router, prefix=API_PREFIX)
