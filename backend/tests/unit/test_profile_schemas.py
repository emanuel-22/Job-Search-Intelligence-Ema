from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.modules.profile.schemas import ProfileDocument, ProfileImportFile, SourceIn
from app.modules.profile.service import document_hash

FIXTURE = Path(__file__).parents[1] / "fixtures" / "profile_example.yaml"


def load_fixture() -> dict:
    return yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))


def test_example_profile_is_valid():
    data = ProfileImportFile.model_validate(load_fixture())
    assert data.profile.basics.full_name == "Ana Ejemplo"
    assert data.profile.item_keys() == {
        "acme-backend",
        "beta-analyst",
        "lic-sistemas",
        "scrum-cert",
    }


def test_skill_without_existing_evidence_is_rejected():
    raw = load_fixture()
    raw["profile"]["skills"].append({"name": "Kubernetes", "evidence": ["invented-job"]})
    with pytest.raises(ValidationError, match="unknown evidence"):
        ProfileImportFile.model_validate(raw)


def test_unknown_source_reference_is_rejected():
    raw = load_fixture()
    raw["profile"]["experience"][0]["source_keys"] = ["missing-source"]
    with pytest.raises(ValidationError, match="unknown sources"):
        ProfileImportFile.model_validate(raw)


def test_duplicated_item_keys_are_rejected():
    raw = load_fixture()
    raw["profile"]["education"][0]["key"] = "acme-backend"
    with pytest.raises(ValidationError, match="duplicated item keys"):
        ProfileImportFile.model_validate(raw)


def test_current_position_cannot_have_end_date():
    raw = load_fixture()
    raw["profile"]["experience"][0]["end"] = "2024-01"
    with pytest.raises(ValidationError, match="cannot have an end"):
        ProfileImportFile.model_validate(raw)


def test_unknown_fields_are_rejected():
    raw = load_fixture()
    raw["profile"]["basics"]["favourite_color"] = "blue"
    with pytest.raises(ValidationError, match="favourite_color"):
        ProfileImportFile.model_validate(raw)


@pytest.mark.parametrize("path", ["/etc/passwd", "../secrets.txt", "profile/../../x"])
def test_file_paths_must_stay_inside_private_dir(path):
    with pytest.raises(ValidationError, match="relative to data/private"):
        SourceIn(key="cv", kind="cv_file", label="CV", file_path=path)


def test_source_needs_exactly_one_location():
    with pytest.raises(ValidationError, match="exactly one"):
        SourceIn(key="web", kind="website", label="Web")


def test_document_hash_is_stable_and_content_sensitive():
    document = ProfileImportFile.model_validate(load_fixture()).profile
    same = ProfileDocument.model_validate(document.model_dump())
    assert document_hash(document) == document_hash(same)
    changed = document.model_copy(deep=True)
    changed.basics.headline = "Senior Backend Developer"
    assert document_hash(document) != document_hash(changed)
