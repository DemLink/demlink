"""HTTP entry point for Telegram webhooks (used on AWS, tested locally)."""

import hmac
import json
import logging
from functools import lru_cache

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from mangum import Mangum

from app.bot.router import handle_update
from app.config import load_settings
from app.container import build_deps
from app.deps import Deps

logger = logging.getLogger(__name__)

SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"

app = FastAPI(title="DemLink bot", docs_url=None, redoc_url=None, openapi_url=None)


@lru_cache(maxsize=1)
def get_deps() -> Deps:
    settings = load_settings()
    logging.getLogger().setLevel(settings.log_level)
    return build_deps(settings)


async def read_body(request: Request) -> bytes:
    return await request.body()


@app.post("/")
def receive_update(
    request: Request, body: bytes = Depends(read_body), deps: Deps = Depends(get_deps)
) -> JSONResponse:
    """Check the secret and handle the update.

    Errors are logged and still answered with 200. Otherwise Telegram would
    send the same update again and again.
    """
    expected = deps.secrets.get("telegram_secret")
    received = request.headers.get(SECRET_HEADER, "")
    if not hmac.compare_digest(received.encode(), expected.encode()):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        handle_update(json.loads(body), deps)
    except Exception:  # noqa: BLE001 - see docstring
        logger.exception("Update could not be handled")
    return JSONResponse({"ok": True})


handler = Mangum(app, lifespan="off")
