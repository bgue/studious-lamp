"""Count pins read from the committed manifest, never from the live registry (a tautology).

A stale manifest fails the pinned test: run `just gen` and read the manifest diff in the commit.
"""

from __future__ import annotations

import json
from pathlib import Path

MANIFEST = Path(__file__).with_name("manifest.json")


def pin(name: str) -> int:
    """The committed count for `name`."""
    try:
        value = json.loads(MANIFEST.read_text(encoding="utf-8"))[name]
    except KeyError:
        raise KeyError(f"no pin named {name!r} in tests/pins/manifest.json: run just gen") from None
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"pin {name!r} is not an integer")
    return value
