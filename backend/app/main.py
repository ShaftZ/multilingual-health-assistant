from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis import Redis, RedisError

from app.api import account, alerts, health, health_data, reminders, reports, voice
from app.core.config import get_settings
from app.security.crypto import Keyring
from app.services.records import ConsentRequired

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.keyring = Keyring.from_json(settings.secret("kek_keyring"))
    app.state.index_key = settings.secret("blind_index_key")
    app.state.redis = Redis(
        host=settings.redis_host, password=settings.secret("redis_password"), socket_timeout=2
    )
    yield
    app.state.redis.close()


app = FastAPI(title="Sağlık Asistanı API", lifespan=lifespan)
for module in (health, account, health_data, reports, voice, alerts, reminders):
    app.include_router(module.router)


@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in SAFE_METHODS and origin and origin not in get_settings().allowed_origins:
        return JSONResponse({"detail": "origin not allowed"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    detail = [{"loc": item["loc"], "type": item["type"]} for item in error.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


@app.exception_handler(RedisError)
async def queue_unavailable(request: Request, error: RedisError) -> JSONResponse:
    return JSONResponse({"detail": "service temporarily unavailable"}, status_code=503)


@app.exception_handler(ConsentRequired)
async def consent_missing(request: Request, error: ConsentRequired) -> JSONResponse:
    return JSONResponse({"detail": "consent for health data processing is required"}, status_code=403)
