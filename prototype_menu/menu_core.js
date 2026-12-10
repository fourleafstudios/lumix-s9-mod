/*
 * menu_core.js - the menu's brain. Pure logic only.
 *
 * Knows nothing about screens, canvases, keyboards or the camera. It takes a
 * state and an action and returns a new state. That is what makes it reusable:
 * later, the camera's real button code can feed it the same actions and the
 * camera's real screen code can draw the state it returns.
 *
 * Actions (what a button press means, not which key was pressed):
 *   EV_BUTTON  the +/- (exposure compensation) button
 *   UP / DOWN  move the highlight
 *   SET        Menu/Set: check the highlighted choice and close
 *   BACK       close without changing anything
 *
 * State:
 *   items      list of { id, label }
 *   open       true while the menu is showing
 *   highlight  index of the highlighted row (only meaningful while open)
 *   selected   index of the checked row, or -1 if nothing is checked yet
 *
 * step() returns { state, consumed }. "consumed" says whether the menu used
 * the button press. When it is false the press belongs to the camera as usual
 * (for example UP/DOWN while the menu is closed).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.MenuCore = factory();
})(this, function () {
  "use strict";

  var ACTIONS = ["EV_BUTTON", "UP", "DOWN", "SET", "BACK"];

  // Placeholder choices. These are only labels: nothing here touches any
  // recording setting.
  var PLACEHOLDER_ITEMS = [
    { id: "cs6k", label: "6K CinemaScope" },
    { id: "og3k", label: "3K Open Gate" },
    { id: "og2k", label: "2K Open Gate" }
  ];

  function create(items) {
    return {
      items: (items || PLACEHOLDER_ITEMS).map(function (it) {
        return { id: it.id, label: it.label };
      }),
      open: false,
      highlight: 0,
      selected: -1
    };
  }

  function copy(state, changes) {
    var next = {
      items: state.items,
      open: state.open,
      highlight: state.highlight,
      selected: state.selected
    };
    for (var k in changes) next[k] = changes[k];
    return next;
  }

  function step(state, action) {
    var n = state.items.length;

    if (!state.open) {
      // Closed: only the +/- button does anything. Everything else is the
      // camera's own business.
      if (action === "EV_BUTTON") {
        // Reopen on the checked row so the user sees their last choice.
        return { state: copy(state, { open: true, highlight: state.selected >= 0 ? state.selected : 0 }), consumed: true };
      }
      return { state: state, consumed: false };
    }

    // Open: the menu owns every button.
    switch (action) {
      case "UP":
        return { state: copy(state, { highlight: (state.highlight + n - 1) % n }), consumed: true };
      case "DOWN":
        return { state: copy(state, { highlight: (state.highlight + 1) % n }), consumed: true };
      case "SET":
        return { state: copy(state, { open: false, selected: state.highlight }), consumed: true };
      case "BACK":
        return { state: copy(state, { open: false }), consumed: true };
      case "EV_BUTTON":
        // Already open: ignore, but do not leak it to the camera.
        return { state: state, consumed: true };
      default:
        return { state: state, consumed: false };
    }
  }

  return {
    ACTIONS: ACTIONS,
    PLACEHOLDER_ITEMS: PLACEHOLDER_ITEMS,
    create: create,
    step: step
  };
});
