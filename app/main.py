from fastapi import FastAPI
from app.config import settings
from app.database import engine
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    await engine.dispose()
    yield

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan
)

@app.get("/running")
async def check_running():
    return {"status": "running"}