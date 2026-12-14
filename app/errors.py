import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import CORS_EXPOSED_HEADERS, get_cors_origins
from app.logging_config import request_id_var
from app.middleware import set_security_headers

logger = logging.getLogger("app.errors")

# The only "ctx" entries returned: numeric limits the web app shows to users.
CTX_LIMIT_KEYS = ("min_length", "max_length", "gt", "ge", "lt", "le")


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "-")
    request_id_var.set(request_id)
    logger.exception(
        "unhandled error on %s %s", request.method, request.url.path, exc_info=exc
    )
    headers = {"X-Request-ID": request_id}
    # Starlette runs this handler in ServerErrorMiddleware, outside CORSMiddleware,
    # so 500 responses would reach the browser without CORS headers (hiding the
    # error and the request id). Add them here for allowed origins.
    origin = request.headers.get("origin")
    if origin and origin in get_cors_origins():
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Expose-Headers"] = ", ".join(CORS_EXPOSED_HEADERS)
        headers["Vary"] = "Origin"
    response = JSONResponse(
        status_code=500,
        content={"detail": "internal server error", "request_id": request_id},
        headers=headers,
    )
    # For the same reason, SecurityHeadersMiddleware never sees this response.
    set_security_headers(response.headers, request.scope)
    return response


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # "input" and the rest of "ctx" can echo what the client sent, passwords included.
    errors = []
    for error in exc.errors():
        item = {key: error[key] for key in ("type", "loc", "msg")}
        ctx = {
            key: value
            for key, value in error.get("ctx", {}).items()
            # An exact type check, because bool is a subclass of int.
            if key in CTX_LIMIT_KEYS and type(value) in (int, float)
        }
        if ctx:
            item["ctx"] = ctx
        errors.append(item)
    return JSONResponse(status_code=422, content={"detail": errors})
