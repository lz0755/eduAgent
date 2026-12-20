from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Identifier = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$")]


class Login(Strict):
    demo_account: Identifier


class Receipt(Strict):
    ok: Literal[True] = True


class Membership(Strict):
    course_id: Identifier
    class_id: Identifier
    role: Literal["learner", "teacher"]
    permission_revision: int = Field(ge=1)
    course_name: str
    class_name: str


class Identity(Strict):
    account_id: Identifier
    memberships: list[Membership]
    csrf_token: str


class Topic(Strict):
    topic_id: Identifier
    title: str
    required: bool
    prerequisites: list[Identifier]


class CourseTopics(Strict):
    course_id: Identifier
    class_id: Identifier
    topics: list[Topic]


class Error(Strict):
    code: str
    trace_id: str
    retryable: bool
    fields: dict[str, str] | None = None


def responses(*statuses, cookie=False):
    trace = {"X-Trace-Id": {"required": True, "schema": {"type": "string"}}}
    success = {**trace, "Cache-Control": {"schema": {"const": "no-store"}}}
    if cookie:
        success["Set-Cookie"] = {"schema": {"type": "string"}, "description": "HttpOnly, SameSite=Lax"}
    return {
        200: {"headers": success},
        **{status: {"model": Error, "headers": trace} for status in (*statuses, 422, 500, 503)},
    }


def header(name):
    return {"parameters": [{"name": name, "in": "header", "required": True,
                            "schema": {"type": "string"}}]}
