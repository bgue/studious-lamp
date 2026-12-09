# Animation script: the shots extension

The shots extension turns the camera by angles or by a named view, the same angles a saved view (a shot) shows in its Edit shot dialog. See `shots.md` for the conventions and the operators; this page is the script side.

See `animation-script-grammar.md`, section 13, for the index of the extension pages.

## The grammar

```ebnf
Camera        ::= "camera" CameraPart+                             /* any order, each part at most once, at least one part */
CameraPart    ::= "azimuth" Expr "degrees"?                        /* the compass bearing the camera looks towards: 0 north, 90 east, -90 west */
                | "elevation" Expr "degrees"?                      /* -90 to 90: 90 looks straight down */
                | "roll" Expr "degrees"?                           /* positive turns the picture clockwise */
                | "distance" Length                                /* from the camera to its target; a unit is needed: 20 m */
                | "lens" Expr "mm"?                                /* the 35 mm equivalent focal length, 4 to 2000 */
                | "fov" Expr "degrees"?                            /* the vertical field of view, 1 to 170; not with lens */
                | CameraView
                | "fit" ( "selection" | "model" )                  /* only with a named view */
                | OverOpt
CameraView    ::= ( "top" | "bottom" | "front" | "back" | "left" | "right" | "iso" ( "ne" | "nw" | "se" | "sw" )? )
```

`iso` alone is `iso se`, the Top Front Right corner of the view cube. `iso ne` and its kin name the side the camera stands on.

## What the words mean

- `camera azimuth 45 elevation 30` turns the camera about its target. An angle you leave out stays as it is. The move swings round the short way, so `azimuth 350` from 10 turns 20 degrees, not 340.
- `camera top`, `camera iso ne` and the rest turn to the view of the cube. Without `fit` the target and the distance stay. With `fit selection` or `fit model` the selection or the model fills the picture. `roll`, `distance`, `lens` and `fov` can go with a view; `azimuth` and `elevation` cannot.
- `over 2 s` is the time of the move; without it 2 seconds.
- `fly to shot "Name" over 3 seconds` flies to the camera of a saved view or shot (it is `fly to view`, and is written that way when a film is turned back into a script). Nothing else of the shot is applied.

## Example

```xrayanim
camera iso ne fit model over 2 seconds
camera azimuth 90 over 3 seconds
camera azimuth 180 elevation 15 distance 12 m over 3 seconds
camera top over 2 seconds
fly to shot "Entrance" over 3 seconds
```
