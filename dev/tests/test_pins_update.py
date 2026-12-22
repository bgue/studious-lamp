"""dev/tools/pins_update.py and hidden_sql_headroom.py (P2-PROCESS-V3-S1): parts, guards, refusals.

Nothing here regenerates a file of the repository: the delta, the durations rows and the count
rewrite are fed text.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dev.tools import hidden_sql_headroom as hr
from dev.tools import pins_update as pu

REPO = Path(__file__).resolve().parents[2]


# --- the delta ------------------------------------------------------------------------------------

WORDS_OLD = "version: 1\nwords:\n  a.view: read\n  a.edit: user\n  a.gone: user\n"
WORDS_NEW = (
    "version: 1\nwords:\n  a.view: read\n  a.edit: controller\n"
    "  b.view: read\n  b.sign: controller\n"
)


def test_words_are_read_from_the_words_table_and_an_empty_text_is_no_words() -> None:
    assert pu.words_of(WORDS_OLD) == {"a.view": "read", "a.edit": "user", "a.gone": "user"}
    assert pu.words_of(None) == {} and pu.words_of("") == {}


def test_commands_and_events_are_read_from_the_committed_documents() -> None:
    doc = json.dumps({"paths": {"/commands/A": {}, "/commands/B": {}, "/records": {}}})
    assert pu.commands_of_openapi(doc) == {"A", "B"}
    assert pu.commands_of_openapi(None) == set()
    index = json.dumps(
        {"events": [{"event_type": "X.Made", "version": 1}, {"event_type": "X.Made", "version": 2}]}
    )
    assert pu.events_of_index(index) == {"X.Made v1", "X.Made v2"}


def _delta(**over: object) -> list[str]:
    args: dict[str, object] = {
        "base_label": "base",
        "base_commands": {"Old", "Gone"},
        "live_commands": [
            {"name": "Old", "module": "m", "word": "m.view", "delegation": "eligible"},
            {"name": "New", "module": "n", "word": "n.sign", "delegation": "excluded:reserved"},
        ],
        "base_words": pu.words_of(WORDS_OLD),
        "live_words": pu.words_of(WORDS_NEW),
        "base_events": {"A.Done v1"},
        "live_events": {"A.Done v1", "B.Made v1"},
        "base_modules": {"m"},
        "live_modules": {"m", "n"},
    }
    args.update(over)
    return pu.permission_delta(**args)  # type: ignore[arg-type]


def test_the_delta_lists_added_and_removed_commands_with_their_delegation_class() -> None:
    lines = _delta()
    assert lines[0] == "PERMISSION DELTA (against base)"
    assert "commands: +1 -1 ~0" in lines
    assert "  + New  module=n  word=n.sign  delegation=excluded:reserved" in lines
    assert any(ln.startswith("  - Gone  (base class from the data files:") for ln in lines)


def test_the_delta_lists_words_added_removed_and_changed() -> None:
    lines = _delta()
    assert "access words: +2 -1 changed 1" in lines
    assert "  + b.sign = controller" in lines and "  + b.view = read" in lines
    assert "  - a.gone = user" in lines
    assert "  ~ a.edit: user -> controller" in lines  # a word that moved up is a permission change


def test_the_delta_lists_events_and_modules() -> None:
    lines = _delta()
    assert "events: +1 -0" in lines and "  + B.Made v1" in lines
    assert "modules: +1 -0" in lines and "  + n" in lines


SNAP = {
    "Old": {"module": "m", "word": "m.view", "delegation": "eligible"},
    "Gone": {"module": "g", "word": "g.sign", "delegation": "excluded:reserved"},
}


def test_an_unchanged_registry_prints_zero_lines_and_no_note_with_a_snapshot() -> None:
    same = _delta(
        base_commands={"Old", "New"},
        base_words=pu.words_of(WORDS_NEW),
        base_events={"A.Done v1", "B.Made v1"},
        base_modules={"m", "n"},
        base_perm={
            "Old": {"module": "m", "word": "m.view", "delegation": "eligible"},
            "New": {"module": "n", "word": "n.sign", "delegation": "excluded:reserved"},
        },
        base_proposable={},
        live_proposable={},
    )
    assert same[1:] == [
        "commands: +0 -0 ~0",
        "access words: +0 -0 changed 0",
        "exclusions: +0 -0 ~0",
        "delegation marks: +0 -0 ~0",
        "proposable rows: +0 -0 ~0",
        "events: +0 -0",
        "modules: +0 -0",
    ]


def test_without_a_snapshot_at_the_base_the_delta_says_what_it_cannot_show() -> None:
    lines = _delta()
    assert any(ln.startswith("  note: no permissions snapshot") for ln in lines)
    assert not any(ln.startswith("proposable rows") for ln in lines)


def test_a_changed_word_of_an_existing_command_prints() -> None:
    live = [{"name": "Old", "module": "m", "word": "m.sign", "delegation": "eligible"}]
    lines = _delta(live_commands=live, base_commands={"Old"}, base_perm=SNAP)
    assert "commands: +0 -0 ~1" in lines
    assert "  ~ Old: word m.view -> m.sign" in lines


def test_a_changed_delegation_class_of_an_existing_command_prints() -> None:
    live = [{"name": "Old", "module": "m", "word": "m.view", "delegation": "excluded:reserved"}]
    lines = _delta(live_commands=live, base_commands={"Old"}, base_perm=SNAP)
    assert "  ~ Old: class eligible -> excluded:reserved" in lines


def test_a_removed_command_prints_its_base_word_and_class() -> None:
    lines = _delta(base_perm=SNAP)
    assert "  - Gone  (base: word=g.sign  delegation=excluded:reserved)" in lines


def test_a_removed_command_without_a_snapshot_prints_its_class_from_the_data_files() -> None:
    lines = _delta(base_marks={"Gone": "excluded:reserved"}, base_exclusions={})
    assert (
        "  - Gone  (base class from the data files: excluded:reserved; word not recorded)" in lines
    )
    lines = _delta(base_marks={}, base_exclusions={"Gone": "act"})
    assert any("excluded (proposable_exclusions)" in ln for ln in lines if "- Gone" in ln)


def test_exclusion_rows_added_removed_and_reworded_print_with_their_reason() -> None:
    lines = _delta(
        base_exclusions={"A": "old reason", "B": "kept", "C": "gone"},
        live_exclusions={"A": "new reason", "B": "kept", "D": "fresh"},
    )
    assert "exclusions: +1 -1 ~1" in lines
    assert "  exclusion + D (fresh)" in lines
    assert "  exclusion - C (gone)" in lines
    assert "  exclusion ~ A: old reason -> new reason" in lines


def test_delegation_marks_added_removed_and_moved_print() -> None:
    lines = _delta(
        base_marks={"A": "eligible", "B": "excluded:reserved", "C": "eligible"},
        live_marks={"A": "excluded:reserved", "B": "excluded:reserved", "D": "eligible"},
    )
    assert "delegation marks: +1 -1 ~1" in lines
    assert "  mark ~ A: eligible -> excluded:reserved" in lines
    assert "  mark + D (eligible)" in lines and "  mark - C (eligible)" in lines


def test_proposable_rows_added_removed_and_re_worded_print() -> None:
    lines = _delta(
        base_perm=SNAP,
        base_proposable={"P": "user", "Q": "user", "R": "controller"},
        live_proposable={"P": "user", "Q": "controller", "S": "user"},
    )
    assert "proposable rows: +1 -1 ~1" in lines
    assert "  proposable + S (user)" in lines and "  proposable - R (controller)" in lines
    assert "  proposable ~ Q: user -> controller" in lines


def test_marks_and_exclusions_are_read_from_their_toml_files() -> None:
    marks = '[eligible]\nA = "x"\n\n[excluded]\nB = "reserved"\n'
    assert pu.mark_classes(marks) == {"A": "eligible", "B": "excluded:reserved"}
    assert pu.mark_classes(None) == {}
    assert pu.toml_table('[commands]\nZ = "why"\n', "commands") == {"Z": "why"}


def test_the_delegation_class_prefers_the_rows_own_mark() -> None:
    marks = {"eligible": {"E": "x"}, "excluded": {"X": "reserved"}}
    assert (
        pu.delegation_class("Z", {"delegation": "excluded:reserved"}, marks, [], [])
        == "excluded:reserved"
    )
    assert pu.delegation_class("E", {}, marks, [], []) == "eligible"
    assert pu.delegation_class("X", {}, marks, [], []) == "excluded:reserved"
    assert pu.delegation_class("P", {}, marks, [], ["P"]) == "eligible (proposable row)"
    assert pu.delegation_class("Q", {}, marks, ["Q"], []) == "excluded (proposable_exclusions)"
    assert pu.delegation_class("U", {}, marks, [], []).startswith("unmarked")


# --- the duration rows ----------------------------------------------------------------------------

BASELINE = "# part seconds\nmod-a 10.00\nmod-c 30.00\nmod-e 50.00\ntests-x 7.50\n"


def test_a_measured_part_is_added_in_name_order_with_its_seconds() -> None:
    text, notes = pu.add_duration_rows(BASELINE, ["mod-a", "mod-b"], {"mod-b": 12.345})
    assert text.splitlines()[1:4] == ["mod-a 10.00", "mod-b 12.35", "mod-c 30.00"]
    assert notes == ["+ mod-b 12.35  (measured)"]


def test_an_unmeasured_part_gets_a_marked_placeholder_the_median_of_its_kind() -> None:
    text, notes = pu.add_duration_rows(BASELINE, ["mod-d"], {})
    row = next(ln for ln in text.splitlines() if ln.startswith("mod-d"))
    assert row.startswith("mod-d 30.00  # PLACEHOLDER pins-update: median of the mod-* rows")
    assert text.splitlines().index(row) == text.splitlines().index("mod-e 50.00") - 1
    assert notes and "PLACEHOLDER" in notes[0]
    other, _ = pu.add_duration_rows(
        BASELINE, ["tests-y"], {}
    )  # not a module part: the median of all rows
    assert "median of all rows" in other


def test_an_existing_row_is_never_changed_and_a_full_baseline_is_unchanged() -> None:
    text, notes = pu.add_duration_rows(BASELINE, ["mod-a", "mod-c"], {"mod-a": 999.0})
    assert text == BASELINE and notes == []


def test_a_part_whose_chunk_family_has_a_row_needs_none() -> None:
    # tl-api was 4 chunks and is 8: ci-shards shares the baseline seconds, so no row is added
    text, notes = pu.add_duration_rows(
        "tl-api-1 10\ntl-api-2 10\ntl-cli 40\n", ["tl-api-5", "tl-cli-3"], {}
    )
    assert notes == [] and text == "tl-api-1 10\ntl-api-2 10\ntl-cli 40\n"
    assert pu.family("tests-confidentiality-3") == "tests-confidentiality"
    assert pu.family("tests-confidentiality-paths") == "tests-confidentiality-paths"


def test_measured_seconds_read_the_green_parts_of_a_gate_summary() -> None:
    summary = (
        "part mod-x: exit 0, 56 passed in 40.65s\n"
        "part mod-y: exit 1, 3 failed in 1.00s\n"
        "part mod-z: exit 0, 184 passed in 167.06s (0:02:47)\n"
        "part mod-x: exit 0, 56 passed in 41.00s\n"
        "part mod-w: skip (ok)\n"
    )
    assert pu.measured_seconds(summary) == {"mod-x": 41.0, "mod-z": 167.06}


@pytest.mark.skipif(not (REPO / "dev" / "ci-shards.sh").is_file(), reason="no shard script")
def test_a_placeholder_row_is_read_by_the_shard_plan_as_seconds(tmp_path: Path) -> None:
    parts = subprocess.run(
        ["bash", "dev/gate.sh", "--list-parts"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    text, _ = pu.add_duration_rows(
        "# fixture\n" + "".join(f"{p} 30\n" for p in parts[1:]), parts, {}
    )
    assert f"{parts[0]} 30.00  # PLACEHOLDER" in text
    f = tmp_path / "d.txt"
    f.write_text(text, encoding="utf-8")
    env = {**os.environ, "TL_CI_DURATIONS": str(f)}
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh"], cwd=REPO, check=True, capture_output=True, text=True, env=env
    )
    shards = json.loads(out.stdout)
    assert all("seconds" in s for s in shards)  # every part named: the plan is weighed by seconds
    assert sorted(p for s in shards for p in s["parts"].split()) == sorted(parts)
    rows = [ln.split() for ln in text.splitlines() if ln.strip() and ln[0] != "#"]
    assert {r[0]: float(r[1]) for r in rows}[
        parts[0]
    ] == 30.0  # the row the shard test reads is a number


# --- the agent-command count ----------------------------------------------------------------------

COUNT_SOURCE = """\
FEED_COMMANDS = {"PostA", "PostB"}


def test_other() -> None:
    assert 1 == 1


def test_an_agent_token_cannot_run_any_record_changing_command(harness: object) -> None:
    seen: set[str] = set()
    assert (
        len(seen)
        == len(COMMANDS) - len(FEED_COMMANDS)
        == 118
        + 19
        + 1
    )  # forms (15)
"""


def test_the_pinned_sum_and_the_feed_size_are_read_from_the_test() -> None:
    pinned, feed, _ = pu.read_count(COUNT_SOURCE)
    assert (pinned, feed) == (138, 2)


def test_the_real_test_holds_a_sum_the_tool_can_edit() -> None:
    source = (pu.REPO / pu.PROPOSALS_TEST).read_text(encoding="utf-8")
    pinned, feed, _ = pu.read_count(source)  # raises on a term that is not a number
    assert pinned > 0 and feed > 0


def test_a_missing_commands_term_is_appended_with_a_comment_above_the_assert() -> None:
    new, diff = pu.rewrite_count(COUNT_SOURCE, 149, "(commands of route)")
    assert diff == 11
    ast.parse(new)
    assert pu.read_count(new)[0] == 149
    assert "    # pins-update: + 11 (commands of route)\n    assert (\n" in new
    assert "        + 1 + 11\n" in new  # the term follows the last one; ruff format lays it out


def test_a_removed_command_takes_a_term_off_and_a_met_count_changes_nothing() -> None:
    new, diff = pu.rewrite_count(COUNT_SOURCE, 130, "(commands removed)")
    assert diff == -8 and pu.read_count(new)[0] == 130
    same, none = pu.rewrite_count(COUNT_SOURCE, 138, "x")
    assert none == 0 and same == COUNT_SOURCE


def test_a_sum_in_another_shape_is_refused_with_a_reason() -> None:
    odd = COUNT_SOURCE.replace("+ 19", "+ len(X)")
    with pytest.raises(pu.CountError, match="integers"):
        pu.read_count(odd)
    with pytest.raises(pu.CountError, match="FEED_COMMANDS"):
        pu.read_count(COUNT_SOURCE.replace("FEED_COMMANDS = ", "OTHER = "))


# --- guards and refusals --------------------------------------------------------------------------


def _run_tool(**env: str) -> subprocess.CompletedProcess[str]:
    base = {k: v for k, v in os.environ.items() if k not in ("CI", "TL_GATE_LOCKED")}
    return subprocess.run(
        [sys.executable, str(REPO / "dev" / "tools" / "pins_update.py"), "--delta-only"],
        cwd=REPO, text=True, capture_output=True, check=False, env={**base, **env},
    )  # fmt: skip


def test_pins_update_refuses_under_ci_and_inside_a_gate() -> None:
    for var in ("CI", "TL_GATE_LOCKED"):
        done = _run_tool(**{var: "1"})
        assert done.returncode == 2, var
        assert "refusing to run" in done.stderr and "read" in done.stderr


def test_no_gate_script_or_recipe_calls_pins_update() -> None:
    callers = [
        "dev/gate.sh",
        "dev/gate-changed.sh",
        "dev/ci-shards.sh",
        "dev/pins.sh",
        "dev/merge-train.sh",
        ".github/workflows/ci.yml",
    ]
    for rel in callers:
        text = (REPO / rel).read_text(encoding="utf-8")
        assert "pins-update" not in text.replace("`just pins-update`", ""), rel
        assert "pins_update" not in text, rel
    # in the justfile only the `pins-update` recipe itself runs the tool
    text = (REPO / "justfile").read_text(encoding="utf-8")
    assert text.count("pins_update.py") == 1 and "just pins-update" not in text


def test_the_justfile_help_names_pins_in_the_piece_gate_line() -> None:
    text = (REPO / "justfile").read_text(encoding="utf-8")
    assert "# Piece gate, 2 of 3 (`just check`, this, `just pins`)" in text
    assert "\npins *args:\n    bash dev/pins.sh {{args}}\n" in text
    assert "\npins-update *args:\n    uv run python dev/tools/pins_update.py {{args}}\n" in text


def test_the_refusals_say_what_is_not_derived_and_why() -> None:
    live = {"commands": [{"name": "A", "decided": True}, {"name": "B", "decided": False}]}
    steps = {s.name: s for s in pu.step_refusals(live, ["A", "B"])}
    cap = steps["hidden-sql cap"]
    assert (
        cap.lines[0].startswith("REFUSED to touch STATEMENT_CAP")
        and "confidentiality" in cap.lines[0] + cap.lines[1]
    )
    ex = steps["exclusions"]
    assert (
        ex.status == "refused"
        and ex.needs_hand
        and "B" in ex.lines[-2]
        and "A," not in ex.lines[-2]
    )
    assert "a person must decide" in ex.lines[-1] and "exit 1 until the row exists" in ex.lines[-1]
    clear = {s.name: s for s in pu.step_refusals(live, ["A"])}
    assert clear["exclusions"].status == "note" and not clear["exclusions"].needs_hand


def test_the_scenario_step_names_new_event_types_with_no_literal() -> None:
    step = pu.step_scenario(["Zed.Unlisted v1", "Document.Defined v1"])
    assert step.name == "webhook scenario" and step.status == "refused" and step.needs_hand
    text = "\n".join(step.lines)
    assert "REFUSED to write MODULE_STREAMS" in text
    assert "Zed.Unlisted" in text and "Document.Defined" not in text  # that one has a literal
    clear = pu.step_scenario(["Document.Defined v1"])
    assert clear.status == "note" and not clear.needs_hand
    assert "no new event type lacks" in "\n".join(clear.lines)


# --- the headroom ---------------------------------------------------------------------------------


def test_headroom_is_the_cap_minus_the_largest_statement_and_warns_under_2500() -> None:
    lines = hr.report(20_000, {("", 0): 18_000, ("u", 1): 19_653})
    assert lines == [
        "hidden-sql headroom: 347 bytes (cap 20000, largest statement 19653)",
        "WARN headroom 347 < 2500",
    ]
    assert hr.report(20_000, {("", 0): 17_500}) == [
        "hidden-sql headroom: 2500 bytes (cap 20000, largest statement 17500)"
    ]
    assert hr.report(20_000, {("", 0): 17_501})[1] == "WARN headroom 2499 < 2500"
    assert hr.report(20_000, {("", 0): 20_100})[1] == "WARN headroom -100 < 2500"


def test_the_cap_is_read_from_the_size_test_not_copied() -> None:
    cap = hr.cap_of_test()
    assert cap > 0 and f"STATEMENT_CAP = {cap:_}" in (REPO / hr.TEST).read_text(encoding="utf-8")
    assert str(cap) not in (REPO / "dev" / "tools" / "hidden_sql_headroom.py").read_text(
        encoding="utf-8"
    )


def test_the_permissions_snapshot_is_current() -> None:
    """A new command, word or class moves the committed snapshot: run `just pins-update`."""
    done = subprocess.run(
        [sys.executable, str(REPO / "dev" / "tools" / "pins_update.py"), "--live-json"],
        cwd=REPO,
        text=True,
        capture_output=True,
        check=True,
    )
    live = json.loads(done.stdout.splitlines()[-1])
    assert (REPO / pu.SNAPSHOT).read_text(encoding="utf-8") == pu.snapshot_text(live)
