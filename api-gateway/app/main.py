from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth_middleware import AuthMiddleware
from app.client import get_client, close_client
from app.router import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_client()
    yield
    await close_client()


app = FastAPI(
    title="E-commerce API Gateway",
    version="1.0.0",
    lifespan=lifespan,
    # Swagger proxied through gateway
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(AuthMiddleware)
app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "gateway"}
