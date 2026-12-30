"""Static rules that keep the tenant isolation central (TEC-03)."""

import re
from pathlib import Path

from fastapi.dependencies.models import Dependant

from backend.api import dependencies
from backend.api.main import create_app
from tests.route_helpers import api_routes

DATABASE_ROOT = (
    Path(__file__).resolve().parents[2] / "src" / "backend" / "infrastructure" / "database"
)
# Migrations create the policies, tenant_context sets the scope and dev_seed runs as the owner.
EXEMPT_PATHS = {"tenant_context.py", "dev_seed.py"}
EXEMPT_DIRECTORIES = {"migrations"}
HAND_WRITTEN_HOTEL_FILTER = re.compile(
    r"hotel_id\s*==|\.where\([^)]*hotel_id|\.filter_by\([^)]*hotel_id|\bWHERE\b[^\"']*hotel_id"
)
# Routes that work without an access token. Login and refresh activate their hotel themselves, inside
# the use case (from the email, and from the signed `hid` of the refresh token respectively).
PUBLIC_ROUTES = {
    "/api/health",
    "/api/auth/login",
    "/api/auth/refresh",
    "/api/auth/password/forgot",
    "/api/auth/password/token/{token}",
    "/api/auth/password/reset",
}
# The panel of the StaySync team never sets a hotel: its routes have their own rules
# (`test_platform_routes.py`).
PLATFORM_PREFIX = "/api/plataforma/"


def _query_code_files() -> list[Path]:
    return [
        source_file
        for source_file in DATABASE_ROOT.rglob("*.py")
        if source_file.name not in EXEMPT_PATHS
        and not EXEMPT_DIRECTORIES & set(source_file.relative_to(DATABASE_ROOT).parts)
    ]


def test_repositories_never_filter_by_hotel_id_by_hand():
    files = _query_code_files()
    assert any(source_file.name == "repositories.py" for source_file in files)

    offenders = {
        str(source_file.relative_to(DATABASE_ROOT)): match.group(0)
        for source_file in files
        if (match := HAND_WRITTEN_HOTEL_FILTER.search(source_file.read_text(encoding="utf-8")))
    }

    assert offenders == {}, "Row-level security filters by hotel; do not filter by hotel_id by hand"


def test_hotel_filter_rule_detects_a_hand_written_filter():
    assert HAND_WRITTEN_HOTEL_FILTER.search("select(X).where(X.hotel_id == hotel_id)")
    assert HAND_WRITTEN_HOTEL_FILTER.search("select(X).where(X.name == 'a', X.hotel_id)")
    assert not HAND_WRITTEN_HOTEL_FILTER.search("select(X).where(X.name == name)")


def _depends_on(dependant: Dependant, target: object) -> bool:
    return any(
        child.call is target or _depends_on(child, target) for child in dependant.dependencies
    )


def test_every_api_route_that_is_not_public_depends_on_the_hotel_scope():
    routes = [
        route
        for route in api_routes(create_app())
        if route.path.startswith("/api") and not route.path.startswith(PLATFORM_PREFIX)
    ]
    assert routes

    unscoped = [
        f"{sorted(route.methods)} {route.path}"
        for route in routes
        if route.path not in PUBLIC_ROUTES
        and not _depends_on(route.dependant, dependencies.get_hotel_scope)
    ]

    assert unscoped == []
