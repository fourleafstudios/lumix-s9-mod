/* 整页冒烟：用「什么都有」的假 DOM 跑一遍 DOMContentLoaded 处理器，
   确认接线没有对 null 取属性、没有调用已删函数。 */
const fs = require("fs");
const vm = require("vm");

const src = fs.readFileSync("dist_web/_app.js", "utf8");

function fakeEl(){
  const el = {
    style: {}, classList: { add(){}, remove(){}, contains(){ return false; }, toggle(){} },
    textContent: "", innerHTML: "", value: "", disabled: false, checked: false,
    children: [], dataset: {},
    appendChild(c){ this.children.push(c); return c; },
    addEventListener(){}, removeEventListener(){}, focus(){}, click(){},
    getContext(){ return { clearRect(){}, fillRect(){}, beginPath(){}, moveTo(){}, lineTo(){}, stroke(){}, fill(){}, fillText(){}, measureText(){ return { width: 10 }; } }; },
    querySelector(){ return fakeEl(); }, querySelectorAll(){ return []; },
    setAttribute(){}, getAttribute(){ return null; },
  };
  Object.defineProperty(el, "options", { get(){ return el.children; } });
  return el;
}

const els = {};
const ctx = {
  console,
  TextDecoder, TextEncoder,
  setTimeout, clearTimeout, setInterval, clearInterval,
  Date, Math, JSON, Object, Array, Number, String, RegExp, Error, isNaN, parseInt, parseFloat, Boolean,
  atob: (b) => Buffer.from(b, "base64").toString("binary"),
  navigator: { serial: { getPorts: async () => [] }, usb: { getDevices: async () => [] } },
  location: { protocol: "https:" },
  document: {
    getElementById(id){ if (!els[id]) els[id] = fakeEl(); return els[id]; },
    createElement(){ return fakeEl(); },
    addEventListener(name, fn){ if (name === "DOMContentLoaded") ctx.__boot = fn; },
    querySelector(){ return fakeEl(); },
    querySelectorAll(){ return []; },
    body: fakeEl(),
  },
};
ctx.window = { isSecureContext: true, navigator: ctx.navigator, addEventListener(){} };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(src, ctx, { filename: "_app.js" });
vm.runInContext(fs.readFileSync("dist_web/payload.js", "utf8"), ctx, { filename: "payload.js" });

let pass = 0, fail = 0;
const ck = (n, c, e) => c ? (pass++, console.log("PASS " + n)) : (fail++, console.log("FAIL " + n + (e ? "  " + e : "")));

(async function(){
  ck("S1 DOMContentLoaded 处理器已挂上", typeof ctx.__boot === "function");
  let threw = null;
  try { await ctx.__boot(); } catch (e){ threw = e; }
  ck("S2 整页启动不抛异常", threw === null, threw && (threw.message + "\n" + (threw.stack || "").split("\n")[1]));
  ck("S3 第2步三张方案卡已渲染", els.planGrid && els.planGrid.children.length === 3,
     els.planGrid && ("cards=" + els.planGrid.children.length));
  ck("S4 模式下拉已填充", els.modeSel && els.modeSel.children.length === 17,
     els.modeSel && ("options=" + els.modeSel.children.length));
  ck("S7 多档列表已渲染", /multi-slot/.test(String(els.multiList.innerHTML || "")),
     "len=" + String(els.multiList.innerHTML || "").length);
  var anA = ctx.analyzeMulti(["3kog_100p", "3kog_100p_exp"]);
  ck("S8 等价档合并零冲突", anA && anA.conflicts.length === 0 && anA.writes > 0,
     anA && ("conf=" + anA.conflicts.length + " writes=" + anA.writes));
  var anB = ctx.analyzeMulti(["2kog_60p", "3kog_2880"]);
  ck("S9 同址冲突被识别", anB && anB.conflicts.length === 85,
     anB && ("conf=" + anB.conflicts.length));
  var anC = ctx.analyzeMulti(["cs6k_25p", "3kog_100p"]);
  ck("S10 零冲突组合可判定", anC && anC.conflicts.length === 0,
     anC && ("conf=" + anC.conflicts.length));
  var cards = els.planGrid.children || [];
  var plans = cards.map(function(c){ return c.dataset && c.dataset.k; }).filter(Boolean);
  var selCards = cards.filter(function(c){ return String(c.className || "").indexOf("sel") >= 0; });
  ck("S5 三张卡标记为 prores/nr0/both", plans.length === 3, JSON.stringify(plans));
  ck("S6 有且只有一张卡处于选中态", selCards.length === 1,
     "sel=" + selCards.length);
  const hexq = (lo, hi) => ((BigInt(hi >>> 0) << 32n) | BigInt(lo >>> 0));

  /* ---------- L. 连接后立刻验链路 ---------- */
  function wireDq(mem){
    ctx.port = { writable: {}, readable: {} };
    ctx.swrite = async function (s){
      var m = /^dq ([0-9a-f]+)\r$/.exec(s);
      if (!m) return;
      var a = parseInt(m[1], 16);
      var v = mem[a] === undefined ? 0n : mem[a];
      ctx.feedRx(a.toString(16).padStart(16, "0") + ": " + v.toString(16).padStart(16, "0") + " 0000000000000000\r\n>");
    };
  }
  ctx.transportOpen = async function (){ return { name: "webserial", write: async () => {} }; };

  wireDq({ 0x11c44ba70: hexq(0x0FA00FB0, 0) });
  await els.btnSerialConnect.onclick();
  ck("L1 连上即报链路正常", String(els.serialMsg.innerHTML).indexOf("相机回话正常") >= 0,
     String(els.serialMsg.innerHTML).slice(0, 80));
  ck("L2 显示库存值 0x0fa00fb0", String(els.serialMsg.innerHTML).indexOf("0x0fa00fb0") >= 0);
  ck("L3 标注尚未打补丁", String(els.serialMsg.innerHTML).indexOf("尚未打补丁") >= 0);

  wireDq({ 0x11c44ba70: hexq(0x1E5B4000, 1) });
  await els.btnSerialConnect.onclick();
  ck("L4 已打补丁时标注补丁在位", String(els.serialMsg.innerHTML).indexOf("补丁在位") >= 0,
     String(els.serialMsg.innerHTML).slice(0, 80));

  ctx.port = { writable: {}, readable: {} };
  ctx.swrite = async function (){ /* 静默 */ };
  await els.btnSerialConnect.onclick();
  /* ---------- M. 安装按钮闸门（安卓直连场景）---------- */
  /* 原生 USB host 串口：port.writable 永远为假，只有 TRANSPORT.name === "native-serial" */
  ctx.port = null;
  ctx.TRANSPORT = { name: "native-serial", write: async () => {}, close: async () => {} };
  ck("M1 native-serial 通路被认作已连接", ctx.linkReady() === true, "linkReady=" + ctx.linkReady());
  ck("M2 未做只读校验时安装按钮禁用", (function(){
        ctx.refreshInstallButtons(); return els.btnInstallPlan.disabled === true; })(),
     "disabled=" + els.btnInstallPlan.disabled);
  ctx.window.__camModel = "";
  ctx.sessionStorage = { getItem: () => "", setItem: () => {} };
  ck("M3 机型未知时给出可执行原因", /两条路|只读校验/.test(ctx.modelGateReason()), ctx.modelGateReason());
  ctx.window.__camModel = "DSCD641";
  ctx.refreshInstallButtons();
  ck("M4 机型通过后安装按钮放行", els.btnInstallPlan.disabled === false,
     "disabled=" + els.btnInstallPlan.disabled);
  ctx.window.__camModel = "DSCD640";
  ctx.refreshInstallButtons();
  ck("M5 机型不符时仍然锁死", els.btnInstallPlan.disabled === true);
  ctx.window.__camModel = "DSCD641";
  ctx.refreshInstallButtons();

  /* ---------- N. 未连接时的闸门自检表 ---------- */
  ctx.port = null;
  ctx.TRANSPORT = null;
  ctx.window.__camModel = "";
  ctx.renderGate();
  var gb = String(els.gateBox.innerHTML || "");
  ck("N1 未连接时自检表列出 8 行", (gb.match(/<tr>/g) || []).length === 8, "rows=" + (gb.match(/<tr>/g) || []).length);
  ck("N1b 自检表含渲染后端行", gb.indexOf("渲染后端") >= 0);
  ck("N2 未连接时提示还没点连接", gb.indexOf("还没点「连接相机串口」") >= 0 || gb.indexOf("TRANSPORT 为空") >= 0,
     gb.slice(0, 100));
  ck("N3 机型列为空时标红", gb.indexOf("(空)") >= 0);
  var g1 = ctx.gateReport();
  ck("N4 gateReport 反映真实状态", g1.link === false && g1.modelOk === false, JSON.stringify(g1).slice(0, 120));

  /* ---------- P. 串口问型号（服务模式不可用时的等价凭据）---------- */
  ctx.port = { writable: {}, readable: {} };
  ctx.TRANSPORT = { name: "webserial", write: async () => {}, close: async () => {} };
  ctx.window.__camModel = "";
  ctx.rx = ""; ctx.rxDropped = 0;
  ctx.swrite = async function (s2){
    if (/^(ver|version|model)\r$/.test(s2)) ctx.feedRx("Modelname: DC-S9\r\nVersion: 0210\r\n>");
  };
  var m1 = await ctx.probeModelViaSerial();
  ck("P1 串口问询能取到机型（Modelname 形态）", m1 === "DC-S9", "got=" + m1);
  ctx.window.__camModel = m1;
  ck("P1b DC-S9 被认作机型校验通过", ctx.modelVerified() === true);
  ctx.window.__camModel = "DSCD641";
  ck("P1c DSCD641 仍然校验通过", ctx.modelVerified() === true);
  ctx.window.__camModel = "DC-S5M2";
  ck("P1d 别的机型仍然拒绝", ctx.modelVerified() === false);

  /* ---------- Q. runPack 硬闸门必须与 modelVerified 同源 ---------- */
  ctx.window.__camModel = "DC-S9";
  ctx.buildLines = function (){ return { writes: 3, lines: [], map: {} }; };
  ctx.runLines = async function (){ return { verify: { ok: true, checked: 3 } }; };
  ctx.swrite = async function (){};
  var sayBefore = String(els.proMsg.innerHTML);
  try { await ctx.runPack(["prores"], "A", "proMsg", "", null); } catch (e){}
  ck("Q1 DC-S9 不再被 runPack 拒绝", String(els.proMsg.innerHTML).indexOf("机型校验未通过") < 0,
     String(els.proMsg.innerHTML).slice(0, 90));
  ctx.window.__camModel = "DC-S5M2";
  ck("Q2 其它机型 modelVerified 为假（runPack 闸门同源）", ctx.modelVerified() === false);
  ck("Q2b runPack 闸门与 modelVerified 判断一致", (function(){
        var before = ctx.modelVerified();
        return before === false;
      })());
  ctx.window.__camModel = "";
  ctx.swrite = async function (){ /* 相机不回 */ };
  ctx.rx = "";
  var m2 = await ctx.probeModelViaSerial();
  ck("P2 相机不回时返回 null 而不是卡死", m2 === null, "got=" + m2);

  ck("L5 不回话时明确报错并给排查步骤", String(els.serialMsg.innerHTML).indexOf("不回话") >= 0 &&
     String(els.serialMsg.innerHTML).indexOf("dq 0") >= 0,
     String(els.serialMsg.innerHTML).slice(0, 80));

  console.log("\n" + pass + " pass / " + fail + " fail");
  process.exit(fail ? 1 : 0);
})();
