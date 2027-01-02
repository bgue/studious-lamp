"""A null character in a request path or query is answered 422 after authentication (T3, T5).

The scaffold rig of ``test_api_scaffold`` is the ledger; the path is refused before routing, so
the routes named here need not hold a row. A literal ``%2500`` is an ordinary path, not a NUL.
"""

from __future__ import annotations

import pytest
import test_api_scaffold
from test_api_scaffold import Rig

rig = test_api_scaffold.rig

NUL_BODY = {"error": "invalid_argument", "message": "the request must not hold a null character"}
NUL_PATHS = (
    "/projects/P123%00/travelers",
    "/projects/P123%00/assignments",
    "/projects/P123%00/registers/scaffolds",
    "/records?scope=project:P123%00",
    "/records/count?scope=project:P123%00",
    "/records/lookup?scope=project:P123%00&key=K-1",
    "/records/lookup?scope=project:P123&key=K%00",
    "/feed?scope=project:P123%00",
    "/events?scope=project:P123%00",
    "/links/search?scope=project:P123%00&q=a",
    "/records?scope=project:P123&q=%00",
)


@pytest.mark.parametrize("path", NUL_PATHS)
def test_a_null_character_in_the_path_is_422_with_the_fixed_body(rig: Rig, path: str) -> None:
    response = rig.client("rob").get(path)  # rig.get would drop the query
    assert response.status_code == 422, path
    assert response.json() == NUL_BODY
    assert "P123" not in response.text  # nothing of the path is echoed back


@pytest.mark.parametrize("path", NUL_PATHS)
def test_an_unsigned_null_character_path_is_401(rig: Rig, path: str) -> None:
    assert rig.client(None).get(path).status_code == 401, path


def test_a_literal_percent_2500_is_not_refused(rig: Rig) -> None:
    # The test client decodes the URL twice (httpx, then Starlette's unquote), so ``%252500``
    # reaches the app as the text ``%00``, which is what a server gives for a URL holding ``%2500``.
    response = rig.get("rob", "/projects/P123%252500/registers/scaffolds")
    assert response.status_code != 422, response.text
    assert response.json() != NUL_BODY


def test_the_text_percent_00_in_a_query_is_not_refused(rig: Rig) -> None:
    response = rig.get("rob", "/records", scope="project:P123", q='"%00"')
    assert response.json() != NUL_BODY, response.text
