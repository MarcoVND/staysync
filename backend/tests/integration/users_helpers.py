"""Helpers shared by the tests of the users endpoints (HU-03, HU-04, HU-05)."""

from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

SessionFactory = async_sessionmaker[AsyncSession]
USERS_URL = "/api/usuarios"
PUBLIC_APP_URL = "https://app.staysync.test"


def new_user_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "full_name": "  Luis Pérez ",
        "email": " Luis.Perez@Hotel.MX ",
        "role": "receptionist",
    }
    return body | overrides


async def rows(session_factory: SessionFactory, query: str) -> list:
    async with session_factory() as session:
        return list((await session.execute(text(query))).mappings())


async def create_pending_user(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: object
) -> dict:
    response = await client.post(USERS_URL, json=new_user_body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def raw_token_of(email_row: dict) -> str:
    link = email_row["template_data"]["setup_link"]
    return parse_qs(urlparse(link).query)["token"][0]
