"""Entry point: ``tl-tui`` / ``python -m tl_tui`` / ``tl tui`` (brief 4).

Embedded mode (the default) opens the ledger in this process: a SQLite file or a
``postgresql://`` URL (`--db` or `TL_DB`; prefer the variable, a URL carries the password). Remote
mode talks to a running API server: ``--remote URL``. Both modes show live updates.

Both ask for a username and a password first (``tl_tui.sign_in``), unless the caller already knows
who is using it (``tl tui`` passes the session ``tl login`` made) or, remote only, a token is given
(``--token`` or the ``TL_TOKEN`` environment variable, which keeps the token out of the process
list: an agent or dev token, honoured by the server only where it allows them).
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import sys
from collections.abc import Sequence
from importlib.metadata import version as package_version
from pathlib import Path
from urllib.parse import urlsplit

from tl_adapters.backend import BackendUnavailableError, ledger_exists
from tl_adapters.db import as_target, display_target, open_uow
from tl_core.offline import NodeKindNotBuiltError, require_node_built

from tl_tui.app import TlApp
from tl_tui.embedded import DEFAULT_ACTOR, EmbeddedAuthenticator, EmbeddedClient
from tl_tui.errors import CLIENT_ERRORS
from tl_tui.labels_load import set_signed_in
from tl_tui.remote import RemoteAuthenticator, RemoteClient, server_version, sign_out
from tl_tui.sign_in import SignedIn, SignInApp
from tl_tui.version_note import app_version, version_pair_note

DEFAULT_DB = "./dev/data/tl.db"
DEFAULT_PROJECT = "P123"
DEFAULT_TYPE = "core.Record"


def build_app(
    db: str | Path,
    project: str = DEFAULT_PROJECT,
    *,
    live: bool = True,
    actor: str = DEFAULT_ACTOR,
    record_type: str = DEFAULT_TYPE,
    is_admin: bool = False,
    is_controller: bool = False,
) -> TlApp:
    """The app over the ledger ``db`` (SQLite file or Postgres URL), showing ``project`` (embedded).

    ``actor`` is shown in the header and recorded on the settings the screens change.
    ``record_type`` is the record type the grid lists: ``core.Record`` or an extension type.
    ``is_admin`` opens the accounts screen (F10) to the person using the app; ``is_controller``
    (an admin or a document controller) offers the controlling acts of the document screens.
    """
    scope = f"project:{project}"
    client = EmbeddedClient.for_target(db, actor=actor)
    return TlApp(
        client,
        scope=scope,
        record_type=record_type,
        actor=actor,
        is_admin=is_admin,
        is_controller=is_controller,
        feed=client.change_feed(scope) if live else None,
    )


def build_remote_app(
    url: str,
    token: str,
    project: str = DEFAULT_PROJECT,
    *,
    actor: str = DEFAULT_ACTOR,
    live: bool = True,
    record_type: str = DEFAULT_TYPE,
    is_admin: bool = False,
    is_controller: bool = False,
) -> TlApp:
    """The app over the API server at ``url`` using the bearer ``token`` (remote).

    ``token`` is a session token from a sign-in, or a dev or agent token. ``actor`` is only what
    the header shows: the server records the actor of the token.
    """
    scope = f"project:{project}"
    client = RemoteClient.connect(url, token)
    return TlApp(
        client.as_client(),
        scope=scope,
        record_type=record_type,
        mode="remote",
        actor=actor,
        is_admin=is_admin,
        is_controller=is_controller,
        feed=client.change_feed(scope) if live else None,
    )


def make_app(
    *,
    remote: str | None = None,
    token: str | None = None,
    db: str | Path | None = None,
    project: str | None = None,
    actor: str | None = None,
    record_type: str | None = None,
    signed_in: SignedIn | None = None,
) -> TlApp:
    """The app for the options, falling back to the environment, then to the defaults.

    ``TL_REMOTE`` and ``TL_TOKEN`` select remote mode; ``TL_TYPE`` the record type of the grid.
    ``signed_in`` (from :func:`run` or ``tl tui``) names the person: it sets the actor and, in
    remote mode, supplies the token. Raises ``ValueError`` for a remote URL without a token or a
    URL that is not http(s).
    """
    url = remote or os.environ.get("TL_REMOTE") or None
    proj = project or os.environ.get("TL_PROJECT", DEFAULT_PROJECT)
    rtype = record_type or os.environ.get("TL_TYPE") or DEFAULT_TYPE
    who = signed_in.actor if signed_in is not None else actor or DEFAULT_ACTOR
    admin = signed_in is not None and signed_in.is_admin
    controller = signed_in is not None and signed_in.is_controller
    name = signed_in.display_name if signed_in is not None else ""
    if url is None:
        app = build_app(
            db or os.environ.get("TL_DB", DEFAULT_DB),
            proj,
            actor=who,
            record_type=rtype,
            is_admin=admin,
            is_controller=controller,
        )
        set_signed_in(app.client, who, name)
        return app
    secret = (signed_in.token if signed_in is not None else None) or token
    secret = secret or os.environ.get("TL_TOKEN")
    if not secret:
        raise ValueError("remote mode needs a token: sign in, pass --token or set TL_TOKEN")
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"--remote must be an http(s) URL, got {url!r}")
    check_remote_policy(url)
    remote_app = build_remote_app(
        url, secret, proj, actor=who, record_type=rtype, is_admin=admin, is_controller=controller
    )
    if signed_in is not None:
        set_signed_in(remote_app.client, who, name)
    else:  # a bare token: ``who`` is display-only, so ask the server who the token is
        own = _own_actor(remote_app.client)
        set_signed_in(remote_app.client, own)  # empty when unknown: nobody reads as "you"
        if own:
            remote_app.actor = own
    return remote_app


def _own_actor(client: object) -> str:
    """The actor the server says the token belongs to (``GET /auth/me``), else ``""``."""
    try:
        return str(client.whoami().actor)  # type: ignore[attr-defined]
    except (*CLIENT_ERRORS, AttributeError):
        return ""


def _plain_http_host(url: str) -> str | None:
    """The host of an ``http://`` URL that is not loopback, else ``None``."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "http" or host == "localhost":
        return None
    try:
        if ipaddress.ip_address(host).is_loopback:
            return None
    except ValueError:
        pass
    return host or url


def plain_http_allowed() -> bool:
    return os.environ.get("TL_ALLOW_PLAIN_HTTP", "").strip() == "1"


def plain_http_warning(url: str) -> str | None:
    """A line for the sign-in screen when the password would cross the network unencrypted."""
    host = _plain_http_host(url)
    if host is None:
        return None
    return f"warning: {host} is plain http: your password would be sent unencrypted"


def check_remote_policy(url: str) -> None:
    """Refuse (``ValueError``) plain http to a non-loopback host unless ``TL_ALLOW_PLAIN_HTTP=1``.

    The text names the host only: never the URL (it may carry userinfo), a token or a password.
    """
    host = _plain_http_host(url)
    if host is not None and not plain_http_allowed():
        raise ValueError(
            f"refusing plain http to {host}: a password or token would cross the network "
            "unencrypted. Use an https:// URL, or set TL_ALLOW_PLAIN_HTTP=1 to accept the risk."
        )


def needs_sign_in(*, remote: str | None = None, token: str | None = None) -> bool:
    """Whether the options leave open who is using the TUI: embedded, or remote without a token."""
    if not (remote or os.environ.get("TL_REMOTE")):
        return True
    return not (token or os.environ.get("TL_TOKEN"))


def sign_in_first(*, remote: str | None = None, db: str | Path | None = None) -> SignedIn | None:
    """Show the sign-in screen; the person signed in, or ``None`` when they quit it.

    Raises ``ValueError`` for a remote URL that is not http(s) or an embedded ledger that does not
    exist (signing in would create an empty one), and ``BackendUnavailableError`` for a Postgres
    server that cannot be reached.
    """
    url = remote or os.environ.get("TL_REMOTE") or None
    if url is not None:
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"--remote must be an http(s) URL, got {url!r}")
        check_remote_policy(url)
        # The server's version is read once, before the prompt; a failure shows nothing.
        notice = version_pair_note(server_version(url), app_version())
        return SignInApp(
            RemoteAuthenticator(url),
            target=f"server {url}",
            hint=plain_http_warning(url),
            notice=notice,
        ).run()
    target = as_target(db or os.environ.get("TL_DB", DEFAULT_DB))
    where = display_target(target)
    if not ledger_exists(target):
        raise ValueError(f"no ledger at {where}; run `tl init` first")
    authenticator = EmbeddedAuthenticator.for_target(target)
    return SignInApp(authenticator, target=f"ledger {where}", hint=authenticator.demo_hint()).run()


def _require_current_subjects(db: str | Path | None) -> None:
    """``error: ...`` on stderr and exit 1, before any screen, while the ledger's stored record
    subjects are stale (ADR-0041). A missing ledger is left to the sign-in."""
    target = as_target(db or os.environ.get("TL_DB", DEFAULT_DB))
    if not ledger_exists(target):
        return
    from tl_api.startup import StartupRefused, check_record_subjects

    try:
        with open_uow(target, readonly=True) as uow:
            check_record_subjects(uow.conn())
    except StartupRefused as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None


def run(
    *,
    remote: str | None = None,
    token: str | None = None,
    db: str | Path | None = None,
    project: str | None = None,
    actor: str | None = None,
    record_type: str | None = None,
    signed_in: SignedIn | None = None,
) -> None:
    """Sign in (unless ``signed_in`` or a token says who it is), build the app, run it, release it.

    Quitting the sign-in screen ends the run without opening the ledger.

    A node kind whose replica layer is not built (``TL_NODE_KIND`` ``site`` or ``device``) is
    refused first: ``error: ...`` on stderr and exit 2, before anything is opened.
    """
    try:
        require_node_built()
    except (NodeKindNotBuiltError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
    url = remote or os.environ.get("TL_REMOTE") or None
    if url is not None and url.startswith(("http://", "https://")):
        check_remote_policy(url)  # before any prompt, token or no token
    if url is None:
        _require_current_subjects(db)  # embedded: this process is the reader's filter
    session_token: str | None = None  # a server session this call made and must end
    if signed_in is None and needs_sign_in(remote=remote, token=token):
        signed_in = sign_in_first(remote=remote, db=db)
        if signed_in is None:
            return  # the person left the sign-in screen
        session_token = signed_in.token if url is not None else None
    try:
        app = make_app(
            remote=remote,
            token=token,
            db=db,
            project=project,
            actor=actor,
            record_type=record_type,
            signed_in=signed_in,
        )
        try:
            app.run()
        finally:
            close = getattr(app.client, "close", None)
            if callable(close):
                close()
    finally:
        if url is not None and session_token is not None:
            sign_out(url, session_token)  # on every way out: the session is not left to expire


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tl-tui", description="Throughline terminal UI.")
    parser.add_argument("--remote", metavar="URL", help="API server URL (default: embedded)")
    parser.add_argument(
        "--token",
        help="dev token for --remote; prefer TL_TOKEN (command-line arguments are visible in ps)",
    )
    parser.add_argument(
        "--db", help=f"embedded: SQLite file or postgresql:// URL (TL_DB, default {DEFAULT_DB})"
    )
    parser.add_argument("--project", help=f"project id (TL_PROJECT, default {DEFAULT_PROJECT})")
    parser.add_argument("--actor", help="remote: the name the header shows")
    parser.add_argument(
        "--type", dest="record_type", help="record type of the grid (TL_TYPE, default core.Record)"
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"throughline {package_version('tl-tui')}",
    )
    ns = parser.parse_args(argv)
    try:
        run(
            remote=ns.remote,
            token=ns.token,
            db=ns.db,
            project=ns.project,
            actor=ns.actor,
            record_type=ns.record_type,
        )
    except (ValueError, BackendUnavailableError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
