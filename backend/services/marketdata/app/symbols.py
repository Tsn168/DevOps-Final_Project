"""Map the several symbol spellings used on the wire onto the configured pair.

Callers disagree about the separator: the Market Data API documents
``BTC/USDT`` (see README), while the Trading and Portfolio clients strip the
slash so the pair fits in a URL path (``BTCUSDT``). Resolving here keeps both
spellings working and keeps the response's ``symbol`` field in the configured
display form.
"""


def _key(value: str) -> str:
    return value.strip().upper().replace("/", "")


def resolve_symbol(requested: str, tracked: list[str]) -> str | None:
    """Return the configured symbol matching ``requested``, or None.

    Accepts ``BTC/USDT``, ``BTCUSDT`` and ``btcusdt``. Returns the exact entry
    from ``tracked`` (so the response keeps the display form). Returns None when
    nothing matches, or when the match is ambiguous (two configured entries that
    differ only by case or separator), which is treated as "not configured".
    """
    key = _key(requested)
    if not key:
        return None
    matches = [candidate for candidate in tracked if _key(candidate) == key]
    return matches[0] if len(matches) == 1 else None
