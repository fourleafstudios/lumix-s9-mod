
import sys, os, struct
sys.path.insert(0,'tools')
import mlmode_s9 as M
_p6p,p06,_p9p,p09 = M._load_bins()
BASE=0x11C336000
def rd(va,n=64):
    off=va-BASE
    return p06[off:off+n]
# H.264 stock records found earlier at 0x11D550xxx / 0x11D551xxx; HEVC DESC at 0x11D55Dxxx
sample_h264=[0x11D5509C0,0x11D550C00,0x11D551000]
sample_hev=[0x11D55E2E0,0x11D560680,0x11D55D8A0]
def show(va,tag):
    b=rd(va,0x60)
    if len(b)<0x60: print(tag,hex(va),'OOR'); return
    vals=struct.unpack('<24I',b[:0x60])
    print(tag, hex(va), ' '.join('+%02X=%d'%(i*4,v) for i,v in enumerate(vals) if i*4 in (0x0,0x04,0x08,0x0C,0x10,0x14,0x18,0x1C,0x20,0x24,0x28,0x2C,0x30,0x38,0x3C,0x40,0x44,0x48,0x4C)))
print('=== H.264 records ===')
for va in sample_h264: show(va,'H264')
print('=== HEVC records ===')
for va in sample_hev: show(va,'HEVC')
