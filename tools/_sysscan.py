
import sys,struct,re
sys.path.insert(0,'tools')
import mlmode_s9 as base
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000
LUT=0x11E3CD960
def f32(buf,val,lim=20):
    pat=struct.pack('<I',val&0xffffffff); out=[];i=0
    while len(out)<lim:
        j=buf.find(pat,i)
        if j<0:break
        out.append(j);i=j+1
    return out
print('u32 low-half hits P06:',['0x%X'%(P06B+o) for o in f32(p06,LUT)])
print('u32 low-half hits P09:',['0x%X'%o for o in f32(p09,LUT)])
try:
    import capstone
    print('capstone',capstone.__version__)
except Exception as e:
    print('no capstone:',e)
print('--- P06 code window around literal 0x11CB9F280 ---')
o=0x11CB9F280-P06B
w=p06[o-0x120:o+0x40]
print(w.hex())
print('--- P09 4:2:2 strings ---')
c=0
for m in re.finditer(rb'4:2:2',p09):
    oo=m.start(); print('0x%X'%oo, p09[max(0,oo-48):oo+14].replace(b'\x00',b'|').decode('latin1')); c+=1
    if c>=25: break
print('total 422 hits p09',len(re.findall(rb'4:2:2',p09)))
print('--- P06 4:2:2 strings ---')
for m in list(re.finditer(rb'4:2:2',p06))[:8]:
    oo=m.start(); print('0x%X'%(P06B+oo), p06[max(0,oo-36):oo+12].replace(b'\x00',b'|').decode('latin1'))
