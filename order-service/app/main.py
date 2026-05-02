from contextlib import asynccontextmanager
 
from fastapi import FastAPI
 
from app.orders.router import router as orders_router
from app.messaging import connect, disconnect
 
 
@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect()
    yield
    await disconnect()
    
 
app = FastAPI(title="Order Service", version="1.0.0", lifespan=lifespan)
 
app.include_router(orders_router, prefix="/api/v1")

 
@app.get("/health")
async def health():
    return {"status": "ok", "service": "orders"}

