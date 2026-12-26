"""Zero-dependency Unicode literal matching (not morphology or collation)."""
import unicodedata


def normalize_literal(value):
    if not isinstance(value, str):
        raise TypeError("literal search expects text")
    return unicodedata.normalize(
        "NFC", unicodedata.normalize("NFC", value).casefold())


def literal_contains(text, query):
    if not isinstance(query, str) or not query:
        return False
    return normalize_literal(query) in normalize_literal(text)
