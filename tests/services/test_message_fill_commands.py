"""The closed list of what a text may finish for a form (P2-SITEFORMS-S5; ADR-0080 d9; design 5.6).

Core names the five commands and imports no module; this test, which may, reads the modules' own
command table and the word table: every name is a command some module declares, needs only a
``user`` word (never a controller's), and none is on the controller exclusion list of the proposal
gate. The closed list itself is also pinned by value in ``test_channels_act.py``.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from tl_core.auth.access_words import table_word
from tl_core.channels.act import MESSAGE_FILL_COMMANDS
from tl_core.modules import module_commands

EXCLUSIONS = Path(__file__).resolve().parents[1] / "tools" / "proposable_exclusions.toml"
CONTROLLER_ACTS = ("ApprovePermit", "IssuePermit", "ClosePermit", "ResumePermit", "RejectPermit")
#: A reason that starts with ``act:`` is a decision of a controller (tier B or C): the person who
#: asks never makes it, and nothing may finish it by text.
CONTROLLER_REASON = "act:"


@pytest.fixture(scope="module")
def commands() -> dict[str, str]:
    """Command name to the access word its module declares."""
    return {row.name: row.access for row in module_commands()}


def test_every_name_is_a_module_command_with_a_user_level_word(commands: dict[str, str]) -> None:
    for name in MESSAGE_FILL_COMMANDS:
        assert name in commands, name
        assert table_word(commands[name]) == "user", (name, commands[name])


def test_the_check_tells_a_controller_act_from_a_user_act(commands: dict[str, str]) -> None:
    """Without this the test above would pass on a table where every word is ``user``."""
    for name in CONTROLLER_ACTS:
        assert table_word(commands[name]) == "controller", name
        assert name not in MESSAGE_FILL_COMMANDS


def test_none_is_a_controller_act_on_the_exclusion_list(commands: dict[str, str]) -> None:
    listed = tomllib.loads(EXCLUSIONS.read_text(encoding="utf-8"))["commands"]
    assert all(str(listed[n]).startswith(CONTROLLER_REASON) for n in CONTROLLER_ACTS if n in listed)
    for name in MESSAGE_FILL_COMMANDS:
        assert not str(listed.get(name, "")).startswith(CONTROLLER_REASON), name


def test_the_list_has_no_duplicate_and_names_no_suspend_or_sign_off() -> None:
    assert len(set(MESSAGE_FILL_COMMANDS)) == len(MESSAGE_FILL_COMMANDS) == 5
    for name in MESSAGE_FILL_COMMANDS:
        assert not name.startswith(("Approve", "Issue", "Close", "Resume", "Reject", "Suspend"))
