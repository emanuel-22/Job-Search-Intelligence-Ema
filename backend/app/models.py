"""Import every ORM model so Alembic autogenerate and the metadata see all tables."""

from app.modules.discovery import models as discovery_models  # noqa: F401
from app.modules.matching import models as matching_models  # noqa: F401
from app.modules.profile import models as profile_models  # noqa: F401
from app.modules.tracker import models as tracker_models  # noqa: F401
