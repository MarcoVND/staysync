from collections.abc import Iterable

from sqlalchemy import ColumnElement, and_, func, or_
from sqlalchemy.orm import InstrumentedAttribute

LIKE_ESCAPE = "\\"


def contains_pattern(term: str) -> str:
    """`%term%` with the wildcards of the term itself escaped: a typed «%» or «_» is just a character."""
    escaped = (
        term.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", f"{LIKE_ESCAPE}%")
        .replace("_", f"{LIKE_ESCAPE}_")
    )
    return f"%{escaped}%"


def every_term_in_any(
    terms: Iterable[str],
    columns: Iterable[InstrumentedAttribute[str] | InstrumentedAttribute[str | None]],
) -> ColumnElement[bool]:
    """Every term (already normalized, see `search_terms`) is in at least one column, ignoring case and accents.

    Needs the `unaccent` extension (migration 0009).
    """
    column_list = list(columns)
    return and_(
        *(
            or_(
                *(
                    func.unaccent(column).ilike(contains_pattern(term), escape=LIKE_ESCAPE)
                    for column in column_list
                )
            )
            for term in terms
        )
    )
