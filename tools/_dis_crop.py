import sys, struct
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9 as base
_, p06, _, p09 = base._load_bins()
B=base.P06_BASE
def words(va,n):
    return [struct.unpack_from('<I',p06,va-B+i*4)[0] for i in range(n)]
def dec(w):
    # MOVZ 32/64
    if (w & 0x7F800000)==0x52800000:  # movz w
        hw=(w>>21)&3; imm16=(w>>5)&0xFFFF; rd=w&0x1F
        return 'movz w%d, #0x%X'%(rd, imm16<<(16*hw))
    if (w & 0x7F800000)==0x72800000:  # movk w
        hw=(w>>21)&3; imm16=(w>>5)&0xFFFF; rd=w&0x1F
        return 'movk w%d, #0x%X, lsl %d'%(rd, imm16, 16*hw)
    if (w & 0xFFC00000)==0x71000000 or (w & 0xFFC00000)==0x71400000:
        rn=w&0x1F; imm=(w>>5)&0xFFF; return 'cmp w%d, #0x%X (%d)'%(rn,imm,imm)
    if (w & 0xFFC00000)==0x51000000 or (w & 0xFFC00000)==0x51400000:
        rd=w&0x1F; rn=(w>>5)&0x1F; imm=(w>>10)&0xFFF; return 'sub w%d,w%d,#0x%X'%(rd,rn,imm)
    if (w==0xD503201F): return 'nop'
    return ''
for base_va,n,tag in [(0x11CBE9F20,140,'calc_crop_wh head'),(0x11CBEA5C0,120,'slot50 override area')]:
    print('==========',tag,'0x%09X'%base_va)
    ws=words(base_va,n)
    for i,w in enumerate(ws):
        d=dec(w)
        mark=''
        if w in (0x52817700,0x52977000) or (w&0xFFFF)==0x1770 or (w&0xFFFF)==0x0D28:
            mark='   <<< 6000/3368?'
        print('  +0x%03X 0x%08X  %s%s'%(i*4,w,d,mark))
