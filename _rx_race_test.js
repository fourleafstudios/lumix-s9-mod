/* waitRx / feedRx 回归测试 —— 直接加载 dist_web/_app.js 的真实实现。
   用法: node _rx_race_test.js
   覆盖:
     A 旧调用形态(无基线) 必须失败 —— 复现线上 5/5 "没等到 S9WEB-END"
     B 新调用形态(带基线) 必须成功 —— 证明修复生效
     C 缓冲 trim 后不得假阳性（上一轮遗留的 END 不能被当本轮结果）
     D trim 后基线仍有效时，本轮 END 必须仍能被检出
     E feedRx 累积与截断
     F rxAbs 单调递增 */
"use strict";
const fs = require("fs");
const vm = require("vm");

const src = fs.readFileSync("dist_web/_app.js", "utf8");
const head = src.slice(0, src.indexOf('document.addEventListener("DOMContentLoaded"'));

const ctx = {
  document: { getElementById: () => null, createElement: () => ({ style: {} }) },
  window: {}, TextEncoder, TextDecoder, setTimeout, clearTimeout,
  console, Date, Math, JSON, Promise, Uint8Array, Array, Object, String, Number, RegExp,
};
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(head, ctx, { filename: "_app.js(head)" });

const { waitRx, feedRx, rxAbs } = ctx;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
function check(name, cond, detail) {
  results.push({ name, ok: !!cond, detail });
  console.log(`  ${cond ? "PASS" : "FAIL"}  ${name}${detail ? "  — " + detail : ""}`);
}

/* 复刻 runLines 时序：N 条命令，END 在最后一条的 sleep 窗口内到达 */
async function sendThenEnd(useBaseline) {
  ctx.rx = ""; ctx.rxDropped = 0;
  const base = useBaseline ? rxAbs() : undefined;
  for (let i = 0; i < 6; i++) {
    ctx.rx += "eq 11c774a20 00000000\r\n> ";
    if (i === 5) { await sleep(5); ctx.rx += "echo S9WEB-END\r\nS9WEB-END\r\n> "; }
    await sleep(25);
  }
  const hadIt = /S9WEB-END/.test(ctx.rx);
  const got = useBaseline ? await waitRx(/S9WEB-END/, 1500, base) : await waitRx(/S9WEB-END/, 1500);
  return { hadIt, matched: !!got };
}

(async () => {
  console.log("=== A/B: END 落在最后一条 sleep 窗口内（线上真实时序）===");
  const a = await sendThenEnd(false);
  check("A 旧形态(无基线) 失败", !a.matched, `缓冲内已有 END=${a.hadIt}，结果=${a.matched}`);
  const b = await sendThenEnd(true);
  check("B 新形态(带基线) 成功", b.matched, `缓冲内已有 END=${b.hadIt}，结果=${b.matched}`);

  console.log("\n=== C: trim 后不得假阳性 ===");
  // 上一轮的 END 留在缓冲尾部，本轮基线被 trim 裁掉，本轮没发 END
  ctx.rx = "x".repeat(299000) + "S9WEB-END\r\n"; ctx.rxDropped = 0;
  const baseC = rxAbs();
  feedRx("y".repeat(2000));           // 推过 300000 -> 裁到 150000
  const trimmed = ctx.rxDropped > 0;
  const c = await waitRx(/S9WEB-END/, 600, baseC);
  check("C 不把旧 END 当本轮结果", trimmed && !c, `trim 发生=${trimmed}，匹配=${!!c}`);

  console.log("\n=== D: trim 之后本轮 END 仍要能检出 ===");
  ctx.rx = "x".repeat(299000); ctx.rxDropped = 0;
  const baseD = rxAbs();
  feedRx("y".repeat(2000));           // 触发 trim
  const trimmedD = ctx.rxDropped > 0;
  feedRx("S9WEB-END\r\n");            // 本轮 END 在 trim 之后到达
  const d = await waitRx(/S9WEB-END/, 600, baseD);
  check("D trim 后仍检出本轮 END", trimmedD && !!d, `trim 发生=${trimmedD}，匹配=${!!d}`);

  console.log("\n=== E: feedRx 累积与截断 ===");
  ctx.rx = ""; ctx.rxDropped = 0;
  feedRx("abc"); feedRx("def");
  const joined = ctx.rx;
  ctx.rx = "x".repeat(300001); ctx.rxDropped = 0;
  feedRx("y");
  check("E1 累积正确", joined === "abcdef", JSON.stringify(joined));
  check("E2 截断到 150000 且保留尾部", ctx.rx.length === 150000 && ctx.rx.endsWith("y"), `len=${ctx.rx.length}`);

  console.log("\n=== F: rxAbs 单调递增 ===");
  ctx.rx = ""; ctx.rxDropped = 0;
  const seq = [rxAbs()];
  for (let i = 0; i < 5; i++) { feedRx("z".repeat(80000)); seq.push(rxAbs()); }
  const mono = seq.every((v, i) => i === 0 || v > seq[i - 1]);
  check("F 绝对读位置不回退", mono, seq.join(" -> "));

  const failed = results.filter((r) => !r.ok);
  console.log(`\n总计 ${results.length} 项，失败 ${failed.length} 项`);
  console.log(failed.length ? "判定: FAIL" : "判定: PASS");
  process.exit(failed.length ? 1 : 0);
})();
