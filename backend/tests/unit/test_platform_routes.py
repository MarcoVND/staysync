"""Every route of the panel is public on purpose or declares who may call it (HU-34)."""

from fastapi.dependencies.models import Dependant

from backend.api import dependencies, platform_dependencies
from backend.api.main import create_app
from backend.api.platform_dependencies import PlatformAccessGuard
from backend.domain.access import PlatformModule
from tests.route_helpers import RegisteredRoute, api_routes
from tests.unit.test_tenant_scope_rules import PLATFORM_PREFIX

PUBLIC_PLATFORM_ROUTES = {
    "/api/plataforma/auth/login",
    "/api/plataforma/auth/mfa",
    "/api/plataforma/auth/refresh",
    "/api/plataforma/auth/password/token/{token}",
    "/api/plataforma/auth/password/reset",
}
# They accept a session or the setup token of the login (`get_mfa_setup_subject`).
MFA_SETUP_ROUTES = {"/api/plataforma/mfa/configurar", "/api/plataforma/mfa/activar"}


def _platform_routes() -> list[RegisteredRoute]:
    return [route for route in api_routes(create_app()) if route.path.startswith(PLATFORM_PREFIX)]


def _calls(dependant: Dependant) -> list[object]:
    found: list[object] = []
    for child in dependant.dependencies:
        found += [child.call, *_calls(child)]
    return found


def _guards(route: RegisteredRoute) -> list[PlatformAccessGuard]:
    return [call for call in _calls(route.dependant) if isinstance(call, PlatformAccessGuard)]


def test_every_private_route_declares_its_permission():
    private = {
        route.path: _guards(route)
        for route in _platform_routes()
        if route.path not in PUBLIC_PLATFORM_ROUTES | MFA_SETUP_ROUTES
    }

    assert private
    assert [path for path, guards in private.items() if not guards] == []


def test_the_routes_without_a_guard_are_exactly_the_expected_ones():
    unguarded = {route.path for route in _platform_routes() if not _guards(route)}

    assert unguarded == PUBLIC_PLATFORM_ROUTES | MFA_SETUP_ROUTES


def test_the_setup_routes_ask_for_a_session_or_a_setup_token():
    for route in _platform_routes():
        if route.path in MFA_SETUP_ROUTES:
            assert platform_dependencies.get_mfa_setup_subject in _calls(route.dependant)


def test_no_panel_route_uses_the_database_of_the_hotels_api():
    for route in _platform_routes():
        assert dependencies.get_db_session not in _calls(route.dependant), route.path
        assert dependencies.get_hotel_scope not in _calls(route.dependant), route.path


def test_resetting_a_second_factor_belongs_to_the_team_module():
    route = next(r for r in _platform_routes() if r.path.endswith("/restablecer-mfa"))

    assert [guard.module for guard in _guards(route)] == [PlatformModule.PLATFORM_TEAM]
