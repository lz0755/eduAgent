from fastapi import APIRouter, Request, Response, Security
from fastapi.security import APIKeyCookie

from apps.api.foundation.schemas import (
    CourseTopics, Identifier, Identity, Login, Receipt, header, responses,
)
from shared.foundation.http import COOKIE, check_params, transaction

demo = APIRouter()
router = APIRouter(dependencies=[Security(APIKeyCookie(name=COOKIE, auto_error=False))])


@demo.post("/sessions", operation_id="createSession", responses=responses(401, 403, cookie=True),
           openapi_extra=header("Origin"), description="Local demo only. Origin must match the configured site.")
def create_session(request: Request, response: Response, body: Login) -> Receipt:
    settings = request.app.state.settings
    with transaction(request) as access:
        check_params(request)
        token = access.login(body.demo_account, request.headers.getlist("origin"), settings)
    response.set_cookie(COOKIE, token, max_age=settings.lifetime, httponly=True,
                        secure=settings.origin.startswith("https:"), samesite="lax")
    return Receipt()


@router.get("/me", operation_id="readIdentity", responses=responses(401))
def identity(request: Request) -> Identity:
    with transaction(request) as access:
        check_params(request)
        return Identity.model_validate(access.me())


@router.get("/courses/{id}/topics", operation_id="readTopics", responses=responses(401, 404),
            description="Requires current membership of this course and class in the session tenant.")
def topics(request: Request, id: Identifier, class_id: Identifier) -> CourseTopics:
    with transaction(request) as access:
        check_params(request, "class_id")
        return CourseTopics.model_validate(access.topics(id, class_id))


@router.delete("/sessions", operation_id="deleteSession", responses=responses(401, 403, cookie=True),
               openapi_extra=header("X-CSRF-Token"))
def delete_session(request: Request, response: Response) -> Receipt:
    with transaction(request) as access:
        check_params(request)
        access.logout(request.headers.getlist("x-csrf-token"))
    response.delete_cookie(COOKIE, httponly=True, samesite="lax",
                           secure=request.app.state.settings.origin.startswith("https:"))
    return Receipt()
