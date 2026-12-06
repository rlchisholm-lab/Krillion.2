const assert = require("node:assert/strict");
const fs = require("node:fs");
const html = fs.readFileSync("index.html", "utf8");
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match, "The page should include its game script");

const elements = new Map();
const scriptEvents = new Map();
const canvasContext = {
  fillRect() {},
  createLinearGradient() {
    return { addColorStop() {} };
  }
};

function createElement(id = "", tag = "div", dataset = {}) {
  const listeners = new Map();
  const classes = new Set();
  const element = {
    id,
    tagName: tag.toUpperCase(),
    dataset,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    style: {},
    children: [],
    classList: {
      add(...names) { names.forEach(name => classes.add(name)); },
      remove(...names) { names.forEach(name => classes.delete(name)); },
      contains(name) { return classes.has(name); },
      toggle(name, force) {
        const enabled = force === undefined ? !classes.has(name) : force;
        if (enabled) classes.add(name);
        else classes.delete(name);
        return enabled;
      }
    },
    addEventListener(type, callback) { listeners.set(type, callback); },
    dispatch(type, event = {}) {
      const callback = listeners.get(type);
      assert.ok(callback, `Expected ${id || tag} to handle ${type}`);
      callback({ currentTarget: element, preventDefault() {}, ...event });
    },
    setAttribute() {},
    focus() {},
    blur() {},
    append(...children) { element.children.push(...children); },
    replaceChildren(...children) { element.children = children; },
    getContext() { return canvasContext; }
  };
  if (id) {
    const tagMatch = html.match(new RegExp(`<[^>]*\\bid="${id}"[^>]*>`));
    element.hidden = Boolean(tagMatch && /\shidden(?:\s|>)/.test(tagMatch[0]));
    const classMatch = tagMatch && tagMatch[0].match(/\bclass="([^"]+)"/);
    if (classMatch) classMatch[1].split(/\s+/).forEach(name => classes.add(name));
    elements.set(id, element);
  }
  return element;
}

const document = {
  querySelector(selector) {
    const id = selector.match(/^#([\w-]+)$/)?.[1];
    if (id) {
      if (elements.has(id)) return elements.get(id);
      if (!html.match(new RegExp(`<[^>]*\\bid="${id}"[^>]*>`))) return null;
      return createElement(id);
    }
    const className = selector.match(/^\.([\w-]+)$/)?.[1];
    if (className) {
      const tag = html.match(new RegExp(`<[^>]*class="[^"]*\\b${className}\\b[^"]*"[^>]*>`));
      const classId = tag?.[0].match(/\bid="([\w-]+)"/)?.[1];
      return classId ? elements.get(classId) || createElement(classId) : createElement("", "div");
    }
    return null;
  },
  querySelectorAll(selector) {
    if (selector !== "[data-mode]") return [];
    return [...html.matchAll(/<button\b[^>]*data-mode="([^"]+)"[^>]*>/g)].map((item, index) => {
      const id = item[0].match(/\bid="([\w-]+)"/)?.[1] || `mode-${index}`;
      const button = elements.get(id) || createElement(id, "button", { mode: item[1] });
      button.dataset.mode = item[1];
      return button;
    });
  },
  createElement(tag) { return createElement("", tag); },
  addEventListener(type, callback) { scriptEvents.set(type, callback); }
};
const window = {
  location: { origin: "http://localhost:8001" },
  setInterval() { return 1; },
  clearInterval() {},
  setTimeout() { return 1; },
  clearTimeout() {},
  addEventListener() {}
};
const localStorage = { getItem() { return null; }, setItem() {} };

new Function("document", "window", "localStorage", match[1])(document, window, localStorage);

elements.get("begin-button").dispatch("click");
assert.equal(elements.get("home-screen").hidden, true);
assert.equal(elements.get("dive-screen").hidden, false);
assert.match(elements.get("question-prompt").textContent, /^Name /);

elements.get("quit-button").dispatch("click");
elements.get("all-modes-button").dispatch("click");
assert.equal(elements.get("mode-panel").hidden, false);
elements.get("lan-button").dispatch("click");
assert.equal(elements.get("lan-dialog").hidden, false);
elements.get("close-lan").dispatch("click");
elements.get("browse-button").dispatch("click");
assert.equal(elements.get("reference-dialog").hidden, false);

console.log("UI boot, game controls, LAN dialog, and rarity reference work.");
