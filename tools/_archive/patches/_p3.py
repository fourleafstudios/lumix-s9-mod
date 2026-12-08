# -*- coding: utf-8 -*-
import io
p='dist_web/_app.js'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')
old='''  ["btnMultiAll", "btnMultiNone", "btnMultiExport"].forEach(function(id){
    var e = $(id); if (e) e.disabled = !names.length && id === "btnMultiExport";
  });'''
new='''  ["btnMultiAll", "btnMultiNone"].forEach(function(id){
    var e = $(id); if (e) e.disabled = false;
  });
  var bE0 = $("btnMultiExport");
  if (bE0) bE0.disabled = !names.length;'''
assert old in t, 'anchor'
t=t.replace(old,new,1)
io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
print('patched')