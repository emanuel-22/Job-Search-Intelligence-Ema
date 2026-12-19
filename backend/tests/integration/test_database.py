import os

import pytest

from app.db import check_database

pytestmark = pytest.mark.integration


@pytest.mark.skipif("DATABASE_URL" not in os.environ, reason="DATABASE_URL not set")
def test_database_is_reachable():
    assert check_database() is True
