"""Validation helpers for service request bodies: strip text before its length checks, and raise plain messages.

A plain `ValueError` in a Pydantic validator reaches the client as "Value error, <msg>"; `invalid(msg)` raises a
`PydanticCustomError` instead, so the 422 `msg` is just the sentence."""

from pydantic_core import PydanticCustomError


def invalid(msg: str) -> PydanticCustomError:
    return PydanticCustomError("value_error", msg)


def stripped(v, *, name: str, min_len: int = 0, required: bool = True):
    """Strip a text field, then enforce a minimum length with a plain message (whitespace-only counts as empty)."""
    if v is None:
        return v
    if not isinstance(v, str):
        return v  # Pydantic's own type check reports it
    v = v.strip()
    if not v and not required:
        return v
    if len(v) < min_len:
        raise invalid(f"{name} is required" if not v else f"{name} needs at least {min_len} characters")
    return v
