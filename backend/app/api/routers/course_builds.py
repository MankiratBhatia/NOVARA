"""Courses built with a visitor's own Anthropic key (`docs/RELEASE_PLAN_FEBRUARY.md`, section 6).

- `GET /options`: whether it is available here, the models, what they cost and the queue;
- `POST ""`: start one. The key is accepted over HTTPS only, or on the visitor's own machine. It
  is handed to the builder (`app.worker.course_builds`), which holds it in memory for that build;
  no answer, log line or stored row contains it. The owner's key is never used here;
- `GET /{id}`: how it is going, and `GET /{id}/lessons/{lesson}`: a lesson that is ready already;
- `DELETE /{id}`: stop it, with the cancel token its request was given.

Layering: api.
"""

from __future__ import annotations

from typing import Annotated, Final
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Request, Response
from pydantic import SecretStr

from app.api.deps import RateLimiter, client_address, get_settings_dep
from app.api.errors import RETRY_SECONDS, ApiError, ApiErrorCode, api_message, problems
from app.api.schemas import (
    CourseBuildAccepted,
    CourseBuildDTO,
    CourseBuildOptions,
    CreateCourseBuildRequest,
    DraftLessonDTO,
    JobErrorDTO,
    WriterModelDTO,
)
from app.config import Settings
from app.core.topic import TopicError, expand_topic
from app.learn.journey.models import ID
from app.learn.journey.view import JourneyLessonDTO
from app.pipeline.journey_build import published_course
from app.pipeline.own_key import (
    MAX_USD,
    MINUTES,
    MODELS,
    PROBLEMS,
    Order,
    may_build,
    usable_key,
    writer_model,
)
from app.worker.course_builds import ACTIVE, Build, CourseBuilds, QueueFull, TopicInUse

router = APIRouter(prefix="/api/course-builds", tags=["course builds"])

LOOPBACK: Final = frozenset({"localhost", "127.0.0.1", "::1"})
RATE_DETAIL = "Too many builds were requested from this address in the last hour; try again later."

SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_builds(request: Request) -> CourseBuilds | None:
    """The builder, when builds can be taken: switched on, running, and with a currency rate."""
    builds: CourseBuilds | None = request.app.state.course_builds
    settings: Settings = request.app.state.settings
    if builds is None or not builds.is_alive() or settings.usd_to_inr is None:
        return None
    return builds


BuildsDep = Annotated[CourseBuilds | None, Depends(get_builds)]


def is_private(request: Request) -> bool:
    """Whether nobody between the visitor and this server can read the request. A browser states
    the page's address in `Origin` on every POST, which is right behind a proxy that ends TLS too;
    without one, the address the request was sent to decides."""
    address = urlsplit(request.headers.get("origin") or str(request.url))
    return address.scheme == "https" or address.hostname in LOOPBACK


@router.get("/options", response_model=CourseBuildOptions, summary="What a visitor can choose")
def get_options(builds: BuildsDep) -> CourseBuildOptions:
    code = ApiErrorCode.OWN_KEY_BUILDS_OFF
    title, detail = api_message(code)
    return CourseBuildOptions(
        available=builds is not None,
        reason=None
        if builds is not None
        else JobErrorDTO(code=code.value, title=title, detail=detail),
        models=[WriterModelDTO(**vars(m)) for m in MODELS],
        recommended=MODELS[-1].id,
        max_usd=MAX_USD,
        minutes_low=MINUTES[0],
        minutes_high=MINUTES[1],
        ahead=builds.waiting() if builds is not None else 0,
    )


def _order(body: CreateCourseBuildRequest, settings: Settings) -> Order:
    if len(body.topic) > settings.topic_max_length:
        raise ApiError(
            ApiErrorCode.INVALID_TOPIC,
            422,
            detail=f"The topic is longer than {settings.topic_max_length} characters.",
        )
    try:
        topic = expand_topic(body.topic)
    except TopicError:
        raise ApiError(ApiErrorCode.INVALID_TOPIC, 422) from None
    if not ID.match(topic.slug):
        raise ApiError(ApiErrorCode.INVALID_TOPIC, 422, detail="Use a shorter name for the topic.")
    model = writer_model(body.model)
    if model is None:
        raise ApiError(ApiErrorCode.INVALID_REQUEST, 422, detail="This model cannot be chosen.")
    if not model.min_usd <= body.max_usd <= MAX_USD:
        raise ApiError(
            ApiErrorCode.INVALID_REQUEST,
            422,
            detail=f"The maximum for this model must be from ${model.min_usd:.2f} to "
            f"${MAX_USD:.2f}.",
        )
    key = body.api_key.get_secret_value().strip()
    if not usable_key(key):
        raise ApiError(ApiErrorCode.KEY_NOT_USABLE, 422)
    return Order(topic.display, topic.slug, model, body.max_usd, SecretStr(key), body.start_over)


@router.post(
    "",
    status_code=202,
    response_model=CourseBuildAccepted,
    summary="Build a course with the visitor's own key, and on their account",
    responses=problems(403, 409, 422, 429, 503),
)
def create_build(
    body: CreateCourseBuildRequest,
    request: Request,
    response: Response,
    settings: SettingsDep,
    builds: BuildsDep,
    address: Annotated[str, Depends(client_address)],
) -> CourseBuildAccepted:
    if builds is None:
        raise ApiError(ApiErrorCode.OWN_KEY_BUILDS_OFF, 503)
    if not is_private(request):
        raise ApiError(ApiErrorCode.INSECURE_CONNECTION, 403)
    order = _order(body, settings)
    if not may_build(published_course(settings, order.slug), order.model, order.start_over):
        raise ApiError(ApiErrorCode.COURSE_EXISTS, 409)
    limit: RateLimiter = request.app.state.own_key_limit
    wait = limit.try_acquire(address)
    if wait is not None:
        headers = {"Retry-After": str(int(wait + 0.999))}
        raise ApiError(ApiErrorCode.RATE_LIMITED, 429, detail=RATE_DETAIL, headers=headers)
    try:
        build, token = builds.submit(order)
    except TopicInUse:
        limit.refund(address)
        raise ApiError(ApiErrorCode.TOPIC_BUSY, 409) from None
    except QueueFull:
        limit.refund(address)
        raise ApiError(ApiErrorCode.QUEUE_FULL, 503) from None
    url = f"/api/course-builds/{build.id}"
    response.headers["Location"] = url
    return CourseBuildAccepted(
        build_id=build.id, slug=build.slug, status_url=url, cancel_token=token
    )


def _status(build: Build) -> CourseBuildDTO:
    error = None
    if build.problem is not None:
        title, detail = PROBLEMS[build.problem]
        error = JobErrorDTO(code=build.problem.value, title=title, detail=detail)
    progress = build.progress
    draft = progress.draft if progress is not None else None
    return CourseBuildDTO(
        build_id=build.id,
        slug=build.slug,
        topic=build.topic,
        model=build.model,
        state=build.state,
        ahead=build.ahead,
        step=progress.step if progress is not None else None,
        progress=progress.share if progress is not None else 0.0,
        title=draft.title if draft is not None else None,
        lessons=[]
        if draft is None
        else [DraftLessonDTO(id=x.id, title=x.title, state=x.state) for x in draft.lessons],
        spent_usd=round(progress.spent_usd, 4) if progress is not None else 0.0,
        max_usd=build.max_usd,
        unfinished=build.unfinished,
        error=error,
        created_at=build.created_at,
        started_at=build.started_at,
        finished_at=build.finished_at,
    )


def _found(builds: CourseBuilds | None, build_id: UUID) -> tuple[CourseBuilds, Build]:
    build = builds.get(build_id) if builds is not None else None
    if builds is None or build is None:
        raise ApiError(ApiErrorCode.BUILD_NOT_FOUND, 404)
    return builds, build


@router.get(
    "/{build_id}",
    response_model=CourseBuildDTO,
    summary="How a build is going",
    responses=problems(404, 422),
)
def get_build(build_id: UUID, builds: BuildsDep, response: Response) -> CourseBuildDTO:
    _, build = _found(builds, build_id)
    if build.state in ACTIVE:
        response.headers["Retry-After"] = str(RETRY_SECONDS)
    return _status(build)


@router.get(
    "/{build_id}/lessons/{lesson_id}",
    response_model=JourneyLessonDTO,
    summary="A lesson that is ready before the course is published",
    responses=problems(404, 422),
)
def get_draft_lesson(
    build_id: UUID,
    lesson_id: Annotated[str, Path(min_length=1, max_length=48, pattern=ID.pattern)],
    builds: BuildsDep,
) -> JourneyLessonDTO:
    found, _ = _found(builds, build_id)
    lesson = found.draft_lesson(build_id, lesson_id)
    if lesson is None:
        raise ApiError(ApiErrorCode.LESSON_NOT_FOUND, 404)
    return lesson


@router.delete(
    "/{build_id}",
    status_code=204,
    summary="Stop a build (needs its cancel token)",
    responses=problems(403, 404, 409, 422),
)
def cancel_build(
    build_id: UUID,
    builds: BuildsDep,
    cancel_token: Annotated[str | None, Header(alias="X-Cancel-Token", max_length=200)] = None,
) -> Response:
    """The build stops at its next pause; requests already sent are still paid for."""
    found, _ = _found(builds, build_id)
    if not found.may_cancel(build_id, cancel_token):
        raise ApiError(ApiErrorCode.CANCEL_FORBIDDEN, 403)
    if not found.cancel(build_id):
        raise ApiError(ApiErrorCode.BUILD_NOT_ACTIVE, 409)
    return Response(status_code=204)
