# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _recover_422h.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
import marshal
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
C = marshal.loads(open(p,'rb').read()[16:]).co_consts
names=('UHD25','UHD50','C4K25','C4K50','FHD100','FHD120')
idx=[C.index(n) for n in names]
print('DESC_422_SUBA keys are 4 pool addrs:', [hex(x) for x in C[57:61]])
print()
tot=0
for i,nm in enumerate(names):
    end = idx[i+1] if i+1<len(names) else 66
    addrs=[v for v in C[idx[i]+1:end] if isinstance(v,int) and v>0x100000000]
    tot+=len(addrs)
    print(nm, len(addrs), [hex(a) for a in addrs][:2])
print('total desc', tot)