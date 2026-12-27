"""P2-REQ1-C2: every core record type is classed, so a new one fails until someone decides.

A core record type either takes the generic commands (``GENERIC_ONLY``) or changes through its
own commands and has a row in ``tl_core.modules.CORE_OWN_COMMANDS``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import tl_core
import yaml
from tl_core.modules import (
    CORE_OWN_COMMANDS,
    GENERIC_COMMANDS,
    require_generic_command,
)
from tl_core.services.errors import UnsupportedRecordTypeError

ROOT = Path(__file__).resolve().parents[2]
GENERIC_ONLY = {"core.Record"}  # no commands of its own: the generic commands are its commands
#: The files of the core that create a record. A new one brings a record type: class it here.
CREATORS = {"constraints/handlers.py", "services/records.py"}
FOUR = {"UpdateRecord", "VoidRecord", "SetPsetValues", "TransitionWorkflow"}


def core_record_types() -> set[str]:
    found: set[str] = set()
    for path in sorted((ROOT / "schema" / "fixtures" / "workflows").glob("core-*.yaml")):
        found.add(str(yaml.safe_load(path.read_text())["record_type"]))
    return found


def test_every_core_record_type_is_classed() -> None:
    assert core_record_types() == GENERIC_ONLY | set(CORE_OWN_COMMANDS)
    assert not GENERIC_ONLY & set(CORE_OWN_COMMANDS)


def test_no_other_core_file_creates_a_record() -> None:
    source = Path(tl_core.__file__).parent
    creators = {
        path.relative_to(source).as_posix()
        for path in source.rglob("*.py")
        if 'event_type="Record.Created"' in path.read_text()
    }
    assert creators == CREATORS


@pytest.mark.parametrize("record_type", sorted(CORE_OWN_COMMANDS))
def test_a_type_with_its_own_commands_takes_no_envelope_command(record_type: str) -> None:
    allowed, _name = CORE_OWN_COMMANDS[record_type]
    assert allowed <= GENERIC_COMMANDS
    assert not allowed & FOUR
    for command in GENERIC_COMMANDS - allowed:
        with pytest.raises(UnsupportedRecordTypeError):
            require_generic_command(record_type, command)


def test_a_generic_only_type_takes_every_generic_command() -> None:
    for command in GENERIC_COMMANDS:
        require_generic_command("core.Record", command)
