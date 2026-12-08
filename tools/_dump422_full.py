
import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as M,_422_tables as T
_p,p06,_q,p09=M._load_bins(); BASE=0x11C336000
def rd(va): return struct.unpack('<24I',p06[va-BASE:va-BASE+0x60])
for run in ('UHD50','FHD100'):
    print('===',run)
    for d in sorted(T.DESC_422_RUN.get(run,[]))[:0] or sorted([k for k,v in T.DESC_422_RUN.items() if v==run]):
        v=rd(d)
        print(' 0x%010X w=%4d h=%4d f0C=%2d f10=%2d f14=%2d f18=%2d f1C=%3d f20=%2d f24=%d f28=%d f2C=%d f30=%d f34=%d f38=%d f3C=%d f40=%d f44=%d f48=%d f4C=%d f50=%d f54=%d f58=%d f5C=%d'%(d,v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],v[9],v[10],v[11],v[12],v[13],v[14],v[15],v[16],v[17],v[18],v[19],v[20],v[21],v[22],v[23]))
