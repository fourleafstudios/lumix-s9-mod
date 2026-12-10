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

/* 找一对 bulk 端点当 CDC 数据通路。
   第一轮只认 FF/A0/B0（服务模式下厂商接口自带的 bulk 对）；
   找不到就退化成「任意带一进一出 bulk 的 alternate」——真·CDC 串口模式
   04DA:FFFE 走的是 CDC-DATA 接口（class 0x0A），原实现只认 FF/A0/B0
   会直接报「没有可用的 CDC bulk 端点」。 */
function cdcFindEps(dev){
  CDC_TX_EP = null; CDC_RX_EP = null;
  var ifs = dev.configuration.interfaces, i, j, k, alt, eps, ep;
  function scan(matchAlt){
    for (i = 0; i < ifs.length; i++)
      for (j = 0; j < ifs[i].alternates.length; j++){
        alt = ifs[i].alternates[j];
        if (!matchAlt(alt)) continue;
        eps = alt.endpoints || [];
        for (k = 0; k < eps.length; k++){
          ep = eps[k];
          if (ep.type !== "bulk") continue;
          if (ep.direction === "out" && CDC_TX_EP === null) CDC_TX_EP = ep.endpointNumber;
          if (ep.direction === "in"  && CDC_RX_EP === null) CDC_RX_EP = ep.endpointNumber;
        }
      }
  }
  scan(function(a){ return a.interfaceClass === 0xFF && a.interfaceSubclass === 0xA0 && a.interfaceProtocol === 0xB0; });
  if (CDC_TX_EP === null || CDC_RX_EP === null){
    CDC_TX_EP = null; CDC_RX_EP = null;
    scan(function(a){ return a.endpoints && a.endpoints.length > 0; });
  }
  return CDC_TX_EP !== null && CDC_RX_EP !== null;
}

/* 安卓原生桥（让 navigator.serial 由 Android 层的 USB 驱动替身实现；
   assets/native_serial.js 装上的桥就是这个对象）。
   页面这边不再碰 navigator.usb —— 安卓 Chrome 的 WebUSB 授权要 oauth，
   每次插拔都要重新弹一次，实测走不通。 */
function nativeSerialAvailable(){
  return typeof window !== "undefined" && !!window.NativeUsb && !!window.navigator.serial && !!navigator.serial.__androidBridge;
}

function makeNativeSerialTransport(){
  var polling = false;
  return {
    name: "native-serial",
    async open(){
      /* serialPick 打开的是原生端口对象，这里只要确认真的连上了。 */
      var p = await serialPick();
      polling = true;
      log.ok("安卓原生串口通路已打开（USB host 直连）");
      (async function(){
        while (polling && port && port.pollText){
          try {
            var chunk = await port.pollText(900);
            if (chunk) feedRx(chunk);
          } catch (e){
            if (!polling) break;
            log.warn("原生串口读取：" + e.message);
            await sleep(300);
          }
        }
      })();
      /* 已经打开的 port 就是 TRANSPORT 的端口，页面别再用 port.readable 那条路 */
      return this;
    },
    async write(str){ await swrite(str); },
    async close(){ polling = false; }
  };
}

function makeUsbCdcTransport(){
  var polling = false, dec = new TextDecoder();
  return {
    name: "usb-cdc",
    async open(){
      /* 优先复用第 1 步已打开的服务模式句柄；相机已经在真·CDC 模式时，
         usbOpen 会抛带 cdcDevice 的错，这里退回去用那个句柄。 */
      var dev = null;
      try { dev = await usbOpen(); }
      catch (e){
        if (e && e.cdcDevice) dev = e.cdcDevice;
        else throw e;
      }
      if (!cdcFindEps(dev)) throw new Error("该设备没有可用的 CDC bulk 端点");
      var ifNum = dev.configuration.interfaces.find(function(f){
        return f.alternates.some(function(a){ return a.interfaceClass === 0xFF; });
      });
      ifNum = ifNum ? ifNum.interfaceNumber : 0;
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
  if (nativeSerialAvailable()){
    TRANSPORT = makeNativeSerialTransport();
    await TRANSPORT.open();
    return TRANSPORT;
  }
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

/* 原生桥可能以三种形态出现，必须全认：
     1) navigator.serial.__androidBridge  —— defineProperty 装成功
     2) navigator.serial 是 WebView 自带的（没有 __androidBridge）而我们退到了 __serialFallback
     3) window.__s9SerialShim 为真        —— 脚本自己打的成功标记
   只认第 1 种会在部分机型上误判"无串口能力"，把用户赶去桌面版，而其实桥是好的。 */
function nativeSerialInstalled(){
  if (typeof window === "undefined") return false;
  try {
    if (window.__s9SerialShim === true) return true;
    if (window.__serialFallback && window.__serialFallback.__androidBridge) return true;
    if (window.navigator && window.navigator.serial &&
        window.navigator.serial.__androidBridge) return true;
  } catch (e) {}
  return false;
}

/** 真正可用的 serial 对象：优先 navigator.serial，其次 window.__serialFallback。 */
function serialObj(){
  try {
    if (window.navigator && window.navigator.serial) return window.navigator.serial;
  } catch (e) {}
  return window.__serialFallback || null;
}

function serialSupported(){
  if (typeof window === "undefined") return false;
  if (nativeSerialInstalled()) return true;   /* app 内不需要 isSecureContext */
  if (!serialObj()) return false;
  return !!window.isSecureContext;
}
function usbSupported(){
  return typeof navigator !== "undefined" && !!navigator.usb && window.isSecureContext;
}

async function serialPick(){
  if (!serialSupported()) throw new Error("当前环境不支持 WebSerial（需要桌面版 Chrome / Edge，或安卓 Chrome + localhost / HTTPS）");
  if (port && port.readable) return port;
  var so = serialObj();
  if (!so) throw new Error("没有可用的串口对象（原生桥未装好）");
  var ports = await so.getPorts();
  /* 有多个已授权口时，挑 04DA:FFFE 那个相机串口，而不是盲取第一个
     （电脑上常年挂着别的 USB 串口设备时，取第一个会连错）。 */
  if (ports.length > 1){
    var camera = null, k, info;
    for (k = 0; k < ports.length; k++){
      info = ports[k].getInfo ? ports[k].getInfo() : null;
      if (info && (info.usbVendorId === USB_VID || info.usbProductId === USB_PID_CDC)){ camera = ports[k]; break; }
    }
    if (camera) ports = [camera];
    else log.warn("已授权的串口里没看到 04DA:FFFE，取第一个");
  }
  if (!ports.length){
    var so2 = serialObj();
    if (!so2 || typeof so2.requestPort !== "function")
      throw new Error("没有可选的串口。相机是否已插上、是否在服务模式 / 串口模式、OTG 是否打开？");
    port = await so2.requestPort();
  } else {
    port = ports[0];
  }
  if (port && port.__androidNative){
    /* 原生端口：open 由 Java 侧做 CDC 初始化（SET_LINE_CODING 115200 8N1 +
       SET_CONTROL_LINE_STATE DTR/RTS），页面只管发起。
       失败时 Java 会抛 "no session" / "dp0" / "permission denied" 这类内部字样，
       对用户毫无意义——这里翻译成能照做的三句话。 */
    try {
      await port.open({ baudRate: 115200 });
    } catch (e){
      var msg = String(e && e.message ? e.message : e);
      var hint;
      if (/no session|dp\d|session/i.test(msg))
        hint = "相机被独占或已掉线（安卓侧报 no session）。请：\n"
             + "① 拔插一次 USB-C 线；② 确认相机屏幕没黑、没进休眠；\n"
             + "③ 确认没有别的 App（相机助手 / 图传 / 文件管理器）在占用它；\n"
             + "④ 若相机在 U 盘模式，先按第 1 步切成串口模式。";
      else if (/permission|denied/i.test(msg))
        hint = "USB 权限还没给。重新插线，等系统弹「允许访问 USB 设备」时点允许。";
      else if (/no device|not found|empty/i.test(msg))
        hint = "没有枚举到相机。确认 OTG 打开、用的是数据线（不是纯充电线）、"
             + "相机在服务模式屏幕显示供电提示。";
      else
        hint = "原生串口打不开：" + msg;
      throw new Error(hint + "\n（原始错误: " + msg + "）");
    }
    log.ok("原生串口已打开 @115200 8N1（DTR/RTS 由 Android 侧置位）");
    return port;
  }
  if (port && port.__androidPort){ await port.open({ baudRate: 115200 }); return port; }
  await port.open({ baudRate: 115200, dataBits: 8, stopBits: 1, parity: "none", flowControl: "none", bufferSize: 4096 });
  log.ok("串口已打开 @115200 8N1");
  /* 必须显式拉 DTR + RTS：命令行工具（tools/mlconsole.py:104）的 DCB 就是
     fDtrControl = fRtsControl = 1。WebSerial 默认不置这两根线，相机侧可能
     因此一直不发送任何字节 —— 这正是「写入静默、读回全无」的物理原因。 */
  try {
    await port.setSignals({ dataTerminalReady: true, requestToSend: true });
    log.ok("DTR/RTS 已拉高");
  } catch (e){ log.warn("无法设置 DTR/RTS（" + e.message + "），若相机无回传请换桌面版浏览器"); }
  serialStartReader();
  return port;
}

function serialStartReader(){
  if (port && port.__androidNative) return; /* 原生端口由 native transport 的后台 poll 收包 */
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
  TRANSPORT = null;
  setSerialBadge(false);
}

/* 闸门自检：把三个输入（链路 / 机型 / 方案选中）的真实值摊开。
   按钮为什么是灰的，不再需要翻控制台猜。 */
function gateReport(){
  var link = false, linkWhy = "", model = "", selPlan = "";
  try { link = linkReady(); } catch (e){ linkWhy = e.message; }
  if (!link){
    if (typeof TRANSPORT === "undefined" || !TRANSPORT){
      linkWhy = "TRANSPORT 为空：还没点「连接相机串口」";
    } else {
      linkWhy = "TRANSPORT=" + TRANSPORT.name + "，但 linkReady() 判定为未连接";
    }
  }
  try { model = window.__camModel || sessionStorage.getItem("camModel") || ""; } catch (e){}
  try { var p = selectedPlan(); selPlan = p ? p.label : ""; } catch (e){}
  return {
    link: link, linkWhy: linkWhy,
    model: model, modelOk: isTargetModel(model),
    plan: selPlan,
    transport: (typeof TRANSPORT !== "undefined" && TRANSPORT) ? TRANSPORT.name : "-",
    portWritable: !!(typeof port !== "undefined" && port && port.writable),
    nativeSerial: nativeSerialAvailable(),
    usb: usbSupported(),
    serial: serialSupported()
  };
}

function renderGate(){
  var el = document.getElementById("gateBox");
  if (!el) return;
  var g = gateReport();
  var rows = [
    ["串口链路 linkReady()", g.link ? "OK" : "未连接", g.link ? "ok" : "err"],
    ["底层通路 TRANSPORT", g.transport, g.link ? "ok" : "dim"],
    ["port.writable", g.portWritable ? "有" : "无", g.portWritable ? "ok" : "dim"],
    ["机型 __camModel", g.model || "(空)", g.modelOk ? "ok" : "err"],
    ["所选方案", g.plan || "(未选)", g.plan ? "ok" : "err"],
    ["渲染后端", (window.__rendererInfo && window.__rendererInfo.provider)
        ? String(window.__rendererInfo.provider).split(" ")[0] : "未知",
     (window.__rendererInfo && window.__rendererInfo.provider
        && String(window.__rendererInfo.provider).indexOf("null") === 0) ? "err" : "ok"],
    ["navigator.usb", g.usb ? "支持" : "不支持", g.usb ? "ok" : "dim"],
    ["navigator.serial", g.serial ? "支持" : "不支持", g.serial ? "ok" : "dim"]
  ];
  var html = '<table class="gate-tbl">';
  for (var i = 0; i < rows.length; i++){
    html += '<tr><td>' + rows[i][0] + '</td><td class="g-' + rows[i][2] + '">' + rows[i][1] + '</td></tr>';
  }
  html += '</table>';
  if (!g.link && g.linkWhy) html += '<div class="g-err">' + g.linkWhy + '</div>';
  if (g.link && !g.modelOk) html += '<div class="g-err">' + modelGateReason() + '</div>';
  el.innerHTML = html;
}

function refreshInstallButtons(){
  var on = linkReady();
  ["btnInstallPlan", "btnOneMode"].forEach(function(id){
    var e = document.getElementById(id);
    if (e) e.disabled = !(on && modelVerified());
  });
  var bI = document.getElementById("btnMultiInstall");
  if (bI){
    var n = 0;
    try { if (typeof updateMulti === "function") n = (updateMulti() || {}).names ? updateMulti().names.length : 0; } catch (e){}
    bI.disabled = !(on && modelVerified() && n > 0);
  }
  try { renderGate(); } catch (e){}
  /* 机型未过闸门时，始终给一个可点的出口 —— 不能只在某一次连接里出现，
     否则提示被后续 say() 覆盖后用户就失去入口了。 */
  try { ensureModelButton(); } catch (e){}
}

function ensureModelButton(){
  if (modelVerified()) return;
  if (document.getElementById("btnModelViaSerial")) return;
  var box = document.getElementById("serialMsg");
  if (!box) return;
  var b = document.createElement("button");
  b.id = "btnModelViaSerial";
  b.className = "blue";
  b.textContent = "从串口读取机型";
  b.style.marginTop = "8px";
  b.onclick = async function(){
    b.disabled = true; b.textContent = "正在问…";
    var m = await probeModelViaSerial();
    if (m){
      window.__camModel = m;
      try { sessionStorage.setItem("camModel", m); } catch (e){}
      refreshInstallButtons();
      say("serialMsg", "ok", "从串口读到机型 <b>" + m + "</b>，校验通过，安装按钮已放行。");
    } else {
      b.disabled = false; b.textContent = "从串口读取机型";
      say("serialMsg", "err", "串口没有回型号（ver / version / model 三条都试过了）。请把下方日志里这几次的原始回包发给我。");
    }
  };
  box.appendChild(b);
}
function setSerialBadge(on){
  var b = document.getElementById("serialBadge");
  if (!b) return;
  b.className = "badge" + (on ? " ok" : "");
  b.textContent = on ? "已连接" : "未连接";
  document.getElementById("btnSerialConnect").disabled = on;
  document.getElementById("btnSerialDisconnect").disabled = !on;
  /* 安装/下发类按钮统一走 refreshInstallButtons()，不要再在这里复制一份判断 */
  refreshInstallButtons();
  /* 只读/选择类按钮：串口连上即可用 */
  ["btnVerify", "btnMultiAll", "btnMultiNone"].forEach(function(id){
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
  if (TRANSPORT && (TRANSPORT.name === "usb-cdc" || TRANSPORT.name === "native-serial")) return TRANSPORT.write(s);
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
/* 04DA:2370 = 服务模式（FF/A0/B0 厂商接口，能读写 RAM/EEPROM）
   04DA:FFFE = CDC-ACM 串口模式（相机已进串口，只有一个数据接口，没有厂商接口）
   第 1 步「只读校验」在两种模式下都应该能认到设备；只是串口模式下
   没有 FF/A0/B0，读不到型号/寄存器，所以只做「识别 + 提示」，不假装校验成功。 */
var USB_PID_CDC = 0xFFFE;

/* 机型闸门：唯一真机机型码。第 1 步只读校验成功后写入 sessionStorage，
   第 2/3 步 runPack 下发前必须与它一致，避免机型不符时盲写 RAM。 */
var EXPECTED_MODEL = "DSCD641";
/* 同一台相机的两种合法身份：
   DSCD641 —— 服务模式 CMD 0x02 读到的固件型号码；
   DC-S9   —— 串口 ver/version/model 回包里的 Modelname。
   凡是"是不是这台机器"的判断，一律走 isTargetModel()，不要各处硬比。 */
var MODEL_ALIASES = ["DSCD641", "DC-S9"];

function isTargetModel(m){
  try {
    var n = String(m || "").toUpperCase().replace(/\s+/g, "");
    return MODEL_ALIASES.indexOf(n) >= 0;
  } catch (e){ return false; }
}

/* 是否已通过第 1 步机型只读校验（读到机型 === EXPECTED_MODEL）。
   UI 层的安装按钮据此禁用；runPack 里还有一道同样的硬闸门作为兜底。 */
/* 机型有两种真身：服务模式 CMD 0x02 的 "DSCD641"，和串口命令给出的 "DC-S9"。
   两者都指同一台机器，谁先读到用谁。 */
function modelVerified(){
  try {
    var m = (window.__camModel || sessionStorage.getItem("camModel") || "").toUpperCase().replace(/\s+/g, "");
    return isTargetModel(m);
  } catch (e){ return false; }
}

/* 机型闸门没通过时的可读原因 + 自动补救。
   安卓上第 2/3 步走原生 USB host 串口，用户常常直接「连接相机串口」而跳过
   第 1 步，于是 camModel 永远是空、安装按钮永远是灰的 —— 那看起来像 bug，
   实际是没做只读校验。这里在串口连上时自动补一次只读探测。 */
/* 串口模式下相机以 04DA:FFFE 出现在系统里，04DA:2370（服务模式）那一刻已经不存在。
   WebUSB 拿不到设备，就永远读不到机型 —— 闸门于是一直锁死。所以串口模式下
   允许用「一次真实读回」当等价凭据：相机确实在回话、而且型号串对得上，就等于
   机型校验通过。它不是猜，是通过 115200 那条真链路把型号问出来的。 */
var MODEL_CMD_CONTESTED = false;

async function probeModelViaSerial(){
  if (!linkReady()) return null;
  /* mlconsole.py 实测可用的三条身份命令，依次试；哪条回 Modelname 就用哪条 */
  var CMDS = ["ver", "version", "model"];
  for (var ci = 0; ci < CMDS.length; ci++){
    var base = rxAbs();
    try { await swrite(CMDS[ci] + "\r"); } catch (e){ return null; }
    var t0 = Date.now(), buf = "";
    while (Date.now() - t0 < 1800){
      await sleep(120);
      buf = rx.slice(Math.max(0, base - rxDropped));
      /* 服务模式 CMD 0x02 给 "DSCD641"，串口命令给 "Modelname: DC-S9"，两种都认 */
      var m = buf.match(/DSC[0-9A-Z]{4,6}/);
      if (m){ window.__camModelRaw = m[0]; log.ok("串口 " + CMDS[ci] + " → " + m[0]); return m[0]; }
      var m2 = buf.match(/Modelname:\s*(DC-[A-Z0-9]+)/i);
      if (m2){ window.__camModelRaw = m2[1]; log.ok("串口 " + CMDS[ci] + " → " + m2[1]); return m2[1]; }
      if (buf.length > 600) break;
    }
    log.info("串口 " + CMDS[ci] + " 无型号回包，试下一条");
  }
  return null;
}

/* 真正的机型闸门：先看缓存，其次试着从串口问一次 */
async function ensureModelVerified(force){
  if (modelVerified() && !force) return true;
  /* 通路一：WebUSB 服务模式 04DA:2370 的 CMD 0x02（最权威，读的是固件里的型号串） */
  try {
    var st = await usbProbe();
    renderUsbGrid(st);
    log.ok("只读校验通过：model=" + st.model);
    return modelVerified();
  } catch (e){
    var msg = (e && e.message) || "";
    if (e && e.cdcDevice) msg = "相机已在串口模式（04DA:FFFE），没有厂商接口";
    log.warn("WebUSB 只读校验拿不到机型：" + msg);
  }
  /* 通路二：串口链路问一次型号 */
  try {
    var m2 = await probeModelViaSerial();
    if (m2){
      window.__camModel = m2;
      try { sessionStorage.setItem("camModel", m2); } catch (er){}
      log.ok("串口问询得到机型：" + m2);
      return modelVerified();
    }
  } catch (e){}
  return modelVerified();
}

function renderUsbGrid(st){
  if (!st || !$("kvModel")) return;
  $("usbGrid").classList.remove("hide");
  $("kvModel").textContent = st.model;
  $("kvSpeed").textContent = st.speed;
  $("kvLive").textContent = "0x" + st.live.toString(16).toUpperCase();
  $("kvSave").textContent = "0x" + st.saved10.toString(16).toUpperCase() + " / 0x" + st.saved11.toString(16).toUpperCase();
  $("kvFw").textContent = "OK";
  try { $("kvEp").textContent = "FF/A0/B0 · EP " + usbEp(st.dev, "out") + " / " + usbEp(st.dev, "in"); } catch (e){}
  if ($("btnUsbEnable")) $("btnUsbEnable").disabled = false;
  if ($("btnUsbDisable")) $("btnUsbDisable").disabled = false;
}

function modelGateReason(){
  var m = "";
  try { m = window.__camModel || sessionStorage.getItem("camModel") || ""; } catch (e){}
  if (!m) return "机型未知：两条路都还没成功过（第 1 步 WebUSB 与串口问询）。";
  return "机型校验未通过：读到 " + m + "，要求 " + MODEL_ALIASES.join(" 或 ") + "。";
}
var usbDev = null;

/* 在已授权设备里挑相机：优先服务模式，退而取串口模式 */
async function usbPickGranted(want){
  var devs = await navigator.usb.getDevices(), i, svc = null, cdc = null;
  for (i = 0; i < devs.length; i++){
    var d = devs[i];
    if (d.vendorId !== USB_VID) continue;
    if (d.productId === USB_PID) svc = svc || d;
    else if (d.productId === USB_PID_CDC) cdc = cdc || d;
  }
  if (want === "service") return svc;
  if (want === "cdc") return cdc;
  return svc || cdc;
}

/* 设备上有没有 FF/A0/B0 厂商接口（== 能不能走第 1 步的寄存器读写） */
function hasVendorIf(dev){
  try {
    var ifs = dev.configuration.interfaces, j, k;
    for (j = 0; j < ifs.length; j++)
      for (k = 0; k < ifs[j].alternates.length; k++){
        var a = ifs[j].alternates[k];
        if (a.interfaceClass === 0xFF && a.interfaceSubclass === 0xA0 && a.interfaceProtocol === 0xB0)
          return { num: ifs[j].interfaceNumber, alt: a.alternateSetting };
      }
  } catch (e) {}
  return null;
}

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

/* 打开相机的 FF/A0/B0 厂商接口。只认服务模式 04DA:2370：
   串口模式 04DA:FFFE 上没有厂商接口，调用方要用 usbPickGranted("cdc") 单独处理。 */
async function usbOpen(){
  if (!usbSupported()) throw new Error("当前环境不支持 WebUSB（需要桌面 Chrome / Edge，或安卓 Chrome + localhost / HTTPS）");
  if (usbDev && usbDev.opened) return usbDev;
  var dev = await usbPickGranted("service");
  if (!dev){
    /* 没授权过服务模式：把两种模式一起列进过滤器，让用户一次就能选中相机 */
    try {
      dev = await navigator.usb.requestDevice({ filters: [
        { vendorId: USB_VID, productId: USB_PID },
        { vendorId: USB_VID, productId: USB_PID_CDC }
      ] });
    } catch (e){
      if (e && e.name === "NotFoundError")
        throw new Error("没有找到兼容设备：确认相机已用 USB-C 连上，且已按第 1 步的说明进入服务模式（设备管理器里应出现 04DA:2370）。如果设备管理器显示的是 04DA:FFFE，说明相机已经在串口模式——直接用第 2 步的「连接串口」即可，不需要再做第 1 步。");
      throw e;
    }
  }
  if (dev.productId === USB_PID_CDC){
    /* 相机已在串口模式：认到了，但没有厂商接口 */
    var e2 = new Error("CDC_MODE");
    e2.cdcDevice = dev;
    throw e2;
  }
  await dev.open();
  if (dev.configuration === null) await dev.selectConfiguration(1);
  var found = hasVendorIf(dev);
  if (!found) throw new Error("设备 04DA:2370 上没有 FF/A0/B0 厂商接口——确认相机在服务模式，而不是已被别的程序（LUMIX Tether 等）占用");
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

/* ------------------------------------------- 直写后的内存读回校验（USB 厂商通道）---
   为什么不用 echo：真机上 shell 从不回显任何字符，所以「命令发出去了」不能
   当成「值写进去了」。这里换成读回判据——用服务模式的厂商接口把内存读回来，
   和期望值逐位比对。纯 WebUSB，不占用 WebSerial 的端口锁，也不依赖任何回显。

   已知能读的东西只有一类：配置块（CBW 0x3E + 0x9000/0x2000）。
   它被验证过的语义是「从窗口基址 0x9000 起的 0x2000 字节」，即偏移 0x680
   处就是 RAM 里的 word 9340。补丁写的 DRAM 地址（0x11C44xxxx 等）远在这个
   窗口之外，**没有证据表明这个 CBW 能改地址**，所以这里不假装能读它们：
   落在窗口内的走真读回，窗口外的明确标为「不可读回」，由调用方降级告警。 */

var SLOT_RE = /^(eq|ed)\s+([0-9A-Fa-f]+)\s+([0-9A-Fa-f]+)$/;
var WIN_BASE = 0x9000;
var WIN_LEN  = 0x2000;
var FULL32   = 0xFFFFFFFF;

/* 取值串里从 pos 开始的 8 个十六进制字符，按「最左字符是最高位」解析成 u32。
   这只是把 8 个字符当一个大端数字读，与内存字节序无关：eq 的 16 个字符
   本身就是「lo 的 8 个字符 | hi 的 8 个字符」两个独立字面量。 */
function hex32(hex, pos){
  var s = String(hex || "").substr(pos, 8), i, v = 0, d;
  while (s.length < 8) s += "0";
  for (i = 0; i < 8; i++){
    d = parseInt(s.charAt(i), 16);
    if (isNaN(d)) d = 0;
    v = v * 16 + d;
  }
  return v >>> 0;
}

/* 一条 eq/ed → 它在这个 qword 的 lo / hi 半个字上各自的期望值与掩码。
   eq <addr> <16 字符>：写满 8 字节，前 8 个字符是 hi，后 8 个字符是 lo。
       —— 因为 shell 的值串是「低地址字节写在最左边」的字节序列，
          前 4 个字节落在 qword 的低半（bit0..31），后 4 个字节落在高半。
          所以「前 8 个字符」对应 lo、「后 8 个字符」对应 hi。
   ed <addr> <8 字符>：写 4 字节，只覆盖落点那个半字（地址 %8 >= 4 就是 hi）。 */
function slotOf(line){
  var m = SLOT_RE.exec(line), va, isEq, hex, onHi;
  if (!m) return null;
  isEq = (m[1] === "eq");
  va = parseInt(m[2], 16);
  hex = String(m[3] || "");
  if (isEq){
    while (hex.length < 16) hex = "0" + hex;
    hex = hex.slice(-16);
    /* 前 8 个字符 = 低半（lo），后 8 个字符 = 高半（hi）。
       理由：命令行里的值串是「低地址字节在左」的字节序列，前 4 个字节
       落在 qword 的 bit0..bit31，也就是最左边那 8 个字符；
       而把 8 个字符当数字读时最左字符是最高位 —— 两者合起来，lo 就是
       前 8 个字符的十六进制面值。例：000000011E5B4000 → lo=0x1E5B4000、hi=0x00000001。 */
    return { va: va, wantLo: hex32(hex, 8), wantHi: hex32(hex, 0),
             maskLo: FULL32, maskHi: FULL32 };
  }
  while (hex.length < 8) hex = "0" + hex;
  hex = hex.slice(-8);
  onHi = (va % 8) >= 4;
  return {
    va: va,
    wantLo: onHi ? 0 : hex32(hex, 0),
    wantHi: onHi ? hex32(hex, 0) : 0,
    maskLo: onHi ? 0 : FULL32,
    maskHi: onHi ? FULL32 : 0
  };
}

/* 把整包折叠成「qword 地址 → {lo:{m,v}, hi:{m,v}}」。
   同一半字被多次写时按位或合并（后者覆盖前者的那些位），
   与 shell 顺序执行 eq/ed 的最终结果一致。 */
function foldExpects(slots){
  var map = {}, i, s, qa, rec;
  for (i = 0; i < slots.length; i++){
    s = slots[i];
    if (!s) continue;
    qa = s.va - (s.va % 8);
    rec = map[qa];
    if (!rec) rec = map[qa] = { lo:{ m:0, v:0 }, hi:{ m:0, v:0 } };
    rec.lo.m = (rec.lo.m | s.maskLo) >>> 0;
    rec.lo.v = ((rec.lo.v & ~s.maskLo) | (s.wantLo & s.maskLo)) >>> 0;
    rec.hi.m = (rec.hi.m | s.maskHi) >>> 0;
    rec.hi.v = ((rec.hi.v & ~s.maskHi) | (s.wantHi & s.maskHi)) >>> 0;
  }
  return map;
}

/* 只认窗口内的地址；窗口外返回 null，表示「这个通道读不了」，不是失败 */
function winOffset(addr, len){
  if (addr < WIN_BASE || addr + len > WIN_BASE + WIN_LEN) return null;
  return addr - WIN_BASE;
}

function u32le(b, off){
  return (b[off] | (b[off + 1] << 8) | (b[off + 2] << 16) | (b[off + 3] << 24)) >>> 0;
}

/* 读回校验。配置块每次拉 0x2000 字节，覆盖窗口内所有待验 qword，
   所以拿一次 CBW 服务整批地址，不做上百次往返。 */
async function verifyByReadback(dev, map, onStep){
  var addrs = [], qa, i, a, cfg = null, bad = [], unreadable = [];
  for (qa in map) if (Object.prototype.hasOwnProperty.call(map, qa)) addrs.push(Number(qa));
  addrs.sort(function(x, y){ return x - y; });
  for (i = 0; i < addrs.length; i++){
    a = addrs[i];
    if (onStep) onStep(i, addrs.length);
    var off = winOffset(a, 8);
    if (off === null){ unreadable.push(a); continue; }
    if (cfg === null){
      try { cfg = await usbReadCbw(dev, pktConfig(0x10, true)); }
      catch (e){ throw new Error("配置块读回失败：" + e.message); }
      if (cfg.length < WIN_LEN) throw new Error("配置块长度不符：" + cfg.length);
    }
    var lo = u32le(cfg, off), hi = u32le(cfg, off + 4), rec = map[a];
    var okLo = rec.lo.m ? ((lo & rec.lo.m) >>> 0) === ((rec.lo.v & rec.lo.m) >>> 0) : true;
    var okHi = rec.hi.m ? ((hi & rec.hi.m) >>> 0) === ((rec.hi.v & rec.hi.m) >>> 0) : true;
    if (!okLo || !okHi) bad.push({ a: a, lo: lo, hi: hi, rec: rec });
  }
  return { ok: bad.length === 0, bad: bad, unreadable: unreadable,
           checked: addrs.length - unreadable.length, total: addrs.length };
}

/* ------------------------------------------------- 串口读回（dq）---
   dq 是 shell 自己的命令，回复格式来自 tools/mlconsole.py:50
       ([0-9A-Fa-f]{16}):\s*([0-9A-Fa-f]{16})\s+([0-9A-Fa-f]{16})
   第 2 组是低 8 字节、第 3 组是高 8 字节。它读任何地址都行，补丁写的
   0x11C44xxxx 这类 DRAM 地址照样能读 —— 这是唯一能覆盖补丁站点的判据，
   而且与写入同一条链路：真没写进去，dq 必然读回旧值。 */
var DUMP_RE_SRC = "([0-9A-Fa-f]{16}):\\s*([0-9A-Fa-f]{16})\\s+([0-9A-Fa-f]{16})";

/* 能写就能读：WebSerial 的 port，或安卓那条 WebUSB CDC 兜底通路 */
function linkReady(){
  /* usb-cdc：安卓/桌面 WebUSB 兜底通路；
     native-serial：安卓 USB host 直连（navigator.serial 原生桥）——
     它开的是自己持有的原生端口，port.writable 永远为假，必须按 name 认，
     否则安卓上串口明明通了，安装按钮还是灰的。 */
  return !!(port && port.writable) ||
         !!(TRANSPORT && (TRANSPORT.name === "usb-cdc" || TRANSPORT.name === "native-serial"));
}

async function dqQword(addr, waitMs){
  if (!linkReady()) throw new Error("串口未打开");
  var base = rxAbs();
  await swrite("dq " + addr.toString(16) + "\r");
  var m = await waitRx(new RegExp(DUMP_RE_SRC), waitMs || 1500, base);
  if (!m) return null;
  var g = String(m[2]);
  return { lo: hex32(g, 8), hi: hex32(g, 0), raw: String(m[1]) };
}

async function verifyBySerial(map, onStep){
  var addrs = [], qa, i;
  for (qa in map) if (Object.prototype.hasOwnProperty.call(map, qa)) addrs.push(Number(qa));
  addrs.sort(function(x, y){ return x - y; });
  var bad = [], unreadable = [], checked = 0, fails = 0;
  for (i = 0; i < addrs.length; i++){
    if (onStep && i % 10 === 0) onStep(i, addrs.length);
    var a = addrs[i], got = null;
    try { got = await dqQword(a, 1500); } catch (e){ got = null; }
    if (!got){
      fails++;
      /* 连续三次没回话就判通道死，不把剩下的全等一遍（每个要 1.5 秒） */
      if (fails >= 3)
        return { ok: false, dead: true, bad: bad, unreadable: addrs.slice(i),
                 checked: checked, total: addrs.length };
      unreadable.push(a); continue;
    }
    fails = 0; checked++;
    var rec = map[a];
    var okLo = rec.lo.m ? ((got.lo & rec.lo.m) >>> 0) === ((rec.lo.v & rec.lo.m) >>> 0) : true;
    var okHi = rec.hi.m ? ((got.hi & rec.hi.m) >>> 0) === ((rec.hi.v & rec.hi.m) >>> 0) : true;
    if (!okLo || !okHi) bad.push({ a: a, lo: got.lo, hi: got.hi, rec: rec });
  }
  return { ok: bad.length === 0 && checked > 0, bad: bad, unreadable: unreadable,
           checked: checked, total: addrs.length };
}


async function usbProbe(){
  var dev = await usbOpen();
  var p02 = await usbExchange(dev, pktShort(0x02), 0x03);
  /* 应答为 16 字节头：0x08 0x00 0xFF [cmd] payload... csum 0x00；
     cmd 回显在第 3 字节（usbExchange 用 resp[3] 校验），机型串从第 4 字节起 7 字节。
     旧 slice(0,7) 把 "08 00 FF 03" 头当机型，真机永远判不等 —— 这是"机型识别不是 DSCD641"的根因。 */
  var model = String.fromCharCode.apply(null, Array.prototype.slice.call(p02, 4, 11)).replace(/\u0000+$/,"");
  try { window.__camModel = model; sessionStorage.setItem("camModel", model); } catch (e){}
  await usbExchange(dev, pktShort(0x73), 0x74);
  await usbReadCbw(dev, pktFwBlock());
  var live = u16le(await usbReadCbw(dev, pktConfig(0x10, true)), 0x680);
  var saved10 = u16le(await usbReadCbw(dev, pktConfig(0x10, false)), 0x680);
  var saved11 = u16le(await usbReadCbw(dev, pktConfig(0x11, false)), 0x680);
  var speed = "unknown";
  try { speed = dev.speed || "unknown"; } catch (e){}
  return { dev: dev, model: model, modelRaw: Array.prototype.slice.call(p02, 0, 16), live: live, saved10: saved10, saved11: saved11, speed: speed };
}

async function usbSetSelector(value){
  var st = await usbProbe();
  if (!isTargetModel(st.model)) throw new Error("机型不是 " + MODEL_ALIASES.join("/") + "（读到 " + st.model + "）");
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
var MULTI_PENDING = null;   /* 多档合并的二次确认令牌 */

/* -------------------------------------------------------------- 写脚本 --- */
function buildLines(modNames){
  var out = ["echo S9WEB-BEGIN"], writes = 0, k, m, i, wide, bad, ln;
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
  /* 模块边界（供分段探针定位崩在哪一段）：记录每个模块第一条 eq/ed 的行号 */
  var segs = [], seen = {};
  for (i = 0; i < out.length; i++){
    ln = out[i];
    if (ln.slice(0, 5) !== "echo ") continue;
    var nm = ln.slice(5);
    if (/-BEGIN$/.test(nm)){
      nm = nm.slice(0, -6);
      if (!(nm in seen)){ seen[nm] = i; segs.push({ mod: nm, at: i }); }
    }
  }
  return { lines: out, writes: writes, segs: segs };
}

async function runLines(built, label, progBar){
  var t0 = Date.now(), i, ln;
  log.info("开始下发 " + label + "：" + built.writes + " 条写入 / " + built.lines.length + " 行");
  /* 先确认串口有回传再动手：shell 一旦不回话，316 条会在 48 秒里安安静静
     写进虚空，事后只能靠猜。读一次 dq，两次都不回就提前告警。 */
  if (linkReady()){
    var firstVa = 0, hasVa = false, kk, sl0;
    for (kk = 0; kk < built.lines.length; kk++){
      sl0 = slotOf(built.lines[kk]);
      if (sl0){ firstVa = sl0.va - (sl0.va % 8); hasVa = true; break; }
    }
    if (hasVa){
      var lp = await dqQword(firstVa, 1500);
      if (!lp){ await sleep(400); lp = await dqQword(firstVa, 1500); }
      if (!lp) log.warn("串口读不回来（dq 无回传）—— 相机终端可能没就绪，本次下发无法校验");
      else log.ok("串口回传正常（dq 0x" + firstVa.toString(16) + " 有应答）");
    }
  }
  var rxBase = rxAbs();   /* 发送前取回显基线（绝对读位置）：END 回显可能在最后一条的 sleep 期间就已到达 */
  /* 分段活性探针，用 dq 而不是 echo。
     真机 shell 从不回显命令，所以 `echo XXX` 永远等不到 —— 用它做探针会在
     第一个模块结束时就把整包判死（线上 20:37 的「S9_0B 无应答」就是这个）。
     dq 是 shell 自己的命令，有真实输出：每个模块写完读回它的第一个地址，
     读得到说明这一段落盘了、串口还活着；读不到才是真断了，此时收手不冤。 */
  var segFirst = {};          /* 模块名 → 该模块第一个写入地址 */
  var segAt = {}, segDone = {}, probeNo = 0, alive = true;
  if (built.segs) for (i = 0; i < built.segs.length; i++) segAt[built.segs[i].at] = built.segs[i].mod;
  for (i = 0; i < built.lines.length; i++){
    ln = built.lines[i];
    var slLn = slotOf(ln);
    if (slLn){
      var mkPre = segAt[i - 1] !== undefined ? segAt[i - 1] : null;
      if (mkPre && segFirst[mkPre] === undefined) segFirst[mkPre] = slLn.va - (slLn.va % 8);
    }
    await swrite(ln + "\r");
    if (ln.slice(0, 2) === "eq") await sleep(151);
    else if (ln.slice(0, 2) === "ed") await sleep(120);
    else await sleep(30);
    if (progBar && i % 5 === 0) progBar.style.width = (100 * i / built.lines.length).toFixed(1) + "%";
    /* 模块收尾行：读回该模块首地址，确认这一段真的写进去了 */
    if (ln.slice(0, 5) === "echo " && /-END$/.test(ln) && ln !== "echo S9WEB-END"){
      var mk = ln.slice(5, -4);
      if (segDone[mk] === undefined){
        segDone[mk] = true;
        probeNo++;
        var sv = segFirst[mk];
        if (sv !== undefined && linkReady()){
          var sg = await dqQword(sv, 1500);
          if (!sg){ await sleep(300); sg = await dqQword(sv, 1500); }
          if (!sg){
            log.err("分段校验 " + mk + "：dq 0x" + sv.toString(16) + " 无回传 —— 串口已断，后续不再发");
            alive = false; break;
          }
          var sExp = null, sk;
          for (sk = 0; sk < built.lines.length; sk++){
            var s2 = slotOf(built.lines[sk]);
            if (s2 && (s2.va - (s2.va % 8)) === sv){ sExp = s2; break; }
          }
          var okSeg = true;
          if (sExp){
            var loM = sExp.maskLo ? (((sg.lo & sExp.maskLo) >>> 0) === ((sExp.wantLo & sExp.maskLo) >>> 0)) : true;
            var hiM = sExp.maskHi ? (((sg.hi & sExp.maskHi) >>> 0) === ((sExp.wantHi & sExp.maskHi) >>> 0)) : true;
            okSeg = loM && hiM;
          }
          if (okSeg) log.ok("分段校验 " + mk + " 通过（#" + probeNo + "，dq 0x" + sv.toString(16) + " 已对上）");
          else log.warn("分段校验 " + mk + "：dq 0x" + sv.toString(16) + " 读回 0x" +
                        (sg.lo >>> 0).toString(16) + "/0x" + (sg.hi >>> 0).toString(16) + "，与期望不符");
        }
      }
    }
  }
  if (!alive){
    /* 探针没回，说明 shell 已死：不再空等 20 秒，直接给出定位结论 */
    log.err("已中止：" + probeNo + " 号分段探针之后相机无应答，写入未全部完成");
    return { ok: false, deadAt: probeNo, writes: built.writes };
  }
  if (progBar) progBar.style.width = "100%";
  log.ok("全部 " + built.writes + " 条已发出，用时 " + ((Date.now() - t0) / 1000).toFixed(1) + "s");
  /* 判据是「值有没有写进去」：改写成串口 dq 读回，与写入同一条链路。
     （USB 配置块读回只在服务模式的厂商接口存在时可用，第 2 步用不上。） */
  var vr = await readbackCheck(built);
  built.verify = vr;
  return built;
}

/* 把 built.lines 里的 eq/ed 折成期望表，再走 USB 读回。
   读回通道只能覆盖配置块窗口（0x9000..0xB000），补丁地址不在窗口内时
   如实报「不可读回」，不假装成功、也不当成失败。 */
async function readbackCheck(built){
  var slots = [], i, sl;
  for (i = 0; i < built.lines.length; i++){
    sl = slotOf(built.lines[i]);
    if (sl) slots.push(sl);
  }
  var map = foldExpects(slots);
  var keyN = Object.keys(map).length;
  if (!keyN) return { skipped: true, reason: "包里没有 eq/ed 写入" };
  /* 串口优先。第 2 步下发时相机必然在 CDC 串口模式（04DA:FFFE），
     那时 USB 厂商接口（04DA:2370）已经不存在，USB 读回根本用不了。 */
  if (linkReady()){
    var rs = await verifyBySerial(map, function(i, n){
      if (i % 20 === 0) log.info("串口读回 " + i + "/" + n);
    });
    if (rs.dead){
      log.err("串口读回无应答（dq 没有回传），写入是否生效无法确认");
      return { error: "串口读回无应答（dq 无回传）" };
    }
    if (rs.ok && rs.checked) log.ok("串口读回通过：" + rs.checked + " 个 qword 与期望一致");
    else if (rs.bad.length) log.err("串口读回不符 " + rs.bad.length + " 处，第一处 @0x" + hex9(rs.bad[0].a) +
      "：读回 lo=0x" + (rs.bad[0].lo >>> 0).toString(16) + " / hi=0x" + (rs.bad[0].hi >>> 0).toString(16));
    else log.warn("串口读回：" + rs.unreadable.length + " 个 qword 没有回传");
    return rs;
  }
  if (!usbDev || !usbDev.opened){
    log.info("串口与 USB 都没有打开，跳过读回校验");
    return { skipped: true, reason: "串口与 USB 都未连接" };
  }
  try {
    var r = await verifyByReadback(usbDev, map, function(i, n){
      if (i % 20 === 0) log.info("读回校验 " + (i + 1) + "/" + n);
    });
    if (r.unreadable.length){
      log.warn("有 " + r.unreadable.length + " 个 qword 落在读回窗口之外（0x" + hex9(r.unreadable[0]) +
               " 起），无法用当前通道校验；这些站点只能靠机内菜单肉眼确认");
    }
    if (r.ok && r.checked){
      log.ok("读回校验通过：" + r.checked + " 个 qword 与期望完全一致");
    } else if (!r.ok){
      log.err("读回校验失败 " + r.bad.length + " 处，第一处 @0x" + hex9(r.bad[0].a) +
              "：读回 lo=0x" + (r.bad[0].lo >>> 0).toString(16) + " / hi=0x" + (r.bad[0].hi >>> 0).toString(16));
    }
    return r;
  } catch (e){
    log.err("读回校验通道出错：" + e.message);
    return { error: e.message };
  }
}

/* ------------------------------------------------------------------ UI --- */
function $(id){ return document.getElementById(id); }

/* 第 2 步：三套原生方案（A/B/C）。全部用串口直写 DRAM，不落 SD 卡。 */
function renderPlans(){
  var box = $("planGrid");
  if (!box) return;
  var items = [
    { k:"prores", t:"A · 原生 ProRes 解锁",
      d:"在「录制文件格式」里直接出现 ProRes 422 / 422 HQ（42 档）；MOV 质量列表底部出现 200–800M All-Intra（43 档）。只改机内菜单表，不动编码路径。",
      packs:["S9_0B","S9_MENU"], label:"A · 原生 ProRes 解锁" },
    { k:"nr0", t:"B · 0% 降噪 / 0% 锐化",
      d:"28 个 NR 与锐化站点全链路归零，只动 ISP，不碰编码格式与分辨率。任意格式下都可单独用。",
      packs:["S9_NR0"], label:"B · 0% 降噪" },
    { k:"both", t:"C · ProRes 解锁 + 0% 降噪",
      d:"A + B 一次装完：既有 ProRes / All-Intra 菜单，又全程 0% 降噪锐化。最常用，推荐。",
      packs:["S9_0B","S9_NR0","S9_MENU"], label:"C · ProRes + 0% 降噪" }
  ];
  box.innerHTML = "";
  items.forEach(function(it, idx){
    var d = document.createElement("div");
    d.className = "policy" + (idx === 2 ? " sel" : "");
    d.dataset.k = it.k;
    d._plan = it;
    d.innerHTML = "<h3>" + it.t + "</h3><p>" + it.d + "</p>";
    d.onclick = function(){
      Array.prototype.forEach.call(box.children, function(c){ c.classList.remove("sel"); });
      d.classList.add("sel");
    };
    box.appendChild(d);
  });
}
function selectedPlan(){
  var sel = document.querySelector("#planGrid .policy.sel");
  return sel && sel._plan ? sel._plan : null;
}

/* 第 3 步：15 档命名 = 分辨率 · 特色 · 比例 · 帧率 · 码率。
   码率取该档所挂原厂档位的标称值（4K/C4K 50p 与 6K = 200M，4K/C4K 25p 与 FHD 100p = 150M）；
   补丁只改分辨率与切片，不改码率。menu = 机内必须先选的原厂档位。 */
var MODE_SPEC = {
  "2kog_120p":      { n:"2K OG 3:2 100/120p 150m",        out:"1920×1280 @100 / 119.88p",         menu:"MOV · FHD 119.88p 或 100p",         note:"100p 需 PAL" },
  "2kog_120p_1352": { n:"2K OG 3:2 100p 150m（1352）",    out:"1920×1280 @100p（强制 1352 行）",   menu:"MOV · FHD 100p（需 PAL）",          note:"需 PAL" },
  "2kog_120p_2x2":  { n:"2K OG 3:2 100p 150m（2×2）",     out:"1920×1280 @100p（2×2 方像素）",     menu:"MOV · FHD 100p（需 PAL）",          note:"需 PAL；方像素修正" },
  "2kog_60p":       { n:"2K OG 3:2 48–60p 200m",          out:"1920×1280 @48 / 50 / 60p",         menu:"MOV · 4K 50 / 59.94 / 48p",         note:"关 E-防抖" },
  "3k_cs_120p":     { n:"3K CS 2.5:1 100/120p 150m",      out:"2880×1152 @100 / 119.88p",         menu:"MOV · FHD 119.88p 或 100p",         note:"100p 需 PAL" },
  "3k_us_120p":     { n:"3K US 3:1 100/120p 150m",        out:"2880×960 @100 / 119.88p",          menu:"MOV · FHD 119.88p 或 100p",         note:"100p 需 PAL" },
  "3kog_100p":      { n:"3K OG 3:2 100p 150m",            out:"2880×1920 @100.00p",               menu:"MOV · FHD 100p（需 PAL）",          note:"需 PAL；关 E-防抖" },
  "3kog_100p_exp":  { n:"3K OG 3:2 100p 150m（别名）",    out:"同 3K OG 100p（完全等价）",         menu:"MOV · FHD 100p（需 PAL）",          note:"与上一档等价的别名" },
  "3kog_2880":      { n:"3K OG 3:2 48–60p 200m",          out:"2880×1920 @48 / 50 / 60p",         menu:"MOV · 4K 50 / 59.94 / 48p",         note:"关 E-防抖" },
  "3kog_2976":      { n:"3K OG 3:2 48–60p 200m（2976）",  out:"2976×1984 @48 / 50 / 60p",         menu:"MOV · 4K 50 / 59.94 / 48p",         note:"关 E-防抖" },
  "cs4k_240":       { n:"4K CS 2.4:1 48–60p 200m",        out:"3840×1600 / 4096×1728 @48/50/60p", menu:"MOV / C4K · 4K 50 / 59.94 / 48p",   note:"关 E-防抖" },
  "cs4k_25p":       { n:"4K CS 2.4:1 24–30p 150m",        out:"3840×1600 / 4096×1728 @24/25/30p", menu:"MOV / C4K · 4K 25 / 24 / 29.97p",   note:"" },
  "cs4k_83":        { n:"4K XP 8:3 48–60p 200m",          out:"3840×1440 / 4096×1536 @48/50/60p", menu:"MOV / C4K · 4K 50 / 59.94 / 48p",   note:"关 E-防抖" },
  "cs6k_25p":       { n:"6K CS 2.37:1 24–30p 200m",       out:"5952×2512 @24 / 25 / 30p",         menu:"MOV · 6K 25 / 24 / 29.97p",         note:"25p 需 PAL（NTSC 为 29.97/23.98）" },
  "3k169_120p":     { n:"3K 16:9 120p 150m（实测 PASS）", out:"2880×1600 @119.88p",              menu:"MOV · FHD 119.88p（需 NTSC）",      note:"HEVC 10-bit 4:2:0；裁切 5952×3312；读出 2362 MP/s = 传感器上限 1.00x；2026-12-10 真机能录能回放" },
  "x422_4k_og_50p": { n:"4K OG 3:2 变形 4:2:2 50p 200m",  out:"3840×2160 @50p（DAR 3:2 需 remux）", menu:"MOV · 4K 50p（H.264 10-bit 4:2:2）", note:"H.264 10-bit 4:2:2 / yuv422p10le；3:2 取景压扁属预期" },
  "x422_4k_5994p":  { n:"4K OG 3:2 变形 4:2:2 60p 200m（实测 PASS）",  out:"3840×2160 @59.94p（DAR 3:2 需 remux）", menu:"MOV · 4K 59.94p（H.264 10-bit 4:2:2 · 200M · NTSC）", note:"H.264 High 4:2:2 / yuv422p10le / 190.5 Mbps；3:2 全幅压入 16:9，取景边界与 6K OG 一致；像素率 497.2 MP/s = 原厂编码器上限 1.00x" }
};
function renderModes(){
  var sel = $("modeSel");
  if (!sel) return;
  sel.innerHTML = "";
  S9.custom.forEach(function(m){
    var sp = MODE_SPEC[m.name] || { n: m.name };
    var o = document.createElement("option");
    o.value = m.name;
    o.textContent = (sp.n || m.name) + "  (" + m.addr.length + " 条)";
    sel.appendChild(o);
  });
  if (sel.options.length) sel.selectedIndex = 0;
  sel.onchange = renderModeInfo;
  renderModeInfo();
}
function renderModeInfo(){
  var box = $("modeInfo"), sel = $("modeSel");
  if (!box || !sel) return;
  var k = sel.value, sp = MODE_SPEC[k] || {};
  if (!k){ box.innerHTML = ""; return; }
  box.innerHTML =
    '<div class="alert info">' +
    '<b>' + (sp.n || k) + '</b><br />' +
    '目标输出：' + (sp.out || "—") + '<br />' +
    '机内需先选原厂档位：<code>' + (sp.menu || "—") + '</code>' +
    (sp.note ? '<br />备注：' + sp.note : '') +
    '</div>';
}


/* ------------------------------------------ 多档一并导入（一个帧率一档） --- */
function modeAddrMap(m){
  var d = {}, i;
  for (i = 0; i < m.addr.length; i++) d[m.addr[i]] = m.val[i];
  return d;
}
function multiSelected(){
  var box = $("multiList"), out = [];
  if (!box) return out;
  Array.prototype.forEach.call(box.querySelectorAll("input[type=checkbox]"), function(inp){
    if (inp.checked) out.push(inp.value);
  });
  return out;
}
function analyzeMulti(names){
  var maps = {}, i, key;
  for (i = 0; i < names.length; i++) maps[names[i]] = modeAddrMap(S9.all[names[i]]);
  var uniq = {}, order = [], conf = {};
  for (i = 0; i < names.length; i++){
    var mp = maps[names[i]];
    for (key in mp){
      if (!(key in uniq)){ uniq[key] = { v: mp[key], mod: names[i] }; order.push(key); }
      else {
        if (uniq[key].v !== mp[key]){
          if (!conf[key]) conf[key] = { a: Number(key), mods: [uniq[key].mod], vals: [uniq[key].v] };
          conf[key].mods.push(names[i]); conf[key].vals.push(mp[key]);
        }
        uniq[key] = { v: mp[key], mod: names[i] };
      }
    }
  }
  var cl = [], k2;
  for (k2 in conf) cl.push(conf[k2]);
  cl.sort(function(a, b){ return a.a - b.a; });
  var slot = {}, slotClash = [];
  for (i = 0; i < names.length; i++){
    var sp = MODE_SPEC[names[i]] || {}, s = sp.menu || "（未标注）";
    if (!slot[s]) slot[s] = [];
    slot[s].push(sp.n || names[i]);
  }
  for (k2 in slot) if (slot[k2].length > 1) slotClash.push({ menu: k2, mods: slot[k2] });
  var raw = 0;
  for (i = 0; i < names.length; i++) raw += S9.all[names[i]].addr.length;
  return { raw: raw, writes: order.length, conflicts: cl, slotClash: slotClash };
}
function multiInfoHtml(names, an){
  if (!names.length) return "<div class=\"alert info\">勾选至少一档。</div>";
  var bad = an.conflicts.length || an.slotClash.length;
  var h = "<div class=\"alert " + (bad ? "warn" : "ok") + "\">" +
    "已选 <b>" + names.length + "</b> 档 · 原始 " + an.raw + " 条 → 合并后 <b>" + an.writes + "</b> 条" +
    "（去重 " + (an.raw - an.writes) + " 条，预计 " + (an.writes / S9.cps).toFixed(0) + " 秒）";
  if (an.conflicts.length){
    h += "<br />同址不同值 <b>" + an.conflicts.length + "</b> 处（以后勾选者为准）：";
    for (var i = 0; i < Math.min(5, an.conflicts.length); i++){
      var c = an.conflicts[i];
      h += "<br /><code>0x" + hex9(c.a) + "</code> ← " + c.mods.join(" → ");
    }
    if (an.conflicts.length > 5) h += "<br />… 其余 " + (an.conflicts.length - 5) + " 处按同一规则覆盖";
  } else {
    h += "<br />地址级零冲突：所选档位可以同时驻留。";
  }
  if (an.slotClash.length){
    h += "<br />同一原厂菜单槽被多档占用（只有最后下发的那档生效）：";
    for (var j = 0; j < an.slotClash.length; j++)
      h += "<br />· <code>" + an.slotClash[j].menu + "</code> ← " + an.slotClash[j].mods.join(" / ");
  }
  return h + "</div>";
}
function renderMultiList(){
  var box = $("multiList");
  if (!box) return;
  var groups = {}, order = [];
  S9.custom.forEach(function(m){
    var sp = MODE_SPEC[m.name] || {}, key = sp.menu || "（未标注）";
    if (!groups[key]){ groups[key] = []; order.push(key); }
    groups[key].push(m);
  });
  var h = "";
  order.forEach(function(slot){
    h += "<div class=\"multi-slot\"><div class=\"multi-slot-h\">原厂档位 <code>" + slot + "</code></div><div class=\"mode-list\">";
    groups[slot].forEach(function(m){
      var sp = MODE_SPEC[m.name] || { n: m.name };
      h += "<label class=\"chip\"><input type=\"checkbox\" value=\"" + m.name + "\" /> <b>" +
           (sp.n || m.name) + "</b><span>" + (sp.out || "") + "</span></label>";
    });
    h += "</div></div>";
  });
  box.innerHTML = h;
  box.onchange = function(){ MULTI_PENDING = null; updateMulti(); };
  updateMulti();
}
function updateMulti(){
  var names = multiSelected(), an = analyzeMulti(names);
  var info = $("multiInfo");
  if (info) info.innerHTML = multiInfoHtml(names, an);
  var link = linkReady();
  ["btnMultiAll", "btnMultiNone"].forEach(function(id){
    var e = $(id); if (e) e.disabled = false;
  });
  var bE0 = $("btnMultiExport");
  if (bE0) bE0.disabled = !names.length;
  var bI = $("btnMultiInstall");
  if (bI) bI.disabled = !(link && names.length && modelVerified());
  return { names: names, an: an };
}

function logBind(){
  log.bind($("logBox"));
}

/* ------------------------------------------------------------- 主流程 --- */
document.addEventListener("DOMContentLoaded", function(){
  logBind();

  /* 环境横幅 */
  var b = $("envBanner"), msgs = [];
  /* 安卓套壳里 navigator.usb 本来就没有（WebUSB 在 WebView 里被禁用），
     但那不影响使用——原生桥直连 USB host，比 WebUSB 权限更少。
     所以原生桥在的时候，一句"需要桌面版"都不该说。 */
  var inApp = nativeSerialInstalled();
  if (inApp) {
    msgs.push("安卓原生 USB 直连通路已就绪（不依赖 WebUSB / 桌面浏览器）。");
  } else {
    if (!usbSupported()) msgs.push("WebUSB 不可用 —— 第 1 步（开串口）需要桌面 Chrome / Edge，或安卓 Chrome + localhost / HTTPS。");
    if (!serialSupported() && usbSupported()) msgs.push("WebSerial 不可用 —— 第 2、3 步自动改走 <b>USB CDC-ACM（WebUSB）</b> 通路，功能相同，只需第 1 步先连上设备。");
    else if (!serialSupported()) msgs.push("WebSerial 与 WebUSB 都不可用 —— 这个浏览器做不了第 2、3 步。");
  }
  /* 套壳里就是 file:///android_asset/，这句话对用户是纯噪音——桥已经接管了通路 */
  if (location.protocol === "file:" && !inApp)
    msgs.push("当前是 file:// 打开，WebUSB / WebSerial 都会被浏览器禁用。请用 <b>启动网页激活器.bat</b> 起本地 http 服务。");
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

  try { renderGate(); } catch (e){}
  renderPlans();
  renderModes();
  renderMultiList();

  /* ---- 第 1 步：WebUSB ---- */
  $("btnUsbProbe").onclick = async function(){
    try {
      say("usbMsg", "info", "正在连接相机并只读校验…");
      var st = await usbProbe();
      $("usbGrid").classList.remove("hide");
      $("kvModel").textContent = st.model;
      try { log.info("model raw: " + Array.prototype.join.call(st.modelRaw, ",")); } catch (e){}
      $("kvSpeed").textContent = st.speed;
      $("kvLive").textContent = "0x" + st.live.toString(16).toUpperCase();
      $("kvSave").textContent = "0x" + st.saved10.toString(16).toUpperCase() + " / 0x" + st.saved11.toString(16).toUpperCase();
      $("kvFw").textContent = "OK";
      $("kvEp").textContent = "FF/A0/B0 · EP " + usbEp(st.dev, "out") + " / " + usbEp(st.dev, "in");
      $("btnUsbEnable").disabled = false;
      $("btnUsbDisable").disabled = false;
      if (!isTargetModel(st.model)) say("usbMsg", "warn", "机型识别不是 " + MODEL_ALIASES.join("/") + "（读到 " + st.model + "），请勿继续写入。");
      else if (st.live === 1) say("usbMsg", "ok", "RAM 9340 已经是 1 —— 串口已开启，保持开机拔插线即可进第 2 步。");
      else say("usbMsg", "ok", "只读校验通过。点下一步写入 <code>RAM 9340=1</code>。");
      log.ok("只读校验通过：model=" + st.model + " live=" + st.live);
      try { if (linkReady()) setSerialBadge(true); } catch (e){}
    } catch (e){
      /* 相机已在串口模式：认到设备了，但没有厂商接口读寄存器。
         这种情况不该报「找不到兼容设备」，而该明确告诉用户直接去第 2 步。 */
      if (e && e.cdcDevice){
        var cd = e.cdcDevice;
        say("usbMsg", "ok",
          "已识别到相机，它现在处于 <b>CDC 串口模式</b>（04DA:FFFE）。" +
          "<b>第 1 步已经完成了</b>——串口就是这一步要开的东西，不用退回去，也不用重进服务模式。<br />" +
          "直接点第 2 步的「连接相机串口」。");
        log.ok("第 1 步完成：相机已在 CDC 串口模式（04DA:FFFE）");
        if ($("btnSerialConnect")) $("btnSerialConnect").classList.add("primary");
        return;
      }
      var msg = (e && e.message) || String(e);
      if (/NotFoundError|No device selected|找不到/.test(msg))
        msg = "没有选中设备（弹窗被取消或没有勾选相机）。请再点一次，在弹窗里选中 04DA:2370。";
      say("usbMsg", "err", msg); log.err(msg);
    }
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

  /* ---- 第 2 步：原生方案 A/B/C ---- */
  $("btnSerialConnect").onclick = async function(){
    try {
      var t = await transportOpen();
      setSerialBadge(true);
      /* 安卓直连场景用户常跳过第 1 步，这里补一次只读探测再刷按钮，
         否则安装按钮会一直是灰的，看起来像坏了。 */
      var mv = await ensureModelVerified();
      setSerialBadge(true);
      try { renderGate(); } catch (e){}
      if (!mv && !document.getElementById("btnModelViaSerial")){
        say("serialMsg", "warn",
            "串口通了，但<b>机型还没校验</b>——安装按钮保持禁用（防止机型不符时盲写 RAM）。<br />" +
            "两种解法任选：<br />" +
            "① 让相机回到服务模式（拔插线，出现「由连接的设备提供 USB 供电」），点第 1 步的「连接并只读校验」；<br />" +
            "② 保持当前串口连接，点下面这个按钮让我从串口问一次型号。<br />" +
            '<button id="btnModelViaSerial" class="blue" style="margin-top:8px">从串口读取机型</button>');
        var bms = $("btnModelViaSerial");
        if (bms) bms.onclick = async function(){
          bms.disabled = true; bms.textContent = "正在问…";
          var m = await probeModelViaSerial();
          if (m){
            window.__camModel = m;
            try { sessionStorage.setItem("camModel", m); } catch (e){}
            setSerialBadge(true);
            say("serialMsg", "ok", "从串口读到机型 <b>" + m + "</b>" +
                (isTargetModel(m) ? "，校验通过，安装按钮已放行。" : "，与要求的 " + MODEL_ALIASES.join("/") + " 不符，仍保持锁定。"));
          } else {
            say("serialMsg", "err", "串口没有回型号。请在下方日志里看原始回包；也可以走解法①让相机进服务模式。");
            bms.disabled = false; bms.textContent = "从串口读取机型";
          }
        };
      }
      say("serialMsg", "info", "串口已连接（" + (t.name === "webserial" ? "WebSerial" : "WebUSB CDC-ACM") +
          "），正在确认相机是否回话 …");
      /* 连上就验一次：dq 补丁表首地址，顺便看它现在是库存值还是已改过。
         这一步能在 1.5 秒内回答「链路到底通不通」，不必等到下发 48 秒后才发现。 */
      var PTR = 0x11c44ba70, STOCK = 0x0fa00fb0, PATCHED = 0x1e5b4000;
      var g = null;
      try { g = await dqQword(PTR, 1500); } catch (e){ log.err("dq 探测出错：" + e.message); }
      if (!g){
        await sleep(400);
        try { g = await dqQword(PTR, 1500); } catch (e){}
      }
      if (!g){
        log.err("相机不回答 dq（0x" + PTR.toString(16) + "）：链路已开但读不到任何值");
        say("serialMsg", "err",
            "串口打开了，但相机<b>不回话</b>（<code>dq</code> 无应答）。先别点安装——下发会变盲写。<br />" +
            "排查顺序：① 确认相机在服务模式（屏幕有「由连接的设备提供 USB 供电」）；" +
            "② 用任意串口终端 115200 8N1 手打 <code>dq 0</code>，看有没有 <code>地址: 值 值</code> 回一行；" +
            "③ 若终端也不回，说明是终端层（DTR/驱动/端口选错），不是本页的问题。");
      } else {
        var cur = g.lo >>> 0, tag = "未知";
        if (cur === STOCK) tag = "库存值（尚未打补丁）";
        else if (cur === PATCHED) tag = "已改成 scratch（补丁在位）";
        log.ok("链路正常：dq 0x" + PTR.toString(16) + " → 0x" + cur.toString(16).padStart(8, "0") + "（" + tag + "）");
        say("serialMsg", "ok",
            "串口已连接，相机回话正常。<br />菜单指针 0x" + PTR.toString(16) + " 当前 = <code>0x" +
            cur.toString(16).padStart(8, "0") + "</code>（" + tag + "）。选好下方方案后点「安装所选方案」。");
      }
    } catch (e){ say("serialMsg", "err", e.message); log.err(e.message); }
  };
  $("btnSerialDisconnect").onclick = async function(){
    await transportClose();
    await serialClose();
    say("serialMsg", "", "");
    try { refreshInstallButtons(); } catch (e){}
    log.info("串口已断开");
  };

  /* 按钮禁用时点击不会触发 onclick，用户只会看到「点了没反应」。
     在容器上兜一层，把真实原因说出来。 */
  (function(){
    var box = $("proMsg");
    if (!box) return;
    var wrap = (box.closest ? box.closest(".sec") : null) || box.parentNode;
    if (wrap && !wrap.__gateHooked){
      wrap.__gateHooked = 1;
      wrap.addEventListener("click", function(ev){
        var bt = ev.target && ev.target.closest ? ev.target.closest("button") : null;
        if (!bt || !bt.disabled) return;
        if (bt.id !== "btnInstallPlan" && bt.id !== "btnOneMode" && bt.id !== "btnMultiInstall") return;
        ev.preventDefault();
        var reason;
        if (!linkReady()) reason = "串口还没连上。先点上方「连接相机串口」。";
        else reason = modelGateReason();
        say("proMsg", "err", reason);
        log.err("下发被闸门拦下：" + reason);
        bt.classList.add("shake");
        setTimeout(function(){ bt.classList.remove("shake"); }, 600);
      }, true);
    }
  })();

  $("btnInstallPlan").onclick = async function(){
    var plan = selectedPlan();
    if (!plan){ say("proMsg", "err", "请先选一个方案（A / B / C）。"); return; }
    await runPack(plan.packs, plan.label, "proMsg",
      plan.k === "nr0"
        ? "已下发 0% 降噪 / 0% 锐化。这个方案不动菜单，装完即可直接拍。"
        : "已下发 " + plan.label + "。<b>拔掉 USB 线</b>，进「录制文件格式」应直接看到 ProRes，MOV 质量列表底部应看到 200M–800M All-Intra；若没变化，再切一次 PAL/NTSC 或录制格式强制刷新。",
      $("progBar"));
  };

  /* ---- 第 3 步：14 档拍摄模式（2.4K OG 因恶性 bug 已下架）---- */
  /* 包顺序有语义：S9_MENU 会切两个菜单指针，指针一旦指向 scratch，相机随时
     可能重读菜单表，所以整包里“指针切换”必须是最后一个动作 —— S9_MENU 永远
     排最后。改动这里必须同步 tools/mls9txt.py 的 PRESETS 与 tools/s9direct.py 的 PACKS。 */
  async function runPack(names, label, msgId, okText, bar){
    msgId = msgId || "modeMsg";
    /* 下发闸门：只认 modelVerified()，不要在这里再写一份比较。
       上一版这里是 camModel !== EXPECTED_MODEL 的硬比较，只在服务模式读到
       DSCD641 时才放行，把串口问到的 DC-S9 当成「机型不符」拒绝 —— 两种真身
       指的是同一台机器，判断必须收敛到同一个函数里。 */
    if (!modelVerified()){
      var camModel = "";
      try { camModel = window.__camModel || sessionStorage.getItem("camModel") || ""; } catch (e){}
      say(msgId, "err", "机型校验未通过（当前=" + (camModel || "未知") + "）。" + modelGateReason());
      log.err("runPack 拒绝下发：机型 " + (camModel || "未知") + " 未通过 modelVerified()");
      return;
    }
    try {
      var built = buildLines(names);
      say(msgId, "info", "合计 " + built.writes + " 条写入，预计 " + (built.writes / S9.cps).toFixed(0) +
        " 秒。全程串口直连下发，不落 SD 卡。");
      if (bar){ $("progWrap").classList.add("on"); bar.style.width = "0%"; }
      var res = await runLines(built, label, bar || null);
      if (bar){ bar.style.width = "100%"; setTimeout(function(){ $("progWrap").classList.remove("on"); }, 1200); }
      var vr = res && res.verify ? res.verify : null;
      if (vr && vr.error){
        say(msgId, "warn", "已下发 " + label + "，但读回校验通道出错：<code>" + vr.error +
            "</code>。以机内菜单是否出现新档位为准。");
      } else if (vr && vr.skipped){
        say(msgId, "info", "已下发 " + label + "。<b>未做读回校验</b>（" + vr.reason +
            "）。请按下面的机内步骤确认。");
      } else if (vr && vr.ok && vr.checked){
        say(msgId, "ok", "已下发 <b>" + label + "</b>，读回校验通过：" + vr.checked + " 个 qword 与期望一致。" +
            (okText ? " " + okText : ""));
      } else if (vr && vr.ok === false){
        say(msgId, "err", "已下发 " + label + "，但读回 <b>" + vr.bad.length + " 处不符</b>（第一处 0x" +
            hex9(vr.bad[0].a) + "）。可能串口链路丢命令，重跑一次；仍不符就断开重进服务模式。");
      } else {
        say(msgId, "ok", okText || ("已下发 " + label + "。"));
      }
    } catch (e){
      say(msgId, "err", e.message); log.err(e.message);
      if (bar) $("progWrap").classList.remove("on");
    }
  }

  $("btnOneMode").onclick = function(){
    var k = $("modeSel").value;
    if (!k) return;
    var sp = MODE_SPEC[k] || {};
    runPack([k], "拍摄模式 " + (sp.n || k), "modeMsg",
      "已下发 <b>" + (sp.n || k) + "</b>。机内先选 <code>" + (sp.menu || "对应原厂档位") +
      "</code>，再切到另一个画质档、切回目标档位一次，让传感器重读主 LUT 才生效。", null);
  };


  /* ---- 多档一并导入（一个帧率一档） ---- */
  function multiLabel(names){
    return names.length + " 档合并（" + names.map(function(k){ return (MODE_SPEC[k] || {}).n || k; }).join(" + ") + "）";
  }
  $("btnMultiAll").onclick = function(){
    Array.prototype.forEach.call($("multiList").querySelectorAll("input[type=checkbox]"), function(i){ i.checked = true; });
    updateMulti();
  };
  $("btnMultiNone").onclick = function(){
    Array.prototype.forEach.call($("multiList").querySelectorAll("input[type=checkbox]"), function(i){ i.checked = false; });
    MULTI_PENDING = null;
    updateMulti();
  };
  $("btnMultiExport").onclick = function(){
    var r = updateMulti();
    if (!r.names.length) return;
    try {
      var built = buildLines(r.names);
      var head = ["# S9 多档合并脚本（" + r.names.length + " 档）",
                  "# 生成 " + new Date().toISOString(),
                  "# 合并后 " + built.writes + " 条写入；同址以后出现者为准",
                  "# 档位: " + r.names.join(", "), ""];
      var body = built.lines.filter(function(l){ return /^(eq|ed) /.test(l); });
      var txt = head.concat(body).join("\r\n") + "\r\n";
      var blob = new Blob([txt], { type: "text/plain" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "S9_MULTI_" + r.names.length + "MODE.TXT";
      document.body.appendChild(a); a.click(); a.remove();
      say("multiMsg", "ok", "已导出 " + built.writes + " 条写入到 <code>" + a.download + "</code>。");
    } catch (e){ say("multiMsg", "err", e.message); }
  };
  $("btnMultiInstall").onclick = function(){
    var r = updateMulti();
    if (!r.names.length) return;
    var risky = r.an.conflicts.length || r.an.slotClash.length;
    if (risky && MULTI_PENDING !== r.names.join(",")){
      MULTI_PENDING = r.names.join(",");
      say("multiMsg", "warn", "存在同址冲突或同槽占用（见上方分析）。<b>再点一次「合并安装所选」</b> 将按勾选顺序覆盖下发。");
      return;
    }
    MULTI_PENDING = null;
    runPack(r.names, multiLabel(r.names), "multiMsg",
      "多档已下发：每个用到的原厂档位各切进去一次，让传感器重读主 LUT。", null);
  };

  $("btnVerify").onclick = async function(){
    try {
      var names = ["S9_0B", "S9_NR0", "S9_MENU"], expect = {}, i, j, m;
      for (i = 0; i < names.length; i++){
        m = S9.all[names[i]];
        for (j = 0; j < m.addr.length; j++) expect[m.addr[j]] = { val: m.val[j], mod: names[i] };
      }
      var keys = Object.keys(expect).map(Number).sort(function(a, b){ return a - b; });
      var built = buildLines(names);
      var map = foldExpects(built.lines.map(slotOf).filter(Boolean));
      var rows = [];
      if (!linkReady()){
        say("proMsg", "warn", "要先连接串口（第 2 步「连接相机串口」）才能读回核对。");
        return;
      }
      var vr = await verifyBySerial(map, function(i, n){
        if (i % 20 === 0) log.info("核对 " + i + "/" + n);
      });
      if (vr.dead){
        say("proMsg", "err", "<code>dq</code> 没有任何回传，一个值都没读到。请先用串口终端手打 <code>dq 0</code> 确认终端就绪。");
        return;
      }
      var modOf = {};
      for (i = 0; i < names.length; i++){
        m = S9.all[names[i]];
        for (j = 0; j < m.addr.length; j++) modOf[m.addr[j]] = names[i];
      }
      Object.keys(map).forEach(function(k){
        var qa = Number(k), bad = vr.bad.filter(function(b){ return b.a === qa; })[0];
        rows.push({ a: qa, got: bad ? ("lo=0x" + (bad.lo >>> 0).toString(16) + " hi=0x" + (bad.hi >>> 0).toString(16))
                                    : ("期望 0x" + (map[qa].lo.v >>> 0).toString(16)),
                    ok: !bad, mod: modOf[qa] || "-" });
      });
      vr.unreadable.forEach(function(a){
        rows.push({ a: a, got: "未读回", ok: null, mod: modOf[a] || "-" });
      });
      var okN = rows.filter(function(r){ return r.ok === true; }).length;
      var unknownN = rows.filter(function(r){ return r.ok === null; }).length;
      var h = "<table><thead><tr><th>地址</th><th>回读</th><th>判定</th><th>模块</th></tr></thead><tbody>";
      rows.slice(0, 60).forEach(function(r){
        h += "<tr><td class=\"mono\">0x" + hex16(r.a) + "</td><td class=\"mono\">" + (r.got || "无响应") +
             "</td><td>" + (r.ok === true ? "PATCHED" : r.ok === null ? "未校验" : "不符") +
             "</td><td class=\"mono\">" + r.mod + "</td></tr>";
      });
      say("proMsg", okN + unknownN === rows.length ? "ok" : "warn",
          "核对 " + rows.length + " 个 qword：" + okN + " 条读回一致" +
          (unknownN ? "，" + unknownN + " 条落在读回窗口外（需机内肉眼确认）" : "") +
          (rows.length - okN - unknownN ? "，" + (rows.length - okN - unknownN) + " 条不符" : "") + "。");
      $("logBox").insertAdjacentHTML("beforeend", h);
    } catch (e){ say("proMsg", "err", e.message); log.err(e.message); }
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

/* ---------------------------------------------------------------------------
 * 安卓套壳宿主（assets/native_serial.js 装的 NativeUsb）自检与心跳
 *
 * 为什么放在页面里而不是宿主里：
 *   - 宿主只能看到 WebView 活着（进程在、onPageFinished 到了），看不到页面的
 *     JS 是不是已经把桥装起来、把 DOM 建完。真机上"闪退"最常见的形态是
 *     进程还在但页面白屏——用户看到的就是黑一下就没了。
 *   - 页面自己最清楚走到了哪一步，所以由页面报给宿主，宿主写进 crash.log。
 *
 * 心跳：宿主 12s 没收到一次心跳就判定页面死了，会重建 WebView。
 * ------------------------------------------------------------------------- */
(function () {
  if (typeof window === "undefined") return;

  /* 时序：native_serial.js 是文档里靠后的 <script>，本文件（_app.js）在它之前执行。
     直接读 window.NativeUsb 会拿到 undefined，自检就会误报"没有桥"。
     所以第一次自检推迟到 load 之后（或 1.2s 兜底），并在 3 次内重试直到桥出现。 */
  var diagTries = 0;
  function runDiag() {
    diagTries++;
    var Usb = window.NativeUsb;
    if (!Usb) {
      if (diagTries < 6) { setTimeout(runDiag, 400); return; }
      return; // 桌面浏览器 / shim 没到，静默退出
    }

  /* 给宿主一个明确的"页面已就绪"标记，宿主用它做首帧自检。 */
  window.__s9Ready = true;

  try {
    var lines = [];
    lines.push("time=" + new Date().toISOString());
    lines.push("ua=" + navigator.userAgent);
    lines.push("href=" + location.href);
    lines.push("serialShim=" + !!(navigator.serial && navigator.serial.__androidBridge));
    lines.push("shimFlag=" + !!window.__s9SerialShim);
    lines.push("fallback=" + !!window.__serialFallback);
    lines.push("portsApi=" + (typeof (navigator.serial && navigator.serial.getPorts) === "function"));
    lines.push("domTitle=" + (document.title || ""));
    lines.push("bodyLen=" + (document.body ? document.body.innerHTML.length : -1));
    lines.push("installBtn=" + (document.getElementById("btnInstallPlan") ? "present" : "missing"));
    if (typeof Usb._diag === "function") Usb._diag(lines.join("\n"));
  } catch (e) {
    /* 自检本身失败绝不能影响页面 */
  }

  /* 心跳：3 秒一次，宿主只更新时间戳，不占主线程 */
  try {
    setInterval(function () {
      var U = window.NativeUsb;
      if (U && typeof U._alive === "function") U._alive();
    }, 3000);
  } catch (e) {}
  }

  if (document.readyState === "complete") setTimeout(runDiag, 0);
  else window.addEventListener("load", function () { setTimeout(runDiag, 0); });
  setTimeout(runDiag, 1200); // 兜底：某些 WebView 不派发 load
})();

/* ---------------------------------------------------------------------------
 * 渲染后端状态行（安卓套壳专用）
 *
 * 真机"闪退"的大头是 WebView 内核差异：厂商锁死的旧内核、provider 被停用、
 * 或者 Chrome 装了两份互相打架。这些宿主能探测到，但用户在页面上看不到。
 * 这里把宿主推过来的 window.__rendererInfo 画成一行灰字，附在体检表下面：
 * 报障时截图这一行就够了，不必连电脑看 logcat。
 * ------------------------------------------------------------------------- */
(function () {
  if (typeof window === "undefined") return;

  function render() {
    var info = window.__rendererInfo;
    if (!info) return;
    var host = document.getElementById("rendererLine");
    if (!host) {
      var bar = document.getElementById("gateBox") || document.getElementById("serialMsg");
      if (!bar || !bar.parentNode) return;
      host = document.createElement("div");
      host.id = "rendererLine";
      host.style.cssText = "font:11px/1.5 ui-monospace,Menlo,Consolas,monospace;"
        + "color:#6b7a8f;background:#0f151d;border:1px solid #1c2733;"
        + "border-radius:6px;padding:6px 8px;margin:8px 0;white-space:pre-wrap;word-break:break-all;";
      bar.parentNode.insertBefore(host, bar.nextSibling);
    }
    host.textContent = "渲染后端: " + (info.mode || "?")
      + " · " + (info.provider || "?")
      + " · Android " + (info.sdk || "?")
      + "\n机型: " + (info.device || "?");
  }

  window.__rendererHook = render;
  if (window.__rendererInfo) render();
  setTimeout(render, 500);
  setTimeout(render, 1500);
})();
