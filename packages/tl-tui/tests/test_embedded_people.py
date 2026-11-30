"""The project-people read and the people source on the embedded client (P2-UX1-U1b)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.project_people import PersonView
from tl_tui.display import actor_label
from tl_tui.embedded import EmbeddedClient
from tl_tui.labels_load import PEOPLE_SOURCE_KEY, forget_labels, load_labels, set_signed_in

PEOPLE = {
    "ada": (["admin"], "person"),
    "maria": (["user"], "person"),
    "rob": (["user"], "person"),
    "outsider": (["user"], "person"),
    "dora": (["user", "document_controller"], "person"),
}


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    ids: dict[str, str] = {}
    with open_uow(target) as uow:
        for name, (roles, kind) in PEOPLE.items():
            view = accounts.create_account(
                uow, username=name, display_name=name.title(), kind=kind,  # type: ignore[arg-type]
                roles=roles, password=None, by="svc:test",
            )  # fmt: skip
            ids[name] = view.account_id
        for who, project in (
            ("maria", "project:P1"),
            ("rob", "project:P1"),
            ("outsider", "project:P2"),
        ):
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:ada", source="test", scope="company", account_id=ids[who],
                    project=project, module="*", role="user", reason="test",
                ),
            )  # fmt: skip
    return target


@pytest.fixture
def as_(db: DbTarget) -> Iterator[Callable[[str], EmbeddedClient]]:
    made: list[EmbeddedClient] = []

    def make(who: str) -> EmbeddedClient:
        client = EmbeddedClient.for_target(db, actor=f"user:{who}")
        made.append(client)
        return client

    yield make
    for client in made:
        client.close()


def pairs(found: list[PersonView]) -> list[tuple[str, str]]:
    return [(p.actor, p.display_name) for p in found]


def test_a_member_reads_the_names_of_the_project(as_: Callable[[str], EmbeddedClient]) -> None:
    assert pairs(as_("maria").project_people("P1")) == [
        ("user:maria", "Maria"),
        ("user:rob", "Rob"),
    ]


@pytest.mark.parametrize("reader", ["outsider", "dora"])
def test_a_hidden_project_equals_a_missing_one(
    as_: Callable[[str], EmbeddedClient], reader: str
) -> None:
    client = as_(reader)
    hidden, missing = client.project_people("P1"), client.project_people("NOPE")
    assert hidden == missing and pairs(hidden) == [(f"user:{reader}", reader.title())]


def test_an_admin_reads_any_project(as_: Callable[[str], EmbeddedClient]) -> None:
    assert "user:maria" in [p.actor for p in as_("ada").project_people("P1")]


def test_the_embedded_client_never_serves_an_agent(db: DbTarget) -> None:
    with pytest.raises(ValueError, match="agent_must_propose"):
        EmbeddedClient.for_target(db, actor="agent:triage")


def test_the_default_source_names_project_members_and_a_non_member_reads_someone(
    as_: Callable[[str], EmbeddedClient],
) -> None:
    outsider = as_("outsider")
    assert outsider.get_setting(PEOPLE_SOURCE_KEY).effective.value == "members"
    labels = load_labels(outsider, "project:P1", ())
    assert actor_label(labels, "user:maria") == "someone"  # not on the outsider's project
    assert actor_label(labels, "user:outsider") == "Outsider"  # the own name, from the read
    maria = as_("maria")
    set_signed_in(maria, "user:maria")
    assert actor_label(load_labels(maria, "project:P1", ()), "user:rob") == "Rob"


def test_switching_the_setting_to_admin_changes_the_source(
    as_: Callable[[str], EmbeddedClient],
) -> None:
    admin, maria = as_("ada"), as_("maria")
    assert actor_label(load_labels(maria, "project:P1", ()), "user:outsider") == "someone"
    admin.set_setting(PEOPLE_SOURCE_KEY, layer="company", value="admin")
    forget_labels(maria)
    # maria may not read the accounts list, so under the admin source she names nobody
    # but herself; the admin names everyone.
    assert actor_label(load_labels(maria, "project:P1", ()), "user:rob") == "someone"
    assert actor_label(load_labels(admin, "project:P1", ()), "user:outsider") == "Outsider"


def test_under_the_admin_source_a_member_reads_only_themself_on_the_embedded_client(
    as_: Callable[[str], EmbeddedClient],
) -> None:
    as_("ada").set_setting(PEOPLE_SOURCE_KEY, layer="company", value="admin")
    maria = as_("maria")
    assert pairs(maria.project_people("P1")) == [("user:maria", "Maria")]
    assert maria.project_people("P1") == maria.project_people("NOPE")
