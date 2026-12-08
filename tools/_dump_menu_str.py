
import sys
sys.path.insert(0,'tools')
import mlmode_s9 as M
_p,p06,_q,p09=M._load_bins()
BASE_P9=None
def ctx(buf,pat,n=60):
    out=[];i=0
    while True:
        j=buf.find(pat,i)
        if j<0: break
        seg=buf[max(0,j-n):j+n]
        try: s=seg.decode('latin-1')
        except: s=repr(seg)
        out.append((j,s))
        i=j+1
    return out
for pat in (b'4:2:2',b'4:2:0',b'H.264',b'HEVC'):
    print('==== ',pat)
    for j,s in ctx(p09,pat,70)[:6]:
        print('  @%08x'%j, repr(s))
