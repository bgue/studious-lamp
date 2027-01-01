"""A null character in a request path is answered 422 after authentication (T3).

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
)


@pytest.mark.parametrize("path", NUL_PATHS)
def test_a_null_character_in_the_path_is_422_with_the_fixed_body(rig: Rig, path: str) -> None:
    response = rig.get("rob", path)
    assert response.status_code == 422, path
    assert response.json() == NUL_BODY
    assert "P123" not in response.text  # nothing of the path is echoed back


@pytest.mark.parametrize("path", NUL_PATHS)
def test_an_unsigned_null_character_path_is_401(rig: Rig, path: str) -> None:
    assert rig.get(None, path).status_code == 401, path


def test_a_literal_percent_2500_is_not_refused(rig: Rig) -> None:
    # The test client decodes the URL twice (httpx, then Starlette's unquote), so ``%252500``
    # reaches the app as the text ``%00``, which is what a server gives for a URL holding ``%2500``.
    response = rig.get("rob", "/projects/P123%252500/registers/scaffolds")
    assert response.status_code != 422, response.text
    assert response.json() != NUL_BODY
