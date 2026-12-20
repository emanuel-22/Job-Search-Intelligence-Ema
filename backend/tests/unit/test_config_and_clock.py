from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.core.clock import FixedClock


def test_external_llm_disabled_by_default():
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "rules"
    assert settings.external_llm_enabled is False


def test_legacy_mock_provider_maps_to_rules():
    assert Settings(_env_file=None, llm_provider="mock").llm_provider == "rules"


def test_local_and_assisted_providers_are_never_external():
    for provider in ("rules", "assisted", "ollama"):
        settings = Settings(_env_file=None, llm_provider=provider, allow_external_llm=True)
        assert settings.external_llm_enabled is False


def test_external_llm_requires_explicit_opt_in():
    assert Settings(_env_file=None, llm_provider="anthropic").external_llm_enabled is False
    assert (
        Settings(
            _env_file=None, llm_provider="anthropic", allow_external_llm=True
        ).external_llm_enabled
        is True
    )


def test_invalid_timezone_is_rejected():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_timezone="Mars/Olympus_Mons")


def test_fixed_clock_normalizes_to_utc():
    art = timezone(timedelta(hours=-3))
    clock = FixedClock(datetime(2026, 12, 19, 7, 30, tzinfo=art))
    assert clock.now() == datetime(2026, 12, 19, 10, 30, tzinfo=UTC)


def test_fixed_clock_rejects_naive_datetime():
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 12, 19, 7, 30))  # noqa: DTZ001
