#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nr_floor.py - motion-robust noise floor: block temporal-std percentile profile.
Static regions live in the LOW percentiles of the block temporal-std distribution,
so p5/p10/p25 approximate the true sensor+processing noise floor even when part of
the frame is moving. Compare p10 across clips instead of the median.
Usage: python nr_floor.py CLIP [CLIP ...]
"""
import sys, os, subprocess, glob, tempfile
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
FFDIR = r"C:/Users/无界15X/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin"
FF = os.path.join(FFDIR, "ffmpeg.exe")
CW, CH, NF, BS = 2048, 1080, 16, 32


def prof(path):
    tmp = tempfile.mkdtemp(prefix="nf_")
    outd = os.path.join(tmp, "f"); os.makedirs(outd)
    subprocess.run([FF, "-y", "-ss", "1.0", "-i", path, "-vf",
                    f"crop={CW}:{CH}:(iw-{CW})/2:(ih-{CH})/2,format=gray",
                    "-frames:v", str(NF), "-fps_mode", "passthrough",
                    os.path.join(outd, "f%03d.png")],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    arr = np.stack([np.asarray(Image.open(f).convert("L"), np.float64)
                    for f in sorted(glob.glob(outd + "/*.png"))], 0)
    tstd = arr.std(axis=0)
    hb, wb = tstd.shape[0] // BS, tstd.shape[1] // BS
    bm = tstd[:hb * BS, :wb * BS].reshape(hb, BS, wb, BS).mean(axis=(1, 3)).ravel()
    q = {p: float(np.percentile(bm, p)) for p in (5, 10, 25, 50, 75, 90)}
    return arr.shape[0], q


def main():
    ps = sys.argv[1:]
    if not ps:
        print("usage: nr_floor.py CLIP ..."); sys.exit(2)
    print(f"\n{'file':<16}{'n':<4}{'p5':<8}{'p10':<8}{'p25':<8}{'p50':<8}{'p75':<8}{'p90':<8}")
    print("-" * 68)
    res = {}
    for p in ps:
        try:
            n, q = prof(p)
            res[os.path.basename(p)] = q
            print(f"{os.path.basename(p):<16}{n:<4}"
                  + "".join(f"{q[k]:<8.3f}" for k in (5, 10, 25, 50, 75, 90)))
        except Exception as e:
            print(f"[ERR] {p}: {e}")
    if len(res) >= 2:
        ks = list(res)
        print("\nnoise-floor ratios (p10 of lower vs higher):")
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                a, b = res[ks[i]][10], res[ks[j]][10]
                hi, lo = max(a, b), min(a, b)
                print(f"  {ks[i][:14]} vs {ks[j][:14]}: p10 {a:.3f}/{b:.3f} = {hi/lo:.2f}x")


if __name__ == "__main__":
    main()
