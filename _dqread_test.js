/* 串口 dq 读回判据的离线验证：用真实 _app.js 里的 dqQword / verifyBySerial /
   readbackCheck，把 swrite 换成一个会「回话」的假串口。 */
const fs = require("fs");
const vm = require("vm");

const src = fs.readFileSync("dist_web/_app.js", "utf8");
const cut = src.indexOf('document.addEventListener("DOMContentLoaded"');
if (cut < 0) { console.error("找不到 DOMContentLoaded 切点"); process.exit(1); }
const head = src.slice(0, cut);

function makeCtx(){
  const ctx = {
    console,
    TextDecoder, TextEncoder,
    setTimeout, clearTimeout, setInterval, clearInterval,
    Date, Math, JSON, Object, Array, Number, String, RegExp, Error, isNaN, parseInt, parseFloat,
    atob: (b) => Buffer.from(b, "base64").toString("binary"),
    navigator: {}, window: { isSecureContext: true },
    document: { getElementById: () => null, createElement: () => ({ style: {} }), addEventListener: () => {} },
    location: { protocol: "https:" },
  };
  ctx.window = Object.assign(ctx.window, { navigator: ctx.navigator, document: ctx.document });
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(head, ctx, { filename: "_app.js" });
  return ctx;
}

/* 假串口：swrite 收到 dq <hex> 时按 mem 回一行 dump；收到别的就吞掉。 */
function wire(ctx, mem, opts){
  opts = opts || {};
  const sent = [];
  let dumpLeft = opts.dumpLeft === undefined ? Infinity : opts.dumpLeft;
  ctx.port = { writable: {}, readable: {} };
  ctx.swrite = async function (s){
    sent.push(s);
    const m = /^dq ([0-9a-f]+)\r$/.exec(s);
    if (!m) return;
    if (dumpLeft <= 0) return;              /* 静默：什么都不回 */
    dumpLeft--;
    const a = parseInt(m[1], 16);
    const q = mem[a] === undefined ? 0n : mem[a];
    const hex = q.toString(16).padStart(16, "0");
    const addrHex = a.toString(16).padStart(16, "0");
    if (opts.garble) {
      ctx.feedRx("garbage line without dump\r\n>");
    } else {
      ctx.feedRx(addrHex + ": " + hex + " 0000000000000000\r\n>");
    }
  };
  ctx.__sent = sent;
}

function hexq(lo, hi){ return ((BigInt(hi >>> 0) << 32n) | BigInt(lo >>> 0)); }

let pass = 0, fail = 0;
function ck(name, cond, extra){
  if (cond) { pass++; console.log("PASS " + name); }
  else { fail++; console.log("FAIL " + name + (extra ? "  " + extra : "")); }
}

(async function main(){
  /* ---------- A. dqQword 解析：eq 16 字符 → lo/hi 归属 ---------- */
  {
    const ctx = makeCtx();
    /* 期望值来自 eq 11c44ba70 000000011E5B4000：lo=0x1E5B4000, hi=0x1 */
    const mem = { 0x11c44ba70: hexq(0x1E5B4000, 1) };
    wire(ctx, mem);
    const g = await ctx.dqQword(0x11c44ba70, 400);
    ck("A1 dqQword 拿到回包", !!g);
    ck("A2 lo=0x1E5B4000", g && (g.lo >>> 0) === 0x1E5B4000,
       g && "got 0x" + (g.lo >>> 0).toString(16));
    ck("A3 hi=0x1", g && (g.hi >>> 0) === 1, g && "got 0x" + (g.hi >>> 0).toString(16));
    ck("A4 发出的命令是 dq <hex>\\r", ctx.__sent[0] === "dq 11c44ba70\r", ctx.__sent[0]);
  }

  /* ---------- B. slotOf 仍与 dq 的 lo/hi 定义一致 ---------- */
  {
    const ctx = makeCtx();
    const sl = ctx.slotOf("eq 11c44ba70 000000011E5B4000");
    ck("B1 slotOf lo", (sl.wantLo >>> 0) === 0x1E5B4000);
    ck("B2 slotOf hi", (sl.wantHi >>> 0) === 1);
    ck("B3 slotOf 双满掩码", (sl.maskLo >>> 0) === 0xFFFFFFFF && (sl.maskHi >>> 0) === 0xFFFFFFFF);
  }

  /* ---------- C. verifyBySerial 全对 ---------- */
  {
    const ctx = makeCtx();
    const mem = {
      0x11c44ba70: hexq(0x1E5B4000, 1),
      0x11c93f298: hexq(0x1E5B4000, 1),
    };
    wire(ctx, mem);
    const map = ctx.foldExpects([
      ctx.slotOf("eq 11c44ba70 000000011E5B4000"),
      ctx.slotOf("eq 11c93f298 000000011E5B4000"),
    ]);
    const r = await ctx.verifyBySerial(map, null);
    ck("C1 ok=true", r.ok === true);
    ck("C2 checked=2", r.checked === 2, "checked=" + r.checked);
    ck("C3 无 bad", r.bad.length === 0);
  }

  /* ---------- D. verifyBySerial 一处不符 ---------- */
  {
    const ctx = makeCtx();
    const mem = {
      0x11c44ba70: hexq(0x1E5B4000, 1),
      0x11c93f298: hexq(0x0FA00FB0, 0),      /* 还是库存值 —— 没写进去 */
    };
    wire(ctx, mem);
    const map = ctx.foldExpects([
      ctx.slotOf("eq 11c44ba70 000000011E5B4000"),
      ctx.slotOf("eq 11c93f298 000000011E5B4000"),
    ]);
    const r = await ctx.verifyBySerial(map, null);
    ck("D1 ok=false", r.ok === false);
    ck("D2 恰好 1 处不符", r.bad.length === 1, "bad=" + r.bad.length);
    ck("D3 报的是没写进去那个地址", r.bad[0] && r.bad[0].a === 0x11c93f298,
       r.bad[0] && "0x" + r.bad[0].a.toString(16));
    ck("D4 读到的是库存值", r.bad[0] && (r.bad[0].lo >>> 0) === 0x0FA00FB0);
  }

  /* ---------- E. ed 只覆盖落点半字 ---------- */
  {
    const ctx = makeCtx();
    const mem = { 0x9000: hexq(0xAABBCCDD, 0x11223344) };
    wire(ctx, mem);
    const map = ctx.foldExpects([ctx.slotOf("ed 9000 AABBCCDD")]);   /* 地址 %8 == 0 → 覆盖 lo */
    const r = await ctx.verifyBySerial(map, null);
    ck("E1 ed 落在 lo：hi 不参与判定，仍通过", r.ok === true && r.checked === 1,
       "ok=" + r.ok + " bad=" + r.bad.length);
    const ctx2 = makeCtx();
    wire(ctx2, { 0x9000: hexq(0xAABBCCDD, 0x11223344) });
    const map2 = ctx2.foldExpects([ctx2.slotOf("ed 9004 AABBCCDD")]); /* 落 hi */
    const r2 = await ctx2.verifyBySerial(map2, null);
    ck("E2 ed 落在 hi：读到的 hi=0x11223344 与期望 0xAABBCCDD 不符", r2.ok === false && r2.bad.length === 1,
       "ok=" + r2.ok + " bad=" + r2.bad.length);
  }

  /* ---------- F. 串口彻底不回话 → dead ---------- */
  {
    const ctx = makeCtx();
    wire(ctx, {}, { dumpLeft: 0 });
    const map = ctx.foldExpects([
      ctx.slotOf("eq 11c44ba70 000000011E5B4000"),
      ctx.slotOf("eq 11c44ba78 000000011E5B4000"),
      ctx.slotOf("eq 11c44ba80 000000011E5B4000"),
      ctx.slotOf("eq 11c44ba88 000000011E5B4000"),
    ]);
    const t0 = Date.now();
    const r = await ctx.verifyBySerial(map, null);
    ck("F1 判定通道已死", r.dead === true);
    ck("F2 三次失败即收手（剩余地址进 unreadable）", r.unreadable.length === 2,
       "unreadable=" + r.unreadable.length);
    ck("F3 没有把 4 个地址全等完（耗时 < 8s）", Date.now() - t0 < 8000,
       (Date.now() - t0) + "ms");
  }

  /* ---------- G. 回包是垃圾 → 不误判为通过 ---------- */
  {
    const ctx = makeCtx();
    wire(ctx, {}, { garble: true });
    const map = ctx.foldExpects([ctx.slotOf("eq 11c44ba70 000000011E5B4000")]);
    const r = await ctx.verifyBySerial(map, null);
    ck("G1 垃圾回包不算通过", r.ok === false);
  }

  /* ---------- H. readbackCheck 串口优先、无需 USB ---------- */
  {
    const ctx = makeCtx();
    wire(ctx, { 0x11c44ba70: hexq(0x1E5B4000, 1) });
    ctx.usbDev = null;                                   /* 没有 USB 通道 */
    const built = { lines: ["echo S9WEB-BEGIN", "eq 11c44ba70 000000011E5B4000", "echo S9WEB-END"], writes: 1 };
    const r = await ctx.readbackCheck(built);
    ck("H1 没 USB 也做了校验", r && r.checked === 1, JSON.stringify(r && { c: r.checked, ok: r.ok }));
    ck("H2 校验通过", r && r.ok === true);
  }

  /* ---------- I. runLines 开头的 dq 预探（静默时不抛异常、照样下发） ---------- */
  {
    const ctx = makeCtx();
    wire(ctx, {}, { dumpLeft: 0 });
    const built = { lines: ["echo S9WEB-BEGIN", "eq 11c44ba70 000000011E5B4000", "echo S9WEB-END"], writes: 1 };
    let threw = null;
    try { await ctx.runLines(built, "单条测试", null); } catch (e){ threw = e; }
    ck("I1 串口静默时 runLines 不抛异常", threw === null, threw && threw.message);
    ck("I2 仍然把 eq 发了出去", ctx.__sent.some(function(s){ return s.indexOf("eq 11c44ba70") === 0; }));
  }

  /* ---------- J. runLines 末尾的判定挂到 built.verify ---------- */
  {
    const ctx = makeCtx();
    wire(ctx, { 0x11c44ba70: hexq(0x1E5B4000, 1) });
    const built = { lines: ["echo S9WEB-BEGIN", "eq 11c44ba70 000000011E5B4000", "echo S9WEB-END"], writes: 1 };
    const out = await ctx.runLines(built, "单条测试", null);
    ck("J1 built.verify 已挂上", out && out.verify && out.verify.ok === true,
       JSON.stringify(out && out.verify && { ok: out.verify.ok, c: out.verify.checked }));
  }

  /* ---------- K. 多模块整包：dq 有回传时不许中途判死 ---------- */
  {
    const ctx = makeCtx();
    const pj = fs.readFileSync("dist_web/payload.js", "utf8");
    vm.runInContext(pj, ctx, { filename: "payload.js" });
    const S9 = ctx.loadPayload();
    ck("K0 载荷可用", S9 && S9.all && S9.all.S9_0B && S9.all.S9_NR0);

    const names = ["S9_0B", "S9_NR0"];
    const built = ctx.buildLines(names);
    /* 用真实命令行折叠出期望表，再把它当作「已经写进去的相机内存」。
       注意必须从 built.lines 取（里面 eq 是 16 字符、ed 是 8 字符，
       自己拼 eq 会把 ed 的 4 字节写错成 8 字节）。 */
    const mem = {};
    const expMap = ctx.foldExpects(built.lines.map(ctx.slotOf).filter(Boolean));
    for (const k of Object.keys(expMap)){
      const qa = Number(k), r = expMap[k];
      mem[qa] = hexq((r.lo.v & r.lo.m) >>> 0, (r.hi.v & r.hi.m) >>> 0);
    }
    wire(ctx, mem);
    const out = await ctx.runLines(built, "多模块测试", null);
    ck("K1 整包跑完（未被分段探针误杀）", out && out.writes === built.writes,
       "writes=" + (out && out.writes) + "/" + built.writes);
    ck("K2 全部分段点都发出去了", ctx.__sent.filter(s => s.indexOf("echo ") === 0).length >= 4,
       "echo 条数=" + ctx.__sent.filter(s => s.indexOf("echo ") === 0).length);
    ck("K3 最终判定 ok", out && out.verify && out.verify.ok === true,
       JSON.stringify(out && out.verify && { ok: out.verify.ok, c: out.verify.checked }));
    ck("K4 没有残留的 echo 探针", !ctx.__sent.some(s => s.indexOf("S9WEB-PROBE") >= 0));
  }

  console.log("\n" + pass + " pass / " + fail + " fail");
  process.exit(fail ? 1 : 0);
})();
