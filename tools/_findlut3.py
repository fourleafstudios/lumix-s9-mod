
import sys
sys.path.insert(0,'tools')
import mlmode_s9 as base
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000; T=0x11CB9F280
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
refs=[]
CH=0x200000
for cs in range(0,len(p06),CH):
    adrp={}
    for ins in md.disasm(p06[cs:cs+CH],P06B+cs):
        m=ins.mnemonic
        if m=='adrp':
            try:
                r,d=ins.op_str.split(', '); adrp[r]=int(d,16)
            except: pass
        elif m in ('add','ldr','str'):
            ps=[x.strip() for x in ins.op_str.split(',')]
            if len(ps)==3 and ps[1] in adrp and ps[2].startswith('#'):
                try: imm=int(ps[2][1:],16)
                except:
                    try: imm=int(ps[2][1:])
                    except: continue
                if adrp[ps[1]]+imm==T:
                    refs.append((ins.address,m,ins.op_str))
print('refs to literal addr:',[('0x%X'%a,m,o) for a,m,o in refs])
for a,m,o in refs[:2]:
    print('--- ctx @0x%X ---'%a)
    for ins in md.disasm(p06[a-0xC0-P06B:a+0x160-P06B],a-0xC0):
        print('  0x%X  %-7s %s'%(ins.address,ins.mnemonic,ins.op_str))
