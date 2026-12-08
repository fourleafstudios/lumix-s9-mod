
import os,struct
b=open(os.environ['P09_PATH'],'rb').read()
# assume VA = 0x1F0000000 + fileoff (test)
for off in (0x5D37F0,0x5D37E0,0x5D37D0):
    va=0x1F0000000+off
    pat=struct.pack('<Q',va)
    hits=[]; st=0
    while True:
        i=b.find(pat,st)
        if i<0: break
        hits.append(i); st=i+1
        if len(hits)>8: break
    print(hex(off),hex(va),'refs',[hex(h) for h in hits])
