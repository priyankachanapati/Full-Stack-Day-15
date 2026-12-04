import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from ticket_api.schemas import Problem

logger = logging.getLogger(__name__)


class ApiError(Exception):
    headers: dict[str, str] | None = None

    def __init__(self, status: int, kind: str, title: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.kind, self.title, self.detail = status, kind, title, detail


class NotFound(ApiError):
    def __init__(self, what: str, item_id: int) -> None:
        super().__init__(404, "not-found", "Not found", f"{what} {item_id} was not found.")


class Unauthenticated(ApiError):
    def __init__(self, detail: str) -> None:
        super().__init__(401, "unauthenticated", "Not signed in", detail)
        self.headers = {"WWW-Authenticate": "Bearer"}


class Forbidden(ApiError):
    def __init__(self, detail: str) -> None:
        super().__init__(403, "forbidden", "Not allowed", detail)


class Conflict(ApiError):
    def __init__(self, detail: str) -> None:
        super().__init__(409, "conflict", "Conflict", detail)


class ServiceUnavailable(ApiError):
    def __init__(self, detail: str, retry_after: int | None = None) -> None:
        super().__init__(503, "ai-unavailable", "AI unavailable", detail)
        self.headers = {"Retry-After": str(retry_after)} if retry_after else None


class TooManyRequests(ApiError):
    def __init__(self, detail: str, retry_after: int) -> None:
        super().__init__(429, "ai-rate-limited", "Too many requests", detail)
        self.headers = {"Retry-After": str(retry_after)}


def problem(
    status: int, kind: str, title: str, detail: str, errors=(), headers=None
) -> JSONResponse:
    content = {"type": f"/problems/{kind}", "title": title, "status": status, "detail": detail}
    if errors:
        content["errors"] = list(errors)
    return JSONResponse(
        content, status_code=status, media_type="application/problem+json", headers=headers
    )


def responses(*codes: int) -> dict:
    content = {"application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}}
    names = {
        401: "Not signed in",
        403: "Not allowed",
        404: "Not found",
        409: "Not allowed in the current state",
        422: "Validation error",
        429: "Too many requests",
        503: "AI provider unavailable",
    }
    return {code: {"description": names[code], "content": content} for code in codes}


def register(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError) -> JSONResponse:
        return problem(exc.status, exc.kind, exc.title, exc.detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(part) for part in error["loc"][1:]) or "body",
                "message": error["msg"].removeprefix("Value error, "),
            }
            for error in exc.errors()
        ]
        return problem(422, "validation", "Validation error", "Check the listed fields.", errors)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException) -> JSONResponse:
        return problem(exc.status_code, "http", "Request failed", str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled error", exc_info=exc)
        return problem(500, "internal", "Internal error", "An unexpected error occurred.")


PROBLEM_SCHEMA = Problem.model_json_schema(ref_template="#/components/schemas/{model}")
