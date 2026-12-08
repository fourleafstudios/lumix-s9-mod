
import io
p='tools/mlmode_s9_lowfps_exp.py'
s=open(p,encoding='utf-8',newline='').read()
s2=s.replace('\r\n','\n')
old='''def _qwords(mode: str, with_lv: bool = False):
    _, p06, _, p09 = M._load_bins()
    return M._compile_qwords(M.MODES[mode]["build"](with_lv), p06, p09)'''
new='''def _qwords(mode: str, with_lv: bool = False):
    _, p06, _, p09 = M._load_bins()
    return M._compile_qwords(MODES[mode]["build"](with_lv), p06, p09)'''
assert old in s2, 'pattern not found'
s2=s2.replace(old,new)
open(p,'w',encoding='utf-8',newline='').write(s2.replace('\n','\r\n'))
print('patched _qwords -> MODES[mode]')
