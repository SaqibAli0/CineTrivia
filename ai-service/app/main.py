"""FastAPI application factory and global error handling."""

from __future__ import annotations

import logging

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .auth import require_token
from .config import get_settings
from .errors import ApiError, UpstreamError
from .observability import RequestIdMiddleware, configure_logging, current_request_id
from .routes import fun_fact, health, poster, recommendation

logger = logging.getLogger("app")

# HTTP statuses raised by Starlette/FastAPI itself (auth denials, unknown paths,
# method mismatches) mapped onto the shared error envelope.
_HTTP_CODES = {
    400: ("INVALID_INPUT", "Invalid input."),
    401: ("UNAUTHORIZED", "Unauthorized."),
    403: ("FORBIDDEN", "Forbidden."),
    404: ("NOT_FOUND", "Not found."),
    405: ("METHOD_NOT_ALLOWED", "Method not allowed."),
    429: ("RATE_LIMITED", "Too many requests."),
}


def _error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message, "requestId": current_request_id()}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        # Log only safe context: error class + route template, never URLs/keys.
        if exc.status_code >= 500:
            logger.warning("%s on %s", type(exc).__name__, request.url.path)
        else:
            logger.info("%s on %s", type(exc).__name__, request.url.path)
        return JSONResponse(status_code=exc.status_code, content=_error_body(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Field locations only — submitted values are never echoed back.
        fields = sorted({".".join(str(part) for part in err.get("loc", ())[1:]) for err in exc.errors()})
        logger.info("Validation failed on %s (%s)", request.url.path, ",".join(fields))
        body = _error_body("INVALID_INPUT", "Invalid input.")
        body["error"]["fields"] = ",".join(fields)  # type: ignore[assignment]
        return JSONResponse(status_code=422, content=body)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code, message = _HTTP_CODES.get(exc.status_code, ("INTERNAL", "Internal error."))
        logger.info("HTTP %s on %s", exc.status_code, request.url.path)
        return JSONResponse(status_code=exc.status_code, content=_error_body(code, message))

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Class name only: exception text can contain upstream URLs with keys.
        logger.error("Unhandled %s on %s", type(exc).__name__, request.url.path)
        if isinstance(exc, UpstreamError):  # defensive: shouldn't reach here
            return JSONResponse(status_code=503, content=_error_body("UPSTREAM", "Upstream service unavailable."))
        return JSONResponse(status_code=500, content=_error_body("INTERNAL", "Internal error."))


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title="CineTrivia AI Service",
        version=__version__,
        description="Recommendation, fun-fact and poster lookups for CineTrivia.",
    )

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        # Explicit allowlist: the browser path is unused today (the Next.js
        # server action proxies), but a direct caller must be added here.
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
        expose_headers=["X-Request-Id"],
        max_age=600,
    )

    app.include_router(health.router)

    # Authenticated AI endpoints. The dependency runs before the body is parsed
    # so an unauthenticated caller never reaches an upstream.
    auth = [Depends(require_token)]
    app.include_router(recommendation.router, prefix="/v1", dependencies=auth)
    app.include_router(fun_fact.router, prefix="/v1", dependencies=auth)
    app.include_router(poster.router, prefix="/v1", dependencies=auth)

    register_error_handlers(app)

    return app


app = create_app()
