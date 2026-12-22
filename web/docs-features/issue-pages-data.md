# The data in the issue pages: `xray-issues-page/1`

Every issue page X-ray exports carries ONE public data block that another app can read: the overhead table page, the GPS walking page, the page with 3D pictures, the field pages, and the overhead SVG. The block is versioned, it is the same in every page type, and it holds exactly what the page shows of each issue.

- Schema: `web/public/schemas/xray-issues-page-1.schema.json` (JSON Schema 2020-12).
- Reference reader: `xray extract page.html --out DIR` (plain Node, `web/tools/xray/extract.mjs`).
- Made by: `web/src/issues/overheadPayload.ts`.

The page's own scripts read this block too (the properties panel, Nearby, the live map and the 3D picture take their issues, positions, places and picture sizes from it), so there is one copy of the data. What is left in private blocks is what only the scripts need and no other app can use: the picture bytes of photos (`xo-pp-data`, which the `ref` of a photo points at), the position of each pin on each 3D picture (`xo-shots`) and the settings of the live map (`xo-geo`). They may change at any time. Read `xray-issues` only.

## Where it is

HTML:

```html
<script type="application/json" id="xray-issues" data-format="xray-issues-page/1">{"format":"xray-issues-page/1", ...}</script>
```

SVG, inside the root element:

```xml
<metadata id="xray-issues" data-format="xray-issues-page/1">{"format":"xray-issues-page/1", ...}</metadata>
```

The JSON has no line breaks and is safe inside `<script>`: `<` is written `\u003c` and the line separators U+2028 and U+2029 as escapes, so a title that holds `</script>` cannot end the block. In SVG the same text is escaped as XML text (`&amp;`, `&lt;`, `&gt;`); decode that first, then parse the JSON.

## What is in it

```
{ "format": "xray-issues-page/1",
  "made": "2026-12-19T20:25:23.516Z",
  "generator": "X-ray viewer 57",                      the number only when the build knows it
  "model": { "name": "AC20-FZK-Haus", "files": ["AC20-FZK-Haus.ifc"] },
  "page": { "title", "region", "regionText", "filter", "subset"?, "dispatch"?: { "tasks", "opportunistic", "radius", "levels", "order"?, "walk"?, "time"?, "params"? }, "file"?, "since"?: { "date", "new", "changed", "gone" } },
  "frame": { "units": "m", "crs": "ifc-project", "georef"?: { "lat", "lon", "rotation", "scale", "shift": [x, y], "source" } },
  "images"?: [ ...pictures of the whole page: the 3D overview ],
  "issues": [ {
      "n", "guid", "key", "source"?, "externalId"?,
      "title", "type", "status", "priority"?, "due"?, "created"?, "modified"?, "level"?, "place"?, "model"?, "role"?, "distance"?, "nearTask"?, "walkStep"?, "walkLeg"?, "walkMinutes"?, "atMinute"?, "beyondBudget"?, "estimate"?: { "minutes", "basis", "rule"? }, "area"?, "stage"?, "description"?,
      "assignee"?, "createdBy"?, "modifiedBy"?,
      "position": { "x", "y", "z" }, "lat"?, "lon"?,
      "elements"?: [ GlobalIds the issue is anchored to ],
      "properties"?: [ { "set", "name", "value", "type"?, "unit"? } ],
      "links"?: [ { "label", "kind", "url" } ],
      "images"?: [ { "id", "kind", "ref", "mime", "width", "height", "takenAt"?, "lat"?, "lon"?, "caption"? } ],
      "since"?: "new" | "changed", "was"?: "the earlier status"
  } ],
  "gone"?: [ { "key", "n", "title", "status" } ] }
```

- **`n`** is the pin number on this page. The table row is `id="xo-r<n>"`, the pin on the plan is `id="xo-p<n>"`.
- **`guid`** is the issue's BCF topic guid. An issue list imported again gets new guids, so for identity use **`key`**: `<source>:<externalId>` in lower case when the import gave the issue an external id, else `guid:<guid>`. It is the same key the "what is new" comparison (`--since`, `issues-state.json`) uses.
- **`position`** is in the IFC project frame, metres, Z up (`frame.crs` = `ifc-project`), numbers rounded to the millimetre. **`lat`**, **`lon`** and **`frame.georef`** are on the GPS page only (they are the numbers that page maps with: where the model is on Earth, never where a device is).
- **`properties`** are typed as the issue model has them: a number is a JSON number (`{"set":"fzk-rfi","name":"Cost impact","value":1200,"type":"number","unit":"EUR"}`), a yes/no a boolean, a date a string `YYYY-MM-DD` with `"type":"date"`. `type` is one of `text`, `number`, `boolean`, `date`, `url`, `person`; `unit` is shown after a number and not converted. Long text values are cut at 300 characters. A page with the properties panel lists the issue's property sets; a page without it lists the property columns of its table.
- **`model`** is there when several models are loaded together (a federation): the file of the element the issue is anchored to, one of `model.files`. A page of one model has no `model` field.
- **`role`**, **`distance`** and **`nearTask`** are on a page made with dispatch (`--param dispatch=...`): `role` is `task` (a must-do issue) or `opportunistic` (within `dispatchRadius` metres in plan of a task, "if time"); an opportunistic issue has `distance`, the plan metres to the nearest task, and `nearTask`, that task's `n`. `page.dispatch` has the counts and the settings. A page without dispatch has none of these.
- **Walking order** (`dispatchOrder=walk`, the default of dispatch): the order is over straight plan distances, **not** a path around walls. `page.dispatch.order` is `walk`; `walk` has per task `{ "task", "stops", "metres" }`; `time` has `taskMinutes`, `ifTimeMinutes`, `walkMinutes`, `totalMinutes`, `proformaMinutes` and `issueMinutes` (the work by basis), `stopsFitted` and `stopsBeyond`; `params` has `walkSpeed`, `timeBudget`?, `proforma` (the table that applied), `estimateFrom`? and `levelStepPenaltyM`. Every issue has `estimate`: `basis` is `issue` (`rule` is `estimate` or the property of `estimateFrom`) or `proforma` (`rule` is the row of the table; a default, not measured). An opportunistic issue has `walkStep` (1 first, counted per task), `walkLeg` (metres), `walkMinutes` and `atMinute` (when work there starts, minutes from arrival at the first task), or `beyondBudget: true` instead. Tasks have `atMinute` too, and `walkLeg`/`walkMinutes` from the second task on. With `dispatchOrder=distance` none of these are present.
- **`description`**, **`stage`**, **`due`**, **`created`**, **`modified`**, **`area`** (the place in the partitions other than the level) and **`links`** are on pages that have the properties panel (the default). **`links`** are exactly the links the page shows (`https`, `http`, `mailto`; the "Record in..." link of an import is one of them); `--param links=false` leaves them out.
- **`since`** and **`was`** are on pages made with `--since`: `since` is `new` or `changed`, `was` the status of the earlier pack when the status differs. `page.since` has the counts and `gone` lists what the earlier pack had and this page does not (`key`, `n`, `title`, `status`).

## Pictures

Pictures are not copied into the block. An entry of `images` points at the element of the page that already holds the bytes:

| `kind` | what | `ref` |
| --- | --- | --- |
| `photo` | a photo of the issue (`--photos`) | `#xo-pp-data/pins/<n>/ph/<i>/s` |
| `shot` | the issue's own 3D picture (`--render` with `shots`) | `#xo-im-<n>` |
| `overview` | the 3D picture of the whole area (in the top-level `images`) | `#xo-im-a` |

`ref` is `#` and an element id. For a `<script type="text/plain">` element (`xo-im-...`) the text of the element is the picture. For a JSON block (`xo-pp-data`) the part after the id is a JSON Pointer (RFC 6901) into the parsed block; the value found there is the picture. Either way the picture is a **data URI**: `data:<mime>;base64,<base64>`. To decode, take the part after the first comma, base64-decode it, and write the bytes to a file (the `mime` of the entry says the type: `image/jpeg`, `image/png` or `image/webp`). These elements also carry `data-issue` (the pin number) and `data-image-kind` (`photo`, `shot`, `overview`). The ids of `images` entries are `p1`, `p2`... for photos, `shot` for the issue's 3D picture and `area` for the overview.

`xray extract` does all of this and writes `DIR/images/<n>-<id>.<jpg|png|webp>` (`page-area.webp` for the overview).

## Reading it

JavaScript (browser or Node with a DOM):

```js
const doc = new DOMParser().parseFromString(html, 'text/html');          // for an SVG: 'image/svg+xml'
const el = doc.getElementById('xray-issues');
const page = JSON.parse(el.textContent);
for (const i of page.issues) console.log(i.n, i.key, i.status, i.position.x, i.position.y, i.title);
const cost = page.issues[0].properties?.find((p) => p.name === 'Cost impact')?.value;   // a number
const img = page.issues[0].images?.[0];                                   // { ref: '#xo-im-1', ... }
if (img && !img.ref.includes('/')) console.log(doc.querySelector(img.ref).textContent.slice(0, 30));   // data:image/...
```

Python (standard library only; HTML):

```python
import json, re, base64, sys
html = open(sys.argv[1], encoding='utf-8').read()
m = re.search(r'<script[^>]*\bid="xray-issues"[^>]*>(.*?)</script>', html, re.S)
page = json.loads(m.group(1))
for i in page['issues']:
    print(i['n'], i['key'], i['status'], i['position'], i['title'])
# a picture: ref '#xo-im-3' -> the text of that element is a data URI
m = re.search(r'<script[^>]*\bid="xo-im-3"[^>]*>(.*?)</script>', html, re.S)
open('3.jpg', 'wb').write(base64.b64decode(m.group(1).split(',', 1)[1]))
```

For an SVG take the text between `<metadata id="xray-issues" ...>` and `</metadata>`, replace `&lt;`, `&gt;`, `&amp;` (in that order, `&amp;` last), and parse it the same way.

## Privacy

The block holds what the page shows and nothing more, under the filters the page applies:

- No property that the issue template marks private or that came in with `private: true`, and none whose name is a token, key or password.
- No person unless the export opted in to people: `assignee`, `createdBy` and `modifiedBy` (the last two on a page with the properties panel, which shows them), and properties that name a person (assigned to, inspector, e-mail...) or are typed `person`, are present only with that opt-in, and only when the page shows them. The names of comment authors are never in the block (comments are not).
- No comments, no labels, no viewpoints.
- No source tree of the model, no property index of the elements, no element names.
- No position of a GPS device: the GPS page keeps that in memory in the browser, never in the file.
- A photo's own position and time are in its image entry (the page shows them); the device and owner of the camera never are.

## Versions

`xray-issues-page/1` is the format name and the value of `format`. A change that only **adds** keys keeps `/1`: read the keys you know and ignore the others. A key that changes meaning, becomes required, changes type or goes away gets `/2`, and a page then carries `/2` (never both). The page-type specific blocks (`xo-pp-data`, `xo-geo`, `xo-shots`) are not part of this format.
