# Module spec: completions

Status: slice 1 (P2-COMPLETIONS-S2, S3). Brief sections: §9 M8. Decisions: ADR-0090.

## Purpose
Systems and subsystems of a project, and the certificate of a subsystem as a signed step of its
turnover traveler.

## Record types
| Type | Purpose | Workflow |
|---|---|---|
| `completions.System` | A system or a subsystem (one level of parent); key is the client's number | none |

## Commands
`CreateSystem` (proposable as `propose_system`). A subsystem gets its turnover traveler (route
`subsystem-turnover`, one step `mc`, sign word `completions.cert.sign`) in the same unit of work; a
system gets none. The other three act on a subsystem and write nothing to its stream. All four ask
`completions.system.edit`; no command is run by an agent.
Agents file the two proposals with the MCP tools of those names; a person accepts in the review queue.

| Command | What it does |
|---|---|
| `AssignMembers` (proposable as `propose_members`) | Up to 100 tag numbers join the subsystem. One tag that cannot join (ended, already in a subsystem, already linked here) refuses them all |
| `RemoveMembers` | Members leave, with a reason; an ended tag can be removed; travelers are not touched |
| `GenerateItrs` (also asks `route.traveler.create`) | A traveler for each member whose class has one ITR route and that has none, at most 30 in a run, lowest numbers first |

## Members and ITRs
A member is a tag with a `belongs_to` link of source `module` to the subsystem; a manual link is not a
member, and the generic link commands cannot change a member link. A tag belongs to one subsystem.
`AssignMembers` and `RemoveMembers` ask no engineering word: the module writes the link (ADR-0090 d4).
An ITR route is a route of a package in force for `engineering.Tag` with the tag's class as subtype. A
member reads as `ended`, `itrs` (live traveler on its class's one ITR route), `other_route` (live
traveler on anything else: not done), `no_route`, `ambiguous` or `due`.

## Words
`completions.view` (read), `completions.system.edit` (user), `completions.cert.sign` (controller).

## Confidentiality
A system names no subject and is at the lowest class (ADR-0090 decision 9): no confidentiality source
and no subject link. A tag the viewer may not read answers as a number that does not exist, and is in no
member list, plan, refusal or count.
