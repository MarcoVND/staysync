"""HU-46: GET /api/notificaciones, POST /api/notificaciones/{id}/leida and /leidas."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.domain.users import UserRole
from tests.integration.conftest import CreateRoom, CreateUser, bearer, login
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_cleaning_assignment_api import rows
from tests.integration.test_cleaning_taking_api import Factory, Hotel
from tests.integration.test_cleaning_taking_api import hotel as hotel
from tests.integration.test_cleaning_taking_api import mari as mari

URL = "/api/notificaciones"
ALL_READ_URL = f"{URL}/leidas"


def read_url(notification_id: int) -> str:
    return f"{URL}/{notification_id}/leida"


async def add_notice(
    session_factory: Factory, user_id: int, title: str = "Aviso", minutes: int = 0
) -> int:
    """A notice `minutes` after the first one, of the hotel of its user."""
    async with session_factory() as session, session.begin():
        return await session.scalar(
            text(
                "INSERT INTO staff_notifications (hotel_id, user_id, type, title, created_at) "
                "SELECT hotel_id, id, 'room_dirty', :title, "
                "timestamptz '2026-01-01 08:00Z' + make_interval(mins => :minutes) "
                "FROM users WHERE id = :user_id RETURNING id"
            ),
            {"user_id": user_id, "title": title, "minutes": minutes},
        )


async def read_marks(session_factory: Factory) -> dict[int, bool]:
    found = await rows(session_factory, "SELECT id, read_at IS NOT NULL FROM staff_notifications")
    return dict(found)


async def test_the_latest_first_with_the_pages_and_the_unread_of_the_whole_inbox(
    client: httpx.AsyncClient, mari: dict[str, str], hotel: Hotel, session_factory: Factory
):
    user = hotel.users["Mari"]
    old = await add_notice(session_factory, user, "Vieja", 0)
    # Two of the same instant (one operation): the id settles the order.
    tie_1 = await add_notice(session_factory, user, "Empate 1", 5)
    tie_2 = await add_notice(session_factory, user, "Empate 2", 5)
    await add_notice(session_factory, hotel.users["Lupe"], "De Lupe", 9)
    await client.post(read_url(old), headers=mari)

    first = (await client.get(URL, headers=mari, params={"page_size": 2})).json()
    second = (await client.get(URL, headers=mari, params={"page_size": 2, "page": 2})).json()

    assert [item["id"] for item in first["items"]] == [tie_2, tie_1]
    assert (first["total"], first["page"], first["page_size"]) == (3, 1, 2)
    assert first["unread_count"] == second["unread_count"] == 2
    [read] = second["items"]
    assert read["id"] == old
    assert read["read_at"] == "2026-01-01T08:00:00Z"
    assert first["items"][0] == {
        "id": tie_2,
        "type": "room_dirty",
        "title": "Empate 2",
        "body": None,
        "path": "/pendientes",
        "created_at": "2026-01-01T08:05:00Z",
        "read_at": None,
    }


async def test_the_three_roles_have_their_inbox_and_nobody_else(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    create_user: CreateUser,
):
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    reception = bearer(await login(client, "recepcion@hotel.mx"))

    for headers in (mari, manager_headers, reception):
        response = await client.get(URL, headers=headers)
        assert response.status_code == 200
        assert (response.json()["items"], response.json()["unread_count"]) == ([], 0)
        assert (await client.post(ALL_READ_URL, headers=headers)).status_code == 204
    assert (await client.get(URL)).status_code == 401
    assert (await client.post(ALL_READ_URL)).status_code == 401
    assert (await client.post(read_url(1))).status_code == 401


async def test_reading_again_keeps_the_first_time(
    client: httpx.AsyncClient, mari: dict[str, str], hotel: Hotel, session_factory: Factory, clock
):
    notice = await add_notice(session_factory, hotel.users["Mari"])
    first_time = clock.now()

    assert (await client.post(read_url(notice), headers=mari)).status_code == 204
    clock.advance(timedelta(minutes=5))
    assert (await client.post(read_url(notice), headers=mari)).status_code == 204
    assert (await client.post(ALL_READ_URL, headers=mari)).status_code == 204

    assert await rows(session_factory, "SELECT read_at FROM staff_notifications") == [(first_time,)]


async def test_the_notice_of_somebody_else_answers_404_and_stays_unread(
    client: httpx.AsyncClient, mari: dict[str, str], hotel: Hotel, session_factory: Factory
):
    others = await add_notice(session_factory, hotel.users["Lupe"])

    for notification_id in (others, 999_999):
        response = await client.post(read_url(notification_id), headers=mari)
        assert response.status_code == 404
    assert await read_marks(session_factory) == {others: False}


async def test_marking_all_only_touches_the_notices_of_the_user(
    client: httpx.AsyncClient, mari: dict[str, str], hotel: Hotel, session_factory: Factory
):
    mine = [await add_notice(session_factory, hotel.users["Mari"]) for _ in range(2)]
    others = await add_notice(session_factory, hotel.users["Lupe"])

    assert (await client.post(ALL_READ_URL, headers=mari)).status_code == 204

    assert await read_marks(session_factory) == {mine[0]: True, mine[1]: True, others: False}
    assert (await client.get(URL, headers=mari)).json()["unread_count"] == 0


async def test_the_notices_of_another_hotel_do_not_exist(
    client: httpx.AsyncClient, two_hotels: TwoHotels, session_factory: Factory
):
    a, b = two_hotels.a.manager, two_hotels.b.manager
    notice = await add_notice(session_factory, a.id)
    headers = bearer_header(b.token)

    assert (await client.get(URL, headers=headers)).json()["total"] == 0
    assert (await client.post(read_url(notice), headers=headers)).status_code == 404
    await client.post(ALL_READ_URL, headers=headers)
    assert await read_marks(session_factory) == {notice: False}


async def test_a_reported_failure_opens_its_report(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
):
    room = await create_room(hotel.centro, hotel.room_type, "101")
    data = {"room_id": str(room), "description": "Fuga en el baño"}
    report = await client.post("/api/mantenimiento", headers=mari, data=data)

    inbox = (await client.get(URL, headers=manager_headers)).json()

    assert inbox["unread_count"] == 1
    path = inbox["items"][0]["path"]
    assert path == f"/mantenimiento/{report.json()['id']}"
    assert (await client.get(f"/api{path}", headers=manager_headers)).status_code == 200


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
async def test_a_wrong_page_answers_422(client: httpx.AsyncClient, mari: dict[str, str], params):
    assert (await client.get(URL, headers=mari, params=params)).status_code == 422


async def test_a_long_inbox_costs_the_same_queries(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
    app_engine: AsyncEngine,
):
    async def statements() -> int:
        count = 0

        def counted(*_args: object) -> None:
            nonlocal count
            count += 1

        event.listen(app_engine.sync_engine, "before_cursor_execute", counted)
        try:
            assert (await client.get(URL, headers=mari)).status_code == 200
        finally:
            event.remove(app_engine.sync_engine, "before_cursor_execute", counted)
        return count

    await add_notice(session_factory, hotel.users["Mari"])
    one = await statements()
    for minutes in range(15):
        await add_notice(session_factory, hotel.users["Mari"], minutes=minutes)

    assert await statements() == one > 0
