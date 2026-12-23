// The host object of the console's hosted mode (docs/for-ai-agents.md, "Hosted mode"), for any app. Everything that
// differs between apps is in platform.js, which runs before this file. No <style> elements: they would break the
// strict content policy the console page works under.
const platform = window.ARS_PLATFORM;

const TEXT = {
  en: {
    saved: "The file is on its way to you in the chat.",
    saveFailed: "Could not send the file. Please try again.",
    presenterTitle: "Open the presenter page in your browser",
    presenterBody: "The presenter page needs a sideways screen, and this app can't turn sideways. Copy the link, "
      + "open it in Safari or Chrome, and turn the phone sideways.",
    copy: "Copy link",
    copied: "Copied.",
    copyFailed: "Could not copy. Press and hold the link to copy it.",
    close: "Close",
  },
  "zh-TW": {
    saved: "檔案會傳到聊天室給您。",
    saveFailed: "檔案傳送失敗，請再試一次。",
    presenterTitle: "請用瀏覽器開啟簡報頁",
    presenterBody: "簡報頁需要橫向的螢幕，但這個 App 無法轉成橫向。請複製連結，用 Safari 或 Chrome 開啟，再把手機轉成橫向。",
    copy: "複製連結",
    copied: "已複製。",
    copyFailed: "無法複製，請長按連結自行複製。",
    close: "關閉",
  },
};
const lang = () => (document.documentElement.lang.toLowerCase().startsWith("zh") ? "zh-TW" : "en");
const inset = () => {
  const b = platform.bottomInset;
  return Number(typeof b === "function" ? b() : b) || 0;
};

if (platform.staticJson) {
  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const path = String(input instanceof Request ? input.url : input).split(/[?#]/)[0];
    const name = Object.keys(platform.staticJson).find((n) => path === n || path.endsWith("/" + n));
    if (!name) return realFetch(input, init);
    return Promise.resolve(new Response(JSON.stringify(platform.staticJson[name]),
      {headers: {"Content-Type": "application/json"}}));
  };
}

function el(tag, text, style) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  Object.assign(node.style, style);
  return node;
}

// One message at the bottom of the page; a new one replaces it.
let message = null;
let messageTimer = null;
function hideMessage() {
  clearTimeout(messageTimer);
  if (message) message.remove();
  message = null;
}
function showMessage(text, seconds, id) {
  hideMessage();
  message = el("div", text, {
    position: "fixed", left: "50%", transform: "translateX(-50%)", bottom: `${inset() + 16}px`, zIndex: "1000",
    width: "max-content", maxWidth: "min(560px, calc(100vw - 32px))", boxSizing: "border-box", padding: "12px 16px",
    borderRadius: "8px", background: "#16181d", color: "#fff", font: "500 14px/21px system-ui, sans-serif",
  });
  message.id = id;
  message.setAttribute("role", "status");
  message.addEventListener("click", hideMessage);
  document.body.append(message);
  messageTimer = setTimeout(hideMessage, seconds * 1000);
}

function showPresenterLink(url) {
  const t = TEXT[lang()];
  const dialog = el("dialog", "", {
    width: "min(480px, calc(100vw - 32px))", boxSizing: "border-box", padding: "20px", border: "none",
    borderRadius: "12px", font: "400 15px/22px system-ui, sans-serif",
  });
  dialog.id = "ars-host-presenter";
  const link = el("input", "", {width: "100%", boxSizing: "border-box", padding: "10px", margin: "12px 0"});
  link.readOnly = true;
  link.value = url;
  link.setAttribute("aria-label", t.presenterTitle);
  const result = el("p", "", {minHeight: "22px", margin: "0 0 8px"});
  result.setAttribute("role", "status");
  const buttonStyle = {minHeight: "44px", padding: "0 16px", marginRight: "10px", font: "inherit"};
  const copy = el("button", t.copy, buttonStyle);
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(url);
      result.textContent = t.copied;
    } catch {
      link.focus();
      link.select();
      result.textContent = document.execCommand("copy") ? t.copied : t.copyFailed;
    }
  });
  const close = el("button", t.close, buttonStyle);
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => dialog.remove());
  dialog.append(el("h2", t.presenterTitle, {font: "600 18px/26px system-ui, sans-serif", margin: "0 0 8px"}),
    el("p", t.presenterBody, {margin: "0"}), link, result, copy, close);
  document.body.append(dialog);
  dialog.showModal();
}

const isPhone = () => window.matchMedia("(pointer: coarse)").matches && Math.min(screen.width, screen.height) < 820;

window.SIMPLE_ARS_CONSOLE_HOST = {
  request: async (method, path, body) => {
    if (method === "POST" && path === "/api/class/start" && platform.startHint) {
      showMessage(platform.startHint[lang()], 12, "ars-host-start-hint");
    }
    let answer;
    try {
      answer = await platform.call("hosted", {method, path, body: body ?? null});
    } catch {
      return {status: 0, data: {}};
    }
    if (!answer || typeof answer.status !== "number") return {status: 0, data: {}};
    const state = answer.data && answer.data.class && answer.data.class.state;
    if (message && message.id === "ars-host-start-hint" && ["running", "finished", "error"].includes(state)) {
      hideMessage();
    }
    return {status: answer.status, data: answer.data ?? {}};
  },

  openUrl: (url) => {
    let u = null;
    try {
      u = new URL(url);
    } catch { /* not a full address: opened as it is */ }
    if (platform.copyPresenterLinkOnPhones && u && isPhone() && /^\/present(\/qr)?$/.test(u.pathname)) {
      u.pathname = "/present"; // the QR page is for another phone; this phone needs the presenter page itself
      showPresenterLink(u.href);
      return;
    }
    window.open(url, "_blank", "noopener");
  },

  saveFile: async ({filename, mime, data}) => {
    if (platform.files !== "agent") {
      const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
      const a = el("a");
      a.href = URL.createObjectURL(new Blob([bytes], {type: mime}));
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
      return;
    }
    let ok = false;
    try {
      ok = (await platform.call("save-file", {filename, mime, data})).ok === true;
    } catch { /* said below */ }
    const t = TEXT[lang()];
    showMessage(ok ? t.saved : t.saveFailed, 5, "ars-host-saved");
  },

  pollMs: 3000,
  maxFileBytes: 20 * 1024 * 1024,
  insets: {bottom: inset},
};
