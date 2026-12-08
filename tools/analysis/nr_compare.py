#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nr_compare.py - window-free temporal-noise + acutance comparator for NR/Sharpness verification.

For every clip: extract NF frames (native fps) from t=1.0s, center-crop CWxCH, gray.
  temporal noise  = median over 32x32 blocks of per-pixel temporal std (robust, window-free)
  acutance        = mean Laplacian variance (spatial high-freq energy) on the temporal-mean frame
Same crop for all clips -> numbers are directly comparable.
Usage: python nr_compare.py CLIP1 [CLIP2 ...]   (prints table; lowest-noise clip = inferred baseline)
       python nr_compare.py --base BASE CLIP [CLIP ...]
"""
import sys, os, subprocess, glob, tempfile, json
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

FFDIR = r"C:/Users/无界15X/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin"
FF = os.path.join(FFDIR, "ffmpeg.exe"); FP = os.path.join(FFDIR, "ffprobe.exe")
CW, CH, NF, BS = 2048, 1080, 16, 32


def probe(path):
    out = subprocess.run([FP, "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=codec_name,width,height,r_frame_rate,pix_fmt,bit_rate:format=duration",
                          "-of", "json", path], capture_output=True, text=True).stdout
    j = json.loads(out); s = j["streams"][0]; f = j.get("format", {})
    return dict(codec=s.get("codec_name"), w=s.get("width"), h=s.get("height"),
                fps=s.get("r_frame_rate"), pix=s.get("pix_fmt"),
                vbit=int(s["bit_rate"]) if s.get("bit_rate") else None,
                dur=round(float(f.get("duration", 0)), 2))


def frames(path, tmp):
    pr = probe(path)
    W, H = pr["w"], pr["h"]
    cx, cy = (W - CW) // 2 // 2 * 2, (H - CH) // 2 // 2 * 2
    outd = os.path.join(tmp, "f"); os.makedirs(outd, exist_ok=True)
    subprocess.run([FF, "-y", "-ss", "1.0", "-i", path, "-vf",
                    f"crop={CW}:{CH}:{cx}:{cy},format=gray", "-frames:v", str(NF),
                    "-fps_mode", "passthrough", os.path.join(outd, "f%03d.png")],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    files = sorted(glob.glob(outd + "/*.png"))
    arr = np.stack([np.asarray(Image.open(f).convert("L"), dtype=np.float64) for f in files], 0)
    return pr, arr


def metrics(arr):
    # temporal noise: per-pixel std across frames, block-median over 32x32, then median over blocks
    tstd = arr.std(axis=0)
    hb, wb = tstd.shape[0] // BS, tstd.shape[1] // BS
    bm = tstd[:hb * BS, :wb * BS].reshape(hb, BS, wb, BS).mean(axis=(1, 3))
    tnoise = float(np.median(bm))
    tnoise_p90 = float(np.percentile(bm, 90))
    # acutance: Laplacian variance on temporal mean frame (sharpening / edge halation proxy)
    mean = arr.mean(axis=0)
    lap = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float64)
    from scipy.signal import convolve2d  # noqa
    try:
        conv = convolve2d(mean, lap, mode="valid")
        acu = float(conv.var())
    except Exception:
        # fallback: simple finite difference
        gx = mean[:, 2:] - mean[:, :-2]; gy = mean[2:, :] - mean[:-2, :]
        acu = float(gx.var() + gy.var())
    return tnoise, tnoise_p90, acu


def run(path, tmp):
    pr, arr = frames(path, tmp)
    tn, tn90, acu = metrics(arr)
    return dict(file=os.path.basename(path), path=path, **pr,
                frames=arr.shape[0], tnoise=round(tn, 3),
                tnoise_p90=round(tn90, 3), acutance=round(acu, 1))


def main():
    args = sys.argv[1:]
    base = None
    if args and args[0] == "--base":
        base = args[1]; args = args[2:]
    if not args:
        print("usage: nr_compare.py [--base BASE] CLIP [CLIP...]"); sys.exit(2)
    rows = []
    for p in args:
        tmp = tempfile.mkdtemp(prefix="nrc_")
        try:
            rows.append(run(p, tmp))
        except Exception as e:
            print(f"[ERR] {p}: {e}")
    if not rows:
        sys.exit(1)
    bt = None
    if base:
        bm = [r for r in rows if os.path.basename(r["path"]) == os.path.basename(base)]
        if bm: bt = bm[0]["tnoise"]; ba = bm[0]["acutance"]
    else:
        mr = min(rows, key=lambda r: r["tnoise"]); bt = mr["tnoise"]; ba = mr["acutance"]
    print(f"\n{'file':<16}{'codec':<8}{'res':<11}{'fps':<7}{'Mbps':<7}{'tnoise':<9}{'p90':<9}{'acut':<9}{'noise×':<8}{'acu×':<7}")
    print("-" * 96)
    for r in sorted(rows, key=lambda x: x["tnoise"]):
        mb = (r["vbit"] or 0) / 1e6
        nx = r["tnoise"] / bt if bt else 0
        ax = r["acutance"] / ba if ba else 0
        print(f"{r['file']:<16}{str(r['codec']):<8}{str(r['w'])+'x'+str(r['h']):<11}"
              f"{str(r['fps']):<7}{mb:<7.1f}{r['tnoise']:<9.3f}{r['tnoise_p90']:<9.3f}"
              f"{r['acutance']:<9.1f}{nx:<8.2f}{ax:<7.2f}")
    print("\nnoise× = temporal-noise vs baseline (>1.5 => NR disabled / more grain).")
    print("acu×   = acutance vs baseline (<0.8 => sharpening reduced).")


if __name__ == "__main__":
    main()
