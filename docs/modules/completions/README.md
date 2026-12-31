# Module spec: completions

Status: slice 1 (P2-COMPLETIONS-S2, S3, S4a, S4b, S8, S9, S10, S11). Brief sections: §9 M8. Decisions: ADR-0090.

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
system gets none. The next five act on a subsystem. `AssignMembers`, `RemoveMembers`, `GenerateItrs` and
`RedoItrs` ask `completions.system.edit`; `WithdrawCertificate` asks `completions.cert.sign`. No command is run by an agent.
Agents file the two proposals with the MCP tools of those names; a person accepts in the review queue.

| Command | What it does |
|---|---|
| `AssignMembers` (proposable as `propose_members`) | Up to 100 tag numbers join the subsystem. One tag that cannot join (ended, already in a subsystem, already linked here) refuses them all |
| `RemoveMembers` | Members leave, with a reason; an ended tag can be removed; travelers are not touched |
| `GenerateItrs` (also asks `route.traveler.create`) | A traveler for each member whose class has one ITR route and that has none, at most 30 in a run, lowest numbers first |
| `RedoItrs` (also asks `route.traveler.void`) | Voids the ITR travelers of up to 30 member tags, finished ones too, with a reason. Refused while a certificate stands, or while another subsystem's certificate covers the tag. No event of its own; `GenerateItrs` makes the new travelers |
| `WithdrawCertificate` | Withdraws the last signature of the subsystem, with a reason. Writes `System.CertificateWithdrawn`. The signature stays in the history; the step gets a new attempt |

A person who holds the word is offered the three on a subsystem (web, terminal) and nothing on a system. `RedoItrs` is
offered only to a person who may also void a traveler. `WithdrawCertificate` is offered only while a signature stands.

## Members and ITRs
A member is a tag with a `belongs_to` link of source `module` to the subsystem; a manual link is not a
member, and the generic link commands cannot change a member link. A tag belongs to one subsystem.
`AssignMembers` and `RemoveMembers` ask no engineering word: the module writes the link (ADR-0090 d4).
An ITR route is a route of a package in force for `engineering.Tag` with the tag's class as subtype. A
member reads as `ended`, `itrs` (live traveler on its class's one ITR route), `other_route` (live
traveler on anything else: not done), `no_route`, `no_class` (no class code and no traveler),
`ambiguous` or `due`.

## What holds the certificate
While a check does not pass, the signed steps of the subsystem's traveler are neither recorded,
confirmed nor waived, and the traveler does not complete (the route's fixed text). Refusing is free.
`holds.checks_of` computes the checks and `holds.blockers` turns them into step keys.

| Check | Does not pass when |
|---|---|
| `readable` | A tag or item is left out by the class filter, or a package in force cannot be read. No check then has a number or an item |
| `tags` | The subsystem has no member |
| `current` | A member tag was replaced or deleted |
| `itrs` | A member is `due`, `other_route`, `ambiguous` or `no_class`, an `itrs` member has a step not confirmed or waived (or cannot be read in full), or no member is `itrs`. A `no_route` member does not count |
| `category_a` | A category A punch item (Open or Cleared) or open deficiency is on the subsystem or a member, or came from a failed inspection of a traveler of one |
| `sheets` | A confirmed ITR step of a counted member names a check sheet that was sent again, returned or voided after the step was recorded. The items are tag numbers |
| `walkdown` | The newest walkdown of a recorded, unsigned step has a failed answer, cannot be read, or was sent again, returned or voided. No walkdown yet passes |

The checks are read at the lowest class whoever asks, so every reader and signer gets one answer.

## The page of a subsystem
Web, terminal and `tl completions show` have three tables; a system has none, and a table with no row
is left out. MCP returns none.

| Table | What it says |
|---|---|
| Tags | The first 200 members the reader sees, by number: class, ITR steps confirmed or waived, status |
| Before mechanical completion | The checks above as `ok` or `blocked`, with a count and the first 20 keys. The same for every reader |
| Certificate | Per signed step: recorded by, signed or waived by and on, the tags put in and taken out since (ledger order, as the reader sees them), the counts the signature covered and whether its records still match (`no change` or `changed since signing`; `n/a` when the lowest reader cannot check them), and the category A items open now. A withdrawal shows who, when and why. A step opened again after its signature shows no signature until it is signed again |

On a turnover step the web evidence list holds only the check sheets about the subsystem or its
traveler.

## Words
`completions.view` (read), `completions.system.edit` (user), `completions.cert.sign` (controller). `RedoItrs` also
asks the route word `route.traveler.void`.

## Confidentiality
A system names no subject and is at the lowest class (ADR-0090 decision 9): no confidentiality source
and no subject link. A tag the viewer may not read answers as a number that does not exist, and is in no
member list, plan, refusal or count.

## Known limits (slice 1)
ITR routes hold construction checks only. The sample
package has ITRs for pumps, motors and valves; a tag of another class does not hold the certificate. How to work with
these limits: [runbook](../../runbooks/completions.md). Names and texts: [reference](../../reference/completions.md).
