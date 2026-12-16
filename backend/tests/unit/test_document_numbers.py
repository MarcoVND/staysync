import pytest

from backend.domain.numbering import DocumentType


@pytest.mark.parametrize(
    ("document_type", "number", "expected"),
    [
        (DocumentType.RESERVATION_FOLIO, 1, "R-000001"),
        (DocumentType.RESERVATION_FOLIO, 42, "R-000042"),
        (DocumentType.PAYMENT_RECEIPT, 1, "C-000001"),
        (DocumentType.PAYMENT_RECEIPT, 999999, "C-999999"),
        (DocumentType.RESERVATION_FOLIO, 1000000, "R-1000000"),
    ],
)
def test_format_pads_to_six_digits_and_grows_beyond(
    document_type: DocumentType, number: int, expected: str
) -> None:
    assert document_type.format(number) == expected


@pytest.mark.parametrize("number", [0, -1])
def test_format_rejects_numbers_below_one(number: int) -> None:
    with pytest.raises(ValueError):
        DocumentType.RESERVATION_FOLIO.format(number)


def test_next_after_starts_at_one_when_nothing_was_issued() -> None:
    assert DocumentType.RESERVATION_FOLIO.next_after(None) == "R-000001"


def test_next_after_continues_from_the_highest_number() -> None:
    assert DocumentType.PAYMENT_RECEIPT.next_after(999999) == "C-1000000"


def test_each_type_has_its_own_prefix_and_lock_key() -> None:
    assert {document.prefix for document in DocumentType} == {"R", "C"}
    assert len({document.lock_key for document in DocumentType}) == len(DocumentType)
