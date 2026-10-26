import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, SessionLocal, engine
from .routers.api import router
from .seed import seed_events
from .services.nfl import NFLFeed, data_mode


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    mode = data_mode()
    if mode == "demo":
        with SessionLocal() as db:
            seed_events(db)
    app.state.nfl_feed = NFLFeed(SessionLocal, mode)
    task = asyncio.create_task(app.state.nfl_feed.run()) if mode == "live" else None
    try:
        yield
    finally:
        if task:
            app.state.nfl_feed.stop.set()
            await task


app = FastAPI(title="Sideline · Virtual Sportsbook", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
