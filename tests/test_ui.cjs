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
    style: { setProperty(name, value) { this[name] = value; } },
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
      return callback({ currentTarget: element, preventDefault() {}, ...event });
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
  location: { origin: "http://localhost:8000" },
  setInterval() { return 1; },
  clearInterval() {},
  setTimeout() { return 1; },
  clearTimeout() {},
  addEventListener() {}
};
const localStorage = { getItem() { return null; }, setItem() {} };
const scoreRequests = [];
const promptDeck = [
  { prompt: "a pasta dish", lists: [["spaghetti"], [], [], [], [], []] },
  { prompt: "a shoe brand", lists: [["nike"], [], [], [], [], []] },
  { prompt: "a breakfast food", lists: [[], ["eggs benedict"], [], [], [], []] }
];
let promptRequestCount = 0;
let responseIsHtml = false;
let responseStatus = 404;
global.fetch = async (path, options) => {
  if (path.startsWith("/api/prompts?mode=")) {
    promptRequestCount += 1;
    const questions = promptRequestCount <= 2 ? promptDeck : [...promptDeck].reverse();
    return {
      ok: true,
      status: 200,
      async text() { return JSON.stringify({ questions }); }
    };
  }
  const request = JSON.parse(options.body);
  scoreRequests.push({ path, request });
  return {
    ok: !responseIsHtml,
    status: responseIsHtml ? responseStatus : 200,
    async text() {
      if (responseIsHtml) return "<!doctype html><title>Not found</title>";
      if (request.answer === "spagheti" && !request.accept_uncorrected) {
        return JSON.stringify({ suggestion: "spaghetti" });
      }
      if (request.answer === "eggs benadict" && !request.accept_uncorrected) {
        return JSON.stringify({ suggestion: "eggs benedict" });
      }
      if (request.answer === "china") {
        return JSON.stringify({
          invalid_answer: true,
          message: "That is not a known answer for this prompt. Try a valid answer."
        });
      }
      return JSON.stringify({
        tier: "Plankton",
        points: 10,
        source: "Curated reference",
        review_required: false
      });
    }
  };
};

new Function("document", "window", "localStorage", match[1])(document, window, localStorage);

(async () => {
  await elements.get("begin-button").dispatch("click");
  assert.equal(elements.get("home-screen").hidden, true);
  assert.equal(elements.get("dive-screen").hidden, false);
  assert.equal(elements.get("question-prompt").textContent, "Name a pasta dish");

  await elements.get("quit-button").dispatch("click");
  elements.get("all-modes-button").dispatch("click");
  assert.equal(elements.get("mode-panel").hidden, false);
  elements.get("lan-button").dispatch("click");
  assert.equal(elements.get("lan-dialog").hidden, false);
  await elements.get("close-lan").dispatch("click");
  elements.get("browse-button").dispatch("click");
  assert.equal(elements.get("reference-dialog").hidden, false);
  elements.get("close-reference").dispatch("click");

  await elements.get("begin-button").dispatch("click");
  elements.get("answer-input").value = "spagheti";
  assert.equal(elements.get("question-prompt").textContent, "Name a pasta dish");
  await elements.get("answer-form").dispatch("submit");
  assert.equal(elements.get("answer-input").value, "spaghetti");
  assert.equal(scoreRequests.length, 2);
  assert.equal(scoreRequests[0].path, "/api/score");
  assert.equal(scoreRequests[0].request.answer, "spagheti");
  assert.equal(scoreRequests[1].request.answer, "spaghetti");
  assert.equal(scoreRequests[1].request.accept_uncorrected, true);
  assert.match(elements.get("answer-points").textContent, /\+10 PTS/);

  await elements.get("next-button").dispatch("click");
  elements.get("answer-input").value = "china";
  await elements.get("answer-form").dispatch("submit");
  assert.equal(scoreRequests.length, 3);
  assert.equal(elements.get("dive-card").classList.contains("revealed"), false);
  assert.match(elements.get("form-note").textContent, /not a known answer/);

  responseIsHtml = true;
  elements.get("answer-input").value = "ravioli";
  await elements.get("answer-form").dispatch("submit");
  assert.match(elements.get("form-note").textContent, /non-JSON response \(HTTP 404\)/);
  assert.match(elements.get("form-note").textContent, /http:\/\/localhost:8000\/api\/health/);
  responseStatus = 501;
  await elements.get("answer-form").dispatch("submit");
  assert.match(elements.get("form-note").textContent, /static file server cannot handle scoring requests/);
  assert.match(elements.get("form-note").textContent, /python3 server\.py --host 0\.0\.0\.0 --port 8000/);

  responseIsHtml = false;
  elements.get("answer-input").value = "nike";
  await elements.get("answer-form").dispatch("submit");
  elements.get("next-button").dispatch("click");
  assert.equal(elements.get("question-prompt").textContent, "Name a breakfast food");
  elements.get("answer-input").value = "eggs benadict";
  await elements.get("answer-form").dispatch("submit");
  assert.equal(elements.get("answer-input").value, "eggs benedict");
  assert.equal(scoreRequests.at(-1).request.answer, "eggs benedict");
  assert.equal(scoreRequests.at(-1).request.accept_uncorrected, true);
  assert.notEqual(elements.get("dive-screen").style["--depth-darkness"], "0.000");

  await elements.get("quit-button").dispatch("click");
  await elements.get("begin-button").dispatch("click");
  assert.equal(promptRequestCount, 3);
  assert.equal(elements.get("question-prompt").textContent, "Name a breakfast food");
  elements.get("answer-input").value = "eggs benedict";
  await elements.get("answer-form").dispatch("submit");
  await elements.get("next-button").dispatch("click");
  assert.equal(elements.get("question-prompt").textContent, "Name a shoe brand");
  elements.get("answer-input").value = "nike";
  await elements.get("answer-form").dispatch("submit");
  await elements.get("next-button").dispatch("click");
  assert.equal(elements.get("question-prompt").textContent, "Name a pasta dish");
  elements.get("answer-input").value = "spaghetti";
  await elements.get("answer-form").dispatch("submit");
  await elements.get("next-button").dispatch("click");
  assert.equal(promptRequestCount, 4);
  assert.equal(elements.get("question-prompt").textContent, "Name a breakfast food");
  console.log("UI controls, typo auto-correction, invalid-answer rejection, API diagnostics, LAN dialog, and reference work.");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
