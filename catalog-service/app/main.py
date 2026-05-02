from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.categories.router import router as categories_router
from app.messaging import connect, disconnect
from app.products.router import router as products_router
from app.redis import redis_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect()
    yield
    await disconnect()
    await redis_client.aclose()


app = FastAPI(title="Catalog Service", version="1.0.0", lifespan=lifespan)

app.include_router(categories_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "catalog"}
