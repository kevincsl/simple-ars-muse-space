// Muse: the page reaches the gateway through the space's two server actions (../actions.ts).
import { createActionClient } from "@hatch/space-sdk/client";
import en from "./i18n/en.json";
import zhTW from "./i18n/zh-TW.json";
import engineZhTW from "./i18n/engine.zh-TW.json";
import version from "./version.json";

const api = createActionClient();

window.ARS_PLATFORM = {
  call: (name, payload) => (name === "hosted" ? api.hosted(payload) : api.savefile(payload)),
  files: "agent",
  bottomInset: () => (window.innerWidth <= 768 ? 72 : 0),
  copyPresenterLinkOnPhones: true,
  startHint: {
    en: "If this stays on testing the connection, Muse may be waiting for your permission. Look in the main chat "
      + "and approve the widest scope offered.",
    "zh-TW": "如果一直停在測試連線，可能是 Muse 正在等您核准權限。請到主聊天室查看，並核准最寬的範圍。",
  },
  staticJson: {
    "i18n/en.json": en,
    "i18n/zh-TW.json": zhTW,
    "i18n/engine.zh-TW.json": engineZhTW,
    "version.json": version,
  },
};
