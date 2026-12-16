import unicodedata


def normalize_search_text(text: str) -> str:
    """Lower case without accents: «JOSÉ» and «jose» are the same search."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def search_terms(query: str | None) -> tuple[str, ...]:
    """The words of a search, normalized. A guest matches when every word is in its name, phone or email."""
    if not query:
        return ()
    return tuple(normalize_search_text(query).split())
