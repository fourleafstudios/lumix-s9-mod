
import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as base
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000
LUT=0x11E3CD960
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM); md.detail=True
start=0x11CB9E800; end=0x11CB9F2C0
code=p06[start-P06B:end-P06B]
# track adrp+add/ldr to LUT
regs={}
hits=[]
for ins in md.disasm(code,start):
    op=ins.op_str
    if ins.mnemonic=='adrp':
        try:
            r,d=op.split(', ')
            regs[r]=int(d,16)
        except: pass
    elif ins.mnemonic in ('add','ldr','str') and ',' in op:
        parts=[p.strip() for p in op.split(',')]
        if len(parts)>=3 and parts[2].startswith('#'):
            try:
                imm=int(parts[2][1:],16)
            except: 
                try: imm=int(parts[2][1:])
                except: imm=None
            if imm is not None and parts[1] in regs:
                va=regs[parts[1]]+imm
                if abs(va-LUT)<0x2000:
                    hits.append((ins.address,ins.mnemonic,op,va))
for h in hits[:20]:
    print('0x%X  %s %s   ->0x%X'%h)
print('--- raw disasm of window containing hits ---')
if hits:
    a=hits[0][0]
    s=a-0x120; e=a+0x180
    for ins in md.disasm(p06[s-P06B:e-P06B],s):
        mark='  <<<' if any(abs(ins.address-h[0])<4 for h in hits) else ''
        print('0x%X  %-8s %s%s'%(ins.address,ins.mnemonic,ins.op_str,mark))
