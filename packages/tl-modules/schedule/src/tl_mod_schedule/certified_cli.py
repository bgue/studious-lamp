"""``tl certified`` (P2-SCH2). A stub in S2: the group loads and prints help; its verbs arrive
with their own pieces."""

from __future__ import annotations

import typer

certified_app = typer.Typer(name="certified", help="The certified schedule.", no_args_is_help=True)


@certified_app.command("_placeholder", hidden=True)
def _placeholder() -> None:
    """Nothing yet."""
