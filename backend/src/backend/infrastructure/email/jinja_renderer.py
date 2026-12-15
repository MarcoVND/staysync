from jinja2 import Environment, PackageLoader, StrictUndefined, TemplateError, select_autoescape

from backend.domain.emails import EmailTemplateSpec, RenderedEmail, TemplateData
from backend.domain.errors import EmailRenderError
from backend.domain.ports import EmailRenderer


class JinjaEmailRenderer(EmailRenderer):
    """HTML (autoescaped) and plain text from `templates/<name>.html` and `.txt`.

    A variable missing from the data fails the rendering instead of printing an empty space.
    """

    def __init__(self) -> None:
        self._environment = Environment(
            loader=PackageLoader("backend.infrastructure.email", "templates"),
            autoescape=select_autoescape(enabled_extensions=("html",), default=False),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )

    def render(
        self, template: EmailTemplateSpec, brand_name: str, data: TemplateData
    ) -> RenderedEmail:
        try:
            subject = template.subject(data)
            context = {**data, "brand_name": brand_name, "subject": subject}
            html = self._environment.get_template(f"{template.template_name}.html").render(context)
            text = self._environment.get_template(f"{template.template_name}.txt").render(context)
        except (TemplateError, KeyError) as error:
            raise EmailRenderError(
                f"No se pudo generar la plantilla {template.template_name}: {error!r}"
            ) from error
        return RenderedEmail(subject=subject, html=html, text=text)
