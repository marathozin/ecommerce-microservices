from contextlib import asynccontextmanager
 
from fastapi import FastAPI
 
from app.auth.router import router as auth_router
from app.messaging import connect, disconnect
from app.users.router import router as users_router
 
 
@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect()
    yield
    await disconnect()
    
 
app = FastAPI(title="Auth Service", version="1.0.0", lifespan=lifespan)
 
app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
 
 
@app.get("/health")
async def health():
    return {"status": "ok", "service": "auth"}
