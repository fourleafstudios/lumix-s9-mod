# -*- coding: utf-8 -*-
import io
def rw(p, fn):
    s = io.open(p, encoding='utf-8', newline='').read()
    crlf = '\r\n' in s
    t = s.replace('\r\n','\n')
    t2 = fn(t)
    if t2 == t:
        print('NOCHANGE', p); return
    io.open(p,'w',encoding='utf-8',newline='').write(t2.replace('\n','\r\n') if crlf else t2)
    print('PATCHED', p)

MULTI_BODY = '''  <div class="multi-box">
    <div class="inl">
      <span>多档一并导入：</span>
      <button id="btnMultiAll" disabled>全选</button>
      <button id="btnMultiNone" disabled>清空</button>
      <button id="btnMultiInstall" class="primary" disabled>合并安装所选</button>
      <button id="btnMultiExport" disabled>导出合并 .TXT</button>
    </div>
    <p class="hint">一个帧率一档：勾选多个档位后一次下发。同一地址被多档写入时<b>后勾选的覆盖先勾选的</b>；同一原厂菜单槽只能留一档。点安装前会先做地址级冲突分析。</p>
    <div id="multiList"></div>
    <div id="multiInfo"></div>
    <div id="multiMsg"></div>
  </div>
'''

def patch_index_body(t):
    anchor = '''  <div id="modeInfo"></div>
  <div id="modeMsg"></div>'''
    if 'multiList' in t:
        return t
    assert t.count(anchor) == 1, t.count(anchor)
    return t.replace(anchor, '  <div id="modeInfo"></div>\n' + MULTI_BODY + '  <div id="modeMsg"></div>', 1)
rw('dist_web/index.html', patch_index_body)

def patch_body_file(t):
    anchor = '''    <button id="btnOneMode" disabled>装这一档</button>
  </div>'''
    if 'multiList' in t:
        return t
    assert t.count(anchor) == 1, t.count(anchor)
    return t.replace(anchor, anchor + '\n' + MULTI_BODY, 1)
rw('dist_web/_body.html', patch_body_file)

CSS = '''
/* 多档一并导入 */
.multi-box{margin-top:14px;border-top:1px dashed var(--line);padding-top:12px}
.multi-slot{margin-top:10px}
.multi-slot-h{font-size:11.5px;color:var(--dim);margin:8px 0 2px}
#multiList .chip{cursor:pointer;display:inline-flex;align-items:center;gap:6px;background:#0f1420}
#multiList .chip span{color:var(--dim);font-size:11px}
#multiList .chip.on{border-color:var(--blue);color:#cfe3ff;background:#101c2e}
#multiList .chip input{margin:0}
'''

def add_css(t):
    if 'multi-box' in t:
        return t
    return t.rstrip('\n') + '\n' + CSS
rw('dist_web/_style.css', add_css)

def add_css_inline(t):
    if 'multi-box' in t:
        return t
    i = t.find('</style>')
    assert i > 0
    return t[:i] + CSS + t[i:]
rw('dist_web/index.html', add_css_inline)

JS_HELPERS = r'''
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
  box.onchange = function(){ updateMulti(); };
}
function updateMulti(){
  var names = multiSelected(), an = analyzeMulti(names);
  var info = $("multiInfo");
  if (info) info.innerHTML = multiInfoHtml(names, an);
  var link = linkReady();
  ["btnMultiAll", "btnMultiNone", "btnMultiExport"].forEach(function(id){
    var e = $(id); if (e) e.disabled = !names.length && id === "btnMultiExport";
  });
  var bI = $("btnMultiInstall");
  if (bI) bI.disabled = !(link && names.length);
  return { names: names, an: an };
}
'''

def add_helpers(t):
    if 'function renderMultiList' in t:
        return t
    anchor = 'function logBind(){'
    assert t.count(anchor) == 1
    return t.replace(anchor, JS_HELPERS + '\n' + anchor, 1)
rw('dist_web/_app.js', add_helpers)

def add_render_call(t):
    if 'renderMultiList();' in t:
        return t
    anchor = '  renderPlans();\n  renderModes();\n'
    assert t.count(anchor) == 1, t.count(anchor)
    return t.replace(anchor, anchor + '  renderMultiList();\n', 1)
rw('dist_web/_app.js', add_render_call)

def add_enable(t):
    old = '["btnInstallPlan", "btnVerify", "btnOneMode"]'
    new = '["btnInstallPlan", "btnVerify", "btnOneMode", "btnMultiAll", "btnMultiNone"]'
    assert t.count(old) == 1
    return t.replace(old, new, 1)
rw('dist_web/_app.js', add_enable)

HANDLERS = r'''
  /* ---- 多档一并导入（一个帧率一档） ---- */
  var multiPending = null;
  function multiLabel(names){
    return names.length + " 档合并（" + names.map(function(k){ return (MODE_SPEC[k] || {}).n || k; }).join(" + ") + "）";
  }
  $("btnMultiAll").onclick = function(){
    Array.prototype.forEach.call($("multiList").querySelectorAll("input[type=checkbox]"), function(i){ i.checked = true; });
    updateMulti();
  };
  $("btnMultiNone").onclick = function(){
    Array.prototype.forEach.call($("multiList").querySelectorAll("input[type=checkbox]"), function(i){ i.checked = false; });
    multiPending = null;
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
    if (risky && multiPending !== r.names.join(",")){
      multiPending = r.names.join(",");
      say("multiMsg", "warn", "存在同址冲突或同槽占用（见上方分析）。<b>再点一次「合并安装所选」</b> 将按勾选顺序覆盖下发。");
      return;
    }
    multiPending = null;
    runPack(r.names, multiLabel(r.names), "multiMsg",
      "多档已下发：每个用到的原厂档位各切进去一次，让传感器重读主 LUT。", null);
  };
'''

def add_handlers(t):
    if 'btnMultiInstall").onclick' in t:
        return t
    anchor = '''  $("btnVerify").onclick = async function(){'''
    assert t.count(anchor) == 1
    return t.replace(anchor, HANDLERS + '\n' + anchor, 1)
rw('dist_web/_app.js', add_handlers)

import py_compile, subprocess
print(subprocess.run(['node','--check','dist_web/_app.js'],capture_output=True,text=True).returncode)
