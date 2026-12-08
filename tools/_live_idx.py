
import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as base, mlprores as mp
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000
G=0x11CB9F000
c,p=mp._open_console('COM3'); mp._cmd(c,'',0.3)
raw=mp._dq_bytes(c,G,0x340)
live=struct.unpack('<%dI'%(0x340//4),raw)
diff=[]
for i in range(0x340//4):
    off=i*4
    sv=struct.unpack_from('<I',p06,G+off-P06B)[0]
    if live[i]!=sv:
        diff.append((off,live[i],sv))
print('index @+0x1C live=0x%08X stock=0x%08X'%(live[0x1C//4],struct.unpack_from('<I',p06,G+0x1C-P06B)[0]))
print('changed words: %d'%len(diff))
for off,l,s in diff[:40]:
    print('  +0x%03X live=0x%08X stock=0x%08X'%(off,l,s))
