"""Every table. Importing this module fills the metadata that Alembic compares."""

from skadi.admin import models as admin
from skadi.auth import models as auth
from skadi.catalog import models as catalog
from skadi.circuits import models as circuits
from skadi.history import models as history
from skadi.jobs import models as jobs
from skadi.league import models as league
from skadi.llm import models as llm
from skadi.models import Base
from skadi.notices import models as notices
from skadi.refunds import models as refunds
from skadi.results import models as results
from skadi.scoring import models as scoring
from skadi.season import models as season
from skadi.social import models as social
from skadi.teams import models as teams
from skadi.vault import models as vault

TABLE_MODULES = (
    admin,
    auth,
    catalog,
    circuits,
    history,
    jobs,
    league,
    llm,
    notices,
    refunds,
    results,
    scoring,
    season,
    social,
    teams,
    vault,
)
metadata = Base.metadata
