"""The scan card of a register item (P2-REGISTER-T10; contract ``tl_core.qr.types``).

The items are made by the register commands from the piping pack of the demo, published and adopted
through the schema registry, so the type labels, properties, code lists and units are real.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import event
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.queries import find_account
from tl_core.qr.registry import load_scan_cards
from tl_core.qr.types import MAX_TITLE_CHARS, MAX_VALUE_CHARS, SCAN_CARD_ENTRY_POINT, ScanCard
from tl_core.settings import resolver
from tl_core.util import new_ulid
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode
from tl_mod_qr.resolve import resolve, view_word_held
from tl_mod_schemareg import analysis
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg.scan_card import UNIT_LABELS, provider
from tl_mod_techreg.testing import ItemWorld
from tl_testkit.contract.scan_card_harness import check_scan_card_contract
from tl_testkit.quality.punch_world import PASSWORD, SCOPE
from tl_tui.text import UNIT_LABELS as TUI_UNIT_LABELS

REPO = Path(__file__).resolve().parents[4]
NAME = "co.acme.techreg.piping"
PACK = f"{NAME}@1.0.0"
PACK_FILE = REPO / "dev" / "seed" / "demo_project" / "data" / f"{PACK}.yaml"
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
OWN = "http://127.0.0.1"
BASE = "https://tl.example.com"

LOW = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CLEARED = cf.Viewer(actor="user:dora", level=1, account="user:dora")
ADMINV = cf.Viewer(actor="user:ada", level=1, account="user:ada")
#: The readers of the confidentiality walk who may not read a restricted item.
LOWS = {
    "user": LOW,
    "controller": cf.Viewer(actor="user:con", level=0, account="user:con"),
    "agent": cf.Viewer(actor="agent:bot", level=0, account=""),
    "nobody": cf.LOWEST,
}

PEOPLE_LOWS = {name: viewer for name, viewer in LOWS.items() if name != "agent"}

WELD_VALUES = {
    "size_in": 6,
    "schedule": "40",
    "weld_type": "BW",
    "shop_or_field": "field",
    "pwht_required": False,
}


@dataclass
class Rig:
    world: ItemWorld
    target: DbTarget
    line: str
    iso: str
    weld: str
    registry: RegistryWorld

    def make(self, item_type: str, parent: str | None, **fields: Any) -> str:
        made = self.world.create("uma", item_type=item_type, pack=PACK, parent_id=parent, **fields)
        return str(made.stream_id)

    def key(self, item: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))

    def card(self, item: str, viewer: cf.Viewer = LOW) -> ScanCard | None:
        with open_uow(self.target, readonly=True) as uow:
            return provider().card(uow.conn(), item, viewer, NOW)

    def shown(self, item: str, viewer: cf.Viewer = LOW) -> ScanCard:
        card = self.card(item, viewer)
        assert card is not None
        return card

    def lines(self, item: str, viewer: cf.Viewer = LOW) -> list[tuple[str, str]]:
        return [(line.label, line.value) for line in self.shown(item, viewer).lines]

    def supersede(self, item: str, key: str | None = None) -> str:
        """The id of the successor. A weld numbers its own items: give it no key."""
        self.world.run("ada", "SupersedeItem", item=item, key=key, reason="Key change")
        return str(self.world.item_row(item)["superseded_by"])


def _adopt(registry: RegistryWorld, content: str, version: str) -> None:
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
    with open_uow(registry.db, readonly=True) as uow:
        report, _before, _after = analysis.project_impact(uow.conn(), "P123", NAME, version)
    registry.do(
        AdoptSchemaPackage, ADMIN, project="P123", package=NAME, version=version,
        impact_sha256=report.digest,
    )  # fmt: skip


@contextmanager
def _adopted(target: DbTarget) -> Iterator[RegistryWorld]:
    registry = RegistryWorld(target)
    with registry.installed():
        _adopt(registry, PACK_FILE.read_text("utf-8"), "1.0.0")
        yield registry


@pytest.fixture
def rig(new_db: Callable[[], DbTarget]) -> Iterator[Rig]:
    target = new_db()
    create_schema(target)
    with _adopted(target) as registry:
        world = ItemWorld(target)
        world.people()
        made = Rig(world, target, "", "", "", registry)
        made.line = made.make(
            "piping.line",
            None,
            key="6-P-200",
            values={"piping_line": {"class": "A1A", "size": 6, "service": "Crude feed"}},
        )
        made.iso = made.make("piping.iso", made.line, key="ISO-1", revision="C")
        made.weld = made.make("piping.weld", made.iso, revision="D", values={"weld": WELD_VALUES})
        yield made


# --- the contract and the registration ----------------------------------------------------------


def test_the_provider_keeps_the_contract(rig: Rig) -> None:
    values = {"piping_line": {"class": "A1A"}}
    hidden = rig.make("piping.line", None, key="HID-1", values=values)
    rig.world.set_class(hidden, "restricted")
    with open_uow(rig.target, readonly=True) as uow:
        card = check_scan_card_contract(
            provider(),
            uow.conn(),
            visible_id=rig.weld,
            hidden_id=hidden,
            privileged=CLEARED,
            now=NOW,
        )
    assert card.record_type == "techreg.Item" and card.key == rig.key(rig.weld)


def test_the_entry_point_names_the_provider() -> None:
    [point] = [p for p in entry_points(group=SCAN_CARD_ENTRY_POINT) if p.name == "techreg_item"]
    assert point.value == "tl_mod_techreg.scan_card:provider"
    found = load_scan_cards([point])["techreg.Item"]
    assert found.view_word == "techreg.view"


# --- the states ---------------------------------------------------------------------------------


def _banner(card: ScanCard) -> tuple[str, str]:
    return card.banner, card.tone


def test_an_active_item(rig: Rig) -> None:
    card = rig.shown(rig.weld)
    assert _banner(card) == ("ACTIVE", "neutral")
    assert card.title == f"Weld {rig.key(rig.weld)}"
    assert card.as_of == NOW and card.valid_until is None
    assert card.open_path == f"/web/p/P123/records/{rig.weld}"


def test_a_superseded_item(rig: Rig) -> None:
    rig.supersede(rig.iso, "ISO-2")
    assert _banner(rig.shown(rig.iso)) == ("SUPERSEDED - do not use", "stop")


def test_a_void_item_still_answers_with_the_stop_card(rig: Rig) -> None:
    rig.world.run("ada", "VoidItem", item=rig.weld, reason="Entered twice")
    assert _banner(rig.shown(rig.weld)) == ("VOID - do not use", "stop")


def test_a_record_with_the_voided_flag_has_no_card(rig: Rig) -> None:
    rig.world.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=rig.weld)
    assert rig.card(rig.weld) is None


def _due(rig: Rig, item: str) -> None:
    rig.world.run_sql("UPDATE cur_techreg_item SET reconfig_due = :d WHERE id = :i", d=True, i=item)


def test_an_active_item_with_reconfiguration_due(rig: Rig) -> None:
    _due(rig, rig.weld)
    assert _banner(rig.shown(rig.weld)) == ("CHANGED - check before work", "caution")


def test_a_void_or_superseded_item_stops_even_with_reconfiguration_due(rig: Rig) -> None:
    _due(rig, rig.weld)
    rig.world.run("ada", "VoidItem", item=rig.weld, reason="Entered twice")
    assert rig.shown(rig.weld).tone == "stop"
    _due(rig, rig.iso)
    rig.supersede(rig.iso, "ISO-2")
    assert rig.shown(rig.iso).tone == "stop"


def test_an_unknown_state_is_not_valid(rig: Rig) -> None:
    rig.world.run_sql("UPDATE cur_core_record SET status = 'Archived' WHERE id = :i", i=rig.weld)
    assert _banner(rig.shown(rig.weld)) == ("NOT VALID", "stop")


# --- the lines ----------------------------------------------------------------------------------


def test_the_lines_of_a_line(rig: Rig) -> None:
    assert rig.lines(rig.line) == [
        ("Credit", "1 count"),
        ("Piping class", "A1A"),
        ("Line size", "6 in"),
        ("Service", "Crude feed"),
    ]


def test_the_lines_of_a_weld_are_cut_to_eight_in_the_order_of_the_card(rig: Rig) -> None:
    assert rig.lines(rig.weld) == [
        ("Revision", "D"),
        ("Under", "ISO-1"),
        ("Credit", "6 inch-dia"),
        ("Weld size", "6 in"),
        ("Pipe schedule", "40"),
        ("Weld type", "Butt weld"),
        ("Shop or field", "Field"),
        ("Heat treatment required", "No"),
    ]
    new = rig.supersede(rig.weld)
    lines = rig.lines(rig.weld)  # nine lines: the last property is cut off
    assert lines[:4] == [
        ("Revision", "D"),
        ("Under", "ISO-1"),
        ("Superseded by", rig.key(new)),
        ("Credit", "6 inch-dia"),
    ]
    assert len(lines) == 8 and lines[-1] == ("Shop or field", "Field")


def test_a_true_bool_reads_yes_and_an_unlisted_code_as_itself(rig: Rig) -> None:
    rig.world.run_sql(
        "UPDATE cur_core_record SET psets_json = :p WHERE id = :i",
        p='{"weld": {"weld_type": "ODD", "pwht_required": true}}',
        i=rig.weld,
    )
    assert rig.lines(rig.weld)[3:] == [("Weld type", "ODD"), ("Heat treatment required", "Yes")]


def test_what_is_empty_is_left_out(rig: Rig) -> None:
    bare = rig.make("piping.iso", rig.line, key="ISO-BARE")
    assert rig.lines(bare) == [("Under", "6-P-200"), ("Credit", "1 count")]
    rig.world.run_sql(
        "UPDATE cur_techreg_item SET credit_qty = NULL, parent_id = NULL WHERE id = :i", i=bare
    )
    assert rig.lines(bare) == []
    rig.world.run_sql(
        "UPDATE cur_techreg_item SET credit_qty = '2', credit_unit = NULL, revision = '' "
        "WHERE id = :i",
        i=bare,
    )
    assert rig.lines(bare) == [("Credit", "2")]


def test_a_pack_that_cannot_be_read_gives_the_type_code_and_no_properties(rig: Rig) -> None:
    rig.world.run_sql(
        "UPDATE cur_techreg_item SET pack = :p WHERE id = :i", p="co.acme.nothing@1.0.0", i=rig.weld
    )
    assert rig.shown(rig.weld).title == f"piping.weld {rig.key(rig.weld)}"
    assert [label for label, _ in rig.lines(rig.weld)] == ["Revision", "Under", "Credit"]


def _second_version(rig: Rig, *, drop: str | None = None) -> None:
    """Adopt ``@1.1.0`` of the piping pack: the weld relabelled, or the type ``drop`` gone."""
    doc = yaml.safe_load(PACK_FILE.read_text("utf-8"))
    doc["version"] = "1.1.0"
    for item in doc["techreg.item_types"]:
        if item["key"] == "piping.weld":
            item["label"] = "Weld joint"
    doc["techreg.item_types"] = [i for i in doc["techreg.item_types"] if i["key"] != drop]
    _adopt(rig.registry, yaml.safe_dump(doc, sort_keys=False), "1.1.0")


def test_an_item_of_an_earlier_version_reads_the_version_in_force(rig: Rig) -> None:
    before = rig.lines(rig.weld)
    _second_version(rig)
    assert rig.shown(rig.weld).title == f"Weld joint {rig.key(rig.weld)}"
    assert rig.lines(rig.weld) == before


def test_a_type_the_version_in_force_dropped_shows_its_code_and_says_where_to_look(
    rig: Rig,
) -> None:
    _second_version(rig, drop="piping.weld")
    assert rig.shown(rig.weld).title == f"piping.weld {rig.key(rig.weld)}"
    assert rig.lines(rig.weld) == [
        ("Revision", "D"),
        ("Under", "ISO-1"),
        ("Credit", "6 inch-dia"),
        ("Data", "see the item page"),
    ]


def test_the_credit_unit_has_the_label_of_the_values(rig: Rig) -> None:
    rig.world.run_sql(
        "UPDATE cur_techreg_item SET credit_unit = '[ft_i]' WHERE id = :i", i=rig.weld
    )
    assert ("Credit", "6 ft") in rig.lines(rig.weld)


def test_the_unit_labels_are_those_of_the_other_screens() -> None:
    assert UNIT_LABELS == TUI_UNIT_LABELS


def test_long_values_are_cut_to_the_limits(rig: Rig) -> None:
    rig.world.run_sql("UPDATE cur_core_record SET key = :k WHERE id = :i", k="K" * 300, i=rig.iso)
    rig.world.run_sql(
        "UPDATE cur_core_record SET psets_json = :p WHERE id = :i",
        p='{"weld": {"schedule": "' + "s" * 300 + '", "size_in": null, "weld_type": ["BW", "SW"]}}',
        i=rig.weld,
    )
    rig.world.run_sql(
        "UPDATE cur_techreg_item SET revision = :r WHERE id = :i", r="r" * 300, i=rig.weld
    )
    lines = dict(rig.lines(rig.weld))
    assert lines["Revision"] == "r" * MAX_VALUE_CHARS
    assert lines["Under"] == "K" * MAX_VALUE_CHARS
    assert lines["Pipe schedule"] == "s" * MAX_VALUE_CHARS
    assert lines["Weld type"] == "Butt weld, Socket weld"
    assert "Weld size" not in lines
    title = rig.shown(rig.iso).title
    assert len(title) == MAX_TITLE_CHARS and title.startswith("Isometric KKK")


def test_a_card_takes_few_and_small_statements(rig: Rig) -> None:
    rig.supersede(rig.weld)
    statements: list[str] = []

    def listener(_c: object, _cur: object, statement: str, *_a: object) -> None:
        statements.append(statement)

    with open_uow(rig.target, readonly=True) as uow:
        conn = uow.conn()
        event.listen(conn, "before_cursor_execute", listener)
        try:
            assert provider().card(conn, rig.weld, LOW, NOW) is not None
        finally:
            event.remove(conn, "before_cursor_execute", listener)
    assert 0 < len(statements) <= 6
    assert max(len(s) for s in statements) <= 20_000


# --- hidden items -------------------------------------------------------------------------------


def test_a_hidden_item_answers_as_a_missing_one(rig: Rig) -> None:
    rig.world.set_class(rig.weld, "restricted")
    for name, viewer in LOWS.items():
        assert rig.card(rig.weld, viewer) is None, name
        assert rig.card(new_ulid(), viewer) is None, name
    for viewer in (CLEARED, ADMINV):
        assert rig.shown(rig.weld, viewer).banner == "ACTIVE"


def test_a_hidden_parent_leaves_no_line(rig: Rig) -> None:
    rig.world.set_class(rig.iso, "restricted")
    for name, viewer in PEOPLE_LOWS.items():
        card = rig.shown(rig.weld, viewer)
        # (the weld's own key is made from the parent's: only the lines are looked at)
        assert "ISO-1" not in [line.value for line in card.lines], name
        assert "Under" not in [line.label for line in card.lines], name
    assert rig.card(rig.weld, LOWS["agent"]) is None
    for viewer in (CLEARED, ADMINV):
        assert ("Under", "ISO-1") in rig.lines(rig.weld, viewer)
    # nothing tells it apart from an item with no parent
    hidden = rig.shown(rig.weld)
    rig.world.run_sql("UPDATE cur_techreg_item SET parent_id = NULL WHERE id = :i", i=rig.weld)
    assert rig.shown(rig.weld) == hidden


def test_a_hidden_successor_leaves_no_line_and_the_stop_banner(rig: Rig) -> None:
    new = rig.supersede(rig.weld)
    secret = rig.key(new)
    rig.world.set_class(new, "restricted")
    for name, viewer in PEOPLE_LOWS.items():
        card = rig.shown(rig.weld, viewer)
        assert _banner(card) == ("SUPERSEDED - do not use", "stop"), name
        assert secret not in card.model_dump_json(), name
        assert "Superseded by" not in [line.label for line in card.lines], name
    assert rig.card(rig.weld, LOWS["agent"]) is None
    for viewer in (CLEARED, ADMINV):
        assert ("Superseded by", secret) in rig.lines(rig.weld, viewer)


# --- a code on an item, by API and web ----------------------------------------------------------


@pytest.fixture
def base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:
        return BASE if key == service.BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr(service, "value_of", value_of)


def _code(rig: Rig, item: str) -> str:
    cmd = IssueScanCode(actor="user:dora", source="test", scope=SCOPE, target_id=item)
    with open_uow(rig.target) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            return service.issue(uow, cmd).code


@pytest.fixture
def signed_in(rig: Rig, tmp_path: Path) -> Iterator[Callable[[str], TestClient]]:
    factory = open_backend(rig.target)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=rig.target, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))

    def person(name: str) -> TestClient:
        client = TestClient(app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        cookie = answer.headers["set-cookie"].split(";")[0]
        client.headers["Cookie"] = cookie
        client.headers["Authorization"] = f"Bearer {cookie.partition('=')[2]}"
        return client

    try:
        yield person
    finally:
        factory.close()


def test_a_code_on_an_item_resolves_to_its_card_by_api_and_web(
    rig: Rig, base_url: None, signed_in: Callable[[str], TestClient]
) -> None:
    code = _code(rig, rig.weld)
    client = signed_in("uma")
    got = client.get(f"/qr/resolve/{code}")
    assert got.status_code == 200, got.text
    assert got.json()["record_type"] == "techreg.Item"
    assert got.json()["banner"] == "ACTIVE" and got.json()["key"] == rig.key(rig.weld)
    page = client.get(f"/web/q/{code}")
    assert page.status_code == 200
    assert "ACTIVE" in page.text and "Butt weld" in page.text and "Weld " in page.text
    assert len(page.content) < 20_000
    opened = got.json()["open_path"]
    assert opened in page.text and client.get(opened).status_code == 200


def test_a_code_on_a_hidden_item_answers_as_an_unknown_code(
    rig: Rig, base_url: None, signed_in: Callable[[str], TestClient]
) -> None:
    rig.world.set_class(rig.weld, "restricted")
    code = _code(rig, rig.weld)
    unknown = "Z" * 16
    client = signed_in("uma")
    for path in ("/qr/resolve/", "/web/q/"):
        hidden, missing = client.get(path + code), client.get(path + unknown)
        assert hidden.status_code == missing.status_code == 404, path
        assert hidden.content == missing.content, path
    cleared = signed_in("dora")
    assert cleared.get(f"/qr/resolve/{code}").status_code == 200


# --- agents -------------------------------------------------------------------------------------


def _agent(rig: Rig) -> str:
    """The token of an agent that holds ``techreg.view`` (the viewer role)."""
    with open_uow(rig.target) as uow:
        accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent",
            roles=["user"], password=None, by="svc:test",
        )  # fmt: skip
    rig.world._grant("bot", "techreg", "viewer")  # pyright: ignore[reportPrivateUsage]
    with open_uow(rig.target) as uow:
        bot = find_account(uow.conn(), username="bot")
        assert bot is not None
        _, token = accounts.issue_agent_token(
            uow, account_id=bot.account_id, label="test", expires_at=None, by="svc:test"
        )
    return token


def test_an_agent_that_holds_the_view_word_has_no_card(rig: Rig, base_url: None) -> None:
    _agent(rig)
    code = _code(rig, rig.weld)
    agent = cf.Viewer(actor="agent:bot", level=0, account="")
    with open_uow(rig.target, readonly=True) as uow:
        conn = uow.conn()
        assert view_word_held(conn, agent.actor, "techreg.view", SCOPE)
        assert rig.card(rig.weld, agent) is None
        assert resolve(conn, code, agent, NOW) is None
        card = resolve(conn, code, LOW, NOW)
    assert card is not None and card.key == rig.key(rig.weld)


def test_an_agent_gets_the_answer_of_an_unknown_code_by_api_and_web(
    rig: Rig, base_url: None, signed_in: Callable[[str], TestClient]
) -> None:
    token = _agent(rig)
    code = _code(rig, rig.weld)
    person = signed_in("uma")
    agent = TestClient(person.app, base_url=OWN, follow_redirects=False)
    agent.headers["Authorization"] = f"Bearer {token}"
    for path in ("/qr/resolve/", "/web/q/"):
        known, unknown = agent.get(path + code), agent.get(path + "Z" * 16)
        assert known.status_code == unknown.status_code >= 400, path
        assert known.content == unknown.content, path
        assert person.get(path + code).status_code == 200, path
