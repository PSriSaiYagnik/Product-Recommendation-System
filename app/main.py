from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.routers.health_routes import health_router
from app.routers.price_routes import price_router
from app.routers.video_routes import video_router
from app.services.pinecone_service import initialize_vector_store


settings = get_settings()


@asynccontextmanager
async def app_lifespan(_: FastAPI):
    await initialize_vector_store()
    yield


app = FastAPI(title=settings.app_name, lifespan=app_lifespan)
app.include_router(health_router)
app.include_router(video_router)
app.include_router(price_router)
