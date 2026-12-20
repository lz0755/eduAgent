from contextlib import contextmanager
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from modules.foundation.service import Access, Denied
from shared.foundation.database import check_database

COOKIE = "ea_session"


def error(request, status, code, fields=None):
    body = {"code": code, "trace_id": request.state.trace_id, "retryable": status == 503}
    if fields:
        body["fields"] = fields
    return JSONResponse(body, status_code=status)


@contextmanager
def transaction(request: Request):
    state = request.app.state
    action = request.scope["route"].operation_id
    denial = None
    if state.engine is None:
        raise RuntimeError("No database")
    with state.engine.begin() as db:
        check_database(db, state.settings, state.head)
        access = Access(db, request.cookies.get(COOKIE))
        try:
            with db.begin_nested():
                yield access
        except Denied as exc:
            denial = exc
        access.audit(request.state.trace_id, action, denial)
    if denial:
        raise denial


def invalid_fields(exc):
    # Both field names and values can be attacker controlled. Limit diagnostics to known fields.
    fields = {}
    for issue in exc.errors():
        field = issue["loc"][-1]
        safe = field if field in ("id", "demo_account", "class_id") else "request"
        fields[safe] = issue["type"]
    return fields


class InvalidInput(Denied):
    def __init__(self, fields):
        super().__init__(422, "INVALID_REQUEST")
        self.fields = fields


def check_params(request, *allowed):
    if (set(request.query_params) - set(allowed)
            or any(len(request.query_params.getlist(key)) != 1 for key in allowed)):
        raise InvalidInput({"request": "invalid_query"})


def install_http(app):
    @app.middleware("http")
    async def trace(request, call_next):
        request.state.trace_id = uuid4().hex
        try:
            response = await call_next(request)
        except (SQLAlchemyError, RuntimeError):
            response = error(request, 503, "DEPENDENCY_UNAVAILABLE")
        except Exception:
            response = error(request, 500, "INTERNAL_ERROR")
        response.headers["X-Trace-Id"] = request.state.trace_id
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Denied)
    def denied(request, exc):
        return error(request, exc.status, exc.code, getattr(exc, "fields", None))

    @app.exception_handler(HTTPException)
    def other(request, exc):
        return error(request, exc.status_code, {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
            exc.status_code, "HTTP_ERROR"))

    @app.exception_handler(RequestValidationError)
    def validation(request, exc):
        try:
            with transaction(request):
                raise InvalidInput(invalid_fields(exc))
        except Denied as failure:
            return denied(request, failure)
