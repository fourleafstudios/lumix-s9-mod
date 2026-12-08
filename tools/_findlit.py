
import sys
sys.path.insert(0,'tools')
import mlmode_s9 as base
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000; TARGET=0x11CB9F280
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
refs=[]
CH=0x400000
for cs in range(0,len(p06),CH):
    va0=P06B+cs
    for ins in md.disasm(p06[cs:cs+CH],va0):
        if ins.mnemonic=='ldr' and ',' in ins.op_str:
            ps=[x.strip() for x in ins.op_str.split(',')]
            if len(ps)==2 and ps[1].startswith('#'):
                try: imm=int(ps[1][1:],16)
                except:
                    try: imm=int(ps[1][1:])
                    except: continue
                if ins.address+imm==TARGET: refs.append(ins.address)
print('refs:',['0x%X'%a for a in refs])
for a in refs[:2]:
    print('--- ctx @0x%X ---'%a)
    for ins in md.disasm(p06[a-0x80-P06B:a+0xC0-P06B],a-0x80):
        print('  0x%X  %-7s %s'%(ins.address,ins.mnemonic,ins.op_str))
