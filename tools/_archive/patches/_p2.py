# -*- coding: utf-8 -*-
import io
p='dist_web/_app.js'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')
if 'MULTI_PENDING' not in t:
    anchor='var WRITTEN = {};'
    assert t.count(anchor)==1
    t=t.replace(anchor, anchor+'\nvar MULTI_PENDING = null;   /* 多档合并的二次确认令牌 */',1)
t=t.replace('  var multiPending = null;\n','',1)
t=t.replace('multiPending','MULTI_PENDING')
old='  box.onchange = function(){ updateMulti(); };'
new='  box.onchange = function(){ MULTI_PENDING = null; updateMulti(); };\n  updateMulti();'
assert old in t
t=t.replace(old,new,1)
io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
print('app patched')