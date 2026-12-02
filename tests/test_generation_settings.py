"""Study material on demand, fewer parts, course overview only on Update (Settings)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from backend.app import create_app
from backend.core.config import Settings
from backend.core.db import session_scope
from backend.core.jobs import Worker
from backend.core.models import Job, UsageRecord
from backend.core.state import load_state
from tests.fakes import fake_factory

FIXTURES = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    settings.generation.cleanup = True  # the mock provider counts as a remote one
    with TestClient(create_app(settings, start_worker=False, source_factory=fake_factory())) as c:
        yield c


def _transcribed(c: TestClient) -> int:
    sid = c.post("/api/subjects", json={"name": "ML"}).json()["id"]
    r = c.post(
        "/api/imports",
        params={"subject_id": sid, "filename": "lecture.m4a"},
        content=(FIXTURES / "lecture.m4a").read_bytes(),
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _job_kinds() -> list[str]:
    with session_scope() as s:
        return [j.kind for j in s.exec(select(Job).order_by(Job.id)).all()]


def test_on_demand_cleans_up_then_generates(client: TestClient) -> None:
    assert client.put("/api/settings/generation", json={"auto": False}).json()["auto"] is False
    lid = _transcribed(client)
    assert Worker().run_pending() == 3  # import -> transcribe -> index: nothing paid
    lec = client.get(f"/api/lectures/{lid}").json()
    assert lec["status"] == "ready" and "cleanup" not in lec["stages"]
    assert "generate" not in lec["stages"]

    r = client.post(f"/api/lectures/{lid}/generate", json={})
    assert r.status_code == 202 and r.json()["job_id"] is None  # cleanup goes first
    Worker().run_pending()
    lec = client.get(f"/api/lectures/{lid}").json()
    assert lec["stages"]["cleanup"] == "done" and lec["stages"]["generate"] == "done"
    assert _job_kinds()[-3:] == ["cleanup", "generate", "index"]

    # Regenerating one part never re-runs the cleanup.
    r = client.post(f"/api/lectures/{lid}/generate", json={"kinds": ["summary"]})
    assert r.json()["job_id"] is not None
    Worker().run_pending()
    assert _job_kinds().count("cleanup") == 1


def test_skipped_parts_are_not_made(client: TestClient, settings: Settings) -> None:
    r = client.put("/api/settings/generation", json={"skip": ["glossary", "exercises"]})
    assert r.status_code == 200 and r.json()["skip"] == ["glossary", "exercises"]
    assert load_state()["generation"]["skip"] == ["glossary", "exercises"]
    assert settings.generation.skip == ["glossary", "exercises"]
    skippable = client.get("/api/settings/generation").json()["skippable"]
    assert "glossary" in skippable and "hints" not in skippable

    lid = _transcribed(client)
    Worker().run_pending()
    assert client.post(f"/api/lectures/{lid}/generate", json={}).status_code == 202
    Worker().run_pending()
    lec = client.get(f"/api/lectures/{lid}").json()
    assert lec["status"] == "ready" and lec["stages"]["generate"] == "done"
    m = client.get(f"/api/lectures/{lid}/materials").json()
    assert set(m["notes"]) == {"summary", "notes", "announcements"}
    assert m["exercises"] == [] and m["flashcards"]
    with session_scope() as s:
        tasks = {u.task for u in s.exec(select(UsageRecord)).all()}
    assert "glossary" not in tasks and "exercises" not in tasks and "hints" in tasks

    bad = client.put("/api/settings/generation", json={"skip": ["hints"]})
    assert bad.status_code == 422
    every_part = client.put("/api/settings/generation", json={"skip": skippable})
    assert every_part.status_code == 422  # at least one part stays


@pytest.mark.parametrize("auto", [True, False])
def test_course_overview_after_each_lecture_or_on_update(
    client: TestClient, settings: Settings, auto: bool
) -> None:
    settings.generation.subject_hub = True
    settings.generation.cleanup = False
    client.put("/api/settings/generation", json={"subject_hub_auto": auto})
    lid = _transcribed(client)
    Worker().run_pending()
    client.post(f"/api/lectures/{lid}/generate", json={})
    Worker().run_pending()
    assert ("subject_hub" in _job_kinds()) is auto

    sid = client.get(f"/api/lectures/{lid}").json()["subject_id"]
    assert client.post(f"/api/subjects/{sid}/hub").json()["queued"] is True  # Update button
