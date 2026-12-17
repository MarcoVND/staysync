import pytest

from backend.domain.emails import HOTEL_EMAIL_TEMPLATES, PLATFORM_EMAIL_TEMPLATES, format_sender
from backend.domain.enums import EmailType
from backend.domain.errors import EmailRenderError
from backend.infrastructure.email.jinja_renderer import JinjaEmailRenderer
from tests.unit.email_templates_data import SAMPLE_HOTEL_DATA, SAMPLE_PLATFORM_DATA

HOTEL_NAME = "Hotel Real del Gorrión"
renderer = JinjaEmailRenderer()


@pytest.mark.parametrize("email_type", list(HOTEL_EMAIL_TEMPLATES))
def test_every_hotel_template_renders_with_the_hotel_name_in_header_and_footer(email_type):
    spec = HOTEL_EMAIL_TEMPLATES[email_type]
    data = SAMPLE_HOTEL_DATA[email_type]

    rendered = renderer.render(spec, HOTEL_NAME, data)

    assert rendered.subject == spec.subject(data)
    assert rendered.html.startswith("<!DOCTYPE html>")
    assert f'color:#ffffff;">{HOTEL_NAME}</td>' in rendered.html  # the header cell
    assert f"mensaje automático de {HOTEL_NAME}" in rendered.html
    assert rendered.text.startswith(f"{HOTEL_NAME}\n{'=' * len(HOTEL_NAME)}")
    assert "Ana López" in rendered.html
    assert "Ana López" in rendered.text
    assert "{{" not in rendered.html + rendered.text


@pytest.mark.parametrize("platform_type", list(PLATFORM_EMAIL_TEMPLATES))
def test_every_platform_template_is_sent_in_the_name_of_staysync(platform_type):
    spec = PLATFORM_EMAIL_TEMPLATES[platform_type]
    data = SAMPLE_PLATFORM_DATA[platform_type]

    rendered = renderer.render(spec, "StaySync", data)

    assert 'color:#ffffff;">StaySync</td>' in rendered.html
    assert "Luis Pérez" in rendered.text


@pytest.mark.parametrize(
    ("email_type", "secret_value"),
    [
        (email_type, spec_data[next(iter(HOTEL_EMAIL_TEMPLATES[email_type].secret_variables))])
        for email_type, spec_data in SAMPLE_HOTEL_DATA.items()
        if HOTEL_EMAIL_TEMPLATES[email_type].secret_variables
    ],
)
def test_the_link_of_account_emails_is_in_both_versions(email_type, secret_value):
    rendered = renderer.render(
        HOTEL_EMAIL_TEMPLATES[email_type], HOTEL_NAME, SAMPLE_HOTEL_DATA[email_type]
    )

    assert f'href="{secret_value}"' in rendered.html
    assert secret_value in rendered.text


def test_the_from_address_shows_the_hotel_name():
    assert format_sender(HOTEL_NAME, "noreply@staysync.mx") == f"{HOTEL_NAME} <noreply@staysync.mx>"


def test_html_is_escaped_but_plain_text_is_not():
    spec = next(iter(HOTEL_EMAIL_TEMPLATES.values()))
    data = {**next(iter(SAMPLE_HOTEL_DATA.values())), "guest_name": "<script>alert(1)</script>"}

    rendered = renderer.render(spec, "Hotel <b>&", data)

    assert "<script>" not in rendered.html
    assert "&lt;script&gt;" in rendered.html
    assert "Hotel &lt;b&gt;&amp;" in rendered.html
    assert "<script>alert(1)</script>" in rendered.text


def test_a_missing_variable_fails_instead_of_printing_a_blank():
    spec = next(iter(HOTEL_EMAIL_TEMPLATES.values()))

    with pytest.raises(EmailRenderError):
        renderer.render(spec, HOTEL_NAME, {"guest_name": "Ana"})


def test_html_uses_a_table_layout_with_inline_styles_for_email_clients():
    rendered = renderer.render(
        HOTEL_EMAIL_TEMPLATES[next(iter(HOTEL_EMAIL_TEMPLATES))],
        HOTEL_NAME,
        SAMPLE_HOTEL_DATA[next(iter(HOTEL_EMAIL_TEMPLATES))],
    )

    assert 'role="presentation"' in rendered.html
    assert "<style" not in rendered.html
    assert "<link" not in rendered.html


def _render(email_type, **overrides):
    data = {**SAMPLE_HOTEL_DATA[email_type], **overrides}
    return renderer.render(HOTEL_EMAIL_TEMPLATES[email_type], HOTEL_NAME, data)


@pytest.mark.parametrize(
    "email_type",
    [
        EmailType.RESERVATION_CONFIRMED,
        EmailType.RESERVATION_CHANGED,
        EmailType.RESERVATION_RESCHEDULED,
    ],
)
def test_the_stay_emails_show_dates_rooms_amounts_and_schedules(email_type):
    rendered = _render(email_type)

    for text in (rendered.html, rendered.text):
        for expected in (
            "R-0042",
            "Sucursal Centro",
            "viernes 18 de diciembre de 2026",
            "domingo 20 de diciembre de 2026",
            "101 · Doble",
            "$2,500.00",
            "$1,250.00",
            "15:00",
            "12:00",
        ):
            assert expected in text
    assert "Anticipo pagado" in rendered.text
    assert "Saldo pendiente" in rendered.text


def test_the_changed_email_explains_what_changed():
    rendered = _render(EmailType.RESERVATION_CHANGED)

    assert "Se agregó una habitación." in rendered.html
    assert "Se agregó una habitación." in rendered.text


def test_the_rescheduled_email_shows_the_previous_and_the_new_dates():
    rendered = _render(EmailType.RESERVATION_RESCHEDULED)

    for text in (rendered.html, rendered.text):
        assert "lunes 14 de diciembre de 2026" in text
        assert "miércoles 16 de diciembre de 2026" in text
        assert "viernes 18 de diciembre de 2026" in text


def test_the_cancelled_email_names_the_hotel_and_the_reservation():
    rendered = _render(EmailType.RESERVATION_CANCELLED)

    assert "fue cancelada" in rendered.text
    assert "R-0042" in rendered.text
    assert f"comunícate con {HOTEL_NAME}" in rendered.text


def test_the_receipt_email_shows_the_receipt_number_hotel_lines_change_and_balance():
    rendered = _render(EmailType.PAYMENT_RECEIPT)

    for text in (rendered.html, rendered.text):
        for expected in (
            "C-000007",
            "Hotel Real del Gorrión",
            "Sucursal Centro",
            "R-0042",
            "15 de diciembre de 2026, 10:30",
            "Anticipo",
            "Efectivo",
            "Transferencia (REF-9)",
            "$1,250.00",
            "$50.00",
        ):
            assert expected in text


def test_values_inside_the_rooms_and_lines_are_escaped_in_html():
    rendered = _render(
        EmailType.RESERVATION_CONFIRMED,
        rooms=[{"label": "<b>101</b>", "value": "x & y"}],
    )

    assert "<b>101</b>" not in rendered.html
    assert "&lt;b&gt;101&lt;/b&gt;" in rendered.html
    assert "x &amp; y" in rendered.html
    assert "<b>101</b>" in rendered.text
