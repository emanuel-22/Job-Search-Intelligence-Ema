"""Ordering of the role ranking (no database)."""

from types import SimpleNamespace

from app.modules.intelligence.service import IntelligenceService


class FakeRepo:
    def population(self, scope):
        return {"analyzed": 20, "excluded": 0, "unscored": 0, "profile_versions": [1]}

    def role_fit(self, scope):
        row = lambda key, n, avg: SimpleNamespace(  # noqa: E731
            key=key, postings=n, avg_score=avg, max_score=avg, high=0
        )
        return [row("agile", 1, 90), row(None, 8, 70), row("product", 6, 60), row("pm", 5, 75)]

    def work_mode_fit(self, scope):
        return []

    def skill_demand(self, scope, limit):
        return []

    def requirements_with(self, verdict, scope, limit):
        return []


class FakeDictionary:
    def label(self, family):
        return family.upper()


def test_small_samples_go_after_roles_with_enough_postings():
    service = IntelligenceService(session=None, dictionary=FakeDictionary())
    service.repo = FakeRepo()
    roles = service.summary().roles
    assert [r.role_family for r in roles] == ["pm", "product", "agile", None]
    assert roles[-1].label == "Sin rol identificado"
