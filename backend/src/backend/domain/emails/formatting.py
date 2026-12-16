from datetime import datetime
from zoneinfo import ZoneInfo

_MONTH_NAMES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def format_local_datetime(moment: datetime, timezone_name: str) -> str:
    """Display-ready text for an email, in the hotel's time zone: "15 de diciembre de 2026, 14:30"."""
    local = moment.astimezone(ZoneInfo(timezone_name))
    return f"{local.day} de {_MONTH_NAMES[local.month - 1]} de {local.year}, {local:%H:%M}"
