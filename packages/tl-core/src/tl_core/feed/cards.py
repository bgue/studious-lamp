"""Event-card aggregation rules (brief 21.1, FANOUT decision D1). Pure: no database, no clock.

A card is the feed rendering of a burst of ledger events. The rules below are what
``projection.feed.FeedProjector`` applies to each event, in ``seq`` order, per scope. They use only
the event's own fields (``recorded_at``, ``seq`` order, actor, type, scope), never wall-clock time,
so a rebuild gives the same cards as the live run.

Each scope has at most one *open* card. For every event the projector asks ``disposition``:

* ``ignore``: plumbing that must not split a burst. ``Numbering.Allocated`` is written just before
  every ``Record.Created`` that takes a number, and ``Link.Suggested`` is written when a post tags a
  record; both would otherwise cut every burst in two. ``Webhook.*`` are operations events.
  ``Proposal.*`` belong to the review queue, and ``Proposal.Accepted`` follows each accepted
  command, so counting it would turn "mlee created 14 records" into 14 cards. ``Account.*`` and
  ``AgentToken.*`` are admin operations (ADR-0009): a user's feed never shows them. ``Setting.*``
  are configuration (personal ones included) and have their own history in about:config. These
  events become no card and leave the open card as it is.
* ``close``: a ``Feed.*`` event. It never becomes a card (contract in ``feed.types``) and, as any
  other event in the scope that is not part of the burst, it closes the open card, so posts and
  cards stay in the order things happened.
* ``extend``: the event has the open card's actor and event type and its ``recorded_at`` is at most
  ``CARD_WINDOW_SECONDS`` after the card's first event (inclusive).
* ``start``: anything else. The open card, if any, is closed and the event opens a new one.

**A domain's feed policy.** An event whose payload carries ``feed_policy`` follows the policy the
handler fixed when it wrote the event (brief 9, M10: "an RFI answered posts a full card, a
commercial notice a minimal card, a legal notice nothing"). ``none``: no card (``ignore``).
``full`` and ``minimal``: always ``start`` a card of their own, with the line ``feed_text`` as its
summary, about the event's own record (so the class filter hides it with the record), and the card
is closed at once: later events never extend it. A policy a rule does not know is ``none``
(fail closed). Only a handler sets these keys; they are in the event, not read from a file, so a
rebuild of the feed gives the same cards whatever the domain file says today.

The card id is ``card:<event id of its first event>``. Its stored ``occurred_at`` and ``seq`` follow
its latest event, so an extended card moves to the top of the feed. What a reader is shown (count,
records, time, summary) is computed per reader at read time (``services.feed_queries``).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from tl_core.changefeed.filters import is_shadow_proposal
from tl_core.feed.types import CARD_WINDOW_SECONDS
from tl_core.ledger import Event
from tl_core.unlisted import UNLISTED_RECORD_TYPES

Disposition = Literal["ignore", "close", "extend", "start"]
FeedPolicy = Literal["full", "minimal", "none"]
POLICY_KEY = "feed_policy"
TEXT_KEY = "feed_text"
MAX_POLICY_TEXT = 300
#: The only events that may carry a feed policy: the three that make a domain's card (ADR-0019
#: section 7) and the eight awp events that make none (P2-I1: the WBS, the path of construction,
#: the package allocation and the budget rollup carry ``feed_policy: none``) and the eleven route
#: and assign events (P2-RT1: the traveler, step and assignment events carry ``feed_policy:
#: none``) and the five inspection events (P2-RT1 S6: an untagged "planned an inspection" card
#: named no record, so no class filter could hide the gate of a hidden traveler) and the eleven
#: channel events (P2-FIELD S2a: the binding lifecycle, the relay opt-in and the three ``Channel.*``
#: message events carry ``feed_policy: none``; a notice's feed card is the notifier's own) and
#: ``Requisition.Fulfilled`` (P2-REQ1) and the five crew events (P2-RT2A S2). The same keys on any
#: other event are ignored, so a payload that happens to have them cannot silence or replace a card.
POLICY_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "Correspondence.Issued",
        "Technical.Answered",
        "Commercial.Assessed",
        "WBSNode.Defined",
        "WBSNode.Revised",
        "WBSNode.Retired",
        "WBSNode.Reinstated",
        "WBSNode.CostCodesMapped",
        "WBSNode.BudgetRolledUp",
        "PathOfConstruction.Defined",
        "PathOfConstruction.Resequenced",
        "CWP.AllocatedToWbs",
        "Traveler.Created",
        "Step.Recorded",
        "Step.Confirmed",
        "Step.ConfirmRefused",
        "Step.Held",
        "Step.HoldLifted",
        "Step.Waived",
        "Step.Added",
        "Traveler.Voided",
        "Traveler.Reconfigured",
        "Traveler.LocationSet",
        "Assignment.Offered",
        "Assignment.Accepted",
        "Assignment.Done",
        "Assignment.Confirmed",
        "Assignment.Cancelled",
        "Assignment.Declined",
        "Assignment.Countered",
        "Assignment.CounterAnswered",
        "Assignment.OnTheWay",
        "Assignment.OnSite",
        "Assignment.Missed",
        "Crew.Formed",
        "Crew.MemberAdded",
        "Crew.MemberEnded",
        "Crew.ForemanSet",
        "Crew.Disbanded",
        "Requisition.Fulfilled",
        "Inspection.Planned",
        "Inspection.Scheduled",
        "Inspection.ResultRecorded",
        "Inspection.Verified",
        "Inspection.Cancelled",
        "Binding.Created",
        "Binding.Activated",
        "Binding.OptedIn",
        "Binding.OptedOut",
        "Binding.Ended",
        "Binding.NoticesOnly",
        "Binding.RelayOptedIn",
        "Binding.RelayOptedOut",
        "Channel.MessageReceived",
        "Channel.MessageSent",
        "Channel.DeliveryUpdated",
        "Item.Created",
        "Item.Revised",
        "Item.Superseded",
        "Item.Voided",
        "Item.ClassSet",
        "Item.SampleSelected",
        "Item.ReconfigFlagged",
        "Issue.Edited",
    }
)

#: A forms submission's stream. A draft makes no card (P2-FORMS CR1): its first save, its saves and
#: its discard are the author's own work in progress, and ``feed_policy`` is not read for these
#: events (see ``POLICY_EVENT_TYPES``), so the rule is by stream. The record events a submission
#: takes are plumbing too: the number, when it is set, is no news. The card of a submit
#: (``Submission.Submitted``) stays; it names no answer and is about the submission's record, so
#: the class filter hides it with the submission (its subject, its answer class, the author-only
#: rule once the stream is read as a draft).
FORMS_SUBMISSION_STREAM = "forms.Submission"
_FORMS_PLUMBING = frozenset({"Record.Created", "Record.Updated"})

TRANSPARENT_EVENT_TYPES: frozenset[str] = frozenset({"Numbering.Allocated", "Link.Suggested"})
TRANSPARENT_PREFIXES: tuple[str, ...] = (
    "Webhook.",
    "Proposal.",
    "Setting.",
    "Account.",
    "AgentToken.",
    "Thread.",  # P1-I7 WS-B: messages are not in the activity stream (brief 21.5)
)

# Event types whose stream is the subject record (the card is about that record).
_STREAM_SUBJECT_PREFIXES: tuple[str, ...] = ("Record.", "Pset.", "Workflow.")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

#: Record type (the first part of an event type) -> (singular noun, plural noun, the verb of each
#: of its events, read as ``<who> <verb> <a noun | n nouns>``). The count of a card is the records
#: it is about (links and files: its events), so each noun names what the card counts.
_WORDING: dict[str, tuple[str, str, dict[str, str]]] = {
    "Action": (
        "record",
        "records",
        {
            "Requested": "requested an action on",
            "Running": "started an action on",
            "Completed": "completed an action on",
            "Failed": "reported a failed action on",
        },
    ),
    "ActionDefinition": (
        "action definition",
        "action definitions",
        {
            "Defined": "defined",
            "Revised": "revised",
            "Retired": "retired",
            "SecretRotated": "rotated the secret of",
        },
    ),
    "ActivityRef": (
        "activity",
        "activities",
        {"Defined": "defined", "PresenceChanged": "changed the presence of"},
    ),
    "Adoption": (
        "schema adoption",
        "schema adoptions",
        {"Pinned": "pinned"},
    ),
    "Agent": (
        "agent",
        "agents",
        {"Resumed": "resumed", "Stopped": "stopped"},
    ),
    "Assignment": (
        "assignment",
        "assignments",
        {
            "Accepted": "accepted",
            "Cancelled": "cancelled",
            "Confirmed": "confirmed",
            "Countered": "countered",
            "Declined": "declined",
            "Offered": "offered",
            "Done": "finished",
            "Missed": "missed",
            "CounterAnswered": "answered a counter offer on",
            "OnSite": "arrived on site for",
            "OnTheWay": "set out for",
        },
    ),
    "Binding": (
        "channel binding",
        "channel bindings",
        {
            "Activated": "activated",
            "Created": "created",
            "Ended": "ended",
            "NoticesOnly": "limited to notices",
            "OptedIn": "opted in to",
            "OptedOut": "opted out of",
            "RelayOptedIn": "turned on relay for",
            "RelayOptedOut": "turned off relay for",
        },
    ),
    "CWA": (
        "CWA",
        "CWAs",
        {"Defined": "defined", "Retired": "retired", "Revised": "revised"},
    ),
    "CWP": (
        "CWP",
        "CWPs",
        {
            "Defined": "defined",
            "Released": "released",
            "Revised": "revised",
            "AllocatedToWbs": "allocated to the WBS",
        },
    ),
    "Certification": (
        "certification",
        "certifications",
        {"Made": "made"},
    ),
    "Channel": (
        "channel message",
        "channel messages",
        {
            "DeliveryUpdated": "updated the delivery of",
            "MessageReceived": "received",
            "MessageSent": "sent",
        },
    ),
    "Checklist": (
        "checklist",
        "checklists",
        {"Created": "created", "Edited": "edited", "Published": "published", "Retired": "retired"},
    ),
    "CodeValue": (
        "code value",
        "code values",
        {"Closed": "closed", "Defined": "defined"},
    ),
    "Commercial": (
        "commercial item",
        "commercial items",
        {"Assessed": "assessed", "Defined": "defined", "Updated": "updated"},
    ),
    "Constraint": (
        "constraint",
        "constraints",
        {
            "Assigned": "assigned",
            "Cleared": "cleared",
            "Raised": "raised",
            "Withdrawn": "withdrawn",
        },
    ),
    "ContractClause": (
        "contract clause",
        "contract clauses",
        {"Defined": "defined", "Retired": "retired"},
    ),
    "Correspondence": (
        "correspondence item",
        "correspondence items",
        {
            "Defined": "defined",
            "Issued": "issued",
            "Reclassified": "reclassified",
            "Superseded": "superseded",
            "Triaged": "triaged",
            "Updated": "updated",
            "Responded": "responded to",
            "ClearanceGranted": "granted clearance on",
            "ClearanceWithdrawn": "withdrew clearance on",
            "ConfidentialityChanged": "changed the confidentiality of",
            "ThreadAssigned": "assigned a thread to",
        },
    ),
    "CorrespondenceThread": (
        "correspondence thread",
        "correspondence threads",
        {
            "Defined": "defined",
            "ItemAdded": "added an item to",
            "StateChanged": "changed the state of",
        },
    ),
    "CostCode": (
        "cost code",
        "cost codes",
        {"Defined": "defined", "Revised": "revised", "MeasuresRecorded": "recorded measures on"},
    ),
    "CostSnapshot": (
        "cost snapshot",
        "cost snapshots",
        {"Defined": "defined"},
    ),
    "Crew": (
        "crew",
        "crews",
        {
            "Disbanded": "disbanded",
            "Formed": "formed",
            "ForemanSet": "set the foreman of",
            "MemberAdded": "added a member to",
            "MemberEnded": "ended a membership of",
        },
    ),
    "Cwp": (
        "CWP",
        "CWPs",
        {
            "PartyAssigned": "assigned a party to",
            "SubcontractProgressRecorded": "recorded subcontract progress on",
        },
    ),
    "DerivedDocument": (
        "derived document",
        "derived documents",
        {
            "Defined": "defined",
            "Published": "published",
            "Validated": "validated",
            "ContentRecorded": "recorded the content of",
            "PublicationCompensated": "reversed the publication of",
        },
    ),
    "Distribution": (
        "distribution",
        "distributions",
        {"Issued": "issued", "Withdrawn": "withdrawn"},
    ),
    "Document": (
        "document",
        "documents",
        {
            "Defined": "defined",
            "Superseded": "superseded",
            "Updated": "updated",
            "CurrentRevisionChanged": "changed the current revision of",
        },
    ),
    "DocumentSchema": (
        "document schema",
        "document schemas",
        {"Defined": "defined", "Retired": "retired"},
    ),
    "EWPRef": (
        "EWP reference",
        "EWP references",
        {"Defined": "defined", "Updated": "updated"},
    ),
    "Enricher": (
        "enricher",
        "enrichers",
        {
            "Disabled": "disabled",
            "Enabled": "enabled",
            "Registered": "registered",
            "Revised": "revised",
        },
    ),
    "Enrichment": (
        "record",
        "records",
        {
            "Proposed": "proposed a value for",
            "Accepted": "accepted an extracted value on",
            "Rejected": "rejected an extracted value on",
        },
    ),
    "File": (
        "file",
        "files",
        {"Processed": "processed", "Rejected": "rejected", "Uploaded": "uploaded"},
    ),
    "GasTest": (
        "gas test",
        "gas tests",
        {"Recorded": "recorded"},
    ),
    "IWP": (
        "IWP",
        "IWPs",
        {
            "Created": "created",
            "Held": "held",
            "Issued": "issued",
            "Revised": "revised",
            "Split": "split",
            "Started": "started",
            "Ready": "made ready",
            "DocumentPinned": "pinned a document to",
            "FieldCompleted": "completed field work on",
            "HoldReleased": "released a hold on",
            "ProgressRecorded": "recorded progress on",
            "ReadinessEvaluated": "evaluated the readiness of",
            "ScopeAdded": "added scope to",
            "ScopeRemoved": "removed scope from",
            "SignedOff": "signed off",
        },
    ),
    "IWPCloseout": (
        "IWP closeout",
        "IWP closeouts",
        {"Recorded": "recorded"},
    ),
    "Inbound": (
        "inbound message",
        "inbound messages",
        {
            "Applied": "applied",
            "Received": "received",
            "Retried": "retried",
            "Failed": "reported a failed",
        },
    ),
    "InboundEndpoint": (
        "inbound endpoint",
        "inbound endpoints",
        {
            "Created": "created",
            "Disabled": "disabled",
            "Enabled": "enabled",
            "Revised": "revised",
            "SecretRotated": "rotated the secret of",
        },
    ),
    "Inspection": (
        "inspection",
        "inspections",
        {
            "Cancelled": "cancelled",
            "Planned": "planned",
            "Scheduled": "scheduled",
            "Verified": "verified",
            "ResultRecorded": "recorded the result of",
        },
    ),
    "Instrument": (
        "instrument",
        "instruments",
        {
            "Calibrated": "calibrated",
            "Edited": "edited",
            "Registered": "registered",
            "Retired": "retired",
            "CalibrationFailed": "recorded a failed calibration of",
        },
    ),
    "IntakeCode": (
        "intake code",
        "intake codes",
        {"Issued": "issued", "Revoked": "revoked"},
    ),
    "IntakeItem": (
        "intake item",
        "intake items",
        {
            "Accepted": "accepted",
            "Purged": "purged",
            "Received": "received",
            "Rejected": "rejected",
        },
    ),
    "IntegrationApp": (
        "integration app",
        "integration apps",
        {
            "Disabled": "disabled",
            "Enabled": "enabled",
            "Registered": "registered",
            "Revised": "revised",
        },
    ),
    "InventoryLocation": (
        "inventory location",
        "inventory locations",
        {"Defined": "defined", "Retired": "retired", "Revised": "revised"},
    ),
    "Isolation": (
        "isolation",
        "isolations",
        {"Applied": "applied", "Removed": "removed", "Verified": "verified"},
    ),
    "Issue": (
        "issue",
        "issues",
        {"Edited": "edited", "Raised": "raised", "Voided": "voided"},
    ),
    "Item": (
        "item",
        "items",
        {
            "Created": "created",
            "Revised": "revised",
            "Superseded": "superseded",
            "Voided": "voided",
            "ClassSet": "set the class of",
            "ReconfigFlagged": "flagged for reconfiguration",
            "SampleSelected": "selected a sample of",
        },
    ),
    "ItemMaster": (
        "item master",
        "item masters",
        {"Defined": "defined", "Retired": "retired", "Revised": "revised"},
    ),
    "Link": (
        "link",
        "links",
        {
            "Accepted": "accepted",
            "Added": "added",
            "Declined": "declined",
            "Flagged": "flagged",
            "Repinned": "repinned",
            "Retracted": "retracted",
            "Verified": "verified",
        },
    ),
    "LoadRun": (
        "load run",
        "load runs",
        {
            "Compensated": "compensated",
            "Extracted": "extracted",
            "Loaded": "loaded",
            "Opened": "opened",
            "Planned": "planned",
            "Profiled": "profiled",
            "Reconciled": "reconciled",
            "Voided": "voided",
            "Bronzed": "stored the bronze copy of",
            "Failed": "reported a failed",
        },
    ),
    "MTO": (
        "MTO",
        "MTOs",
        {"Defined": "defined"},
    ),
    "MTOLine": (
        "MTO line",
        "MTO lines",
        {"Assigned": "assigned", "Defined": "defined"},
    ),
    "Model": (
        "model",
        "models",
        {"Registered": "registered", "Retired": "retired"},
    ),
    "ModelRevision": (
        "model revision",
        "model revisions",
        {"Added": "added"},
    ),
    "POLineRef": (
        "PO line reference",
        "PO line references",
        {"Defined": "defined", "Updated": "updated"},
    ),
    "PWPRef": (
        "PWP reference",
        "PWP references",
        {"Defined": "defined", "Updated": "updated"},
    ),
    "Party": (
        "party",
        "parties",
        {
            "Defined": "defined",
            "Retired": "retired",
            "ContactAdded": "added a contact to",
            "ContactEnded": "ended a contact of",
        },
    ),
    "PathOfConstruction": (
        "path of construction",
        "paths of construction",
        {"Defined": "defined", "Resequenced": "resequenced"},
    ),
    "Permit": (
        "permit",
        "permits",
        {
            "Approved": "approved",
            "Cancelled": "cancelled",
            "Closed": "closed",
            "Issued": "issued",
            "Rejected": "rejected",
            "Requested": "requested",
            "Resumed": "resumed",
            "Revalidated": "revalidated",
            "Suspended": "suspended",
            "Lapsed": "recorded the lapse of",
            "HandedBack": "handed back",
            "IsolationLinked": "linked an isolation to",
            "IsolationUnlinked": "unlinked an isolation from",
            "SignedOn": "signed on to",
        },
    ),
    "ProcessingJob": (
        "processing job",
        "processing jobs",
        {
            "Cancelled": "cancelled",
            "Defined": "defined",
            "Started": "started",
            "Failed": "reported a failed",
            "Succeeded": "completed",
        },
    ),
    "ProjectItem": (
        "project item",
        "project items",
        {"Defined": "defined"},
    ),
    "Pset": (
        "record",
        "records",
        {"ValuesSet": "set properties on"},
    ),
    "PunchItem": (
        "punch item",
        "punch items",
        {
            "Cleared": "cleared",
            "Edited": "edited",
            "Raised": "raised",
            "Reopened": "reopened",
            "Verified": "verified",
            "Voided": "voided",
        },
    ),
    "Receipt": (
        "receipt",
        "receipts",
        {
            "Accepted": "accepted",
            "Defined": "defined",
            "Inspected": "inspected",
            "Rejected": "rejected",
            "Revised": "revised",
        },
    ),
    "Record": (
        "record",
        "records",
        {
            "Corrected": "corrected",
            "Created": "created",
            "Updated": "updated",
            "Voided": "voided",
            "BodyStored": "stored the body of",
        },
    ),
    "Rendition": (
        "rendition",
        "renditions",
        {"Defined": "defined", "Superseded": "superseded"},
    ),
    "Requisition": (
        "requisition",
        "requisitions",
        {
            "Approved": "approved",
            "Cancelled": "cancelled",
            "Fulfilled": "fulfilled",
            "Raised": "raised",
            "Rejected": "rejected",
            "Revised": "revised",
        },
    ),
    "ResponseClock": (
        "response clock",
        "response clocks",
        {
            "Cancelled": "cancelled",
            "Paused": "paused",
            "Restarted": "restarted",
            "Resumed": "resumed",
            "Started": "started",
            "Expired": "recorded the expiry of",
            "Met": "met",
            "Warned": "sent a warning on",
        },
    ),
    "ReviewCycle": (
        "review cycle",
        "review cycles",
        {"Closed": "closed", "Defined": "defined", "OutcomeRecorded": "recorded an outcome on"},
    ),
    "Revision": (
        "revision",
        "revisions",
        {"Defined": "defined", "Issued": "issued", "Superseded": "superseded"},
    ),
    "Rule": (
        "rule",
        "rules",
        {
            "Blocked": "blocked",
            "Created": "created",
            "Disabled": "disabled",
            "Enabled": "enabled",
            "Revised": "revised",
        },
    ),
    "Scaffold": (
        "scaffold",
        "scaffolds",
        {
            "Designed": "designed",
            "Inspected": "inspected",
            "Modified": "modified",
            "Registered": "registered",
            "Released": "released",
            "Removed": "removed",
            "DismantleStarted": "started to dismantle",
            "Erecting": "started to erect",
            "InspectionDue": "flagged an inspection due on",
        },
    ),
    "ScanCode": (
        "scan code",
        "scan codes",
        {"Issued": "issued", "Revoked": "revoked"},
    ),
    "Schedule": (
        "schedule",
        "schedules",
        {
            "Defined": "defined",
            "OrphansChecked": "checked the orphans of",
            "SnapshotPublished": "published a snapshot of",
        },
    ),
    "ScheduleSnapshot": (
        "schedule snapshot",
        "schedule snapshots",
        {
            "Built": "built",
            "Defined": "defined",
            "Queued": "queued",
            "Rejected": "rejected",
            "BuildFailed": "reported a failed build of",
            "BuildStarted": "started the build of",
            "MadeCurrent": "made current",
        },
    ),
    "Schema": (
        "schema",
        "schemas",
        {"EffectiveChanged": "changed the effective version of"},
    ),
    "SchemaPackage": (
        "schema package",
        "schema packages",
        {
            "Analysed": "analysed",
            "Approved": "approved",
            "Deprecated": "deprecated",
            "Drafted": "drafted",
            "Published": "published",
            "Retired": "retired",
            "Revised": "revised",
            "Submitted": "submitted",
            "ChangesRequested": "asked for changes to",
        },
    ),
    "Scope": (
        "scope",
        "scopes",
        {"Added": "added", "Retired": "retired"},
    ),
    "ScopeItem": (
        "scope item",
        "scope items",
        {"Created": "created", "Revised": "revised"},
    ),
    "Standard": (
        "standard",
        "standards",
        {"Closed": "closed", "Defined": "defined"},
    ),
    "Step": (
        "step",
        "steps",
        {
            "Added": "added",
            "Confirmed": "confirmed",
            "Recorded": "recorded",
            "Waived": "waived",
            "ConfirmRefused": "refused to confirm",
            "Held": "held",
            "HoldLifted": "lifted the hold on",
        },
    ),
    "StockLot": (
        "stock lot",
        "stock lots",
        {"Defined": "defined", "Moved": "moved"},
    ),
    "Submission": (
        "submission",
        "submissions",
        {
            "Accepted": "accepted",
            "Returned": "returned",
            "Submitted": "submitted",
            "Voided": "voided",
        },
    ),
    "System": (
        "system",
        "systems",
        {"Created": "created", "CertificateWithdrawn": "withdrew"},
    ),
    "Tag": (
        "tag",
        "tags",
        {"Defined": "defined", "Reclassified": "reclassified", "Superseded": "superseded"},
    ),
    "TagClass": (
        "tag class",
        "tag classes",
        {"Closed": "closed", "Defined": "defined", "Revised": "revised"},
    ),
    "Technical": (
        "technical query",
        "technical queries",
        {
            "Answered": "answered",
            "Defined": "defined",
            "Reissued": "reissued",
            "Reviewed": "reviewed",
            "Updated": "updated",
        },
    ),
    "Template": (
        "template",
        "templates",
        {"Created": "created", "Edited": "edited", "Published": "published", "Retired": "retired"},
    ),
    "Transmittal": (
        "transmittal",
        "transmittals",
        {"Defined": "defined", "Issued": "issued", "ResponseRecorded": "recorded a response to"},
    ),
    "Traveler": (
        "traveler",
        "travelers",
        {
            "Created": "created",
            "Reconfigured": "reconfigured",
            "Voided": "voided",
            "LocationSet": "set the location of",
        },
    ),
    "TypeRegistration": (
        "type registration",
        "type registrations",
        {"Deprecated": "deprecated", "Quarantined": "quarantined", "Registered": "registered"},
    ),
    "Viewpoint": (
        "viewpoint",
        "viewpoints",
        {"Recorded": "recorded"},
    ),
    "WBSNode": (
        "WBS node",
        "WBS nodes",
        {
            "Defined": "defined",
            "Reinstated": "reinstated",
            "Retired": "retired",
            "Revised": "revised",
            "BudgetRolledUp": "rolled up the budget of",
            "CostCodesMapped": "mapped cost codes to",
        },
    ),
    "Waiver": (
        "waiver",
        "waivers",
        {"Approved": "approved", "Requested": "requested", "Revoked": "revoked"},
    ),
    "WeeklyPlan": (
        "weekly plan",
        "weekly plans",
        {
            "Closed": "closed",
            "Opened": "opened",
            "IwpCommitted": "committed an IWP to",
            "OutcomeRecorded": "recorded an outcome on",
        },
    ),
    "WorkOrder": (
        "work order",
        "work orders",
        {
            "Assigned": "assigned",
            "Closed": "closed",
            "Completed": "completed",
            "Opened": "opened",
            "Scheduled": "scheduled",
            "Started": "started",
        },
    ),
    "Workflow": (
        "record",
        "records",
        {"Transitioned": "moved"},
    ),
}
#: Events whose noun is not that of their record type.
_OWN_NOUN: dict[str, tuple[str, str]] = {
    "System.CertificateWithdrawn": ("certificate", "certificates"),
}
#: The words of a run-together name (``ThreadAssigned``), acronyms kept whole.
_NAME_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+")


@dataclass(frozen=True)
class OpenCard:
    """The part of a scope's open card the rules look at."""

    item_id: str
    actor: str
    event_type: str
    first_us: int  # recorded_at of the first event, microseconds since the Unix epoch
    event_count: int


def is_feed_event(event_type: str) -> bool:
    return event_type.startswith("Feed.")


def is_transparent(event_type: str) -> bool:
    return event_type in TRANSPARENT_EVENT_TYPES or event_type.startswith(TRANSPARENT_PREFIXES)


def is_draft_plumbing(event: Event) -> bool:
    """True for an event of a forms submission that is a draft's life or the record plumbing
    around it: no card (a discard is the move to ``Discarded``)."""
    if event.stream_type in UNLISTED_RECORD_TYPES and event.event_type.startswith("Record."):
        return True  # the envelope of a channel binding is no news (F3)
    if event.stream_type != FORMS_SUBMISSION_STREAM:
        return False
    if event.event_type in _FORMS_PLUMBING or event.event_type.startswith("Submission.Draft"):
        return True
    return (
        event.event_type == "Workflow.Transitioned" and event.payload.get("to_state") == "Discarded"
    )


def to_us(moment: datetime) -> int:
    """Microseconds since the Unix epoch, exactly (integer arithmetic). Naive means UTC."""
    aware = moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    return (aware - _EPOCH) // timedelta(microseconds=1)


def card_id_for(first_event_id: str) -> str:
    return f"card:{first_event_id}"


def policy_of(event: Event) -> FeedPolicy | None:
    """The feed policy the event carries, ``None`` when it carries none.

    Only ``POLICY_EVENT_TYPES`` carry one. ``full`` and ``minimal`` need a ``feed_text`` of at most
    300 characters; without one, and for any value that is not one of the three, the policy is
    ``none`` (fail closed).
    """
    if event.event_type not in POLICY_EVENT_TYPES or POLICY_KEY not in event.payload:
        return None
    value = event.payload[POLICY_KEY]
    text = event.payload.get(TEXT_KEY)
    if value in ("full", "minimal") and isinstance(text, str) and 0 < len(text) <= MAX_POLICY_TEXT:
        return value
    return "none"


def policy_text(event: Event) -> str:
    """The summary of a card made by a ``full`` or ``minimal`` event (call after ``policy_of``)."""
    return str(event.payload[TEXT_KEY])


def disposition(open_card: OpenCard | None, event: Event) -> Disposition:
    """What ``event`` does to its scope's open card. See the module docstring."""
    event_type = event.event_type
    if (
        is_transparent(event_type)
        or is_shadow_proposal(event_type, event.payload)
        or is_draft_plumbing(event)
    ):
        return "ignore"
    policy = policy_of(event)
    if policy == "none":
        return "ignore"
    if policy is not None:
        return "start"
    if is_feed_event(event_type):
        return "close"
    if (
        open_card is not None
        and open_card.actor == event.actor
        and open_card.event_type == event_type
        and 0 <= to_us(event.recorded_at) - open_card.first_us <= CARD_WINDOW_SECONDS * 1_000_000
    ):
        return "extend"
    return "start"


def subjects_of(event: Event) -> list[str]:
    """Ids of the records ``event`` is about, without repeats.

    ``Record.*``, ``Pset.*`` and ``Workflow.*`` are about their stream's record. Every event of a
    stream whose type a module declared confidential (an item, a thread, a clock of the
    correspondence module) is about that stream's record too, whatever its name: a card that
    names no record would show a reader who may not read the item that "someone defined a
    commercial" (ADR-0016, the P1-I6 security review). The same holds for a stream whose type
    hides through another record (``subject_stream_types``: a constraint, a work order, a punch
    item): the class filter hides it with its subject only if the card names it.
    ``Link.*`` are about both ends (``from_ref``, ``to_ref``). ``File.*`` are about ``record_id``
    when the payload has one. ``Enrichment.*`` and ``Action.*`` are about the records of their
    ``target`` or ``targets``. Anything else is about no record (an event of the last three whose
    payload names none is looked up by the projector).
    """
    from tl_core.modules import (  # a module imports the projections
        confidential_stream_types,
        subject_stream_types,
    )

    event_type = event.event_type
    found: list[str] = []
    if policy_of(event) in ("full", "minimal"):
        found = [event.stream_id]
    elif event_type.startswith(_STREAM_SUBJECT_PREFIXES):
        found = [event.stream_id]
    elif event.stream_type in confidential_stream_types() | subject_stream_types():
        found = [event.stream_id]
    elif event_type.startswith("Link."):
        found = [str(event.payload[k]) for k in ("from_ref", "to_ref") if event.payload.get(k)]
    elif event_type.startswith("File.") and event.payload.get("record_id"):
        found = [str(event.payload["record_id"])]
    elif event_type.startswith(("Enrichment.", "Action.")):
        targets = event.payload.get("targets") or [event.payload.get("target")]
        found = [str(t["id"]) for t in targets if t and t.get("id")]
    return list(dict.fromkeys(found))


def display_actor(actor: str) -> str:
    """``user:jsmith`` reads ``jsmith``; other actors (``agent:x``, ``svc:y``) read as they are."""
    return actor.removeprefix("user:")


def _words(name: str) -> str:
    """``ThreadAssigned`` reads ``thread assigned``; ``MTOLine`` reads ``MTO line``."""
    return " ".join(w if w.isupper() else w.lower() for w in _NAME_WORD.findall(name))


def render_card_summary(actor: str, event_type: str, count: int) -> str:
    """One line for a card: ``jsmith created 14 records`` or ``jsmith created a record``.

    An event type without a phrase (a module not of this build) reads from its own name, in words:
    ``jsmith gate passed 2 demo widgets``.
    """
    who = display_actor(actor)
    prefix, _, action = event_type.partition(".")
    known = _WORDING.get(prefix)
    if known is not None and action in known[2]:
        singular, plural = _OWN_NOUN.get(event_type, known[:2])
        verb = known[2][action]
    else:
        singular = _words(prefix)
        plural = f"{singular}s"
        verb = _words(action) or "did"
    if count == 1:
        # by sound: "an IWP" and "an MTO" start with a vowel sound, "a WBS node" does not
        article = "an" if singular[0] in "aeioAEIO" or singular.startswith(("MTO", "EWP")) else "a"
        return f"{who} {verb} {article} {singular}"
    return f"{who} {verb} {count} {plural}"


def fold_cards(events: Sequence[Event]) -> list[tuple[str, str, str, int, int]]:
    """The cards the rules make of ``events`` (all in one scope, in ``seq`` order).

    Returns ``(card_id, actor, event_type, event_count, last_seq)`` per card, oldest first. It is
    the rules without a database, used by tests as the oracle for the projector and by anyone who
    wants to explain a card. A card made by a policy event is closed at once.
    """
    cards: list[tuple[str, str, str, int, int]] = []
    open_card: OpenCard | None = None
    for event in events:
        action = disposition(open_card, event)
        if action == "ignore":
            continue
        if action == "close":
            open_card = None
        elif action == "extend" and open_card is not None:
            count = open_card.event_count + 1
            open_card = OpenCard(
                open_card.item_id, open_card.actor, open_card.event_type, open_card.first_us, count
            )
            cards[-1] = (open_card.item_id, event.actor, event.event_type, count, event.seq)
        else:
            card_id = card_id_for(event.event_id)
            open_card = (
                None
                if policy_of(event) is not None
                else OpenCard(card_id, event.actor, event.event_type, to_us(event.recorded_at), 1)
            )
            cards.append((card_id, event.actor, event.event_type, 1, event.seq))
    return cards
