"""Import every ORM model so Alembic autogenerate and the metadata see all tables."""

from app.modules.profile import models as profile_models  # noqa: F401
