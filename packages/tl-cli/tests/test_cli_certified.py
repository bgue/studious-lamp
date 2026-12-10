"""`tl certified` (P2-SCH2-T06): the reads of certified schedules and the certify act."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_mod_schedule import certified, certified_csv
from xercli_support import Cast, P, published_pair, tl, xer_env, xer_file

AUTO_SIGN_IN = False  # this module signs people in itself (Cast)
CERT = ("certified",)
MAIN = "MAIN"  # the schedule code: a positional argument of show, activities and relationships
SCHED = ("--schedule", MAIN)  # the same code as an option (ls and certify)


@pytest.fixture
def cast(new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Cast:
    return Cast(xer_env(new_db, monkeypatch, tmp_path), tmp_path)


def run(who: dict[str, str], *args: str, ok: bool | None = None) -> list[str]:
    """The output lines of one `tl certified` command."""
    return tl(who, *CERT, *args, ok=ok).stdout.splitlines()


def refused(who: dict[str, str], *args: str) -> str:
    return tl(who, *CERT, *args, ok=False).output


def certify(cast: Cast, number: int, kind: str, *extra: str) -> str:
    """The controller certifies snapshot ``number``; the printed line, stripped."""
    result = tl(
        cast.dora, *CERT, "certify", str(number), *P, *SCHED, "--kind", kind, *extra, ok=True
    )
    return result.stdout.strip()


def page_rows(cast: Cast, number: int, *, limit: int = 1000, offset: int = 0) -> list[dict]:
    """The activity rows of certification ``number``, read the way the API reads them."""
    with open_uow(cast.target, readonly=True) as uow:
        table = certified.certified_activities(
            uow.conn(), "project:P123", MAIN, number, limit=limit, offset=offset
        )
    return [r.model_dump() for r in table.rows]


def all_rows(cast: Cast, number: int) -> list[dict]:
    return page_rows(cast, number, limit=certified.MAX_ROWS)


def listing_keys(
    cast: Cast,
    *,
    status: Literal["current", "past", "all"] = "current",
    as_of: str | None = None,
) -> list[str]:
    with open_uow(cast.target, readonly=True) as uow:
        page = certified.certified_list(uow.conn(), "project:P123", status=status, as_of=as_of)
    return [r.key for r in page.rows]


def no_database_url(*outputs: str) -> None:
    for text in outputs:
        assert "postgresql://" not in text
        assert "sqlite:" not in text


# --- certify ------------------------------------------------------------------------------------


def test_the_controller_certifies_and_a_plain_user_is_refused_as_publish_refuses(
    cast: Cast, tmp_path: Path
) -> None:
    published_pair(cast, tmp_path)
    assert certify(cast, 2, "baseline") == "certified MAIN#C1 baseline"
    plain = refused(cast.ursula, "certify", "2", *P, *SCHED, "--kind", "update")
    publish = tl(cast.ursula, "xer", "publish", "2", *P, *SCHED, ok=False).output
    assert "forbidden" in plain
    # the module's gate names the command class, so only the class name may differ
    assert plain.replace("CertifyScheduleSnapshot", "COMMAND") == publish.replace(
        "PublishScheduleSnapshot", "COMMAND"
    )


def test_a_valid_snapshot_an_unknown_kind_and_a_repeat_are_refused(
    cast: Cast, tmp_path: Path
) -> None:
    tl(cast.dora, "xer", "define", MAIN, *P, "--name", "Main schedule", ok=True)
    tl(cast.ursula, "xer", "upload", str(xer_file(tmp_path, 0)), *P, *SCHED, ok=True)
    tl(cast.boss, "xer", "worker", "--once", ok=True)
    assert "snapshot MAIN#1 is Valid; publish it first" in refused(
        cast.dora, "certify", "1", *P, *SCHED, "--kind", "baseline"
    )
    tl(cast.dora, "xer", "publish", "1", *P, *SCHED, ok=True)
    assert "kind must be one of: baseline, update, recovery" in refused(
        cast.dora, "certify", "1", *P, *SCHED, "--kind", "nonsense"
    )
    assert certify(cast, 1, "baseline") == "certified MAIN#C1 baseline"
    assert "snapshot MAIN#1 is already the current baseline certification" in refused(
        cast.dora, "certify", "1", *P, *SCHED, "--kind", "baseline"
    )


# --- ls -----------------------------------------------------------------------------------------


def test_ls_says_none_when_nothing_is_certified(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    assert run(cast.ursula, "ls", *P) == ["none"]
    assert run(cast.ursula, "ls", *P, *SCHED, "--kind", "recovery") == ["none"]


def test_ls_current_past_all_and_as_of_match_the_module(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 1, "baseline", "--note", "first baseline")
    certify(cast, 2, "update")
    certify(cast, 2, "baseline", "--note", "second baseline, with a much longer note")
    current = run(cast.ursula, "ls", *P, ok=True)
    assert [x.split()[0] for x in current] == listing_keys(cast, status="current")
    assert [x.split()[0] for x in current] == ["MAIN#C3", "MAIN#C2"]
    assert current[0].startswith("MAIN#C3  baseline  current  snapshot 2  data 2026-10-12")
    past = run(cast.ursula, "ls", *P, "--status", "past", ok=True)
    assert [x.split()[0] for x in past] == listing_keys(cast, status="past") == ["MAIN#C1"]
    everything = run(cast.ursula, "ls", *P, "--status", "all", ok=True)
    assert [x.split()[0] for x in everything] == listing_keys(cast, status="all")
    assert len(everything) == 3
    today = datetime.now(UTC).date().isoformat()
    dated = run(cast.ursula, "ls", *P, "--as-of", today, ok=True)
    assert [x.split()[0] for x in dated] == listing_keys(cast, as_of=today)
    assert run(cast.ursula, "ls", *P, "--as-of", "1900-01-01", ok=True) == ["none"]
    assert "no such certified schedule" in refused(cast.ursula, "ls", *P, "--schedule", "NOPE")


def _certify_three(cast: Cast, tmp_path: Path) -> None:
    """Three certifications of MAIN, so ``--status all`` lists three."""
    published_pair(cast, tmp_path)
    certify(cast, 1, "baseline")
    certify(cast, 2, "update")
    certify(cast, 2, "baseline")


def test_ls_pages_and_ends_a_partial_page_with_the_footer(cast: Cast, tmp_path: Path) -> None:
    _certify_three(cast, tmp_path)
    first = run(cast.ursula, "ls", *P, "--status", "all", "--limit", "1", ok=True)
    assert len(first) == 2  # one certification and the footer
    assert first[-1] == "rows 1-1 of 3, next --offset 1"
    last = run(cast.ursula, "ls", *P, "--status", "all", "--limit", "1", "--offset", "2", ok=True)
    assert last[-1] == "rows 3-3 of 3"
    assert len(last) == 2
    walked: list[str] = []
    offset = 0
    while True:
        lines = run(
            cast.ursula,
            "ls",
            *P,
            "--status",
            "all",
            "--limit",
            "1",
            "--offset",
            str(offset),
            ok=True,
        )
        walked += [x.split()[0] for x in lines if not x.startswith("rows ")]
        if "next --offset" not in lines[-1]:
            break
        offset = int(lines[-1].rsplit(" ", 1)[1])
    assert walked == listing_keys(cast, status="all")
    assert len(walked) == len(set(walked)) == 3


def test_ls_past_the_end_says_rows_zero_and_the_whole_list_has_no_footer(
    cast: Cast, tmp_path: Path
) -> None:
    _certify_three(cast, tmp_path)
    past_end = run(cast.ursula, "ls", *P, "--status", "all", "--offset", "9", ok=True)
    assert past_end == ["rows 0 of 3"]
    whole = run(cast.ursula, "ls", *P, "--status", "all", ok=True)
    assert len(whole) == 3
    assert not any(line.startswith("rows ") for line in whole)


def test_ls_with_nothing_certified_says_none_also_with_an_offset(
    cast: Cast, tmp_path: Path
) -> None:
    published_pair(cast, tmp_path)
    assert run(cast.ursula, "ls", *P, "--offset", "1", ok=True) == ["none"]


def test_ls_refuses_a_limit_outside_the_range_as_a_usage_error(cast: Cast, tmp_path: Path) -> None:
    _certify_three(cast, tmp_path)
    for limit in ("5001", "0"):
        result = tl(cast.ursula, *CERT, "ls", *P, "--limit", limit, ok=False)
        assert result.exit_code == 2


# --- show ---------------------------------------------------------------------------------------


def test_show_prints_the_facts_and_refuses_an_unknown_number(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    facts = dict(line.split(": ", 1) for line in run(cast.ursula, "show", *P, MAIN, "1", ok=True))
    assert facts["key"] == "MAIN#C1"
    assert facts["kind"] == "baseline"
    assert facts["snapshot_number"] == "2"
    assert facts["activities_path"] == "/projects/P123/certified-schedules/MAIN/1/activities"
    assert facts["relationships_path"] == "/projects/P123/certified-schedules/MAIN/1/relationships"
    assert len(facts["source_sha256"]) == 64
    assert len(facts["typed_sha256"]) == 64
    result = tl(cast.ursula, *CERT, "show", *P, MAIN, "9", ok=False)
    assert result.exit_code != 0
    assert "error: no such certified schedule" in result.output


# --- activities and relationships ---------------------------------------------------------------


def test_activities_table_json_and_csv_agree_with_the_module(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    table = run(cast.ursula, "activities", *P, MAIN, "1", "--limit", "2", ok=True)
    assert len(table) == 3  # two rows and the footer
    as_json = tl(
        cast.ursula,
        *CERT,
        "activities",
        *P,
        MAIN,
        "1",
        "--format",
        "json",
        "--limit",
        "2",
        ok=True,
    ).stdout
    assert [r["activity_id"] for r in json.loads(as_json)] == [
        r["activity_id"] for r in page_rows(cast, 1, limit=2)
    ]
    as_csv = tl(
        cast.ursula,
        *CERT,
        "activities",
        *P,
        MAIN,
        "1",
        "--format",
        "csv",
        "--limit",
        "2",
        ok=True,
    ).stdout
    expected = certified_csv.csv_text(
        certified_csv.ACTIVITY_COLUMNS,
        page_rows(cast, 1, limit=2),
        certified_csv.ACTIVITY_TEXT_COLUMNS,
    )
    # CliRunner hands back text with "\n" line ends; the bytes of --out are checked exactly below
    assert as_csv.replace("\r\n", "\n") == expected.replace("\r\n", "\n")


def test_all_is_one_stream_with_one_header_row(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    text = tl(
        cast.ursula,
        *CERT,
        "activities",
        *P,
        MAIN,
        "1",
        "--format",
        "csv",
        "--all",
        "--limit",
        "2",
        ok=True,
    ).stdout
    assert text.count("activity_id,") == 1
    expected = certified_csv.csv_text(
        certified_csv.ACTIVITY_COLUMNS,
        all_rows(cast, 1),
        certified_csv.ACTIVITY_TEXT_COLUMNS,
    )
    assert text.replace("\r\n", "\n") == expected.replace("\r\n", "\n")


def test_out_refuses_to_overwrite_without_force(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    target = tmp_path / "activities.csv"
    args = (*CERT, "activities", *P, MAIN, "1", "--format", "csv", "--out", str(target))
    tl(cast.ursula, *args, ok=True)
    expected = certified_csv.csv_text(
        certified_csv.ACTIVITY_COLUMNS,
        page_rows(cast, 1),
        certified_csv.ACTIVITY_TEXT_COLUMNS,
    )
    assert target.read_bytes().decode("utf-8") == expected  # byte-exact, \r\n line ends
    again = tl(cast.ursula, *args, ok=False)
    assert "give --force to replace it" in again.output
    tl(cast.ursula, *args, "--force", ok=True)


def test_a_limit_above_the_maximum_is_a_usage_error(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    result = tl(cast.ursula, *CERT, "activities", *P, MAIN, "1", "--limit", "5001", ok=False)
    assert result.exit_code == 2


def test_a_partial_page_ends_with_the_footer_line(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    table = run(cast.ursula, "activities", *P, MAIN, "1", "--limit", "2", ok=True)
    assert table[-1] == "rows 1-2 of 21, next --offset 2"
    whole = run(cast.ursula, "activities", *P, MAIN, "1", "--limit", "100", ok=True)
    assert not whole[-1].startswith("rows ")
    with open_uow(cast.target, readonly=True) as uow:
        rel_total = certified.certified_relationships(
            uow.conn(), "project:P123", MAIN, 1, limit=1
        ).total
    rels = run(cast.ursula, "relationships", *P, MAIN, "1", "--limit", "1", ok=True)
    assert rels[-1] == f"rows 1-1 of {rel_total}, next --offset 1"


def test_help_lists_certified_and_no_output_names_a_database(cast: Cast, tmp_path: Path) -> None:
    published_pair(cast, tmp_path)
    certify(cast, 2, "baseline")
    assert "certified" in tl(cast.ursula, "--help", ok=True).output
    # the top-level help documents the TL_DB URL form, so only command output is checked
    outputs = [
        tl(cast.ursula, *CERT, "ls", *P, ok=True).output,
        tl(cast.ursula, *CERT, "show", *P, MAIN, "1", ok=True).output,
        tl(cast.ursula, *CERT, "activities", *P, MAIN, "1", "--limit", "2", ok=True).output,
    ]
    no_database_url(*outputs)
