"""Small standard-library helpers used to keep core values value-like.

The agent core is deliberately independent from the web framework, persistence
layer, and model SDKs. These helpers make state snapshots safe to share
between a caller and a reducer without giving either side a mutable reference.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from enum import Enum
import hashlib
import json
from typing import Any


class FrozenDict(dict):
    """A JSON-friendly immutable mapping.

    It intentionally subclasses dict so runtime adapters can serialize a
    snapshot without teaching their serializer about a custom mapping type.
    """

    __slots__ = ()

    def _immutable(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("FrozenDict is immutable")

    __setitem__ = _immutable
    __delitem__ = _immutable
    __ior__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable


def freeze(value: Any) -> Any:
    """Recursively copy common mutable containers into immutable values."""

    if isinstance(value, FrozenDict):
        return value
    if isinstance(value, Mapping):
        return FrozenDict((key, freeze(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(freeze(item) for item in value)
    return value


def to_plain(value: Any) -> Any:
    """Convert a core value into deterministic JSON-compatible data."""

    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): to_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((to_plain(item) for item in value), key=repr)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if is_dataclass(value):
        return {
            item.name: to_plain(getattr(value, item.name))
            for item in fields(value)
        }
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return repr(value)


def stable_fingerprint(value: Any) -> str:
    """Return a process-independent digest for a semantic core value."""

    encoded = json.dumps(
        to_plain(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def same_scope(left: Any, right: Any) -> bool:
    """Compare external identifiers without coupling the core to their type."""

    if left is None or right is None:
        return left is right
    return str(left) == str(right)
