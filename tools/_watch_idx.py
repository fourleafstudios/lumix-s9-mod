
import sys,struct,time
sys.path.insert(0,'tools')
import mlmode_s9 as base, mlprores as mp
c,p=mp._open_console('COM3'); mp._cmd(c,'',0.2)
G=0x11CB9F000; N=0x340//4
prev=None
out=open('data/_idx_trace.txt','w')
t0=time.time()
while time.time()-t0<95:
    raw=mp._dq_bytes(c,G,0x340)
    cur=struct.unpack('<%dI'%N,raw)
    if prev is None:
        out.write('t=%.1f BASE %s\n'%(time.time()-t0,' '.join('%X'%x for x in cur[:8])))
    else:
        ch=[(i*4,prev[i],cur[i]) for i in range(N) if prev[i]!=cur[i]]
        if ch:
            out.write('t=%.1f '%(time.time()-t0)+' '.join('+0x%X:0x%X->0x%X'%(o,a,b) for o,a,b in ch)+'\n')
    prev=cur; out.flush(); time.sleep(0.25)
out.close()
print('done')
