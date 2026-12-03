"""Load the ``Labels`` a screen needs from the client, once per screen (P1-UX-S2).

Type titles come from the generated ``TYPE_LABELS``. Code labels come from the enum values of the
effective schema's fields (``form_metadata``), keyed by the field's last path part (``doc_type``)
and by its full path. Domains and subtypes come from the correspondence domains of the project,
services from the accounts the signed-in person may list. The company's standard code lists
(``list_code_lists``: ``Discipline``, ``DocumentType``, ``Area``) are keyed by their column name
(``discipline``, ``doc_type``, ``area``) and by their list name.
A read that fails leaves its part empty: a label that is missing falls back to the code,
never to an error.
"""

from __future__ import annotations

import dataclasses
import re
import time
import weakref
from collections.abc import Iterable

from tl_core.settings.layers import project_of_scope
from tl_schema.forms import FieldMeta
from tl_schema.generated.type_labels import TYPE_LABELS

from tl_tui.client import ClientInterface
from tl_tui.display import Labels

#: The setting that says where people's names come from (P2-UX1 D3).
PEOPLE_SOURCE_KEY = "ui.people_source"
PEOPLE_SOURCES = ("members", "admin", "authors")

# A label read that fails (a refusal, a missing service, an old server) leaves its part empty.
_SKIPPED = (Exception,)


def people_source(client: ClientInterface) -> str:
    """``members`` (default), ``admin`` or ``authors`` (reserved: reads like ``members``).

    A setting that cannot be read, or holds anything else, is the default.
    """
    try:
        value = client.get_setting(PEOPLE_SOURCE_KEY).effective.value
    except _SKIPPED:
        return "members"
    return value if value in PEOPLE_SOURCES else "members"


def _read_people(
    client: ClientInterface, project: str | None, source: str
) -> tuple[dict[str, str], dict[str, str]]:
    """(people, services): who may be named, by the source the setting chose.

    ``admin`` takes people from the accounts list (an administrator's read; anyone else is
    refused and names nobody). Otherwise the people are the project's members, from a read any
    signed-in person may make, and the accounts list is read only for the service names it holds.
    """
    services: dict[str, str] = {}
    people: dict[str, str] = {}
    try:
        for account in client.list_accounts():
            if account.kind == "agent":
                services[f"agent:{account.username}"] = account.display_name
                services[f"svc:{account.username}"] = account.display_name
            elif account.display_name and source == "admin":
                people[f"user:{account.username}"] = account.display_name
    except _SKIPPED:
        services, people = {}, {}
    if source != "admin" and project:
        try:
            found = client.project_people(project)
            people = {p.actor: p.display_name for p in found if p.display_name}
        except _SKIPPED:
            people = {}
    return people, services


#: Record ids one author-names read may carry (the server refuses more).
AUTHOR_IDS_MAX = 200


def with_authors(client: ClientInterface, labels: Labels, record_ids: Iterable[str]) -> Labels:
    """``labels`` plus the names of the authors of ``record_ids`` (U1c), read in batches of at
    most ``AUTHOR_IDS_MAX`` ids: one read per page. A read that fails, or a source that names
    nobody (``admin``), leaves ``labels`` as they were: the author reads as ``someone``."""
    ids = sorted({i for i in record_ids if i})
    people: dict[str, str] = {}
    services: dict[str, str] = {}
    for start in range(0, len(ids), AUTHOR_IDS_MAX):
        try:
            found = client.author_names(ids[start : start + AUTHOR_IDS_MAX])
        except _SKIPPED:
            break
        for person in found:
            if not person.display_name:
                continue
            target = people if person.actor.startswith("user:") else services
            target[person.actor] = person.display_name
    if not people and not services:
        return labels
    kept = labels.with_people({**people, **labels.people})  # a name already known wins
    return dataclasses.replace(kept, services={**services, **kept.services})


def _code_labels(
    client: ClientInterface, scope: str, record_types: Iterable[str]
) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for record_type in record_types:
        try:
            meta = client.form_metadata(scope, record_type)
        except _SKIPPED:
            continue
        fields: list[FieldMeta] = [*meta.core_fields]
        for group in meta.psets:
            fields.extend(group.fields)
        for field in fields:
            if not field.enum_values:
                continue
            values = {v.code: v.label for v in field.enum_values}
            for name in (field.path, field.path.rsplit(".", 1)[-1]):
                found.setdefault(name, {}).update(values)
    return found


#: A code list whose plain column is not its snake-case name (``documents.doc_type``).
_COLUMN_OF_LIST = {"DocumentType": "doc_type"}


def _column(list_name: str) -> str:
    """``Discipline`` -> ``discipline``, ``UnitOfMeasure`` -> ``unit_of_measure``."""
    if list_name in _COLUMN_OF_LIST:
        return _COLUMN_OF_LIST[list_name]
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", list_name).lower()


def _standard_labels(client: ClientInterface, scope: str) -> dict[str, dict[str, str]]:
    """The company's code lists (``Discipline``, ``DocumentType``, ``Area``...) by column name."""
    try:
        lists = client.list_code_lists(scope)
    except _SKIPPED:
        return {}
    found: dict[str, dict[str, str]] = {}
    for name, values in lists.items():
        for key in (_column(name), name):
            found.setdefault(key, {}).update(values)
    return found


#: How long the labels one client read stay good (seconds). A record screen, its tabs, the logs and
#: the registers each load them, and reading them is a dozen calls; the sources (code lists,
#: domains, accounts, the effective schema) change when an administrator edits them, not while a
#: person moves from record to record. ``forget_labels`` drops them at once.
LABELS_TTL_S = 20.0
_Kept = dict[tuple[str, tuple[str, ...]], tuple[float, Labels]]  # (scope, types) -> (when, labels)
_KEPT: weakref.WeakKeyDictionary[object, _Kept] = weakref.WeakKeyDictionary()


#: The signed-in person of a client: (actor id, name from the session or ``""``). A client serves
#: one signed-in person, so the identity belongs to the client, not to a scope.
_SIGNED_IN: weakref.WeakKeyDictionary[object, tuple[str, str]] = weakref.WeakKeyDictionary()


def set_signed_in(client: ClientInterface, actor: str, name: str = "") -> None:
    """Record who is signed in on ``client`` and drop its kept labels (call on every sign-in)."""
    try:
        _SIGNED_IN[client] = (actor, name)
    except TypeError:  # a client that cannot be weakly referenced keeps nothing
        pass
    forget_labels(client)


def ensure_signed_in(client: ClientInterface, actor: str) -> None:
    """Record ``actor`` as the signed-in person of ``client`` unless a sign-in already did (it
    knows the name). An app built with an actor and no sign-in shows that person as ``you``."""
    try:
        if client in _SIGNED_IN:
            return
    except TypeError:
        return
    set_signed_in(client, actor)


def forget_labels(client: ClientInterface) -> None:
    """Drop the labels kept for ``client`` (after a change to a code list, a domain or a schema)."""
    try:
        _KEPT.pop(client, None)
    except TypeError:  # a client that cannot be weakly referenced keeps nothing
        pass


def load_labels(
    client: ClientInterface, scope: str, record_types: Iterable[str] = ("core.Record",)
) -> Labels:
    """The labels for ``scope``; ``record_types`` are the types whose code lists are wanted.

    The labels are kept per client for ``LABELS_TTL_S`` seconds: the next screen that asks for the
    same scope and types gets the same, immutable ``Labels``.
    """
    types = tuple(record_types)
    key = (scope, types)
    now = time.monotonic()
    try:
        kept = _KEPT.setdefault(client, {})
    except TypeError:  # a client that cannot be weakly referenced keeps nothing
        return _read_labels(client, scope, types)
    found = kept.get(key)
    if found is not None and now - found[0] < LABELS_TTL_S:
        return found[1]
    labels = _read_labels(client, scope, types)
    kept[key] = (now, labels)
    return labels


def _read_labels(client: ClientInterface, scope: str, record_types: Iterable[str]) -> Labels:
    project = project_of_scope(scope)
    domains: dict[str, str] = {}
    subtypes: dict[tuple[str, str], str] = {}
    if project:
        try:
            for domain in client.list_correspondence_domains(project):
                domains[domain.code] = domain.name
                for subtype in domain.subtypes:
                    subtypes[(domain.code, subtype.code)] = subtype.label
        except _SKIPPED:
            domains, subtypes = {}, {}
    people, services = _read_people(client, project, people_source(client))
    code_labels = _code_labels(client, scope, record_types)
    for name, values in _standard_labels(client, scope).items():
        known = code_labels.setdefault(name, {})
        for code, label in values.items():
            known.setdefault(code, label)
    self_id, self_name = _signed_in(client)
    self_name = self_name or people.get(self_id, "")  # a remote session learns its name here
    return Labels(
        type_titles=dict(TYPE_LABELS),
        code_labels=code_labels,
        domains=domains,
        subtypes=subtypes,
        services=services,
    ).with_people(people, self_id=self_id, self_name=self_name)


def peek_labels(client: ClientInterface, scope: str, record_types: Iterable[str] = ()) -> Labels:
    """The labels kept for ``scope`` when fresh, else bare labels that still know the signed-in
    person. Makes no read: for code on the UI thread (a live event, a banner)."""
    self_id, self_name = _signed_in(client)
    try:
        found = _KEPT.get(client, {}).get((scope, tuple(record_types)))
    except TypeError:
        found = None
    if found is not None and time.monotonic() - found[0] < LABELS_TTL_S:
        return found[1]
    return Labels(self_id=self_id, self_name=self_name)


def signed_in_name(client: ClientInterface) -> str:
    """The signed-in person's name from the session on ``client``; empty when not known."""
    return _signed_in(client)[1]


def _signed_in(client: ClientInterface) -> tuple[str, str]:
    try:
        return _SIGNED_IN.get(client, ("", ""))
    except TypeError:
        return ("", "")


def schema_keys(client: ClientInterface, scope: str, labels: Labels) -> list[str]:
    """The record-type keys and dotted property keys that a plain screen must never show.

    Type keys are every key of ``labels.type_titles`` (``core.Record``, ``engineering.Tag``).
    Property keys are ``<set>.<property>`` (``valve_data.body_material``) and the full field path
    (``psets.valve_data.body_material``), read from the form metadata of every labelled type. Only
    keys the schema names are listed, so ``m/s`` or a sentence with a full stop cannot match.
    Longest first; ``display.key_hits`` finds them in text.
    """
    keys: set[str] = set(labels.type_titles)
    for record_type in labels.type_titles:
        try:
            meta = client.form_metadata(scope, record_type)
        except _SKIPPED:  # a type with no form has no property keys
            continue
        for group in meta.psets:
            for field in group.fields:
                keys.add(field.path)
                keys.add(field.path.removeprefix("psets."))
    return sorted(keys, key=lambda key: (-len(key), key))
