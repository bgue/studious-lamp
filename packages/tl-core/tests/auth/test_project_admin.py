"""Project administrators in core (P2-UX2-PA1): the one predicate, the resolver and agent scope
ignoring the role, the grant guards that run before any lookup, and the settings rule."""

from __future__ import annotations

import pytest
from moduleroles import P1, P2, Roles
from tl_core.auth.errors import ForbiddenError, InvalidAccountError
from tl_core.auth.module_grants import may_grant_on
from tl_core.auth.module_roles import load_role_table
from tl_core.auth.project_admin import find_person, is_project_admin
from tl_core.services.agent_scope import _explicit  # pyright: ignore[reportPrivateUsage]
from tl_core.settings.permission import (
    may_administer_project,
    may_write_layer,
    require_lock_writer,
)


@pytest.fixture
def people(roles: Roles) -> Roles:
    roles.person("pa")
    roles.person("carol")
    roles.person("bot", kind="agent")
    roles.grant("pa", P1, "*", "project_admin")
    return roles


def test_the_role_has_no_words_and_is_in_the_table() -> None:
    assert load_role_table().roles["project_admin"] == ()


def test_is_project_admin_is_exact_to_the_project_and_to_module_star(people: Roles) -> None:
    people.raw_grant("carol", P1, "documents", "project_admin")  # not module *: not an admin
    people.grant("carol", P2, "*", "viewer")
    with people.world.factory(readonly=True) as uow:
        conn = uow.conn()
        assert is_project_admin(conn, "user:pa", "P1")
        assert not is_project_admin(conn, "user:pa", "P2")
        assert not is_project_admin(conn, "user:pa", "company")
        assert not is_project_admin(conn, "user:carol", "P1")
        assert not is_project_admin(conn, "USER:PA", "P1")  # the actor, character for character
        assert not is_project_admin(conn, "agent:pa", "P1")
        assert not is_project_admin(conn, "user:nobody", "P1")


def test_a_disabled_account_is_no_project_admin(people: Roles) -> None:
    from tl_core.auth import accounts

    with people.world.factory() as uow:
        accounts.disable(uow, account_id=people.ids["pa"], by="user:ada", reason=None)
    with people.world.factory(readonly=True) as uow:
        assert not is_project_admin(uow.conn(), "user:pa", "P1")


def test_the_resolver_ignores_the_role_so_derived_roles_stay(people: Roles) -> None:
    found = people.resolve("user:pa", P1, "documents")
    assert found.source == "derived" and "user" in found.roles
    assert "project_admin" not in found.roles
    only_admin_star = people.resolve("user:pa", P1, "cost")
    assert only_admin_star.source == "derived" and "user" in only_admin_star.words


def test_the_role_never_counts_as_an_explicit_grant_for_filing(people: Roles) -> None:
    from tl_core.auth.module_roles import holder_for_actor

    with people.world.factory(readonly=True) as uow:
        holder = holder_for_actor(uow.conn(), "user:pa")
        assert _explicit(uow.conn(), holder, P1, "documents") is None


def test_may_grant_on(people: Roles) -> None:
    with people.world.factory(readonly=True) as uow:
        conn = uow.conn()
        assert may_grant_on(conn, "user:ada", "company") and may_grant_on(conn, "user:ada", P2)
        assert may_grant_on(conn, "user:pa", P1)
        assert not may_grant_on(conn, "user:pa", P2)
        assert not may_grant_on(conn, "user:pa", "company")
        assert not may_grant_on(conn, "user:carol", P1)
        assert not may_grant_on(conn, "agent:bot", P1)


def test_core_grant_by_a_project_admin_and_the_refusals(people: Roles) -> None:
    assert people.grant("carol", P1, "documents", "user", by="user:pa").changed
    assert people.revoke("carol", P1, "documents", "user", by="user:pa").changed
    for project in (P2, "company"):
        with pytest.raises(ForbiddenError):
            people.grant("carol", project, "documents", "user", by="user:pa")
    with pytest.raises(ForbiddenError):
        people.grant("bot", P1, "documents", "user", by="user:pa")
    with pytest.raises(ForbiddenError):  # authorize first: an unknown account is not a 404
        people.grant("no-such-id", P1, "documents", "user", by="user:carol")
    with pytest.raises(InvalidAccountError):
        people.grant("carol", P1, "documents", "project_admin", by="user:pa")
    assert people.grant("carol", P1, "*", "superuser", by="user:pa").changed
    assert people.grant("pa", P1, "*", "superuser", by="user:pa").changed  # self included


def test_the_settings_rule_widens_to_the_project_only_and_never_to_a_lock(people: Roles) -> None:
    with people.world.factory(readonly=True) as uow:
        conn = uow.conn()
        assert may_administer_project(conn, "user:pa", "P1", admin=False)
        assert not may_administer_project(conn, "user:pa", "P2", admin=False)
        assert may_write_layer(conn, "user:pa", "project:P1")
        assert not may_write_layer(conn, "user:pa", "project:P2")
        assert not may_write_layer(conn, "user:pa", "company")
        with pytest.raises(ForbiddenError):
            require_lock_writer(conn, "user:pa")


def test_find_a_person_is_exact_and_one_fixed_refusal(people: Roles) -> None:
    from tl_core.auth.errors import AccountNotFoundError

    with people.world.factory(readonly=True) as uow:
        conn = uow.conn()
        assert find_person(conn, "CAROL").username == "carol"
        for key in ("carol ", "car", "ca%", "bot", "nobody", "", "\x00"):
            with pytest.raises(AccountNotFoundError, match="^no such person$"):
                find_person(conn, key)
