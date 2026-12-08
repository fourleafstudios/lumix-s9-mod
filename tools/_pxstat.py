#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_pxstat.py - 成片像素统计：判定高帧档成片是"真图像"还是"逐帧漂移噪声"。

用法: python -X utf8 tools/_pxstat.py FILE.MOV [首帧] [帧数]

判据（E5 花屏基线 vs E11 正常基线）:
  正常: 相邻帧相关 ≈1.0 / 静止像素占比 ≈100% / R-G 相关 ≈ +0.9
  花屏: 相邻帧相关 0.32-0.39 / 静止像素 0.00% / R-G 相关 -0.54
"""
import subprocess
import sys

import numpy as np

W_OUT = 480  # 统计用降采样宽度（保持全部像素参与，只是抽取每 n 个）


def grab(path, start, count, w, h):
    """整段解码再在内存里切片——避免 select 滤镜在 MSYS 下的转义坑。"""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h}:flags=area",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True).stdout
    total = len(raw) // (w * h * 3)
    if total == 0:
        raise SystemExit(f"no frames decoded (got {len(raw)} bytes)")
    arr = np.frombuffer(raw[: total * w * h * 3], np.uint8).reshape(total, h, w, 3)
    stop = min(total, start + count)
    if start >= total:
        raise SystemExit(f"start frame {start} beyond total {total}")
    arr = arr[start:stop]
    return arr.astype(np.float32), arr.shape[0]


def corr(a, b):
    a = a.ravel() - a.mean()
    b = b.ravel() - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else float("nan")


def main():
    path = sys.argv[1]
    start = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    w, h = W_OUT, int(round(W_OUT * 1600 / 2880))  # 16:9-ish placeholder, refined below by probe
    rw, rh = 0, 0
    # 用真实长宽比重算统计高度
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        rw, rh = [int(x) for x in p.stdout.strip().splitlines()[0].split(",")[:2]]
        h = max(8, int(round(W_OUT * rh / rw)))
    except Exception as exc:
        print(f"[warn] ffprobe parse failed: {exc!r} stdout={p.stdout!r}")

    fr, n = grab(path, start, count, w, h)
    rgb = fr  # 保持 0..255，静止像素阈值(std<1/std>20) 才有意义
    Y = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    U = rgb[..., 2] - Y
    V = rgb[..., 0] - Y

    print(f"FILE      {path}")
    print(f"STATS     {n} frames @ {w}x{h} (from frame {start})  src={rw}x{rh}")

    # 1) 时间噪声
    tstd = Y.std(axis=0)
    print(f"[时间] Y 相邻帧 std  mean={tstd.mean():8.3f}  p50={np.median(tstd):8.3f}  p95={np.percentile(tstd, 95):8.3f}")
    print(f"       静止像素(std<1)  {(tstd < 1).mean() * 100:6.2f}%   剧烈跳动(std>20)  {(tstd > 20).mean() * 100:6.2f}%")

    # 2) 单帧内空间相关
    for name, p_ in (("Y", Y), ("U", U), ("V", V)):
        a, b = p_[0], p_[0]
        ch = corr(a[:, :-1], a[:, 1:])
        cv = corr(a[:-1, :], a[1:, :])
        print(f"[空间] {name} 水平相关={ch:+.4f}  垂直相关={cv:+.4f}")

    # 3) 相邻帧相关
    for name, p_ in (("Y", Y), ("U", U), ("V", V)):
        cs = [corr(p_[i], p_[i + 1]) for i in range(n - 1)]
        print(f"[相邻] {name} 帧间相关  mean={np.nanmean(cs):+.4f}  min={np.nanmin(cs):+.4f}  max={np.nanmax(cs):+.4f}")

    # 4) 通道相关（色度相位检测）
    R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    print(f"[通道] R-G={corr(R, G):+.4f}  G-B={corr(G, B):+.4f}  R-B={corr(R, B):+.4f}")

    # 5) 平面时间/空间 std 比
    for name, p_ in (("Y", Y), ("U", U), ("V", V)):
        sp = np.mean([p_[0].std(), p_[0][:, :-1].std() - p_[0][:, 1:].std() * 0])
        ts = np.mean([p_[i].std() for i in range(n)])
        print(f"[平面] {name} 帧内std={sp:8.3f}  帧均值std={ts:8.3f}")

    print("[判定] ", end="")
    ok_t = np.nanmean([corr(Y[i], Y[i + 1]) for i in range(n - 1)])
    still = (tstd < 1).mean()
    rg = corr(R, G)
    if ok_t > 0.90 and still > 0.50 and rg > 0.5:
        print("PASS  (真图像)")
    elif ok_t > 0.80 and still > 0.20:
        print("MARGINAL (弱相关，需人工看片)")
    else:
        print("FAIL  (逐帧漂移/花屏)")


if __name__ == "__main__":
    main()
