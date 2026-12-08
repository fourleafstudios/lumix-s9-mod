# -*- coding: utf-8 -*-
import io
p='dist_web/index.html'
s=io.open(p,encoding='utf-8',newline='').read()
if '#multiList .chip' in s:
    print('inline css present')
else:
    css=io.open('dist_web/_style.css',encoding='utf-8',newline='').read()
    i=css.find('/* 多档一并导入 */')
    assert i>0, 'css block missing'
    block=css[i:]
    j=s.find('</style>')
    s=s[:j]+block+s[j:]
    io.open(p,'w',encoding='utf-8',newline='').write(s)
    print('inline css added')