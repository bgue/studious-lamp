"""P2-KIT-S11: a module that acts on two records gives the suite one case for each.

The generated module gets a second record, a bolt, by hand: a table and an event pair beside the
widget's, one command that makes it and one that tightens it.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from typing import Any

import pytest
from test_new_kit_module_support import (
    Tree,
    add_printed_lines,
    forget,
    generate,
    install,
    make_tree,
)
from tl_adapters.db import DbTarget
from tl_testkit.kit import review
from tl_testkit.kit.conformance import KitCase, check, check_union, kit_tests, review_lines

NAME = "crane"
NewDb = Callable[[], DbTarget]

RECORD = """  Bolt:
    noun: bolt
    slug: bolts
    view_word: crane.view
    hidden: {own_class: confidentiality}
    columns:
      key: {label: Number}
      title: {label: Title}
      confidentiality: {label: Class}
    lists:
      all:
        label: Bolts
        columns: [key, title]

events:
  Bolt.Created: {insert: Bolt}
  Bolt.Tightened: {update: Bolt}
"""

COMMANDS = """  CreateBolt:
    create: Bolt
    word: crane.create
    label: Create a bolt
    doc: Create a bolt.
    inputs:
      title: {label: Title, max: 200, required: true}
      confidentiality: {label: Class, choices: [internal, restricted]}
    event: Bolt.Created
  TightenBolt:
    act: Bolt
    word: crane.start
    label: Tighten the bolt
    doc: Tighten a bolt.
    move: tighten
    event: Bolt.Tightened
"""

CLASS = """  Bolt:
    title: Bolt
    description: One bolt. Record type `crane.Bolt`.
    annotations:
      tl:current_state: true
      tl:record_types: "crane.Bolt"
      tl:offline: none
      tl:table: cur_crane_bolt
    attributes:
      id:
        identifier: true
        range: Ulid
        required: true
        description: "Record id."
      scope:
        range: ScopeId
        required: true
        description: "The project scope."
      confidentiality:
        description: "internal (null) or restricted."
      last_seq:
        range: integer
        required: true
        description: "Ledger seq of the last event applied."
"""

PAYLOADS = """  Bolt{verb}Payload:
    is_a: EventPayload
    description: A bolt was {lower}. Stream type `crane.Bolt`.
    annotations:
      tl:event_type: Bolt.{verb}
      tl:event_version: "1"
    attributes:
      record_id:
        description: "The record."
        required: true
{extra}    examples:
      - value: "{{\\"record_id\\": \\"01J9Z6Q4W3X2Y1V0T9S8R7Q6P2\\"}}"
"""
WORKFLOW = """id: crane.bolt
version: 1
record_type: crane.Bolt
scope: company
initial_state: Loose
states:
  - name: Loose
  - name: Tight
transitions:
  - name: tighten
    label: Tighten
    from: [Loose]
    to: Tight
"""

CONFIDENTIALITY = """      confidentiality:
        description: "internal or restricted, or null."
"""


@dataclass
class Two:
    crane: KitCase
    bolt: KitCase


def _add_bolt(tree: Tree) -> None:
    schema = tree.root / "schema" / "modules" / NAME
    kit = (schema / "kit.yaml").read_text(encoding="utf-8")
    assert kit.count("\nevents:\n") == 1
    kit = kit.replace("\nevents:\n", "\n" + RECORD, 1)
    (schema / "kit.yaml").write_text(kit + COMMANDS, encoding="utf-8")
    records = schema / f"{NAME}.yaml"
    records.write_text(records.read_text(encoding="utf-8") + CLASS, encoding="utf-8")
    flows = tree.root / "schema" / "fixtures" / "workflows"
    (flows / f"{NAME}-bolt.yaml").write_text(WORKFLOW, encoding="utf-8")
    events = schema / "events.yaml"
    added = PAYLOADS.format(verb="Created", lower="created", extra=CONFIDENTIALITY)
    added += PAYLOADS.format(verb="Tightened", lower="tightened", extra="")
    events.write_text(events.read_text(encoding="utf-8") + added, encoding="utf-8")


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Two]:
    tree = make_tree(tmp_path_factory.mktemp("two"), NAME)
    _add_bolt(tree)
    with pytest.MonkeyPatch.context() as before:
        generate(tree)
        before.syspath_prepend(str(tree.package.parent))
        importlib.invalidate_caches()
        before.setattr(review, "review_root", lambda: tree.root)
        needed = review_lines(importlib.import_module(f"tl_mod_{NAME}._kit").KIT)
    forget(tree)
    tree.printed = needed
    add_printed_lines(tree)
    with pytest.MonkeyPatch.context() as patch:
        install(tree, patch)
        crane = importlib.import_module(f"tl_mod_{NAME}.testing").CASE

        def make(world: Any) -> str:
            return world.call("CreateBolt", title="One").stream_id

        bolt = KitCase(
            spec=crane.spec,
            make=make,
            answers={"CreateBolt": {"title": "One"}, "TightenBolt": {}},
            paths={"Loose": (), "Tight": ("TightenBolt",)},
        )
        yield Two(crane, bolt)
    forget(tree)


@pytest.mark.parametrize("which", ["crane", "bolt"])
def test_each_case_passes_every_rule(two: Two, which: str, new_db: NewDb) -> None:
    suite = kit_tests(two.crane, two.bolt)
    rules = [
        mark
        for mark in suite.test_rule.pytestmark  # type: ignore[attr-defined]
        if mark.name == "parametrize"
    ]
    case = getattr(two, which)
    mine = [p.values[1] for p in rules[0].args[1] if p.values[0] is case]
    assert mine, "no rule runs for the case"
    for rule in mine:
        check(case, str(rule), new_db(), partial=True)


def test_the_cases_together_reach_the_module(two: Two, new_db: NewDb) -> None:
    check_union((two.crane, two.bolt), new_db)
    suite = kit_tests(two.crane, two.bolt)
    assert hasattr(suite, "test_every_command_and_event")


def test_one_case_alone_is_told_to_give_one_for_each(two: Two, new_db: NewDb) -> None:
    with pytest.raises(AssertionError, match="kit_tests takes one case for each"):
        check(two.crane, "commands_work", new_db())


def test_a_record_no_case_acts_on_is_named(two: Two, new_db: NewDb) -> None:
    with pytest.raises(AssertionError) as caught:
        check_union((two.crane, two.crane), new_db)
    message = str(caught.value)
    assert message.startswith("rule every_command_and_event: no case reaches"), message
    for part in ("CreateBolt", "TightenBolt", "Bolt.Tightened", "register of Bolt"):
        assert part in message, message


def test_an_event_no_case_appends_is_named(two: Two, new_db: NewDb) -> None:
    short = replace(two.crane, unreached={"Bolt.Tightened": "not this one"})
    with pytest.raises(AssertionError, match="unreached names an event that is reached"):
        check_union((short, two.bolt), new_db)
