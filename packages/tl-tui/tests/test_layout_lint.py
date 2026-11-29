"""Layout lint (P2-TOOLS-T6): unit tests per rule, and the sweep over every page builder.

The sweep calls each page builder (every ``*_page`` in ``tl_tui/*_text.py`` and the ones listed
in fixtures/lint.py ``OUTSIDE``) with fake arguments: full, minimal, empty and hidden rows, in plain
and technical display. A finding must be listed in ``lint_known.txt`` (tab-separated: builder,
rule, where as ``section/label``, reason, owner; the owner is a P2-UX1 unit or ``none``). A second
finding of a listed rule in another section or label is new. A listed entry that no longer occurs
fails too, so the file only shrinks.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from tl_tui import layout
from tl_tui.layout import (
    LINT_RULES,
    Cell,
    Finding,
    Note,
    Page,
    Prop,
    Section,
    TableRow,
    lint,
)

_TESTS = Path(__file__).parent
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))
_spec = importlib.util.spec_from_file_location("lint_fixtures", _TESTS / "fixtures" / "lint.py")
assert _spec and _spec.loader
fx = importlib.util.module_from_spec(_spec)
sys.modules["lint_fixtures"] = fx
_spec.loader.exec_module(fx)

KNOWN_FILE = _TESTS / "lint_known.txt"
OWNERS = {"U1", "U3a", "U3b", "U6", "none"}


def good(**over: object) -> Page:
    base = Page(
        identity="P123-RFI-0328 · Conflict at AZ203",
        state="Awaiting response · since 2026-10-13",
        sections=(
            Section("Facts", (Prop("Discipline", "Structural"), Prop("Needed by", "2026-10-22"))),
            Section("People", (Prop("Raised by", "Maria Reyes"), Prop("To", "Meridian"))),
        ),
    )
    return Page(**{**base.__dict__, **over})  # type: ignore[arg-type]


def rules(page: Page, mode: str = "plain") -> list[str]:
    return [f.rule for f in lint(page, mode=mode)]


def one(*items: layout.Item, heading: str = "Facts") -> Page:
    return good(sections=(Section(heading, tuple(items)),))


def test_good_page_has_no_finding() -> None:
    assert lint(good()) == []
    assert lint(good(), mode="technical") == []


def test_unknown_mode_is_refused() -> None:
    with pytest.raises(ValueError, match="mode"):
        lint(good(), mode="loud")


def test_rule_names_are_the_seven() -> None:
    assert len(LINT_RULES) == 7
    assert len(set(LINT_RULES)) == 7


# rule 1: identity line first, then the state line
def test_identity_first_good_and_bad() -> None:
    assert "identity-first" not in rules(good())
    assert rules(good(identity="")) == ["identity-first"]
    assert rules(good(state="")) == ["identity-first"]
    found = lint(good(identity="   "))
    assert found[0].section == ""


# rule 2: no None, null, bare - or blank after a label
@pytest.mark.parametrize("value", ["None", "null", "-", "", "  ", "none"])
def test_empty_value_bad(value: str) -> None:
    found = lint(one(Prop("Owner", value)))
    assert any(f.rule == "empty-value" and f.section == "Facts" for f in found)


def test_empty_value_good_dash_is_the_em_dash() -> None:
    assert "empty-value" not in rules(one(Prop("Owner", "—"), Prop("Type", "RFI")))


def test_empty_value_in_a_label_line_of_prose() -> None:
    assert "empty-value" in rules(one("Owner: None"))
    assert "empty-value" not in rules(one("Owner: Maria Reyes"))


# rule 3: the same value under two labels
def test_repeated_value_bad_and_good() -> None:
    bad = one(Prop("Domain", "Letter"), Prop("Medium", "Letter"))
    assert rules(bad) == ["repeated-value"]
    assert lint(bad)[0].line == "Medium: Letter"
    assert rules(one(Prop("Domain", "Letter"), Prop("Medium", "Email"))) == []


def test_repeated_value_ignores_dates_numbers_yes_no_and_dashes() -> None:
    page = one(
        Prop("Raised", "2026-10-13"),
        Prop("Needed by", "2026-10-13"),
        Prop("Files", "2"),
        Prop("Links", "2"),
        Prop("Open", "Yes"),
        Prop("Billable", "Yes"),
        Prop("Closed", "—"),
        Prop("Answered", "—"),
    )
    assert rules(page) == []


def test_repeated_value_across_sections() -> None:
    page = good(
        sections=(
            Section("A", (Prop("Discipline", "Structural"),)),
            Section("B", (Prop("Trade", "Structural"),)),
        )
    )
    assert rules(page) == ["repeated-value"]


# rule 4: a section that is all dashes
def test_all_empty_section_bad_good_and_note() -> None:
    bad = one(Prop("Answered by", "—"), Prop("Answered on", "—"))
    assert rules(bad) == ["all-empty-section"]
    assert lint(bad)[0].section == "Facts"
    assert rules(one(Prop("Answered by", "—"), Prop("Type", "RFI"))) == []
    assert rules(good(sections=(Section("Files", note="No files"),))) == []


# rule 5: a label over 24 characters
def test_long_label() -> None:
    assert rules(one(Prop("A" * layout.LABEL_CAP, "x1"))) == []
    found = lint(one(Prop("A" * (layout.LABEL_CAP + 1), "x1")))
    assert [f.rule for f in found] == ["long-label"]
    assert found[0].line == "A" * 25


# rule 6: a state word shown only by colour
def test_colour_only_state() -> None:
    word = TableRow(("Clock", "State"), ("Answer", Cell("overdue", layout.BAD_STYLE)))
    dot = TableRow(("Clock", "State"), ("Answer", Cell("●", layout.BAD_STYLE)))
    assert rules(one(word)) == []
    assert rules(one(dot)) == ["colour-only-state"]
    assert rules(one(Note("●", layout.WAITING_STYLE))) == ["colour-only-state"]
    assert rules(one(Note("MTR required", layout.WAITING_STYLE))) == []
    assert "colour-only-state" in rules(good(state="●"))


# rule 7: technical tokens and UTC times in plain mode only
def test_technical_token_plain_bad_technical_good() -> None:
    page = one(Prop("Package", "co.acme.engineering@3.2.0"))
    assert rules(page) == ["technical-token"]
    assert rules(page, "technical") == []
    ulid = one(Prop("Record", "01HZX3K7M2Q8N4P5R6S7T8V9WA"))
    assert "technical-token" in rules(ulid)


def test_technical_token_uses_display_find_technical() -> None:
    from tl_tui import display

    assert vars(layout)["find_technical"] is display.find_technical


def test_utc_time_needs_a_local_form() -> None:
    assert rules(one(Prop("Taken", "2026-10-11 12:15 UTC"))) == ["technical-token"]
    assert rules(one(Prop("Taken", "2026-10-11T12:15:00Z"))) == ["technical-token"]
    assert (
        rules(
            one(
                Prop("Taken", "2026-10-11 12:15 UTC"),
            ),
            "technical",
        )
        == []
    )
    assert rules(one(Prop("Taken", "2026-10-11 14:15 (12:15 UTC)"))) == []
    assert rules(one(Prop("Taken", "2026-10-11 14:15"))) == []


# --- the sweep ------------------------------------------------------------------------------


def load_known() -> dict[tuple[str, str, str], tuple[str, str]]:
    known: dict[tuple[str, str, str], tuple[str, str]] = {}
    for number, raw in enumerate(KNOWN_FILE.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.startswith("#"):
            continue
        parts = raw.split("\t")
        assert len(parts) == 5, f"lint_known.txt line {number}: builder, rule, where, reason, owner"
        builder, rule, where, reason, owner = parts
        assert rule in LINT_RULES, f"line {number}: unknown rule {rule}"
        assert owner in OWNERS, f"line {number}: owner {owner} is not one of {sorted(OWNERS)}"
        assert reason.strip(), f"line {number}: a reason is needed"
        key = (builder, rule, where)
        assert key not in known, f"line {number}: {key} listed twice"
        known[key] = (reason, owner)
    return known


def where_of(finding: Finding) -> str:
    """``section/label`` of a finding: the label for the rules that name one line, else just the
    section, so a second finding of a listed rule in another place is new."""
    label = ""
    if finding.rule in ("empty-value", "repeated-value", "long-label"):
        label = finding.line.split(":")[0]
    return f"{finding.section}/{label}"


def sweep() -> tuple[dict[tuple[str, str, str], list[str]], list[str]]:
    """(builder, rule, where) -> occurrences, and the builders whose fixtures failed."""
    seen: dict[tuple[str, str, str], list[str]] = {}
    broken: list[str] = []
    for name in [*fx.discover(), *fx.OUTSIDE]:
        if name in fx.EXCLUDED:
            continue
        try:
            calls = fx.builder_calls(name)
            results = [(label, tech, call()) for label, tech, call in calls]
        except Exception as error:  # noqa: BLE001
            broken.append(f"{name}: {type(error).__name__}: {error}")
            continue
        for label, tech, page in results:
            if label.startswith("hidden"):
                continue  # a record with nothing visible is checked for not crashing only
            for finding in lint(page, mode="technical" if tech else "plain"):
                seen.setdefault((name, finding.rule, where_of(finding)), []).append(
                    f"{label} {finding.line}"
                )
    return seen, broken


def unexpected(
    seen: dict[tuple[str, str, str], list[str]], known: Mapping[tuple[str, str, str], object]
) -> list[str]:
    """New findings and listed entries that are gone, as messages."""
    message = [
        f"new finding {key}: {where[0]}" for key, where in sorted(seen.items()) if key not in known
    ]
    message += [
        f"listed but gone (delete the line) {key}" for key in sorted(known) if key not in seen
    ]
    return message


def test_a_second_finding_of_a_listed_rule_is_new() -> None:
    known = {("b.page", "empty-value", "Facts/Owner"): ("r", "none")}
    assert unexpected({("b.page", "empty-value", "Facts/Owner"): ["x"]}, known) == []
    other_label = {("b.page", "empty-value", "Facts/Type"): ["x"]}
    assert any("new finding" in m for m in unexpected(other_label, known))
    other_section = {("b.page", "empty-value", "Dates/Owner"): ["x"]}
    assert any("new finding" in m for m in unexpected(other_section, known))
    assert any("listed but gone" in m for m in unexpected({}, known))


def test_outside_page_builders_are_swept_or_excluded() -> None:
    covered = set(fx.OUTSIDE) | set(fx.OUTSIDE_EXCLUDED)
    missing = [name for name in fx.discover_outside() if name not in covered]
    assert missing == [], f"Page builders outside *_text.py: sweep (OUTSIDE) or exclude: {missing}"
    assert set(fx.OUTSIDE_EXCLUDED) <= set(fx.discover_outside())


def test_sweep_discovers_the_builders() -> None:
    names = fx.discover()
    assert len(names) >= 30
    assert "rfi_text.rfi_page" in names
    assert set(fx.EXCLUDED) <= set(names)


def test_every_builder_has_a_working_fixture() -> None:
    _, broken = sweep()
    assert broken == [], (
        "page builders with no usable fixture (tests/fixtures/lint.py):\n" + "\n".join(broken)
    )


def test_sweep_findings_match_lint_known() -> None:
    seen, _ = sweep()
    message = unexpected(seen, load_known())
    assert not message, "\n".join(message)


def test_known_entries_name_a_real_builder() -> None:
    names = {*fx.discover(), *fx.OUTSIDE}
    assert {b for b, _, _ in load_known()} <= names


def test_same_label_twice_with_one_value_is_not_a_repeat() -> None:
    page = good(
        sections=(
            Section("A", (Prop("Discipline", "Structural"),)),
            Section("B", (Prop("Discipline", "Structural"),)),
        )
    )
    assert rules(page) == []
