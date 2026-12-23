"""P2-SITEFORMS clause 2, kinds (unit U2a: permit kinds are package data).

``GET /permits/kinds`` lists the six kinds of ``co.throughline.permits@1.0.0`` (``loto`` among them,
no ``isolation``); an edit of a stage form is refused with the package-form text; the Acme pack
``co.acme.permits@1.1.0`` is published and pinned for P200, its kind ``roof_access`` is listed, and
a roof access permit is requested by ``cbrooks``, approved by ``ipetrov`` and issued by ``mokafor``
with the three precautions, no code change; a pack naming ``gas_test: sometimes`` is refused at
publish with a text naming the kind and the flag; a request for an unknown kind, or for one the
project does not have in force, gets the one fixed refusal. A clause may be run twice: it looks
before it makes.

Imports the world helpers of the demo and nothing else of the platform: every write is a command of
the JSON API as a roster person.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from p2_siteforms_world import PEOPLE, PROJECT, SCOPE, World, check, shift_day

REPO = Path(__file__).resolve().parents[2]
ACME_FILE = REPO / "schema" / "fixtures" / "packages" / "co.acme.permits@1.1.0.yaml"
ACME_KEY = "co.acme.permits@1.1.0"
SHIPPED = ["confined_space", "excavation", "general", "hot_work", "loto", "work_at_height"]
STAGE_FORM = "ptw-hot-work-request"
PACKAGE_FORM_TEXT = "package form: copy it to a new form code to change it"
UNKNOWN_KIND_TEXT = "that permit kind is not in force for this project"
ROOF_PRECAUTIONS = ["edge_protection", "anchor_points", "roof_load_checked"]
DRAFTER = "ipetrov"  # drafts, analyses and submits a package (approval refuses the author)
APPROVER = "ipetrov"  # the controller of the permits module: approves a permit
REQUESTER = PEOPLE["web_foreman"]
ISSUER = PEOPLE["authority"]  # publishes and pins packages; the permit authority issues


def kinds_of(world: World, who: str, project: str = PROJECT) -> list[dict[str, Any]]:
    status, body = world.api(who).get("/permits/kinds", project=project)
    check(status == 200, f"GET /permits/kinds as {who}: answered {status}")
    return list(body)


def request_fields(**more: Any) -> dict[str, Any]:
    return {
        "area": "Roof, bay 3",
        "location_text": "Substation roof",
        "work_description": "Replace the flashing on the north edge",
        "holder": "C. Brooks",
        "needed_from": shift_day(datetime.now(UTC)),
        "needed_until": (date.today() + timedelta(days=2)).isoformat(),
        **more,
    }


def leg_listing() -> str:
    world = World()
    try:
        rows = kinds_of(world, REQUESTER)
        codes = [r["code"] for r in rows]
        check(
            set(SHIPPED) <= set(codes) and codes == sorted(codes),
            "GET /permits/kinds lists the six kinds of the shipped pack, sorted by code",
        )
        check(
            "loto" in codes and "isolation" not in codes,
            "loto is a kind and the old name isolation is not",
        )
        loto = next(r for r in rows if r["code"] == "loto")
        check(
            (loto["package"], loto["version"], loto["isolation"], loto["gas_test"])
            == ("co.throughline.permits", "1.0.0", "verified_before_issue", "none"),
            "loto comes from co.throughline.permits 1.0.0 and needs a verified isolation",
        )
    finally:
        world.close()
    return "six kinds listed"


def leg_stage_forms_read_only() -> str:
    world = World()
    try:
        template = str(
            world.one("SELECT id FROM cur_forms_template WHERE form_code = :c", c=STAGE_FORM)["id"]
        )
        status, body = world.api(PEOPLE["controller"]).command(
            "ReviseFormTemplate", scope="company", template_id=template
        )
        check(
            status == 422 and PACKAGE_FORM_TEXT in str(body),
            f"an edit of the stage form {STAGE_FORM} is refused with the package-form text",
        )
        status, body = world.api(PEOPLE["authority"]).command(
            "RetireFormTemplate", scope="company", template_id=template
        )
        check(
            status == 422 and PACKAGE_FORM_TEXT in str(body),
            f"retiring it is refused with the same text ({status})",
        )
    finally:
        world.close()
    return "stage forms are read-only"


def publish_and_pin(world: World) -> None:
    """Draft, analyse, submit, approve, publish and pin ``co.acme.permits@1.1.0`` for P200."""
    state = world.rows("SELECT status FROM cur_core_record WHERE key = :k", k=ACME_KEY)
    if not state:
        author, publisher = world.api(DRAFTER), world.api(ISSUER)
        content = ACME_FILE.read_text(encoding="utf-8")
        package = str(
            author.ok("DraftSchemaPackage", scope="company", content=content)["stream_id"]
        )
        author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
        author.ok("SubmitSchemaPackage", scope="company", package_id=package)
        publisher.ok("ApproveSchemaPackage", scope="company", package_id=package)
        publisher.ok("PublishSchemaPackage", scope="company", package_id=package)
    pinned = world.rows(
        "SELECT 1 AS n FROM cur_core_record WHERE key = :k", k=f"{PROJECT}/co.acme.permits"
    )
    if not pinned:
        world.api(ISSUER).ok(
            "AdoptSchemaPackage",
            scope="company",
            project=PROJECT,
            package="co.acme.permits",
            version="1.1.0",
        )


def leg_roof_access() -> str:
    world = World()
    try:
        publish_and_pin(world)
        check(True, f"{ACME_KEY} is published and pinned for {PROJECT}")
        rows = kinds_of(world, REQUESTER)
        roof = next((r for r in rows if r["code"] == "roof_access"), None)
        check(roof is not None, "GET /permits/kinds lists roof_access")
        assert roof is not None
        check(
            (roof["package"], roof["version"], roof["validity"])
            == ("co.acme.permits", "1.1.0", "days:7")
            and roof["forms"]["sign_on"] is None,
            "roof_access is the Acme kind: days:7, no sign-on form",
        )
        made = world.api(REQUESTER).ok(
            "RequestPermit", scope=SCOPE, permit_kind="roof_access", **request_fields()
        )
        permit = str(made["stream_id"])
        row = world.one("SELECT * FROM cur_permits_permit WHERE id = :i", i=permit)
        check(
            (row["permit_kind"], row["kind_package"], row["kind_version"])
            == ("roof_access", "co.acme.permits", "1.1.0"),
            "the permit pins the kind, its package and its version",
        )
        world.api(APPROVER).ok("ApprovePermit", scope=SCOPE, permit=permit)
        issuer = world.api(ISSUER)
        status, body = issuer.command(
            "IssuePermit", scope=SCOPE, permit=permit, precautions=ROOF_PRECAUTIONS[:2]
        )
        check(
            status == 409 and "precaution_unticked:roof_load_checked" in str(body),
            "issue is refused while a precaution is not ticked",
        )
        issuer.ok("IssuePermit", scope=SCOPE, permit=permit, precautions=ROOF_PRECAUTIONS)
        state = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=permit)
        check(state == "Active", "mokafor issues it with the three precautions: Active")
    finally:
        world.close()
    return "roof_access requested, approved and issued with no code change"


def leg_refusals() -> str:
    world = World()
    try:
        author = world.api(DRAFTER)
        data = yaml.safe_load(ACME_FILE.read_text(encoding="utf-8"))
        taken = len(
            world.rows("SELECT key FROM cur_core_record WHERE key LIKE :k", k="co.acme.permits@%")
        )
        data["version"] = f"1.2.{taken}"
        data["permits.kinds"][0]["gas_test"] = "sometimes"
        package = str(
            author.ok(
                "DraftSchemaPackage",
                scope="company",
                content=yaml.safe_dump(data, sort_keys=False),
            )["stream_id"]
        )
        author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
        before = world.scalar("SELECT COUNT(*) FROM events")
        status, body = author.command("SubmitSchemaPackage", scope="company", package_id=package)
        shown = str(body)
        check(
            status == 422
            and "roof_access" in shown
            and "gas_test" in shown
            and "sometimes" in shown,
            "a pack naming gas_test: sometimes is refused, naming the kind and the flag",
        )
        check(
            world.scalar("SELECT COUNT(*) FROM events") == before,
            "the refused submit wrote nothing",
        )
        texts = set()
        for code in ("welding", "isolation"):
            status, body = world.api(REQUESTER).command(
                "RequestPermit", scope=SCOPE, permit_kind=code, **request_fields()
            )
            check(status == 422, f"a request for the unknown kind {code} is refused")
            texts.add(str(body))
        check(
            len(texts) == 1 and UNKNOWN_KIND_TEXT in next(iter(texts)),
            "every unknown kind gets the one fixed refusal",
        )
    finally:
        world.close()
    return "a bad flag refused naming kind and flag; unknown kinds refused alike"


def kinds() -> str:
    legs: list[Callable[[], str]] = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"kinds": kinds}
