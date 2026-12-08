
import os,sys
P06=os.environ['P06_PATH']; P09=os.environ['P09_PATH']
for name,path in (('P06',P06),('P09',P09)):
    b=open(path,'rb').read()
    for tok in (b'pasp',b'SAR ',b'aspect',b'aspect_ratio',b'PAR ',b'pixaspect',b'colr',b'clap'):
        idx=[]; st=0
        while True:
            i=b.find(tok,st)
            if i<0: break
            idx.append(i); st=i+1
            if len(idx)>=6: break
        if idx: print(name,tok,'count>=',len(idx),'first',[hex(x) for x in idx[:6]])
