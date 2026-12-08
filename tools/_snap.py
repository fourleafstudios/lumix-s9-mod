
import sys,time,os
sys.path.insert(0,'tools')
import mlmode_s9 as base, mlprores as mp
c,p=mp._open_console('COM3'); mp._cmd(c,'',0.2)
LO=int(sys.argv[1],16); HI=int(sys.argv[2],16); out=sys.argv[3]
t0=time.time(); data=mp._dq_bytes(c,LO,HI-LO); dt=time.time()-t0
open(out,'wb').write(data)
print('read 0x%X bytes in %.1fs (%.1f KB/s) -> %s'%(len(data),dt,len(data)/1024/dt,out))
