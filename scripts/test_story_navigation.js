/* Standalone navigation regression, with a minimal DOM stub (not a browser). */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../js/main.js"), "utf8");

function story(withDetails = true, isStory = true) {
  const details = withDetails ? { open: false } : null;
  const title = {
    focused: 0,
    focus(options) {
      assert.equal(options.preventScroll, true);
      this.focused++;
    }
  };
  return {
    details,
    title,
    scrolled: 0,
    classList: { contains: name => isStory && name === "story" },
    querySelector: name => name === "details" ? details : name === ".story-title" ? title : null,
    scrollIntoView(options) {
      assert.equal(options.block, "start");
      this.scrolled++;
    }
  };
}

function run(pathname, hash) {
  const first = story(), second = story(), single = story(false), invalid = story(true, false);
  const nodes = {
    "story-2026-01-01": first, "story-2026-01-01-2": second,
    "story-2026-01-02": single, "story-2026-01-03": invalid
  };
  const windowEvents = {}, docEvents = {}, properties = {};
  const location = { pathname, hash };
  const window = {
    matchMedia: () => ({ matches: false }),
    addEventListener: (name, callback) => { windowEvents[name] = callback; },
    getComputedStyle: () => ({ position: "sticky" })
  };
  const header = { getBoundingClientRect: () => ({ height: 72.5 }) };
  const document = {
    querySelectorAll: () => [],
    querySelector: name => name === "header" ? header : null,
    getElementById: id => nodes[id] || null,
    addEventListener: (name, callback) => { docEvents[name] = callback; },
    documentElement: {
      classList: { add() {}, remove() {} },
      style: { setProperty: (key, value) => { properties[key] = value; } }
    }
  };
  vm.runInNewContext(source, { window, document, location, setTimeout() {} });
  return { first, second, single, invalid, location, windowEvents, docEvents, properties };
}

function clickLink(state, href, extra = {}) {
  let prevented = false;
  state.docEvents.click({
    button: 0,
    target: { closest: () => ({
      getAttribute: name => name === "href" ? href : null
    }) },
    preventDefault() { prevented = true; },
    ...extra
  });
  return prevented;
}

const state = run("/satoru-home/stories.html", "#story-2026-01-01-2");
assert.equal(state.second.details.open, true);
assert.equal(state.second.scrolled, 1);
assert.equal(state.first.details.open, false);
assert.equal(state.second.title.focused, 0);
assert.equal(state.properties["--story-anchor-offset"], "85px");

// New fragment opens only the requested story, including a one-paragraph story.
state.location.hash = "#story-2026-01-01";
state.windowEvents.hashchange();
assert.equal(state.first.details.open, true);
state.location.hash = "#story-2026-01-02";
state.windowEvents.hashchange();
assert.equal(state.single.scrolled, 1);

// Repeated clicks on the same permalink still work after a manual collapse.
state.location.hash = "#story-2026-01-01-2";
state.second.details.open = false;
assert.equal(clickLink(state, state.location.hash), true);
assert.equal(state.second.details.open, true);
assert.equal(state.second.scrolled, 2);
assert.equal(state.second.title.focused, 1);

// Modified clicks keep ordinary browser behavior and leave the original page alone.
state.second.details.open = false;
for (const modifier of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true },
                        { altKey: true }, { button: 1 }, { defaultPrevented: true }]) {
  assert.equal(clickLink(state, state.location.hash, modifier), false);
  assert.equal(state.second.details.open, false);
  assert.equal(state.second.scrolled, 2);
  assert.equal(state.second.title.focused, 1);
}

// A normal click that changes the hash focuses on the target after navigation.
assert.equal(clickLink(state, "#story-2026-01-01"), true);
assert.equal(state.location.hash, "#story-2026-01-01");
state.windowEvents.hashchange();
assert.equal(state.first.title.focused, 1);
assert.equal(state.first.scrolled, 2);
// A history/fragment change without an active click must not steal focus.
state.location.hash = "#story-2026-01-01-2";
state.windowEvents.hashchange();
assert.equal(state.second.title.focused, 1);

for (const hash of ["#unknown", "#story-2026-01-03", "#story-2026-99-99", "#story-2026-01-01%20"]) {
  state.location.hash = hash;
  assert.doesNotThrow(() => state.windowEvents.hashchange());
}
assert.equal(state.invalid.scrolled, 0);
assert.equal(state.first.scrolled, 2);

const home = run("/satoru-home/index.html", "#story-2026-01-01");
assert.equal(home.first.details.open, false);
assert.equal(home.windowEvents.hashchange, undefined);
console.log("[OK] direct link, same-day suffix, single paragraph, active focus, modified clicks, history, invalid fragment, other page (DOM stub)");
