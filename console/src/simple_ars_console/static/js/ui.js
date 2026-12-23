// Building blocks of the console page (docs/redesign/design.md §4). Areas build their views from these and
// from the classes in css/components.css. User text always goes in as text, never as HTML.
import {el, t} from "./core.js";
import {icon} from "./icons.js";

export {icon};

// btn("Save", {icon: "check", class: "primary small", id: "x", onclick}); with iconOnly the label becomes the
// button's aria-label and tooltip.
export function btn(label, opts = {}) {
  const {icon: name, iconOnly, class: cls, ...attrs} = opts;
  const classes = [cls || "", iconOnly ? "icon-only" : ""].join(" ").trim();
  const node = el("button", {type: "button", class: classes || null, ...attrs},
    name ? icon(name, opts.size || 16) : null,
    iconOnly ? null : label);
  if (iconOnly) {
    node.setAttribute("aria-label", label);
    if (!attrs.title) node.setAttribute("title", label);
  }
  return node;
}

// The top of an area: title, one line saying what the page is for, actions on the right.
export function pageHeader(title, desc, ...actions) {
  return el("div", {class: "page-head"},
    el("div", {class: "page-title"}, el("h2", {}, title), desc ? el("p", {class: "page-desc"}, desc) : null),
    actions.some(Boolean) ? el("div", {class: "page-actions"}, actions) : null);
}

export function panel(attrs, ...children) {
  const a = {...(attrs || {})};
  a.class = ["panel", a.class || ""].join(" ").trim();
  return el("div", a, children);
}

export function panelHead(title, hint, ...actions) {
  return el("div", {class: "panel-head"},
    el("div", {}, el("h3", {}, title), hint ? el("p", {class: "hint"}, hint) : null),
    actions.some(Boolean) ? el("div", {class: "actions"}, actions) : null);
}

// A settings-style section: title and description on the left, the controls on the right.
export function section(attrs, title, desc, ...body) {
  const a = {...(attrs || {})};
  a.class = ["section", a.class || ""].join(" ").trim();
  return el("section", a,
    el("div", {class: "section-info"}, el("h3", {}, title), desc ? el("p", {}, desc) : null),
    el("div", {class: "section-body"}, body));
}

export function badge(text, kind, attrs) {
  const a = attrs || {};
  return el("span", {...a, class: ["badge", kind || "", a.class || ""].join(" ").replace(/\s+/g, " ").trim()}, text);
}

export function liveDot() {
  return el("span", {class: "dot live", "aria-hidden": "true"});
}

const NOTICE_ICON = {info: "info", ok: "check-circle", warn: "alert", error: "alert"};

// A box with a colored rule: kind info, ok, warn or error.
export function notice(kind, ...children) {
  return el("div", {class: `notice ${kind || "info"}`, role: kind === "error" ? "alert" : null},
    icon(NOTICE_ICON[kind] || "info"), el("div", {class: "grow"}, children));
}

export function emptyState(iconName, title, text, ...actions) {
  return el("div", {class: "empty"},
    el("div", {class: "empty-icon"}, icon(iconName, 20)),
    el("div", {class: "empty-title"}, title),
    text ? el("p", {}, text) : null,
    actions.some(Boolean) ? el("div", {class: "actions"}, actions) : null);
}

export function skeleton(rows = 3) {
  return el("div", {class: "list", "aria-busy": "true"},
    Array.from({length: rows}, () => el("div", {class: "skeleton"})));
}

// ---- the ⋯ menu ------------------------------------------------------------------------------------------------

let openMenu = null;

function closeMenu(focusTrigger) {
  if (!openMenu) return;
  const {pop, trigger} = openMenu;
  pop.hidden = true;
  trigger.setAttribute("aria-expanded", "false");
  openMenu = null;
  if (focusTrigger) trigger.focus();
}

document.addEventListener("click", (e) => {
  if (openMenu && !openMenu.wrap.contains(e.target)) closeMenu(false);
}, true);
document.addEventListener("keydown", (e) => {
  if (!openMenu) return;
  const items = [...openMenu.pop.querySelectorAll("button:not(:disabled), a")];
  const at = items.indexOf(document.activeElement);
  if (e.key === "Escape") { e.preventDefault(); closeMenu(true); }
  else if (e.key === "ArrowDown") { e.preventDefault(); items[(at + 1) % items.length]?.focus(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); items[(at - 1 + items.length) % items.length]?.focus(); }
  else if (e.key === "Tab") closeMenu(false);
});

// items: [{label, icon, act, onclick, danger, disabled, href, attrs}] (href: a download link) (null entries are skipped, "-" is a divider).
// The trigger has data-act="more"; each item keeps its own data-act.
export function menu(label, items, attrs = {}) {
  const pop = el("div", {class: "menu", role: "menu", hidden: true});
  const trigger = btn(label, {icon: "more", iconOnly: true, class: `ghost ${attrs.small ? "small" : ""}`.trim(),
    "data-act": "more", "aria-haspopup": "menu", "aria-expanded": "false"});
  const wrap = el("div", {class: "menu-wrap"}, trigger, pop);
  for (const item of items) {
    if (!item) continue;
    if (item === "-") { pop.append(el("div", {class: "menu-sep", role: "separator"})); continue; }
    const node = item.href
      ? el("a", {class: "button", role: "menuitem", href: item.href, download: item.download ?? "",
                 "data-act": item.act, ...(item.attrs || {})}, item.icon ? icon(item.icon) : null, item.label)
      : btn(item.label, {icon: item.icon, class: item.danger ? "danger" : null, role: "menuitem",
                         "data-act": item.act, disabled: item.disabled, ...(item.attrs || {})});
    node.addEventListener("click", () => { closeMenu(false); item.onclick?.(); });
    pop.append(node);
  }
  trigger.addEventListener("click", () => {
    if (openMenu && openMenu.pop === pop) { closeMenu(false); return; }
    closeMenu(false);
    pop.hidden = false;
    pop.classList.toggle("up", trigger.getBoundingClientRect().bottom + 260 > window.innerHeight
                                  && trigger.getBoundingClientRect().top > 300);
    trigger.setAttribute("aria-expanded", "true");
    openMenu = {pop, trigger, wrap};
    pop.querySelector("button:not(:disabled), a")?.focus();
  });
  return wrap;
}

// A file input with our own button and the chosen names, in the page's language (the browser's own "Choose
// File / No file chosen" follows the system language). The input keeps its id and attributes and stays in the
// page (visually hidden), so labels, change handlers and tests work on it as before.
export function filePicker(input, label, opts = {}) {
  input.classList.add("sr-only");
  input.tabIndex = -1;
  const names = el("span", {class: "file-names", "aria-live": "polite"}, opts.empty ?? t("file.none"));
  const button = btn(label, {icon: opts.icon || "upload", class: opts.class || "",
                             onclick: () => input.click(), "aria-describedby": null});
  const show = () => {
    const list = [...(input.files || [])].map((f) => f.name);
    names.textContent = list.length ? list.join(", ") : (opts.empty ?? t("file.none"));
    names.classList.toggle("chosen", list.length > 0);
  };
  input.addEventListener("change", show);
  return el("span", {class: "file-picker"}, button, names, input);
}

// Draw a list again without losing the keyboard's place: the focused control (found again by its row's
// data-stem / data-folder / data-run and its own id or data-act) gets the focus back, and an open ⋯ menu opens
// again on the same item. Lists are drawn again when the page polls, which can happen while a menu is open.
const ROW_KEYS = ["data-stem", "data-folder", "data-run"];

function spotOf(node, box) {
  if (!node || node === document.body || !box.contains(node)) return null;
  const row = node.closest(ROW_KEYS.map((k) => `[${k}]`).join(","));
  const rowSel = row && box.contains(row)
    ? ROW_KEYS.filter((k) => row.hasAttribute(k)).map((k) => `[${k}="${CSS.escape(row.getAttribute(k))}"]`)[0] : "";
  const own = node.id ? `#${CSS.escape(node.id)}`
    : node.getAttribute("data-act") ? `[data-act="${CSS.escape(node.getAttribute("data-act"))}"]` : null;
  return own ? (rowSel ? `${rowSel} ${own}` : own) : null;
}

export function keepFocus(box, redraw) {
  if (!box) return redraw();
  const active = document.activeElement;
  const spot = spotOf(active, box);
  let menuSpot = null, item = -1;
  if (openMenu && box.contains(openMenu.wrap)) {
    menuSpot = spotOf(openMenu.trigger, box);
    item = [...openMenu.pop.querySelectorAll("button:not(:disabled), a")].indexOf(active);
    closeMenu(false);
  }
  redraw();
  const again = menuSpot && box.querySelector(menuSpot);
  if (again) {
    again.click();
    if (item >= 0) openMenu?.pop.querySelectorAll("button:not(:disabled), a")[item]?.focus();
    return;
  }
  if (spot && !box.contains(document.activeElement)) box.querySelector(spot)?.focus({preventScroll: true});
}

// A copy button and its short "Copied" note. value: a text, or a function giving it when the button is pressed.
export function copyButton(value) {
  const note = el("span", {class: "copy-note", role: "status"});
  const button = btn(t("class.copy"), {icon: "copy", iconOnly: true, class: "ghost", "data-act": "copy", onclick: async () => {
    let ok = true;
    try {
      await navigator.clipboard.writeText(typeof value === "function" ? value() : value);
    } catch (e) {
      ok = false;
    }
    note.textContent = ok ? t("class.copied") : t("class.copy_failed");
    button.replaceChildren(icon(ok ? "check" : "copy", 16));
    button.classList.toggle("copied", ok);
    clearTimeout(button.timer);
    button.timer = setTimeout(() => {
      note.textContent = "";
      button.replaceChildren(icon("copy", 16));
      button.classList.remove("copied");
    }, 2000);
  }});
  return [note, button];
}
