"""ADR-0016 at the MCP edge: every read tool, called with the names and ids of hidden records.

The ledger holds one item of each class (see ``tl_mod_correspondence.confseed``), a restricted
document, and the threads, clocks, files, links and posts that hang on them. Every read tool is
called with every combination of those names and ids as an agent and as a person; a reply may hold
the text and ids of internal records only, and a reply that repeats an id the caller sent must be
the reply for an id that names nothing. A count assertion proves the walk found the tools
(L-P1-I3-11); a tool that needs an argument the walk cannot fill fails the test, so a new tool
cannot be added unwalked.
"""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.files.service import FileService
from tl_core.modules import ConfidentialSource
from tl_mcp.server import build_server
from tl_mod_awp.names import IWP, WEEKLY_PLAN
from tl_mod_correspondence.confseed import TOKENS, Hidden, seed_hidden_world
from tl_mod_legacy.testing import seed_restricted_run
from tl_testkit.mcp.mcp_harness import SCOPE, McpHarness
from tl_testkit.models.walk_seed import MODEL_TOKEN, seed_restricted_model

FAKE_ID = "01J000000000000000000000"
#: Tools that change nothing and are not walked here, and why (the proposing tools are tested in
#: test_mcp_write_tools and the correspondence tests; lake_query has its own lake test).
NOT_WALKED = {
    "lake_query": "tests/confidentiality/test_paths.py::test_the_lake",
}
MIN_TOOLS = 20


def values(hidden: Hidden) -> dict[str, list[Any]]:
    all_ids = [*hidden.ids.values(), *hidden.extra_ids.values()]
    return {
        "project": ["P123"],
        "register": ["scaffolds", "x"],  # P2-KIT-S6: list_register, get_register_record
        "scope": [SCOPE],
        "number": [*hidden.numbers.values(), "P123-THR-0001", "P123-CWP-CIV-0001"],
        "record": [*all_ids, *hidden.numbers.values()],
        "record_id": all_ids,
        "derived": ["x"],
        "type_ref": ["x"],
        "code_list": ["x"],
        "from_code": ["A"],
        "to_code": ["B"],
        "q": ["", *TOKENS.values()],
        "schedule": ["MAIN", "x"],
        "activity_id": ["x"],
        "code": ["MER", "x", "1.1.1"],
        "lot": ["P123-RCPT-0001@1", "x"],  # P2-I3-T11: get_material_lot (a lot key)
        "iwp": [*hidden.numbers.values(), "P123-IWP-0001", "x"],  # T09b: propose_iwp_scope
        "permit_key": [*hidden.numbers.values(), "P123-PTW-0001", "x"],  # list_gas_tests (P2-PTW)
        "limit": [10],  # list_gas_tests takes it with no default (P2-PTW)
        "week": ["2026-W45", "2099-W01", "x"],  # T11c: get_weekly_plan (a week, YYYY-Www)
        # P2-PUNCH-T05: get_punch_item (a punch key); the proposal arguments are not walked
        # T08b: get_requisition
        "key": [*all_ids, *hidden.numbers.values(), "P123-PUN-0001", "P123-REQ-LAB-0001", "x"],
        "from_key": ["P123-PUN-0001", "x"],
        "kind": ["labor", "x"],  # T08b: list_requisitions
        "for_key": [*hidden.numbers.values(), "P123-IWP-0001", "x"],  # T08b: list_requisitions
        "subject": ["x"],  # propose_punch_item, propose_requisition
        # P2-MOD2-S5: get_locations (a record key) and get_model (a Models record id)
        "record_key": [*hidden.numbers.values(), "P123-THR-0001", "P123-IWP-0001", "x"],
        "model_id": [*all_ids, "x"],
    }


def text_of(server: Any, tool: str, args: dict[str, Any]) -> str:
    try:
        result = asyncio.run(server.call_tool(tool, args))
    except ToolError as exc:
        return f"ERROR {exc}"
    return result.model_dump_json() if hasattr(result, "model_dump_json") else str(result)


def seed_week(env: McpHarness, hidden: Hidden, monkeypatch: pytest.MonkeyPatch) -> None:
    """Week 2026-W45 holds a plan with a visible and a restricted commitment (a test-only source
    restricts the IWP), so get_weekly_plan is walked with a hidden row present (SR3 F3)."""
    from test_mcp_week_tools import load_worlds

    awp, progress = load_worlds()
    w = awp.World(env.db)
    w.people()
    w.editions()
    ww = progress.build_week_world(w)
    plan = ww.open("2026-11-02")
    visible, secret = ww.issued(), ww.issued()
    ww.commit(plan, visible, hours="20.0")
    ww.commit(plan, secret, hours="10.0")
    number = str(w.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=secret))
    table = "walk_awp_class"
    with open_uow(env.db) as uow:
        conn = uow.conn()
        conn.execute(text(f"CREATE TABLE {table} (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        for row in w.rows(
            "SELECT id FROM cur_core_record WHERE type IN ('awp.WeeklyPlan','awp.IWP')"
        ):
            cls = "restricted" if str(row["id"]) == str(secret) else "internal"
            conn.execute(
                text(f"INSERT INTO {table} (id, cls) VALUES (:i, :c)"),
                {"i": str(row["id"]), "c": cls},
            )
    source = ConfidentialSource(
        record_types=frozenset({WEEKLY_PLAN, IWP}), table=table, id_column="id", class_column="cls"
    )
    real = core_modules.confidential_sources
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])
    hidden.extra_ids["awp_hidden_iwp"] = str(secret)
    hidden.extra_ids["awp_hidden_number"] = number


@pytest.fixture
def world(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db: DbTarget
) -> Iterator[tuple[McpHarness, Hidden, FileService]]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    store = FsObjectStore(tmp_path / "objects", secret=b"k")
    service = FileService(store, secret=b"s")
    env = McpHarness.build(tmp_path, object_store=store, files=service, target=db)
    hidden = seed_hidden_world(env.db, service, tmp_path)
    run_id, run_files = seed_restricted_run(env.db, service)
    hidden.ids["loadrun"] = run_id
    hidden.extra_ids.update({f"loadrun_{slot}_file": fid for slot, fid in run_files.items()})
    seed_week(env, hidden, monkeypatch)
    # P2-MOD2-T10: a stored model on the restricted document (the walk's readers may not read it)
    hidden.ids["model"] = seed_restricted_model(env.db, hidden.ids["document"])
    yield env, hidden, service
    env.close()


@pytest.mark.parametrize("actor", ["agent:triage", "user:bob"])
def test_no_read_tool_shows_what_the_actor_may_not_read(
    world: tuple[McpHarness, Hidden, FileService], actor: str, tmp_path: Path
) -> None:
    env, hidden, _ = world
    server = build_server(env.factory, actor=actor, lake_dir=tmp_path / "lake")
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    reading = {
        name: t
        for name, t in tools.items()
        if t.annotations is not None and t.annotations.read_only_hint
    }
    assert len(reading) >= MIN_TOOLS
    assert {"list_correspondence", "get_correspondence", "get_record", "list_documents"} <= set(
        reading
    )
    assert set(NOT_WALKED) <= set(reading)
    # P2-I3-T11: the nine materials reads are walked below as this actor, none left out
    assert {
        "list_material_stock",
        "get_material_lot",
        "list_material_movements",
        "list_material_receipts",
        "get_material_receipt",
        "list_material_locations",
        "list_po_lines",
        "list_mto_lines",
        "list_material_items",
    } <= set(reading)
    # P2-MOD2-S5: the three Models reads an agent holding models.view may call, none left out
    assert {"get_locations", "list_models", "get_model"} <= set(reading)
    cands = values(hidden)
    bad_tokens = [t for k, t in TOKENS.items() if k != "open"] + [MODEL_TOKEN]
    bad_ids = [
        v
        for k, v in {**hidden.ids, **hidden.extra_ids}.items()
        if not k.startswith(("open", "transmittal"))
    ]
    bad_ids += [hidden.ids["document"]]
    calls = 0
    for name, tool in sorted(reading.items()):
        if name in NOT_WALKED:
            continue
        props = list(tool.input_schema.get("properties", {}))
        required = tool.input_schema.get("required") or []
        for param in required:
            assert param in cands, f"{name}: add values for the argument {param!r}"
        names = [p for p in props if p in cands]
        for combo in itertools.islice(itertools.product(*(cands[p] for p in names)), 80):
            args = dict(zip(names, combo, strict=True))
            if "q" in args and args["q"] == "":
                args.pop("q")
            reply = text_of(server, name, args)
            calls += 1
            assert "internal error" not in reply.lower(), (name, args, reply[:200])
            for marker in [*bad_tokens, *bad_ids]:
                if marker not in reply:
                    continue
                asked = repr(args)
                assert marker in asked, (actor, name, args, marker)
                fake = FAKE_ID if marker in bad_ids else "NOSUCHTOKEN"
                fake_args = {
                    k: (v.replace(marker, fake) if isinstance(v, str) else v)
                    for k, v in args.items()
                }
                other = text_of(server, name, fake_args)
                assert reply.replace(marker, fake) == other, (actor, name, args, marker)
    assert calls > 100  # the walk really made the calls
    # and what the actor may read is there, so the check can fail
    seen = text_of(server, "list_correspondence", {"project": "P123"})
    assert hidden.numbers["open"] in seen and TOKENS["restricted"] not in seen
    assert hidden.numbers["restricted"] not in seen and hidden.numbers["privileged"] not in seen
    assert hidden.numbers["bogus"] not in seen


def resource_text(server: Any, uri: str) -> str:
    try:
        result = asyncio.run(server.read_resource(uri))
    except Exception as exc:  # a refusal is an answer, and it must not depend on the record
        return f"ERROR {type(exc).__name__}: {exc}"
    return "".join(str(getattr(part, "content", part)) for part in result)


@pytest.mark.parametrize("actor", ["agent:triage", "user:bob"])
def test_no_resource_shows_what_the_actor_may_not_read(
    world: tuple[McpHarness, Hidden, FileService], actor: str, tmp_path: Path
) -> None:
    env, hidden, _ = world
    server = build_server(env.factory, actor=actor, lake_dir=tmp_path / "lake")
    templates = asyncio.run(server.list_resource_templates())
    fixed = asyncio.run(server.list_resources())
    assert {"tl://record/{scope}/{key}"} <= {str(t.uri_template) for t in templates}
    assert len(templates) + len(fixed) >= 4  # the walk found the resources (L-P1-I3-11)
    bad_tokens = [t for k, t in TOKENS.items() if k != "open"]
    bad_ids = [
        v
        for k, v in {**hidden.ids, **hidden.extra_ids}.items()
        if not k.startswith(("open", "transmittal"))
    ]
    keys = [*hidden.numbers.values(), *hidden.ids.values(), FAKE_ID]
    bad_ids = [i for i in bad_ids if i not in (hidden.ids["open"], hidden.ids["open_document"])]
    uris = [str(r.uri) for r in fixed]
    for template in templates:
        text = str(template.uri_template)
        if "{key}" in text:
            uris += [text.replace("{scope}", "project:P123").replace("{key}", k) for k in keys]
        elif "{record_type}" in text:
            uris += [
                text.replace("{scope}", "project:P123").replace("{record_type}", "x") for _ in (0,)
            ]
        elif "{type_ref}" in text:
            uris.append(text.replace("{type_ref}", "x"))
    calls = 0
    for uri in uris:
        reply = resource_text(server, uri)
        calls += 1
        for marker in [
            *bad_tokens,
            *bad_ids,
            *[
                hidden.numbers[k]
                for k in (
                    "restricted",
                    "privileged",
                    "bogus",
                    "document",
                    "commercial",
                    "secret_rfi",
                )
            ],
        ]:
            if marker not in reply:
                continue
            assert marker in uri, (actor, uri, marker)
            fake = FAKE_ID
            other = resource_text(server, uri.replace(marker, fake))
            assert reply.replace(marker, fake) == other, (actor, uri, marker)
    assert calls >= 8
    seen = resource_text(server, f"tl://record/project:P123/{hidden.numbers['open']}")
    assert hidden.numbers["open"] in seen or "open" in seen.lower()


# --- awp (P2-I1-T11): hidden answers like missing -----------------------------------------------
#
# No awp record has a class (D22). The test gives some one with a test-only confidential source
# (a table of ids and classes): a restricted package, node and area, which an agent and a plain
# user may not read.


@pytest.fixture
def awp_classed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db: DbTarget
) -> Iterator[tuple[McpHarness, dict[str, str]]]:
    from sqlalchemy import bindparam, text
    from test_awp_tools import seed_awp
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf
    from tl_core.modules import ConfidentialSource, confidential_sources

    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    env = McpHarness.build(tmp_path, target=db)
    world = seed_awp(env.db)
    cwps = {
        r["key"]: r["id"]
        for r in world.rows("SELECT id, key FROM cur_core_record WHERE type = 'awp.CWP'")
    }
    ids = {
        "cwp": cwps["P123-CWP-PIP-0002"],
        "node": world.id_of("1.1.2"),
        "area": world.id_of("A2", "awp.CWA"),
    }
    types = ["awp.WBSNode", "awp.CWA", "awp.CWP", "awp.EWPRef", "awp.PWPRef"]
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE t11_class (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        found = conn.execute(
            text("SELECT id FROM cur_core_record WHERE type IN :t").bindparams(
                bindparam("t", expanding=True)
            ),
            {"t": types},
        )
        for (record_id,) in found.all():
            cls = "restricted" if record_id in ids.values() else "internal"
            conn.execute(
                text("INSERT INTO t11_class (id, cls) VALUES (:i, :c)"), {"i": record_id, "c": cls}
            )
    source = ConfidentialSource(
        record_types=frozenset(types), table="t11_class", id_column="id", class_column="cls"
    )
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*confidential_sources(), source])
    try:
        yield env, ids
    finally:
        env.close()


@pytest.mark.parametrize("actor", ["agent:triage", "user:bob"])
def test_the_awp_read_tools_answer_a_hidden_record_as_a_missing_one(
    awp_classed: tuple[McpHarness, dict[str, str]], actor: str, tmp_path: Path
) -> None:
    env, ids = awp_classed
    server = build_server(env.factory, actor=actor, lake_dir=tmp_path / "lake")
    listed = text_of(server, "list_cwps", {"project": "P123"})
    assert "P123-CWP-PIP-0001" in listed  # the actor reads some
    assert "P123-CWP-PIP-0002" not in listed
    assert ids["cwp"] not in listed
    tree = text_of(server, "wbs_tree", {"project": "P123"})
    assert '"code":"1.1.1"' in tree
    assert '"code":"1.1.2"' not in tree
    assert ids["node"] not in tree
    path = text_of(server, "path_of_construction", {"project": "P123"})
    assert '"cwa":"A1"' in path
    assert '"cwa":"A2"' not in path
    assert ids["area"] not in path
    hidden = text_of(server, "get_cwp", {"project": "P123", "number": "P123-CWP-PIP-0002"})
    absent = text_of(server, "get_cwp", {"project": "P123", "number": "P123-CWP-PIP-8888"})
    assert hidden.startswith("ERROR")
    assert hidden.replace("P123-CWP-PIP-0002", "X") == absent.replace("P123-CWP-PIP-8888", "X")
    detail = text_of(server, "get_cwp", {"project": "P123", "number": "P123-CWP-PIP-0003"})
    assert '"cwa":null' in detail  # the hidden area is left off the package, not named
    assert ids["area"] not in detail
    for state in ("Planned", "Closed"):
        assert ids["cwp"] not in text_of(server, "list_cwps", {"project": "P123", "state": state})


@pytest.mark.parametrize("actor", ["agent:triage", "user:bob"])
def test_the_models_reads_do_not_name_a_hidden_model(
    world: tuple[McpHarness, Hidden, FileService], actor: str, tmp_path: Path
) -> None:
    """P2-MOD2-T10: a stored model on the restricted document. The list does not name it, and the
    detail of it is the detail of an id that names nothing, apart from the id (ADR-0016)."""
    env, hidden, _ = world
    server = build_server(env.factory, actor=actor, lake_dir=tmp_path / "lake")
    model_id = hidden.ids["model"]
    listed = text_of(server, "list_models", {"project": "P123"})
    assert MODEL_TOKEN not in listed and model_id not in listed
    hidden_detail = text_of(server, "get_model", {"project": "P123", "model_id": model_id})
    nothing = text_of(server, "get_model", {"project": "P123", "model_id": FAKE_ID})
    assert hidden_detail.replace(model_id, FAKE_ID) == nothing
    assert MODEL_TOKEN not in hidden_detail
