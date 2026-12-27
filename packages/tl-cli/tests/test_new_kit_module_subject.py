"""P2-HSQL D: a new kit module whose record is hidden with another one edits no core file. The
generated module gets a second record, a bolt, ``with_record`` of its first."""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

import pytest
from test_new_kit_module_support import (
    add_printed_lines,
    forget,
    generate,
    importable,
    install,
    make_tree,
)
from tl_adapters.db import DbTarget
from tl_core import confidentiality as cf
from tl_core.modules import SubjectLink
from tl_core.projection import subject
from tl_testkit.kit import review
from tl_testkit.kit.conformance import KitCase, check, review_lines

NAME = "crane"
NewDb = Callable[[], DbTarget]

RECORD = """  Bolt:
    noun: bolt
    slug: bolts
    view_word: crane.view
    hidden: {with_record: crane_id}
    columns:
      key: {label: Number}
      title: {label: Title}
    lists:
      all:
        label: Bolts
        columns: [key, title]

events:
  Bolt.Created: {insert: Bolt}
"""

COMMANDS = """  CreateBolt:
    create: Bolt
    word: crane.create
    label: Create a bolt
    doc: Create a bolt.
    inputs:
      title: {label: Title, max: 200, required: true}
      crane_id: {label: Crane, record: crane.Crane, required: true}
    event: Bolt.Created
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
      crane_id:
        range: Ulid
        required: true
        description: "The crane the bolt is part of."
      last_seq:
        range: integer
        required: true
        description: "Ledger seq of the last event applied."
"""

PAYLOAD = """  BoltCreatedPayload:
    is_a: EventPayload
    description: A bolt was created. Stream type `crane.Bolt`.
    annotations:
      tl:event_type: Bolt.Created
      tl:event_version: "1"
    attributes:
      record_id:
        description: "The record."
        required: true
      crane_id:
        description: "The crane."
        required: true
    examples:
      - value: "{\\"crane_id\\": \\"01J9Z6Q4W3X2Y1V0T9S8R7Q6P2\\",\\
          \\"record_id\\": \\"01J9Z6Q4W3X2Y1V0T9S8R7Q6P2\\"}"
"""


@pytest.fixture(scope="module")
def bolt(tmp_path_factory: pytest.TempPathFactory) -> Iterator[KitCase]:
    tree = make_tree(tmp_path_factory.mktemp("subject"), NAME)
    schema = tree.root / "schema" / "modules" / NAME
    kit = (schema / "kit.yaml").read_text(encoding="utf-8")
    assert kit.count("\nevents:\n") == 1
    (schema / "kit.yaml").write_text(
        kit.replace("\nevents:\n", "\n" + RECORD, 1) + COMMANDS, encoding="utf-8"
    )
    for path, added in ((schema / f"{NAME}.yaml", CLASS), (schema / "events.yaml", PAYLOAD)):
        path.write_text(path.read_text(encoding="utf-8") + added, encoding="utf-8")
    with pytest.MonkeyPatch.context() as before:
        generate(tree)
        importable(tree.package.parent, before)
        before.setattr(review, "review_root", lambda: tree.root)
        tree.printed = review_lines(importlib.import_module(f"tl_mod_{NAME}._kit").KIT)
    assert not [line for line in tree.printed if "confidentiality.py" in line]
    forget(tree)
    add_printed_lines(tree)
    with pytest.MonkeyPatch.context() as patch:
        install(tree, patch)
        first = importlib.import_module(f"tl_mod_{NAME}.testing").CASE

        def crane(world: Any) -> str:
            return world.call("CreateCrane", title="One").stream_id

        def make(world: Any) -> str:
            return world.call("CreateBolt", title="One", crane_id=crane(world)).stream_id

        yield replace(
            first,
            make=make,
            answers={"CreateBolt": {"title": "One", "crane_id": crane}},
            paths={},
        )
    forget(tree)


def test_the_declaration_alone_hides_the_record_with_its_subject(
    bolt: KitCase, new_db: NewDb
) -> None:
    assert bolt.spec().subjects == (SubjectLink("crane.Bolt", "cur_crane_bolt", "id", "crane_id"),)
    check(bolt, "hidden_left_out", new_db(), partial=True)


def test_without_the_link_the_record_is_caught(
    bolt: KitCase, new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = cf.subject_links
    monkeypatch.setattr(
        cf, "subject_links", lambda: tuple(x for x in real() if x.record_type != "crane.Bolt")
    )
    with pytest.raises(AssertionError, match="a bolt could not be hidden"):
        check(bolt, "hidden_left_out", new_db(), partial=True)


def test_the_suite_compares_the_stored_subject_with_the_column(
    bolt: KitCase, new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    check(bolt, "stored_subject", new_db(), partial=True)
    real = subject._links  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(  # the projector skips the kit module's link
        subject,
        "_links",
        lambda specs: tuple(x for x in real(specs) if x.table != "cur_crane_bolt"),
    )
    spec = bolt.spec
    fresh = replace(bolt, spec=lambda: replace(spec()))  # new projector instances
    with pytest.raises(AssertionError, match="and None in cur_core_subject"):
        check(fresh, "stored_subject", new_db(), partial=True)
