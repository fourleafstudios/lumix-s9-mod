
import os,struct
b=open(os.environ['P09_PATH'],'rb').read()
off=0x5D37F0
for base in (0x11F000000,0x11F000000+0x0,0x11E000000,0x11C000000,0x100000000,0x11F600000):
    va=base+off; pat=struct.pack('<Q',va)
    hits=[]; st=0
    while True:
        i=b.find(pat,st)
        if i<0: break
        hits.append(i); st=i+1
        if len(hits)>5: break
    if hits: print('base',hex(base),'va',hex(va),'refs',[hex(h) for h in hits])
# also brute: search for any u64 whose low 32 bits equal (off & 0xffffffff)
pat=struct.pack('<I',off)
hits=[];st=0
while True:
    i=b.find(pat,st)
    if i<0: break
    hi=b[i+4:i+8]
    if hi in (b'\x01\x00\x00\x00',):
        hits.append((hex(i),hex(struct.unpack('<Q',b[i:i+8])[0])))
    st=i+1
    if len(hits)>10: break
print('low32 matches:',hits)
