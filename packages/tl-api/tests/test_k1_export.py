"""The export mode and word of a register (P2-KIT-K1) on the route, the HTTP client and the
embedded client, over the ledger of ``test_api_scaffold``. ``sue`` holds every word,
``uma`` is a plain user, ``vera`` only views, ``rob`` holds no grant, ``dora`` reads restricted
records and ``bot`` is an agent.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
import test_api_scaffold
from test_api_scaffold import Rig
from tl_api.client import ApiClient
from tl_api.errors import ApiError
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import load_modules, use_modules
from tl_tui.embedded import EmbeddedClient

rig = test_api_scaffold.rig  # its ledger, a new one for this file
PEOPLE = ("sue", "uma", "vera", "rob", "dora", "bot")
ROOT = "/projects/P123/registers"
EXPORT = f"{ROOT}/scaffolds/export"
UNKNOWN = f"{ROOT}/nothing/export"
#: A controller's word: ``sue`` and the document controller ``dora`` hold it.
WORD = "scaffold.tag.green"
HOLDERS = ("sue", "dora")


@contextmanager
def scaffold_register(**changes: Any) -> Iterator[None]:
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            spec = replace(spec, kit=replace(spec.kit, records=(replace(first, **changes), *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


def answer(rig: Rig, who: str, path: str, **params: Any) -> tuple[int, bytes]:
    response = rig.get(who, path, **params)
    return response.status_code, response.content


def refusal(call: Callable[[], Any]) -> tuple[str, str, str]:
    with pytest.raises(Exception) as raised:
        call()
    error = raised.value
    return type(error).__name__, str(error), getattr(error, "error", "")


@pytest.mark.parametrize("mode", ["cli", "none"])
@pytest.mark.parametrize("who", PEOPLE)
def test_an_export_that_is_off_answers_as_an_unknown_slug(rig: Rig, mode: str, who: str) -> None:
    with scaffold_register(export=mode):
        for params in ({}, {"format": "xml"}, {"list": "nope"}, {"filter": "no:1"}):
            found = answer(rig, who, EXPORT, **params)
            assert found == answer(rig, who, UNKNOWN, **params), params
            assert found[0] == 404 and b"register_not_found" in found[1]


@pytest.mark.parametrize("mode", ["cli", "none"])
def test_an_export_that_is_off_is_off_before_any_word(rig: Rig, mode: str) -> None:
    """A register nobody here may view gives the same answer, and the list is as before."""
    before = rig.ok("sue", f"{ROOT}/scaffolds")
    with scaffold_register(export=mode):
        assert rig.ok("sue", f"{ROOT}/scaffolds") == before
    with scaffold_register(export=mode, view_word=WORD):
        assert answer(rig, "rob", EXPORT) == answer(rig, "rob", UNKNOWN)
        assert rig.get("rob", f"{ROOT}/scaffolds").status_code == 403


@pytest.mark.parametrize("who", PEOPLE)
def test_the_export_word_is_asked_beside_the_view_word(rig: Rig, who: str) -> None:
    with scaffold_register(export_word=WORD, agent_read=True):
        assert rig.get(who, f"{ROOT}/scaffolds").status_code == 200
        response = rig.get(who, EXPORT)
    if who in HOLDERS:
        assert response.status_code == 200 and response.text.startswith("key,")
    else:
        assert response.status_code == 403, response.text
        assert f"{WORD} needs the controller access word for scaffold" in response.text


def test_the_view_word_is_still_needed_beside_the_export_word(rig: Rig) -> None:
    with scaffold_register(view_word=WORD, export_word="scaffold.view"):
        response = rig.get("uma", EXPORT)
        assert response.status_code == 403 and WORD in response.text
        assert rig.get("sue", EXPORT).status_code == 200


def test_both_clients_answer_as_the_route_does(rig: Rig) -> None:
    for who in ("sue", "uma", "rob"):
        api = ApiClient("http://testserver", rig.s.tokens[who], http=rig.h.client_for(None))
        embedded = EmbeddedClient(rig.h.backend, actor=f"user:{who}")

        def export(client: Any, slug: str = "scaffolds") -> Any:
            return client.export_register("P123", slug, fmt="csv")

        for client in (api, embedded):
            unknown = refusal(lambda c=client: export(c, "nothing"))
            for mode in ("cli", "none"):
                with scaffold_register(export=mode):
                    assert refusal(lambda c=client: export(c)) == unknown, (who, mode)
            with scaffold_register(export_word=WORD):
                if who == "sue":
                    assert export(client).startswith("key,")
                else:
                    with pytest.raises(ForbiddenError, match=WORD):
                        export(client)
        with pytest.raises(ApiError, match="no such register"), scaffold_register(export="cli"):
            export(api)
