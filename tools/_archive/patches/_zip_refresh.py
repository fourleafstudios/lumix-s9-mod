# -*- coding: utf-8 -*-
import io, os, zipfile, shutil
ROOT=r'D:/DSH/work/lumix-s9-mod'
Z=os.path.join(ROOT,'dist_s9_web.zip')
names=zipfile.ZipFile(Z).namelist()
print('zip entries',names)
stage=os.path.join(ROOT,'_zipstage2')
if os.path.isdir(stage): shutil.rmtree(stage)
os.makedirs(stage)
with zipfile.ZipFile(Z) as z: z.extractall(stage)
# 覆盖 dist_web 下受版本控制的产物
for f in ['index.html','payload.js','README.md']:
    src=os.path.join(ROOT,'dist_web',f)
    for n in names:
        if n.endswith('/'+f) or n==f:
            dst=os.path.join(stage,n)
            os.makedirs(os.path.dirname(dst),exist_ok=True) if os.path.dirname(dst) else None
            shutil.copy2(src,dst); print('zip update',n,os.path.getsize(src))
# 重打包（保持原顺序）
tmp=Z+'.new'
with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
    for n in names:
        p=os.path.join(stage,n)
        if os.path.isfile(p): z.write(p,n)
shutil.move(tmp,Z)
with zipfile.ZipFile(Z) as z:
    print('final',[(i.filename,i.file_size) for i in z.infolist()])
shutil.rmtree(stage)