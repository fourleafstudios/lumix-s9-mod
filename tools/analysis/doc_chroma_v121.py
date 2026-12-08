# -*- coding: utf-8 -*-
"""把「色度采样硬约束（4:2:0 专用 / 4:2:2 例外）」幂等注入 README / docs/03 / docs/04 / manifest。"""
import io, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
BT = chr(96)
F = BT * 3
def c(s): return BT + s + BT

README = "README.md"
D03 = "docs/03_操作指南与模式速查.md"
D04 = "docs/04_补丁地址与字节对照表.md"
MAN = "data/verified_modes_manifest.json"

readme_block = """### 色度采样硬约束：哪些档**只能**选 10-bit HEVC 4:2:0

> 补丁只重写了 **HEVC 10-bit 4:2:0 LongGOP** 的 {DESC} 与 {TILE} 行（{va1} / {va2} / {va3} 一带），**4:2:2 编码路径仍是原厂 3840x2160 配置**。所以选错质量条目 = 自定义分辨率撞上原厂 4:2:2 切片与码率表 -> 取景冻死 / 按录即锁。

| 档位组 | 允许的采样格式 | 误选后果 | 实拍证据 |
|---|---|---|---|
| {S2} - {S13}（12 档自定义几何/帧率） | **只能 {hev420}** | 取景冻死（水平仪仍在动）/ 按录即锁 / 录 1-3 秒停录 | {p860} 等全部 {hevc420} |
| {S0b}（ProRes 422/HQ 42 档 + 200-800M All-Intra） | **只有 {p422}**（原厂表内**无** 4:2:0 ProRes 条目） | 此档不存在 4:2:0 可选，无需担心 | {p845}: {prores422} 818.0 Mbps |
| {S1}（28 点 ISP，0% NR/锐化） | 与采样**无关** | 无 | {p853}: {h264_422} 150M 亦可 |

成片一条命令定生死（{S2}-{S13} 必须出现 {yuv420p10le}）：

{f}bash
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,profile,pix_fmt -of default=nw=1 CLIP.MOV
# 正确: codec_name=hevc  profile=Main 10  pix_fmt=yuv420p10le
# 若为 yuv422p10le 且档位属于 S2-S13 -> 选错质量条目，立刻停录，扣电池 5 秒复原
{f}

机内判别：质量条目文字必须带 **{lit420}**（本项目所有自定义档的菜单锚点都写作「... 10-bit HEVC 4:2:0 ...」）；只写 {lit422} / {allI} 的条目对 {S2}-{S13} 一律不可用。

"""

fmt = dict(
    f=F, c=c,
    DESC=c("DESC"), TILE=c("TILE"),
    va1=c("0x11D5509C0"), va2=c("0x11D560DA0"), va3=c("0x11D6276E8"),
    S2=c("S2"), S13=c("S13"), S0b=c("S0b_native_menu"), S1=c("S1_nr0_full"),
    hev420="10-bit HEVC 4:2:0", p422="4:2:2", allI="All-Intra",
    hevc420=c("hevc / yuv420p10le"), p845=c("P1057845/P1057846"),
    prores422=c("prores / yuv422p10le"), p853=c("P1057853/P1057854"),
    h264_422=c("h264 / yuv422p10le"), p860=c("P1057860") + " / " + c("P1057892"),
    yuv420p10le=c("yuv420p10le"), lit420=c("4:2:0"), lit422=c("4:2:2"),
)
readme_block = readme_block.format(**fmt)

d03_sec = """### 5. 色度采样硬约束（{S2}-{S13} 只能 4:2:0，{S0b}/{S1} 例外）

补丁只覆盖 **HEVC 10-bit 4:2:0 LongGOP** 的 {DESC}（{d1} / {d2} / {d3} ...）与 {TILE}（{t1} / {t2} ...）；{p422} 路径保持原厂 3840x2160 配置，与自定义分辨率不匹配 -> 冻死或停录。

| 档位 | 必须选的质量条目 | 绝对不要选 | 误选后现象 | 复原 |
|---|---|---|---|---|
| {S2} | {m6k} {HEV} | 任意 {p422} 条目 | 取景冻死 / 按录即锁 | 扣电池 5 秒 |
| {S3} | {m4k25} {HEV} | {h264} {p422}（历史停录元凶） | 录 1-3 秒停录卡死 | 扣电池 5 秒 |
| {S4} / {S5} | {m4k50} {HEV} | 任意 {p422} 条目 | 取景冻死 | 扣电池 5 秒 |
| {S6} / {S7} / {S13} | {muhd} {HEV} | 任意 {p422} 条目 | 取景冻死 / 黑屏 | 扣电池 5 秒 |
| {S8} - {S12} | {mfhd} {HEV} 150M | 任意 {p422} 条目 | 取景冻死 / 按录即锁 | 扣电池 5 秒 |
| {S0b} | {prores} 与 {alli}（本身就是 {p422}） | --（此档**没有** 4:2:0 ProRes 条目） | -- | -- |
| {S1} | 任意（实测载体即 {h264422} 150M） | --（只改 ISP，不动编码器） | -- | -- |

一票判定：

{f}bash
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,pix_fmt -of default=nw=1 CLIP.MOV
{f}

{hevc420} = {S2}-{S13} 的正确态；{yuv422p10le} = 选错条目（{S0b}/{S1} 除外，那两档本来就该是 {p422}）。

"""

fmt3 = dict(f=F, c=c, S2=c("S2"), S3=c("S3"), S4=c("S4"), S5=c("S5"), S6=c("S6"), S7=c("S7"),
    S8=c("S8"), S12=c("S12"), S13=c("S13"), S0b=c("S0b_native_menu"), S1=c("S1_nr0_full"),
    DESC=c("DESC"), TILE=c("TILE"), p422="4:2:2", HEV="10-bit HEVC 4:2:0",
    d1=c("0x11D5509C0"), d2=c("0x11D560DA0"), d3=c("0x11D568F00"),
    t1=c("0x11D6276E8"), t2=c("0x11D627918"),
    m6k=c("MOV · 6K 25p/24p/29.97p"), m4k25=c("MOV · 4K/C4K 25p/24p/29.97p"),
    m4k50=c("MOV · 4K/C4K 50p/48p/59.94p"), muhd=c("MOV · 4K (3840x2160) 50p/59.94p/48p"),
    mfhd=c("MOV · FHD 100.00p / 119.88p"), h264="H.264",
    prores=c("ProRes 422 / 422 HQ"), alli=c("200-800M All-Intra"),
    h264422=c("h264 / yuv422p10le"), hevc420=c("hevc / yuv420p10le"),
    yuv422p10le=c("yuv422p10le"))
d03_sec = d03_sec.format(**fmt3)

d03_row = "| **{S2}-{S13} 选错成 4:2:2（取景冻死 / 按录即锁 / 黑屏）** | 质量条目选到 {p422}，而补丁只改 {HEV} 的 {DESC}/{TILE} 行 | 严格选带 {lit420} 字样的条目；已冻死则**扣电池 5 秒**，然后 {restore} 重新武装 |\n".format(
    c=c, S2=c("S2"), S13=c("S13"), p422="4:2:2", HEV="10-bit HEVC 4:2:0",
    DESC=c("DESC"), TILE=c("TILE"), lit420=c("4:2:0"),
    restore=c("mlmood.py install <stage> --port COM3"))

d04_note = """> **色度采样提示**：上表所有自定义档的 {DESC} 只重写 **HEVC 10-bit 4:2:0** 行（{u} / {fhd} / {o}），{p422} 行保持原厂字节；机内必须选带 {lit420} 的质量条目，否则自定义分辨率会撞上原厂 {p422} 的切片与码率配置 -> 取景冻死 / 停录。{S0b} 的 ProRes 422/HQ 与 200-800M All-Intra 是反例：那两族本身就是 {p422}，不受此约束。

""".format(c=c, DESC=c("DESC"), u=c("UHD4K_48_50_60P_DESCS"), fhd=c("FHD_HFR_DESCS"),
    o=c("OG6K_24_25_30P_DESCS"), p422="4:2:2", lit420=c("4:2:0"), S0b=c("S0b_native_menu"))


def rd(p):
    with io.open(p, encoding="utf-8") as f:
        return f.read()

def wr(p, t):
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)

def insert_before(text, anchor, block):
    first = block.split("\n")[0]
    if first in text:
        return text, "skip"
    i = text.find(anchor)
    if i < 0:
        raise SystemExit("anchor not found: " + anchor[:40])
    return text[:i] + block + text[i:], "applied"

log = []
t = rd(README)
t, s = insert_before(t, "### 本日同步证伪的边界结论", readme_block)
log.append(("README 色度采样硬约束表", s))
wr(README, t)

t = rd(D03)
t, s = insert_before(t, "## 三、实测总结的 5 条避坑纪律与故障排查", d03_sec)
log.append(("docs/03 §5 色度采样硬约束", s))
if "选错成 4:2:2" not in t:
    i = t.find("| **4K CinemaScope 停录卡死**")
    if i < 0:
        raise SystemExit("fault row anchor not found")
    j = t.find("\n", i) + 1
    t = t[:j] + d03_row + t[j:]
    log.append(("docs/03 故障排查新增 4:2:2 行", "applied"))
else:
    log.append(("docs/03 故障排查新增 4:2:2 行", "skip"))
wr(D03, t)

t = rd(D04)
t, s = insert_before(t, "## 五、Track E", d04_note)
log.append(("docs/04 色度采样提示", s))
wr(D04, t)

data = json.loads(rd(MAN))
if "chroma_sampling_policy" not in data:
    data["chroma_sampling_policy"] = {
        "updated": "2026-12-08",
        "rule": "Patch layers rewrite only HEVC 10-bit 4:2:0 LongGOP DESC/TILE rows; the 4:2:2 encoder path keeps stock 3840x2160 configuration.",
        "hevc420_only_stages": ["S2_cs6k_25p", "S3_cs4k_25p", "S4_cs4k_240", "S5_cs4k_83",
                                "S6_3kog_2880", "S7_3kog_2976", "S8_2kog_120p", "S9_3k_cs_120p",
                                "S10_3k_us_120p", "S11_24k_og_100p", "S12_3kog_100p", "S13_2kog_60p"],
        "chroma_irrelevant_stages": ["S1_nr0_full"],
        "chroma_is_422_stages": ["S0b_native_menu"],
        "wrong_pick_symptom": "live view freeze with level gauge alive / stop-record lock / 1-3s stop",
        "recovery": "remove battery 5s, then mlmood.py install <stage> --port COM3",
        "verify_cmd": "ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,pix_fmt -of default=nw=1 CLIP.MOV",
        "expected_pix_fmt": "yuv420p10le",
    }
    data["version"] = "1.2.1"
    wr(MAN, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    log.append(("manifest chroma_sampling_policy + v1.2.1", "applied"))
else:
    log.append(("manifest chroma_sampling_policy", "skip"))

for name, st in log:
    print("[%7s] %s" % (st, name))