from fastapi import APIRouter, Response
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine

router = APIRouter(prefix="/health", tags=["health"])


def _database_up() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def _redis_up() -> bool:
    try:
        settings = get_settings()
        with Redis(host=settings.redis_host, password=settings.secret("redis_password"), socket_timeout=2) as client:
            return bool(client.ping())
    except Exception:
        return False


@router.get("/live")
def live() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def ready(response: Response) -> dict:
    checks = {"database": _database_up(), "redis": _redis_up()}
    if not all(checks.values()):
        response.status_code = 503
    return checks
