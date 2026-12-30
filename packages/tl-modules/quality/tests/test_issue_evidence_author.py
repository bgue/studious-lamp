"""On a quality issue the author of a check sheet neither signs, refuses nor waives the step it is
evidence for, and is not offered it (ADR-0090 d6; answers P2-QUAL Q15)."""

from __future__ import annotations

from test_issue_commands import raise_issue, schema_dir
from test_issue_step_acts import REASON, Site, do, offers, refused, site
from tl_core.auth.errors import ForbiddenError
from tl_mod_route.errors import MSG_DOER

__all__ = ["schema_dir", "site"]


def test_the_author_of_a_sheet_is_offered_no_act_on_its_step(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.form("ncr-disposition", ncr, who="con")
    do(world, "rob", "RecordIssueStep", issue=ncr, step="disposition")
    for command in ("SignIssueStep", "RefuseIssueStep", "WaiveIssueStep"):
        offer = offers(world, ncr, "con").get(command)
        assert offer is None or offer.carries.get("step") != "disposition", command
        assert offer is None or "disposition" not in " ".join(offer.shows), command
        more = dict(REASON.get(command, {}))
        if command == "SignIssueStep":
            more["traveler_version"] = site.version(ncr)
        events = world.count("events")
        refused(
            lambda command=command, more=more: do(
                world, "con", command, issue=ncr, step="disposition", **more
            ),
            ForbiddenError,
            MSG_DOER,
        )
        assert world.count("events") == events
    assert "SignIssueStep" in offers(world, ncr, "con2")
    site.sign(ncr, "disposition", who="con2")
