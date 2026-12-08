# -*- coding: utf-8 -*-
"""Anisotropic FOV / aspect check.
Estimates separate horizontal (sx) and vertical (sy) field-of-view ratios between
TEST and REF, plus aspect error = sx/sy (>1 means test is horizontally wider than
vertically relative to ref, i.e. vertically squeezed).
Usage: mlfov_aspect.py TEST.MOV REF.MOV [--t 1.5] [--tref 1.5] [--work 960]
"""
import sys, argparse, numpy as np, cv2

def grab(path, t, work=960):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened(): raise SystemExit(f"cannot open {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t*fps)))
    ok, fr = cap.read()
    cap.release()
    if not ok: raise SystemExit(f"cannot read frame at t={t} of {path}")
    g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
    h, w = g.shape
    s = work/max(h, w)
    if s < 1: g = cv2.resize(g, (int(w*s), int(h*s)), interpolation=cv2.INTER_AREA)
    return g

def match(test, ref, sx, sy):
    h, w = ref.shape
    r = cv2.resize(ref, (max(8,int(round(w/sx))), max(8,int(round(h/sy)))), interpolation=cv2.INTER_AREA)
    if r.shape[0] > test.shape[0] or r.shape[1] > test.shape[1]:
        return -1.0
    res = cv2.matchTemplate(test, r, cv2.TM_CCOEFF_NORMED)
    return float(res.max())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("test"); ap.add_argument("ref")
    ap.add_argument("--t", type=float, default=1.5)
    ap.add_argument("--tref", type=float, default=1.5)
    ap.add_argument("--work", type=int, default=960)
    a = ap.parse_args()
    T = grab(a.test, a.t, a.work); R = grab(a.ref, a.tref, a.work)
    # 1) uniform coarse
    best = (-1, 1.0, 1.0)
    for s in np.arange(0.80, 2.20, 0.02):
        v = match(T, R, s, s)
        if v > best[0]: best = (v, s, s)
    # 2) local anisotropic refine
    s0 = best[1]
    grid_x = s0*np.arange(0.88, 1.121, 0.01)
    grid_y = s0*np.arange(0.88, 1.121, 0.01)
    b2 = (-1, s0, s0)
    for sx in grid_x:
        for sy in grid_y:
            v = match(T, R, sx, sy)
            if v > b2[0]: b2 = (v, sx, sy)
    # 3) fine
    sx0, sy0 = b2[1], b2[2]
    b3 = b2
    for sx in sx0*np.arange(0.985, 1.016, 0.003):
        for sy in sy0*np.arange(0.985, 1.016, 0.003):
            v = match(T, R, sx, sy)
            if v > b3[0]: b3 = (v, sx, sy)
    score, sx, sy = b3
    print(f"test={a.test.split('/')[-1]}  ref={a.ref.split('/')[-1]}")
    print(f"  score = {score:.3f}")
    print(f"  sx (横向视场倍数) = {sx:.3f}")
    print(f"  sy (纵向视场倍数) = {sy:.3f}")
    print(f"  宽高比误差 sx/sy = {sx/sy:.4f}  ({'纵向被压/横向更宽' if sx/sy>1.01 else '纵向被拉/横向更窄' if sx/sy<0.99 else '宽高比一致'})")
    if score < 0.80:
        print("  !! score<0.80 判定无效（画面/机位可能不一致）")

if __name__ == "__main__":
    main()
