#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mlfov_check.py (v2, cv2 模板匹配版) — 判定两段素材的「视场(FOV)缩放倍数 k」。

k = REF视场 / TEST视场 的倒数含义：
  k ≈ 1.00  -> TEST 与 REF 同视场
  k ≈ 1.43~1.50 -> TEST 更窄，约 APS-C 相对全幅的裁切（即 TEST 是 APS-C，REF 是全幅）
  k ≈ 0.67  -> TEST 比 REF 宽约 1.5×（即 TEST 全幅、REF APS-C）

方法：把 TEST 缩放到覆盖 REF 的 1/k，用 cv2.matchTemplate(TM_CCOEFF_NORMED) 在 REF 里滑动，
取全局最佳分数对应的 k，同时报告匹配中心偏移（判断裁切窗是否居中）。
经验阈值：score>0.90 可信；0.80~0.90 可参考；<0.80 视为"两段机位/场景不一致，结论无效"。

用法：
  python -X utf8 10_工具_CODE/mlfov_check.py TEST.MOV REF.MOV [--t 1.0] [--tref 1.0]
支持 .MOV/.MP4/.png/.jpg。
"""
import sys, os, subprocess, tempfile, argparse
import numpy as np, cv2
from PIL import Image

FFMPEG = r"C:/Users/无界15X/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin/ffmpeg.exe"


def grab(path, t):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"):
        return np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    fd, out = tempfile.mkstemp(suffix=".png"); os.close(fd)
    subprocess.run([FFMPEG, "-v", "error", "-ss", f"{t:.3f}", "-i", path,
                    "-frames:v", "1", "-y", out], check=True)
    a = np.asarray(Image.open(out).convert("L"), dtype=np.float32)
    os.remove(out)
    return a


def prep(a, W=900):
    h, w = a.shape
    return cv2.resize(a, (W, int(round(h * W / w))), interpolation=cv2.INTER_AREA)


def scan(test, ref, lo=0.55, hi=2.0, step=0.01, W=900):
    R, T = prep(ref, W), prep(test, W)
    rw, rh = R.shape[1], R.shape[0]
    tw, th = T.shape[1], T.shape[0]
    best = (-9.0, None, None, None)
    for k in np.arange(lo, hi + 1e-9, step):
        if k >= 1.0:
            tw2 = int(round(rw / k)); th2 = int(round(rw / k * th / tw))
            if tw2 < 60 or th2 < 60 or tw2 >= rw or th2 >= rh:
                continue
            tpl = cv2.resize(T, (tw2, th2), interpolation=cv2.INTER_AREA); scene = R
        else:
            tw2 = int(round(tw * k)); th2 = int(round(tw * k * rh / rw))
            if tw2 < 60 or th2 < 60 or tw2 >= tw or th2 >= th:
                continue
            tpl = cv2.resize(R, (tw2, th2), interpolation=cv2.INTER_AREA); scene = T
        res = cv2.matchTemplate(scene, tpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, mloc = cv2.minMaxLoc(res)
        if mx > best[0]:
            best = (float(mx), float(k), mloc, (scene.shape[1], scene.shape[0], tw2, th2))
    mx, k, loc, geo = best
    sx, sy, tw2, th2 = geo
    dx = (loc[0] + tw2 / 2 - sx / 2) / sx
    dy = (loc[1] + th2 / 2 - sy / 2) / sy
    return k, mx, dx, dy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("test"); ap.add_argument("ref")
    ap.add_argument("--t", type=float, default=1.0)
    ap.add_argument("--tref", type=float, default=None)
    a = ap.parse_args()
    tref = a.t if a.tref is None else a.tref
    tg, rg = grab(a.test, a.t), grab(a.ref, tref)
    print(f"test={os.path.basename(a.test)} {tg.shape[1]}x{tg.shape[0]}  (t={a.t})")
    print(f"ref ={os.path.basename(a.ref)} {rg.shape[1]}x{rg.shape[0]}  (t={tref})")
    k, s, dx, dy = scan(tg, rg)
    print(f"最佳 k = {k:.3f}   匹配分 = {s:.3f}   中心偏移 = ({dx*100:+.1f}%, {dy*100:+.1f}%)")
    if s < 0.80:
        print("结论: [无效] 匹配分过低，两段机位/场景不一致，请锁死三脚架重拍。")
    elif k < 1.12:
        print("结论: 同视场 (k~1.0)" + ("，判断成立" if s >= 0.90 else "（分数中等，建议复拍）"))
    elif 1.30 <= k <= 1.62:
        print("结论: TEST 更窄 ~APS-C 1.5x 裁切" + ("，判断成立" if s >= 0.90 else "（分数中等，建议复拍）"))
    elif k < 1.30:
        print("结论: TEST 略窄")
    else:
        print("结论: TEST 明显更窄 (k>1.6)")


if __name__ == "__main__":
    main()
