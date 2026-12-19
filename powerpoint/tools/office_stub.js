// A stand-in for Microsoft's Office.js, for tools/addin_check.py only (never published).
//
// Set before the page loads (Playwright add_init_script):
//   window.__officeConfig = {platform: "PC"|"Mac", displayLanguage: "en-US", view: "edit"|"read", slideId: 1|null,
//                            settings: {...}}  (settings: the slide's saved settings when this tab has none yet)
// The document settings of each box are kept in sessionStorage, so they survive a reload of the same tab, as a
// box's settings stay with its slide. slideId null: PowerPoint cannot say which slide is showing.
// From the check:
//   __office.setView("read"|"edit")  the slide show starts or ends (ActiveViewChanged handlers run)
//   __office.setSlide(id)            what getSelectedDataAsync(SlideRange) answers from now on
//   __office.settings                the settings as last saved (saveAsync)
//   __office.goto                    every goToByIdAsync call: "next" or "previous"
(function () {
  const cfg = Object.assign({ platform: "PC", displayLanguage: "en-US", view: "edit", slideId: 1 },
    window.__officeConfig || {});
  const STORE = "__office_settings";
  let saved = {};
  try { saved = JSON.parse(sessionStorage.getItem(STORE) || "null") || cfg.settings || {}; } catch { saved = {}; }
  let live = Object.assign({}, saved);
  const viewHandlers = [];
  const ok = (value) => ({ status: "succeeded", value });
  const later = (fn) => setTimeout(fn, 0);

  const state = {
    view: cfg.view,
    slideId: cfg.slideId,
    settings: saved,
    goto: [],
    setView(v) {
      state.view = v;
      for (const h of viewHandlers) later(() => h({ type: "activeViewChanged", activeView: v }));
    },
    setSlide(id) { state.slideId = id; },
  };
  window.__office = state;

  const settings = {
    get: (name) => (name in live ? live[name] : null),
    set: (name, value) => { live[name] = value; },
    remove: (name) => { delete live[name]; },
    saveAsync: (cb) => {
      saved = JSON.parse(JSON.stringify(live));
      state.settings = saved;
      try { sessionStorage.setItem(STORE, JSON.stringify(saved)); } catch {}
      if (cb) later(() => cb(ok()));
    },
  };

  const documentApi = {
    settings,
    getSelectedDataAsync(type, cb) {
      later(() => {
        if (state.slideId === null || state.slideId === undefined) {
          cb({ status: "failed", value: null, error: { message: "no slide" } });
        } else {
          cb(ok({ slides: [{ id: state.slideId, title: "", index: state.slideId }] }));
        }
      });
    },
    getActiveViewAsync(cb) { later(() => cb(ok(state.view))); },
    addHandlerAsync(type, handler, cb) {
      if (type === "activeViewChanged") viewHandlers.push(handler);
      if (cb) later(() => cb(ok()));
    },
    goToByIdAsync(id, type, cb) {
      state.goto.push(id);
      if (cb) later(() => cb(ok()));
    },
  };

  window.Office = {
    context: { document: documentApi, platform: cfg.platform, displayLanguage: cfg.displayLanguage },
    onReady(cb) {
      return new Promise((resolve) => later(() => {
        const info = { host: "PowerPoint", platform: cfg.platform };
        if (cb) cb(info);
        resolve(info);
      }));
    },
    CoercionType: { SlideRange: "slideRange" },
    EventType: { ActiveViewChanged: "activeViewChanged" },
    Index: { Next: "next", Previous: "previous", First: "first", Last: "last" },
    GoToType: { Index: "index", Slide: "slide" },
    PlatformType: { PC: "PC", Mac: "Mac", OfficeOnline: "OfficeOnline" },
  };
})();
