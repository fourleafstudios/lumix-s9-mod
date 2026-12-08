# -*- coding: utf-8 -*-
p='README.md'
s=open(p,encoding='utf-8').read()
BT=chr(96)
reps=[]
reps.append(('## 一、本日真机验证通过成果总览（13/13 真机 PASS + 1 档待实拍）',
             '## 一、本日真机验证通过成果总览（14 档真机 PASS + 1 档待实拍）'))
reps.append(('│   └── 05_已验证边界与不可行结论.md            # LV 热写 / OG 100-120p 复盘 / ProRes RAW / CDNG 证伪记录',
             '│   ├── 05_已验证边界与不可行结论.md            # LV 热写 / OG 100-120p 复盘 / ProRes RAW / CDNG 证伪记录\n│   └── 23_实验记录_成功·失败·挂起.md           # 成功/失败/挂起三段台账（自动生成，二次开发必读）'))
reps.append(('├── tools/mlmood.py                              # 统一总控 CLI（13 档已验证 PASS + 1 档待实拍）',
             '├── tools/mlmood.py                              # 统一总控 CLI（14 档已验证 PASS + 1 档待实拍）'))
for a,b in reps:
    if a in s:
        s=s.replace(a,b,1); print('OK', a[:32])
    else:
        print('MISS', a[:40])
anchor='### 本日同步证伪的边界结论'
i=s.find(anchor)
if i>0 and '23_实验记录' not in s[:i]:
    j=s.find('\n', i)+1
    add=('\n> 成功 / 失败 / 挂起的三段完整台账见 [' + BT + 'docs/23_实验记录_成功·失败·挂起.md' + BT + '](docs/23_实验记录_成功·失败·挂起.md)：§1 可交付档位、§2 逐档判死的负向边界与根因、§3 未上机的挂起候选池。\n')
    s=s[:j]+add+s[j:]
    print('pointer added')
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
print('done')
