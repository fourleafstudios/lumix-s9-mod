
import io,re,json
def rd(p):
    return open(p,'rb').read().decode('utf-8').replace('\r\n','\n')
def wr(p,s):
    open(p,'wb').write(s.replace('\n','\r\n').encode('utf-8'))

# ---------- mlmood.py ----------
p='tools/mlmood.py'; s=rd(p)
old='    print("=== lumix-s9-mod 能力清单 (14 档 / 5 大方向：13 真机 PASS + 1 待实拍) ===")'
new='    print("=== lumix-s9-mod 能力清单 (%d 档 / 6 大方向：%d 真机 PASS + 1 待实拍) ===" % (len(VERIFIED_STAGES), len(VERIFIED_STAGES)-1))'
assert old in s; s=s.replace(old,new)

entry='''    "X422_4K_OG_50p": {
        "track": "Track X4 · H.264 10-bit 4:2:2（编码器标准几何）",
        "desc": "4K Open Gate 变形宽银幕 4:2:2：编码器保持原厂 UHD50 3840x2160，传感器 5952x3968(3:2) 裁切压入 16:9，回放纵向压扁",
        "evidence": "P1057915: H.264 High 4:2:2 3840x2160 yuv422p10le 50.000p 199.5 Mbps 480帧/9.6s；-aspect 3:2 remux 后 SAR 27:32 / DAR 3:2",
        "menu": "MOV · 4K (3840x2160) 50p · H.264 10-bit 4:2:2 · 200M，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9_422_exp.py"), "install", "x422_4k_og_50p", "--force"],
        "status":  [PY, str(HERE / "mlmode_s9_422_exp.py"), "status", "x422_4k_og_50p"],
        "restore": [PY, str(HERE / "mlmode_s9_422_exp.py"), "restore", "x422_4k_og_50p"],
        "is_mode": True,
    },
'''
i=s.index('    "S13_2kog_60p": {')
m=re.search(r'\n    \},\n\}\n', s[i:])
assert m, 'no dict end'
j=i+m.start()+len('\n    },\n')-len('\n')
# insert before the final '}' closing dict: position of '\n}' is i+m.start()+len('\n    },\n')
ins=i+m.start()+len('\n    },\n')
s=s[:ins]+entry+s[ins:]

old2='''        print("\\n=== [探索版 · 未实测] H.264 4:2:2 编码路径 (%d 档) ==="
              % len(x422.EXPERIMENTAL_MODES))'''
new2='''        _v422 = [k for k in VERIFIED_STAGES if k.startswith("x422")]
        print("\\n=== [探索版 · 未实测] H.264 4:2:2 编码路径 (%d 档未测，另有 %d 档已 PASS) ==="
              % (len(x422.EXPERIMENTAL_MODES) - len(_v422), len(_v422)))'''
assert old2 in s, 'header2 missing'; s=s.replace(old2,new2)
old3='        for mid in sorted(x422.EXPERIMENTAL_MODES):\n            print(f"\\n  [{mid}]")\n            print(f"      说明: {x422.EXPERIMENTAL_MODES[mid][\'title\']}")'
new3='        for mid in sorted(x422.EXPERIMENTAL_MODES):\n            if mid in _v422:\n                continue\n            print(f"\\n  [{mid}]")\n            print(f"      说明: {x422.EXPERIMENTAL_MODES[mid][\'title\']}")'
assert old3 in s, 'loop missing'; s=s.replace(old3,new3)
wr(p,s); print('mlmood patched')

# ---------- mlmode_s9_422_exp.py : add status ----------
p2='tools/mlmode_s9_422_exp.py'; t=rd(p2)
if 'def cmd_status(' not in t:
    anchor='def cmd_restore(args):'
    status_fn='''def cmd_status(args):
    """对比真机与某 422 档的期望写入：PATCHED / STOCK / OTHER 计数。"""
    _, p06, _, p09 = base._load_bins()
    info = EXPERIMENTAL_MODES[args.mode]
    _set_bps(args.mode)
    ops = info["build"](False)
    qwords = base._compile_qwords(ops, p06, p09)
    c, port = mp._open_console(args.port)
    try:
        base._check_camera(c, port)
        pat = stk = oth = 0
        mism = []
        for qva, stock, patch_v, is_scr in qwords:
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur == patch_v:
                pat += 1
            elif cur == stock:
                stk += 1
            else:
                oth += 1
                if len(mism) < 8:
                    mism.append((qva, cur, patch_v, stock))
        print("[%s] EXP422 '%s' status: PATCHED %d / STOCK %d / OTHER %d (of %d)"
              % (port, args.mode, pat, stk, oth, len(qwords)))
        for qva, cur, pv, sv in mism:
            print("  OTHER 0x%x live=0x%016x expect_patch=0x%016x stock=0x%016x" % (qva, cur, pv, sv))
        return 0 if oth == 0 else 1
    finally:
        try:
            c.close()
        except Exception:
            pass


'''
    assert anchor in t; t=t.replace(anchor, status_fn+anchor,1)
    oldp='    p = sub.add_parser("restore")\n    p.add_argument("mode")'
    newp='    p = sub.add_parser("status")\n    p.add_argument("mode")\n    p.add_argument("--port", default=None)\n    p.add_argument("--with-lv", action="store_true")\n    p.set_defaults(fn=cmd_status)\n    p = sub.add_parser("restore")\n    p.add_argument("mode")'
    assert oldp in t, 'restore parser anchor missing'
    t=t.replace(oldp,newp,1)
    wr(p2,t); print('422 status cmd added')
else:
    print('422 status already present')

# ---------- xlsx ----------
import openpyxl
xp='data/LUMIX_S9_关键能力总表.xlsx'
wb=openpyxl.load_workbook(xp)
ws=wb['关键能力总表']
last=[c.value for c in ws[ws.max_row]]
if not any((ws.cell(row=r,column=1).value=='X422_4K_OG_50p') for r in range(4,ws.max_row+1)):
    ws.append(['X422_4K_OG_50p','Track X4 · H.264 10-bit 4:2:2','x422_4k_og_50p',
               '3840×2160 @50p（3:2 传感器裁切压入 16:9，回放纵向压扁）','H.264 High 4:2:2 10-bit',199.5,'PASS'])
ws2=wb['阶段明细']
if not any((ws2.cell(row=r,column=1).value=='X422_4K_OG_50p') for r in range(2,ws2.max_row+1)):
    ws2.append(['X422_4K_OG_50p','tools/mlmode_s9_422_exp.py','编码器保持 UHD50 3840x2160 原厂几何；只改 5952x3968 裁切与 51 条 H.264 4:2:2 兄弟 DESC（整槽全量）',
                414.7,'3840×2160，SAR 1:1（remux -aspect 3:2 -> 27:32）','105_PANA/P1057915.MOV（h264 High 4:2:2 yuv422p10le 50p 199.5Mbps 9.6s）'])
wb.save(xp); print('xlsx updated')
