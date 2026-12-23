"""One scripted life of register items, and what it leaves (P2-REGISTER S1b).

``data/item_script.json`` was written once from the hand-written module, before it was removed. It
is the judge: a difference is a finding, never a value to record again. Ids, digests and times
differ between two ledgers, so they are replaced by the order of their first appearance; a
``seq`` is replaced by the place of its event in the script (Postgres may skip numbers).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.ledger import NewEvent
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.util import new_ulid
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.rules import ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import PACK, RULES, ItemWorld, use_rules
from tl_testkit.quality.punch_world import SCOPE

_ULID = re.compile(r"(?<![0-9A-Za-z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Za-z])")
_HEX = re.compile(r"(?<![0-9a-f])(?:[0-9a-f]{64}|[0-9a-f]{24})(?![0-9a-f])")
_TIME = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?")

SPOOL = ItemTypeRule("piping.spool", ("piping.iso",), NumberingRule("composed"))
NEEDY = ItemTypeRule(
    "piping.weld",
    ("piping.iso",),
    NumberingRule("composed", field="allocated"),
    required_psets=("weld",),
)


class _Ids:
    def __init__(self) -> None:
        self.seen: dict[str, str] = {}

    def _name(self, kind: str, found: str) -> str:
        return self.seen.setdefault(found, f"<{kind}{len(self.seen)}>")

    def map(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {self.map(k): self.map(v) for k, v in sorted(value.items())}
        if isinstance(value, list | tuple):
            return [self.map(v) for v in value]
        if isinstance(value, bool):
            return int(value)
        if not isinstance(value, str):
            return value
        value = _ULID.sub(lambda m: self._name("id", m.group()), value)
        value = _HEX.sub(lambda m: self._name("hex", m.group()), value)
        return _TIME.sub("<time>", value)


class _Script:
    def __init__(self, world: ItemWorld) -> None:
        self.w = world
        self.answers: list[Any] = []

    def refused(self, label: str, run: Callable[[], Any]) -> None:
        with pytest.raises(Exception) as caught:
            run()
        said = "\n".join(
            line for line in str(caught.value).splitlines() if "errors.pydantic.dev" not in line
        )
        self.answers.append([label, type(caught.value).__name__, said])

    def make(self, who: str = "uma", **fields: Any) -> str:
        made = self.w.create(who, pack=PACK, **fields)
        self.answers.append(
            [
                "made",
                made.stream_id,
                made.key,
                made.version,
                [[e.event_type, e.stream_id, e.stream_version] for e in made.events],
            ]
        )
        return str(made.stream_id)

    def no(self, label: str, who: str = "uma", **fields: Any) -> None:
        self.refused(label, lambda: self.w.create(who, **{"pack": PACK, **fields}))

    def append(self, item: str, event_type: str, **payload: Any) -> None:
        with cf.system_view(), open_uow(self.w.db) as uow:
            uow.append(
                stream_id=item,
                stream_type=ITEM,
                scope=SCOPE,
                expected_version=_version(uow, item),
                events=[
                    NewEvent(
                        event_type=event_type,
                        payload={"record_id": item, "feed_policy": "none", **payload},
                    )
                ],
                actor="user:con",
                source="test",
                correlation_id=new_ulid(),
                causation_id=None,
            )

    def move(self, item: str, transition: str) -> None:
        with cf.system_view(), open_uow(self.w.db) as uow:
            handle_transition_workflow(
                uow,
                TransitionWorkflow(
                    actor="user:con",
                    source="test",
                    scope=SCOPE,
                    stream_id=item,
                    expected_version=_version(uow, item),
                    transition=transition,
                    reason=None,
                ),
                by_module=True,
            )

    def generic(self, label: str, cmd: Any, handler: Callable[..., Any]) -> None:
        """A core command as the dispatcher runs it; the answer is kept either way."""
        try:
            with open_uow(self.w.db) as uow:
                conn = uow.conn()
                require_command_access(conn, cmd)
                viewer = cf.viewer_for_actor(conn, cmd.actor)
                cmd = check_intent(cmd, conn, viewer)
                with cf.use_viewer(viewer), intent_scope(cmd.intent):
                    done = handler(uow, cmd)
        except Exception as exc:
            self.answers.append([label, type(exc).__name__, str(exc)])
        else:
            self.answers.append([label, "ran", [e.event_type for e in done.events]])


def _version(uow: Any, item: str) -> int:
    return int(
        uow.conn()
        .execute(text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": item})
        .scalar_one()
    )


def _life(s: _Script, monkeypatch: pytest.MonkeyPatch) -> None:
    w = s.w
    budget = w.record("awp.ScopeItem", "P123-SCI-000001")
    line = s.make(item_type="piping.line", key="6-P-200", revision="C", source_ref="rev C")
    iso = s.make(item_type="piping.iso", key="200-1045-01", parent_id=line)
    with use_rules([*RULES, SPOOL]):
        s.make(
            item_type="piping.spool", parent_id=iso, key="200-1045-01-S1", local_no="S1",
            scope_item="P123-SCI-000001",
        )  # fmt: skip
        s.no("composed mismatch", item_type="piping.spool", parent_id=iso, key="x-S2",
             local_no="S2")  # fmt: skip
        s.no("composed no parent", item_type="piping.spool", key="S3")
    first = s.make(
        item_type="piping.weld", parent_id=iso, values={"weld": {"size_in": 6, "welder": "J1"}},
        scope_item="P123-SCI-000001",
    )  # fmt: skip
    s.make(
        item_type="piping.weld", parent_id=iso, values={"weld": {"size_in": 2.5}},
        credit_qty="4.25", credit_unit="inch-dia",
    )  # fmt: skip

    s.no("iso under iso", item_type="piping.iso", key="X-2", parent_id=iso)
    s.no("line with parent", item_type="piping.line", key="6-P-201", parent_id=line)
    s.no("iso no parent", item_type="piping.iso", key="200-1045-09")
    s.no("unknown item type", item_type="piping.nothing", key="K-1")
    s.no("key needed", item_type="piping.iso", parent_id=line)
    s.no("allocated with key", item_type="piping.weld", parent_id=iso, key="W-1")
    s.no("reserved character", item_type="piping.line", key="A@B")
    s.no("viewer", who="vera", item_type="piping.line", key="V-1")
    s.no("credit unit", item_type="piping.iso", key="X", parent_id=line, credit_unit="m")
    for extra in ("class", "class_", "created_by", "origin", "key_status"):
        s.no(f"extra {extra}", item_type="piping.line", key="E-1", **{extra: "restricted"})
    s.no("blank key", item_type="piping.line", key="   ")
    s.no("control key", item_type="piping.line", key="a\nb")
    s.no("bad pset name", item_type="piping.line", key="P-1", values={"Bad Name": {"a": 1}})
    s.no("empty pset", item_type="piping.line", key="P-2", values={"weld": {}})
    s.no("bad item type", item_type="Piping", key="T-1")
    s.no("bad quantity", item_type="piping.line", key="Q-1", credit_qty="-1")

    held = s.make(item_type="piping.iso", key="HELD", parent_id=line)
    voided = s.make(item_type="piping.iso", key="VOIDED", parent_id=line)
    w.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=voided)
    over = s.make(item_type="piping.iso", key="SUPERSEDED", parent_id=line)
    w.record("awp.IWP", "OTHER-TYPE")
    secret = s.make(item_type="piping.iso", key="SECRET", parent_id=line)
    s.append(secret, "Item.ClassSet", **{"class": "restricted"}, reason="r", act_id=new_ulid())
    s.move(over, "supersede")
    for key in ("HELD", "VOIDED", "SUPERSEDED", "OTHER-TYPE", "SECRET"):
        for who in ("uma", "dora"):
            s.no(f"key {key} {who}", who=who, item_type="piping.iso", key=key, parent_id=line)
    for label, parent in (
        ("hidden", secret),
        ("voided", voided),
        ("superseded", over),
        ("missing", "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"),
    ):
        s.no(f"parent {label}", item_type="piping.weld", parent_id=parent)
    restricted = s.make(who="dora", item_type="piping.weld", parent_id=secret)
    s.no("restricted parent", item_type="piping.weld", parent_id=secret)

    hidden_scope = w.record("awp.ScopeItem", "P123-SCI-000002")
    w.record("awp.IWP", "P123-IWP-PIP-0001")
    gone_scope = w.record("awp.ScopeItem", "P123-SCI-000003")
    w.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=gone_scope)
    real = cf.is_hidden
    with monkeypatch.context() as patched:
        patched.setattr(
            cf,
            "is_hidden",
            lambda conn, rid, viewer=None: rid == hidden_scope or real(conn, rid, viewer),
        )
        for key in ("NOPE", "P123-SCI-000002", "P123-IWP-PIP-0001", "P123-SCI-000003", "HELD"):
            s.no(f"scope item {key}", item_type="piping.iso", key="I-1", parent_id=line,
                 scope_item=key)  # fmt: skip
    with use_rules([*RULES[:2], NEEDY]):
        s.no("psets required", item_type="piping.weld", parent_id=iso)
    s.refused("company scope", lambda: _company(w))

    # one event of each of the other six types
    s.append(
        first, "Item.Revised", revision="D", source_ref="rev D",
        changes={
            "local_no": ["FW01", "FW09"], "tag_id": [None, budget], "credit_qty": ["6", "8"],
            "credit_unit": ["inch-dia", "m"], "key_status": ["ok", "violation"],
            "pattern_code": [None, "PAT"], "parent_id": [iso, line],
        },
    )  # fmt: skip
    s.append(held, "Item.Revised", revision="E", source_ref=None, changes={})
    s.append(held, "Item.Revised", revision="F", changes={"tag_id": [None, None]})
    s.append(iso, "Item.ClassSet", **{"class": "restricted"}, reason="r", act_id=new_ulid())
    s.append(restricted, "Item.ClassSet", **{"class": "internal"}, reason="r", act_id=new_ulid())
    s.append(held, "Item.Superseded", by_item_id=first, reason="key change")
    s.append(held, "Item.ReconfigFlagged", traveler_id=new_ulid(), inputs=["psets.weld.size_in"])
    s.append(first, "Item.SampleSelected", exam="rt", lot="J1", reason="random", rule="r1")
    s.append(
        first, "Item.SampleSelected", exam="rt", lot="J1", reason="penalty", trigger=new_ulid()
    )
    s.append(first, "Item.SampleSelected", exam="ut", lot=None, reason="full")

    target = s.make(item_type="piping.line", key="6-P-900")
    dead = s.make(item_type="piping.line", key="6-P-901")
    superseded = s.make(item_type="piping.line", key="6-P-902")
    s.append(dead, "Item.Voided", reason="entered twice")
    s.move(dead, "void")
    s.append(superseded, "Item.Superseded", by_item_id=target, reason="moved")
    s.move(superseded, "supersede")
    for label, item in (("superseded", superseded), ("void", dead)):
        with cf.system_view(), open_uow(w.db) as uow:
            version = _version(uow, item)
        common: dict[str, Any] = {"actor": "user:uma", "source": "test", "scope": SCOPE}
        s.generic(
            f"psets on {label}",
            SetPsetValues(
                **common, stream_id=item, expected_version=version, pset="weld",
                layer="standard", values={"size_in": 3},
            ),
            handle_set_pset_values,
        )  # fmt: skip
        s.generic(
            f"link on {label}",
            AddLink(**common, from_id=item, to_id=budget, relation="belongs_to"),
            handle_add_link,
        )


def _company(w: ItemWorld) -> None:
    from tl_mod_techreg.module import TECHREG_COMMANDS

    row = TECHREG_COMMANDS[0]
    cmd = row.model.model_validate(
        {"actor": "user:uma", "source": "t", "scope": "company", "item_type": "piping.line",
         "pack": PACK, "key": "L"}
    )  # fmt: skip
    with open_uow(w.db) as uow:
        row.handler(uow, cmd)


def _decoded(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def run(world: ItemWorld, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Run the script in ``world`` and return everything it left, ids and times replaced."""
    base = int(world.scalar("SELECT coalesce(max(seq), 0) FROM events"))
    s = _Script(world)
    _life(s, monkeypatch)
    ids = _Ids()
    events = world.rows("SELECT * FROM events WHERE seq > :s ORDER BY seq", s=base)
    place = {int(e["seq"]): n for n, e in enumerate(events, start=1)}
    ledger = [
        ids.map(
            {
                "type": e["event_type"],
                "stream": [e["stream_type"], e["stream_id"], e["stream_version"]],
                "scope": e["scope"],
                "actor": e["actor"],
                "source": e["source"],
                "payload": _decoded(e["payload"]),
            }
        )
        for e in events
    ]

    def table(sql: str, drop: tuple[str, ...], by: Callable[[dict[str, Any]], Any]) -> list[Any]:
        found = world.rows(sql)
        for row in found:
            if "last_seq" in row:
                row["last_seq"] = place.get(int(row["last_seq"]), 0)
        return [
            ids.map({k: v for k, v in r.items() if k not in drop}) for r in sorted(found, key=by)
        ]

    # `class_act` came with S5: left out of the comparison, the recording is as S1b made it
    items = table(
        "SELECT * FROM cur_techreg_item", ("class_act",), lambda r: (r["item_key"], r["id"])
    )
    samples = table("SELECT * FROM cur_techreg_sample", (), lambda r: (r["item_id"], r["exam"]))
    envelope = table(
        "SELECT * FROM cur_core_record",
        ("created_at", "updated_at"),
        lambda r: (str(r["type"]), str(r["key"]), r["last_seq"]),
    )
    links = table(
        "SELECT * FROM cur_links",
        ("created_at", "updated_at"),
        lambda r: (r["last_seq"], r["link_id"]),
    )
    return {
        "events": ledger,
        "items": items,
        "samples": samples,
        "envelope": envelope,
        "links": links,
        "answers": ids.map(s.answers),
    }
