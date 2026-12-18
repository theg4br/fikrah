"""HTTP presentation layer for note endpoints."""

from collections.abc import Awaitable
from typing import Annotated, TypeVar
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Response, status

from app.api.deps import AuthenticatedUser, Db, LLMRequestBudget, NoteServiceDependency
from app.contracts.note_results import NoteResult
from app.contracts.notes import (
    NoteCreateCommand,
    NoteUpdateCommand,
    ProposalActionCommand,
    ProposalUpdateCommand,
)
from app.schemas.notes import (
    NoteCreate,
    NoteFavoriteUpdate,
    NoteUpdate,
    NoteView,
    ProposalAction,
    ProposalUpdate,
)
from app.services.note_errors import NoteFailure, NoteServiceError

router = APIRouter(tags=["notes"])
T = TypeVar("T")

NOTE_FAILURE_STATUSES = {
    NoteFailure.NOTE_NOT_FOUND: 404,
    NoteFailure.PROJECT_NOT_FOUND: 404,
    NoteFailure.IDEMPOTENCY_CONFLICT: 409,
    NoteFailure.NOTE_DELETED: 410,
    NoteFailure.EMPTY_CONTENT: 422,
    NoteFailure.STALE_PROCESSING_RESULT: 409,
    NoteFailure.PROCESSING_INCOMPLETE: 409,
    NoteFailure.PROPOSAL_UNAVAILABLE: 409,
}


async def _execute(call: Awaitable[T]) -> T:
    try:
        return await call
    except NoteServiceError as error:
        raise HTTPException(
            status_code=NOTE_FAILURE_STATUSES[error.code], detail=error.detail
        ) from error


def _note_view(note: NoteResult) -> NoteView:
    return NoteView(
        id=note.id,
        project_id=note.project_id,
        title=note.title,
        content=note.content,
        is_favorite=note.is_favorite,
        concepts=list(note.concepts),
        refinement_proposal=note.refinement_proposal,
        revision=note.revision,
        processing_generation=note.processing_generation,
        processing_status=note.processing_status,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


@router.post(
    "/v1/projects/{project_id}/notes",
    response_model=NoteView,
    status_code=status.HTTP_201_CREATED,
)
async def create_note(
    project_id: UUID,
    body: NoteCreate,
    user: AuthenticatedUser,
    db: Db,
    budget: LLMRequestBudget,
    service: NoteServiceDependency,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128)
    ],
) -> NoteView:
    note = await _execute(
        service.create_note(
            db,
            user.id,
            project_id,
            NoteCreateCommand(content=body.content, title=body.title),
            idempotency_key,
        )
    )
    return _note_view(note)


@router.get("/v1/projects/{project_id}/notes", response_model=list[NoteView])
async def list_project_notes(
    project_id: UUID,
    user: AuthenticatedUser,
    db: Db,
    response: Response,
    service: NoteServiceDependency,
    is_favorite: bool | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NoteView]:
    notes, has_more = await _execute(
        service.list_project_notes_page(
            db, user.id, project_id, is_favorite=is_favorite, limit=limit, offset=offset
        )
    )
    response.headers["X-Has-More"] = "true" if has_more else "false"
    return [_note_view(note) for note in notes]


@router.put(
    "/v1/notes/{note_id}/favorite", response_model=NoteView,
    responses={404: {"description": "Note not found"}},
)
async def set_note_favorite(
    note_id: UUID,
    body: NoteFavoriteUpdate,
    user: AuthenticatedUser,
    db: Db,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(service.set_favorite(db, user.id, note_id, body.is_favorite))
    return _note_view(note)


@router.get("/v1/notes/{note_id}", response_model=NoteView)
async def get_note(
    note_id: UUID,
    user: AuthenticatedUser,
    db: Db,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(service.get_note(db, user.id, note_id))
    return _note_view(note)


@router.patch("/v1/notes/{note_id}", response_model=NoteView)
async def update_note(
    note_id: UUID,
    body: NoteUpdate,
    user: AuthenticatedUser,
    db: Db,
    budget: LLMRequestBudget,
    service: NoteServiceDependency,
) -> NoteView:
    command = NoteUpdateCommand(
        content=body.content,
        title=body.title,
        provided_fields=frozenset(body.model_fields_set),
    )
    note = await _execute(service.update_note(db, user.id, note_id, command))
    return _note_view(note)


@router.post(
    "/v1/notes/{note_id}/processing-retries",
    response_model=NoteView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_note_processing(
    note_id: UUID,
    user: AuthenticatedUser,
    db: Db,
    budget: LLMRequestBudget,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(service.retry_processing(db, user.id, note_id))
    return _note_view(note)


@router.post(
    "/v1/notes/{note_id}/refinement-regenerations",
    response_model=NoteView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def regenerate_refinement(
    note_id: UUID,
    body: ProposalAction,
    user: AuthenticatedUser,
    db: Db,
    budget: LLMRequestBudget,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(
        service.regenerate_refinement(
            db,
            user.id,
            note_id,
            ProposalActionCommand(
                expected_processing_generation=body.expected_processing_generation
            ),
        )
    )
    return _note_view(note)


@router.patch("/v1/notes/{note_id}/refinement-proposal", response_model=NoteView)
async def update_refinement_proposal(
    note_id: UUID,
    body: ProposalUpdate,
    user: AuthenticatedUser,
    db: Db,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(
        service.update_refinement_proposal(
            db,
            user.id,
            note_id,
            ProposalUpdateCommand(
                expected_processing_generation=body.expected_processing_generation,
                refinement_proposal=body.refinement_proposal,
            ),
        )
    )
    return _note_view(note)


@router.post("/v1/notes/{note_id}/refinement-acceptance", response_model=NoteView)
async def accept_refinement(
    note_id: UUID,
    body: ProposalAction,
    user: AuthenticatedUser,
    db: Db,
    budget: LLMRequestBudget,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(
        service.accept_refinement(
            db,
            user.id,
            note_id,
            ProposalActionCommand(
                expected_processing_generation=body.expected_processing_generation
            ),
        )
    )
    return _note_view(note)


@router.post("/v1/notes/{note_id}/refinement-rejections", response_model=NoteView)
async def reject_refinement(
    note_id: UUID,
    body: ProposalAction,
    user: AuthenticatedUser,
    db: Db,
    service: NoteServiceDependency,
) -> NoteView:
    note = await _execute(
        service.reject_refinement(
            db,
            user.id,
            note_id,
            ProposalActionCommand(
                expected_processing_generation=body.expected_processing_generation
            ),
        )
    )
    return _note_view(note)


@router.delete("/v1/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    note_id: UUID,
    user: AuthenticatedUser,
    db: Db,
    service: NoteServiceDependency,
) -> Response:
    await _execute(service.delete_note(db, user.id, note_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
