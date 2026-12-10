/*
 * screen.js - the display side. Draws a menu state onto a canvas.
 *
 * Reads the state from menu_core.js and never changes it. The canvas is only a
 * stand-in for the camera's rear screen; its size here is a placeholder, not
 * the S9's real resolution. Only plain rectangles, lines and text are used, so
 * the same layout can later be redone with whatever drawing the camera allows.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.MenuScreen = factory();
})(this, function () {
  "use strict";

  var ROW_H = 48;
  var COLORS = {
    background: "#0e1216",
    frame: "#26303a",
    hint: "#6d7b8a",
    panel: "#1b222a",
    panelBorder: "#3a4856",
    title: "#9fb3c8",
    text: "#e8eef5",
    highlight: "#2f6fed",
    check: "#5fd18a"
  };

  function drawCheck(ctx, cx, cy) {
    ctx.strokeStyle = COLORS.check;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(cx - 8, cy);
    ctx.lineTo(cx - 2, cy + 7);
    ctx.lineTo(cx + 9, cy - 8);
    ctx.stroke();
  }

  function draw(ctx, state, w, h) {
    // Stand-in for the normal shooting screen.
    ctx.fillStyle = COLORS.background;
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = COLORS.frame;
    ctx.lineWidth = 2;
    ctx.strokeRect(24, 24, w - 48, h - 48);
    ctx.fillStyle = COLORS.hint;
    ctx.font = "20px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("Normal shooting screen (placeholder)", w / 2, h / 2 - 12);
    ctx.font = "16px sans-serif";
    ctx.fillText("Press E (the +/- button) to open the menu", w / 2, h / 2 + 18);

    if (!state.open) return;

    var n = state.items.length;
    var pw = 360;
    var ph = 56 + n * ROW_H + 44;
    var px = Math.round((w - pw) / 2);
    var py = Math.round((h - ph) / 2);

    ctx.fillStyle = COLORS.panel;
    ctx.fillRect(px, py, pw, ph);
    ctx.strokeStyle = COLORS.panelBorder;
    ctx.lineWidth = 2;
    ctx.strokeRect(px, py, pw, ph);

    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = COLORS.title;
    ctx.font = "bold 18px sans-serif";
    ctx.fillText("Recording mode (placeholder)", px + 20, py + 28);

    for (var i = 0; i < n; i++) {
      var ry = py + 56 + i * ROW_H;
      if (i === state.highlight) {
        ctx.fillStyle = COLORS.highlight;
        ctx.fillRect(px + 8, ry, pw - 16, ROW_H - 6);
      }
      if (i === state.selected) drawCheck(ctx, px + 34, ry + (ROW_H - 6) / 2);
      ctx.fillStyle = COLORS.text;
      ctx.font = "22px sans-serif";
      ctx.fillText(state.items[i].label, px + 62, ry + (ROW_H - 6) / 2);
    }

    ctx.fillStyle = COLORS.hint;
    ctx.font = "14px sans-serif";
    ctx.fillText("Up/Down move   Enter select   Esc back", px + 20, py + ph - 22);
  }

  return { draw: draw };
});
