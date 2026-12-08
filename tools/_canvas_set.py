import sys, struct
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9 as base
_, p06, _, p09 = base._load_bins()
B=base.P06_BASE
lo,hi=0x11CBE9F20,0x11CBEAC00
out=[]
va=lo
while va<hi:
    w=struct.unpack_from('<I',p06,va-B)[0]
    if (w & 0x7F800000)==0x52800000:
        hw=(w>>21)&3; imm=(w>>5)&0xFFFF; rd=w&0x1F
        val=imm<<(16*hw)
        if val>=1000:
            out.append((va,rd,val))
    va+=4
# group consecutive by register pairs w0/w2/w1
print('movz imm>=1000 in calc_crop region:')
for va,rd,val in out:
    print('  0x%09X  w%d = %d (0x%X)'%(va,rd,val,val))
