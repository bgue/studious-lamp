# The pinned public suffix list

`data/public_suffix_list.dat` is the Public Suffix List, copied unmodified (no edit, no re-save).
It is read once, at first use, by `origin.py`, to decide whether two hosts share a registrable
domain (ADR-0033 decision 5). No network read, no dependency.

| Item | Value |
|---|---|
| Source | https://publicsuffix.org/list/public_suffix_list.dat |
| Copied from | the `publicsuffix-list` package, version `0-unstable-2025-12-28` |
| List date | 2025-12-28 |
| Size | 329370 bytes |
| sha256 | `25d100199dd39263ee00b2b8a125a6a121905cefc814a7679ed3bbe135748ade` |

## Licence

The list is MPL-2.0 data, not code. This Source Code Form is subject to the terms of the Mozilla
Public License, v. 2.0. If a copy of the MPL was not distributed with this file, you can obtain one
at https://mozilla.org/MPL/2.0/. The notice is also the first lines of the data file itself.

## Changing it

A newer list arrives by a ticket: replace the file, update the date, size and hash above, and run
`packages/tl-core/tests/test_viewer_origin.py` (it fails while the hash and the file disagree).
Both the ICANN and the private sections are used, as a browser does, so a host on a shared
hosting suffix (for example a storage bucket domain) is its own registrable domain.
