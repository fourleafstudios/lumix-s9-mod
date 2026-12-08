#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hfr_verify.py — Track E（全画幅 HFR 100/120p）成片量化验收器

一次性产出 Track E 五连验收所需的四类证据：

1. ffprobe 台账：分辨率 / 宽高比 / 帧率 / 帧数 / 时长 / 码率 / 像素格式 / 像素率；
2. CLAHE-SIFT 仿射几何：以锁机位原厂 6K 为基准，输出 sx / sy / k=sx/sy
   （k 约等于 1.0 即方形像素、无拉伸）、内点数、6K 等效裁切尺寸与占参考比例；
   宽银幕裁切与基准重叠区过小时，自动回退到"与已解出的同场景兄弟片段互比"；
3. 帧唯一性：连续 N 帧两两 MAD，检查 HFR 管线是否复制帧（dupes）；
4. 接触印相 contact sheet：每条片段首帧拼图，供人眼复核圆形参照物是否为正圆。

只读：不写相机、不写卡，仅读取已成片文件。

用法
----
  python -X utf8 tools/analysis/hfr_verify.py --dir H:/DCIM/105_PANA --ref P1057891.MOV --clips P1057884.MOV,P1057885.MOV,P1057886.MOV,P1057892.MOV,P1057894.MOV --labels S8_2kog_120p,S9_3k_cs_120p,S10_3k_us_120p,S11_24k_og_100p,S12_3kog_100p --out evidence/2026-12-08_hfr_verify

  python -X utf8 tools/analysis/hfr_verify.py --dir H:/DCIM/105_PANA --ref P1057891.MOV --clips P1057894.MOV --ffprobe-only

输出
----
终端打印 Markdown 三张表；同前缀落盘 .json（机器可读）、.md（同上表格）、.jpg（接触印相）。

依赖：ffprobe(FFmpeg)、numpy、opencv-python
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

OUT_DEFAULT = Path("tmp") / "hfr_verify"
BT = chr(96)  # Markdown 行内代码的反引号
SCALE_MIN, SCALE_MAX = 0.15, 6.0  # 合法仿射缩放区间，用于剔除退化解


def code(s) -> str:
    """把文本包成 Markdown 行内代码。"""
    return BT + str(s) + BT


# --------------------------------------------------------------------------- #
# ffprobe 台账
# --------------------------------------------------------------------------- #
def ffprobe_one(path: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height,pix_fmt,r_frame_rate,avg_frame_rate,nb_frames,sample_aspect_ratio,bit_rate:format=duration,size,bit_rate",
        "-of", "json", str(path),
    ]
    raw = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if raw.returncode != 0:
        raise RuntimeError("ffprobe 失败: %s\n%s" % (path, raw.stderr.strip()[:400]))
    j = json.loads(raw.stdout)
    st = (j.get("streams") or [{}])[0]
    fmt = j.get("format") or {}

    def frac(s):
        try:
            n, d = str(s).split("/")
            return float(n) / float(d) if float(d) else 0.0
        except Exception:
            try:
                return float(s)
            except Exception:
                return 0.0

    w = int(st.get("width") or 0)
    h = int(st.get("height") or 0)
    dur = float(fmt.get("duration") or 0.0)
    size = int(fmt.get("size") or 0)
    br = int(st.get("bit_rate") or 0) or int(float(fmt.get("bit_rate") or 0))
    nb = st.get("nb_frames")
    try:
        nb = int(nb)
    except Exception:
        nb = int(round(frac(st.get("avg_frame_rate") or "0/1") * dur)) if dur else 0
    fps = frac(st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1")
    return {
        "file": path.name,
        "codec": st.get("codec_name"),
        "pix_fmt": st.get("pix_fmt"),
        "width": w,
        "height": h,
        "aspect_ratio": round(w / h, 4) if h else 0.0,
        "sar": st.get("sample_aspect_ratio") or "1:1",
        "fps": st.get("r_frame_rate"),
        "avg_fps": st.get("avg_frame_rate"),
        "nb_frames": nb,
        "duration_s": round(dur, 2),
        "bitrate_mbps": round(br / 1e6, 1),
        "size_mb": round(size / 1048576, 1),
        "pixel_rate_mps": round(w * h * fps / 1e6, 1),
    }


# --------------------------------------------------------------------------- #
# OpenCV
# --------------------------------------------------------------------------- #
_CV = None


def _cv():
    global _CV
    if _CV is not None:
        return _CV
    try:
        import cv2
        import numpy  # noqa: F401
    except Exception as exc:
        raise SystemExit(
            "需要 opencv-python 与 numpy 才能做几何/唯一性校验：\n  %s\n  可先用 --ffprobe-only 只出台账。" % exc
        )
    _CV = cv2
    return cv2


def first_frame(path: Path):
    cv2 = _cv()
    cap = cv2.VideoCapture(str(path))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("无法读取首帧: %s" % path)
    return frame


def frame_uniqueness(path: Path, span: int = 100) -> dict:
    """连续 span 帧两两 MAD；MAD < 0.02 视为近似复制帧。"""
    cv2 = _cv()
    cap = cv2.VideoCapture(str(path))
    prev = None
    mads = []
    dupes = 0
    n = 0
    while n < span:
        ok, frame = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype("float32")
        if prev is not None and prev.shape == g.shape:
            mad = float(abs(g - prev).mean())
            mads.append(mad)
            if mad < 0.02:
                dupes += 1
        prev = g
        n += 1
    cap.release()
    if not mads:
        return {"span_frames": n, "note": "片段过短，无法比较"}
    return {
        "span_frames": n,
        "pairs": len(mads),
        "mad_mean": round(sum(mads) / len(mads), 2),
        "mad_min": round(min(mads), 2),
        "dupes": dupes,
    }


def sift_affine(ref_bgr, clip_bgr, max_w: int = 1600) -> dict:
    """估计 clip -> ref 的仿射缩放。

    k = sx/sy 为方形像素判据：k 约等于 1.0 即无各向异性拉伸。
    做法：Lowe 比值从 0.75 逐步放宽到 0.92，收集所有非退化解，取内点最多者。
    """
    cv2 = _cv()
    import numpy as np

    clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(8, 8))

    def prep(bgr):
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        if g.shape[1] != max_w:
            s = max_w / float(g.shape[1])
            g = cv2.resize(g, (max_w, max(1, int(round(g.shape[0] * s)))), interpolation=cv2.INTER_AREA)
        return clahe.apply(g)

    g_ref, g_clip = prep(ref_bgr), prep(clip_bgr)
    sift = cv2.SIFT_create(nfeatures=8000)
    k1, d1 = sift.detectAndCompute(g_clip, None)
    k2, d2 = sift.detectAndCompute(g_ref, None)
    if d1 is None or d2 is None or len(k1) < 10 or len(k2) < 10:
        return {"note": "特征点不足，SIFT 不可用"}

    bf = cv2.BFMatcher(cv2.NORM_L2)
    pairs = [p for p in bf.knnMatch(d1, d2, k=2) if len(p) == 2]
    best = None
    tried = []
    for ratio in (0.75, 0.82, 0.88, 0.92):
        good = [m for m, nn in pairs if m.distance < ratio * nn.distance]
        tried.append((ratio, len(good)))
        if len(good) < 6:
            continue
        src = np.float32([k1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([k2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        M, inl = cv2.estimateAffinePartial2D(
            src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0,
            maxIters=20000, confidence=0.9995, refineIters=30)
        if M is None or inl is None:
            M2, inl2 = cv2.estimateAffine2D(
                src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0,
                maxIters=20000, confidence=0.9995, refineIters=30)
            if M2 is None:
                continue
            M, inl = M2, inl2
        sx = math.hypot(float(M[0, 0]), float(M[1, 0]))
        sy = math.hypot(float(M[0, 1]), float(M[1, 1]))
        if not (SCALE_MIN < sx < SCALE_MAX and SCALE_MIN < sy < SCALE_MAX):
            continue  # 退化解：缩放塌缩到 0 或爆炸
        ninl = int(inl.sum())
        if ninl < 6:
            continue
        if best is None or ninl > best["inliers"]:
            best = {
                "matches": len(good),
                "ratio": ratio,
                "inliers": ninl,
                "sx": round(sx, 4),
                "sy": round(sy, 4),
                "k_sx_over_sy": round(sx / sy, 4) if sy else None,
            }
    if best is None:
        return {"note": "四次比值尝试均无合格仿射解，匹配数 %s" % tried}
    best["inlier_ratio"] = round(best["inliers"] / float(best["matches"]), 3) if best["matches"] else 0
    k = best["k_sx_over_sy"]
    best["glance"] = "方形像素/无拉伸" if (k and abs(k - 1.0) <= 0.02) else "存在各向异性拉伸"
    return best


def contact_sheet(items, out_jpg: Path, cols: int = 3, cell_w: int = 640):
    cv2 = _cv()
    import numpy as np

    tiles = []
    for label, bgr in items:
        h, w = bgr.shape[:2]
        img = cv2.resize(bgr, (cell_w, max(1, int(h * cell_w / w))), interpolation=cv2.INTER_AREA)
        canvas = np.full((img.shape[0] + 34, cell_w, 3), 24, np.uint8)
        canvas[34:, :, :] = img
        cv2.putText(canvas, str(label)[:44], (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 255, 255), 1, cv2.LINE_AA)
        tiles.append(canvas)
    if not tiles:
        return None
    rows = math.ceil(len(tiles) / cols)
    ch = max(t.shape[0] for t in tiles)
    sheet = np.full((rows * ch, cols * cell_w, 3), 24, np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        sheet[r * ch:r * ch + t.shape[0], c * cell_w:(c + 1) * cell_w] = t
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), sheet)
    return out_jpg


# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Track E HFR 成片量化验收器")
    ap.add_argument("--dir", required=True, help="成片目录，如 H:/DCIM/105_PANA")
    ap.add_argument("--ref", required=True, help="锁机位全幅参考片，如原厂 6K P1057891.MOV")
    ap.add_argument("--clips", required=True, help="逗号分隔的待验收片段文件名")
    ap.add_argument("--labels", default="", help="逗号分隔的片段标签（与 --clips 对齐）")
    ap.add_argument("--out", default=str(OUT_DEFAULT), help="输出前缀（.json/.md/.jpg）")
    ap.add_argument("--span", type=int, default=100, help="帧唯一性比较跨度（默认 100 帧）")
    ap.add_argument("--ffprobe-only", action="store_true", help="只出 ffprobe 台账")
    args = ap.parse_args(argv)

    root = Path(args.dir)
    clips = [c.strip() for c in args.clips.split(",") if c.strip()]
    labels = [x.strip() for x in args.labels.split(",") if x.strip()]
    while len(labels) < len(clips):
        labels.append(Path(clips[len(labels)]).stem)

    ref_path = root / args.ref
    if not ref_path.exists():
        raise SystemExit("参考片不存在: %s" % ref_path)
    for c in clips:
        if not (root / c).exists():
            raise SystemExit("待验收片段不存在: %s" % (root / c))

    ref_meta = ffprobe_one(ref_path)
    frames = {}
    if not args.ffprobe_only:
        frames[args.ref] = first_frame(ref_path)

    results = []
    for name, label in zip(clips, labels):
        p = root / name
        item = {"label": label, "ffprobe": ffprobe_one(p)}
        if not args.ffprobe_only:
            frames[name] = first_frame(p)
            item["uniqueness"] = frame_uniqueness(p, args.span)
            item["geometry"] = {**sift_affine(frames[args.ref], frames[name]), "anchor": args.ref}
        results.append(item)
        f = item["ffprobe"]
        print("[OK] %-14s %sx%s @%s %s Mbps" % (label, f["width"], f["height"], f["fps"], f["bitrate_mbps"]), flush=True)

    # 配对全互比：同一三脚架机位的任意两片都可比，取内点最多的那一组作该片几何证据。
    # 这样宽银幕裁切不必依赖与 6K 基准的重叠区，k=sx/sy 仍是"是否方形像素"的直接判据。
    if not args.ffprobe_only:
        names = [args.ref] + clips
        pair = {}
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if a == b:
                    continue
                g = sift_affine(frames[a], frames[b])  # b -> a
                if g.get("sx"):
                    pair[(a, b)] = g
                    print("[PAIR] %s <-> %s  k=%s inliers=%s/%s ratio=%s" % (
                        Path(a).stem, Path(b).stem, g["k_sx_over_sy"], g["inliers"], g["matches"], g["ratio"]), flush=True)
        for it in results:
            me = it["ffprobe"]["file"]
            cands = []
            for (a, b), g in pair.items():
                if b == me:
                    cands.append((g, a))       # me -> a
                elif a == me:
                    inv = dict(g)
                    inv["sx"] = round(1.0 / g["sx"], 4)
                    inv["sy"] = round(1.0 / g["sy"], 4)
                    inv["k_sx_over_sy"] = round(inv["sx"] / inv["sy"], 4) if inv["sy"] else None
                    cands.append((inv, b))     # me -> b（取倒数）
            if not cands:
                continue
            g, anchor = max(cands, key=lambda x: x[0]["inliers"])
            if it["geometry"].get("sx") and it["geometry"]["inliers"] >= g["inliers"]:
                continue
            it["geometry"] = {**g, "anchor": anchor, "via_pair": True}

    md = []
    md.append("### 参考片 %s — %sx%s @%s %s Mbps" % (
        code(args.ref), ref_meta["width"], ref_meta["height"], ref_meta["fps"], ref_meta["bitrate_mbps"]))
    md.append("")
    md.append("| 片段 | 阶段标签 | 编码 | 像素 | 实测分辨率 | 宽高比 | 帧率 | 帧数 | 时长 | 码率 | 像素率 |")
    md.append("|---|---|---|---|---|---:|---:|---:|---:|---:|---:|")
    for it in results:
        f = it["ffprobe"]
        md.append("| %s | **%s** | %s | %s | **%s** | %s | %s | %s | %ss | %s Mbps | %s MP/s |" % (
            code(f["file"]), it["label"], code(f["codec"]), code(f["pix_fmt"]),
            code("%sx%s" % (f["width"], f["height"])), f["aspect_ratio"], code(f["fps"]),
            f["nb_frames"], f["duration_s"], f["bitrate_mbps"], f["pixel_rate_mps"]))

    if not args.ffprobe_only:
        md.append("")
        md.append("#### CLAHE-SIFT 仿射几何（k=sx/sy 约等于 1.0 即方形像素无拉伸）")
        md.append("")
        md.append("| 片段 | 标签 | 互比锚点 | 内点/匹配 | sx | sy | k=sx/sy | 相对锚点缩放 | 6K 基准占比 | 判定 |")
        md.append("|---|---|---|---:|---:|---:|---:|---:|---|---|")
        for it in results:
            g = it["geometry"]
            if not g.get("sx"):
                md.append("| %s | %s | - | - | - | - | - | - | - | %s |" % (
                    code(it["ffprobe"]["file"]), it["label"], g.get("note", "不可解")))
                continue
            direct = g.get("anchor") == args.ref
            ew = it["ffprobe"]["width"] * g["sx"]
            eh = it["ffprobe"]["height"] * g["sy"]
            pct = "**%s%% / %s%%**" % (round(100.0 * ew / ref_meta["width"], 1),
                                       round(100.0 * eh / ref_meta["height"], 1)) if direct else "—（间接链路）"
            md.append("| %s | %s | %s | %s/%s | %s | %s | **%s** | %sx | %s | %s |" % (
                code(it["ffprobe"]["file"]), it["label"], code(g.get("anchor")),
                g["inliers"], g["matches"], g["sx"], g["sy"], g["k_sx_over_sy"],
                "%+.4f" % g["sx"], pct, g["glance"]))
        md.append("")
        md.append("#### 帧唯一性（连续 %d 帧，MAD < 0.02 记为复制帧）" % args.span)
        md.append("")
        md.append("| 片段 | 标签 | 采样帧 | 平均 MAD | 最小 MAD | 复制帧 |")
        md.append("|---|---|---:|---:|---:|---:|")
        for it in results:
            u = it["uniqueness"]
            md.append("| %s | %s | %s | %s | %s | %s |" % (
                code(it["ffprobe"]["file"]), it["label"], u.get("span_frames"),
                u.get("mad_mean", "-"), u.get("mad_min", "-"), u.get("dupes", "-")))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(
        json.dumps({"reference": ref_meta, "clips": results}, ensure_ascii=False, indent=2), encoding="utf-8")

    sheet = None
    if not args.ffprobe_only:
        items = [("%s %sx%s" % (it["label"], it["ffprobe"]["width"], it["ffprobe"]["height"]),
                  frames[it["ffprobe"]["file"]]) for it in results]
        sheet = contact_sheet(items, out.with_suffix(".jpg"))

    md_text = "\n".join(md) + "\n"
    if sheet:
        md_text += "\n接触印相：%s\n" % code(sheet)
    out.with_suffix(".md").write_text(md_text, encoding="utf-8")

    print("")
    print(md_text)
    print("[WROTE] %s / %s" % (out.with_suffix(".json"), out.with_suffix(".md")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
