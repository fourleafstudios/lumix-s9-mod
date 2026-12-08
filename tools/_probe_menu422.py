
import sys
sys.path.insert(0,'tools')
import mlmode_s9 as M
_p,p06,_q,p09=M._load_bins()
for name,buf in (('P06',p06),('P09',p09)):
    for pat,label in ((b'4:2:2','ascii422'),(b'4:2:0','ascii420'),(b'H.264','asciiH264'),(b'HEVC','asciiHEVC'),
                      ('4:2:2'.encode('utf-16-le'),'u16_422'),('H.264'.encode('utf-16-le'),'u16_H264'),
                      (b'422','ascii422b')):
        c=buf.count(pat)
        print(name,label,c)
