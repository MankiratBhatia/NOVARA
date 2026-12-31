"""The beginner's courses ("journeys", `docs/TEACHING_METHOD_V2.md`): read-only.

A journey is files plus the stored papers it quotes. `app.pipeline.journey.JourneyShelf` checks it
against those papers before anything is served and holds back a lesson with a serious fault, so a
quote that is not word for word in its paper never reaches a reader. No model is called and
nothing is written.

Layering: api.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.api.deps import get_journeys, get_session
from app.api.errors import ApiError, ApiErrorCode, problems
from app.learn.journey.models import ID
from app.learn.journey.view import JourneyDTO, JourneyLessonDTO, JourneySummaryDTO
from app.pipeline.journey import JourneyShelf, ServedJourney

router = APIRouter(prefix="/api/journeys", tags=["journeys"])

SessionDep = Annotated[Session, Depends(get_session)]
ShelfDep = Annotated[JourneyShelf, Depends(get_journeys)]
Slug = Annotated[
    str, Path(min_length=1, max_length=48, pattern=ID.pattern, description="The topic's slug.")
]


def _load(shelf: JourneyShelf, session: Session, slug: str) -> ServedJourney:
    served = shelf.get(session, slug)
    if served is None:
        raise ApiError(ApiErrorCode.JOURNEY_NOT_FOUND, 404)
    return served


@router.get("", response_model=list[JourneySummaryDTO], summary="The topics that have a course")
def list_journeys(session: SessionDep, shelf: ShelfDep) -> list[JourneySummaryDTO]:
    found = (shelf.get(session, topic) for topic in shelf.topics())
    return [
        JourneySummaryDTO(
            slug=j.outline.slug, title=j.outline.title, lessons=len(j.outline.lessons)
        )
        for j in found
        if j is not None
    ]


@router.get(
    "/{slug}",
    response_model=JourneyDTO,
    summary="A course's contents: its lessons in order and what to know first",
    responses=problems(404, 422),
)
def get_journey(slug: Slug, session: SessionDep, shelf: ShelfDep) -> JourneyDTO:
    return _load(shelf, session, slug).outline


@router.get(
    "/{slug}/lessons/{lesson_id}",
    response_model=JourneyLessonDTO,
    summary="One lesson of a course",
    responses=problems(404, 422),
)
def get_journey_lesson(
    slug: Slug,
    lesson_id: Annotated[str, Path(min_length=1, max_length=48, pattern=ID.pattern)],
    session: SessionDep,
    shelf: ShelfDep,
) -> JourneyLessonDTO:
    lesson = _load(shelf, session, slug).lessons.get(lesson_id)
    if lesson is None:
        raise ApiError(ApiErrorCode.LESSON_NOT_FOUND, 404)
    return lesson
