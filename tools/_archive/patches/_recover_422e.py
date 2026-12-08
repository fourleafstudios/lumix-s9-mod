# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _recover_422e.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
# 合并进正式工具（tools/hfr120_exp_suite.py / tools/mls9txt.py /
# tools/mlmode_s9_422_exp.py / tools/mlmode_s9_lowfps_exp.py）。
#
# 现状：
#   - 目标文件已经是打过补丁后的版本；
#   - 再次运行本脚本会因 old_string 找不到而崩溃，
#     或在已修文件上重复插入，产生"看起来跑通了"的假成功。
#
# 如需回溯当时改了什么：用 git log/git show 看 tools/ 下的正式文件，
# 不要执行本脚本。仅作为历史记录保留，供考古与责任追溯。
# ============================================================
import marshal, json
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
code = marshal.loads(open(p,'rb').read()[16:])
C = code.co_consts
names = ('UHD25','UHD50','C4K25','C4K50','FHD100','FHD120')
idx = [C.index(n) for n in names]
print('name idx', idx)
runs = {}
for i, nm in enumerate(names):
    start = idx[i] + 1
    end = idx[i+1] if i+1 < len(names) else 66
    vals = C[start:end]
    addrs = [v for v in vals if isinstance(v, int)]
    runs[nm] = addrs
    print(nm, 'n=', len(addrs))
print()
for i, nm in enumerate(names):
    t = C[66+i]
    members = t[2]
    print(nm, 'tuple w/h', t[0], t[1], 'members', len(members))
    print('   addrs match?', sorted(m[0] for m in members) == sorted(runs[nm]))
    print('   first', [(hex(m[0]), m[1], m[2], m[3], m[4]) for m in members[:3]])