"""The streams whose events are scanned for hidden record ids (SR3 F3 pin)."""

from __future__ import annotations

from tl_core.confidentiality import SCANNED_STREAM_TYPES


def test_a_weekly_plan_event_naming_an_iwp_is_scanned() -> None:
    assert SCANNED_STREAM_TYPES == frozenset(
        {
            "numbering.Counter",
            "core.Proposal",
            "documents.Transmittal",
            "core.Thread",
            "awp.IWP",
            "awp.WeeklyPlan",
            "techreg.Item",  # P2-REGISTER SX1 F1: ``Item.Superseded`` names the successor
            "route.Traveler",  # P2-QUAL U0b: ``Step.Added`` names its cause
            "assign.Assignment",  # P2-RT2A S5: ``Assignment.Offered`` names the one it replaces
        }
    )
