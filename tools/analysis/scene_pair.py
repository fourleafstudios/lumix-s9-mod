#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scene_pair.py - group clips by scene similarity (temporal-mean frame, 256x135 SSD).
Prints a matrix of normalized RMS differences; small value => same scene (same take setup).
Usage: python scene_pair.py CLIP1 CLIP2 ...
"""
import sys, os, subprocess, tempfile
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
FFDIR = r"C:/Users/无界15X/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin"
FF = os.path.join(FFDIR, "ffmpeg.exe")


def meanframe(path, tmp, tag):
    out = os.path.join(tmp, f"{tag}.png")
    # average 8 frames -> stable scene signature
    subprocess.run([FF, "-y", "-ss", "1.0", "-i", path, "-vf",
                    "scale=256:135,format=gray,tmix=frames=8", "-frames:v", "1", out],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return np.asarray(Image.open(out).convert("L"), dtype=np.float64)


def main():
    ps = sys.argv[1:]
    if len(ps) < 2:
        print("usage: scene_pair.py CLIP1 CLIP2 ..."); sys.exit(2)
    tmp = tempfile.mkdtemp(prefix="sp_")
    fs = {}
    for i, p in enumerate(ps):
        fs[os.path.basename(p)] = meanframe(p, tmp, f"m{i}")
    names = list(fs.keys())
    print("\nscene RMS diff (lower = same scene / same setup):")
    print("            " + "".join(f"{n[:12]:>13}" for n in names))
    for a in names:
        row = f"{a[:12]:<13}"
        for b in names:
            d = float(np.sqrt(((fs[a] - fs[b]) ** 2).mean()))
            row += f"{d:>13.2f}"
        print(row)
    print("\nPairs with diff < 6 are almost certainly the same framing -> baseline/test pair.")


if __name__ == "__main__":
    main()
