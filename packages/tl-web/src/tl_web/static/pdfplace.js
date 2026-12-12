// The place a link names in the PDF viewer: ?page= and &box= (ADR-0033 decision 2). Pure functions, no imports.
// Pages count from 1 at the top; a box is x0,y0,x1,y1 as fractions 0..1 of the page, origin top left.
const PAGE = /^[1-9][0-9]{0,3}$/;
const FRACTION = /^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)$/;

function parseBox(text) {
  if (text === null) {
    return null;
  }
  const parts = text.split(",");
  if (parts.length !== 4 || !parts.every((part) => FRACTION.test(part))) {
    return null;
  }
  const box = parts.map(Number);
  if (!box.every((n) => Number.isFinite(n) && n >= 0 && n <= 1)) {
    return null;
  }
  const [x0, y0, x1, y1] = box;
  if (!(x0 < x1) || !(y0 < y1)) {
    return null;
  }
  return box;
}

export function parsePlace(search, numPages) {
  const params = new URLSearchParams(search);
  const raw = params.get("page");
  let page = 1;
  if (raw !== null && PAGE.test(raw)) {
    page = Math.min(Number(raw), numPages);
  }
  return { page, box: parseBox(params.get("box")) };
}

export function boxPixels(box, width, height) {
  const [x0, y0, x1, y1] = box;
  return {
    x: Math.round(x0 * width),
    y: Math.round(y0 * height),
    width: Math.round((x1 - x0) * width),
    height: Math.round((y1 - y0) * height),
  };
}
