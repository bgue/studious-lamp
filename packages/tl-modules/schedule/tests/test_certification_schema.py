"""The module side of the certification record: names, projector, generic commands, files."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from tl_core.modules import require_generic_command
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_mod_schedule import names
from tl_mod_schedule.module import projectors, spec
from tl_mod_schedule.projectors.certification import CertificationProjector

ROOT = Path(__file__).resolve().parents[4]
SCHEMA = ROOT / "schema" / "modules" / "schedule"

GENERIC = (
    "AddLink",
    "SuggestLink",
    "AttachFile",
    "UpdateRecord",
    "VoidRecord",
    "TransitionWorkflow",
    "AcceptLink",
    "RetractLink",
)


def test_the_names_are_the_frozen_ones() -> None:
    assert names.CERTIFICATION == "schedule.Certification"
    assert names.CERTIFICATION_TABLE == "cur_schedule_certification"
    assert names.CERTIFICATION_MADE == "Certification.Made"
    assert names.KINDS_SETTING == "schedule.certification_kinds"
    assert (names.VIEW_WORD, names.CERTIFY_WORD) == ("schedule.view", "schedule.certify")
    assert (names.NOTE_MAX, names.KIND_MAX) == (500, 32)
    assert names.CERTIFICATION in names.RECORD_TYPES


def test_the_record_type_is_the_one_the_schema_annotates() -> None:
    text = (SCHEMA / "certification.yaml").read_text(encoding="utf-8")
    assert re.findall(r'tl:record_types: "([^"]+)"', text) == [names.CERTIFICATION]
    assert "  - certification" in (SCHEMA / "module.yaml").read_text(encoding="utf-8")


def test_one_projector_handles_the_made_event_and_only_it() -> None:
    mine = [p for p in projectors() if isinstance(p, CertificationProjector)]
    assert len(mine) == 1
    assert mine[0].handles == frozenset({names.CERTIFICATION_MADE})


def test_the_projector_refuses_any_other_event_type() -> None:
    with pytest.raises(ValueError, match="cannot apply"):
        CertificationProjector().apply(None, type("E", (), {"event_type": "X.Y"})())  # type: ignore[arg-type]


def test_no_generic_command_may_touch_a_certification() -> None:
    assert spec().generic_commands[names.CERTIFICATION] == frozenset()
    for command in GENERIC:
        with pytest.raises(UnsupportedRecordTypeError, match="schedule module's own commands"):
            require_generic_command(names.CERTIFICATION, command)
