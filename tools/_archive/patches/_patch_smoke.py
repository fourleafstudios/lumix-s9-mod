# -*- coding: utf-8 -*-
import io
p='_dom_smoke2.js'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')
old='  ck("S4 模式下拉已填充", els.modeSel && els.modeSel.children.length === 14,'
new='  ck("S4 模式下拉已填充", els.modeSel && els.modeSel.children.length === 15,'
assert old in t
t=t.replace(old,new,1)
anchor='  var cards = els.planGrid.children || [];'
add=('''  ck("S7 多档列表已渲染", /multi-slot/.test(String(els.multiList.innerHTML || "")),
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
''')
assert t.count(anchor)==1
t=t.replace(anchor, add+anchor,1)
io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
print('smoke patched')