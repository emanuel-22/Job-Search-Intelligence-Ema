from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.errors import ConflictError, NotFoundError
from app.db import get_session
from app.main import create_app
from app.modules.profile.schemas import ProfileImportFile, SourceIn
from app.modules.profile.service import ProfileService

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).parents[1] / "fixtures" / "profile_example.yaml"


@pytest.fixture
def example() -> ProfileImportFile:
    return ProfileImportFile.model_validate(yaml.safe_load(FIXTURE.read_text(encoding="utf-8")))


def test_get_without_profile_raises_not_found(session):
    with pytest.raises(NotFoundError):
        ProfileService(session).get()


def test_import_creates_version_1_with_sources_and_cvs(session, example):
    service = ProfileService(session)
    result = service.import_file(example)
    assert (result.version, result.created_new_version) == (1, True)
    current = service.get()
    assert current.document.basics.full_name == "Ana Ejemplo"
    assert {s.key for s in current.sources} == {"cv-backend", "web"}
    assert all(s.last_imported_at is not None for s in current.sources)
    assert [c.key for c in current.cv_documents] == ["backend"]


def test_reimporting_identical_file_does_not_create_a_version(session, example):
    service = ProfileService(session)
    service.import_file(example)
    result = service.import_file(example)
    assert (result.version, result.created_new_version) == (1, False)
    assert len(service.list_versions()) == 1


def test_changing_the_document_creates_a_new_immutable_version(session, example):
    service = ProfileService(session)
    service.import_file(example)
    changed = example.profile.model_copy(deep=True)
    changed.basics.headline = "Senior Backend Developer"
    result = service.save_document(changed, change_note="new headline")
    assert result.version == 2
    versions = service.list_versions()
    assert [v.version for v in versions] == [2, 1]
    assert versions[0].change_note == "new headline"


def test_source_referenced_by_profile_cannot_be_deleted(session, example):
    service = ProfileService(session)
    service.import_file(example)
    with pytest.raises(ConflictError):
        service.delete_source("cv-backend")


def test_add_and_delete_unreferenced_source(session, example):
    service = ProfileService(session)
    service.import_file(example)
    service.add_source(
        SourceIn(
            key="platzi",
            kind="platform_profile",
            label="Platzi",
            url="https://platzi.example/p/ana/",
        )
    )
    with pytest.raises(ConflictError):
        service.add_source(
            SourceIn(key="platzi", kind="other", label="dup", url="https://x.example/")
        )
    service.delete_source("platzi")
    assert "platzi" not in {s.key for s in service.get().sources}


def test_profile_api_round_trip(session, example):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)

    assert client.get("/api/v1/profile").status_code == 404
    ProfileService(session).import_file(example)

    body = client.get("/api/v1/profile").json()
    assert body["version"] == 1
    document = body["document"]
    document["basics"]["headline"] = "Data Engineer"
    updated = client.put("/api/v1/profile", json={"document": document, "change_note": "api"})
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    created = client.post(
        "/api/v1/profile/sources",
        json={
            "key": "learning",
            "kind": "certificates_url",
            "label": "Cursos",
            "url": "https://learn.example/c/1",
        },
    )
    assert created.status_code == 201
    assert (
        client.post(
            "/api/v1/profile/sources", json={"key": "bad", "kind": "website", "label": "x"}
        ).status_code
        == 422
    )
    assert client.delete("/api/v1/profile/sources/cv-backend").status_code == 409
    assert client.delete("/api/v1/profile/sources/learning").status_code == 204
