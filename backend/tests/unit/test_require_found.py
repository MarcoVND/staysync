import pytest

from backend.application.shared.require_found import require_found
from backend.domain.errors import ResourceNotFoundError


def test_require_found_returns_the_record():
    assert require_found("location", "record") == "record"


def test_require_found_raises_with_the_resource_name_when_the_record_is_missing():
    with pytest.raises(ResourceNotFoundError) as caught:
        require_found("location", None)

    assert caught.value.resource == "location"
