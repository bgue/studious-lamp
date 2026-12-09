"""The rules for the viewer's origin (ADR-0033 decision 5), pure and shared.

``check_viewer_origin`` is called by the settings write check and, at mount, by the web client:
one function, so what is refused when it is saved is refused when it is mounted. It returns a fixed
refusal text or ``None``; the text never echoes the value.

The viewer is untrusted content in a frame that keeps its real origin (``allow-same-origin``), which
is safe only because that origin is never ours. So the origin must be exactly ``https://host`` or
``https://host:port`` (lower case, no default port, no path, query, fragment, user name or trailing
slash), must not be the product's own origin, must not share its registrable domain, and must not
be a shared path-style host (``SHARED_PATH_HOSTS``). The registrable domain comes from the pinned
public suffix list in ``data/`` (see ``PSL.md``), read once at first use. Two development
exceptions, ``dev`` only: ``http://localhost`` and ``http://127.0.0.1`` (with or without a port)
and an IP address.

An empty value means "no viewer" and is always valid (it is how the setting is cleared).
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from functools import cache
from importlib import resources

REFUSE_SHAPE = (
    "The viewer address must be https://host or https://host:port in lower case, with no path, "
    "query, fragment, user name, trailing slash or default port."
)
REFUSE_IP = "The viewer address must be a host name, not an IP address."
REFUSE_NO_PRODUCT = "Set the web address first (api.public_base_url), then the viewer address."
REFUSE_SAME_ORIGIN = "The viewer address must not be this product's own address."
REFUSE_SAME_DOMAIN = "The viewer must be on a different domain from this product, not a sibling."
REFUSE_NO_DOMAIN = "The viewer address needs a host name on a registrable domain."
REFUSE_SHARED_HOST = (
    "The viewer needs a host only its owner serves, not a shared storage or CDN host that "
    "serves many tenants by path."
)

# Hosts where many tenants share one origin by path; the public suffix list does not cover them
# (it names a tenant-per-subdomain suffix, never a path-style host). Each is refused with every
# subdomain. ``s3.amazonaws.com``, ``blob.core.windows.net``, ``r2.dev``, ``web.app`` and
# ``firebaseapp.com`` are already public suffixes (a tenant gets its own subdomain), so they are
# not repeated here; ``githubusercontent.com`` is, but its subdomains (``raw.``, ``avatars.``)
# are shared hosts, so it is.
SHARED_PATH_HOSTS = frozenset(
    {
        "storage.googleapis.com",
        "raw.githubusercontent.com",
        "githubusercontent.com",
        "cdn.jsdelivr.net",
        "unpkg.com",
        "cdnjs.cloudflare.com",
    }
)

DEV_HOSTS = frozenset({"localhost", "127.0.0.1"})

_ORIGIN = re.compile(r"(https?)://([a-z0-9.-]{1,253})(?::([0-9]{1,5}))?")
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_NUMERIC_LAST = re.compile(r"[0-9]+|0x[0-9a-f]*")
_DEFAULT_PORT = {"https": 443, "http": 80}
_DATA = "data/public_suffix_list.dat"


@dataclass(frozen=True)
class Parts:
    scheme: str
    host: str
    port: int | None
    ip: bool


def parse_origin(value: str) -> Parts | None:
    """The scheme, host and port of an address that is exactly an origin, else ``None``."""
    found = _ORIGIN.fullmatch(value)
    if found is None:
        return None
    scheme, host, raw_port = found.groups()
    port: int | None = None
    if raw_port is not None:
        if raw_port.startswith("0"):
            return None
        port = int(raw_port)
        if port > 65535 or port == _DEFAULT_PORT[scheme]:
            return None  # an explicit default port is never what the browser reports
    labels = host.split(".")
    if not all(_LABEL.fullmatch(label) for label in labels):
        return None
    ip = False
    if _NUMERIC_LAST.fullmatch(labels[-1]):  # a browser reads such a host as an IPv4 address
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            return None
        ip = True
    return Parts(scheme, host, port, ip)


# --- the public suffix list ----------------------------------------------------------------


@dataclass(frozen=True)
class SuffixRules:
    plain: frozenset[str]
    wildcard: frozenset[str]  # the part after ``*.``
    exception: frozenset[str]  # the part after ``!``


def _ascii(rule: str) -> str | None:
    if rule.isascii():
        return rule
    try:
        return rule.encode("idna").decode("ascii")
    except UnicodeError:
        return None


@cache
def suffix_rules() -> SuffixRules:
    """The list in ``data/``, read once (both the ICANN and the private sections, as a browser)."""
    text = resources.files("tl_core.viewer").joinpath(_DATA).read_text(encoding="utf-8")
    plain: set[str] = set()
    wildcard: set[str] = set()
    exception: set[str] = set()
    for line in text.splitlines():
        rule = line.strip().split(None, 1)[0] if line.strip() else ""
        if not rule or rule.startswith("//"):
            continue
        kind = "x" if rule.startswith("!") else "w" if rule.startswith("*.") else "p"
        name = _ascii(rule[1:] if kind == "x" else rule[2:] if kind == "w" else rule)
        if name is None:
            continue
        {"x": exception, "w": wildcard, "p": plain}[kind].add(name.lower())
    return SuffixRules(frozenset(plain), frozenset(wildcard), frozenset(exception))


def public_suffix_labels(labels: list[str]) -> int:
    """How many trailing labels of ``labels`` are the public suffix (the list's own algorithm)."""
    rules = suffix_rules()
    count = len(labels)
    best = 1  # the default rule ``*``: an unknown suffix is one label
    for start in range(count):
        tail = ".".join(labels[start:])
        if tail in rules.exception:
            return count - start - 1  # an exception rule wins over every other
        size = count - start
        if tail in rules.plain or (
            start + 1 < count and ".".join(labels[start + 1 :]) in rules.wildcard
        ):
            best = max(best, size)
    return best


def registrable_domain(host: str) -> str | None:
    """The registrable domain of a host name (public suffix plus one label), or ``None`` when the
    host is itself a public suffix or has too few labels. An IP address has none."""
    labels = host.lower().rstrip(".").split(".")
    if not host or any(not label for label in labels):
        return None
    size = public_suffix_labels(labels)
    if len(labels) <= size:
        return None
    return ".".join(labels[-(size + 1) :])


# --- the check ------------------------------------------------------------------------------


def check_viewer_origin(value: str, *, product_origin: str, dev: bool) -> str | None:
    """A fixed refusal text for ``value``, or ``None`` when it may be the viewer origin.

    ``product_origin`` is ``api.public_base_url``; outside ``dev`` an empty one is a refusal (fail
    closed: with no product address there is nothing to be different from).
    """
    if value == "":
        return None
    parts = parse_origin(value)
    if parts is None:
        return REFUSE_SHAPE
    if parts.scheme == "http" and not (dev and parts.host in DEV_HOSTS):
        return REFUSE_SHAPE
    if parts.ip and not dev:
        return REFUSE_IP
    if any(parts.host == h or parts.host.endswith("." + h) for h in SHARED_PATH_HOSTS):
        return REFUSE_SHARED_HOST
    product = parse_origin(product_origin) if product_origin else None
    if product is None and not dev:
        return REFUSE_NO_PRODUCT
    if product is not None and (parts.scheme, parts.host, parts.port) == (
        product.scheme,
        product.host,
        product.port,
    ):
        return REFUSE_SAME_ORIGIN
    if dev and (parts.ip or parts.host == "localhost"):
        return None  # no registrable domain to compare
    mine = registrable_domain(parts.host)
    if mine is None:
        return REFUSE_NO_DOMAIN
    if product is not None and not product.ip and registrable_domain(product.host) == mine:
        return REFUSE_SAME_DOMAIN
    return None
