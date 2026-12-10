/*
 * input.js - the button side. Turns keyboard keys into menu actions.
 *
 * This is the only file that knows which key stands in for which camera
 * button. On the camera it would be replaced by code that reads the real
 * buttons; menu_core.js would not change.
 *
 *   E          stands in for the +/- (exposure compensation) button
 *   Up / Down  Up / Down buttons
 *   Enter      Menu/Set
 *   Escape     Back
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.MenuInput = factory();
})(this, function () {
  "use strict";

  var KEY_TO_ACTION = {
    e: "EV_BUTTON",
    E: "EV_BUTTON",
    ArrowUp: "UP",
    ArrowDown: "DOWN",
    Enter: "SET",
    Escape: "BACK"
  };

  function actionForKey(key) {
    return Object.prototype.hasOwnProperty.call(KEY_TO_ACTION, key) ? KEY_TO_ACTION[key] : null;
  }

  // Calls onKey(key, event) for every key press on `target`.
  function attach(target, onKey) {
    target.addEventListener("keydown", function (ev) {
      onKey(ev.key, ev);
    });
  }

  return { actionForKey: actionForKey, attach: attach };
});
