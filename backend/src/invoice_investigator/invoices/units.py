"""Canonical V1 unit codes for recognized piece labels."""

PIECE_CODE = "C62"
PIECE_ALIASES = ("c62", "pc", "pcs", "piece", "pieces", "stk", "stk.")


def canonical_unit(value: str | None) -> str | None:
    if value is not None and value.strip(" ").lower() in PIECE_ALIASES:
        return PIECE_CODE
    return value
