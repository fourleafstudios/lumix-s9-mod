
p='tools/mlmode_s9_422_exp.py'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')

helper='''def _set_bps(mode: str):
    """按档位设置目标码率覆盖（写入 DESC +0x2C/+0x30）。"""
    global _FORCE_BPS
    _FORCE_BPS = MODE_BPS.get(mode)


def cmd_install(args):'''
s=s.replace('def cmd_install(args):', helper, 1)

s=s.replace('''    info = EXPERIMENTAL_MODES[args.mode]
    ops = info["build"](args.with_lv)''','''    info = EXPERIMENTAL_MODES[args.mode]
    _set_bps(args.mode)
    ops = info["build"](args.with_lv)''')
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('wired _set_bps into', s.count('_set_bps(args.mode)'), 'call sites')
