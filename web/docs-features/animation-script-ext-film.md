# Animation script: the film extension

The film extension adds what a recording needs besides the picture: subtitles, chapters and stills. They are saved next to the video by the Record button and by `xray film`:

- `<name>.vtt` holds the subtitles, `<name>.chapters.vtt` the chapters (WebVTT, as video players read them);
- `stills/<picture name>.png` is one file per `export picture`;
- `film.json` (the `xray film` command only) lists the duration, the chapters with their times, the stills and the diagnostics.

The subtitle file is written even when the export draws no HUD. A subtitle is not drawn into the picture: use `caption` for text that belongs in the frames.

See `animation-script-grammar.md`, section 13, for the index of the extension pages.

## The grammar

```ebnf
Subtitle      ::= "subtitle" Str ForOpt?
Chapter       ::= "chapter" Str
(* A still: the Export statement with the operator film.picture, short name picture:
   export picture(name = "pump-room"). No new production. *)
FilmOp        ::= "picture"                                        /* the short name of the operator film.picture */
```

## What the words mean

- `subtitle "text" for 4 seconds` shows the text for that time and waits for it, like `caption`. Without `for` the time is 2 seconds and one more second for every 15 characters, at most 8.
- `chapter "Title"` marks the time it is reached. It takes no time. A chapter lasts until the next one, the last until the end of the film.
- `export picture(name = "p101-exclusion")` saves the frame at that moment of the film as a PNG. The name is letters, digits, spaces, `-` and `_`, at most 80 characters. `hud = false` leaves the HUD out of that picture. Two pictures of the same name become `name.png` and `name-2.png`.
- With `xray film --stills-only` only the stills are made, no video.

## Example

```xrayanim
chapter "Pump area"
subtitle "Keep clear of the pump." for 3 seconds
chapter "Crane"
caption "The crane swing" for 2 seconds
```
