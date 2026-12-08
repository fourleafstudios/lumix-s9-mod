# -*- coding: utf-8 -*-
import io
p='dist_web/_app.js'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')
t=t.replace('第 3 步：14 档命名','第 3 步：15 档命名',1)
anchor='''  "cs6k_25p":       { n:"6K CS 2.37:1 24–30p 200m",       out:"5952×2512 @24 / 25 / 30p",         menu:"MOV · 6K 25 / 24 / 29.97p",         note:"25p 需 PAL（NTSC 为 29.97/23.98）" }'''
row=anchor+''',
  "x422_4k_og_50p": { n:"4K OG 3:2 变形 4:2:2 50p 200m",  out:"3840×2160 @50p（DAR 3:2 需 remux）", menu:"MOV · 4K 50p（H.264 10-bit 4:2:2）", note:"H.264 10-bit 4:2:2 / yuv422p10le；3:2 取景压扁属预期" }'''
assert t.count(anchor)==1, t.count(anchor)
t=t.replace(anchor,row,1)
io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
print('app.js MODE_SPEC +1')