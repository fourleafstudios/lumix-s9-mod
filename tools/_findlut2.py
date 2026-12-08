
import sys
sys.path.insert(0,'tools')
import mlmode_s9 as base
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000; LO=0x11E3CD960; HI=0x11E3CDB00
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
refs=[]
CH=0x200000
for cs in range(0,len(p06),CH):
    va0=P06B+cs
    adrp={}
    for ins in md.disasm(p06[cs:cs+CH],va0):
        m=ins.mnemonic
        if m=='adrp':
            try:
                r,d=ins.op_str.split(', '); adrp[r]=int(d,16)
            except: pass
        elif m in ('add','ldr','str','ldrb','ldrh','ldrsw','strb','strh'):
            ps=[x.strip() for x in ins.op_str.split(',')]
            if len(ps)==3 and ps[1] in adrp and ps[2].startswith('#'):
                try: imm=int(ps[2][1:],16)
                except:
                    try: imm=int(ps[2][1:])
                    except: continue
                va=adrp[ps[1]]+imm
                if LO<=va<HI: refs.append((ins.address,m,ins.op_str,va))
print('n refs',len(refs))
for x in refs[:15]: print('0x%X %s %s ->0x%X'%x)
if refs:
    a=refs[0][0]
    print('--- ctx ---')
    for ins in md.disasm(p06[a-0xA0-P06B:a+0x140-P06B],a-0xA0):
        print('  0x%X  %-7s %s'%(ins.address,ins.mnemonic,ins.op_str))
