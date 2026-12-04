"""Author names on the embedded client and the screens that print an author (P2-UX2-U1c).

A record's author is named for a reader who may read the record; a hidden id answers as a missing
one; nothing is named under the ``admin`` source. ``with_authors`` reads in batches of at most 200
ids, once per page, and a failed read leaves the author as ``someone``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.auth import accounts
from tl_core.auth.project_people import PersonView
from tl_core.modules import ConfidentialSource
from tl_core.services.commands import CreateRecord
from tl_core.services.records import handle_create_record
from tl_mod_forms.views import SubmissionRow
from tl_tui import form_runner_text
from tl_tui.display import Labels, actor_label
from tl_tui.embedded import EmbeddedClient
from tl_tui.labels_load import PEOPLE_SOURCE_KEY, with_authors

SCOPE = "project:P1"
FAKE = "01J000000000000000000000"
PEOPLE = {
    "ada": (["admin"], "person"),
    "maria": (["user"], "person"),
    "rob": (["user"], "person"),
    "old": (["user"], "person"),
    "hush": (["user"], "person"),
    "dora": (["user", "document_controller"], "person"),
    "triage": (["user"], "agent"),
}


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> tuple[DbTarget, dict[str, str]]:
    target = new_db()
    create_schema(target)
    ids: dict[str, str] = {}
    with open_uow(target) as uow:
        for name, (roles, kind) in PEOPLE.items():
            made = accounts.create_account(
                uow, username=name, display_name=name.title(), kind=kind,  # type: ignore[arg-type]
                roles=roles, password=None, by="svc:test",
            )  # fmt: skip
            if name == "old":
                accounts.disable(uow, account_id=made.account_id, by="svc:test", reason="left")
    classes: dict[str, str] = {}
    for kind, who, cls in (
        ("maria", "user:maria", "internal"),
        ("old", "user:old", "internal"),
        ("agent", "agent:triage", "internal"),
        ("hush", "user:hush", "restricted"),
    ):
        with open_uow(target) as uow:
            made_rec = handle_create_record(
                uow,
                CreateRecord(
                    actor=who, source="test", scope=SCOPE, record_type="core.Record",
                    title=kind, key=f"AU-{kind}",
                ),
            )  # fmt: skip
        ids[kind] = made_rec.stream_id
        classes[made_rec.stream_id] = cls
    with open_uow(target) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE tui_author_class (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        for rid, cls in classes.items():
            conn.execute(
                text("INSERT INTO tui_author_class (id, cls) VALUES (:i, :c)"), {"i": rid, "c": cls}
            )
    source = ConfidentialSource(
        record_types=frozenset({"core.Record"}), table="tui_author_class", id_column="id",
        class_column="cls",
    )  # fmt: skip
    real = core_modules.confidential_sources
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])
    return target, ids


@pytest.fixture
def as_(world: tuple[DbTarget, dict[str, str]]) -> Iterator[Callable[[str], EmbeddedClient]]:
    made: list[EmbeddedClient] = []

    def make(who: str) -> EmbeddedClient:
        client = EmbeddedClient.for_target(world[0], actor=f"user:{who}")
        made.append(client)
        return client

    yield make
    for client in made:
        client.close()


def pairs(found: list[PersonView]) -> list[tuple[str, str]]:
    return sorted((p.actor, p.display_name) for p in found)


def test_names_only_for_readable_records_and_everyone_is_named(
    world: tuple[DbTarget, dict[str, str]], as_: Callable[[str], EmbeddedClient]
) -> None:
    ids = list(world[1].values())
    assert pairs(as_("rob").author_names(ids)) == [
        ("agent:triage", "Triage"),
        ("user:maria", "Maria"),
        ("user:old", "Old"),
    ]
    assert ("user:hush", "Hush") in pairs(as_("dora").author_names(ids))
    assert ("user:hush", "Hush") in pairs(as_("ada").author_names(ids))


def test_hidden_equals_missing_and_a_set_carries_no_extra_field(
    world: tuple[DbTarget, dict[str, str]], as_: Callable[[str], EmbeddedClient]
) -> None:
    rob = as_("rob")
    hidden = rob.author_names([world[1]["maria"], world[1]["hush"]])
    missing = rob.author_names([world[1]["maria"], FAKE])
    assert hidden == missing
    assert [p.model_dump() for p in hidden] == [{"actor": "user:maria", "display_name": "Maria"}]
    assert rob.author_names(["user:maria"]) == []  # an actor id is not a record id


def test_the_admin_source_names_nobody_and_the_cap_is_two_hundred(
    world: tuple[DbTarget, dict[str, str]], as_: Callable[[str], EmbeddedClient]
) -> None:
    as_("ada").set_setting(PEOPLE_SOURCE_KEY, layer="company", value="admin")
    assert as_("rob").author_names(list(world[1].values())) == []
    assert as_("ada").author_names(list(world[1].values())) == []
    with pytest.raises(ValueError, match="200"):
        as_("rob").author_names([FAKE] * 201)


class Counting:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.fail = fail

    def author_names(self, record_ids: Sequence[str]) -> list[PersonView]:
        self.calls.append(list(record_ids))
        if self.fail:
            raise RuntimeError("old server")
        return [
            PersonView(actor="user:maria", display_name="Maria"),
            PersonView(actor="agent:triage", display_name="Triage"),
        ]


def test_with_authors_reads_a_page_in_batches_of_at_most_two_hundred() -> None:
    client = Counting()
    ids = [f"R{n:04d}" for n in range(450)] + ["R0001", ""]
    labels = with_authors(client, Labels(), ids)  # type: ignore[arg-type]
    assert [len(c) for c in client.calls] == [200, 200, 50]
    assert actor_label(labels, "user:maria") == "Maria"
    assert actor_label(labels, "agent:triage") == "Triage"
    assert actor_label(labels, "user:rob") == "someone"


def test_a_failed_read_leaves_the_author_as_someone_and_a_known_name_wins() -> None:
    assert actor_label(with_authors(Counting(fail=True), Labels(), ["R1"]), "user:maria") == (  # type: ignore[arg-type]
        "someone"
    )
    kept = with_authors(Counting(), Labels().with_people({"user:maria": "M. Reyes"}), ["R1"])  # type: ignore[arg-type]
    assert actor_label(kept, "user:maria") == "M. Reyes"


def test_the_forms_log_names_the_author_of_a_submission() -> None:
    row = SubmissionRow(
        id="R1", key="F-1", state="submitted", template_id=None, template_version=None,
        subject_id=None, answer_class=None, author="user:maria", submitted_on=None,
        reviewed_by=None, reviewed_on=None, draft_saves=None, version=1,
    )  # fmt: skip
    plain = form_runner_text.submission_cells(row, {})
    named = form_runner_text.submission_cells(
        row, {}, Labels().with_people({"user:maria": "Maria"})
    )
    assert "someone" in plain and "Maria" in named
