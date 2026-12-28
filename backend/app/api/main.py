"""Staff API application (S06). Run ``uvicorn app.api.main:app --reload``."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.api.errors import add_error_handlers
from app.api.routes import campaigns, donors, models, reference, requests
from app.api.schemas import ErrorBody
from app.config import load_settings


def create_app() -> FastAPI:
    """Build the application. A wrong setting stops the start."""
    settings = load_settings()
    error_responses = {code: {"model": ErrorBody} for code in (400, 401, 403, 404, 409)}
    application = FastAPI(title="DemLink staff API", version="1.0.0", responses=error_responses)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Dev-User"],
    )
    add_error_handlers(application)
    for module in (reference, requests, donors, campaigns, models):
        application.include_router(module.router)
    return application


app = create_app()
handler = Mangum(app, lifespan="off")
