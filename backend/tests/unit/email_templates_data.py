"""Sample variables for each template: the exact set the registry requires."""

from backend.domain.emails import PlatformEmailType
from backend.domain.enums import EmailType

RESERVATION = {"guest_name": "Ana López", "folio": "R-0042"}
STAY = {
    "check_in_date": "viernes 18 de diciembre de 2026",
    "check_out_date": "domingo 20 de diciembre de 2026",
}

STAY_DETAILS = {
    **STAY,
    "location_name": "Sucursal Centro",
    "rooms": [
        {
            "label": "101 · Doble",
            "value": "18 de diciembre de 2026 al 20 de diciembre de 2026",
        }
    ],
}
ACCOUNT = {
    "total": "$2,500.00",
    "amount_paid": "$1,250.00",
    "balance_due": "$1,250.00",
    "check_in_time": "15:00",
    "check_out_time": "12:00",
}

SAMPLE_HOTEL_DATA = {
    EmailType.RESERVATION_CONFIRMED: {**RESERVATION, **STAY_DETAILS, **ACCOUNT},
    EmailType.ARRIVAL_REMINDER: {
        **RESERVATION,
        "check_in_date": STAY["check_in_date"],
        "location_name": "Sucursal Centro",
    },
    EmailType.RESERVATION_CHANGED: {
        **RESERVATION,
        **STAY_DETAILS,
        **ACCOUNT,
        "change_summary": "Se agregó una habitación.",
    },
    EmailType.RESERVATION_RESCHEDULED: {
        **RESERVATION,
        **STAY_DETAILS,
        **ACCOUNT,
        "previous_check_in_date": "lunes 14 de diciembre de 2026",
        "previous_check_out_date": "miércoles 16 de diciembre de 2026",
    },
    EmailType.RESERVATION_CANCELLED: {**RESERVATION, **STAY_DETAILS},
    EmailType.PAYMENT_RECEIPT: {
        **RESERVATION,
        "receipt_number": "C-000007",
        "hotel_name": "Hotel Real del Gorrión",
        "location_name": "Sucursal Centro",
        "paid_at": "15 de diciembre de 2026, 10:30",
        "payment_concept": "Anticipo",
        "lines": [
            {"label": "Efectivo", "value": "$1,000.00"},
            {"label": "Transferencia (REF-9)", "value": "$250.00"},
        ],
        "amount": "$1,250.00",
        "change": "$50.00",
        "remaining_balance": "$1,250.00",
    },
    EmailType.PASSWORD_RESET: {
        "full_name": "Ana López",
        "reset_link": "https://app.example.com/restablecer?token=SECRET-RESET",
        "expires_in_minutes": "60",
    },
    EmailType.ACCOUNT_SETUP: {
        "full_name": "Ana López",
        "role_name": "Recepcionista",
        "setup_link": "https://app.example.com/activar?token=SECRET-SETUP",
        "expires_in_hours": "48",
    },
    EmailType.PASSWORD_CHANGED: {
        "full_name": "Ana López",
        "changed_at": "15 de diciembre de 2026, 10:30",
    },
}

SAMPLE_PLATFORM_DATA = {
    PlatformEmailType.PLATFORM_ACCOUNT_SETUP: {
        "full_name": "Luis Pérez",
        "role_name": "Soporte",
        "setup_link": "https://panel.example.com/activar?token=SECRET-PLATFORM",
        "expires_in_hours": "48",
    },
    PlatformEmailType.PLATFORM_PASSWORD_RESET: {
        "full_name": "Luis Pérez",
        "reset_link": "https://panel.example.com/restablecer?token=SECRET-PLATFORM",
        "expires_in_minutes": "60",
    },
}
