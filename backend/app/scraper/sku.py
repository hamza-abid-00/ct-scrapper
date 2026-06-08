"""SKU normalization helpers.

Canadian Tire shows SKUs to customers as ``XXX-XXXX-X`` (e.g. ``037-6236-8``)
while the API returns the raw catalog code (e.g. ``0376236P``). We store the
display-formatted SKU so it round-trips identically in the UI, exports and
search.
"""

from __future__ import annotations

import re

_NON_ALPHANUM = re.compile(r"[^A-Za-z0-9]")


def normalize_sku(raw: str | None) -> str | None:
    """Return ``raw`` formatted as ``XXX-XXXX-X``.

    The Canadian Tire catalog code is 8 alphanumeric characters; we split it
    after the 3rd and 7th characters. Anything shorter/longer is returned with
    only the non-alphanumeric separators stripped so we never lose data.
    """

    if raw is None:
        return None
    clean = _NON_ALPHANUM.sub("", str(raw)).upper()
    if not clean:
        return None
    if len(clean) == 8:
        return f"{clean[:3]}-{clean[3:7]}-{clean[7]}"
    if len(clean) == 7:
        return f"{clean[:3]}-{clean[3:7]}-0"
    return clean


def raw_sku(formatted: str | None) -> str | None:
    """Inverse of :func:`normalize_sku` — strip dashes."""

    if formatted is None:
        return None
    return _NON_ALPHANUM.sub("", str(formatted)).upper() or None
