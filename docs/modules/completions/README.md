# Module spec: completions

Status: slice 1 (P2-COMPLETIONS-S2). Brief sections: §9 M8. Decisions: ADR-0090.

## Purpose
Systems and subsystems of a project, and the certificate of a subsystem as a signed step of its
turnover traveler.

## Record types
| Type | Purpose | Workflow |
|---|---|---|
| `completions.System` | A system or a subsystem (one level of parent); key is the client's number | none |

## Command
`CreateSystem` (word `completions.system.edit`, proposable as `propose_system`). A subsystem gets its
turnover traveler (route `subsystem-turnover`, one step `mc`, sign word `completions.cert.sign`) in the
same unit of work; a system gets none.

## Words
`completions.view` (read), `completions.system.edit` (user), `completions.cert.sign` (controller).

## Confidentiality
A system names no subject and is at the lowest class (ADR-0090 decision 9): no confidentiality source
and no subject link.
