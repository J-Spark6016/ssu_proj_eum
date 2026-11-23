const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../app/static/js/theme.js'), 'utf8');

function boot({ saved = null, dark = false, blocked = false } = {}) {
  const listeners = {}, documentListeners = {}, attributes = {}, buttonAttributes = {};
  const media = { matches: dark, addEventListener(_, fn) { this.change = fn; } };
  const storage = {
    getItem() { if (blocked) throw Error('denied'); return saved; },
    setItem(_, value) { if (blocked) throw Error('denied'); saved = value; },
    removeItem() { if (blocked) throw Error('denied'); saved = null; }
  };
  const button = { setAttribute(k, v) { buttonAttributes[k] = v; } };
  const window = {
    localStorage: storage, matchMedia: () => media,
    addEventListener(k, fn) { listeners[k] = fn; }, dispatchEvent() {}
  };
  const document = {
    documentElement: { style: {}, getAttribute: k => attributes[k] ?? null, setAttribute(k, v) { attributes[k] = v; } },
    querySelectorAll: selector => selector.startsWith('img') ? [] : [button], addEventListener(k, fn) { documentListeners[k] = fn; }
  };
  vm.runInNewContext(source, { window, document, CustomEvent: function () {} });
  return { api: window.EUMTheme, attributes, buttonAttributes, media, storage, listeners,
    saved: () => saved, click: () => documentListeners.click({ target: { closest: () => button } }) };
}

test('first visit follows OS and subsequent OS changes', () => {
  const app = boot({ dark: true });
  assert.equal(app.attributes['data-theme'], 'dark');
  app.media.matches = false; app.media.change();
  assert.equal(app.api.getTheme(), 'light');
  assert.equal(app.saved(), null);
});
test('explicit selection persists across reload/navigation and ignores OS changes', () => {
  const app = boot(); app.click();
  assert.equal(app.saved(), 'dark');
  assert.equal(app.buttonAttributes['aria-label'], '라이트 모드로 전환');
  app.media.change();
  assert.equal(app.api.getTheme(), 'dark');
  assert.equal(boot({ saved: app.saved() }).api.getTheme(), 'dark');
  app.api.setPreference(null);
  assert.equal(app.api.getTheme(), 'light');
});
test('blocked storage still allows switching and an explicit in-memory choice', () => {
  const app = boot({ blocked: true }); app.click(); app.media.change();
  assert.equal(app.api.getTheme(), 'dark');
  assert.equal(app.attributes['data-theme'], 'dark');
});
test('invalid stored values follow OS; cross-tab changes and removal synchronize', () => {
  const app = boot({ saved: 'invalid', dark: true });
  assert.equal(app.api.getPreference(), null);
  app.listeners.storage({ key: 'eum-theme', newValue: 'light', storageArea: app.storage });
  assert.equal(app.api.getTheme(), 'light');
  app.listeners.storage({ key: 'eum-theme', newValue: null, storageArea: app.storage });
  assert.equal(app.api.getTheme(), 'dark');
});
