"""The Locations tab of the record page: ``GET ...?tab=locations`` (P2-MOD2-T06a).

The world is the web test world. Its locator is the fake one (``TL_LOCATOR=fake``, a mapping of
holder record to hits given by the test); the models and the drawing are real, registered through
the models module's own commands, so the confidentiality of each hit is the one the route applies.
Readers are sign-ins of the web world: ``bob`` (no clearance), ``ctl`` (a document controller).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from tl_core import confidentiality as cf
from tl_core.auth import module_roles
from tl_core.auth.module_roles import require_command_access
from tl_core.locators import (
    DrawingHit,
    FakeLocator,
    LocatorUnavailable,
    ModelHit,
    use_locators,
)
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.module import COMMANDS
from tl_mod_models.notice import EXTERNAL_NOTICE

P = "/web/p/P123"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
SPEC = {c.model.__name__: c for c in COMMANDS}
SCOPE = "project:P123"
MORE = "More places exist than are shown."
NOT_SET_UP = "Locations are not set up for this project."
NONE_HERE = "This record is not placed in any model or drawing."
NOT_TO_YOU = "Locations are not available to you."
UNAVAILABLE = "Locations are not available now; try again."
HEADS = ["Kind", "Name", "Confidence", "Matched on", "Open"]


def call(world: Any, who: str, name: str, **fields: Any) -> Any:
    """A models command as ``who`` would run it: the word first, then the handler."""
    spec = SPEC[name]
    cmd = spec.model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return spec.handler(uow, cmd)


class Placed:
    """The models and the drawing the holder records hang on, by name."""

    open_doc: str
    open_model: str
    secret_doc: str
    secret_model: str
    external: str
    drawing: str
    file_id: str
    hits: dict[str, Any]


@pytest.fixture(scope="module")
def placed(world: Any) -> Placed:
    found = Placed()
    dw = DocumentsWorld(world.target, world.root / "docs")
    with cf.system_view():
        dw.register("MOD-0001")
        dw.register("MOD-0002", confidentiality="restricted")
        dw.create_revision("MOD-0001")
        dw.attach("MOD-0001", "A")
        dw.issue("MOD-0001", "A")
        rev = dw.revision("MOD-0001", "A")
        found.file_id = str(
            dw.rows("SELECT file_id FROM cur_files WHERE record_id = :r", r=rev.id)[0]["file_id"]
        )
        found.open_doc = dw.document("MOD-0001").id
        found.secret_doc = dw.document("MOD-0002").id
    found.open_model = str(
        call(world, "ctl", "RegisterModel", title="Open stored", storage="stored",
             document_id=found.open_doc).stream_id
    )  # fmt: skip
    found.secret_model = str(
        call(world, "ctl", "RegisterModel", title="Secret stored", storage="stored",
             document_id=found.secret_doc).stream_id
    )  # fmt: skip
    found.external = str(
        call(world, "ctl", "RegisterModel", title="External", storage="external",
             locator=LOCATOR).stream_id
    )  # fmt: skip
    found.drawing = f"tlf:1/d/{found.open_doc}@{rev.id}?p=2&r=0.1,0.2,0.5,0.6"
    found.hits = {
        "open": ModelHit(found.open_doc, found.open_model, f"tlf:1/m/{found.open_model}@~",
                         "Open", None, "by name"),  # fmt: skip
        "secret": ModelHit(found.secret_doc, found.secret_model,
                           f"tlf:1/m/{found.secret_model}@~", "Secret", None, "by name"),
        "external": ModelHit(found.external, found.external,
                             f"tlf:1/m/{found.external}@~", "Outside", None, "by tag"),
        "sheet": DrawingHit(found.open_doc, found.drawing, "Sheet", 0.82, "by sheet"),
        "escaped": ModelHit(found.open_doc, found.open_model, f"tlf:1/m/{found.open_model}@~",
                            "<b>x</b>", None, "by text"),  # fmt: skip
    }  # fmt: skip
    return found


@pytest.fixture
def on_fake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_LOCATOR", "fake")


def serve(mapping: dict[str, list[Any]]) -> Any:
    fake = FakeLocator.from_hits(mapping, index_as_of="2026-12-01")
    return use_locators({"fake": lambda conn: fake})


def tab_url(world: Any, key: str) -> str:
    return f"{P}/records/{world.ids[key]}?tab=locations"


def body_of(htmlkit: Any, text: str) -> Any:
    body = htmlkit.parse(text).by_id("rec-body")
    assert body is not None
    return body


def raw_body(text: str) -> str:
    """The text of the tab body as the server sent it (the markup is part of the comparison)."""
    start = text.index('<div id="rec-body"')
    return text[start : text.index("</div>", start)]


def cells(body: Any) -> list[list[str]]:
    return [[td.text() for td in tr.find_all("td")] for tr in body.find_all("tr") if tr.find("td")]


@pytest.fixture
def main_holder(world: Any, placed: Placed) -> Iterator[None]:
    """Five hits on ``open_rfi``, the record bob reads; the locator is on."""
    with serve({world.ids["open_rfi"]: list(placed.hits.values())}):
        yield


# --- the tab ------------------------------------------------------------------------------------


def test_the_tab_lists_the_readable_hits_as_one_table(
    world: Any, htmlkit: Any, on_fake: None, main_holder: None, placed: Placed
) -> None:
    response = world.web("bob").client.get(tab_url(world, "open_rfi"))
    assert response.status_code == 200
    nav = htmlkit.parse(response.text).by_id("rec-tabs")
    assert nav is not None
    current = [a.text() for a in nav.find_all("a") if "aria-current" in a.attrs]
    assert current == ["Locations"]
    body = body_of(htmlkit, response.text)
    assert [th.text() for th in body.find_all("th")] == HEADS
    rows = {r[1].split(EXTERNAL_NOTICE)[0]: r for r in cells(body)}
    assert set(rows) == {"Open", "Outside", "Sheet", "<b>x</b>"}
    assert rows["Sheet"] == ["Drawing", "Sheet", "0.82", "by sheet", "Open page"]
    assert rows["Open"] == ["Model", "Open", "—", "by name", "—"]
    assert rows["Outside"] == ["Model", "Outside" + EXTERNAL_NOTICE, "—", "by tag", "—"]
    assert rows["<b>x</b>"] == ["Model", "<b>x</b>", "—", "by text", "—"]


def test_a_drawing_with_a_stored_pdf_links_to_its_page(
    world: Any, htmlkit: Any, on_fake: None, main_holder: None, placed: Placed
) -> None:
    body = body_of(htmlkit, world.web("bob").client.get(tab_url(world, "open_rfi")).text)
    links = [a.get("href") for a in body.find_all("a")]
    assert links == [f"/web/p/P123/files/{placed.file_id}/view?page=2&box=0.1,0.2,0.5,0.6"]


def test_only_an_external_model_row_carries_the_notice(
    world: Any, htmlkit: Any, on_fake: None, main_holder: None
) -> None:
    body = body_of(htmlkit, world.web("bob").client.get(tab_url(world, "open_rfi")).text)
    notices = body.find_all("span", class_="tl-notice")
    assert [n.text() for n in notices] == [EXTERNAL_NOTICE]
    outside = [tr for tr in body.find_all("tr") if "Outside" in tr.text()]
    assert len(outside) == 1 and outside[0].find("span", class_="tl-notice") is not None


def test_a_hit_label_is_shown_as_text_not_markup(
    world: Any, on_fake: None, main_holder: None
) -> None:
    raw = world.web("bob").client.get(tab_url(world, "open_rfi")).text
    assert "&lt;b&gt;x&lt;/b&gt;" in raw
    assert "<b>x</b>" not in raw


def test_the_fragment_and_the_index_date_are_not_shown(
    world: Any, placed: Placed, on_fake: None, main_holder: None
) -> None:
    raw = raw_body(world.web("bob").client.get(tab_url(world, "open_rfi")).text)
    assert "tlf:1/" not in raw and "2026-12-01" not in raw
    assert placed.open_model not in raw


# --- confidentiality ----------------------------------------------------------------------------


def test_a_hit_on_a_document_the_viewer_may_not_read_is_absent_for_that_viewer(
    world: Any, htmlkit: Any, on_fake: None, main_holder: None
) -> None:
    bob = body_of(htmlkit, world.web("bob").client.get(tab_url(world, "open_rfi")).text)
    ctl = body_of(htmlkit, world.web("ctl").client.get(tab_url(world, "open_rfi")).text)
    assert "Secret" not in [r[1] for r in cells(bob)]
    assert "Secret" in [r[1] for r in cells(ctl)]
    assert len(cells(ctl)) == len(cells(bob)) + 1


def test_a_record_whose_every_hit_is_hidden_renders_as_one_with_no_hit(
    world: Any, placed: Placed, on_fake: None
) -> None:
    mapping = {
        world.ids["waiting"]: [placed.hits["secret"]],
        world.ids["closed"]: [],
    }
    with serve(mapping):
        bob = world.web("bob").client
        hidden = raw_body(bob.get(tab_url(world, "waiting")).text)
        empty = raw_body(bob.get(tab_url(world, "closed")).text)
    assert NONE_HERE in hidden
    assert hidden.replace(world.ids["waiting"], "<id>") == empty.replace(
        world.ids["closed"], "<id>"
    )


def test_a_hidden_record_is_the_one_404_page(world: Any, on_fake: None) -> None:
    bob = world.web("bob").client
    hidden = bob.get(f"{P}/records/{world.ids['secret_rfi']}?tab=locations")
    missing = bob.get(f"{P}/records/NOT-A-RECORD?tab=locations")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.text.replace(world.ids["secret_rfi"], "<id>") == missing.text.replace(
        "NOT-A-RECORD", "<id>"
    )


# --- states -------------------------------------------------------------------------------------


def test_a_locator_that_is_not_set_up_says_so(
    world: Any, htmlkit: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_LOCATOR", raising=False)
    body = body_of(htmlkit, world.web("bob").client.get(tab_url(world, "open_rfi")).text)
    assert body.text().strip() == NOT_SET_UP


def test_a_record_with_no_hit_says_it_is_not_placed(
    world: Any, htmlkit: Any, on_fake: None, main_holder: None
) -> None:
    body = body_of(htmlkit, world.web("bob").client.get(tab_url(world, "closed")).text)
    assert body.text().strip() == NONE_HERE
    assert body.find_all("table") == []


def test_more_than_a_page_of_hits_says_more_exist(
    world: Any, htmlkit: Any, placed: Placed, on_fake: None
) -> None:
    many = [
        ModelHit(
            placed.open_doc,
            placed.open_model,
            f"tlf:1/m/{placed.open_model}@~",
            f"M{n:02d}",
            None,
            "by name",
        )  # fmt: skip
        for n in range(21)
    ]
    with serve({world.ids["draft"]: many}):
        body = body_of(htmlkit, world.web("bob").client.get(tab_url(world, "draft")).text)
    assert len(cells(body)) == 20
    assert MORE in body.text()


def test_a_reader_without_the_models_word_is_told_so_with_no_hit_text(
    world: Any, htmlkit: Any, placed: Placed, on_fake: None, main_holder: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> Any:
        return frozenset() if holder.actor == "user:bob" else real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)
    response = world.web("bob").client.get(tab_url(world, "open_rfi"))
    assert response.status_code == 200
    body = body_of(htmlkit, response.text)
    assert body.text().strip() == NOT_TO_YOU
    assert "Outside" not in raw_body(response.text) and "Sheet" not in raw_body(response.text)


class Down:
    """A locator that is down: every read raises ``LocatorUnavailable``."""

    def locate(self, query: Any, viewer: Any, *, limit: int, cursor: str | None) -> Any:
        raise LocatorUnavailable(30)


def test_a_locator_that_is_down_says_try_again_and_names_no_cause(
    world: Any, htmlkit: Any, on_fake: None
) -> None:
    with use_locators({"fake": lambda conn: Down()}):
        response = world.web("bob").client.get(tab_url(world, "open_rfi"))
    assert response.status_code == 200
    body = body_of(htmlkit, response.text)
    assert body.text().strip() == UNAVAILABLE
    assert "30" not in raw_body(response.text) and "Retry" not in raw_body(response.text)
