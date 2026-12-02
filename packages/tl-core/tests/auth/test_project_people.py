"""``project_people`` (P2-UX1-U1b): names of the people on a project, hidden equals missing."""

from __future__ import annotations

import pytest
from moduleroles import P1, P2, Roles
from sqlalchemy import text
from tl_core.auth import accounts
from tl_core.auth.project_people import PersonView, project_people, scope_of


def ask(roles: Roles, who: str, project: str = "P1") -> list[PersonView]:
    with roles.world.factory(True) as uow:
        return project_people(uow.conn(), actor=f"user:{who}", project=project)


def pairs(found: list[PersonView]) -> list[tuple[str, str]]:
    return [(p.actor, p.display_name) for p in found]


@pytest.fixture
def team(roles: Roles) -> Roles:
    for name in ("maria", "rob", "stranger", "gone"):
        roles.person(name)
    roles.person("bot", kind="agent")
    for name in ("maria", "rob", "gone", "bot"):
        roles.grant(name, P1, "*", "user")
    roles.grant("stranger", P2, "*", "user")
    with roles.world.factory() as uow:
        accounts.disable(uow, account_id=roles.ids["gone"], by="user:ada", reason="left")
    return roles


def test_a_member_reads_the_active_human_members_by_name(team: Roles) -> None:
    assert pairs(ask(team, "maria")) == [("user:maria", "Maria"), ("user:rob", "Rob")]


def test_the_answer_carries_actor_and_name_only(team: Roles) -> None:
    assert set(ask(team, "maria")[0].model_dump()) == {"actor", "display_name"}


def test_a_non_member_reads_what_a_missing_project_gives_the_caller_alone(team: Roles) -> None:
    hidden = ask(team, "stranger", "P1")
    missing = ask(team, "stranger", "NOPE")
    assert hidden == missing == [PersonView(actor="user:stranger", display_name="Stranger")]
    assert hidden[0].model_dump() == missing[0].model_dump()


def test_an_admin_reads_the_members_of_any_project(team: Roles) -> None:
    got = pairs(ask(team, "ada"))
    assert got == [("user:maria", "Maria"), ("user:rob", "Rob"), ("user:ada", "Ada")]
    assert pairs(ask(team, "ada", "NOPE")) == [("user:ada", "Ada")]


def test_a_member_of_another_project_does_not_see_this_one(team: Roles) -> None:
    assert [p.actor for p in ask(team, "stranger", "P2")] == ["user:stranger"]
    assert "user:maria" not in [p.actor for p in ask(team, "stranger", "P1")]


def test_an_agent_service_or_unknown_caller_gets_nothing(team: Roles) -> None:
    with team.world.factory(True) as uow:
        conn = uow.conn()
        assert project_people(conn, actor="agent:bot", project="P1") == []
        assert project_people(conn, actor="svc:x", project="P1") == []
        assert project_people(conn, actor="user:nobody", project="P1") == []
        assert project_people(conn, actor="user:gone", project="P1") == []  # disabled


def test_an_agent_grant_and_a_disabled_account_are_never_listed(team: Roles) -> None:
    listed = [p.actor for p in ask(team, "maria")]
    assert "agent:bot" not in listed and "user:bot" not in listed and "user:gone" not in listed


def test_a_person_with_no_display_name_is_left_out(team: Roles) -> None:
    with team.world.factory() as uow:
        uow.conn().execute(text("UPDATE cur_account SET display_name = '' WHERE username = 'rob'"))
    assert [p.actor for p in ask(team, "maria")] == ["user:maria"]


def test_the_scope_of_a_project_id() -> None:
    assert scope_of("P1") == "project:P1" and scope_of("company") == "company"


def test_under_the_admin_source_only_an_admin_reads_names(team: Roles) -> None:
    from tl_core import settings

    with team.world.factory() as uow:
        settings.set_setting(
            uow, key="ui.people_source", layer="company", value="admin", actor="user:ada",
            source="test",
        )  # fmt: skip
    assert pairs(ask(team, "maria")) == [("user:maria", "Maria")]  # a member sees only themself
    assert ask(team, "maria") == ask(team, "maria", "NOPE")
    assert [p.actor for p in ask(team, "ada")] == ["user:maria", "user:rob", "user:ada"]
