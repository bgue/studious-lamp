"""`just pins-update` (P2-PROCESS-V3-S1): regenerate the pins a new module, command, event or word
moves, then print what changed in the permission surface so a person can read it.

    uv run python dev/tools/pins_update.py [--base REF] [--measured FILE] [--delta-only]

Run by a person or the orchestrator, never unattended: it refuses to start under `CI` or inside a
gate (`TL_GATE_LOCKED`), and no gate script calls it. Steps, in order:

  generate   `python -m tl_schema.generate`, `dev/tools/gen_pin_manifest.py` (generated, manifest)
  compat     `python -m tl_schema.compat --update` (refuses a change that is not additive; kept)
  openapi    `python -m tl_api.openapi` (docs/reference/openapi.json)
  durations  a row in docs/reports/P2-TOOLS/durations-baseline.txt for each gate part with none: the
             measured seconds (`.gate/summary-live.txt` or `--measured FILE`), else a row marked
             PLACEHOLDER (the median of the other rows of its kind). A row is never changed.
  count      the sum in `test_an_agent_token_cannot_run_any_record_changing_command`: one term is
             appended (or taken off) so the sum meets the live command count
  snapshot   the tl-tui module roles snapshots (`--snapshot-update` on that file only)

It REFUSES, and says why, to touch: the hidden-SQL cap (a size guard on confidentiality SQL), the
exclusions file (`tests/tools/proposable_exclusions.toml`: a reason per command is a permission
decision), and the webhook scenario rows (`MODULE_STREAMS`: an event order per stream is a
judgement). It prints what each still needs.

The last section is PERMISSION DELTA against `--base` (default: the merge base with origin/main,
else main): commands added or removed with their delegation class, access words added, removed or
changed, events and modules added or removed. `--delta-only` prints that section and writes
nothing. Exit 0 when nothing needs a hand edit, 1 when a step failed or a refusal names an edit that
is needed now, 2 for a bad call.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[2]
BASELINE = "docs/reports/P2-TOOLS/durations-baseline.txt"
PROPOSALS_TEST = "packages/tl-api/tests/test_api_proposals.py"
PROPOSALS_FUNCTION = "test_an_agent_token_cannot_run_any_record_changing_command"
ROLES_TEST = "packages/tl-tui/tests/test_module_roles_log.py"
SCENARIO = "packages/tl-testkit/src/tl_testkit/webhooks/scenario.py"
EXCLUSIONS = "tests/tools/proposable_exclusions.toml"
MARKS = "tests/tools/delegation_marks.toml"
WORDS = "schema/settings/access-words.yaml"
OPENAPI = "docs/reference/openapi.json"
CATALOG_INDEX = "packages/tl-schema/src/tl_schema/generated/catalog/index.json"
CAP_TEST = "packages/tl-core/tests/test_hidden_sql_size.py"
SNAPSHOT = "dev/permissions.snapshot.json"

#: Paths whose change the run reports as "pin files" (a fingerprint before and after).
PIN_PATHS = (
    "packages/tl-schema/src/tl_schema/generated",
    "packages/tl-schema/compat/event-schemas.json",
    "tests/pins/manifest.json",
    OPENAPI,
    BASELINE,
    PROPOSALS_TEST,
    "packages/tl-tui/tests/__snapshots__/test_module_roles_log",
    SCENARIO,
    EXCLUSIONS,
    SNAPSHOT,
)


@dataclass
class Step:
    """A step's outcome: `wrote`, `unchanged`, `refused` (needs a hand edit), `failed`, `note`."""

    name: str
    status: str
    lines: list[str] = field(default_factory=list)

    @property
    def needs_hand(self) -> bool:
        return self.status in ("failed", "refused")


# --- the delta (pure; fed with text and plain data, so it is tested without a repository) ---------


def words_of(text: str | None) -> dict[str, str]:
    """The `words:` table of access-words.yaml: word to its table word (read, user...)."""
    if not text:
        return {}
    data = yaml.safe_load(text) or {}
    words = data.get("words") or {}
    return {str(k): str(v) for k, v in words.items()}


def commands_of_openapi(text: str | None) -> set[str]:
    """Command names of an OpenAPI document: the `/commands/<Name>` paths."""
    if not text:
        return set()
    paths = json.loads(text).get("paths", {})
    return {p.removeprefix("/commands/") for p in paths if p.startswith("/commands/")}


def events_of_index(text: str | None) -> set[str]:
    """`<Event.Type> v<n>` for each event of the catalog index."""
    if not text:
        return set()
    return {f"{e['event_type']} v{e.get('version', 1)}" for e in json.loads(text).get("events", [])}


def delegation_class(
    name: str,
    meta: Mapping[str, str],
    marks: Mapping[str, Mapping[str, str]],
    exclusions: Iterable[str],
    proposable: Iterable[str],
) -> str:
    """A command's delegation class: its own mark, else the marks file, else the exclusions file."""
    if "delegation" in meta:
        return meta["delegation"]
    if name in marks.get("eligible", {}):
        return "eligible"
    if name in marks.get("excluded", {}):
        return f"excluded:{marks['excluded'][name]}"
    if name in set(proposable):
        return "eligible (proposable row)"
    if name in set(exclusions):
        return "excluded (proposable_exclusions)"
    return "unmarked (closed to agents)"


def toml_table(text: str | None, table: str) -> dict[str, str]:
    """Name to text of one table of a marks or exclusions file (`eligible`, `commands`...)."""
    if not text:
        return {}
    return {str(k): str(v) for k, v in (tomllib.loads(text).get(table) or {}).items()}


def mark_classes(text: str | None) -> dict[str, str]:
    """Name to mark of the delegation marks file: `eligible`, or `excluded:<reason>`."""
    out = {n: "eligible" for n in toml_table(text, "eligible")}
    out.update({n: f"excluded:{r}" for n, r in toml_table(text, "excluded").items()})
    return out


def _section(title: str, added: list[str], removed: list[str], changed: list[str]) -> str:
    return f"{title}: +{len(added)} -{len(removed)} ~{len(changed)}"


def permission_delta(
    *,
    base_label: str,
    base_commands: set[str],
    live_commands: Sequence[Mapping[str, Any]],
    base_words: Mapping[str, str],
    live_words: Mapping[str, str],
    base_events: set[str],
    live_events: set[str],
    base_modules: set[str],
    live_modules: set[str],
    base_perm: Mapping[str, Mapping[str, str]] | None = None,
    base_proposable: Mapping[str, str] | None = None,
    live_proposable: Mapping[str, str] | None = None,
    base_marks: Mapping[str, str] | None = None,
    live_marks: Mapping[str, str] | None = None,
    base_exclusions: Mapping[str, str] | None = None,
    live_exclusions: Mapping[str, str] | None = None,
) -> list[str]:
    """The PERMISSION DELTA section, one line per item, in a fixed order (names sorted).

    Every permission change prints: commands added (word, delegation class), removed (their base
    class) and changed (`~ Name: word a -> b`, `~ Name: class a -> b`, read from the permissions
    snapshot at the base); access words; exclusion rows; delegation marks; proposable rows; events;
    modules. Without a snapshot at the base the per-command word and class changes and the
    proposable rows cannot be shown, and the section says so; marks and exclusions edits are read
    from their files and always show.
    """
    live_by_name = {str(c["name"]): c for c in live_commands}
    added = sorted(set(live_by_name) - base_commands)
    removed = sorted(base_commands - set(live_by_name))
    both = sorted(set(live_by_name) & base_commands)
    changed: list[str] = []
    if base_perm is not None:
        for name in both:
            old, new = base_perm.get(name), live_by_name[name]
            if old is None:
                continue
            if old.get("word") != new["word"]:
                changed.append(f"  ~ {name}: word {old.get('word')} -> {new['word']}")
            if old.get("delegation") != new["delegation"]:
                changed.append(f"  ~ {name}: class {old.get('delegation')} -> {new['delegation']}")
    w_added = sorted(set(live_words) - set(base_words))
    w_removed = sorted(set(base_words) - set(live_words))
    w_changed = sorted(
        w for w in set(live_words) & set(base_words) if live_words[w] != base_words[w]
    )
    e_added = sorted(live_events - base_events)
    e_removed = sorted(base_events - live_events)
    m_added = sorted(live_modules - base_modules)
    m_removed = sorted(base_modules - live_modules)
    out = [f"PERMISSION DELTA (against {base_label})"]
    out.append(f"commands: +{len(added)} -{len(removed)} ~{len(changed)}")
    for name in added:
        c = live_by_name[name]
        out.append(
            f"  + {name}  module={c['module']}  word={c['word']}  delegation={c['delegation']}"
        )
    for name in removed:
        was = (base_perm or {}).get(name)
        if was is not None:
            out.append(
                f"  - {name}  (base: word={was.get('word')}  delegation={was.get('delegation')})"
            )
        else:
            data_class = delegation_class(
                name,
                {},
                {
                    "eligible": {n: "" for n, c in (base_marks or {}).items() if c == "eligible"},
                    "excluded": {
                        n: c.removeprefix("excluded:")
                        for n, c in (base_marks or {}).items()
                        if c.startswith("excluded:")
                    },
                },
                base_exclusions or {},
                base_proposable or {},
            )
            out.append(
                f"  - {name}  (base class from the data files: {data_class}; word not recorded)"
            )
    out += changed
    if base_perm is None:
        out.append(
            f"  note: no permissions snapshot ({SNAPSHOT}) at the base: word and class changes of "
            "existing commands and proposable rows before it cannot be shown"
        )
    out.append(f"access words: +{len(w_added)} -{len(w_removed)} changed {len(w_changed)}")
    out += [f"  + {w} = {live_words[w]}" for w in w_added]
    out += [f"  - {w} = {base_words[w]}" for w in w_removed]
    out += [f"  ~ {w}: {base_words[w]} -> {live_words[w]}" for w in w_changed]

    def table(
        title: str, label: str, base: Mapping[str, str] | None, live: Mapping[str, str] | None
    ) -> list[str]:
        base, live = base or {}, live or {}
        add = sorted(set(live) - set(base))
        rem = sorted(set(base) - set(live))
        chg = sorted(n for n in set(live) & set(base) if live[n] != base[n])
        rows = [_section(title, add, rem, chg)]
        rows += [f"  {label} + {n} ({live[n]})" for n in add]
        rows += [f"  {label} - {n} ({base[n]})" for n in rem]
        rows += [f"  {label} ~ {n}: {base[n]} -> {live[n]}" for n in chg]
        return rows

    out += table("exclusions", "exclusion", base_exclusions, live_exclusions)
    out += table("delegation marks", "mark", base_marks, live_marks)
    if base_proposable is not None or base_perm is not None:
        out += table("proposable rows", "proposable", base_proposable, live_proposable)
    out.append(f"events: +{len(e_added)} -{len(e_removed)}")
    out += [f"  + {e}" for e in e_added]
    out += [f"  - {e}" for e in e_removed]
    out.append(f"modules: +{len(m_added)} -{len(m_removed)}")
    out += [f"  + {m}" for m in m_added]
    out += [f"  - {m}" for m in m_removed]
    return out


# --- durations rows -------------------------------------------------------------------------------


def measured_seconds(summary: str) -> dict[str, float]:
    """Wall seconds per green gate part from `.gate/summary-live.txt` (the last line wins)."""
    found: dict[str, float] = {}
    for line in summary.splitlines():
        m = re.match(r"^part (\S+): exit 0, .* in ([0-9]+(?:\.[0-9]+)?)s\b", line)
        if m:
            found[m.group(1)] = float(m.group(2))
    return found


def baseline_rows(text: str) -> dict[str, float]:
    rows: dict[str, float] = {}
    for line in text.splitlines():
        parts = line.split()
        if parts and not line.lstrip().startswith("#") and len(parts) >= 2:
            try:
                rows[parts[0]] = float(parts[1])
            except ValueError:
                continue
    return rows


def family(part: str) -> str:
    """A part's chunk family: `tl-api-5` and `tl-api` are one. `dev/ci-shards.sh` shares the seconds
    of a re-chunked directory evenly, so a part whose family has a row needs none."""
    return re.sub(r"-\d+$", "", part)


def add_duration_rows(
    text: str, parts: Sequence[str], measured: Mapping[str, float]
) -> tuple[str, list[str]]:
    """Add a row for each part whose chunk family has none, in name order; never change a row.

    A measured part gets its seconds; any other gets a PLACEHOLDER row (the median of the existing
    rows of its kind, `mod-*` against `mod-*`, else all rows) that `dev/ci-shards.sh` and the shard
    tests read as a number.
    """
    rows = baseline_rows(text)
    lines = text.splitlines()
    notes: list[str] = []
    for part in parts:
        if family(part) in {family(r) for r in rows}:
            continue
        if part in measured:
            row = f"{part} {measured[part]:.2f}"
            notes.append(f"+ {row}  (measured)")
        else:
            kind = (
                [v for k, v in rows.items() if k.startswith("mod-")]
                if part.startswith("mod-")
                else []
            )
            pool = kind or list(rows.values())
            seconds = statistics.median(pool) if pool else 60.0
            how = "median of the mod-* rows" if kind else "median of all rows"
            row = f"{part} {seconds:.2f}  # PLACEHOLDER pins-update: {how}; replace with a measure"
            notes.append(f"+ {row}")
        at = len(lines)
        for i, line in enumerate(lines):
            tokens = line.split()
            if tokens and not line.lstrip().startswith("#") and tokens[0] > part:
                at = i
                break
        lines.insert(at, row)
        rows[part] = float(row.split()[1])
    return "\n".join(lines) + ("\n" if text.endswith("\n") or not text else ""), notes


# --- the agent-command count ----------------------------------------------------------------------


class CountError(Exception):
    """The count sum is not in the shape this tool can edit; the message says what it saw."""


def _literal_sum(node: ast.expr) -> int:
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, int)
        and not isinstance(node.value, bool)
    ):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        left, right = _literal_sum(node.left), _literal_sum(node.right)
        return left + right if isinstance(node.op, ast.Add) else left - right
    raise CountError("the pinned sum holds something other than integers joined by + or -")


def read_count(source: str) -> tuple[int, int, ast.expr]:
    """(pinned sum, number of feed commands, the sum expression) of the agent-command-count test."""
    tree = ast.parse(source)
    feed: int | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "FEED_COMMANDS" for t in node.targets
        ):
            try:
                feed = len(ast.literal_eval(node.value))
            except ValueError:
                raise CountError("FEED_COMMANDS is not a literal set") from None
    if feed is None:
        raise CountError("no FEED_COMMANDS literal")
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == PROPOSALS_FUNCTION:
            for stmt in ast.walk(node):
                if isinstance(stmt, ast.Assert) and isinstance(stmt.test, ast.Compare):
                    cmp = stmt.test
                    if len(cmp.ops) == 2 and all(isinstance(o, ast.Eq) for o in cmp.ops):
                        return _literal_sum(cmp.comparators[1]), feed, cmp.comparators[1]
    raise CountError(f"no `len(seen) == ... == <sum>` assert in {PROPOSALS_FUNCTION}")


def rewrite_count(source: str, live_total: int, note: str) -> tuple[str, int]:
    """Append one term to the pinned sum so it equals `live_total` (commands minus feed commands).

    Returns the new source and the difference (0: nothing to do). A comment line above the assert
    names the term.
    """
    pinned, _feed, expr = read_count(source)
    diff = live_total - pinned
    if diff == 0:
        return source, 0
    assert expr.end_lineno is not None and expr.end_col_offset is not None
    lines = source.splitlines(keepends=True)
    row = lines[expr.end_lineno - 1].encode()
    term = f" + {diff}" if diff > 0 else f" - {-diff}"
    row = row[: expr.end_col_offset] + term.encode() + row[expr.end_col_offset :]
    lines[expr.end_lineno - 1] = row.decode()
    # the comment goes above the `assert` statement that holds the sum
    tree = ast.parse(source)
    start = next(
        s.lineno
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == PROPOSALS_FUNCTION
        for s in ast.walk(n)
        if isinstance(s, ast.Assert)
        and s.test is not None
        and s.lineno <= expr.lineno <= (s.end_lineno or 0)
    )
    indent = re.match(r"\s*", lines[start - 1]).group(0)  # type: ignore[union-attr]
    lines.insert(start - 1, f"{indent}# pins-update: {term.strip()} {note}\n")
    return "".join(lines), diff


# --- running things -------------------------------------------------------------------------------


def run(cmd: Sequence[str], **kw: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=REPO, text=True, capture_output=True, check=False, **kw)


def git(*args: str) -> str | None:
    done = run(["git", *args])
    return done.stdout if done.returncode == 0 else None


def resolve_base(given: str | None) -> tuple[str, str]:
    """(sha, label). Default: merge base of HEAD with origin/main, else main."""
    if given:
        sha = git("rev-parse", "--verify", "-q", f"{given}^{{commit}}")
        if not sha:
            raise SystemExit(f"pins-update: base not found: {given}")
        sha = sha.strip()
        return sha, given if sha.startswith(given) else f"{given} ({sha[:9]})"
    for ref in ("origin/main", "main"):
        merged = git("merge-base", "HEAD", ref)
        if merged:
            return merged.strip(), f"merge base with {ref} ({merged.strip()[:9]})"
    raise SystemExit("pins-update: no origin/main or main to compare with; give --base")


def fingerprint() -> dict[str, str]:
    """A hash per file under PIN_PATHS (relative path to sha256), before and after a run."""
    out: dict[str, str] = {}
    for rel in PIN_PATHS:
        path = REPO / rel
        files = [p for p in sorted(path.rglob("*")) if p.is_file()] if path.is_dir() else [path]
        for f in files:
            if f.is_file() and "__pycache__" not in f.parts:
                out[f.relative_to(REPO).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def live_json() -> dict[str, Any]:
    """The live registries, read in a fresh interpreter (after the generators wrote their files)."""
    from tl_api.commands import COMMANDS
    from tl_core.modules import load_modules, module_commands

    meta = {r.name: dict(r.meta) for r in module_commands()}
    marks = tomllib.loads((REPO / MARKS).read_text(encoding="utf-8"))
    exclusions = set(tomllib.loads((REPO / EXCLUSIONS).read_text(encoding="utf-8"))["commands"])
    specs = load_modules()
    proposable = {p.model.__name__ for s in specs for p in s.proposable}
    commands = [
        {
            "name": c.name,
            "module": c.module,
            "word": c.access,
            "delegation": delegation_class(
                c.name, meta.get(c.name, {}), marks, exclusions, proposable
            ),
            "decided": c.name in exclusions or c.name in proposable,
        }
        for c in COMMANDS
    ]
    rows = {p.model.__name__: str(p.access) for s in specs for p in s.proposable}
    return {
        "commands": commands,
        "modules": sorted(s.name for s in specs),
        "proposable": dict(sorted(rows.items())),
    }


def snapshot_text(live: Mapping[str, Any]) -> str:
    """The permissions snapshot: per command its module, word and class, and the proposable rows."""
    data = {
        "commands": {
            c["name"]: {"module": c["module"], "word": c["word"], "delegation": c["delegation"]}
            for c in sorted(live["commands"], key=lambda c: c["name"])
        },
        "proposable": dict(sorted(live["proposable"].items())),
    }
    return json.dumps(data, indent=1, sort_keys=True) + "\n"


def step_permissions_snapshot(live: Mapping[str, Any]) -> Step:
    path = REPO / SNAPSHOT
    new = snapshot_text(live)
    if path.is_file() and path.read_text(encoding="utf-8") == new:
        return Step("permissions snapshot", "unchanged", [f"{SNAPSHOT} is current"])
    path.write_text(new, encoding="utf-8")
    return Step(
        "permissions snapshot",
        "wrote",
        [f"{SNAPSHOT} written: the base of the next permission delta"],
    )


def live_registries() -> dict[str, Any]:
    done = run([sys.executable, str(Path(__file__).resolve()), "--live-json"])
    if done.returncode != 0:
        raise RuntimeError(f"cannot read the live registries:\n{done.stderr.strip()[-800:]}")
    return json.loads(done.stdout.splitlines()[-1])


def py_module(*args: str) -> subprocess.CompletedProcess[str]:
    return run([sys.executable, *args])


def tail(text: str, n: int = 6) -> list[str]:
    return [ln for ln in text.strip().splitlines() if "UV_NATIVE_TLS" not in ln][-n:]


# --- the steps ------------------------------------------------------------------------------------


def step_generate() -> Step:
    done = py_module("-m", "tl_schema.generate")
    if done.returncode != 0:
        return Step("generate", "failed", tail(done.stdout + done.stderr))
    done = py_module("dev/tools/gen_pin_manifest.py")
    if done.returncode != 0:
        return Step("generate", "failed", tail(done.stdout + done.stderr))
    return Step("generate", "wrote", ["tl_schema.generate and dev/tools/gen_pin_manifest.py ran"])


def step_compat() -> Step:
    done = py_module("-m", "tl_schema.compat", "--update")
    text = tail(done.stdout + done.stderr, 12)
    if done.returncode != 0:
        return Step(
            "compat",
            "failed",
            ["REFUSED by tl_schema.compat (a change that is not additive):", *text],
        )
    return Step("compat", "wrote", ["event-schema compat baseline updated (additive only)"])


def step_openapi() -> Step:
    done = py_module("-m", "tl_api.openapi")
    if done.returncode != 0:
        return Step("openapi", "failed", tail(done.stdout + done.stderr))
    return Step(
        "openapi",
        "wrote",
        [f"{OPENAPI} written (the baseline `openapi.baseline.json` is a release step: untouched)"],
    )


def gate_parts() -> list[str]:
    done = run(["bash", "dev/gate.sh", "--list-parts"])
    if done.returncode != 0:
        raise RuntimeError("dev/gate.sh --list-parts failed")
    return [ln.strip() for ln in done.stdout.splitlines() if ln.strip()]


def step_durations(measured_file: Path | None) -> Step:
    path = REPO / BASELINE
    text = path.read_text(encoding="utf-8")
    measured: dict[str, float] = {}
    source = measured_file if measured_file else REPO / ".gate" / "summary-live.txt"
    if source.is_file():
        measured = measured_seconds(source.read_text(encoding="utf-8", errors="replace"))
    new, notes = add_duration_rows(text, gate_parts(), measured)
    if new == text:
        return Step("durations", "unchanged", ["every gate part has a baseline row"])
    path.write_text(new, encoding="utf-8")
    guess = ["a PLACEHOLDER row is a guess: replace it after the next whole-suite run"]
    return Step(
        "durations", "wrote", [*notes, *(guess if any("PLACEHOLDER" in n for n in notes) else [])]
    )


def step_count(live_total_commands: int, added_modules: str) -> Step:
    path = REPO / PROPOSALS_TEST
    source = path.read_text(encoding="utf-8")
    try:
        _pinned, feed, _expr = read_count(source)
        new, diff = rewrite_count(
            source, live_total_commands - feed, f"(commands of {added_modules})"
        )
    except CountError as exc:
        return Step("count", "refused", [f"REFUSED: {exc}; edit {PROPOSALS_TEST} by hand"])
    if diff == 0:
        return Step(
            "count", "unchanged", [f"the pinned sum already meets {live_total_commands - feed}"]
        )
    path.write_text(new, encoding="utf-8")
    fmt = py_module("-m", "ruff", "format", PROPOSALS_TEST)
    if fmt.returncode != 0:
        return Step("count", "failed", ["ruff format failed", *tail(fmt.stdout + fmt.stderr)])
    return Step(
        "count",
        "wrote",
        [
            f"{PROPOSALS_TEST}: a term {diff:+d} added to the pinned sum "
            "(the count follows the registry: read the delta)"
        ],
    )


def step_snapshot() -> Step:
    report = REPO / "snapshot_report.html"
    saved = report.read_bytes() if report.is_file() else None
    done = py_module(
        "-m",
        "pytest",
        ROLES_TEST,
        "-k",
        "snapshot",
        "--snapshot-update",
        "-q",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=--import-mode=importlib",
    )
    if saved is not None:
        report.write_bytes(saved)
    elif report.exists():
        report.unlink()
    out = tail(done.stdout + done.stderr, 4)
    if done.returncode != 0 and not (out and "passed" in out[-1] and "failed" not in out[-1]):
        return Step("snapshot", "failed", out)
    return Step("snapshot", "wrote", ["module roles snapshots refreshed", *out[-1:]])


def step_refusals(live: Mapping[str, Any], added: Sequence[str]) -> list[Step]:
    steps: list[Step] = []
    head = py_module("dev/tools/hidden_sql_headroom.py")
    lines = tail(head.stdout, 3) if head.returncode == 0 else ["(headroom could not be read)"]
    over = any("headroom -" in ln for ln in lines)
    steps.append(
        Step(
            "hidden-sql cap",
            "refused" if over else "note",
            [
                f"REFUSED to touch STATEMENT_CAP ({CAP_TEST}): it guards the size of",
                "confidentiality SQL; raising it or reshaping the statement is the owner's work.",
                *lines,
            ],
        )
    )
    decided = {c["name"]: c["decided"] for c in live["commands"]}
    open_names = sorted(n for n in added if not decided.get(n, True))
    # the exclusions file holds a reason per command: only a person writes it
    steps.append(
        Step(
            "exclusions",
            "refused" if open_names else "note",
            [f"REFUSED to write {EXCLUSIONS}: a reason per command is a permission decision."]
            + (
                [
                    f"needs a row (or a proposable row) for {len(open_names)} added command(s): "
                    + ", ".join(open_names),
                    "a person must decide each one; this run stays exit 1 until the row exists.",
                ]
                if open_names
                else ["no added command lacks a row or a proposable entry"]
            ),
        )
    )
    return steps


def step_scenario(added_events: Sequence[str]) -> Step:
    source = (REPO / SCENARIO).read_text(encoding="utf-8")
    types = sorted({e.rsplit(" v", 1)[0] for e in added_events})
    missing = [t for t in types if f'"{t}"' not in source]
    lines = [
        f"REFUSED to write MODULE_STREAMS in {SCENARIO}:",
        "which event follows which on a stream is a judgement, not derived.",
    ]
    if missing:
        lines.append(
            f"new event types with no literal in the scenario ({len(missing)}; the contract test "
            "says which are not delivered):"
        )
        lines.append("  " + ", ".join(missing))
        lines.append(
            "run tests/contract/test_webhook_catalog_contract.py; add a row per stream "
            "(record type, defining event, later events)"
        )
    else:
        lines.append("no new event type lacks a literal in the scenario")
    return Step("webhook scenario", "refused" if missing else "note", lines)


# --- main -----------------------------------------------------------------------------------------


def guard() -> str | None:
    if os.environ.get("CI"):
        return "refusing to run under CI: pins-update is run by a person, and its delta is read"
    if os.environ.get("TL_GATE_LOCKED"):
        return (
            "refusing to run inside a gate: pins-update is run by a person, and its delta is read"
        )
    return None


def render(
    steps: Sequence[Step], changed: Sequence[tuple[str, str]], delta: Sequence[str], hand: int
) -> str:
    out: list[str] = []
    for s in steps:
        out.append(f"[{s.status}] {s.name}")
        out += [f"    {ln}" for ln in s.lines]
    out.append(f"pin files changed: {len(changed)}")
    out += [f"  {flag} {path}" for flag, path in changed]
    out.append("")
    out += delta
    out.append("")
    out.append(
        f"pins-update: done, {len(changed)} pin files changed, {hand} step(s) need a hand edit; "
        "read the delta, then `just pins`"
    )
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--base",
        help="ref the delta is read against (default: merge base with origin/main, else main)",
    )
    parser.add_argument(
        "--measured", type=Path, help="gate summary with `part NAME: exit 0, ... in Ns` lines"
    )
    parser.add_argument(
        "--delta-only", action="store_true", help="print the permission delta and write nothing"
    )
    parser.add_argument("--live-json", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.live_json:
        print(json.dumps(live_json()))
        return 0
    blocked = guard()
    if blocked:
        print(f"pins-update: {blocked}", file=sys.stderr)
        return 2
    base, label = resolve_base(args.base)
    base_cmds = commands_of_openapi(git("show", f"{base}:{OPENAPI}"))
    base_words = words_of(git("show", f"{base}:{WORDS}"))
    base_events = events_of_index(git("show", f"{base}:{CATALOG_INDEX}"))
    base_snap_text = git("show", f"{base}:{SNAPSHOT}")
    base_snap = json.loads(base_snap_text) if base_snap_text else None
    base_marks_text = git("show", f"{base}:{MARKS}")
    base_excl_text = git("show", f"{base}:{EXCLUSIONS}")
    tree = git("ls-tree", "--name-only", f"{base}:packages/tl-modules") or ""
    base_modules = {m for m in tree.split() if m}

    steps: list[Step] = []
    before = fingerprint()
    if not args.delta_only:
        for make in (step_generate, step_compat, step_openapi):
            steps.append(make())
            if steps[-1].name == "generate" and steps[-1].status == "failed":
                break
    live = live_registries()
    live_events = events_of_index((REPO / CATALOG_INDEX).read_text(encoding="utf-8"))
    live_words = words_of((REPO / WORDS).read_text(encoding="utf-8"))
    added = sorted({c["name"] for c in live["commands"]} - base_cmds)
    added_modules = (
        ", ".join(sorted({c["module"] for c in live["commands"] if c["name"] in added})) or "none"
    )
    if not args.delta_only:
        steps.append(step_durations(args.measured))
        steps.append(step_count(len(live["commands"]), added_modules))
        steps.append(step_snapshot())
        steps.append(step_permissions_snapshot(live))
        steps += step_refusals(live, added)
        steps.append(step_scenario(sorted(live_events - base_events)))
    after = fingerprint()
    changed = sorted(
        ("A" if p not in before else "D" if p not in after else "M", p)
        for p in set(before) | set(after)
        if before.get(p) != after.get(p)
    )
    changed.sort(key=lambda t: t[1])
    delta = permission_delta(
        base_label=label,
        base_commands=base_cmds,
        live_commands=live["commands"],
        base_words=base_words,
        live_words=live_words,
        base_events=base_events,
        live_events=live_events,
        base_modules=base_modules,
        live_modules=set(live["modules"]),
        base_perm=base_snap["commands"] if base_snap else None,
        base_proposable=base_snap["proposable"] if base_snap else None,
        live_proposable=live["proposable"],
        base_marks=mark_classes(base_marks_text),
        live_marks=mark_classes((REPO / MARKS).read_text(encoding="utf-8")),
        base_exclusions=toml_table(base_excl_text, "commands"),
        live_exclusions=toml_table((REPO / EXCLUSIONS).read_text(encoding="utf-8"), "commands"),
    )
    hand = sum(1 for s in steps if s.needs_hand)
    print(render(steps, changed, delta, hand))
    return 1 if hand else 0


if __name__ == "__main__":
    sys.exit(main())
