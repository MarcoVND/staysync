"""HU-10: the manager defines seasonal rates; the receptionist can read them and quote a stay."""

import asyncio
from datetime import date

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateHotel,
    CreateLocation,
    CreateRoom,
    CreateRoomType,
    CreateUser,
    bearer,
    login,
)
from tests.integration.users_helpers import SessionFactory, rows

SEASONS_URL = "/api/temporadas"
QUOTE_URL = "/api/tarifas/cotizacion"
EASTER = {
    "name": "Semana Santa",
    "start_date": "2026-03-29",
    "end_date": "2026-04-05",
    "priority": 5,
}


def season_url(season_id: int) -> str:
    return f"{SEASONS_URL}/{season_id}"


def rate(room_type_id: int, price: str) -> dict[str, object]:
    return {"room_type_id": room_type_id, "price_per_night": price}


async def create(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: object
) -> httpx.Response:
    return await client.post(SEASONS_URL, json=EASTER | overrides, headers=headers)


async def audit_entries(session_factory: SessionFactory, action: str) -> list:
    return await rows(
        session_factory, f"SELECT * FROM audit_logs WHERE action = '{action}' ORDER BY id"
    )


async def headers_of(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
) -> dict[str, str]:
    location_id = await create_location("Sede del personal")
    await create_user(email=f"{role.value}@hotel.mx", role=role, location_id=location_id)
    return bearer(await login(client, f"{role.value}@hotel.mx"))


# --- Criterion: a season has a name, a date range, a priority and a price per room type ---


async def test_the_manager_creates_a_season_with_its_prices(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    double = await create_room_type("Doble")
    suite = await create_room_type("Suite")

    response = await create(
        client,
        manager_headers,
        name="  Semana Santa ",
        rates=[rate(suite, "1500"), rate(double, "1200.5")],
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        **EASTER,
        "is_active": True,
        "rates": [rate(double, "1200.50"), rate(suite, "1500.00")],
        "overlapping_seasons": [],
    }
    stored = await rows(session_factory, "SELECT room_type_id, price_per_night FROM season_rates")
    assert {(row["room_type_id"], str(row["price_per_night"])) for row in stored} == {
        (double, "1200.50"),
        (suite, "1500.00"),
    }


async def test_a_season_without_rates_is_valid_and_the_priority_defaults_to_zero(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    body = {"name": "Puente", "start_date": "2026-05-01", "end_date": "2026-05-03"}

    response = await client.post(SEASONS_URL, json=body, headers=manager_headers)

    assert response.status_code == 201
    assert (response.json()["priority"], response.json()["rates"]) == (0, [])


async def test_a_one_day_season_is_valid(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await create(
        client, manager_headers, name="Año Nuevo", start_date="2026-12-31", end_date="2026-12-31"
    )

    assert response.status_code == 201


# --- Validation (422 next to the field) ---


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"name": "   "}, "name", "Escribe el nombre de la temporada"),
        ({"name": "x" * 81}, "name", "El nombre no puede tener más de 80 caracteres"),
        (
            {"end_date": "2026-03-28"},
            "end_date",
            "La fecha final no puede ser anterior a la inicial",
        ),
        ({"priority": -1}, "priority", "La prioridad debe estar entre 0 y 999"),
        ({"priority": 1000}, "priority", "La prioridad debe estar entre 0 y 999"),
        ({"priority": "alta"}, "priority", "Debe ser un número entero"),
        ({"start_date": "29/03/2026"}, "start_date", "El valor no es válido"),
        ({"end_date": None}, "end_date", "El valor no es válido"),
    ],
)
async def test_invalid_fields_answer_422_with_the_message_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    overrides: dict[str, object],
    field: str,
    message: str,
):
    response = await create(client, manager_headers, **overrides)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["details"][field] == [message]
    assert await rows(session_factory, "SELECT id FROM seasons") == []
    assert await audit_entries(session_factory, "season_created") == []


@pytest.mark.parametrize(
    ("price", "message"),
    [
        ("-1", "El precio no puede ser negativo"),
        ("10.999", "Usa máximo 2 decimales"),
        ("mucho", "Debe ser un número"),
        ("1000000000", "El monto es demasiado grande"),
    ],
)
async def test_an_invalid_price_is_reported_next_to_the_price_of_its_type(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    price: str,
    message: str,
):
    double = await create_room_type("Doble")

    response = await create(client, manager_headers, rates=[rate(double, price)])

    assert response.status_code == 422
    details = response.json()["details"]
    assert message in next(iter(details.values()))
    if price != "mucho":  # a malformed number is reported by the shape check, by position
        assert details == {f"rates.{double}": [message]}


async def test_a_type_cannot_have_two_prices_in_the_same_season(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")

    response = await create(
        client, manager_headers, rates=[rate(double, "900"), rate(double, "950")]
    )

    assert response.status_code == 422
    assert response.json()["details"] == {
        f"rates.{double}": ["Cada tipo de habitación solo puede tener un precio por temporada"]
    }


async def test_only_active_room_types_of_the_hotel_can_have_a_price(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    closed = await create_room_type("Antigua", is_active=False)
    foreign = await create_room_type("Ajena", hotel=await create_hotel("Hotel B", "hotel-b"))

    for room_type_id in (closed, foreign, 999999):
        response = await create(client, manager_headers, rates=[rate(room_type_id, "900")])
        assert response.status_code == 422
        assert response.json()["details"] == {
            f"rates.{room_type_id}": ["Selecciona un tipo de habitación activo del hotel"]
        }
    assert await rows(session_factory, "SELECT id FROM seasons") == []


async def test_the_database_refuses_an_end_date_before_the_start(
    session_factory: SessionFactory, hotel_id: int
):
    with pytest.raises(IntegrityError, match="valid_date_range"):
        async with session_factory() as session, session.begin():
            await session.execute(
                text(
                    "INSERT INTO seasons (hotel_id, name, start_date, end_date) "
                    "VALUES (:hotel_id, 'Rara', '2026-05-02', '2026-05-01')"
                ),
                {"hotel_id": hotel_id},
            )


# --- The name is not repeated within the hotel ---


@pytest.mark.parametrize("duplicate", ["Semana Santa", "semana santa", "  SEMANA SANTA  "])
async def test_a_repeated_name_answers_409_next_to_the_name_field_ignoring_case(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    duplicate: str,
):
    await create(client, manager_headers)

    response = await create(client, manager_headers, name=duplicate)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "season_name_unavailable"
    assert body["details"] == {"name": ["Ya existe una temporada con ese nombre"]}
    assert len(await rows(session_factory, "SELECT id FROM seasons")) == 1


async def test_editing_to_the_name_of_another_season_answers_409_but_keeping_its_own_is_fine(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create(client, manager_headers)
    summer = (await create(client, manager_headers, name="Verano")).json()["id"]

    taken = await client.patch(
        season_url(summer), json={"name": "SEMANA SANTA"}, headers=manager_headers
    )
    own = await client.patch(season_url(summer), json={"name": "verano"}, headers=manager_headers)

    assert taken.status_code == 409
    assert taken.json()["details"] == {"name": ["Ya existe una temporada con ese nombre"]}
    assert own.status_code == 200


async def test_an_inactive_season_still_holds_its_name(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    first = (await create(client, manager_headers)).json()["id"]
    await client.patch(season_url(first), json={"is_active": False}, headers=manager_headers)

    assert (await create(client, manager_headers)).status_code == 409


async def test_two_simultaneous_requests_with_the_same_name_cannot_both_win(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    results = await asyncio.gather(
        *(create(client, manager_headers, name=name) for name in ("Verano", "VERANO", "verano"))
    )

    assert sorted(response.status_code for response in results) == [201, 409, 409]
    assert len(await rows(session_factory, "SELECT id FROM seasons")) == 1


async def test_another_hotel_may_use_the_same_name(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    create_hotel: CreateHotel,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "INSERT INTO seasons (hotel_id, name, start_date, end_date) "
                "VALUES (:hotel_id, 'Semana Santa', '2026-03-29', '2026-04-05')"
            ),
            {"hotel_id": other_hotel_id},
        )

    assert (await create(client, manager_headers)).status_code == 201


# --- Criterion: overlapping seasons are saved anyway and reported ---


async def test_an_overlapping_season_is_saved_and_the_response_lists_the_overlaps(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    easter = (await create(client, manager_headers)).json()

    response = await create(
        client,
        manager_headers,
        name="Primavera",
        start_date="2026-04-05",
        end_date="2026-06-20",
        priority=1,
    )

    assert response.status_code == 201
    assert response.json()["overlapping_seasons"] == [
        {
            "id": easter["id"],
            "name": "Semana Santa",
            "start_date": "2026-03-29",
            "end_date": "2026-04-05",
            "priority": 5,
        }
    ]
    assert len(await rows(session_factory, "SELECT id FROM seasons")) == 2  # saved anyway


async def test_seasons_on_consecutive_days_do_not_overlap(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create(client, manager_headers)

    response = await create(
        client, manager_headers, name="Después", start_date="2026-04-06", end_date="2026-04-30"
    )

    assert response.json()["overlapping_seasons"] == []


async def test_editing_the_dates_reports_the_new_overlaps(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create(client, manager_headers)
    summer = (
        await create(
            client, manager_headers, name="Verano", start_date="2026-07-01", end_date="2026-08-31"
        )
    ).json()
    assert summer["overlapping_seasons"] == []

    response = await client.patch(
        season_url(summer["id"]), json={"start_date": "2026-04-01"}, headers=manager_headers
    )

    assert response.status_code == 200
    assert [other["name"] for other in response.json()["overlapping_seasons"]] == ["Semana Santa"]


async def test_the_list_reports_the_overlaps_of_every_season_and_ignores_the_inactive_ones(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create(client, manager_headers)
    await create(
        client, manager_headers, name="Puente", start_date="2026-04-01", end_date="2026-04-03"
    )
    closed = (
        await create(
            client, manager_headers, name="Cerrada", start_date="2026-04-01", end_date="2026-04-03"
        )
    ).json()["id"]
    await client.patch(season_url(closed), json={"is_active": False}, headers=manager_headers)

    listed = (
        await client.get(SEASONS_URL, params={"include_inactive": "true"}, headers=manager_headers)
    ).json()

    assert {
        item["name"]: sorted(o["name"] for o in item["overlapping_seasons"]) for item in listed
    } == {
        "Semana Santa": ["Puente"],
        "Puente": ["Semana Santa"],
        "Cerrada": [],
    }


# --- The list ---


async def test_the_list_is_ordered_by_start_date_and_hides_the_inactive_seasons_by_default(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create(
        client, manager_headers, name="Verano", start_date="2026-07-01", end_date="2026-07-31"
    )
    await create(client, manager_headers)
    closed = (
        await create(
            client, manager_headers, name="Antigua", start_date="2026-01-01", end_date="2026-01-10"
        )
    ).json()["id"]
    await client.patch(season_url(closed), json={"is_active": False}, headers=manager_headers)

    active = (await client.get(SEASONS_URL, headers=manager_headers)).json()
    everything = (
        await client.get(SEASONS_URL, params={"include_inactive": "true"}, headers=manager_headers)
    ).json()

    assert [season["name"] for season in active] == ["Semana Santa", "Verano"]
    assert [season["name"] for season in everything] == ["Antigua", "Semana Santa", "Verano"]


# --- Permissions ---


async def test_the_manager_and_the_receptionist_read_the_active_seasons(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
):
    await create(client, manager_headers)
    headers = await headers_of(client, create_user, create_location, UserRole.RECEPTIONIST)

    response = await client.get(SEASONS_URL, headers=headers)

    assert response.status_code == 200
    assert [season["name"] for season in response.json()] == ["Semana Santa"]


async def test_housekeeping_cannot_read_the_seasons_nor_quote(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation
):
    headers = await headers_of(client, create_user, create_location, UserRole.HOUSEKEEPING)

    responses = [
        await client.get(SEASONS_URL, headers=headers),
        await client.get(
            QUOTE_URL,
            params={"room_type_id": 1, "check_in": "2026-06-01", "check_out": "2026-06-02"},
            headers=headers,
        ),
    ]

    assert [response.status_code for response in responses] == [403, 403]


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_writes_or_sees_the_inactive_seasons(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
    role: UserRole,
):
    existing = (await create(client, manager_headers)).json()["id"]
    headers = await headers_of(client, create_user, create_location, role)

    responses = [
        await client.post(SEASONS_URL, json=EASTER | {"name": "Otra"}, headers=headers),
        await client.patch(season_url(existing), json={"name": "Hackeada"}, headers=headers),
        await client.patch(season_url(existing), json={"is_active": False}, headers=headers),
        await client.get(SEASONS_URL, params={"include_inactive": "true"}, headers=headers),
    ]

    assert [response.status_code for response in responses] == [403] * 4
    stored = await rows(
        session_factory, f"SELECT name, is_active FROM seasons WHERE id = {existing}"
    )
    assert (stored[0]["name"], stored[0]["is_active"]) == ("Semana Santa", True)


async def test_the_endpoints_need_a_session(client: httpx.AsyncClient):
    responses = [
        await client.get(SEASONS_URL),
        await client.post(SEASONS_URL, json=EASTER),
        await client.patch(season_url(1), json={"name": "X"}),
        await client.get(QUOTE_URL),
    ]

    assert [response.status_code for response in responses] == [401] * 4


async def test_there_is_no_delete(client: httpx.AsyncClient, manager_headers: dict[str, str]):
    existing = (await create(client, manager_headers)).json()["id"]

    response = await client.delete(season_url(existing), headers=manager_headers)

    assert response.status_code == 405


# --- Tenant isolation ---


async def test_a_season_of_another_hotel_or_unknown_answers_404_on_patch(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    async with session_factory() as session, session.begin():
        foreign = (
            await session.execute(
                text(
                    "INSERT INTO seasons (hotel_id, name, start_date, end_date) "
                    "VALUES (:hotel_id, 'Ajena', '2026-03-29', '2026-04-05') RETURNING id"
                ),
                {"hotel_id": other_hotel_id},
            )
        ).scalar_one()

    for season_id in (foreign, 999999):
        response = await client.patch(
            season_url(season_id), json={"name": "Mía"}, headers=manager_headers
        )
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"

    assert [row["name"] for row in await rows(session_factory, "SELECT name FROM seasons")] == [
        "Ajena"
    ]


async def test_the_list_and_the_overlaps_only_show_the_seasons_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "INSERT INTO seasons (hotel_id, name, start_date, end_date) "
                "VALUES (:hotel_id, 'Ajena', '2026-03-29', '2026-04-05')"
            ),
            {"hotel_id": other_hotel_id},
        )

    created = await create(client, manager_headers)
    listed = (await client.get(SEASONS_URL, headers=manager_headers)).json()

    assert created.json()["overlapping_seasons"] == []
    assert [season["name"] for season in listed] == ["Semana Santa"]


# --- Editing ---


async def test_a_partial_edit_changes_only_what_is_sent_and_audits_only_that(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    double = await create_room_type("Doble")
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]

    response = await client.patch(
        season_url(season_id), json={"priority": 9, "name": None}, headers=manager_headers
    )

    assert response.status_code == 200
    assert (response.json()["priority"], response.json()["name"]) == (9, "Semana Santa")
    assert response.json()["rates"] == [rate(double, "1200.00")]
    (entry,) = await audit_entries(session_factory, "season_updated")
    assert (entry["old_values"], entry["new_values"]) == ({"priority": 5}, {"priority": 9})


async def test_sending_rates_replaces_all_of_them_and_audits_the_rates_only(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    double = await create_room_type("Doble")
    suite = await create_room_type("Suite")
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]

    response = await client.patch(
        season_url(season_id), json={"rates": [rate(suite, "2000")]}, headers=manager_headers
    )

    assert response.json()["rates"] == [rate(suite, "2000.00")]
    stored = await rows(session_factory, "SELECT room_type_id FROM season_rates")
    assert [row["room_type_id"] for row in stored] == [suite]
    (entry,) = await audit_entries(session_factory, "season_updated")
    assert entry["old_values"] == {"rates": {str(double): "1200.00"}}
    assert entry["new_values"] == {"rates": {str(suite): "2000.00"}}


async def test_an_empty_list_of_rates_removes_every_price(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]

    response = await client.patch(
        season_url(season_id), json={"rates": []}, headers=manager_headers
    )

    assert response.json()["rates"] == []


async def test_a_type_closed_after_being_priced_keeps_its_price_when_the_season_is_edited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    double = await create_room_type("Doble")
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE room_types SET is_active = false"))

    response = await client.patch(
        season_url(season_id),
        json={"priority": 1, "rates": [rate(double, "1200")]},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert response.json()["rates"] == [rate(double, "1200.00")]


async def test_an_edit_without_real_changes_writes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    double = await create_room_type("Doble")
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]
    before = await rows(session_factory, f"SELECT updated_at FROM seasons WHERE id = {season_id}")

    response = await client.patch(
        season_url(season_id),
        json={"name": " Semana Santa ", "priority": 5, "rates": [rate(double, "1200.00")]},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert await audit_entries(session_factory, "season_updated") == []
    after = await rows(session_factory, f"SELECT updated_at FROM seasons WHERE id = {season_id}")
    assert after[0]["updated_at"] == before[0]["updated_at"]


async def test_an_edit_that_breaks_a_rule_answers_422_and_changes_nothing(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    season_id = (await create(client, manager_headers)).json()["id"]

    response = await client.patch(
        season_url(season_id), json={"end_date": "2026-03-01"}, headers=manager_headers
    )

    assert response.status_code == 422
    assert response.json()["details"] == {
        "end_date": ["La fecha final no puede ser anterior a la inicial"]
    }
    stored = await rows(session_factory, f"SELECT end_date FROM seasons WHERE id = {season_id}")
    assert stored[0]["end_date"] == date(2026, 4, 5)
    assert await audit_entries(session_factory, "season_updated") == []


async def test_deactivating_and_reactivating_keep_the_record_and_are_audited(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    season_id = (await create(client, manager_headers)).json()["id"]

    off = await client.patch(
        season_url(season_id), json={"is_active": False}, headers=manager_headers
    )
    on = await client.patch(
        season_url(season_id), json={"is_active": True}, headers=manager_headers
    )

    assert (off.json()["is_active"], on.json()["is_active"]) == (False, True)
    (deactivated,) = await audit_entries(session_factory, "season_deactivated")
    (reactivated,) = await audit_entries(session_factory, "season_reactivated")
    assert deactivated["new_values"] == {"is_active": False}
    assert reactivated["new_values"] == {"is_active": True}


# --- Audit of the creation ---


async def test_the_creation_is_audited_with_the_actor_and_the_new_values(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    double = await create_room_type("Doble")
    created = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()

    (entry,) = await audit_entries(session_factory, "season_created")
    assert entry["entity_id"] == created["id"]
    assert entry["old_values"] is None
    assert entry["new_values"]["name"] == "Semana Santa"
    assert entry["new_values"]["start_date"] == "2026-03-29"
    assert entry["new_values"]["rates"] == {str(double): "1200.00"}
    manager = await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    assert entry["user_id"] == manager[0]["id"]


async def test_a_refused_request_leaves_no_audit_entry(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    await create(client, manager_headers)
    await create(client, manager_headers)

    assert len(await audit_entries(session_factory, "season_created")) == 1


# --- Criterion: each night uses the rate in force on its date (rate service through the quote) ---


async def quote(
    client: httpx.AsyncClient, headers: dict[str, str], room_type_id: int, **params: object
) -> httpx.Response:
    query = {
        "room_type_id": room_type_id,
        "check_in": "2026-03-27",
        "check_out": "2026-03-31",
        "guests": 2,
    } | params
    return await client.get(QUOTE_URL, params=query, headers=headers)


async def test_a_stay_crossing_into_a_season_is_priced_night_by_night(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")  # base price 800, 2 included, up to 4
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]

    response = await quote(client, manager_headers, double)

    assert response.status_code == 200
    body = response.json()
    assert [(n["night"], n["room_rate"], n["season_id"]) for n in body["nights"]] == [
        ("2026-03-27", "800.00", None),
        ("2026-03-28", "800.00", None),
        ("2026-03-29", "1200.00", season_id),
        ("2026-03-30", "1200.00", season_id),
    ]
    assert body["nights"][2]["season_name"] == "Semana Santa"
    assert body["total"] == "4000.00"


async def test_the_first_and_last_day_of_a_season_use_its_price_and_the_check_out_day_does_not(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")
    await create(client, manager_headers, rates=[rate(double, "1200")])

    inside = await quote(
        client, manager_headers, double, check_in="2026-04-05", check_out="2026-04-06"
    )
    after = await quote(
        client, manager_headers, double, check_in="2026-04-06", check_out="2026-04-07"
    )

    assert inside.json()["nights"][0]["room_rate"] == "1200.00"
    assert after.json()["nights"][0]["room_rate"] == "800.00"


async def test_the_higher_priority_season_wins_and_a_type_without_price_uses_the_base_price(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")
    suite = await create_room_type("Suite")
    await create(client, manager_headers, rates=[rate(double, "1200")], priority=1)
    high = (
        await create(
            client, manager_headers, name="Puente", rates=[rate(double, "1800")], priority=9
        )
    ).json()["id"]

    priced = await quote(
        client, manager_headers, double, check_in="2026-04-01", check_out="2026-04-02"
    )
    unpriced = await quote(
        client, manager_headers, suite, check_in="2026-04-01", check_out="2026-04-02"
    )

    assert priced.json()["nights"][0]["season_id"] == high
    assert priced.json()["nights"][0]["room_rate"] == "1800.00"
    assert unpriced.json()["nights"][0]["room_rate"] == "800.00"  # the suite has no price: base


async def test_an_inactive_season_is_not_used_to_price_a_stay(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]
    await client.patch(season_url(season_id), json={"is_active": False}, headers=manager_headers)

    response = await quote(
        client, manager_headers, double, check_in="2026-04-01", check_out="2026-04-02"
    )

    assert response.json()["nights"][0]["room_rate"] == "800.00"


async def test_the_extra_people_are_charged_each_night_above_the_included_capacity(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    double = await create_room_type("Doble")  # 2 included
    await client.patch(
        f"/api/tipos-habitacion/{double}",
        json={"extra_person_price": "150"},
        headers=manager_headers,
    )

    response = await quote(
        client, manager_headers, double, check_in="2026-06-01", check_out="2026-06-03", guests=4
    )

    nights = response.json()["nights"]
    assert [(n["extra_persons"], n["extra_person_rate"], n["total"]) for n in nights] == [
        (2, "150.00", "1100.00"),
        (2, "150.00", "1100.00"),
    ]
    assert response.json()["total"] == "2200.00"


async def test_the_receptionist_can_quote(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
):
    double = await create_room_type("Doble")
    headers = await headers_of(client, create_user, create_location, UserRole.RECEPTIONIST)

    response = await quote(client, headers, double)

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"check_out": "2026-03-27"}, "check_out", "La salida debe ser posterior a la entrada"),
        ({"guests": 0}, "guests", "Debe haber al menos una persona"),
        ({"guests": 5}, "guests", "Las personas rebasan la capacidad máxima del tipo"),
    ],
)
async def test_an_invalid_quote_answers_422_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    overrides: dict[str, object],
    field: str,
    message: str,
):
    double = await create_room_type("Doble")

    response = await quote(client, manager_headers, double, **overrides)

    assert response.status_code == 422
    assert response.json()["details"] == {field: [message]}


async def test_quoting_a_type_of_another_hotel_answers_404(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_room_type: CreateRoomType,
):
    foreign = await create_room_type("Ajena", hotel=await create_hotel("Hotel B", "hotel-b"))

    response = await quote(client, manager_headers, foreign)

    assert response.status_code == 404


# --- Criterion: changing the rates never touches the nights already reserved ---


async def test_changing_the_rates_does_not_change_the_nights_of_existing_reservations(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    reserve,
    session_factory: SessionFactory,
    hotel_id: int,
):
    double = await create_room_type("Doble")
    room_id = await create_room(await create_location("Centro"), double)
    season_id = (await create(client, manager_headers, rates=[rate(double, "1200")])).json()["id"]
    reservation_id = await reserve(room_id)
    async with session_factory() as session, session.begin():
        reservation_room_id = (
            await session.execute(
                text("SELECT id FROM reservation_rooms WHERE reservation_id = :id"),
                {"id": reservation_id},
            )
        ).scalar_one()
        await session.execute(
            text(
                "INSERT INTO reservation_room_nights (hotel_id, reservation_room_id, night_date, "
                "season_id, room_rate, extra_persons, extra_person_rate) VALUES "
                "(:hotel_id, :rr, '2026-03-30', :season_id, 1200, 1, 150), "
                "(:hotel_id, :rr, '2026-03-31', NULL, 800, 0, 0)"
            ),
            {"hotel_id": hotel_id, "rr": reservation_room_id, "season_id": season_id},
        )
    snapshot = "SELECT night_date, season_id, room_rate, extra_persons, extra_person_rate FROM reservation_room_nights ORDER BY night_date"
    before = await rows(session_factory, snapshot)

    await client.patch(
        season_url(season_id),
        json={"rates": [rate(double, "3000")], "start_date": "2026-03-31", "priority": 99},
        headers=manager_headers,
    )
    await client.patch(season_url(season_id), json={"is_active": False}, headers=manager_headers)
    await client.patch(
        f"/api/tipos-habitacion/{double}",
        json={"base_price": "5000", "extra_person_price": "999"},
        headers=manager_headers,
    )

    assert await rows(session_factory, snapshot) == before
    assert [str(row["room_rate"]) for row in before] == ["1200.00", "800.00"]
