# -*- coding: utf-8 -*-
"""SIFT+affine direct scale measurement (test relative to ref, same viewpoint required).
Reports sx=a00, sy=a11 (test/ref pixel scale), aspect=sx/sy, and implied FOV ratio ref/test = 1/scale.
Usage: mlaffine.py TEST.MOV REF.MOV [--t 1.5] [--tref 1.5]
"""
import sys, argparse, numpy as np, cv2

def grab(p,t):
    c=cv2.VideoCapture(p); f=c.get(cv2.CAP_PROP_FPS) or 25.0
    c.set(cv2.CAP_PROP_POS_FRAMES,int(round(t*f))); ok,fr=c.read(); c.release()
    if not ok: raise SystemExit("read fail "+p)
    return fr

ap=argparse.ArgumentParser(); ap.add_argument("test"); ap.add_argument("ref")
ap.add_argument("--t",type=float,default=1.5); ap.add_argument("--tref",type=float,default=1.5)
a=ap.parse_args()
T=grab(a.test,a.t); R=grab(a.ref,a.tref)
gt=cv2.cvtColor(T,cv2.COLOR_BGR2GRAY); gr=cv2.cvtColor(R,cv2.COLOR_BGR2GRAY)
sift=cv2.SIFT_create(8000)
k1,d1=sift.detectAndCompute(gt,None); k2,d2=sift.detectAndCompute(gr,None)
print(f"test kp={len(k1)}  ref kp={len(k2)}")
bf=cv2.BFMatcher(); m=bf.knnMatch(d1,d2,k=2)
good=[x for x,y in m if x.distance<0.7*y.distance]
print(f"good matches={len(good)}")
if len(good)<12: raise SystemExit("not enough matches (different viewpoint?)")
src=np.float32([k1[g.queryIdx].pt for g in good])   # test
dst=np.float32([k2[g.trainIdx].pt for g in good])   # ref
M,inl=cv2.estimateAffine2D(src,dst,method=cv2.RANSAC,ransacReprojThreshold=3.0)
print("inliers=",int(inl.sum()) if inl is not None else 0)
a00,a01,tx=M[0]; a10,a11,ty=M[1]
shear=(a01-a10)/2.0
print(f"  a00(sx test/ref)={a00:.4f}  a11(sy)={a11:.4f}  a01={a01:.4f} a10={a10:.4f}")
print(f"  宽高比 sx/sy = {a00/a11:.4f}")
print(f"  视场比(FOV_ref/FOV_test) 横={1/a00:.3f} 纵={1/a11:.3f}")
# interpretation vs expected uniform scale
print(f"  提示: 若横向与纵向 scale 一致→宽高比正确; sx明显>sy→横向被裁(更'放大')")
