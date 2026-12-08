# P2-VP1 STATE  r=1 base=8721ad31 C=0 ck=- gate=n/a wt=/home/user/wt/p2-vp1
## BOARD
S1 p todo f - CREATE_UI, new/{command} routes, req and WO web pages
T01 t todo f - three requisition forms; after S1
T02 t todo l - tl-api dependency on tl-mod-requisitions
PHOTO-1a p blk f - held: owner APPROVALS line, ADR-0033 decision 7
## DEC
D1 2026-12-08 owner accepted ADR-0033 decision 8 (CREATE_UI forms from command models); rest of ADR proposed
D2 2026-12-08 owner Q7: keep EXIF GPS as uploaded; Q1 Models (lite); Q4 requisitions, punch, RFI, inspection
## SEC
(none yet; plan Sec rows S1-S7 belong to later waves)
## OPEN
Q1 ADR-0033 revision for external model files needs owner read before acceptance raised orch
## NEXT
1. r1 supervisor writes S1 piece spec and T02 ticket; stages T01 after S1 interface is in the tree
## REFS
docs/build-spec/tranche-2026-12-08.md section 5; ADR-0033 decisions 7 and 8; packages/tl-web actions.py present.py
## TRAPS
none
