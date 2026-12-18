from collections.abc import AsyncIterator
from datetime import datetime, timezone
from uuid import UUID

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db_session
from app.main import app as fastapi_app
from app.models import (
    Note,
    NoteConnection,
    NoteIdempotencyKey,
    NoteProcessingJob,
    Project,
    User,
    VectorCleanupRequest,
)
from tests.auth_helpers import seed_access_token


@pytest_asyncio.fixture
async def note_api(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]]:
    monkeypatch.setenv("FIKRAH_JWT_SECRET", "note-test-secret-that-is-at-least-32-characters")
    engine = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async with sessions() as session:
        now = datetime.now(timezone.utc)
        owner = User(email="notes-owner@example.com", email_verified_at=now)
        other = User(email="notes-other@example.com", email_verified_at=now)
        session.add_all([owner, other])
        await session.flush()
        project = Project(user_id=owner.id, name="Research", is_general=False)
        other_project = Project(user_id=other.id, name="Private", is_general=False)
        session.add_all([project, other_project])
        await session.commit()
        owner_id, other_id = owner.id, other.id
        project_id, other_project_id = project.id, other_project.id

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    fastapi_app.dependency_overrides[get_db_session] = override_session
    async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
        yield (
            client,
            sessions,
            owner_id,
            other_id,
            project_id,
            other_project_id,
            await seed_access_token(sessions, owner_id),
            await seed_access_token(sessions, other_id),
        )
    fastapi_app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_note_create_retry_update_poll_and_delete(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, _, _, project_id, _, owner_token, _ = note_api
    headers = {"Authorization": f"Bearer {owner_token}", "Idempotency-Key": "same-capture-1"}

    created = await client.post(
        f"/v1/projects/{project_id}/notes",
        headers=headers,
        json={"content": "  A thought to remember.  "},
    )
    assert created.status_code == 201
    note = created.json()
    assert note["content"] == "A thought to remember."
    assert note["title"] is None
    assert note["revision"] == 1
    assert note["processing_status"] == "queued"

    retried = await client.post(
        f"/v1/projects/{project_id}/notes",
        headers=headers,
        json={"content": "A thought to remember."},
    )
    assert retried.status_code == 201
    assert retried.json()["id"] == note["id"]
    mismatch = await client.post(
        f"/v1/projects/{project_id}/notes",
        headers=headers,
        json={"content": "A different thought."},
    )
    assert mismatch.status_code == 409

    listed = await client.get(f"/v1/projects/{project_id}/notes", headers=headers)
    assert [row["id"] for row in listed.json()] == [note["id"]]
    fetched = await client.get(f"/v1/notes/{note['id']}", headers=headers)
    assert fetched.status_code == 200

    updated = await client.patch(
        f"/v1/notes/{note['id']}", headers=headers, json={"content": "Updated thought"}
    )
    assert updated.status_code == 200
    assert updated.json()["revision"] == 2
    assert updated.json()["processing_status"] == "queued"
    retry = await client.post(f"/v1/notes/{note['id']}/processing-retries", headers=headers)
    assert retry.status_code == 202
    assert retry.json()["revision"] == 2
    assert retry.json()["processing_generation"] == 2

    deleted = await client.delete(f"/v1/notes/{note['id']}", headers=headers)
    assert deleted.status_code == 204
    assert (await client.get(f"/v1/notes/{note['id']}", headers=headers)).status_code == 404
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(VectorCleanupRequest)) == 1
        assert await session.scalar(select(func.count()).select_from(NoteProcessingJob)) == 0


@pytest.mark.asyncio
async def test_deleting_note_removes_incoming_and_outgoing_connections(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, _, _, project_id, _, owner_token, _ = note_api
    headers = {"Authorization": f"Bearer {owner_token}"}
    first = await client.post(
        f"/v1/projects/{project_id}/notes",
        headers={**headers, "Idempotency-Key": "connection-delete-first"},
        json={"content": "First note"},
    )
    second = await client.post(
        f"/v1/projects/{project_id}/notes",
        headers={**headers, "Idempotency-Key": "connection-delete-second"},
        json={"content": "Second note"},
    )
    first_id = UUID(first.json()["id"])
    second_id = UUID(second.json()["id"])

    async with sessions() as session:
        session.add_all(
            [
                NoteConnection(source_note_id=first_id, target_note_id=second_id),
                NoteConnection(source_note_id=second_id, target_note_id=first_id),
            ]
        )
        await session.commit()

    deleted = await client.delete(
        f"/v1/notes/{first_id}", headers=headers
    )
    assert deleted.status_code == 204

    async with sessions() as session:
        assert await session.get(Note, first_id) is None
        assert await session.get(Note, second_id) is not None
        assert await session.scalar(
            select(func.count())
            .select_from(NoteConnection)
            .where(
                (NoteConnection.source_note_id == first_id)
                | (NoteConnection.target_note_id == first_id)
            )
        ) == 0
        assert await session.scalar(
            select(func.count())
            .select_from(NoteProcessingJob)
            .where(NoteProcessingJob.note_id == first_id)
        ) == 0
        assert await session.scalar(
            select(func.count())
            .select_from(VectorCleanupRequest)
            .where(VectorCleanupRequest.note_id == first_id)
        ) == 1


@pytest.mark.asyncio
async def test_note_access_is_scoped_to_user_and_project(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, _, _, _, project_id, other_project_id, owner_token, other_token = note_api
    owner = {"Authorization": f"Bearer {owner_token}", "Idempotency-Key": "private-note"}
    other = {"Authorization": f"Bearer {other_token}", "Idempotency-Key": "other-note"}

    assert (await client.get(f"/v1/projects/{project_id}/notes", headers=other)).status_code == 404
    assert (
        await client.post(
            f"/v1/projects/{other_project_id}/notes", headers=owner, json={"content": "hidden"}
        )
    ).status_code == 404

    created = await client.post(
        f"/v1/projects/{project_id}/notes", headers=owner, json={"content": "private"}
    )
    note_id = created.json()["id"]
    assert (await client.get(f"/v1/notes/{note_id}", headers=other)).status_code == 404
    assert (await client.patch(f"/v1/notes/{note_id}", headers=other, json={"title": "leak"})).status_code == 404
    assert (await client.delete(f"/v1/notes/{note_id}", headers=other)).status_code == 404
    assert (
        await client.post(
            f"/v1/notes/{note_id}/refinement-regenerations",
            headers=other,
            json={"expected_processing_generation": 1},
        )
    ).status_code == 404


@pytest.mark.asyncio
async def test_refinement_can_be_accepted_rejected_or_regenerated(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, _, _, project_id, _, owner_token, _ = note_api
    headers = {
        "Authorization": f"Bearer {owner_token}",
        "Idempotency-Key": "refinement-flow",
    }
    created = await client.post(
        f"/v1/projects/{project_id}/notes",
        headers=headers,
        json={"content": "Original note"},
    )
    note_id = created.json()["id"]
    async with sessions() as session:
        note = await session.get(Note, UUID(note_id))
        assert note is not None
        note.processing_status = "completed"
        note.refinement_proposal = "Clearer note"
        await session.commit()

    regenerated = await client.post(
        f"/v1/notes/{note_id}/refinement-regenerations",
        headers=headers,
        json={"expected_processing_generation": 1},
    )
    assert regenerated.status_code == 202
    assert regenerated.json()["content"] == "Original note"
    assert regenerated.json()["refinement_proposal"] is None
    assert regenerated.json()["processing_generation"] == 2
    assert regenerated.json()["revision"] == 1

    stale_reject = await client.post(
        f"/v1/notes/{note_id}/refinement-rejections",
        headers=headers,
        json={"expected_processing_generation": 1},
    )
    assert stale_reject.status_code == 409

    async with sessions() as session:
        note = await session.get(Note, UUID(note_id))
        assert note is not None
        note.processing_status = "completed"
        note.refinement_proposal = "A second wording"
        await session.commit()

    rejected = await client.post(
        f"/v1/notes/{note_id}/refinement-rejections",
        headers=headers,
        json={"expected_processing_generation": 2},
    )
    assert rejected.status_code == 200
    assert rejected.json()["refinement_proposal"] is None
    assert rejected.json()["content"] == "Original note"

    async with sessions() as session:
        note = await session.get(Note, UUID(note_id))
        assert note is not None
        note.refinement_proposal = "Accepted wording"
        await session.commit()

    accepted = await client.post(
        f"/v1/notes/{note_id}/refinement-acceptance",
        headers=headers,
        json={"expected_processing_generation": 2},
    )
    assert accepted.status_code == 200
    assert accepted.json()["content"] == "Accepted wording"
    assert accepted.json()["refinement_proposal"] is None
    assert accepted.json()["revision"] == 2
    assert accepted.json()["processing_generation"] == 3
    assert accepted.json()["processing_status"] == "queued"

    async with sessions() as session:
        jobs = await session.scalars(
            select(NoteProcessingJob).where(NoteProcessingJob.note_id == UUID(note_id))
        )
        assert sorted(job.processing_generation for job in jobs) == [1, 2, 3]


@pytest.mark.asyncio
async def test_editing_note_content_clears_proposal_for_previous_text(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, _, _, project_id, _, owner_token, _ = note_api
    headers = {
        "Authorization": f"Bearer {owner_token}",
        "Idempotency-Key": "clear-old-proposal",
    }
    created = await client.post(
        f"/v1/projects/{project_id}/notes", headers=headers, json={"content": "Old content"}
    )
    note_id = created.json()["id"]
    async with sessions() as session:
        note = await session.get(Note, UUID(note_id))
        assert note is not None
        note.refinement_proposal = "Rewrite of old content"
        note.processing_status = "completed"
        await session.commit()

    updated = await client.patch(
        f"/v1/notes/{note_id}", headers=headers, json={"content": "New content"}
    )
    assert updated.status_code == 200
    assert updated.json()["content"] == "New content"
    assert updated.json()["refinement_proposal"] is None
    assert updated.json()["processing_generation"] == 2


@pytest.mark.asyncio
async def test_project_deletion_removes_notes_connections_and_records_vector_cleanup(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, _, _, project_id, _, owner_token, _ = note_api
    headers = {"Authorization": f"Bearer {owner_token}"}
    note_ids: list[UUID] = []
    for index in range(2):
        response = await client.post(
            f"/v1/projects/{project_id}/notes",
            headers={**headers, "Idempotency-Key": f"delete-note-{index}"},
            json={"content": f"content {index}"},
        )
        assert response.status_code == 201
        note_ids.append(UUID(response.json()["id"]))
    async with sessions() as session:
        session.add(NoteConnection(source_note_id=note_ids[0], target_note_id=note_ids[1]))
        await session.commit()

    deleted = await client.delete(f"/v1/projects/{project_id}", headers=headers)
    assert deleted.status_code == 204
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Note).where(Note.id.in_(note_ids))) == 0
        assert await session.scalar(select(func.count()).select_from(NoteConnection)) == 0
        assert await session.scalar(select(func.count()).select_from(NoteProcessingJob)) == 0
        assert await session.scalar(select(func.count()).select_from(VectorCleanupRequest)) == 2
        # A retry cannot silently recreate content after project deletion.
        assert await session.scalar(select(func.count()).select_from(NoteIdempotencyKey)) == 2


@pytest.mark.asyncio
async def test_note_connections_and_graph_are_project_and_user_scoped(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, _, _, project_id, other_project_id, owner_token, other_token = note_api
    owner_headers = {"Authorization": f"Bearer {owner_token}", "Idempotency-Key": "graph-owner"}
    note_ids: list[UUID] = []
    for index in range(2):
        created = await client.post(
            f"/v1/projects/{project_id}/notes",
            headers={**owner_headers, "Idempotency-Key": f"graph-owner-{index}"},
            json={"content": f"Owner idea {index}"},
        )
        note_ids.append(UUID(created.json()["id"]))

    foreign_created = await client.post(
        f"/v1/projects/{other_project_id}/notes",
        headers={"Authorization": f"Bearer {other_token}", "Idempotency-Key": "graph-foreign"},
        json={"content": "Private idea"},
    )
    foreign_note_id = UUID(foreign_created.json()["id"])

    async with sessions() as session:
        first = await session.get(Note, note_ids[0])
        second = await session.get(Note, note_ids[1])
        foreign = await session.get(Note, foreign_note_id)
        assert first is not None and second is not None and foreign is not None
        first.processing_status = second.processing_status = foreign.processing_status = "completed"
        first.concepts = ["Planning", "Ideas"]
        second.concepts = ["ideas", "Health"]
        foreign.concepts = ["Ideas"]
        session.add(NoteConnection(source_note_id=note_ids[0], target_note_id=note_ids[1]))
        session.add(NoteConnection(source_note_id=note_ids[1], target_note_id=note_ids[0]))
        await session.commit()

    owner_headers.pop("Idempotency-Key")
    related = await client.get(
        f"/v1/notes/{note_ids[0]}/connections", headers=owner_headers
    )
    assert related.status_code == 200
    assert related.json() == [
        {
            "note_id": str(note_ids[1]),
            "title": None,
            "shared_concepts": ["Ideas"],
            "updated_at": related.json()[0]["updated_at"],
        }
    ]

    graph = await client.get(
        f"/v1/projects/{project_id}/knowledge-graph", headers=owner_headers
    )
    assert graph.status_code == 200
    assert {node["id"] for node in graph.json()["nodes"]} == {str(note_id) for note_id in note_ids}
    graph_source_id, graph_target_id = sorted(note_ids, key=str)
    shared_concept = "Ideas" if graph_source_id == note_ids[0] else "ideas"
    assert graph.json()["edges"] == [
        {
            "source_note_id": str(graph_source_id),
            "target_note_id": str(graph_target_id),
            "shared_concepts": [shared_concept],
        }
    ]

    assert (
        await client.get(f"/v1/notes/{note_ids[0]}/connections", headers={"Authorization": f"Bearer {other_token}"})
    ).status_code == 404
    assert (
        await client.get(
            f"/v1/projects/{project_id}/knowledge-graph",
            headers={"Authorization": f"Bearer {other_token}"},
        )
    ).status_code == 404


@pytest.mark.asyncio
async def test_llm_budget_and_repeated_processing_retry(note_api, monkeypatch):
    from app.infrastructure.container import request_budgets
    from app.services.request_budgets import RequestBudgetExceeded

    client, sessions, _, _, project_id, _, token, _ = note_api
    monkeypatch.setenv("FIKRAH_LLM_LIMIT_PER_MINUTE", "3")
    counts = {}
    async def consume(key, limit, window):
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > limit:
            raise RequestBudgetExceeded(45)
    monkeypatch.setattr(request_budgets._store, "consume", consume)
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "limited-note"}
    created = await client.post(f"/v1/projects/{project_id}/notes", headers=headers, json={"content": "A bounded note"})
    assert created.status_code == 201
    note = created.json()
    for _ in range(2):
        retry = await client.post(f"/v1/notes/{note['id']}/processing-retries", headers=headers)
        assert retry.status_code == 202
        assert retry.json()["processing_generation"] == note["processing_generation"]
    blocked = await client.post(f"/v1/notes/{note['id']}/processing-retries", headers=headers)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "45"
    assert (await client.get(f"/v1/notes/{note['id']}", headers=headers)).status_code == 200
    async with sessions() as db:
        assert await db.scalar(select(func.count(NoteProcessingJob.id))) == 1


@pytest.mark.asyncio
async def test_list_project_notes_optional_pagination(
    note_api: tuple[AsyncClient, async_sessionmaker[AsyncSession], UUID, UUID, UUID, UUID, str, str]
) -> None:
    client, sessions, owner_id, _, project_id, _, owner_token, _ = note_api
    headers = {"Authorization": f"Bearer {owner_token}"}
    base_time = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    note_ids: list[str] = []
    async with sessions() as db:
        for index in range(5):
            note = Note(
                user_id=owner_id,
                project_id=project_id,
                title=f"Note {index}",
                content=f"Content {index}",
                is_favorite=(index % 2 == 0),
                created_at=base_time.replace(minute=index),
                updated_at=base_time.replace(minute=index),
            )
            db.add(note)
            await db.flush()
            note_ids.append(str(note.id))
        await db.commit()

    expected_order = list(reversed(note_ids))

    unbounded = await client.get(f"/v1/projects/{project_id}/notes", headers=headers)
    assert unbounded.status_code == 200
    assert unbounded.headers["x-has-more"] == "false"
    assert [row["id"] for row in unbounded.json()] == expected_order

    page_1 = await client.get(
        f"/v1/projects/{project_id}/notes?limit=2&offset=0", headers=headers
    )
    assert page_1.status_code == 200
    assert page_1.headers["x-has-more"] == "true"
    assert [row["id"] for row in page_1.json()] == expected_order[:2]

    page_2 = await client.get(
        f"/v1/projects/{project_id}/notes?limit=2&offset=2", headers=headers
    )
    assert page_2.status_code == 200
    assert page_2.headers["x-has-more"] == "true"
    assert [row["id"] for row in page_2.json()] == expected_order[2:4]

    page_3 = await client.get(
        f"/v1/projects/{project_id}/notes?limit=2&offset=4", headers=headers
    )
    assert page_3.status_code == 200
    assert page_3.headers["x-has-more"] == "false"
    assert [row["id"] for row in page_3.json()] == expected_order[4:]

    offset_only = await client.get(
        f"/v1/projects/{project_id}/notes?offset=3", headers=headers
    )
    assert offset_only.status_code == 200
    assert offset_only.headers["x-has-more"] == "false"
    assert [row["id"] for row in offset_only.json()] == expected_order[3:]

    favorites_page = await client.get(
        f"/v1/projects/{project_id}/notes?is_favorite=true&limit=2&offset=0",
        headers=headers,
    )
    assert favorites_page.status_code == 200
    assert favorites_page.headers["x-has-more"] == "true"
    assert [row["id"] for row in favorites_page.json()] == [
        expected_order[0],
        expected_order[2],
    ]

    for invalid_query in ("limit=0", "limit=101", "offset=-1"):
        invalid = await client.get(
            f"/v1/projects/{project_id}/notes?{invalid_query}", headers=headers
        )
        assert invalid.status_code == 422
