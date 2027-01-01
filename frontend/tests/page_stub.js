// Loads index.html and the real dashboard scripts in Node with a very small DOM.
// It covers only what the dashboard uses. The browser suite remains the full check.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const SCRIPTS = [...fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8').matchAll(/<script src="((?:js|tests)\/[^"]+)"/g)].map(m => m[1]);

class Element {
  constructor(id = '') {
    Object.assign(this, { id, children: [], style: {}, className: '', hidden: false, _text: '' });
    const names = () => this.className.split(/\s+/).filter(Boolean);
    this.classList = {
      add: n => { if (!names().includes(n)) this.className = [...names(), n].join(' '); },
      remove: (...gone) => { this.className = names().filter(x => !gone.includes(x)).join(' '); },
      contains: n => names().includes(n)
    };
  }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(' '); }
  set textContent(value) { this._text = String(value); this.children = []; }
  get innerHTML() { return this._text; }
  set innerHTML(value) { this._text = String(value); this.children = []; }
  get firstChild() { return this.children[0] || null; }
  get lastElementChild() { return this.children[this.children.length - 1] || null; }
  get parentElement() { return new Element(); }
  appendChild(child) { this.children.push(child); return child; }
  insertBefore(child, before) { this.children.splice(before ? this.children.indexOf(before) : this.children.length, 0, child); }
  removeChild(child) { this.children = this.children.filter(c => c !== child); }
  addEventListener() {}
  getContext() { return {}; }
}

/** respond(path, options) returns { status, body } or throws for a network failure. */
function loadPage(respond) {
  const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
  const byId = new Map([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element(m[1])]));
  const ready = [];
  const document = {
    getElementById: id => byId.get(id) || null,
    querySelector: selector => (selector.startsWith('.') && html.includes(selector.slice(1)) ? new Element() : null),
    querySelectorAll: () => [],
    createElement: () => new Element(),
    addEventListener: (name, fn) => { if (name === 'DOMContentLoaded') ready.push(fn); }
  };
  class Chart { constructor(_, config) { this.data = config.data; this.options = config.options; } update() {} }
  const requests = [];
  const sandbox = {
    document, Chart, console, AbortController, setTimeout: () => 0, clearTimeout: () => {}, setInterval: () => 0,
    clearInterval: () => {}, location: { hostname: 'localhost' },
    fetch: async (url, options = {}) => {
      const target = url.split('/api/v1')[1];
      requests.push(`${options.method || 'GET'} ${target}`);
      const { status = 200, body = null } = respond(target, options);
      return { ok: status < 400, status, json: async () => body };
    }
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  SCRIPTS.forEach(file => vm.runInContext(fs.readFileSync(path.join(ROOT, file), 'utf8'), sandbox, { filename: file }));
  ready.forEach(fn => fn());
  const settle = async () => { for (let i = 0; i < 60; i += 1) await Promise.resolve(); };
  return { window: sandbox, text: id => byId.get(id).textContent, element: id => byId.get(id), requests, settle };
}

module.exports = { loadPage, SCRIPTS };
