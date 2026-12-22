// Host transport for the simple-ars console page in hosted mode
// (simple-ars issue #6, docs/for-ai-agents.md "Hosted mode").
//
// Loaded BEFORE console.js. The console bundle next to this file
// (console.js, console.css, css/, js/, i18n/, version.json) is copied
// as-is from the console's static folder and is not modified; this file
// is the only Muse-side page code. It defines
// window.SIMPLE_ARS_CONSOLE_HOST so every console API call travels
// through this space's server actions to the local shim instead of a
// direct /api/ request from the page.
import { createActionClient } from "@hatch/space-sdk/client";
import en from "./i18n/en.json";
import zhTW from "./i18n/zh-TW.json";
import engineZhTW from "./i18n/engine.zh-TW.json";
import version from "./version.json";

const api = createActionClient();

// Shell fit: the console frame is min-height:100vh with a 100vh sticky
// sidebar, but inside the space shell the visible height is the
// viewport minus the shell header and bottom bar (the SDK root pads
// for both). Size the frame to that visible height instead, so the
// page footer and the sidebar foot are never under the phone's bottom
// bar. Bundle files stay unmodified; this is host-side adaptation.
const shellFit = document.createElement("style");
shellFit.textContent = `
  #app, .frame {
    min-height: calc(100dvh - var(--header-height, 0px)
      - max(var(--bottom-padding, 0px), env(safe-area-inset-bottom, 0px)));
  }
  @media (min-width: 861px) {
    .sidebar {
      height: calc(100dvh - var(--header-height, 0px)
        - max(var(--bottom-padding, 0px), env(safe-area-inset-bottom, 0px)));
    }
  }
`;
document.head.appendChild(shellFit);

// The console page fetches its own i18n/*.json and version.json by
// relative path. The space daemon only serves the built page and its
// bundled assets, not those loose files, so answer exactly those four
// fetches from the copies bundled in here (imported from the same
// bundle files, so they can never drift from the page). Every other
// fetch passes through untouched.
const STATIC_JSON = new Map([
  ["i18n/en.json", en],
  ["i18n/zh-TW.json", zhTW],
  ["i18n/engine.zh-TW.json", engineZhTW],
  ["version.json", version],
]);
const realFetch = window.fetch.bind(window);
window.fetch = (input, init) => {
  const raw = typeof input === "string" ? input : input && input.url;
  if (typeof raw === "string") {
    const path = raw.split(/[?#]/)[0].replace(/^\.\//, "");
    for (const [name, data] of STATIC_JSON) {
      if (path === name || path.endsWith("/" + name)) {
        return Promise.resolve(
          new Response(JSON.stringify(data), {
            status: 200,
            headers: { "content-type": "application/json" },
          }),
        );
      }
    }
  }
  return realFetch(input, init);
};

// Host-side messages follow the teacher's console language selection,
// in that one language only (never bilingual). The console sets
// document.documentElement.lang and the #language menu from
// settings.ui_language (chooseLanguage updates both immediately);
// transport responses also carry settings.ui_language as a fallback.
// index.html starts as lang="zh-TW" before the console loads, so the
// document language is only trusted once a state answer has been seen
// (or the language menu exists); before that, the browser language
// decides, matching the console's own first-load fallback.
let lastUiLanguage = null;
let sawStateAnswer = false;

function normalizeLang(value) {
  if (typeof value !== "string") return null;
  const v = value.trim().toLowerCase();
  if (v === "zh-tw" || v === "zh") return "zh-TW";
  if (v === "en" || v.startsWith("en-")) return "en";
  return null;
}

function hostLang() {
  const menu = document.getElementById("language");
  const fromMenu = menu ? normalizeLang(menu.value) : null;
  if (fromMenu) return fromMenu;
  if (lastUiLanguage) return lastUiLanguage;
  if (sawStateAnswer) {
    const fromDoc = normalizeLang(document.documentElement.lang);
    if (fromDoc) return fromDoc;
  }
  const langs =
    navigator.languages && navigator.languages.length
      ? navigator.languages
      : [navigator.language];
  return String(langs[0] || "").toLowerCase().startsWith("zh")
    ? "zh-TW"
    : "en";
}

const HOST_TEXT = {
  "zh-TW": {
    saved: "檔案已傳到主聊天室",
    saveFailed: "檔案傳送失敗，請再試一次。",
    presenterTitle: "簡報頁請用瀏覽器開啟",
    presenterBody:
      "Muse 內建瀏覽器無法旋轉成橫向，而簡報頁需要橫向顯示。請複製下面連結，貼到 Safari 或 Chrome 開啟，再把手機轉成橫向。",
    presenterLinkLabel: "簡報頁連結",
    copyLink: "複製連結",
    copied: "已複製，請貼到 Safari 或 Chrome 開啟。",
    copyFailed: "無法自動複製，連結已選取，請長按複製。",
    backToConsole: "返回主控台",
    close: "關閉",
    hintTitle: "課程啟動中",
    hintBody:
      "如果一直停在測試連線，Muse 手機版可能有一張權限卡正在主聊天室靜默等待核准。請回主聊天室查看權限卡，並核准最寬的範圍，課程就會繼續。",
    closeHint: "關閉提醒",
  },
  en: {
    saved: "File sent to the main chat",
    saveFailed: "Could not send the file. Please try again.",
    presenterTitle: "Open the presenter page in your browser",
    presenterBody:
      "The embedded browser in Muse cannot rotate to landscape, and the presenter page needs landscape. Copy the link below, paste it into Safari or Chrome, then rotate your phone sideways.",
    presenterLinkLabel: "Presenter page link",
    copyLink: "Copy link",
    copied: "Copied — paste it into Safari or Chrome.",
    copyFailed:
      "Could not copy automatically; the link is selected — long-press to copy.",
    backToConsole: "Back to console",
    close: "Close",
    hintTitle: "Class is starting",
    hintBody:
      "If it stays on tunnel testing, a Muse permission card may be waiting silently in the main chat on mobile. Check the main chat / permissions and approve the widest scope offered.",
    closeHint: "Close hint",
  },
};

function hostText() {
  return HOST_TEXT[hostLang()];
}

// Small notice for saveFile results. Blob/anchor downloads are blocked
// in the space webview, so files are delivered to the main chat by the
// shim; this toast is how the teacher learns that happened.
let toastTimer = null;
function toast(text, isError) {
  let node = document.getElementById("ars-host-toast");
  if (!node) {
    node = document.createElement("div");
    node.id = "ars-host-toast";
    node.setAttribute("role", "status");
    node.style.cssText = [
      "position:fixed",
      "left:50%",
      "transform:translateX(-50%)",
      "bottom:calc(max(var(--bottom-padding, 0px), env(safe-area-inset-bottom, 0px)) + 16px)",
      "z-index:1000",
      "max-width:calc(100vw - 32px)",
      "padding:10px 16px",
      "border-radius:8px",
      "font:500 14px/20px -apple-system, BlinkMacSystemFont, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', sans-serif",
      "color:#fff",
      "box-shadow:0 6px 16px rgba(16,24,40,.18)",
      "text-align:center",
    ].join(";");
    document.body.appendChild(node);
  }
  node.textContent = text;
  node.style.background = isError ? "#c2331d" : "#16181d";
  node.style.display = "block";
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    node.style.display = "none";
  }, 5000);
}

// ---- Muse-mobile mitigations (host-side only; bundle untouched) ----
//
// 1. Presenter landscape: on a phone, window.open lands in Muse's
//    embedded browser, which cannot rotate to landscape, and the
//    presenter page needs landscape. So a mobile openUrl for a
//    /present URL shows an interstitial with a copyable link and
//    "open in Safari/Chrome, then rotate" instructions instead of
//    opening immediately. Desktop and non-presenter URLs open
//    directly, exactly as before.
// 2. Silent permission card: the first class start needs a Muse
//    network-permission approval, which on mobile waits silently in
//    the main chat while the console sits on tunnel testing. A
//    non-blocking hint says so, shown when a class start is sent and
//    (throttled) whenever state reports tunnel connection_blocked.

const hostUiStyle = document.createElement("style");
hostUiStyle.textContent = `
  #ars-host-presenter-overlay {
    position: fixed; inset: 0; z-index: 1000;
    display: flex; align-items: center; justify-content: center;
    padding: 16px;
    padding-bottom: calc(max(var(--bottom-padding, 0px), env(safe-area-inset-bottom, 0px)) + 16px);
    background: rgba(16, 24, 40, 0.55);
    box-sizing: border-box;
  }
  #ars-host-presenter-overlay .ars-host-card {
    background: var(--surface, #fff); color: var(--text-1, #16181d);
    border-radius: 12px; box-shadow: 0 12px 32px rgba(16, 24, 40, 0.28);
    width: 100%; max-width: 560px; max-height: 100%; overflow-y: auto;
    padding: 20px; box-sizing: border-box;
    font: 400 15px/22px -apple-system, BlinkMacSystemFont, "PingFang TC",
      "Microsoft JhengHei", "Noto Sans TC", sans-serif;
  }
  #ars-host-presenter-overlay h2 {
    font-size: 18px; line-height: 26px; font-weight: 600; margin: 0 32px 10px 0;
  }
  #ars-host-presenter-overlay p { margin: 0 0 10px; color: var(--text-2, #4b5162); }
  #ars-host-presenter-overlay .ars-host-url {
    width: 100%; box-sizing: border-box; margin: 6px 0 4px;
    padding: 10px 12px; border: 1px solid var(--border-input, #8a909c);
    border-radius: 8px; background: var(--surface-2, #f2f3f6);
    color: var(--text-1, #16181d);
    font: 400 13px/18px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  #ars-host-presenter-overlay .ars-host-feedback {
    min-height: 20px; margin: 4px 0 8px; font-size: 13px; line-height: 20px;
    color: var(--success, #137a4b);
  }
  #ars-host-presenter-overlay .ars-host-actions {
    display: flex; flex-wrap: wrap; gap: 10px; margin-top: 6px;
  }
  #ars-host-presenter-overlay .ars-host-btn {
    display: inline-flex; align-items: center; justify-content: center;
    min-height: 44px; padding: 10px 16px; border-radius: 8px;
    border: 1px solid var(--border-strong, #d0d5dd);
    background: var(--surface, #fff); color: var(--text-1, #16181d);
    font: 500 15px/20px -apple-system, BlinkMacSystemFont, "PingFang TC",
      "Microsoft JhengHei", "Noto Sans TC", sans-serif;
    text-decoration: none; cursor: pointer; box-sizing: border-box;
  }
  #ars-host-presenter-overlay .ars-host-btn.primary {
    background: var(--accent, #2f5fcc); border-color: var(--accent, #2f5fcc);
    color: var(--on-accent, #fff);
  }
  #ars-host-presenter-overlay .ars-host-close {
    float: right; width: 36px; height: 36px; margin: -6px -6px 0 0;
    border: none; background: none; cursor: pointer;
    font-size: 20px; line-height: 1; color: var(--text-2, #4b5162);
  }
  #ars-host-permission-hint {
    position: fixed; z-index: 999; left: 50%; transform: translateX(-50%);
    bottom: calc(max(var(--bottom-padding, 0px), env(safe-area-inset-bottom, 0px)) + 16px);
    width: calc(100vw - 32px); max-width: 560px; box-sizing: border-box;
    background: var(--warning-soft, #fdf4e2); color: var(--text-1, #16181d);
    border: 1px solid var(--warning, #8f5400); border-radius: 12px;
    box-shadow: 0 6px 16px rgba(16, 24, 40, 0.18);
    padding: 14px 44px 14px 16px;
    font: 400 14px/21px -apple-system, BlinkMacSystemFont, "PingFang TC",
      "Microsoft JhengHei", "Noto Sans TC", sans-serif;
  }
  #ars-host-permission-hint .ars-host-hint-title { font-weight: 600; margin: 0 0 4px; }
  #ars-host-permission-hint p { margin: 0 0 6px; }
  #ars-host-permission-hint p:last-child { margin-bottom: 0; }
  #ars-host-permission-hint .ars-host-close {
    position: absolute; top: 6px; right: 6px; width: 36px; height: 36px;
    border: none; background: none; cursor: pointer;
    font-size: 20px; line-height: 1; color: var(--text-2, #4b5162);
  }
`;
document.head.appendChild(hostUiStyle);

function isMobileDevice() {
  const ua = navigator.userAgent || "";
  if (/Android|iPhone|iPad|iPod|Windows Phone|Mobile/i.test(ua)) return true;
  // iPadOS reports a desktop Macintosh UA but has a touch screen.
  if (/Macintosh/i.test(ua) && navigator.maxTouchPoints > 1) return true;
  if (window.innerWidth <= 820) return true;
  const coarse =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(pointer: coarse)").matches;
  return Boolean(coarse && navigator.maxTouchPoints > 0 && window.innerWidth <= 1180);
}

// "Run the class from my phone" opens the presenter QR page
// (/present/qr?key=...): on a desktop that QR is scanned by another
// phone, but on this phone the teacher needs the presenter page
// itself, so the copy-link screen offers /present?key=... instead.
function presenterPageUrl(url) {
  try {
    const u = new URL(String(url));
    u.pathname = u.pathname.replace(/\/present\/qr\/?$/, "/present");
    return u.href;
  } catch {
    return String(url).replace(/\/present\/qr(\?|#|$)/, "/present$1");
  }
}

function isPresenterUrl(url) {
  try {
    return /(^|\/)present(\/|$)/.test(new URL(String(url)).pathname);
  } catch {
    return /\/present(\/|\?|#|$)/.test(String(url));
  }
}

let presenterOverlay = null;
let presenterReturnFocus = null;

function closePresenterOverlay() {
  if (!presenterOverlay) return;
  presenterOverlay.remove();
  presenterOverlay = null;
  document.removeEventListener("keydown", presenterOverlayKeys, true);
  if (presenterReturnFocus && typeof presenterReturnFocus.focus === "function") {
    presenterReturnFocus.focus();
  }
  presenterReturnFocus = null;
}

function presenterOverlayKeys(event) {
  if (!presenterOverlay) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closePresenterOverlay();
  } else if (event.key === "Tab") {
    const focusable = presenterOverlay.querySelectorAll(
      "button, a[href], input",
    );
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
}

function showPresenterInterstitial(url) {
  closePresenterOverlay();
  presenterReturnFocus = document.activeElement;
  const text = hostText();

  const overlay = document.createElement("div");
  overlay.id = "ars-host-presenter-overlay";
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) closePresenterOverlay();
  });

  const card = document.createElement("div");
  card.className = "ars-host-card";
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-modal", "true");
  card.setAttribute("aria-label", text.presenterTitle);

  const close = document.createElement("button");
  close.type = "button";
  close.className = "ars-host-close";
  close.setAttribute("aria-label", text.close);
  close.textContent = "×";
  close.addEventListener("click", closePresenterOverlay);

  const title = document.createElement("h2");
  title.textContent = text.presenterTitle;

  const body = document.createElement("p");
  body.textContent = text.presenterBody;

  const input = document.createElement("input");
  input.className = "ars-host-url";
  input.type = "text";
  input.readOnly = true;
  input.value = String(url);
  input.setAttribute("aria-label", text.presenterLinkLabel);
  input.addEventListener("focus", () => input.select());
  input.addEventListener("click", () => input.select());

  const feedback = document.createElement("p");
  feedback.className = "ars-host-feedback";
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");

  const actions = document.createElement("div");
  actions.className = "ars-host-actions";

  const copy = document.createElement("button");
  copy.type = "button";
  copy.className = "ars-host-btn primary";
  copy.textContent = text.copyLink;
  copy.addEventListener("click", async () => {
    let copied = false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(String(url));
        copied = true;
      }
    } catch {
      copied = false;
    }
    if (!copied) {
      // Fallback: select the field and try the legacy copy command;
      // if that also fails the selection stays for a long-press copy.
      input.focus();
      input.select();
      input.setSelectionRange(0, input.value.length);
      try {
        copied = document.execCommand("copy");
      } catch {
        copied = false;
      }
    }
    feedback.textContent = copied ? text.copied : text.copyFailed;
  });

  const back = document.createElement("button");
  back.type = "button";
  back.className = "ars-host-btn";
  back.textContent = text.backToConsole;
  back.addEventListener("click", closePresenterOverlay);

  actions.append(copy, back);
  card.append(close, title, body, input, feedback, actions);
  overlay.appendChild(card);
  document.body.appendChild(overlay);
  presenterOverlay = overlay;
  document.addEventListener("keydown", presenterOverlayKeys, true);
  copy.focus();
}

let permissionHintTimer = null;
let lastPermissionHintAt = 0;
const PERMISSION_HINT_THROTTLE_MS = 5 * 60 * 1000;

function fillPermissionHint(node) {
  const text = hostText();
  const close = document.createElement("button");
  close.type = "button";
  close.className = "ars-host-close";
  close.setAttribute("aria-label", text.closeHint);
  close.textContent = "×";
  close.addEventListener("click", dismissPermissionHint);

  const title = document.createElement("p");
  title.className = "ars-host-hint-title";
  title.textContent = text.hintTitle;

  const body = document.createElement("p");
  body.textContent = text.hintBody;

  node.replaceChildren(close, title, body);
}

function dismissPermissionHint() {
  const node = document.getElementById("ars-host-permission-hint");
  if (node) node.remove();
  if (permissionHintTimer) clearTimeout(permissionHintTimer);
  permissionHintTimer = null;
}

// Non-blocking: a card above the bottom bar that never intercepts the
// console behind it except on itself, auto-dismissing after 12s --
// before the console's own slow-start hint appears at 15s, so the
// teacher never sees two slow-start hints for one wait. A blocked
// hint is also suppressed while that console hint (#class-slow) is
// on screen; the main-chat notice still goes out via the shim.
// source "blocked" (state reports connection_blocked) is throttled to
// at most once per 5 minutes; a class start always shows it.
function showPermissionHint(source) {
  const slow = document.getElementById("class-slow");
  if (source === "blocked" && slow && !slow.hidden) return;
  const now = Date.now();
  if (source === "blocked" && now - lastPermissionHintAt < PERMISSION_HINT_THROTTLE_MS) {
    return;
  }
  lastPermissionHintAt = now;

  let node = document.getElementById("ars-host-permission-hint");
  if (!node) {
    node = document.createElement("div");
    node.id = "ars-host-permission-hint";
    node.setAttribute("role", "status");
    document.body.appendChild(node);
  }
  fillPermissionHint(node);
  if (permissionHintTimer) clearTimeout(permissionHintTimer);
  permissionHintTimer = setTimeout(dismissPermissionHint, 12_000);
}

// If the teacher switches the console language while the hint is on
// screen, redraw it in the newly selected language.
new MutationObserver(() => {
  const node = document.getElementById("ars-host-permission-hint");
  if (node) fillPermissionHint(node);
}).observe(document.documentElement, {
  attributes: true,
  attributeFilter: ["lang"],
});

function tunnelStatusCode(data) {
  if (!data || typeof data !== "object") return null;
  const direct = data.tunnel_status;
  if (direct && typeof direct === "object" && typeof direct.code === "string") {
    return direct.code;
  }
  const nested = data.class && data.class.tunnel_status;
  if (nested && typeof nested === "object" && typeof nested.code === "string") {
    return nested.code;
  }
  return null;
}

// Once the class is actually running (or finished), the permission
// hint has done its job; clear it instead of waiting out the 12s.
function maybeDismissPermissionHint(data) {
  if (!data || typeof data !== "object" || !data.class) return;
  const state = data.class.state;
  if (state === "running" || state === "finished") dismissPermissionHint();
}

window.SIMPLE_ARS_CONSOLE_HOST = {
  // One console API call through the space action -> shim -> console.
  // Returns the console's own {status, data} verbatim; any transport
  // failure is status 0, which the console page shows as offline.
  request: async (method, path, body) => {
    const cleanPath = String(path).split(/[?#]/)[0];
    if (body && typeof body === "object") {
      const chosen = normalizeLang(body.ui_language);
      if (chosen) lastUiLanguage = chosen;
    }
    // Show the permission-card hint as the start is sent, so it is
    // already on screen while the console tests the tunnel; it never
    // blocks this request or the state polling behind it.
    if (String(method).toUpperCase() === "POST" && cleanPath === "/api/class/start") {
      showPermissionHint("start");
    }
    try {
      const result = await api.hosted({ method, path, body: body ?? null });
      const data = result.data ?? {};
      if (data && typeof data === "object" && data.settings) {
        sawStateAnswer = true;
        const fromState = normalizeLang(data.settings.ui_language);
        if (fromState) lastUiLanguage = fromState;
      }
      if (tunnelStatusCode(data) === "connection_blocked") {
        showPermissionHint("blocked");
      } else {
        maybeDismissPermissionHint(data);
      }
      return { status: result.status, data };
    } catch {
      return { status: 0, data: {} };
    }
  },
  openUrl: (url) => {
    // Mobile presenter links get the copy-and-open-in-browser
    // interstitial (embedded browser cannot rotate); everything else,
    // and all desktop opens, go straight to a new tab as before.
    if (isPresenterUrl(url) && isMobileDevice()) {
      showPresenterInterstitial(presenterPageUrl(url));
      return;
    }
    window.open(url, "_blank", "noopener");
  },
  // {filename, mime, data} with data as base64. The shim writes the
  // file and notifies main-chat delivery; never a blob download.
  saveFile: async ({ filename, mime, data }) => {
    try {
      const result = await api.savefile({ filename, mime, data });
      if (result && result.ok) toast(hostText().saved, false);
      else toast(hostText().saveFailed, true);
    } catch {
      toast(hostText().saveFailed, true);
    }
  },
  pollMs: 3000,
  maxFileBytes: 20 * 1024 * 1024,
  // Muse's mobile app draws its own bottom controls over the page;
  // tell the console to lift its selection bar, messages and last
  // line above them (72px estimate for the mobile frame, none on
  // desktop). A function, so rotation/resize is re-asked.
  insets: { bottom: () => (window.innerWidth <= 768 ? 72 : 0) },
};
