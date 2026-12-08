import sys, struct
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9 as base
_, p06, _, p09 = base._load_bins()
TBL = 0x11E3F58C0
def u32(o): return struct.unpack_from('<I', p06, o)[0]
def u16(o): return struct.unpack_from('<H', p06, o)[0]
base_off = base.P06_BASE
print('drv  fps*100  rowVA        blockVA      w0(pxclk) w2  w3(vmax) w5(ws5)')
for i in range(0, 200):
    va = TBL + i*16
    off = va - base_off
    if off+16 > len(p06): break
    drv = u32(off); fps = u16(off+4)
    ptr = struct.unpack_from('<Q', p06, off+8)[0]
    if drv == 0xFFFFFFFF or (drv != 0x18 and i>5):
        if drv==0xFFFFFFFF: break
    if drv == 0x18:
        boff = ptr - base_off
        w0=u32(boff); w2h=u16(boff+8); w2l=u16(boff+10); w3=u32(boff+12); w4=u32(boff+16); w5=u32(boff+20)
        print('0x%02X %6d   0x%09X 0x%09X  %d  h=%d/%d  %d  %d' % (drv,fps,va,ptr,w0,w2h,w2l,w3,w5))
