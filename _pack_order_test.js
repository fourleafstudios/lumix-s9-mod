/* buildLines 去重 + 包顺序回归 —— 直接加载 dist_web/_app.js 的真实实现。
   用法: node _pack_order_test.js
   覆盖:
     A 单模块包：写条数 == 载荷条数，无合并提示
     B 日常包：条数 <= 三包之和，且每地址只出现一次
     C 日常包：末条必须是菜单双指针（指针切换最后这一不变量）
     D 日常包：echo 模块标记成对且顺序与写入顺序一致
     E 去重后值语义 = 最后一个模块的值（覆盖顺序）
     F 每个包都能通过 rangeOk，无 EEPROM 禁区
     G 仅菜单表 / 单档：不因去重丢条 */
"use strict";
const fs = require("fs");
const vm = require("vm");

const src = fs.readFileSync("dist_web/_app.js", "utf8");
const head = src.slice(0, src.indexOf('document.addEventListener("DOMContentLoaded"'));

const ctx = {
  document: { getElementById: () => null, createElement: () => ({ style: {} }) },
  window: {}, TextEncoder, TextDecoder, setTimeout, clearTimeout,
  console, Date, Math, JSON, Promise, Uint8Array, Array, Object, String, Number, RegExp,
  atob: (b) => Buffer.from(b, "base64").toString("binary"),
};
ctx.globalThis = ctx;
/* payload.js 需要一个 window 对象承载 S9_PAYLOAD */
const pj = fs.readFileSync("dist_web/payload.js", "utf8");
vm.createContext(ctx);
vm.runInContext(pj, ctx, { filename: "payload.js" });
vm.runInContext(head, ctx, { filename: "_app.js(head)" });

const results = [];
function check(name, cond, detail) {
  results.push({ name, ok: !!cond, detail });
  console.log(`  ${cond ? "PASS" : "FAIL"}  ${name}${detail ? "  — " + detail : ""}`);
}

ctx.loadPayload();
const S9 = ctx.S9;
const { buildLines } = ctx;

const MENU_PTRS = new Set([0x11C44BA70, 0x11C93F298]);

function analyze(names) {
  const built = buildLines(names);
  const writes = built.lines.filter((s) => s.startsWith("eq ") || s.startsWith("ed "));
  const addrs = writes.map((s) => parseInt(s.split(" ")[1], 16));
  return { built, writes, addrs };
}

console.log("=== A: 单模块包条数 ===");
{
  const raw = S9.all["S9_MENU"].addr.length;
  const a = analyze(["S9_MENU"]);
  check("仅菜单表：写条数 == 载荷条数", a.writes.length === raw, `${a.writes.length} vs ${raw}`);
  check("仅菜单表：built.writes 与实际 eq/ed 行数一致", a.built.writes === a.writes.length);
}

console.log("\n=== B: 日常包去重 ===");
{
  const n0 = S9.all["S9_0B"].addr.length;
  const n1 = S9.all["S9_NR0"].addr.length;
  const n2 = S9.all["S9_MENU"].addr.length;
  const a = analyze(["S9_0B", "S9_NR0", "S9_MENU"]);
  check("写条数 <= 三包之和", a.writes.length <= n0 + n1 + n2,
        `${a.writes.length} <= ${n0 + n1 + n2}`);
  const uniq = new Set(a.addrs);
  check("每个地址只出现一次", uniq.size === a.addrs.length,
        `${a.addrs.length} 条 / ${uniq.size} 唯一`);
  console.log(`        0B=${n0} NR0=${n1} MENU=${n2} 合计=${n0 + n1 + n2} -> 去重后=${a.writes.length}`);
}

console.log("\n=== C: 指针切换必须是最后一个动作 ===");
{
  const a = analyze(["S9_0B", "S9_NR0", "S9_MENU"]);
  const tail = a.addrs.slice(-2);
  check("末两条是菜单双指针", tail.every((x) => MENU_PTRS.has(x)),
        tail.map((x) => "0x" + x.toString(16)).join(", "));
  const anyPtrBefore = a.addrs.slice(0, -2).some((x) => MENU_PTRS.has(x));
  check("倒数第三条起不含指针", !anyPtrBefore);
}

console.log("\n=== D: echo 模块标记 ===");
{
  const a = analyze(["S9_0B", "S9_NR0", "S9_MENU"]);
  const marks = a.built.lines.filter((s) => s.startsWith("echo "));
  check("首标记 S9WEB-BEGIN", marks[0] === "echo S9WEB-BEGIN");
  check("末标记 S9WEB-END", marks[marks.length - 1] === "echo S9WEB-END");
  const body = marks.slice(1, -1);
  check("模块标记成对", body.length % 2 === 0, `${body.length} 条`);
  const begins = body.filter((s) => s.endsWith("-BEGIN")).map((s) => s.slice(5, -6));
  const ends = body.filter((s) => s.endsWith("-END")).map((s) => s.slice(5, -4));
  check("BEGIN/END 模块名序列一致", begins.join() === ends.join(), begins.join(" -> "));
  check("模块顺序为 0B,NRO,MENU", begins.join() === "S9_0B,S9_NR0,S9_MENU", begins.join(" -> "));
}

console.log("\n=== E: 去重后取最后一个模块的值 ===");
{
  const names = ["S9_0B", "S9_NR0", "S9_MENU"];
  const lastVal = {};
  for (const nm of names) {
    const m = S9.all[nm];
    for (let i = 0; i < m.addr.length; i++) lastVal[m.addr[i]] = { v: m.val[i], k: m.kind[i] };
  }
  const a = analyze(names);
  let mismatch = 0, sample = "";
  for (const ln of a.writes) {
    const p = ln.split(" ");
    const va = parseInt(p[1], 16);
    const want = lastVal[va];
    if (!want || want.v !== p[2]) {
      mismatch++;
      if (!sample) sample = `0x${va.toString(16)}: 发 ${p[2]} 期望 ${want && want.v}`;
    }
  }
  check("每条发出的值都等于最后模块的值", mismatch === 0, mismatch ? `${mismatch} 条不符，例 ${sample}` : "");
}

console.log("\n=== F: 区间校验 ===");
{
  for (const pk of [["S9_0B"], ["S9_NR0"], ["S9_MENU"], ["S9_0B", "S9_NR0", "S9_MENU"]]) {
    let err = null;
    try { buildLines(pk); } catch (e) { err = e.message; }
    check(`${pk.join("+")} 通过 rangeOk`, err === null, err || "");
  }
}

console.log("\n=== G: 单档不因去重丢条 ===");
{
  const keys = Object.keys(S9.all).filter((k) => !["S9_0B", "S9_NR0", "S9_MENU", "PRO"].includes(k));
  let bad = 0, sample = "";
  for (const k of keys) {
    const raw = S9.all[k].addr.length;
    const a = analyze([k]);
    if (a.writes.length !== raw) { bad++; if (!sample) sample = `${k}: ${a.writes.length} vs ${raw}`; }
  }
  check(`全部 ${keys.length} 个单档：写条数 == 载荷条数`, bad === 0, sample);
}

const fails = results.filter((r) => !r.ok).length;
console.log(`\n=== 总判定: ${fails === 0 ? "PASS" : "FAIL"} (${results.length - fails}/${results.length}) ===`);
process.exit(fails === 0 ? 0 : 1);
