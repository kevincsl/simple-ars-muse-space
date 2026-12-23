/* simple-ars layer adapter for Claude Slides' web-page export (A2 of /make-ars-in-html-slides).
   Slides' own player shows one <section class="deck-slide" id="N"> at a time and writes "#N" into the
   address with history.replaceState on every move; it also follows hashchange. */
(function () {
'use strict';
if (!window.ArsLayer) return;

const HASH = /^#(\d+)$/;
function sections() { return Array.prototype.slice.call(document.querySelectorAll('section.deck-slide')); }

// The slide the player shows: the number in the address, else the section most in view, else 1.
function getSlide() {
  const m = HASH.exec(location.hash);
  if (m && document.getElementById(m[1])) return Number(m[1]);
  const s = mostInView();
  return s && /^\d+$/.test(s.id) ? Number(s.id) : 1;
}
function mostInView() {
  let best = null, area = 0;
  for (const s of sections()) {
    const r = s.getBoundingClientRect();
    const w = Math.min(r.right, innerWidth) - Math.max(r.left, 0);
    const h = Math.min(r.bottom, innerHeight) - Math.max(r.top, 0);
    if (w > 0 && h > 0 && w * h > area) { area = w * h; best = s; }
  }
  return best;
}
function current() {
  const s = document.getElementById(String(getSlide()));
  return s && s.classList.contains('deck-slide') ? s : mostInView();
}

function onSlideChange(cb) {
  let queued = false;
  function soon() {
    if (queued) return;
    queued = true;
    setTimeout(function () { queued = false; cb(); }, 0);
  }
  for (const name of ['replaceState', 'pushState']) {
    const orig = history[name];
    if (typeof orig !== 'function') continue;
    history[name] = function () {
      const r = orig.apply(this, arguments);
      soon();
      return r;
    };
  }
  addEventListener('hashchange', soon);
  setInterval(cb, 250);  // the fallback: anything the two above miss
}

// Where the slide is drawn: the shown section's slide canvas (Slides' hz:slide-selector), else the section.
function stageRect() {
  const s = current();
  if (!s) return null;
  const inner = s.querySelector('.slide') || s;
  return inner.getBoundingClientRect();
}

function refocus() {
  const b = document.body;
  if (!b.hasAttribute('tabindex')) b.setAttribute('tabindex', '-1');
  b.focus({ preventScroll: true });
}

window.ArsLayer.start({ adapter: { getSlide: getSlide, onSlideChange: onSlideChange, stageRect: stageRect, refocus: refocus } });

// The player moves the deck on a click anywhere in the page (left half back, right half on), on a swipe and on
// the wheel: a click on the paste box or the bar ("Use this link", "Link…") is the layer's, never the deck's.
for (const id of ['ars-layer', 'ars-box']) {
  const node = document.getElementById(id);
  if (!node) continue;
  for (const type of ['click', 'touchstart', 'touchend', 'wheel']) {
    node.addEventListener(type, function (e) { e.stopPropagation(); }, { passive: true });
  }
}
})();
