from datetime import UTC, datetime

from backend.domain.emails import format_local_datetime


def test_the_moment_is_written_in_spanish_in_the_time_zone_of_the_hotel():
    moment = datetime(2026, 12, 15, 20, 5, tzinfo=UTC)

    assert format_local_datetime(moment, "America/Mexico_City") == "15 de diciembre de 2026, 14:05"


def test_the_day_can_change_with_the_time_zone():
    moment = datetime(2026, 1, 1, 3, 30, tzinfo=UTC)

    assert format_local_datetime(moment, "America/Mexico_City") == "31 de diciembre de 2025, 21:30"
