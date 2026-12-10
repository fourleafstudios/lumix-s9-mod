// Run with:  node prototype_menu/test_menu_core.js
// Checks the menu logic and the key mapping. No browser, no camera.
"use strict";
var assert = require("assert");
var MenuCore = require("./menu_core.js");
var MenuInput = require("./input.js");

var passed = 0;
function check(name, fn) {
  fn();
  passed++;
  console.log("  ok  " + name);
}

function run(state, actions) {
  actions.forEach(function (a) { state = MenuCore.step(state, a).state; });
  return state;
}

check("three placeholder labels, in order", function () {
  var s = MenuCore.create();
  assert.deepStrictEqual(s.items.map(function (i) { return i.label; }),
    ["6K CinemaScope", "3K Open Gate", "2K Open Gate"]);
});

check("starts closed with nothing checked", function () {
  var s = MenuCore.create();
  assert.strictEqual(s.open, false);
  assert.strictEqual(s.selected, -1);
});

check("+/- button opens the menu", function () {
  var r = MenuCore.step(MenuCore.create(), "EV_BUTTON");
  assert.strictEqual(r.state.open, true);
  assert.strictEqual(r.consumed, true);
});

check("Up/Down/Set/Back are not consumed while closed", function () {
  ["UP", "DOWN", "SET", "BACK"].forEach(function (a) {
    var r = MenuCore.step(MenuCore.create(), a);
    assert.strictEqual(r.consumed, false, a);
    assert.strictEqual(r.state.open, false, a);
  });
});

check("Down and Up move the highlight and wrap around", function () {
  var s = run(MenuCore.create(), ["EV_BUTTON", "DOWN"]);
  assert.strictEqual(s.highlight, 1);
  s = run(s, ["DOWN", "DOWN"]);
  assert.strictEqual(s.highlight, 0);
  s = run(s, ["UP"]);
  assert.strictEqual(s.highlight, 2);
});

check("Set checks the highlighted row and closes", function () {
  var s = run(MenuCore.create(), ["EV_BUTTON", "DOWN", "SET"]);
  assert.strictEqual(s.open, false);
  assert.strictEqual(s.selected, 1);
});

check("reopening shows the checkmark and starts on it", function () {
  var s = run(MenuCore.create(), ["EV_BUTTON", "DOWN", "DOWN", "SET", "EV_BUTTON"]);
  assert.strictEqual(s.open, true);
  assert.strictEqual(s.selected, 2);
  assert.strictEqual(s.highlight, 2);
});

check("Back closes without changing the selection", function () {
  var s = run(MenuCore.create(), ["EV_BUTTON", "DOWN", "SET"]);
  s = run(s, ["EV_BUTTON", "UP", "BACK"]);
  assert.strictEqual(s.open, false);
  assert.strictEqual(s.selected, 1);
});

check("Back with nothing checked leaves nothing checked", function () {
  var s = run(MenuCore.create(), ["EV_BUTTON", "DOWN", "BACK"]);
  assert.strictEqual(s.selected, -1);
});

check("+/- while open is swallowed and changes nothing", function () {
  var s = run(MenuCore.create(), ["EV_BUTTON", "DOWN"]);
  var r = MenuCore.step(s, "EV_BUTTON");
  assert.strictEqual(r.consumed, true);
  assert.strictEqual(r.state.highlight, 1);
  assert.strictEqual(r.state.open, true);
});

check("step never modifies the state it was given", function () {
  var s = MenuCore.create();
  var before = JSON.stringify(s);
  MenuCore.step(s, "EV_BUTTON");
  assert.strictEqual(JSON.stringify(s), before);
});

check("key mapping: E, arrows, Enter, Escape", function () {
  assert.strictEqual(MenuInput.actionForKey("e"), "EV_BUTTON");
  assert.strictEqual(MenuInput.actionForKey("E"), "EV_BUTTON");
  assert.strictEqual(MenuInput.actionForKey("ArrowUp"), "UP");
  assert.strictEqual(MenuInput.actionForKey("ArrowDown"), "DOWN");
  assert.strictEqual(MenuInput.actionForKey("Enter"), "SET");
  assert.strictEqual(MenuInput.actionForKey("Escape"), "BACK");
  assert.strictEqual(MenuInput.actionForKey("x"), null);
});

console.log("\n" + passed + " checks passed");
