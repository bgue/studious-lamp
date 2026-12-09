# Shots

A shot is a saved view with more fields: the camera as angles, a caption, a 4D date, tags, notes and the settings of the still it makes. There is one store: the Views panel, `xray-views/1` files, the `views.*` operators and the shot operators all read and write the same list. A file written before shots existed loads unchanged; a shot written by this version loads in an older viewer with the extra fields left out.

Open the Views panel, then the `...` menu of a row: **Edit shot...** opens the form, **Take still...** makes a picture.

## Fields

The table is made from the shot registry (`src/shots/registry.ts`), the same list the Edit shot form, `shot.describe` and `shot.set` use. `tests/shots-docs.test.ts` fails when it is out of date; regenerate it with `UPDATE_DOCS=1 npx vitest run tests/shots-docs.test.ts`.

<!-- shot-fields:start -->
| Path | Group | Type | Default | Kind | What it is |
| --- | --- | --- | --- | --- | --- |
| `camera.azimuth` | Camera | angle -180..180 deg | 0 | angle, computed from the camera | The compass bearing the camera looks towards: 0 north, 90 east, 180 south, -90 west. Any number wraps into -180 to 180. |
| `camera.distance` | Camera | number 0.01..1000000 m | 15 | angle, computed from the camera | How far the camera stands from its target, in metres. The direction stays. |
| `camera.elevation` | Camera | angle -90..90 deg | 0 | angle, computed from the camera | How high the camera stands above the level of the target: 0 level, 90 straight above (Top), -90 straight below. |
| `camera.fov` | Camera | angle 1..170 deg | 50 | stored | The vertical opening of the lens in degrees. A small value zooms in. The lens field shows the same value in millimetres. |
| `camera.lens` | Camera | number 4..2000 mm | 25.7341 | angle, computed from the camera | The focal length of a 35 mm camera that sees the same height as the field of view. 24 is wide, 50 is normal, 135 is long. |
| `camera.ortho` | Camera | yes/no | false | stored | On: parallel lines stay parallel, as in a drawing. The viewer does it with a very narrow lens. |
| `camera.position` | Camera | vec3 m | [10,8,10] | stored | Where the camera stands, in viewer metres (x east, y up, z south). Prefer the angle fields to move it round the target. |
| `camera.roll` | Camera | angle -180..180 deg | 0 | angle, computed from the camera | Turns the picture about the line of sight. A positive value turns it clockwise. 0 keeps the horizon level. |
| `camera.target` | Camera | vec3 m | [0,0,0] | stored | The point the camera looks at, in viewer metres. The angles turn the camera about it. |
| `camera.up` | Camera | vec3 | [0,1,0] | stored | The direction that points up on the screen. It is [0, 1, 0] unless the camera is rolled. |
| `caption.subtitle` | Caption | text | "" | optional | A second line under the title of a still. |
| `caption.title` | Caption | text | "" | optional | A title drawn over a still of this shot when the output has the caption on. |
| `exploded` | Content | yes/no | false | optional | On: the model is shown exploded by storey when the shot is restored. |
| `fourdDate` | Content | text | "" | optional | The date of the construction schedule this shot is about, as YYYY-MM-DD. It is a label for now: restoring the shot does not move the 4D clock. |
| `name` | Name | text | "View" | stored | The name of the shot. It is unique in the list and gives the file name of its still. |
| `notes` | Content | text | "" | optional | A note kept with the shot. It is not drawn in a still. |
| `output.background` | Output | colour | "#ffffff" | optional | A colour that replaces the background of the view in a still. Clear it to keep the background of the view. |
| `output.format` | Output | one of png\|jpg | "png" | optional | png keeps every pixel exact and can be transparent. jpg is smaller. |
| `output.height` | Output | integer 0..16384 px | 0 | optional | The height of a still in pixels. 0 takes the height of the window times the scale. |
| `output.hud` | Output | yes/no | false | optional | Draws the caption title and subtitle over the still. |
| `output.scale` | Output | number 0.1..8 | 1 | optional | Times the window size, for a side that is 0. 2 makes a still twice as wide and as high as the window. |
| `output.transparent` | Output | yes/no | false | optional | A png with no background behind the model. The background colour is then not used. |
| `output.width` | Output | integer 0..16384 px | 0 | optional | The width of a still in pixels. 0 takes the width of the window times the scale. |
| `pins` | Content | list of text | [] | optional | The IFC GlobalIds that are pinned (kept solid) when the shot is restored. |
| `preset` | Content | text | "" | optional | The id of the preset that was marked active when the shot was saved. It is shown, not applied. |
| `selection` | Content | list of text | [] | stored | The IFC GlobalIds that are selected when the shot is restored. |
| `tags` | Content | list of text | [] | optional | Words to pick shots by, such as plan or report. Lower case; `still.batch` takes shots by tag. |
| `visibility.ids` | Content | list of text | [] | optional | The IFC GlobalIds that the hides mode applies to. |
| `visibility.mode` | Content | one of hide\|show | "hide" | stored | hide: the listed elements are hidden. show: only the listed elements stay visible (an isolate). |
<!-- shot-fields:end -->

## View settings

Every `view.*` setting that a film may change (the ones with "yes" in the film column of `settings.md`: `view.xray.enabled`, `view.sightlines.alphaMax`, `view.modes.peel.slope` ...) is also a field of a shot, in the group **View settings**, with the same type, range and help. `shot.set(shot = "A", path = "view.modes.peel.slope", value = 0.4)`, `shot.get`, `shot.describe` (group `View settings`) and `diffShots` work with them like with any field; `null` takes the setting out of the shot.

The values are kept in the shot's params snapshot under the OLD params paths (`viewModes.peel.slope`, `sightlines.alphaMax`, `xray`), so a viewer without this feature restores the same shot. A snapshot that does not mention a setting leaves it as it is when the shot is restored; such a field reads as the default. In the Edit shot form the group **View settings** is folded and lists only the settings the shot sets to a value other than the default; **Add setting...** picks another one. `shot.get` with no `paths` returns the settings the shot sets, not every one.

## Angle conventions

The camera is described by the point it looks at (the target) and four numbers. They are computed from the stored camera and written back to it, so nothing is stored twice.

```text
        north (-Z in the viewer)         azimuth 0    = Front   (camera on the south side, looking north)
            ^                            azimuth 90   = Left    (camera on the west side)
            |                            azimuth 180  = Back
   west <---+---> east (+X)              azimuth -90  = Right   (camera on the east side)
            |                            elevation 90 = Top, -90 = Bottom
          south (+Z)                     iso = Top Front Right: azimuth -45, elevation 35.26
```

- **azimuth** is the compass bearing the camera looks towards, in degrees: 0 north, 90 east, 180 south, -90 west. It is always in the range -180 to 180; any number you give wraps.
- **elevation** is the height angle of the camera above the level of the target: 0 level, 90 straight above looking down, -90 straight below. The range is -90 to 90.
- **roll** turns the picture about the line of sight; positive turns it clockwise. At elevation 90 or -90 the up of the picture follows the azimuth, so there is no flip at the poles.
- **distance** is in metres from the camera to its target.
- **lens** is the focal length of a 35 mm camera that sees the same height: `lens = 12 / tan(fov / 2)` with `fov` the vertical field of view. 50 degrees is 25.7 mm, 27 degrees is 50 mm. Give `fov` or `lens`, not both.
- North is the project north by default. `north: "true"` in `shot.get` and `camera.angles` counts from true north using the bearing of the map alignment, or `trueNorth` in degrees.

## Operators

All have a palette entry and an MCP tool. The read and view ones can also be run from a script; the write ones cannot.

| Operator | What it does |
| --- | --- |
| `shot.list`, `shot.get`, `shot.describe` | List the shots (optionally by tag), read fields by path, describe every field. |
| `shot.go` | Restore a shot; the camera flies there over `over` seconds. |
| `camera.get` | The live camera as position, target, lens and angles. |
| `camera.angles` | Set any of azimuth, elevation, distance, roll, fov or lens of the live camera. |
| `camera.named` | Turn to top, bottom, front, back, left, right or an iso corner, optionally fitting the selection or the model. |
| `shot.save`, `shot.set`, `shot.rename`, `shot.duplicate`, `shot.delete`, `shot.move` | Edit the list. `shot.set` takes a field path and a value that is checked against the table above. |
| `still.take` | Save a picture of a shot, or of the current view, as png or jpg at a width and height, with a background or transparent, with the caption if asked. The screen keeps its size. |
| `still.batch` | One still per shot, picked by name, by tag or all, in one zip. |

Options a shot and a call leave out come from the settings `film.still.width`, `film.still.height`, `film.still.format`, `film.still.background`, `film.still.transparent` and `film.still.hud` (1920 x 1080, png). A width or height given alone keeps the aspect of the window.

`export picture(name = "p1", width = 1920, height = 1080, format = "jpg")` in a script uses the same renderer.

## Script

```xrayanim
fly to shot "Entrance" over 3 seconds
camera azimuth 45 elevation 30 distance 20 m over 2 seconds
camera iso ne fit model over 2 seconds
camera top fit selection
export picture(name = "plan", width = 3840, height = 2160)
```

The grammar is in `animation-script-ext-shots.md`.
