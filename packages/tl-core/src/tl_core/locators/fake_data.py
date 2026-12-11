"""The data of the fake locator (data in code; P2-MOD2 D6). Development and tests only.

Hits are keyed by the record's number (``cur_core_record.key``: the demo project's tags are
``200-V-1027`` and ``300-T-101``) and name documents by their numbers; the fake resolves the numbers
to ids when it is asked, so a hit on a document the world does not hold is not made. The data
holds, on purpose: a drawing hit with a region, a superseded revision, a hit on the restricted
anchor P&ID (it is in the raw page and must never reach a person who may not read it), and a model
hit with a selection. The model hits resolve only in a world that has records with the two model
numbers (the demo project has none yet).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

#: The demo project's anchor documents (``dev/seed/demo_project/anchors.py``).
RESTRICTED_PID: Final = "P200-200-PID-4701"
REVISED_PID: Final = "P200-200-PID-4702"
#: A model's document and its Models record (numbers a model world is given).
MODEL_DOCUMENT: Final = "P200-300-MDL-0001"
MODEL_RECORD: Final = "MDL-0001"

INDEX_AS_OF: Final = "2026-01-01T00:00:00Z"


@dataclass(frozen=True)
class DrawingSpec:
    document: str  # the document's number
    revision: str | None  # the revision code (key ``<number>@<code>``); None is the current one
    page: int | None
    region: tuple[str, str, str, str] | None
    label: str
    confidence: float | None
    matched_on: str


@dataclass(frozen=True)
class ModelSpec:
    document: str  # the model document's number
    model: str  # the Models record's number
    elements: tuple[str, ...]
    box: tuple[str, str, str, str, str, str] | None
    label: str
    confidence: float | None
    matched_on: str


Spec = DrawingSpec | ModelSpec

_GID_1 = "0abcdefghijklmnopqrstu"
_GID_2 = "1ABCDEFGHIJKLMNOPQRSTU"

DATA: Final[dict[str, tuple[Spec, ...]]] = {
    "200-V-1027": (
        DrawingSpec(
            REVISED_PID,
            None,
            1,
            ("0.42", "0.31", "0.47", "0.36"),
            "P&ID 4702 sheet 1 rev B: V-1027",
            0.95,
            "tag",
        ),
        DrawingSpec(
            REVISED_PID,
            "A",
            1,
            ("0.4", "0.3", "0.46", "0.35"),
            "P&ID 4702 sheet 1 rev A: V-1027 (superseded)",
            0.6,
            "tag",
        ),
        DrawingSpec(
            RESTRICTED_PID,
            None,
            2,
            ("0.1", "0.2", "0.18", "0.27"),
            "P&ID 4701 sheet 2 rev A: V-1027",
            0.9,
            "tag",
        ),
        ModelSpec(
            MODEL_DOCUMENT,
            MODEL_RECORD,
            (_GID_1,),
            None,
            "Reactor feed valve, unit model",
            0.8,
            "guid",
        ),
    ),
    "300-T-101": (
        ModelSpec(
            MODEL_DOCUMENT,
            MODEL_RECORD,
            (_GID_1, _GID_2),
            ("0", "0", "0", "12", "12", "9"),
            "Crude tank T-101, tank farm",
            0.85,
            "guid",
        ),
        DrawingSpec(
            REVISED_PID,
            None,
            None,
            None,
            "P&ID 4702: T-101",
            None,
            "tag",
        ),
    ),
}
