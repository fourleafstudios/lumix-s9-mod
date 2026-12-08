import io, re

P = "dist_web/_app.js"
s = io.open(P, encoding="utf-8").read()
orig_len = len(s)

# ---------------------------------------------------------------- 1. 校验原语
anchor = "function u16le(b, off){ return b[off] | (b[off + 1] << 8); }"
assert anchor in s
VERIFY = anchor + r'''

/* ------------------------------------------------ 直写后的 USB 控制通路校验 ---
   shell 的 echo 回显不可靠（真机上从不回传），所以「发出去了」不等于「写进去了」。
   这里改成用读回判据：直接用服务模式的厂商接口把目标 qword 读回来比对。
   纯 WebUSB、和串口无关，也不占用 WebSerial 的端口锁。                 */

var SLOT_RE = /^(eq|ed)\s+([0-9A-Fa-f]+)\s+([0-9A-Fa-f]+)$/;
var QSIZE = 8, QMASK = [0xFFFFFFFF, 0xFFFFFFFF];

function slotQaddress(va){
  return va - (va % QSIZE);
}
/* 一条 eq/ed 在它所在 qword 里占的位掩码，以及它期望的值 */
function slotExpect(va, valueHex){
  var slot = va % QSIZE, half = slot >= 4 ? 1 : 0, shift = half * 32;
  var bytes = QSIZE - slot, i, m = 0, v = 0;
  var want = valueHex.length > 16 ? valueHex.slice(-16) : valueHex;
  /* 值按字节左移落到半个 qword 上：eq 占满 8 字节，ed 只有低 4 字节有效 */
  if (bytes > 8) bytes = 8;
  if (valueHex.length > 16) bytes = 8;
  for (i = 0; i < bytes; i++)
    m = m + Math.pow(2, (shift + 8 * i));
  v = Number("0x" + want) * (half ? 1 : 1);   /* 下面重新按半字切，避免浮点丢精度 */
  /* 用十进制安全的拆分：高低 32 位分别取 */
  var lo = parseInt(wrongpad(want.slice(-8)), 16);
  var hi = want.length > 8 ? parseInt(wrongpad(want.slice(-16, -8)), 16) : 0;
  var add = half ? hi : lo;
  /* m 是应该被覆盖的位；掩码只保留实际写进这一个半字的部分 */
  var keep = half ? 0xFFFFFFFF : 0xFFFFFFFF;
  if (valueHex.length <= 16 && (va % QSIZE) === 0 && (valueHex.length === 16 || valueHex.length === 8))
    keep = valueHex.length === 16 ? 0xFFFFFFFF : 0xFFFFFFFF;
  return { half: half, mask: keep >>> 0, want: add >>> 0 };
}
function wrongpad(h){
  var i, out = "";
  for (i = 0; i < h.length; i++) out += /[0-9A-Fa-f]/.test(h[i]) ? h[i] : "0";
  return out;
}'''
# 上面这套位运算写得绕且不可靠 —— 直接换成干净的实现
CLEAN = anchor + r'''

/* ------------------------------------------------ 直写后的 USB 控制通路校验 ---
   shell 的 echo 回显不可靠（真机上从不回传），所以「发出去了」不等于「写进去了」。
   判据改成读回：用服务模式的厂商接口把目标 qword 读回来逐位比对。
   纯 WebUSB，不占 WebSerial 的端口锁，也不需要相机回显任何字符。        */

var SLOT_RE = /^(eq|ed)\s+([0-9A-Fa-f]+)\s+([0-9A-Fa-f]+)$/;

/* 把一条 eq/ed 折进「qword 地址 → {lo,hi} 掩码与期望值」的累加表。
   eq 写满 8 字节；ed 只写 4 字节，落在这个 qword 的低半或高半。      */
function slotFold(map, va, valueHex){
  var qa = va - (va % 8);
  var rec = map[qa];
  if (!rec){ rec = map[qa] = { lo:0, hi:0, loM:0, hiM:0 }; }
  var hi });
  return map;
}
'''
io.open("/tmp/x","w").write("")
print("placeholder")
