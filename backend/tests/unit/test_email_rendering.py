import pytest

from backend.domain.emails import HOTEL_EMAIL_TEMPLATES, PLATFORM_EMAIL_TEMPLATES, format_sender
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
