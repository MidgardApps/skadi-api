"""The HTTP application."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import DataError

from skadi import __version__, health
from skadi.admin import account_list, account_routes, invitation_list, state_routes
from skadi.auth import factor_routes, hash_pool, me_routes, passkey_routes, password_routes
from skadi.auth import routes as auth
from skadi.catalog import routes as races
from skadi.circuits import routes as circuits
from skadi.config import Settings
from skadi.deps import Context, get_context, make_context
from skadi.errors import (
    ApiError,
    on_api_error,
    on_invalid_body,
    on_unstorable,
)
from skadi.flood import RequestLimit
from skadi.history import routes as history
from skadi.league import routes as league
from skadi.league import run_routes
from skadi.llm import routes as model
from skadi.middleware import BodyLimit, SecurityHeaders, Unhandled
from skadi.notices import feed_routes, settings_routes
from skadi.notices import routes as notices
from skadi.refunds import own_routes as own_refunds
from skadi.refunds import team_routes as team_refunds
from skadi.results import (
    layout_routes,
    match_routes,
    name_routes,
    page_routes,
    statistics_routes,
)
from skadi.results import routes as results
from skadi.scoring import routes as scoring
from skadi.season import budget_routes, enrollment_routes, race_routes, signup_routes
from skadi.social import again_routes, rating_routes, trip_routes, vote_routes
from skadi.teams import (
    address_routes,
    invitation_routes,
    member_routes,
    owner_routes,
    profile_routes,
    section_routes,
)
from skadi.teams import routes as teams
from skadi.vault import (
    audit_routes,
    envelope_routes,
    key_routes,
    own_routes,
    question_routes,
    section_key_routes,
    team_routes,
)

_ROUTERS = (
    health.router,
    auth.router,
    password_routes.router,
    me_routes.router,
    factor_routes.router,
    passkey_routes.router,
    teams.router,
    member_routes.router,
    invitation_routes.router,
    owner_routes.router,
    section_routes.router,
    profile_routes.router,
    address_routes.router,
    races.router,
    notices.router,
    settings_routes.router,
    feed_routes.router,
    race_routes.router,
    signup_routes.router,
    enrollment_routes.router,
    budget_routes.router,
    vote_routes.router,
    rating_routes.router,
    again_routes.router,
    trip_routes.router,
    history.router,
    scoring.router,
    results.router,
    match_routes.router,
    layout_routes.router,
    name_routes.router,
    page_routes.router,
    statistics_routes.router,
    league.router,
    run_routes.router,
    circuits.router,
    own_refunds.router,
    team_refunds.router,
    own_routes.router,
    key_routes.router,
    section_key_routes.router,
    envelope_routes.router,
    question_routes.router,
    team_routes.router,
    audit_routes.router,
    account_list.router,
    account_routes.router,
    invitation_list.router,
    state_routes.router,
    model.router,
)


def create_app(settings: Settings, context: Context | None = None) -> FastAPI:
    """Build the API."""
    app = FastAPI(
        title="skadi-api",
        version=__version__,
        openapi_url="/api/v1/openapi.json",
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
    )
    shared = context or make_context(settings)
    hash_pool.POOL.configure(settings)
    app.dependency_overrides[get_context] = lambda: shared
    app.add_middleware(BodyLimit)
    app.add_middleware(RequestLimit, settings=settings)
    app.add_middleware(Unhandled)
    app.add_middleware(SecurityHeaders)
    app.exception_handler(ApiError)(on_api_error)
    app.exception_handler(RequestValidationError)(on_invalid_body)
    app.exception_handler(DataError)(on_unstorable)
    for router in _ROUTERS:
        app.include_router(router)
    return app
