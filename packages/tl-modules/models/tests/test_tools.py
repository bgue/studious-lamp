"""The functions behind the three Models tools (P2-MOD2 S5), without the MCP transport.

Each ``*_impl`` asks the module word ``models.view`` for the server's actor before any read, reads
as the viewer the entry point set (an agent: the lowest clearance), and gives what the routes give.
The walk through the real server and its authorizer is ``packages/tl-mcp/tests/test_models_tools``.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import resolver, service, set_setting
from tl_core.viewer import pane
from tl_mcp.context import McpContext
from tl_mod_models import routes, tools, views
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.models.world import FIXTURES, LOCATOR, SCOPE, World
from tl_testkit.subjects import fill_subjects

PROJECT = "P123"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")


@pytest.fixture(autouse=True)
def schemas(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TL_LOCATOR", "xref")
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


def context(world: World, actor: str = "agent:bot") -> McpContext:
    def factory(readonly: bool = False) -> Any:
        return open_uow(world.db, readonly=readonly)

    return McpContext(
        factory=factory, actor=actor, authorize=lambda a, b, c: None, lake=cast("Any", None)
    )


def raise_record(world: World, key: str, **xref: Any) -> str:
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type="quality.PunchItem",
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    with open_uow(world.db) as uow:
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=made.stream_id,
                expected_version=made.version, pset="xref", layer="standard", values=xref,
            ),
        )  # fmt: skip
    return made.stream_id


reading = cf.use_viewer


def test_the_tool_actions_and_the_one_word() -> None:
    assert tools.MODELS_MCP_ACTIONS == {
        "mcp.get_locations",
        "mcp.list_models",
        "mcp.get_model",
        "mcp.propose_create_from_fragment",
    }
    assert tools.VIEW_WORD == "models.view"


def test_each_function_asks_the_word_before_any_read(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[dict[str, Any]] = []

    def refuse(*args: Any, **kwargs: Any) -> None:
        asked.append(kwargs)
        raise ForbiddenError("models.view needs the read access word")

    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a read ran before the word was decided")

    monkeypatch.setattr(tools, "require_word", refuse)
    for target in ("list_models", "get_model", "revisions_of", "list_scopes"):
        monkeypatch.setattr(views, target, never)
    monkeypatch.setattr(tools, "locations_for", never)
    monkeypatch.setattr(tools, "get_record", never)
    ctx = context(world)
    calls = (
        lambda: tools.get_locations_impl(
            ctx, project=PROJECT, record_key="K", kinds=None, limit=20, cursor=None
        ),
        lambda: tools.list_models_impl(ctx, project=PROJECT, status=None, storage=None, after=None),
        lambda: tools.get_model_impl(ctx, project=PROJECT, model_id="x"),
    )
    for call in calls:
        with pytest.raises(ForbiddenError, match="models.view needs the read access word"):
            call()
    assert len(asked) == 3
    for kwargs in asked:
        assert (kwargs["scope"], kwargs["module"], kwargs["word"], kwargs["what"]) == (
            f"project:{PROJECT}",
            "models",
            "read",
            "models.view",
        )


def test_a_model_row_is_the_body_the_route_gives(world: World) -> None:
    world.stored(title="Stored")
    external = world.register(title="Outside")
    with open_uow(world.db, readonly=True) as uow:
        rows = views.list_models(uow.conn(), SCOPE, viewer=CONTROLLER)
    assert len(rows) == 2
    for row in rows:
        assert tools._model_body(row) == routes._model_body(row)  # pyright: ignore[reportPrivateUsage]
    with reading(CONTROLLER):
        listed = tools.list_models_impl(
            context(world, "user:dora"), project=PROJECT, status=None, storage=None, after=None
        )
        detail = tools.get_model_impl(
            context(world, "user:dora"), project=PROJECT, model_id=external
        )
    assert [m.id for m in listed] == [r.id for r in rows]
    by_id = {m.id: m for m in listed}
    assert by_id[external].notice == EXTERNAL_NOTICE and by_id[external].locator == LOCATOR
    assert detail.model == by_id[external]
    assert [(r.seq, r.locator, r.notice) for r in detail.revisions] == [
        (1, LOCATOR, EXTERNAL_NOTICE)
    ]
    assert detail.scopes == []


def test_the_viewer_the_entry_point_set_decides_what_is_read(world: World) -> None:
    secret = world.stored(doc=world.secret_doc, title="Secret")
    open_ = world.stored(title="Open")
    ctx = context(world, "user:dora")

    def listed() -> list[str]:
        out = tools.list_models_impl(ctx, project=PROJECT, status=None, storage=None, after=None)
        return [m.id for m in out]

    with reading(cf.LOWEST):
        assert listed() == [open_]
        with pytest.raises(RecordNotFoundError, match="no such model") as hidden:
            tools.get_model_impl(ctx, project=PROJECT, model_id=secret)
        with pytest.raises(RecordNotFoundError, match="no such model") as missing:
            tools.get_model_impl(ctx, project=PROJECT, model_id=MISSING)
    assert str(hidden.value) == str(missing.value)
    with reading(CONTROLLER):
        assert listed() == [secret, open_]
        assert tools.get_model_impl(ctx, project=PROJECT, model_id=secret).model.id == secret


def test_paging_filters_and_the_page_size(world: World) -> None:
    stored = world.stored(title="A")
    external = world.register(title="B")
    ctx = context(world, "user:dora")
    with reading(CONTROLLER):

        def page(**more: Any) -> list[str]:
            args: dict[str, Any] = {"status": None, "storage": None, "after": None, **more}
            return [m.id for m in tools.list_models_impl(ctx, project=PROJECT, **args)]

        assert page(storage="external") == [external]
        assert page(storage="stored") == [stored]
        assert page(after=stored) == [external]
        assert page(status="retired") == []
    assert tools.LIST_LIMIT == 50


def test_get_locations_resolves_the_key_as_the_viewer_reads_it(world: World) -> None:
    model = world.stored(title="Plant")
    raise_record(world, "K-OPEN", kind="model", document_id=model)
    ctx = context(world)
    with reading(cf.LOWEST):
        answer = tools.get_locations_impl(
            ctx, project=PROJECT, record_key="K-OPEN", kinds=None, limit=20, cursor=None
        )
        assert [h.fragment for h in answer.hits] == [f"tlf:1/m/{model}@~"]
        assert answer.offered is True
        errors: list[str] = []
        hidden_key = str(
            world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=world.secret_doc)
        )
        for key in ("NO-SUCH", hidden_key):
            with pytest.raises(RecordNotFoundError) as caught:
                tools.get_locations_impl(
                    ctx, project=PROJECT, record_key=key, kinds=None, limit=20, cursor=None
                )
            errors.append(str(caught.value))
    assert errors[0] == errors[1] == "no record with that key"


def test_no_person_so_no_pane_even_when_the_pane_is_on(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = resolver.value_of
    product = "https://app.example.com"
    monkeypatch.setattr(
        pane,
        "value_of",
        lambda conn, key, **kw: product if key == pane.KEY_PRODUCT else real(conn, key, **kw),
    )
    resolve = resolver.resolve  # the write check reads the web address through the service
    monkeypatch.setattr(
        service,
        "resolve",
        lambda conn, key, **kw: (
            SimpleNamespace(value=product) if key == pane.KEY_PRODUCT else resolve(conn, key, **kw)
        ),
    )
    for key, value, layer in (
        ("viewer.origin", "https://viewer.example.org", "company"),
        ("viewer.pane.allowed", True, "company"),
        ("viewer.pane.enabled", True, "project:P123"),
    ):
        with open_uow(world.db) as uow:
            set_setting(
                uow, key=key, layer=layer, value=value, actor="system:test", source="test",
                reason="test", accept_risk=True,
            )  # fmt: skip
    model = world.stored(title="Plant")
    raise_record(world, "K-OPEN", kind="model", document_id=model)
    with reading(cf.LOWEST):
        (hit,) = tools.get_locations_impl(
            context(world), project=PROJECT, record_key="K-OPEN", kinds=None, limit=20, cursor=None
        ).hits
    assert hit.open.kind == "none"
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE key = :k", k="K-OPEN") == 1
