// How this app reaches the gateway, and what is special about it. This version is for a page the gateway serves
// itself (http://127.0.0.1:8100/). For another app, copy this file into a folder of your own, change it, and build
// the page with `ars_host.py page OUT --platform FOLDER`. Every field but `call` is optional.
window.ARS_PLATFORM = {
  // One POST to the gateway: name is "hosted" or "save-file", payload and answer are JSON. Throw when it fails.
  call: async (name, payload) => {
    const r = await fetch(name, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    return r.json();
  },

  // "download": the browser downloads files. "agent": files go to the agent, which hands them to the teacher
  // (for an app whose page can't download).
  files: "download",

  // CSS pixels at the bottom of the page that the app draws over: a number, or a function returning one.
  bottomInset: 0,

  // true: on a phone, presenter links are shown for copying instead of opened (for an app whose built-in browser
  // can't turn sideways; the presenter page needs a sideways screen).
  copyPresenterLinkOnPhones: false,

  // A hint shown for 12 seconds when a class starts, for example where to approve network access:
  // {en: "...", "zh-TW": "..."}
  startHint: null,

  // For an app that serves only its built page and not loose files: the content of i18n/en.json, i18n/zh-TW.json,
  // i18n/engine.zh-TW.json and version.json by name, imported from the copies next to this file.
  staticJson: null,
};
