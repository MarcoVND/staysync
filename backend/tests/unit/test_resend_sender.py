import json

import httpx
import pytest

from backend.domain.emails import OutgoingEmail
from backend.domain.errors import PermanentEmailError, TransientEmailError
from backend.infrastructure.email.resend_sender import ResendEmailSender

EMAIL = OutgoingEmail(
    sender="Hotel Real del Gorrión <noreply@staysync.mx>",
    recipient="ana@example.com",
    subject="Asunto",
    html="<p>Hola</p>",
    text="Hola",
    idempotency_key="email-1-2-0",
)


def sender_answering(handler) -> ResendEmailSender:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return ResendEmailSender("re_test_key", client=client)


async def test_it_posts_the_message_to_resend_and_returns_the_message_id():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"id": "49a3999c-0ce1-4ea6-ab68-afcd6dc2e794"})

    message_id = await sender_answering(handler).send(EMAIL)

    assert message_id == "49a3999c-0ce1-4ea6-ab68-afcd6dc2e794"
    [request] = requests
    assert (request.method, str(request.url)) == ("POST", "https://api.resend.com/emails")
    assert request.headers["Authorization"] == "Bearer re_test_key"
    assert request.headers["Idempotency-Key"] == "email-1-2-0"
    assert json.loads(request.content) == {
        "from": "Hotel Real del Gorrión <noreply@staysync.mx>",
        "to": ["ana@example.com"],
        "subject": "Asunto",
        "html": "<p>Hola</p>",
        "text": "Hola",
    }


@pytest.mark.parametrize("status", [429, 500, 502, 503, 408])
async def test_rate_limits_timeouts_and_outages_are_transient(status):
    sender = sender_answering(
        lambda request: httpx.Response(status, json={"name": "x", "message": "busy"})
    )

    with pytest.raises(TransientEmailError, match=str(status)):
        await sender.send(EMAIL)


@pytest.mark.parametrize("status", [400, 404, 422])
async def test_other_client_errors_are_permanent(status):
    body = {"statusCode": status, "name": "validation_error", "message": "Invalid `to` field."}
    sender = sender_answering(lambda request: httpx.Response(status, json=body))

    with pytest.raises(PermanentEmailError, match="Invalid `to` field."):
        await sender.send(EMAIL)


async def test_a_concurrent_idempotent_request_is_transient_but_a_reused_key_is_permanent():
    concurrent = {"name": "concurrent_idempotent_requests", "message": "in progress"}
    reused = {"name": "invalid_idempotent_request", "message": "other payload"}

    with pytest.raises(TransientEmailError):
        await sender_answering(lambda request: httpx.Response(409, json=concurrent)).send(EMAIL)
    with pytest.raises(PermanentEmailError):
        await sender_answering(lambda request: httpx.Response(409, json=reused)).send(EMAIL)


@pytest.mark.parametrize(
    "error", [httpx.ConnectTimeout("slow"), httpx.ConnectError("down"), httpx.ReadTimeout("slow")]
)
async def test_network_failures_are_transient(error):
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(TransientEmailError):
        await sender_answering(handler).send(EMAIL)


async def test_an_error_body_that_is_not_json_still_gives_an_error():
    sender = sender_answering(lambda request: httpx.Response(502, text="<html>Bad gateway</html>"))

    with pytest.raises(TransientEmailError, match="502"):
        await sender.send(EMAIL)


async def test_a_success_without_an_id_is_not_trusted():
    sender = sender_answering(lambda request: httpx.Response(200, json={}))

    with pytest.raises(TransientEmailError):
        await sender.send(EMAIL)


@pytest.mark.parametrize("status", [401, 403])
async def test_a_wrong_key_or_unverified_domain_is_retried_while_the_team_fixes_it(status):
    body = {"statusCode": status, "name": "invalid_api_key", "message": "API key is invalid"}
    sender = sender_answering(lambda request: httpx.Response(status, json=body))

    with pytest.raises(TransientEmailError, match="API key is invalid"):
        await sender.send(EMAIL)


async def test_the_api_key_never_appears_in_an_error_message():
    sender = sender_answering(
        lambda request: httpx.Response(403, json={"name": "restricted_api_key", "message": "no"})
    )

    with pytest.raises(TransientEmailError) as error:
        await sender.send(EMAIL)

    assert "re_test_key" not in str(error.value)
