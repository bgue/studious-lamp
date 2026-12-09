# Fragment grammar, `tlf:1`

Status: frozen at version 1 (the parser is merged). Source of every rule: ADR-0033 decision 1. The parser is
`tl_core/locators/fragment.py`; its tests read the vector file `fragment-vectors.json` beside this page, which is the
source of truth. If this page and the vector file disagree, the vector file is right and this page is fixed.

## Grammar

```
fragment = "tlf:1/" kind "/" doc "@" rev [ "?" param *( "&" param ) ]
kind     = "m" (model) | "d" (drawing)      doc = record id of the document (26-character id)
rev      = revision record id | "~"         "~" floats to the current revision the reader may see
model params, in this order, each at most once:
  s=<scope id>                  a mini-model scope (26-character id)
  e=<gid>*("."<gid>)            1 to 200 element ids; gid = [0-3][0-9A-Za-z_$]{21} (IFC GlobalId), no repeats
  b=minx,miny,minz,maxx,maxy,maxz        section box, model units, min < max on each axis
  c=p,<pos x,y,z>,<target x,y,z>,<up x,y,z>,<fov 1..179>  or  c=o,<pos>,<target>,<up>,<scale > 0>
drawing params: p=<page 1..9999> then r=x0,y0,x1,y1 (fractions 0..1 of the page, origin top left, x0<x1, y0<y1)
number   = ["-"] 1*7DIGIT ["." 1*4DIGIT]    no exponent, no "+", no leading zeros, no "-0"
```

Each `<pos>`, `<target>` and `<up>` is three numbers; `c=p` takes the field of view last, `c=o` the scale last.
`kind` `m` takes only model params (`s`, `e`, `b`, `c`); `kind` `d` takes only `p` and `r`.

## Parsing and refusal

- One pure function in `tl_core/locators/fragment.py` parses and prints. The printed form is canonical and is the
  only form stored or compared.
- Refused: more than 6 000 characters; any byte outside printable ASCII; any `%` (no percent-encoding exists in the
  grammar); an unknown key; a repeated key; keys out of order; a model key on a drawing or the reverse; `r` without
  `p`; more than 200 ids; a bad id shape; the bad numbers, boxes, cameras, pages and regions named in the table below.
- Element ids are opaque. They are format-checked, stored and handed back. They are never looked up in a model,
  counted or mapped to model content. The one use (added 2026-12-09): the reverse read compares them, as strings,
  with the ids stored in the `xref` values of records the reader can read. There is still no element index.
- The syntax check uses the string alone. Every check after it reads data as the signed-in reader.
- The person sees one text for every refusal, malformed or not: **"That location is not available."** The API
  answers 422 `fragment_malformed` for a syntax failure and 404 `fragment_not_available` for everything else, both
  with that text and nothing more.

## Canonical form

The canonical print is the one spelling of a valid fragment. Two fragments that name the same place have the same
canonical print, and a fragment is stored, logged and compared only in that form. Numbers are strict: no exponent,
no `+`, no leading zeros, no `-0`, at most seven integer digits and four fraction digits. Parameters appear in the
grammar's order. The eight worked examples below are already canonical, and each accepted vector in
`fragment-vectors.json` gives its canonical print beside its input.

## Worked examples

`D`, `R` and `S` stand for 26-character ids; `G1` to `G3` stand for GlobalIds such as `2O2Fr$t4X7Zf8NOew3FLOH`.
The inputs below are the `input` values of vectors `ex1` to `ex8` in `fragment-vectors.json`.

| # | Input (vector) | Means |
|---|---|---|
| 1 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~` (ex1) | The whole model, current revision |
| 2 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@01ARZ3NDEKTSV4RRFFQ69G5FAW` (ex2) | The model pinned to revision R |
| 3 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~?s=01ARZ3NDEKTSV4RRFFQ69G5FAX` (ex3) | Mini-model scope S of the current revision |
| 4 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@01ARZ3NDEKTSV4RRFFQ69G5FAW?e=2O2Fr$t4X7Zf8NOew3FLOH` (ex4) | One element |
| 5 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@01ARZ3NDEKTSV4RRFFQ69G5FAW?s=01ARZ3NDEKTSV4RRFFQ69G5FAX&e=2O2Fr$t4X7Zf8NOew3FLOH.0123456789abcdefghijkl.3_$ABCDEFGHIJKLMNOPQRS` (ex5) | Three elements inside a scope |
| 6 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@01ARZ3NDEKTSV4RRFFQ69G5FAW?e=2O2Fr$t4X7Zf8NOew3FLOH&b=10.5,-4,100,22.5,8,106.25&c=p,30,-12,110,16,2,103,0,0,1,60` (ex6) | Element, section box, perspective camera |
| 7 | `tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~?c=o,0,0,150,0,0,100,0,1,0,45` (ex7) | Plan view, orthographic camera |
| 8 | `tlf:1/d/01ARZ3NDEKTSV4RRFFQ69G5FAV@01ARZ3NDEKTSV4RRFFQ69G5FAW?p=2&r=0.41,0.22,0.47,0.28` (ex8) | A region of page 2 of a drawing revision |

## Reason classes

Every word of the parser's `REASONS` set is a class of refusal. The second column names the first refused vector in
`fragment-vectors.json` for that class, and the third gives its `note`. A refusal of any class answers with the one
text, "That location is not available.", and never with the class name.

| Reason | First refused vector | Note of that vector |
|---|---|---|
| `empty` | r-empty | Empty string |
| `too_long` | r-too-long-6001 | 6001 characters |
| `bad_char` | r-bad-char-nonascii | A non-ASCII character |
| `percent` | r-percent | No percent-encoding exists |
| `bad_prefix` | r-bad-prefix-v2 | Another version |
| `bad_kind` | r-bad-kind-x | Unknown kind |
| `bad_doc` | r-length-6000-edge | 6000 characters pass the length check and fail on the doc |
| `bad_rev` | r-bad-doc-no-at | No at sign: the doc is right, the revision is missing |
| `malformed` | r-malformed-trailing-q | Trailing question mark |
| `unknown_key` | r-unknown-key | Unknown key |
| `repeated_key` | r-repeated-key | Scope twice |
| `key_order` | r-key-order-e-before-s | Scope comes first |
| `kind_mismatch` | r-kind-mismatch-page-on-model | A drawing key on a model |
| `r_without_p` | r-r-without-p | Region needs a page |
| `too_many_ids` | r-too-many-ids-201 | Two hundred and one ids |
| `repeated_id` | r-repeated-id | An id twice |
| `bad_id` | r-bad-id-first-char | A GlobalId starts with 0 to 3 |
| `bad_number` | r-bad-number-trailing-zero-box | Trailing zero in a box coordinate |
| `bad_box` | r-bad-box-equal | min equals max on x |
| `bad_camera` | r-bad-camera-fov-0 | Field of view 0 |
| `bad_page` | r-bad-page-0 | Page 0 |
| `bad_region` | r-bad-region-x-equal | x0 equals x1 |

## The refusal text

Every refusal, of every class, shows exactly: **That location is not available.** Nothing else is added: no class,
no position in the string, no hint about whether the place exists.

## Where the rules are read

The vector file is the one source. The parser tests read `fragment-vectors.json` and check each accepted vector's
canonical print and each refused vector's reason class. This page and the kit cannot drift from the parser, because
both follow that file.
