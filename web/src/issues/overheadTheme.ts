/**
 * The colour system of the exported issue pages (the overhead page and the field page): one set of custom properties on :root, a real dark theme
 * for `prefers-color-scheme: dark`, and the black-on-white set of Sun mode. Every chrome surface and every text colour in the page CSS reads these;
 * nothing else sets a text colour on a page surface. Contrast (checked by bench/lib-contrast.mjs, run by bench/smoke-field-marks.mjs):
 * --tx on --bg, --sf, --s2, --rh and --rs is 7:1 or better; --mu, --ac and the status text colours are 4.5:1 or better on
 * the same surfaces, in light, dark and Sun. Short names keep the page small: --bg page, --sf surface (card, sheet, list, bar, panel, button), --s2 table head,
 * --tx text, --mu muted text, --bd border, --bs control border and grip, --ac accent (links, pressed button), --oa text on --ac, --hv hover and chip,
 * --rh and --rs row highlight and selected row, --wb/--wt, --eb/--et, --ob/--ot background and text of a warning, an error and a success.
 *
 * The plan and the pictures (the map, the 3D picture, the picture in picture, the scale bar and north arrow boxes, the captions over them) are LIGHT
 * panes in every theme: their drawing is made for a light ground, so their text carries its own light halo or chip and does not read these tokens.
 */
export const THEME_CSS = `:root{color-scheme:light;--bg:#eef0f3;--sf:#fff;--s2:#f1f3f6;--tx:#1c2430;--mu:#455163;--bd:#d3d8df;--bs:#8793a2;--ac:#0a4cc0;--oa:#fff;--hv:#e6eefc;--rh:#fff0c9;--rs:#ffe29a;--wb:#fff4d6;--wt:#7a5000;--eb:#ffe3e0;--et:#a8231b;--ob:#e4f3e6;--ot:#17703a}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0e1217;--sf:#182029;--s2:#212b36;--tx:#eef2f6;--mu:#b3becb;--bd:#364250;--bs:#6a7888;--ac:#8ab4f8;--oa:#0a1626;--hv:#243346;--rh:#3b3519;--rs:#4d4220;--wb:#3a3010;--wt:#f0c060;--eb:#45201d;--et:#ff9b92;--ob:#17331f;--ot:#6fd08c}}
html.xo-sun{color-scheme:light;--bg:#fff;--sf:#fff;--s2:#fff;--tx:#000;--mu:#000;--bd:#000;--bs:#000;--ac:#000;--oa:#fff;--hv:#fff;--rh:#fff;--rs:#fff;--wb:#fff;--wt:#000;--eb:#fff;--et:#000;--ob:#fff;--ot:#000}`;
