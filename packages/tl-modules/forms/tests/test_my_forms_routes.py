"""The three read routes of distributions (P2-SITEFORMS S4): ``GET /forms/my``,
``/forms/distributions`` and ``/forms/distributions/{key}``, read by five kinds of reader.

``uma`` is asked for the form; ``rob`` and ``dora`` are not; ``ada`` is an administrator; ``bot`` is
an agent token (refused before any lookup). A caller without ``forms.view`` is made by cutting the
``read`` word out of the ``user`` role in the role table, for one test.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tl_core.auth import accounts, module_roles, sessions
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import PASSWORD, World

PROJECT = "P123"
TODAY = datetime.now(ZoneInfo("America/Toronto")).date()  # the site's day
READERS = ("uma", "rob", "dora", "ada")


class Rig:
    def __init__(self, h: Harness, world: World) -> None:
        self.h = h
        self.world = world
        self.tokens: dict[str, str] = {}
        self.keys: dict[str, str] = {}

    def get(self, who: str | None, path: str, **params: Any) -> Any:
        client = self.h.client_for(None)
        if who is not None:
            client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        return client.get(path, params={"project": PROJECT, **params})


@pytest.fixture(scope="module")
def rig(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Rig]:
    h = Harness.build(tmp_path_factory.mktemp("my-forms-walk"))
    world = World(h.target or h.db)
    world.people()
    r = Rig(h, world)
    with h.backend(False) as uow:
        bot = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        _, token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="forms",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    r.tokens = {n: sessions.sign_in(h.backend, username=n, password=PASSWORD)[1] for n in READERS}
    r.tokens["bot"] = token
    world.template(form_code="daily-prestart")
    base: dict[str, Any] = {
        "form_code": "daily-prestart",
        "cadence": "daily",
        "active_from": (TODAY - timedelta(days=1)).isoformat(),
    }
    r.keys["open"] = str(
        world.call("ada", "DistributeForm", audience=["account:uma"], heading="Open", **base).key
    )
    ended = world.call(
        "ada", "DistributeForm", audience=["account:uma"], heading="Ended",
        **{**base, "active_until": (TODAY - timedelta(days=1)).isoformat()},
    )  # fmt: skip
    r.keys["ended"] = str(ended.key)
    gone = world.call("ada", "DistributeForm", audience=["role:user"], heading="Gone", **base)
    world.call("ada", "WithdrawDistribution", distribution_id=gone.stream_id)
    r.keys["gone"] = str(gone.key)
    world.save("uma", world.rows("SELECT id FROM cur_forms_template")[0]["id"])
    yield r
    h.close()


def _same(a: Any, b: Any) -> bool:
    return (
        a.status_code == b.status_code
        and a.content == b.content
        and a.headers.get("content-type") == b.headers.get("content-type")
    )


def test_the_person_asked_sees_the_form_and_their_draft(rig: Rig) -> None:
    got = rig.get("uma", "/forms/my")
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["total"] == 2
    kinds = [(r["kind"], r["label"]) for r in body["rows"]]
    assert kinds == [("distribution", "Open"), ("draft", "Toolbox talk")]
    first = body["rows"][0]
    assert first["key"] == rig.keys["open"]
    assert first["links"]["web"].startswith("/web/forms/t/") and first["links"]["message"] is False


@pytest.mark.parametrize("who", ["rob", "dora", "ada"])
def test_a_reader_never_asked_sees_nothing_and_all_such_readers_see_the_same_bytes(
    rig: Rig, who: str
) -> None:
    got = rig.get(who, "/forms/my")
    assert got.status_code == 200
    assert got.json() == {"rows": [], "total": 0}
    assert _same(got, rig.get("rob", "/forms/my"))
    # a project nobody distributed in answers alike: nothing marks the addressed ones
    assert _same(got, rig.get(who, "/forms/my", project="P999"))


def test_paging_filters_before_it_counts(rig: Rig) -> None:
    page = rig.get("uma", "/forms/my", limit=1)
    assert [r["label"] for r in page.json()["rows"]] == ["Open"]
    assert page.json()["total"] == 2
    tail = rig.get("uma", "/forms/my", limit=1, offset=1)
    assert [r["kind"] for r in tail.json()["rows"]] == ["draft"]
    assert rig.get("uma", "/forms/my", limit=0).status_code == 422
    assert rig.get("uma", "/forms/my", offset=-1).status_code == 422


PATHS = ("/forms/my", "/forms/distributions", "/forms/distributions/P123-FDS-0001")


@pytest.mark.parametrize("path", PATHS)
def test_an_agent_token_is_refused_before_any_lookup(rig: Rig, path: str) -> None:
    refused = rig.get("bot", path)
    assert refused.status_code == 403, refused.text
    assert rig.keys["open"] not in refused.text and "Open" not in refused.text
    assert _same(refused, rig.get("bot", "/forms/templates"))


@pytest.mark.parametrize("path", PATHS)
def test_a_caller_without_forms_view_and_an_anonymous_caller_are_refused(
    rig: Rig, path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = module_roles.load_role_table()
    cut = dataclasses.replace(
        table, roles={**table.roles, "user": ("user",), "superuser": ("user", "controller")}
    )
    assert rig.get("uma", path).status_code in (200, 404)  # allowed with the shipped table
    monkeypatch.setattr(module_roles, "load_role_table", lambda path=None: cut)
    refused = rig.get("uma", path)
    assert refused.status_code == 403
    assert "forms.view" in refused.text and rig.keys["open"] not in refused.text
    monkeypatch.undo()
    assert rig.get(None, path).status_code == 401


def test_the_distribution_list_and_its_active_filter(rig: Rig) -> None:
    listed = rig.get("rob", "/forms/distributions")
    assert listed.status_code == 200
    by_heading = {r["heading"]: r for r in listed.json()["rows"]}
    assert set(by_heading) == {"Open", "Ended", "Gone"}
    assert listed.json()["total"] == 3
    assert by_heading["Open"]["audience"] == ["account:uma"]  # entries as typed
    assert by_heading["Open"]["state"] == "Active" and by_heading["Gone"]["state"] == "Withdrawn"
    live = rig.get("rob", "/forms/distributions", active="true").json()
    assert [r["heading"] for r in live["rows"]] == ["Open"] and live["total"] == 1
    over = rig.get("rob", "/forms/distributions", active="false").json()
    assert {r["heading"] for r in over["rows"]} == {"Ended", "Gone"} and over["total"] == 2
    assert rig.get("rob", "/forms/distributions", limit=1).json()["total"] == 3


def test_the_distribution_detail_by_key_and_by_id_and_one_miss(rig: Rig) -> None:
    got = rig.get("rob", f"/forms/distributions/{rig.keys['open']}")
    assert got.status_code == 200
    row = got.json()
    assert (row["key"], row["form_code"], row["version_policy"]) == (
        rig.keys["open"],
        "daily-prestart",
        "latest",
    )
    assert _same(got, rig.get("rob", f"/forms/distributions/{row['id']}"))
    missing = rig.get("rob", "/forms/distributions/P123-FDS-9999")
    assert missing.status_code == 404
    other_project = rig.get("rob", f"/forms/distributions/{rig.keys['open']}", project="P999")
    assert _same(missing, other_project)
    assert rig.keys["open"] not in missing.text
