// The console's own line icons (24 × 24 grid, 1.75 stroke, round ends), drawn for this page; built with
// createElementNS, never parsed from HTML. Each icon is a list of shapes: a path string, or [tag, attributes].

const NS = "http://www.w3.org/2000/svg";

const ICONS = {
  class: ["M3 5.5A1.5 1.5 0 0 1 4.5 4h15A1.5 1.5 0 0 1 21 5.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 14.5z",
          "M12 16v4", "M8 20h8", "M10.5 8v4l3.5-2z"],
  sets: ["M12 3.5 3.5 8l8.5 4.5L20.5 8z", "M3.5 12l8.5 4.5 8.5-4.5", "M3.5 16l8.5 4.5 8.5-4.5"],
  ai: ["M12 3.5l1.6 4.4 4.4 1.6-4.4 1.6L12 15.5l-1.6-4.4-4.4-1.6 4.4-1.6z", "M18.5 15v4", "M16.5 17h4",
       "M5.5 16.5v3", "M4 18h3"],
  results: ["M4 20h16", "M6.5 20v-7", "M11 20V6", "M15.5 20v-10", "M20 20v-4"],
  settings: ["M4 6.5h8.5", "M16.5 6.5H20", "M4 12h2.5", "M10.5 12H20", "M4 17.5h11", "M19 17.5h1",
             ["circle", {cx: 14.5, cy: 6.5, r: 2}], ["circle", {cx: 8.5, cy: 12, r: 2}],
             ["circle", {cx: 17, cy: 17.5, r: 2}]],
  about: [["circle", {cx: 12, cy: 12, r: 8.5}], "M12 11v5", "M12 8h.01"],
  folder: ["M3.5 7A1.5 1.5 0 0 1 5 5.5h4l2 2h8A1.5 1.5 0 0 1 20.5 9v8.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"],
  file: ["M14 3.5H7A1.5 1.5 0 0 0 5.5 5v14A1.5 1.5 0 0 0 7 20.5h10a1.5 1.5 0 0 0 1.5-1.5V8z", "M14 3.5V8h4.5",
         "M9 13h6", "M9 16.5h4"],
  more: [["circle", {cx: 6, cy: 12, r: 1.25, fill: "currentColor"}], ["circle", {cx: 12, cy: 12, r: 1.25, fill: "currentColor"}],
         ["circle", {cx: 18, cy: 12, r: 1.25, fill: "currentColor"}]],
  "chevron-right": ["M9.5 6l6 6-6 6"],
  "chevron-left": ["M14.5 6l-6 6 6 6"],
  "chevron-down": ["M6 9.5l6 6 6-6"],
  "arrow-up": ["M12 19V5", "M6.5 10.5 12 5l5.5 5.5"],
  "arrow-down": ["M12 5v14", "M6.5 13.5 12 19l5.5-5.5"],
  eye: ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z", ["circle", {cx: 12, cy: 12, r: 3}]],
  "eye-off": ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z", ["circle", {cx: 12, cy: 12, r: 3}],
              "M4 4l16 16"],
  plus: ["M12 5v14", "M5 12h14"],
  upload: ["M12 15V4.5", "M7.5 9 12 4.5 16.5 9", "M5 15.5v2A1.5 1.5 0 0 0 6.5 19h11a1.5 1.5 0 0 0 1.5-1.5v-2"],
  download: ["M12 4.5V15", "M7.5 10.5 12 15l4.5-4.5", "M5 15.5v2A1.5 1.5 0 0 0 6.5 19h11a1.5 1.5 0 0 0 1.5-1.5v-2"],
  copy: ["M9 9.5A1.5 1.5 0 0 1 10.5 8h8A1.5 1.5 0 0 1 20 9.5v9a1.5 1.5 0 0 1-1.5 1.5h-8A1.5 1.5 0 0 1 9 18.5z",
         "M15.5 8V5.5A1.5 1.5 0 0 0 14 4H5.5A1.5 1.5 0 0 0 4 5.5V14a1.5 1.5 0 0 0 1.5 1.5H9"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  x: ["M6.5 6.5l11 11", "M17.5 6.5l-11 11"],
  trash: ["M4.5 7h15", "M9.5 7V4.5h5V7", "M6.5 7l.9 12.1A1.5 1.5 0 0 0 8.9 20.5h6.2a1.5 1.5 0 0 0 1.5-1.4L17.5 7",
          "M10 11v5.5", "M14 11v5.5"],
  edit: ["M4.5 19.5h4l10-10a2.1 2.1 0 0 0-3-3l-10 10z", "M14 8l2.9 2.9"],
  rename: ["M4 17.5h6", "M14.5 6.5 17.5 9.5", "M9.5 17.5 18.8 8.2a2.1 2.1 0 0 0-3-3L6.5 14.5v3z"],
  external: ["M13.5 4.5h6v6", "M19.5 4.5 11 13", "M17.5 14v4a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 18V8A1.5 1.5 0 0 1 6 6.5h4"],
  phone: ["M7 4.5A1.5 1.5 0 0 1 8.5 3h7A1.5 1.5 0 0 1 17 4.5v15a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 7 19.5z",
          "M11 17.5h2"],
  play: ["M8 5.5v13l10.5-6.5z"],
  stop: ["M6.5 8A1.5 1.5 0 0 1 8 6.5h8A1.5 1.5 0 0 1 17.5 8v8a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 16z"],
  refresh: ["M19.5 12a7.5 7.5 0 1 1-2.2-5.3", "M19.5 4.5v4h-4"],
  alert: ["M12 4 2.8 19.5h18.4z", "M12 10v4", "M12 17h.01"],
  info: [["circle", {cx: 12, cy: 12, r: 8.5}], "M12 11v5", "M12 8h.01"],
  "check-circle": [["circle", {cx: 12, cy: 12, r: 8.5}], "M8.5 12.3l2.4 2.4 4.6-5"],
  image: ["M4 6.5A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z",
          ["circle", {cx: 9, cy: 10, r: 1.5}], "M20 15.5l-4.5-4.5L6.5 19"],
  globe: [["circle", {cx: 12, cy: 12, r: 8.5}], "M3.5 12h17", "M12 3.5c2.3 2.4 3.4 5.2 3.4 8.5s-1.1 6.1-3.4 8.5c-2.3-2.4-3.4-5.2-3.4-8.5S9.7 5.9 12 3.5z"],
  link: ["M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1", "M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"],
  move: ["M3.5 7A1.5 1.5 0 0 1 5 5.5h4l2 2h8A1.5 1.5 0 0 1 20.5 9v8.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z",
         "M9.5 13.5h5.5", "M12.5 11l2.5 2.5-2.5 2.5"],
  duplicate: ["M8 8.5A1.5 1.5 0 0 1 9.5 7h9A1.5 1.5 0 0 1 20 8.5v10a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 8 18.5z",
              "M16 7V5.5A1.5 1.5 0 0 0 14.5 4h-9A1.5 1.5 0 0 0 4 5.5v10A1.5 1.5 0 0 0 5.5 17H8", "M14 11v5", "M11.5 13.5h5"],
  report: ["M14 3.5H7A1.5 1.5 0 0 0 5.5 5v14A1.5 1.5 0 0 0 7 20.5h10a1.5 1.5 0 0 0 1.5-1.5V8z", "M14 3.5V8h4.5",
           "M9 17v-2.5", "M12 17v-5", "M15 17v-3.5"],
  wifi: ["M4 9.5a12 12 0 0 1 16 0", "M7 12.8a7.5 7.5 0 0 1 10 0", "M10 16a3 3 0 0 1 4 0", "M12 19h.01"],
  cloud: ["M7 18.5h10a4 4 0 0 0 .6-8A5.5 5.5 0 0 0 7 9.2a4.7 4.7 0 0 0 0 9.3z"],
  search: [["circle", {cx: 10.5, cy: 10.5, r: 6}], "M15 15l5 5"],
  key: [["circle", {cx: 8, cy: 15, r: 3.5}], "M10.5 12.5 19 4", "M16 7l2.5 2.5", "M13.5 9.5 15.5 11.5"],
};

export function icon(name, size = 16) {
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({width: size, height: size, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", "stroke-width": 1.75, "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true", focusable: "false", class: "icon"})) svg.setAttribute(k, String(v));
  for (const shape of ICONS[name] || []) {
    const [tag, attrs] = typeof shape === "string" ? ["path", {d: shape}] : shape;
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    svg.append(node);
  }
  return svg;
}

export const ICON_NAMES = Object.keys(ICONS);
