
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes import router


app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
def root():
    return {
        "name": settings.app_name,
        "phase": 3,
        "ai_provider": settings.ai_provider,
        "ai_model": settings.ai_model,
        "docs": "/docs",
    }
