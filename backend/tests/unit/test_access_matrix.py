"""The permission matrix and the rule that every route declares its permission (TEC-05)."""

import json
from pathlib import Path

from fastapi.dependencies.models import Dependant

from backend.api.access_control import AccessGuard
from backend.api.main import create_app
from backend.domain.access import PLATFORM_ROLE_ACCESS, ROLE_ACCESS, Module, PlatformModule
from backend.domain.enums import PlatformRole
from backend.domain.users import UserRole
from tests.route_helpers import api_routes
from tests.unit.test_tenant_scope_rules import PLATFORM_PREFIX, PUBLIC_ROUTES

# The frontend (`permissions.test.ts`) checks its own matrix against this same file.
ROLE_ACCESS_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "role-access.json"


def _fixture() -> dict[str, dict[str, list[str]]]:
    return json.loads(ROLE_ACCESS_FIXTURE.read_text(encoding="utf-8"))


def _guards(dependant: Dependant) -> list[AccessGuard]:
    found = [child.call for child in dependant.dependencies if isinstance(child.call, AccessGuard)]
    for child in dependant.dependencies:
        found.extend(_guards(child))
    return found


def test_hotel_matrix_matches_the_shared_fixture():
    matrix = {
        role.value: [module.value for module in ROLE_ACCESS[role].modules] for role in ROLE_ACCESS
    }

    assert matrix == _fixture()["hotel"]


def test_platform_matrix_matches_the_shared_fixture():
    matrix = {
        role.value: [module.value for module in PLATFORM_ROLE_ACCESS[role].modules]
        for role in PLATFORM_ROLE_ACCESS
    }

    assert matrix == _fixture()["platform"]


def test_every_role_has_an_entry_in_its_matrix():
    assert set(ROLE_ACCESS) == set(UserRole)
    assert set(PLATFORM_ROLE_ACCESS) == set(PlatformRole)


def test_manager_has_every_module_and_every_permission_of_the_receptionist():
    manager = set(ROLE_ACCESS[UserRole.MANAGER].modules)

    assert manager == set(Module)
    assert set(ROLE_ACCESS[UserRole.RECEPTIONIST].modules) <= manager


def test_only_the_manager_reaches_reports_and_configuration():
    for module in (Module.REPORTS, Module.CONFIGURATION):
        allowed = {role for role in UserRole if ROLE_ACCESS[role].allows(module)}
        assert allowed == {UserRole.MANAGER}


def test_every_home_module_is_allowed_for_its_role():
    for access in ROLE_ACCESS.values():
        assert access.allows(access.home_module)


def test_super_admin_can_do_everything_support_can():
    super_admin = set(PLATFORM_ROLE_ACCESS[PlatformRole.SUPER_ADMIN].modules)

    assert super_admin == set(PlatformModule)
    assert set(PLATFORM_ROLE_ACCESS[PlatformRole.SUPPORT].modules) < super_admin


def test_platform_and_hotel_roles_and_modules_never_mix():
    assert {role.value for role in UserRole}.isdisjoint({role.value for role in PlatformRole})
    assert {module.value for module in Module}.isdisjoint(
        {module.value for module in PlatformModule}
    )


def test_every_hotel_route_that_is_not_public_declares_its_permission():
    routes = [
        route
        for route in api_routes(create_app())
        if route.path.startswith("/api") and not route.path.startswith(PLATFORM_PREFIX)
    ]
    assert routes

    undeclared = [
        f"{sorted(route.methods)} {route.path}"
        for route in routes
        if route.path not in PUBLIC_ROUTES and not _guards(route.dependant)
    ]

    assert undeclared == [], "Add `require_module(...)` or `require_authenticated_role()`"


def test_public_routes_declare_no_permission():
    routes = [route for route in api_routes(create_app()) if route.path in PUBLIC_ROUTES]

    assert {route.path for route in routes} == PUBLIC_ROUTES
    assert all(not _guards(route.dependant) for route in routes)


def _module_of(method: str, path: str) -> Module | None:
    for route in api_routes(create_app()):
        if route.path == path and method in route.methods:
            modules = {guard.module for guard in _guards(route.dependant)}
            assert len(modules) == 1, f"{method} {path} must declare exactly one module"
            return modules.pop()
    raise AssertionError(f"No route {method} {path}")


def test_the_locations_are_read_by_every_role_but_written_only_by_the_manager():
    assert _module_of("GET", "/api/locaciones") is Module.LOCATIONS
    assert _module_of("POST", "/api/locaciones") is Module.CONFIGURATION
    assert _module_of("PATCH", "/api/locaciones/{location_id}") is Module.CONFIGURATION
    assert {role for role in UserRole if ROLE_ACCESS[role].allows(Module.LOCATIONS)} == set(
        UserRole
    )
    assert {role for role in UserRole if ROLE_ACCESS[role].allows(Module.CONFIGURATION)} == {
        UserRole.MANAGER
    }


def test_the_room_types_are_read_by_the_manager_and_the_receptionist_and_written_by_the_manager():
    assert _module_of("GET", "/api/tipos-habitacion") is Module.ROOM_TYPES
    assert _module_of("POST", "/api/tipos-habitacion") is Module.CONFIGURATION
    assert _module_of("PATCH", "/api/tipos-habitacion/{room_type_id}") is Module.CONFIGURATION
    assert {role for role in UserRole if ROLE_ACCESS[role].allows(Module.ROOM_TYPES)} == {
        UserRole.MANAGER,
        UserRole.RECEPTIONIST,
    }


def test_the_rooms_are_read_by_every_role_and_written_by_the_manager():
    assert _module_of("GET", "/api/habitaciones") is Module.ROOMS
    assert _module_of("POST", "/api/habitaciones") is Module.CONFIGURATION
    assert _module_of("PATCH", "/api/habitaciones/{room_id}") is Module.CONFIGURATION
    assert {role for role in UserRole if ROLE_ACCESS[role].allows(Module.ROOMS)} == set(UserRole)


def test_the_seasons_and_the_quote_are_read_by_the_manager_and_the_receptionist():
    assert _module_of("GET", "/api/temporadas") is Module.SEASONS
    assert _module_of("POST", "/api/temporadas") is Module.CONFIGURATION
    assert _module_of("PATCH", "/api/temporadas/{season_id}") is Module.CONFIGURATION
    assert _module_of("GET", "/api/tarifas/cotizacion") is Module.SEASONS
    assert {role for role in UserRole if ROLE_ACCESS[role].allows(Module.SEASONS)} == {
        UserRole.MANAGER,
        UserRole.RECEPTIONIST,
    }


def test_the_policies_and_the_extra_charges_are_read_by_the_manager_and_the_receptionist():
    assert _module_of("GET", "/api/politicas") is Module.POLICIES
    assert _module_of("PUT", "/api/politicas") is Module.CONFIGURATION
    assert _module_of("GET", "/api/cargos-extra") is Module.EXTRA_CHARGES
    assert _module_of("POST", "/api/cargos-extra") is Module.CONFIGURATION
    assert _module_of("PATCH", "/api/cargos-extra/{extra_charge_id}") is Module.CONFIGURATION
    for module in (Module.POLICIES, Module.EXTRA_CHARGES):
        assert {role for role in UserRole if ROLE_ACCESS[role].allows(module)} == {
            UserRole.MANAGER,
            UserRole.RECEPTIONIST,
        }


def test_the_account_statement_and_the_check_out_belong_to_reservations():
    assert (
        _module_of("GET", "/api/reservaciones/{reservation_id}/estado-cuenta")
        is Module.RESERVATIONS
    )
    assert _module_of("POST", "/api/reservaciones/{reservation_id}/checkout") is Module.RESERVATIONS
    assert not ROLE_ACCESS[UserRole.HOUSEKEEPING].allows(Module.RESERVATIONS)
