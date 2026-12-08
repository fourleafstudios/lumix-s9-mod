p='README.md'
b=open(p,'rb').read().decode('utf-8')
crlf='\r\n' in b
s=b.replace('\r\n','\n')
BT=chr(96)
rowkey='| **'+BT+'X422_4K_OG_50p'+BT+'** |'
if rowkey not in s:
    row=rowkey+' Track X4 / H.264 10-bit 4:2:2（编码器标准几何） | **4K Open Gate 3840×2160 @ 50p**（编码器保持原厂 UHD50 几何，传感器 5952×3968 3:2 裁切压入 16:9，回放纵向压扁） | '+BT+'MOV · 4K (3840×2160) 50p · H.264 10-bit 4:2:2 · 200M'+BT+'，切走再切回 | '+BT+'P1057915.MOV'+BT+'：**H.264 High 4:2:2 '+BT+'3840x2160'+BT+' @50p** '+BT+'yuv422p10le'+BT+' **199.5 Mbps**（480 帧 / 9.6s）；SAR 1:1（'+BT+'-aspect 3:2'+BT+' remux → 27:32 / 3:2） | ✅ PASS |'
    anchor='| **'+BT+'S13_2kog_60p'+BT+'** |'
    i=s.index(anchor); j=s.index('\n', i)+1
    s=s[:j]+row+'\n'+s[j:]
    print('row inserted')
open(p,'wb').write((s.replace('\n','\r\n') if crlf else s).encode('utf-8'))
print('done')
