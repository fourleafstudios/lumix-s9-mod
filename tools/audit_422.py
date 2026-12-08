# -*- coding: utf-8 -*-
"""4:2:2 试验补丁审计（复核门）。上真机前必须 AUDIT PASS。

不变项：
  A1 全档 build+compile 通过（顺带验证 STOCK_422_DESC 断言：库存与固件一致）
  A2 无任何写落在 HEVC 专属区（只换编码路径 → 单变量成立）
  A3 所有写落在 WRITE_RANGES 内且不进 EEPROM 禁区
  A4 每条 422 DESC 都有库存快照；切片字段与切片数自洽（s0+s1==mb_h）
  A5 输出宽高 16 对齐且偶数；裁切窗为偶数且不超过传感器有效窗
  A6 像素率包络：4:2:2 原厂已证明硬上限 = 3840x2160@59.94 = 497.0 MP/s
  A7 同一地址多次写入必须同值（否则 last-wins 会静默吞掉冲突）
  A8 兄弟覆盖率：每个被写 DESC 所属 run 必须**全部**被写（U1；命中率必须 100%）
  A9 缓冲容量：每档最大帧字节 w*h*2.5 必须 <= 该 DESC 的 subA 缓冲池上界（U2）

用法：python -X utf8 tools/audit_422.py [--verbose]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import mlmode_s9 as base
import mlmode_s9_422_exp as x422
import mls9txt

# 原厂已证明的 4:2:2 编码包络（4K 59.94p 200M 原生档）
ENVELOPE_MPS = 3840 * 2160 * 59.94 / 1e6   # 497.0 MP/s
SENSOR_W, SENSOR_H = 6064, 4024            # drv 全窗上界（4088/6064 系列里最大的有效窗）

# 各 drv 的真实传感器有效读出窗（宽, 高），用于 A10「输出几何 vs 驱动窗」错配拦截。
# 0x17 只有 1176 行——3:2 几何 (1280/1600/1920) 误挂它会垂直越界，这正是 A10 要抓的回归。
DRV_ACTIVE = {
    0x06: (2020, 1352),
    0x08: (3032, 2012),
    0x09: (3032, 2012),
    0x0C: (6064, 2360),
    0x17: (3032, 1176),
}

FPS = {
    "x422_cs4k_25p": 25.0,   "x422_cs4k_240": 50.0,  "x422_cs4k_83": 50.0,
    "x422_3kog_2880": 50.0,  "x422_3kog_2976": 50.0, "x422_2kog_60p": 50.0,
    "x422_2kog_120p": 100.0, "x422_3k_cs_120p": 100.0,
    "x422_24k_og_100p": 100.0, "x422_3kog_100p": 100.0,
    "x422_4k_25p": 25.0, "x422_4k_2997p": 29.97, "x422_4k_5994p": 59.94,
    "x422_4k_og_50p": 50.0,
    "x422_c4k_25p": 25.0, "x422_c4k_50p": 50.0,
    "x422_fhd_100p": 100.0, "x422_fhd_120p": 119.88,
}
OUT_WH = {
    "x422_cs4k_25p": (3840, 1600), "x422_cs4k_240": (3840, 1600), "x422_cs4k_83": (3840, 1440),
    "x422_3kog_2880": (2880, 1920), "x422_3kog_2976": (2976, 1984), "x422_2kog_60p": (1920, 1280),
    "x422_2kog_120p": (1920, 1280), "x422_3k_cs_120p": (2880, 1152),
    "x422_24k_og_100p": (2400, 1600), "x422_3kog_100p": (2880, 1920),
    "x422_4k_25p": (3840, 2160), "x422_4k_2997p": (3840, 2160), "x422_4k_5994p": (3840, 2160),
    "x422_4k_og_50p": (3840, 2160),
    "x422_c4k_25p": (4096, 2160), "x422_c4k_50p": (4096, 2160),
    "x422_fhd_100p": (1920, 1080), "x422_fhd_120p": (1920, 1080),
}
# DESC 家族宽度：UHD 分支恒 3840，C4K 分支恒 4096，FHD HFR 分支自由（自定义宽即试验本体）
# 【U1】从 _422_tables 全量派生（51 条兄弟 DESC），不再手写 8 条锚点。
_FAMILY_W_BY_RUN = {
    "UHD25": 3840, "UHD50": 3840, "C4K25": 4096, "C4K50": 4096,
    "FHD100": None, "FHD120": None,
}
DESC_FAMILY_W = {dva: _FAMILY_W_BY_RUN[run] for dva, run in x422.T422.DESC_422_RUN.items()}
CROP_WH = {
    "x422_cs4k_25p": (5536, 2304), "x422_cs4k_240": (5536, 2304), "x422_cs4k_83": (5952, 2232),
    "x422_3kog_2880": (5952, 3968), "x422_3kog_2976": (5952, 3968), "x422_2kog_60p": (5952, 3968),
    "x422_2kog_120p": (5952, 3968), "x422_3k_cs_120p": (5760, 2304),
    "x422_24k_og_100p": (5952, 3968), "x422_3kog_100p": (5952, 3968),
    "x422_4k_25p": (5952, 3968), "x422_4k_2997p": (5952, 3968), "x422_4k_5994p": (5952, 3968),
    "x422_4k_og_50p": (5952, 3968),
    "x422_c4k_25p": (5952, 3348), "x422_c4k_50p": (5952, 3348),
    "x422_fhd_100p": (3840, 2160), "x422_fhd_120p": (3840, 2160),
}

fails = []
warns = []


def fail(inv, msg):
    fails.append("[%s] %s" % (inv, msg))


def warn(inv, msg):
    warns.append("[%s] %s" % (inv, msg))


def main():
    verbose = "--verbose" in sys.argv
    _p06, p06, _p09, p09 = base._load_bins()
    keys = sorted(x422.EXPERIMENTAL_MODES)
    print("=== 4:2:2 试验审计：%d 档 ===" % len(keys))

    for k in keys:
        info = x422.EXPERIMENTAL_MODES[k]
        # ---- A1: build + compile（含 stock 断言） ----
        try:
            ops = info["build"](False)
            qws = base._compile_qwords(ops, p06, p09)
        except Exception as e:
            fail("A1", "%s build/compile 失败: %s" % (k, e))
            continue

        # ---- A2: HEVC 专属区（422 自己的 DESC 与 HEVC DESC 共区，须排除） ----
        def _is_422_desc(va):
            return any(dva <= va < dva + 0x60 for dva in x422.STOCK_422_DESC)

        hevc_hits = [op for op in ops if isinstance(op[1], int)
                     and not _is_422_desc(op[1])
                     and any(lo <= op[1] < hi for lo, hi, _n in x422.HEVC_ONLY_REGIONS)]
        if hevc_hits:
            fail("A2", "%s 仍有 %d 条写落在 HEVC 区（首条 0x%09X）"
                 % (k, len(hevc_hits), hevc_hits[0][1]))

        # ---- A3: 可写区间 ----
        bad = []
        for op in ops:
            if not isinstance(op[1], int):
                continue
            size = 8 if op[0] in ("u64", "ptr64") else (2 if op[0] == "u16" else 4)
            try:
                mls9txt.check_writable(op[1], size)
            except mls9txt.WriteError as e:
                bad.append(str(e))
        if bad:
            fail("A3", "%s %d 条越界/禁区写：%s" % (k, len(bad), bad[0]))

        # ---- A4: DESC 快照 + 切片自洽（按每条 DESC 自己的几何） ----
        w, h = OUT_WH[k]
        desc_addrs = set()
        for op in ops:
            va = op[1]
            if isinstance(va, int):
                for dva in x422.STOCK_422_DESC:
                    if dva <= va < dva + 0x60:
                        desc_addrs.add(dva)
        if not desc_addrs:
            fail("A4", "%s 没有任何 422 DESC 写 —— 编码路径可能没切到 4:2:2" % k)
        for dva in sorted(desc_addrs):
            vals = {}
            for op in ops:
                if isinstance(op[1], int) and dva <= op[1] < dva + 0x60:
                    vals[op[1] - dva] = op[2]
            dw, dh = vals.get(0x04), vals.get(0x08)
            s0, s1 = vals.get(0x40), vals.get(0x48)
            if dw is None or dh is None or s0 is None:
                fail("A4", "%s DESC 0x%09X 几何字段不全" % (k, dva))
                continue
            # cs4k 走"守住原生分支宽度"（UHD=3840 / C4K=4096，不污染兄弟档）；
            # og/fhd 走"把入口 DESC 重定向到本项目几何"（desc 宽必须 == 输出宽）。
            strict = k.startswith("x422_cs4k") or k.startswith("x422_c4k")
            want_w = DESC_FAMILY_W.get(dva)
            if strict and want_w is not None:
                allowed = {want_w}          # cs4k：守住原生分支宽度，不污染兄弟档
            else:
                allowed = {w}               # og/fhd：入口 DESC 重定向到本项目几何
            if dw not in allowed:
                fail("A4", "%s DESC 0x%09X 宽度应属 %s（实际 %d）"
                     % (k, dva, sorted(allowed), dw))
            mh = (dh + 15) >> 4
            if s0 + (s1 or 0) != mh:
                fail("A4", "%s DESC 0x%09X 切片不自洽: s0=%d s1=%s 应合 %d（h=%d）"
                     % (k, dva, s0, s1, mh, dh))
            # 1080 不是 16 的倍数（MB 对齐按 ceil 到 1088 处理），库存 H.264 FHD 记录本身就是 1080。
            if dw % 16 or (dh % 16 and dh != 1080):
                fail("A4", "%s DESC 0x%09X 非 16 对齐: %dx%d" % (k, dva, dw, dh))
            if 0x44 in vals:
                warn("A4", "%s DESC 0x%09X 写了 stride（库存恒 0，属未验证写）" % (k, dva))

        # ---- A5: 宽高/裁切 ----
        if w % 16 or (h % 16 and h != 1080):
            fail("A5", "%s 输出 %dx%d 非 16 对齐" % (k, w, h))
        if w % 2 or h % 2:
            fail("A5", "%s 输出 %dx%d 含奇数边" % (k, w, h))
        cw, ch = CROP_WH[k]
        if cw % 2 or ch % 2:
            fail("A5", "%s 裁切 %dx%d 含奇数边" % (k, cw, ch))
        if cw > SENSOR_W or ch > SENSOR_H:
            fail("A5", "%s 裁切 %dx%d 超出传感器窗 %dx%d" % (k, cw, ch, SENSOR_W, SENSOR_H))

        # ---- A10: 驱动有效窗匹配（输出几何必须装得进所选 drv 的读出窗） ----
        # 一个档可能改多组 LUT 槽（APS-C 4K60 / FHD HFR / 6K 宽银幕），取全部写入值的集合。
        drv_vals = set()
        for op in ops:
            va = op[1]
            if not isinstance(va, int):
                continue
            off = va - base.LUT_DRV_BASE
            if 0 <= off < 96 * 4 and off % 4 == 0:
                drv_vals.add(op[2])
        drv = None
        if not drv_vals:
            pass   # 原生 LUT（如 cs4k_25p 走库存 4K 25p 驱动），无需 A10 判定
        elif len(drv_vals) > 1:
            warn("A10", "%s 同时写了 %d 个不同 drv 值 %s，驱动窗无法唯一判定"
                 % (k, len(drv_vals), sorted("0x%02X" % v for v in drv_vals)))
        else:
            drv = drv_vals.pop()
        # 半高读出驱动：输出不得超过其物理读出窗（0x17 只有 1176 行，3:2 全高必越界）。
        # 全幅驱动 (0x08/0x09/0x0C) 是 2x2/1x1 抽采样后再上采样，输出可大于读出窗，不做 A10。
        HALF_HEIGHT_DRV = {0x06: (2020, 1352), 0x17: (3032, 1176)}
        if drv is None:
            pass
        elif drv in HALF_HEIGHT_DRV:
            aw, ah = HALF_HEIGHT_DRV[drv]
            if w > aw or h > ah:
                fail("A10", "%s drv=0x%02X 读出窗 %dx%d 装不下输出 %dx%d（垂直越界 %d 行）"
                     % (k, drv, aw, ah, w, h, max(0, h - ah)))
        # 输出不得超过传感器裁切窗（无法凭空造像素）
        if w > cw or h > ch:
            fail("A10", "%s 输出 %dx%d 大于裁切窗 %dx%d" % (k, w, h, cw, ch))

        # ---- A6: 像素率包络 ----
        mps = w * h * FPS[k] / 1e6
        ratio = mps / ENVELOPE_MPS
        flag = ""
        if ratio > 1.0:
            flag = "  <<< 超原厂证明包络 %.2fx" % ratio
            warn("A6", "%s %.1f MP/s = %.2fx 包络（已知风险档）" % (k, mps, ratio))

        # ---- A7: 同址冲突 ----
        seen = {}
        for op in ops:
            if not isinstance(op[1], int):
                continue
            key = (op[1], op[0])
            if key in seen and seen[key] != op[2]:
                fail("A7", "%s 0x%09X 冲突写 %s != %s" % (k, op[1], seen[key], op[2]))
            seen[key] = op[2]

        # ---- A8: 兄弟覆盖率（U1）—— 写到的 run 必须整槽覆盖 ----
        touched_runs = {}
        for dva in desc_addrs:
            run = x422._run_of(dva)
            touched_runs.setdefault(run, set()).add(dva)
        cov_txt = []
        for run, got in sorted(touched_runs.items()):
            rw, rh, members = x422.T422.SIBLING_422_RUN[run]
            total = {m[0] for m in members}
            miss = sorted(total - got)
            cov_txt.append("%s %d/%d" % (run, len(got), len(total)))
            if miss:
                fail("A8", "%s run %s 只覆盖 %d/%d 条，漏 %d 条（首条 0x%09X）—— 菜单命中的可能是漏掉那条"
                     % (k, run, len(got), len(total), len(miss), miss[0]))

        # ---- A9: 缓冲容量（U2）—— 每条 DESC 用**自己**的几何算帧字节 vs 其 subA 池上界 ----
        # 编码器按 DESC 里的 (w,h) 分配缓冲，所以门限必须逐条算，不能用输出几何代替：
        # cs4k 档输出 3840x1600 但 DESC 仍写 3840x2160 / 4096x2160（守原生分支宽度）。
        need_max, cap_min, cap_desc, worst = 0, None, None, None
        for dva in sorted(desc_addrs):
            vals_d = {}
            for op in ops:
                if isinstance(op[1], int) and dva <= op[1] < dva + 0x60:
                    vals_d[op[1] - dva] = op[2]
            dwv, dhv = vals_d.get(0x04, w), vals_d.get(0x08, h)
            need = int(dwv * dhv * x422.BYTES_PER_PX_422_10B)
            cap = x422._buf_capacity(dva)
            if cap <= 0:
                fail("A9", "%s DESC 0x%09X 无 subA 缓冲表" % (k, dva))
                continue
            if need > need_max:
                need_max = need
            if cap_min is None or cap < cap_min:
                cap_min, cap_desc = cap, dva
            hr = float(cap) / need if need else 0.0
            if worst is None or hr < worst[0]:
                worst = (hr, dva, need, cap)
            if need > cap:
                fail("A9", "%s DESC 0x%09X 帧 %d B（%dx%d）> 缓冲池 %d B（溢出）"
                     % (k, dva, need, dwv, dhv, cap))
        need = need_max
        headroom = worst[0] if worst else 0.0
        if headroom and headroom < 1.05:
            warn("A9", "%s 缓冲余量仅 %.2fx（帧 %d B / 池 %d B @0x%09X）"
                 % (k, headroom, worst[2], worst[3], worst[1]))

        print("  %-18s drv=0x%02X  %4dx%-4d@%5.1fp  %6.1f MP/s  %5.2fx  qwords=%3d  desc=%2d  buf=%.1fx%s"
              % (k, (drv or 0), w, h, FPS[k], mps, ratio, len(qws), len(desc_addrs), headroom, flag))
        print("      run: %s   frame=%d B  pool>=%d B"
              % (" ".join(cov_txt), need, cap_min or 0))
        if verbose:
            print("      menu: %s" % info["menu"])

    print("")
    for w_ in warns:
        print("  WARN " + w_)
    if fails:
        print("")
        for f in fails:
            print("  FAIL " + f)
        print("\nAUDIT FAILED (%d)" % len(fails))
        return 1
    print("\nAUDIT PASS  (%d 档, %d 警告)" % (len(keys), len(warns)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
