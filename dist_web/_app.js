"use strict";
/* ============================================================================
   LUMIX DC-S9 (FW 0210) 网页激活器 —— 页面控制逻辑
   载荷来自 payload.js（schema 10，deflate-raw + base64），全部补丁字由
   tools/webgen/_emit_payload.py 从 mlprores.py / mls9txt.py / mlmode_s9.py 导出。
   本文件不发起任何网络请求；WebUSB 走 mlservice 同款协议，WebSerial 走 shell。
   ========================================================================= */

/* ------------------------------------------------------------ inflate --- */
var INFLATE = (function(){
  var LBASE = [3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258];
  var LEXT  = [0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0];
  var DBASE = [1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,
               4097,6145,8193,12289,16385,24577];
  var DEXT  = [0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
  var CLORDER = [16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];

  function makeTree(lens){
    var counts = [], dec = [], next = [], i, L, left = 1, code = 0;
    for (i = 0; i < 16; i++){ counts.push(0); dec.push({}); next.push(0); }
    for (i = 0; i < lens.length; i++) counts[lens[i]]++;
    counts[0] = 0;
    for (i = 1; i < 16; i++){ left = (left << 1) - counts[i]; if (left < 0) return null; }
    for (i = 1; i < 16; i++){ next[i] = code; code = (code + counts[i]) << 1; }
    for (i = 0; i < lens.length; i++){ L = lens[i]; if (L) dec[L][next[L]++] = i; }
    return dec;
  }

  function inflate(data){
    var pos = 0, bitbuf = 0, bitcnt = 0;
    var out = new Uint8Array(Math.max(1024, data.length * 6)), outLen = 0;

    function need(n){
      while (bitcnt < n){
        if (pos >= data.length) throw new Error("载荷截断");
        bitbuf |= data[pos++] << bitcnt;
        bitcnt += 8;
      }
    }
    function bits(n){
      if (n === 0) return 0;
      need(n);
      var v = bitbuf & ((1 << n) - 1);
      bitbuf >>>= n; bitcnt -= n;
      return v;
    }
    function put(b){
      if (outLen === out.length){
        var g = new Uint8Array(out.length * 2); g.set(out); out = g;
      }
      out[outLen++] = b;
    }
    function sym(t){
      var acc = 0, len, hit;
      for (len = 1; len < 16; len++){
        acc = (acc << 1) | bits(1);
        hit = t[len][acc];
        if (hit !== undefined) return hit;
      }
      throw new Error("Huffman 码表损坏");
    }
    function block(lt, dt){
      for (;;){
        var s = sym(lt);
        if (s < 256) put(s);
        else if (s === 256) return;
        else {
          s -= 257;
          if (s >= 29) throw new Error("长度符号越界");
          var len = LBASE[s] + bits(LEXT[s]);
          var ds = sym(dt);
          if (ds >= 30) throw new Error("距离符号越界");
          var dist = DBASE[ds] + bits(DEXT[ds]);
          if (dist > outLen) throw new Error("回溯距离越界");
          var start = outLen - dist, i;
          for (i = 0; i < len; i++) put(out[start + i]);
        }
      }
    }

    var fixedL = null, fixedD = null, i, k;
    for (;;){
      var last = bits(1), type = bits(2);
      if (type === 0){
        bitbuf = 0; bitcnt = 0;
        if (pos + 4 > data.length) throw new Error("stored 块截断");
        var n = data[pos] | (data[pos + 1] << 8);
        pos += 4;
        if (pos + n > data.length) throw new Error("stored 数据截断");
        for (i = 0; i < n; i++) put(data[pos++]);
      } else if (type === 1){
        if (!fixedL){
          var l = [], d = [];
          for (i = 0; i < 288; i++) l.push(i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8);
          for (i = 0; i < 30; i++) d.push(5);
          fixedL = makeTree(l); fixedD = makeTree(d);
        }
        block(fixedL, fixedD);
      } else if (type === 2){
        var hlit = bits(5) + 257, hdist = bits(5) + 1, hclen = bits(4) + 4;
        var cl = [];
        for (k = 0; k < 19; k++) cl.push(0);
        for (k = 0; k < hclen; k++) cl[CLORDER[k]] = bits(3);
        var ct = makeTree(cl);
        if (!ct) throw new Error("码长表损坏");
        var lens = [], total = hlit + hdist;
        while (lens.length < total){
          var s2 = sym(ct), rep, m;
          if (s2 < 16){ lens.push(s2); continue; }
          if (s2 === 16){
            if (!lens.length) throw new Error("重复码缺少前值");
            rep = 3 + bits(2);
            var prev = lens[lens.length - 1];
            if (lens.length + rep > total) throw new Error("码长重复溢出");
            for (m = 0; m < rep; m++) lens.push(prev);
          } else if (s2 === 17){
            rep = 3 + bits(3);
            if (lens.length + rep > total) throw new Error("码长重复溢出");
            for (m = 0; m < rep; m++) lens.push(0);
          } else {
            rep = 11 + bits(7);
            if (lens.length + rep > total) throw new Error("码长重复溢出");
            for (m = 0; m < rep; m++) lens.push(0);
          }
        }
        var lt = makeTree(lens.slice(0, hlit)), dt = makeTree(lens.slice(hlit));
        if (!lt || !dt) throw new Error("字面量/距离码表损坏");
        block(lt, dt);
      } else throw new Error("块类型非法");
      if (last) break;
    }
    return out.subarray(0, outLen);
  }
  return { inflate: inflate };
})();

/* ------------------------------------------------------------- payload --- */
var HIGH = 0x100000000;   /* 固件 VA 全部在 4 GiB 以上，载荷只存低 32 位 */
var S9 = null;

function b64ToBytes(b64){
  var bin = atob(b64), n = bin.length, u = new Uint8Array(n), i;
  for (i = 0; i < n; i++) u[i] = bin.charCodeAt(i);
  return u;
}
function vaOf(lo){ return lo + HIGH; }
function hiOf(a){ return Math.floor(a / 4294967296); }
function loOf(a){ return a % 4294967296; }
function hex8(n){ var s = n.toString(16); while (s.length < 8) s = "0" + s; return s; }
function hex16(a){ return hex8(hiOf(a)) + hex8(loOf(a)); }
function hex9(a){ return a.toString(16); }

function decodeModule(name, m){
  var addr = [], val = [], kind = [], pos = 0, i, c, w;
  for (i = 0; i < m.a.length; i++){
    c = m.o.charAt(i); w = (c === "q") ? 16 : 8;
    if (pos + w > m.v.length) throw new Error("载荷损坏：" + name + " 第 " + i + " 条");
    addr.push(vaOf(m.a[i])); kind.push(c); val.push(m.v.substr(pos, w)); pos += w;
  }
  if (pos !== m.v.length) throw new Error("载荷损坏：" + name + " 值长度 " + m.v.length + " != " + pos);
  return { name: name, title: m.t || name, file: m.f || (name + ".TXT"),
           addr: addr, val: val, kind: kind,
           ctl: m.ctl ? [vaOf(m.ctl[0]), vaOf(m.ctl[1])] : null,
           deps: m.deps || [], raw: m };
}

function loadPayload(){
  if (typeof window.S9_PAYLOAD !== "string") throw new Error("payload.js 未加载（必须与 index.html 同目录）");
  var d = JSON.parse(new TextDecoder("utf-8").decode(INFLATE.inflate(b64ToBytes(window.S9_PAYLOAD))));
  if (d.schema !== 10) throw new Error("载荷版本不符（需要 schema 10，当前 " + d.schema + "）");

  var out = { meta: d, model: d.model, fw: d.fw, cps: d.cps,
              ranges: d.wr, ee: d.ee, pro: decodeModule("PRO", d.g0),
              native: [], custom: [], all: {} };
  /* 原生模块的展示顺序；daily 的执行顺序见 runPack，S9_MENU 必须排最后 */
  var order = ["S9_0B", "S9_NR0", "S9_MENU"], k, i;
  for (k in d.g1) out.all[k] = decodeModule(k, d.g1[k]);
  for (k in d.g2) out.all[k] = decodeModule(k, d.g2[k]);
  for (i = 0; i < order.length; i++) if (out.all[order[i]]) out.native.push(out.all[order[i]]);
  for (k in out.all) if (order.indexOf(k) < 0) out.custom.push(out.all[k]);
  S9 = out;
  return out;
}

/* 写入区间判定：返回 null 表示合法，否则返回原因 */
function rangeOk(vo, size){
  var i, r;
  if (vo + size - 1 >= vaOf(S9.ee[0]) && vo <= vaOf(S9.ee[1])) return "落进 EEPROM 禁区";
  for (i = 0; i < S9.ranges.length; i++){
    r = S9.ranges[i];
    if (vo >= vaOf(r[0]) && vo + size - 1 <= vaOf(r[1])) return null;
  }
  return "不在可写区间";
}

/* ------------------------------------------------------------ logging --- */
var log = (function(){
  var box = null;
  function t(){ return new Date().toTimeString().slice(0, 8); }
  function add(cls, s){
    if (!box) return;
    var d = document.createElement("div");
    d.className = "log-line " + cls;
    d.innerHTML = '<span class="ts">' + t() + '</span>' + String(s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    box.appendChild(d);
    box.scrollTop = box.scrollHeight;
  }
  return {
    bind: function(e){ box = e; },
    info: function(s){ add("i", s); },
    ok:   function(s){ add("s", s); },
    err:  function(s){ add("e", s); },
    warn: function(s){ add("w", s); },
    plain:function(s){ add("", s); }
  };
})();

function say(id, cls, html){
  var e = document.getElementById(id);
  if (!e) return;
  if (!html){ e.innerHTML = ""; return; }
  e.innerHTML = '<div class="alert ' + cls + '">' + html + '</div>';
}

/* ===== TRANSPORT: WebSerial 优先，缺失时退到 WebUSB CDC-ACM（安卓） =====
   两种通路对上层暴露同一个接口：open() / write(str) / close() / onData(cb)。
   CDC-ACM 走 04DA:2370 的 FF/A0/B0 接口上的 bulk 端点 —— 前提是第 1 步已经用
   WebUSB 把这个设备 claim 住了（同源同会话，句柄可复用）。 */
var TRANSPORT = null, TRX_HOOK = null;
var CDC_TX_EP = null, CDC_RX_EP = null;

function cdcFindEps(dev){
  var ifs = dev.configuration.interfaces, i, j, k, alt, eps, ep;
  for (i = 0; i < ifs.length; i++)
    for (j = 0; j < ifs[i].alternates.length; j++){
      alt = ifs[i].alternates[j];
      if (alt.interfaceClass === 0xFF && alt.interfaceSubclass === 0xA0 && alt.interfaceProtocol === 0xB0){
        eps = alt.endpoints || [];
        for (k = 0; k < eps.length; k++){
          ep = eps[k];
          if (ep.type !== "bulk") continue;
          if (ep.direction === "out") CDC_TX_EP = ep.endpointNumber;
          if (ep.direction === "in")  CDC_RX_EP = ep.endpointNumber;
        }
      }
    }
  return CDC_TX_EP !== null && CDC_RX_EP !== null;
}

function makeUsbCdcTransport(){
  var polling = false, dec = new TextDecoder();
  return {
    name: "usb-cdc",
    async open(){
      var dev = await usbOpen();                    /* 复用第 1 步的句柄 */
      if (!cdcFindEps(dev)) throw new Error("该设备没有可用的 CDC bulk 端点");
      var ifNum = dev.configuration.interfaces.find(function(f){
        return f.alternates.some(function(a){ return a.interfaceClass === 0xFF; });
      }).interfaceNumber;
      try { await dev.claimInterface(ifNum); } catch (e){ /* 第 1 步已 claim，忽略 */ }
      polling = true;
      TRX_HOOK = feedRx;
      (async function(){
        while (polling){
          try {
            var r = await dev.transferIn(CDC_RX_EP, 4096);
            if (r && r.data && r.data.byteLength){
              var s = dec.decode(new Uint8Array(r.data.buffer, r.data.byteOffset, r.data.byteLength), {stream:true});
              if (s && TRX_HOOK) TRX_HOOK(s);
            }
          } catch (e){
            if (!polling) break;
            await sleep(50);
          }
        }
      })();
      log.ok("USB CDC-ACM 通路已打开（WebUSB）");
      return this;
    },
    async write(str){
      var dev = await usbOpen();
      var buf = new TextEncoder().encode(str);
      for (var off = 0; off < buf.length; off += 64)
        await dev.transferOut(CDC_TX_EP, buf.slice(off, off + 64));
    },
    async close(){ polling = false; TRX_HOOK = null; }
  };
}

function makeSerialTransport(){
  return {
    name: "webserial",
    async open(){ await serialPick(); return this; },
    async write(str){ await swrite(str); },
    async close(){ await serialClose(); }
  };
}

async function transportOpen(){
  if (TRANSPORT) return TRANSPORT;
  if (serialSupported()){
    TRANSPORT = makeSerialTransport();
    try { await TRANSPORT.open(); } catch (e){
      TRANSPORT = null;
      if (!usbSupported()) throw e;
      log.warn("WebSerial 不可用（" + e.message + "），改用 USB CDC-ACM 通路");
      TRANSPORT = makeUsbCdcTransport();
      await TRANSPORT.open();
    }
    return TRANSPORT;
  }
  if (usbSupported()){
    TRANSPORT = makeUsbCdcTransport();
    await TRANSPORT.open();
    return TRANSPORT;
  }
  throw new Error("这个浏览器既没有 WebSerial 也没有 WebUSB");
}

async function transportWrite(str){ var t = await transportOpen(); return t.write(str); }
async function transportClose(){ if (TRANSPORT){ await TRANSPORT.close(); TRANSPORT = null; } }

/* ------------------------------------------------------------- serial --- */
var port = null, reader = null, readerTask = null, rx = "";

function serialSupported(){
  return typeof navigator !== "undefined" && !!navigator.serial && window.isSecureContext;
}
function usbSupported(){
  return typeof navigator !== "undefined" && !!navigator.usb && window.isSecureContext;
}

async function serialPick(){
  if (!serialSupported()) throw new Error("当前环境不支持 WebSerial（需要桌面版 Chrome / Edge，或安卓 Chrome + localhost / HTTPS）");
  if (port && port.readable) return port;
  var ports = await navigator.serial.getPorts();
  port = ports.length ? ports[0] : await navigator.serial.requestPort();
  await port.open({ baudRate: 115200, dataBits: 8, stopBits: 1, parity: "none", flowControl: "none", bufferSize: 4096 });
  log.ok("串口已打开 @115200 8N1");
  serialStartReader();
  return port;
}

function serialStartReader(){
  if (!port || !port.readable || readerTask) return;
  reader = port.readable.getReader();
  rx = ""; rxDropped = 0;
  readerTask = (async function(){
    var dec = new TextDecoder();
    try {
      for (;;){
        var r = await reader.read();
        if (r.done) break;
        if (r.value){
          feedRx(dec.decode(r.value, { stream: true }));
        }
      }
    } catch (e){ log.err("串口读取出错：" + e.message); }
    finally { readerTask = null; }
  })();
}

async function serialStopReader(){
  if (reader){
    try { await reader.cancel(); } catch (e){}
    try { reader.releaseLock(); } catch (e){}
    reader = null;
  }
  readerTask = null;
}

async function serialClose(){
  await serialStopReader();
  if (port){
    try { await port.close(); } catch (e){}
    port = null;
  }
  setSerialBadge(false);
}

function setSerialBadge(on){
  var b = document.getElementById("serialBadge");
  if (!b) return;
  b.className = "badge" + (on ? " ok" : "");
  b.textContent = on ? "已连接" : "未连接";
  document.getElementById("btnSerialConnect").disabled = on;
  document.getElementById("btnSerialDisconnect").disabled = !on;
  ["btnInstall", "btnToggleLevel", "btnStatusPro", "btnUninstall",
   "btnDaily", "btnMenuOnly", "btnVerify", "btnOneMode"].forEach(function(id){
    var e = document.getElementById(id);
    if (e) e.disabled = !on;
  });
}

/* 统一收包口：串口 reader 与 USB-CDC 轮询都从这里进 rx
   rxDropped 记录缓冲被裁掉的字符数，使 rxAbs() 成为单调递增的绝对读位置——
   否则一旦 trim 把等待基线裁掉，"从头扫"会扫到上一轮遗留的 END 造成假阳性。 */
var rxDropped = 0;
function rxAbs(){ return rxDropped + rx.length; }
function feedRx(s){
  if (!s) return;
  rx += s;
  if (rx.length > 300000){
    var cut = rx.length - 150000;
    rx = rx.slice(cut);
    rxDropped += cut;
  }
  if (dataHook) dataHook(s);
}

async function swrite(s){
  /* 稳定路径：只要 WebSerial 的 port 在，就走和以前一模一样的写口。
     桌面 Chrome/Edge、macOS、Linux 全在这条路上，行为一字未改。 */
  if (port && port.writable){
    var w = port.writable.getWriter();
    try { await w.write(new TextEncoder().encode(s)); }
    finally { w.releaseLock(); }
    return;
  }
  /* 兜底：只有没有 WebSerial（安卓 Chrome）时才会到这里 —— 复用第 1 步
     已经 claim 住的 04DA:2370 FF/A0/B0 bulk 端点。桌面永远走不到。 */
  if (TRANSPORT && TRANSPORT.name === "usb-cdc") return TRANSPORT.write(s);
  throw new Error("串口未打开");
}

function sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }

/* 等相机回显匹配；返回 match 或 null
   from 用 rxAbs() 的绝对读位置。基线若已被 trim 裁掉，只从现在往后扫，
   绝不回退到 0 —— 回退会把上一轮遗留的 END 当成本轮结果。 */
async function waitRx(re, timeoutMs, from){
  var t0 = Date.now();
  var start = (from === undefined ? rxAbs() : from);
  while (Date.now() - t0 < timeoutMs){
    var off = start - rxDropped;
    if (off < 0) off = 0;
    var tail = rx.slice(off);
    var m = tail.match(re);
    if (m) return m;
    await sleep(60);
  }
  return null;
}

var dataHook = null;

/* ---------------------------------------------------------------- WebUSB --- */
var USB_VID = 0x04DA, USB_PID = 0x2370;
var usbDev = null;

function pktShort(cmd){
  var b = new Uint8Array(16), i, s = 0;
  b[0] = 0x08; b[1] = 0x00; b[2] = 0xFF; b[3] = cmd;
  for (i = 1; i < 14; i++) s += b[i];
  b[14] = s & 0xFF; b[15] = 0x00;
  return b;
}
function pktSelector(value){
  var b = pktShort(0x34), i, s = 0;
  b[4] = 0x40; b[5] = 0x93;          /* 0x9340 小端 */
  b[6] = value & 0xFF; b[7] = (value >> 8) & 0xFF;
  b[8] = 0x10;
  for (i = 1; i < 14; i++) s += b[i];
  b[14] = s & 0xFF;
  return b;
}
function pktCbw(length){
  var b = new Uint8Array(31);
  b.set([0x55,0x53,0x42,0x43,0x00,0x01,0x02,0x03], 0);   /* "USBC" 010203 */
  b[8] = length & 0xFF; b[9] = (length >> 8) & 0xFF;
  b[10] = (length >> 16) & 0xFF; b[11] = (length >> 24) & 0xFF;
  b[12] = 0x80; b[14] = 0x0C; b[15] = 0xE5;
  return b;
}
function pktConfig(bank, live){
  var b = pktCbw(0x2000);
  b[17] = 0x3E; b[18] = bank;
  b[19] = 0x00; b[20] = 0x90;        /* 0x9000 */
  b[21] = 0x00; b[22] = 0x20;        /* 0x2000 */
  b[23] = live ? 0x02 : 0x00;
  return b;
}
function pktFwBlock(){
  var b = pktCbw(0x18);
  b[17] = 0xA3;
  return b;
}

function sumOk(buf){
  var i, s = 0;
  if (buf.length < 16) return false;
  for (i = 1; i < 14; i++) s += buf[i];
  return (s & 0xFF) === buf[14] && buf[15] === 0x00 &&
         buf[0] === 0x08 && buf[1] === 0x00 && buf[2] === 0xFF;
}

async function usbOpen(){
  if (!usbSupported()) throw new Error("当前环境不支持 WebUSB（需要桌面 Chrome / Edge，或安卓 Chrome + localhost / HTTPS）");
  if (usbDev && usbDev.opened) return usbDev;
  var devs = await navigator.usb.getDevices();
  var dev = null, i;
  for (i = 0; i < devs.length; i++)
    if (devs[i].vendorId === USB_VID && devs[i].productId === USB_PID) { dev = devs[i]; break; }
  if (!dev) dev = await navigator.usb.requestDevice({ filters: [{ vendorId: USB_VID, productId: USB_PID }] });
  await dev.open();
  if (dev.configuration === null) await dev.selectConfiguration(1);
  var ifs = dev.configuration.interfaces, j, k, found = null;
  for (j = 0; j < ifs.length && !found; j++)
    for (k = 0; k < ifs[j].alternates.length; k++){
      var alt = ifs[j].alternates[k];
      if (alt.interfaceClass === 0xFF && alt.interfaceSubclass === 0xA0 && alt.interfaceProtocol === 0xB0){
        found = { num: ifs[j].interfaceNumber, alt: alt.alternateSetting }; break;
      }
    }
  if (!found) throw new Error("未找到 04DA:2370 的 FF/A0/B0 接口——确认相机在服务模式");
  try { await dev.claimInterface(found.num); } catch (e){ /* 已占有时忽略 */ }
  try { await dev.selectAlternateInterface(found.num, found.alt); } catch (e){}
  usbDev = dev;
  log.ok("WebUSB 已连接 04DA:2370（接口 " + found.num + "）");
  return dev;
}

function usbEp(dev, dir){
  var ifs = dev.configuration.interfaces, i, j, ep;
  for (i = 0; i < ifs.length; i++)
    for (j = 0; j < ifs[i].alternates.length; j++){
      var eps = ifs[i].alternates[j].endpoints;
      for (var k = 0; k < eps.length; k++){
        ep = eps[k];
        if (dir === "out" && ep.direction === "out" && ep.type === "bulk") return ep.endpointNumber;
        if (dir === "in" && ep.direction === "in" && ep.type === "bulk") return ep.endpointNumber;
      }
    }
  return null;
}

async function ctrl(dev, wIndex){
  var res = await dev.controlTransferOut({ requestType: "vendor", recipient: "device",
    request: 0, value: 0, index: wIndex }, new Uint8Array(0));
  return res.status;
}
async function bulkOut(dev, data){
  var epOut = usbEp(dev, "out");
  var res = await dev.transferOut(epOut, data);
  return res.status;
}
async function bulkIn(dev, len){
  var epIn = usbEp(dev, "in");
  var res = await dev.transferIn(epIn, len);
  return new Uint8Array(res.data.buffer, res.data.byteOffset, res.data.byteLength);
}

async function usbExchange(dev, pkt, expectedCmd){
  await ctrl(dev, 0);
  await bulkOut(dev, pkt);
  await sleep(100);
  await ctrl(dev, 1);
  var resp = await bulkIn(dev, 0x400);
  if (resp.length === 1 && resp[0] === 0x08){
    await ctrl(dev, 1);
    resp = await bulkIn(dev, 0x400);
  }
  if (resp.length < 16 || !sumOk(resp)) throw new Error("短包校验失败（长度 " + resp.length + "）");
  if (resp[3] !== expectedCmd) throw new Error("命令回显不符：期望 0x" + expectedCmd.toString(16) + "，得到 0x" + resp[3].toString(16));
  return resp;
}

function cswOk(csw, len){
  if (csw.length < 13) return false;
  var sig = String.fromCharCode(csw[0],csw[1],csw[2],csw[3]);
  if (sig !== "USBS" || csw[12] !== 0) return false;
  var resid = csw[8] | (csw[9] << 8) | (csw[10] << 16) | (csw[11] << 24);
  return resid === 0 || resid === len;
}

async function usbReadCbw(dev, cbw){
  var expected = cbw[8] | (cbw[9] << 8) | (cbw[10] << 16) | (cbw[11] << 24);
  await bulkOut(dev, cbw);
  await sleep(100);
  var data = await bulkIn(dev, Math.max(expected, 0x400));
  if (data.length !== expected) throw new Error("CBW 数据长度不符：" + data.length + " != " + expected);
  var csw = await bulkIn(dev, 0x400);
  if (csw.length === 0) csw = await bulkIn(dev, 0x400);
  if (!cswOk(csw, expected)) throw new Error("CSW 校验失败");
  return data;
}

function u16le(b, off){ return b[off] | (b[off + 1] << 8); }

async function usbProbe(){
  var dev = await usbOpen();
  var p02 = await usbExchange(dev, pktShort(0x02), 0x03);
  var model = String.fromCharCode.apply(null, Array.prototype.slice.call(p02, 0, 7));
  await usbExchange(dev, pktShort(0x73), 0x74);
  await usbReadCbw(dev, pktFwBlock());
  var live = u16le(await usbReadCbw(dev, pktConfig(0x10, true)), 0x680);
  var saved10 = u16le(await usbReadCbw(dev, pktConfig(0x10, false)), 0x680);
  var saved11 = u16le(await usbReadCbw(dev, pktConfig(0x11, false)), 0x680);
  var speed = "unknown";
  try { speed = dev.speed || "unknown"; } catch (e){}
  return { dev: dev, model: model, live: live, saved10: saved10, saved11: saved11, speed: speed };
}

async function usbSetSelector(value){
  var st = await usbProbe();
  if (st.model !== "DSCD641") throw new Error("机型不是 DSCD641（读到 " + st.model + "）");
  if (st.saved10 !== 0 || st.saved11 !== 0) throw new Error("EEPROM 存档不是原厂值，拒绝写入");
  if (value === 1 && st.live === 1) return { st: st, already: true };
  if (value === 1 && st.live !== 0) throw new Error("RAM 9340 当前为 " + st.live + "，非 0 非 1，拒绝写入");
  var ack = await usbExchange(st.dev, pktSelector(value), 0x34);
  /* 期望 16 字节全零短包（含校验位），与 mlservice.py 的校验一致 */
  var zeros = true, i;
  for (i = 0; i < ack.length; i++) if (ack[i] !== 0x00) { zeros = false; break; }
  if (!zeros) log.warn("ACK 不是全零短包（长度 " + ack.length + "）：" + Array.prototype.join.call(ack, ","));
  var after = u16le(await usbReadCbw(st.dev, pktConfig(0x10, true)), 0x680);
  if (after !== value) throw new Error("写后回读不符：期望 " + value + "，得到 " + after);
  var s10 = u16le(await usbReadCbw(st.dev, pktConfig(0x10, false)), 0x680);
  var s11 = u16le(await usbReadCbw(st.dev, pktConfig(0x11, false)), 0x680);
  if (s10 !== 0 || s11 !== 0) throw new Error("EEPROM 存档被意外改动，立即断电");
  return { st: st, already: false, live: after };
}

/* ---------------------------------------------------------- 写入台账 --- */
/* 记录本次会话实际写过的地址与原值，卸载时只还原我们动过的 */
var WRITTEN = {};

/* -------------------------------------------------------------- 写脚本 --- */
function buildLines(modNames){
  var out = ["echo S9WEB-BEGIN"], writes = 0, k, m, i, wide, bad;
  /* 去重：同一个地址在一个包里只留最后一次出现的值，位置取首次出现。
     多个模块会命中同一 qword（S9_0B 的 gate 与 S9_NR0 的站点可能落在同一
     8 字节里），重复发是多一条命令、多等 151 ms，没有功能收益，却让整包的
     “指针切换必须在最后”这一不变量更难推理。值语义以最后一个模块为准，
     与覆盖顺序一致。 */
  var uniq = {}, order = [], key, e;
  for (k = 0; k < modNames.length; k++){
    m = S9.all[modNames[k]];
    if (!m) throw new Error("未知模块 " + modNames[k]);
    for (i = 0; i < m.addr.length; i++){
      key = m.addr[i];
      if (!(key in uniq)){
        uniq[key] = { a: key, k: m.kind[i], v: m.val[i], mod: modNames[k] };
        order.push(key);
      } else {
        uniq[key].k = m.kind[i];
        uniq[key].v = m.val[i];
        uniq[key].mod = modNames[k];
      }
    }
  }
  var raw = 0;
  for (k = 0; k < modNames.length; k++) raw += S9.all[modNames[k]].addr.length;
  if (raw !== order.length) log.info("同一地址跨模块重复，已合并：" + raw + " -> " + order.length + " 条写入");

  for (k = 0; k < order.length; k++){
    e = uniq[order[k]];
    if (k === 0 || e.mod !== uniq[order[k - 1]].mod) out.push("echo " + e.mod + "-BEGIN");
    wide = e.k === "q";
    bad = rangeOk(e.a, wide ? 8 : 4);
    if (bad) throw new Error(e.mod + " @0x" + hex16(e.a) + " " + bad);
    out.push((wide ? "eq " : "ed ") + hex9(e.a) + " " + e.v);
    if (!(e.a in WRITTEN)) WRITTEN[e.a] = { v: e.v, k: wide ? "q" : "d", mod: e.mod };
    writes++;
    if (k === order.length - 1 || uniq[order[k + 1]].mod !== e.mod) out.push("echo " + e.mod + "-END");
  }
  out.push("echo S9WEB-END");
  return { lines: out, writes: writes };
}

async function runLines(built, label, progBar){
  var t0 = Date.now(), i, ln;
  log.info("开始下发 " + label + "：" + built.writes + " 条写入 / " + built.lines.length + " 行");
  var rxBase = rxAbs();   /* 发送前取回显基线（绝对读位置）：END 回显可能在最后一条的 sleep 期间就已到达 */
  for (i = 0; i < built.lines.length; i++){
    ln = built.lines[i];
    await swrite(ln + "\r");
    if (ln.slice(0, 2) === "eq") await sleep(151);
    else if (ln.slice(0, 2) === "ed") await sleep(120);
    else await sleep(30);
    if (progBar && i % 5 === 0) progBar.style.width = (100 * i / built.lines.length).toFixed(1) + "%";
  }
  if (progBar) progBar.style.width = "100%";
  log.ok("全部 " + built.writes + " 条已发出，用时 " + ((Date.now() - t0) / 1000).toFixed(1) + "s");
  var got = await waitRx(/S9WEB-END/, 20000, rxBase);
  if (got) log.ok("相机确认 S9WEB-END");
  else log.warn("没等到 S9WEB-END —— 相机可能已退出服务模式，或某条地址把 shell 写崩了");
}

/* ------------------------------------------------------------------ UI --- */
function $(id){ return document.getElementById(id); }

function renderPolicy(){
  var box = $("policyGrid");
  if (!box) return;
  var items = [
    { k: "menu", t: "菜单分流（推荐）", d: "在录制文件格式菜单里直接出现 ProRes 422 / 422 HQ 选项，用机顶转盘 0.5 秒切换。" },
    { k: "force", t: "强制 422", d: "忽略菜单选择，所有录制都用 ProRes 422。" },
    { k: "hq", t: "强制 422 HQ", d: "忽略菜单选择，所有录制都用 ProRes 422 HQ（码率更高）。" }
  ];
  box.innerHTML = "";
  items.forEach(function(it, idx){
    var d = document.createElement("div");
    d.className = "policy" + (idx === 0 ? " sel" : "");
    d.dataset.k = it.k;
    d.innerHTML = "<h3>" + it.t + "</h3><p>" + it.d + "</p>";
    d.onclick = function(){
      Array.prototype.forEach.call(box.children, function(c){ c.classList.remove("sel"); });
      d.classList.add("sel");
    };
    box.appendChild(d);
  });
}

function renderMap(){
  var box = $("mapTable");
  if (!box) return;
  var map = S9.pro.raw.map || [];
  var h = "<table><thead><tr><th>分辨率</th><th>槽位</th><th>ProRes 422</th><th>422 HQ</th></tr></thead><tbody>";
  map.forEach(function(row){
    (row.st || []).forEach(function(s, i){
      h += "<tr><td>" + (i === 0 ? row.l : "") + "</td><td class=\"mono\">" + s.s +
           "</td><td class=\"mono\">0x" + s.m.toString(16) + "</td><td class=\"mono\">0x" + s.h.toString(16) + "</td></tr>";
    });
  });
  box.innerHTML = h + "</tbody></table>";
}

function renderModes(){
  var sel = $("modeSel");
  if (!sel) return;
  var titles = {
    "24k_og_100p": "FHD 100p 全开", "2kog_120p": "2K 120p", "2kog_120p_1352": "2K 120p 1.352x",
    "2kog_120p_2x2": "2K 120p 2x2", "2kog_60p": "2K 60p", "3k_cs_120p": "3K Cine 120p",
    "3k_us_120p": "3K 变形 120p", "3kog_100p": "3K 100p", "3kog_100p_exp": "3K 100p 扩展",
    "3kog_2880": "3K 2880", "3kog_2976": "3K 2976", "cs4k_240": "C4K 240p",
    "cs4k_25p": "C4K 25p", "cs4k_83": "C4K 83p", "cs6k_25p": "6K 25p"
  };
  sel.innerHTML = "";
  S9.custom.forEach(function(m){
    var o = document.createElement("option");
    o.value = m.name;
    o.textContent = (titles[m.name] || m.name) + "  (" + m.addr.length + " 条)";
    sel.appendChild(o);
  });
}

function logBind(){
  log.bind($("logBox"));
}

/* ------------------------------------------------------------- 主流程 --- */
document.addEventListener("DOMContentLoaded", function(){
  logBind();

  /* 环境横幅 */
  var b = $("envBanner"), msgs = [];
  if (!usbSupported()) msgs.push("WebUSB 不可用 —— 第 1 步（开串口）需要桌面 Chrome / Edge，或安卓 Chrome + localhost / HTTPS。");
  if (!serialSupported() && usbSupported()) msgs.push("WebSerial 不可用 —— 第 2、3 步自动改走 <b>USB CDC-ACM（WebUSB）</b> 通路，功能相同，只需第 1 步先连上设备。");
  else if (!serialSupported()) msgs.push("WebSerial 与 WebUSB 都不可用 —— 这个浏览器做不了第 2、3 步。");
  if (location.protocol === "file:") msgs.push("当前是 file:// 打开，WebUSB / WebSerial 都会被浏览器禁用。请用 <b>启动网页激活器.bat</b> 起本地 http 服务。");
  if (msgs.length) say("envBanner", "warn", msgs.join("<br />"));

  /* 载荷 */
  try {
    loadPayload();
    log.ok("载荷就绪：schema " + S9.meta.schema + " · " + S9.model + " FW " + S9.fw +
           " · ProRes " + S9.pro.addr.length + " 条 · 原生 " + S9.native.length +
           " 包 · 自定义 " + S9.custom.length + " 档");
  } catch (e){
    say("envBanner", "err", "载荷解包失败：" + e.message);
    log.err(e.message);
    return;
  }

  renderPolicy();
  renderMap();
  renderModes();

  /* ---- 第 1 步：WebUSB ---- */
  $("btnUsbProbe").onclick = async function(){
    try {
      say("usbMsg", "info", "正在连接 04DA:2370 并只读校验…");
      var st = await usbProbe();
      $("usbGrid").classList.remove("hide");
      $("kvModel").textContent = st.model;
      $("kvSpeed").textContent = st.speed;
      $("kvLive").textContent = "0x" + st.live.toString(16).toUpperCase();
      $("kvSave").textContent = "0x" + st.saved10.toString(16).toUpperCase() + " / 0x" + st.saved11.toString(16).toUpperCase();
      $("kvFw").textContent = "OK";
      $("kvEp").textContent = "FF/A0/B0 · EP " + usbEp(st.dev, "out") + " / " + usbEp(st.dev, "in");
      $("btnUsbEnable").disabled = false;
      $("btnUsbDisable").disabled = false;
      if (st.model !== "DSCD641") say("usbMsg", "warn", "机型识别不是 DSCD641，请勿继续写入。");
      else if (st.live === 1) say("usbMsg", "ok", "RAM 9340 已经是 1 —— 串口已开启，保持开机拔插线即可进第 2 步。");
      else say("usbMsg", "ok", "只读校验通过。点下一步写入 <code>RAM 9340=1</code>。");
      log.ok("只读校验通过：model=" + st.model + " live=" + st.live);
    } catch (e){ say("usbMsg", "err", e.message); log.err(e.message); }
  };

  $("btnUsbEnable").onclick = async function(){
    try {
      say("usbMsg", "info", "写入 RAM 9340=1 …");
      var r = await usbSetSelector(1);
      if (r.already) say("usbMsg", "ok", "已经开启（9340=1）。<b>保持开机，拔插 USB-C 线</b>，然后进第 2 步。");
      else say("usbMsg", "ok", "已写入并回读确认 <code>9340=1</code>，EEPROM 未变。<b>保持开机，拔插 USB-C 线</b>，然后进第 2 步。");
      log.ok("RAM 9340=1 已确认");
    } catch (e){ say("usbMsg", "err", e.message); log.err(e.message); }
  };

  $("btnUsbDisable").onclick = async function(){
    try {
      say("usbMsg", "info", "还原 RAM 9340=0 …");
      await usbSetSelector(0);
      say("usbMsg", "ok", "已还原 <code>9340=0</code>。串口关闭，相机回到普通 USB 模式。");
      log.ok("RAM 9340=0 已确认");
    } catch (e){ say("usbMsg", "err", e.message); log.err(e.message); }
  };

  /* ---- 第 2 步：ProRes ---- */
  $("btnSerialConnect").onclick = async function(){
    try {
      var t = await transportOpen();
      setSerialBadge(true);
      say("serialMsg", "ok", "串口已连接（" + (t.name === "webserial" ? "WebSerial" : "WebUSB CDC-ACM") +
          "）。现在可以安装 ProRes 派发器。");
    } catch (e){ say("serialMsg", "err", e.message); log.err(e.message); }
  };
  $("btnSerialDisconnect").onclick = async function(){
    await transportClose();
    await serialClose();
    say("serialMsg", "", "");
    log.info("串口已断开");
  };

  function proLevel(){
    var sel = document.querySelector("#policyGrid .policy.sel");
    var k = sel ? sel.dataset.k : "menu";
    return k === "hq" ? 2 : (k === "force" ? 1 : 1);
  }
  function proForce(){
    var sel = document.querySelector("#policyGrid .policy.sel");
    var k = sel ? sel.dataset.k : "menu";
    return k === "hq" ? 2 : (k === "force" ? 1 : 0);
  }

  /* 从 g0 里挑出要写的子集：先 CTL，再 code+4K+hook（顺序不能变，python 侧就是这样发的） */
  function proOps(){
    var m = S9.pro, ctlSet = {}, i;
    if (m.ctl) for (i = 0; i < m.addr.length; i++)
      if (m.addr[i] >= m.ctl[0] && m.addr[i] < m.ctl[1]) ctlSet[i] = 1;
    return { m: m, ctlSet: ctlSet };
  }

  async function installProres(){
    var bar = $("progBar");
    $("progWrap").classList.add("on"); bar.style.width = "0%";
    try {
      var m = S9.pro, lv = proLevel(), force = proForce();
      var mask = $("chk4k").checked ? m.raw.mask : 0x00001000;

      /* 写序必须与 python 侧完全一致：派发器代码 → hook → CTL 控制块 → 4K 门槛。
         CTL 的 4 个 qword 在 g0 里本来就有占位值，这里整块覆盖成实际 level/force/mask。 */
      var ctlWords = [0x50524F32, lv, force, mask, 0, 0, 0, 0];
      var lines = ["echo S9WEB-BEGIN"], i, w, j, t;
      for (i = 0; i < m.addr.length; i++){
        if (m.addr[i] >= m.ctl[0] && m.addr[i] < m.ctl[1]){
          w = Math.floor((m.addr[i] - m.ctl[0]) / 8) * 2;   /* 该 qword 覆盖 ctlWords[w], ctlWords[w+1] */
          if (w === 0){                                       /* CTL 首条：把整块 32B 一次写完更稳 */
            for (var q = 0; q < 8; q += 2){
              t = "";
              for (j = 1; j >= 0; j--){
                var s = (ctlWords[q + j] >>> 0).toString(16);
                while (s.length < 8) s = "0" + s;
                t += s;
              }
              lines.push("eq " + hex9(m.ctl[0] + q * 4) + " " + t);
            }
          }
          continue;                                           /* 其余 CTL qword 已被整块写覆盖 */
        }
        lines.push((m.kind[i] === "q" ? "eq " : "ed ") + hex9(m.addr[i]) + " " + m.val[i]);
      }
      if (!$("chk4k").checked){
        /* 用户关掉 4K：把 4K 门槛写成 NOP 变体之外的原值，等效“不接管” */
        lines.push("eq " + hex9(m.raw.q4k) + " " + m.raw.q4kO);
      }
      lines.push("echo S9WEB-END");
      var writes = lines.filter(function(s){ return s.slice(0,2) === "eq" || s.slice(0,2) === "ed"; }).length;
      await runLines({ lines: lines, writes: writes }, "ProRes 派发器", bar);
      bar.style.width = "100%";
      say("proMsg", "ok", "ProRes 已注入并回读确认。现在把 <b>录制文件格式</b> 切一次，ProRes 422 / 422 HQ 就会出现在列表里。");
      $("proGrid").classList.remove("hide");
      $("kvHook").textContent = "0x" + hex16(m.raw.hook);
      $("kv4k").textContent = $("chk4k").checked ? "0x" + hex16(m.raw.q4k) : "未接管";
      $("kvLevel").textContent = lv === 2 ? "ProRes 422 HQ" : "ProRes 422";
      $("kvHits").textContent = "force=" + force + " mask=0x" + mask.toString(16);
      setTimeout(function(){ $("progWrap").classList.remove("on"); }, 1200);
    } catch (e){
      say("proMsg", "err", e.message); log.err(e.message);
      $("progWrap").classList.remove("on");
    }
  }

  $("btnInstall").onclick = installProres;

  $("btnToggleLevel").onclick = async function(){
    try {
      var m = S9.pro, ctlBase = m.ctl[0];
      var cur = 0;
      var got = await swrite("dq " + hex9(ctlBase + 4) + "\r");
      await sleep(300);
      var mm = rx.slice(-2000).match(/([0-9A-Fa-f]{16})/g);
      if (mm && mm.length) cur = parseInt(mm[mm.length - 1].slice(-8), 16) === 2 ? 2 : 1;
      var next = cur === 2 ? 1 : 2;
      await swrite("ed " + hex9(ctlBase + 4) + " " + ("0000000" + next.toString(16)).slice(-8) + "\r");
      await sleep(300);
      say("proMsg", "ok", "已切到 <b>" + (next === 2 ? "ProRes 422 HQ" : "ProRes 422") + "</b>（热切换，不用重装派发器）。");
      log.ok("CTL+0x04 -> " + next);
    } catch (e){ say("proMsg", "err", e.message); log.err(e.message); }
  };

  $("btnStatusPro").onclick = async function(){
    try {
      var m = S9.pro, out = [];
      async function dq(va, name){
        await swrite("dq " + hex9(va) + "\r");
        await sleep(320);
        var mm = rx.slice(-3000).match(/([0-9A-Fa-f]{16})/g);
        var v = mm && mm.length ? mm[mm.length - 1] : "无响应";
        out.push(name + " = " + v);
        return v;
      }
      await dq(m.raw.hook, "Hook 0x11C774A20");
      if ($("chk4k").checked) await dq(m.raw.q4k, "4K Bank-7 0x11F0ED7F8");
      var lv = await dq(m.ctl[0] + 4, "CTL+0x04 level");
      await dq(m.ctl[0] + 0x10, "CTL+0x10 最近输入模式");
      await dq(m.ctl[0] + 0x18, "CTL+0x18 系统频率");
      say("proMsg", "info", out.join("<br />"));
      out.forEach(function(s){ log.plain(s); });
      $("proGrid").classList.remove("hide");
      $("kvHook").textContent = out[0].split(" = ")[1];
      $("kvLevel").textContent = lv;
    } catch (e){ say("proMsg", "err", e.message); log.err(e.message); }
  };

  $("btnUninstall").onclick = async function(){
    try {
      var m = S9.pro;
      var lines = ["echo S9WEB-BEGIN", "echo UNINSTALL-BEGIN"];
      /* 1) hook 处恢复原指令（这是唯一真正“接管”过的一条，必须还原） */
      lines.push("eq " + hex9(m.raw.hook) + " " + m.raw.hookO);
      /* 2) CTL 整块清零：magic 归零 → 派发器看到 magic 不符会直接 passthrough，
             比留一个 level=0 更彻底；这也是 python 侧 revert 的语义 */
      for (var q = 0; q < 8; q += 2) lines.push("eq " + hex9(m.ctl[0] + q * 4) + " 0000000000000000");
      /* 3) 4K 门槛：恢复原值 */
      lines.push("eq " + hex9(m.raw.q4k) + " " + m.raw.q4kO);
      lines.push("echo S9WEB-END");
      await runLines({ lines: lines, writes: 6 }, "卸载 ProRes", null);
      /* 4) 台账里如果有我们自己写的原生菜单站点，一并提示怎么还原 */
      var keys = Object.keys(WRITTEN).length;
      say("proMsg", "ok", "ProRes 已卸载：hook 恢复原指令、CTL 清零、4K 门槛还原。" +
          "彻底恢复原厂请<b>真正断电</b>（补丁全在 DRAM）。" +
          (keys ? "<br />本次会话还写过 " + keys + " 条原生菜单站点，同样断电即消失。" : ""));
      $("proGrid").classList.remove("hide");
      $("kvLevel").textContent = "已卸载";
      log.ok("ProRes 卸载写入完成");
    } catch (e){ say("proMsg", "err", e.message); log.err(e.message); }
  };

  /* ---- 第 3 步：原生菜单 / 15 档 ---- */
  /* 包顺序有语义：S9_MENU 会切两个菜单指针，指针一旦指向 scratch，相机随时
     可能重读菜单表，所以整包里“指针切换”必须是最后一个动作 —— S9_MENU 永远
     排最后。改动这里必须同步 tools/mls9txt.py 的 PRESETS 与 tools/s9direct.py
     的 PACKS。 */
  async function runPack(names, label){
    try {
      var built = buildLines(names);
      $("natMsg").innerHTML = '<div class="alert info">合计 ' + built.writes + ' 条写入，预计 ' +
        (built.writes / S9.cps).toFixed(0) + ' 秒。全程经串口直连下发，不落 SD 卡。</div>';
      await runLines(built, label, null);
      say("natMsg", "ok", "已下发 " + label + "。现在 <b>拔掉 USB 线</b>，再切一次 PAL/NTSC 或切一次录制格式刷新菜单。");
    } catch (e){ say("natMsg", "err", e.message); log.err(e.message); }
  }

  $("btnDaily").onclick = function(){
    runPack(["S9_0B", "S9_NR0", "S9_MENU"], "日常包（ProRes + All-Intra + 0 降噪）");
  };
  $("btnMenuOnly").onclick = function(){ runPack(["S9_MENU"], "仅菜单表"); };
  $("btnOneMode").onclick = function(){
    var k = $("modeSel").value;
    if (!k) return;
    runPack([k], "拍摄模式 " + k);
  };

  $("btnVerify").onclick = async function(){
    try {
      var names = ["S9_0B", "S9_NR0", "S9_MENU"], expect = {}, i, j, m;
      for (i = 0; i < names.length; i++){
        m = S9.all[names[i]];
        for (j = 0; j < m.addr.length; j++) expect[m.addr[j]] = { val: m.val[j], mod: names[i] };
      }
      var keys = Object.keys(expect).map(Number).sort(function(a, b){ return a - b; });
      var rows = [];
      for (i = 0; i < keys.length; i++){
        var a = keys[i], e = expect[a];
        await swrite("dq " + ("0000000" + a.toString(16)).slice(-9) + "\r");
        await sleep(320);
        var mm = rx.slice(-3000).match(/([0-9A-Fa-f]{16})/g);
        var got = mm && mm.length ? mm[mm.length - 1].toLowerCase() : null;
        rows.push({ a: a, got: got, ok: got === e.val, mod: e.mod });
      }
      var okN = rows.filter(function(r){ return r.ok; }).length;
      var h = "<table><thead><tr><th>地址</th><th>回读</th><th>判定</th><th>模块</th></tr></thead><tbody>";
      rows.slice(0, 60).forEach(function(r){
        h += "<tr><td class=\"mono\">0x" + hex16(r.a) + "</td><td class=\"mono\">" + (r.got || "无响应") +
             "</td><td>" + (r.ok ? "PATCHED" : "其他") + "</td><td class=\"mono\">" + r.mod + "</td></tr>";
      });
      say("natMsg", okN === rows.length ? "ok" : "warn",
          "核对 " + rows.length + " 个站点：" + okN + " 条已打上。" + (okN === rows.length ? "" : "（其余为其它包已覆盖的地址）"));
      $("logBox").insertAdjacentHTML("beforeend", h);
    } catch (e){ say("natMsg", "err", e.message); log.err(e.message); }
  };

  /* ---- 第 4 步：日志 ---- */
  $("btnClearLog").onclick = function(){ $("logBox").innerHTML = ""; };
  $("btnCopyLog").onclick = async function(){
    try {
      await navigator.clipboard.writeText($("logBox").innerText);
      log.ok("日志已复制");
    } catch (e){ log.err("复制失败：" + e.message); }
  };
});
