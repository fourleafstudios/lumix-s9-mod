# 🎬 Lumix S9 Mod — Full-frame recording modes and test results for the Panasonic LUMIX DC-S9

> ### 🌐 Web installer
>
> **https://fourleafstudios.github.io/lumix-s9-mod/**
>
> Open the installer in Chrome, Edge, or Chrome for Android. The four stages are opening the serial port over WebUSB, loading ProRes over WebSerial, importing the native menu and recording modes (15 options, including 4:2:2, with multi-mode import), and viewing the live log.
> For offline use, launch `启动网页激活器.bat` on Windows, `启动网页激活器.command` on macOS, `启动网页激活器-linux.sh` on Linux, or `启动网页激活器.sh` in Termux.
> The installer runs entirely in the browser, with no Python installation, backend, uploads, or CDN dependencies. The build checks the patch data byte for byte against `tools/mlprores.py` and `tools/mls9txt.py`.

> **📷 Supported camera:** Panasonic LUMIX DC-S9, model code `MC8259`, firmware **`0210` / v2.10 only**. The camera uses an IMX410 sensor and a Socionext Venus Engine (AArch64).
> ### ⚠️ Experimental modes
>
> The project separates modes with recorded test results from experimental patches.
> 1. **Main mode table:** 16 entries covering `S0b` through `S13`, plus `X422_4K_OG_50p` and `X422_4K_5994p`. The project checked recorded clips using `ffprobe`, image geometry, and frame uniqueness as applicable. `S13_2kog_60p` still awaits a camera test. `S11_24k_og_100p` passed its recording test but was later withdrawn.
> 2. **Experimental H.264 10-bit 4:2:2 modes:** The 16 remaining `x422_*` patches in [the experimental folder](experimental_422_untested/) have no on-camera recording tests. Assume they may freeze the camera. Two successful modes moved to the main table. The project considers the entire experimental C4K branch a dead end.
>
> Reported failure symptoms include frozen live view while the level gauge still moves, lockup when recording starts, recording stopping after 1–3 seconds, green edges or a shifted image, unplayable clips with a missing index, SD card speed errors, and a startup-logo loop. See the [experimental troubleshooting notes](experimental_422_untested/README_422_UNTESTED.md#五可能出现的异常逐条读完再动手).
>
> **🔋 Recovery:** Turn the camera off, remove the battery, wait five seconds, reinstall it, and power on. The project describes these patches as RAM-only. Removing power clears them. Footage from the affected take may be unusable.

> **Storage:** The project says it modifies only volatile code, data tables, and scratch memory. It reports no writes to flash, eMMC, or EEPROM.
> **Archive scope:** Tests from December 7–8, 2026 cover five areas and 13 core modes, including five Track E full-frame 100/120p modes. The archive includes `ffprobe` results, paired image-block measurements, fixed-camera geometry comparisons, and hardware or firmware limits identified during testing.

---

## 1. 🎥 Recording modes and on-camera test results

| Mode ID | Feature | Output or change | Camera menu entry or action | Test evidence (`105_PANA`) | Status |
|---|---|---|---|---|---|
| **`S0b_native_menu`** | Native menu | **42 ProRes 422/HQ** + **43 200–800M All-Intra** + 4K Bank-7 | Recording File Format → `ProRes`. `MOV` bottom of list → `All-I` | `P1057845`/`P1057846`: **ProRes 4096×2160 @25p `yuv422p10le` 818.0 Mbps**. Menu, recording, and playback worked | ✅ PASS |
| **`S1_nr0_full`** | 0% NR & 0% sharpening | **28 instructions across 11 ISP stages** disable noise reduction and sharpening throughout the pipeline (corrects `ALPHASEL=1`) | Change Photo Style after activation to reload the ISP | Controlled fixed-camera A/B (`P1057853` vs `P1057854`, scene diff=3.35, 1056 matched blocks): **median temporal noise 1.276×, flat-area p90 1.680×**. **Gradient sharpness 0.914×, Laplacian p99 0.812×** | ✅ PASS |
| **`S2_cs6k_25p`** | 6K CinemaScope | **6K widescreen `5952×2512` @ 24/25/30p** (full-frame 2.37:1) | `MOV · 6K (5952×3968) 25p/24p/29.97p` 10-bit HEVC | `P1057855`: **HEVC `5952×2512` @25p** `yuv420p10le` **198.9 Mbps** (aspect ratio **2.3699:1**) | ✅ PASS |
| **`S3_cs4k_25p`** | 4K CinemaScope | **4K/C4K widescreen `3840×1600` / `4096×1728` @ 24/25/30p** (fixes the previous lockup when stopping recording) | `MOV · 4K/C4K 25p/24p/29.97p` 10-bit HEVC 4:2:0 | `P1057856`: **HEVC `4096×1728` @25p** `yuv420p10le` **151.8 Mbps** (aspect ratio **2.3704:1**), recording started, stopped, and played back normally | ✅ PASS |
| **`S4_cs4k_240`** | 4K CinemaScope HFR | **4K/C4K widescreen `3840×1600` / `4096×1728` @ 48/50/60p** (full-width 11-bit `drv=0x0C`) | `MOV · 4K/C4K 50p/48p/59.94p` 10-bit HEVC 4:2:0 | `P1057857`: **HEVC `4096×1728` @50p** `yuv420p10le` **196.9 Mbps** (288 frames / 5.76s, 354 MP/s) | ✅ PASS |
| **`S5_cs4k_83`** | 4K XPan full width 8:3 | **4K/C4K XPan `3840×1440` / `4096×1536` @ 48/50/60p** (100% full width 5952) | `MOV · 4K/C4K 50p/48p/59.94p` 10-bit HEVC 4:2:0 | `P1057858`: **HEVC `4096×1536` @50p** `yuv420p10le` **196.4 Mbps** (aspect ratio **2.6667 = 8:3**) | ✅ PASS |
| **`S6_3kog_2880`** | 3K Open Gate | **3K Open Gate `2880×1920` @ 48/50/60p** (2×2 Binning 12-bit conservative setting) | `MOV · 4K (3840×2160) 50p/59.94p/48p` 10-bit HEVC 4:2:0 | `P1057860`: **HEVC `2880×1920` @50p** `yuv420p10le` **196.3 Mbps** (aspect ratio **1.500 = 3:2**) | ✅ PASS |
| **`S7_3kog_2976`** | 3K Open Gate (primary) | **3K Open Gate `2976×1984` @ 48/50/60p** (exactly half the 6K dimensions, full-frame 2×2 Binning 12-bit) | `MOV · 4K (3840×2160) 50p/59.94p/48p` 10-bit HEVC 4:2:0 | `P1057866` vs fixed-camera stock 6K `P1057865`: **`2976×1984` @50p 197.1 Mbps**. **FOV `k=1.010`, match score `0.981`, center offset `(-0.2%, -0.2%)`**, SIFT affine `sx/sy=1.0214` → **true full-frame, square-pixel 3:2** (avoids the stock 4K50p 1.49× APS-C crop) | ✅ PASS |
| **`S8_2kog_120p`** | Track E / 2K Open Gate | **2K Open Gate 1920×1280 @ 100/119.88p** (full-frame 3×3 Binning 11-bit, `drv=0x06`) | `MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M | `P1057884.MOV`: **HEVC `1920x1280` @100p** `yuv420p10le` **65.9 Mbps** (672 frames / 6.72s, 245.8 MP/s). **CLAHE-SIFT `k=sx/sy`=`1.0000`** (175 inliers), 97/100 unique frames (MAD 0.8) | ✅ PASS |
| **`S9_3k_cs_120p`** | Track E / 3K CinemaScope | **3K widescreen 2880×1152 @ 100/119.88p** (full-frame 2×2 native HFR 11-bit, `drv=0x17`, crop 5760×2304) | `MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M | `P1057885.MOV`: **HEVC `2880x1152` @100p** `yuv420p10le` **114.6 Mbps** (480 frames / 4.8s, 331.8 MP/s). **CLAHE-SIFT `k=sx/sy`=`1.0000`** (474 inliers), 100/100 unique frames (MAD 1.52) | ✅ PASS |
| **`S10_3k_us_120p`** | Track E / 3K UltraScope | **3K ultrawide 2880×960 @ 100/119.88p** (full-frame 2×2 native HFR 11-bit, `drv=0x17`, crop 5760×1920) | `MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M | `P1057886.MOV`: **HEVC `2880x960` @100p** `yuv420p10le` **106.7 Mbps** (576 frames / 5.76s, 276.5 MP/s). **CLAHE-SIFT `k=sx/sy`=`1.0000`** (474 inliers), 100/100 unique frames (MAD 1.7) | ✅ PASS |
| **`S11_24k_og_100p`** ⚠️**withdrawn** | Track E / 2.4K Open Gate | **2.4K Open Gate 2400×1600 @ 100.00p** (full-frame 2×2 11-bit `drv=0x09` + custom timing `hmax=448 / vmax=2142 / ws5=60`) | `MOV · FHD 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M (PAL) | `P1057892.MOV`: **HEVC `2400x1600` @100p** `yuv420p10le` **111.1 Mbps** (1104 frames / 11.04s, 384.0 MP/s). **CLAHE-SIFT `k=sx/sy`=`1.0000`** (405 inliers), 100/100 unique frames (MAD 1.66) | ✅ PASS |
| **`S12_3kog_100p`** | Track E / 3K Open Gate flagship | **3K Open Gate 2880×1920 @ 100.00p** (full-frame 2×2 11-bit `drv=0x09`, 553 MP/s single-core operating point, `hmax=448 / vmax=2142 / ws60`) | `MOV · FHD 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M (PAL) | `P1057894.MOV`: **HEVC `2880x1920` @100p** `yuv420p10le` **40.7 Mbps** (1056 frames / 10.56s, 553.0 MP/s). **CLAHE-SIFT `k=sx/sy`=`1.0000`** (405 inliers), 100/100 unique frames (MAD 1.39) | ✅ PASS |
| **`S13_2kog_60p`** | Track D / 2K Open Gate | **2K Open Gate 1920×1280 @ 48/50/60p** (full-frame 3:2, UHD path 2×2 Binning 12-bit `drv=0x08`) | `MOV · 4K (3840×2160) 50p/59.94p/48p` 10-bit HEVC 4:2:0 | Offline build: **110 qword** (102 firmware + 8 scratch, same structure as `S6` and `S7`, both camera-tested). awaiting a recorded clip | ⏳ awaiting camera test |
| **`X422_4K_OG_50p`** | Track X4 / H.264 10-bit 4:2:2 (stock encoder dimensions) | **4K Open Gate 3840×2160 @ 50p** (stock UHD50 encoder dimensions, 5952×3968 3:2 sensor crop packed into 16:9, image looks vertically compressed in playback) | `MOV · 4K (3840×2160) 50p · H.264 10-bit 4:2:2 · 200M`, then reselect | `P1057915.MOV`: **H.264 High 4:2:2 `3840x2160` @50p** `yuv422p10le` **199.5 Mbps** (480 frames / 9.6s). SAR 1:1 (`-aspect 3:2` remux → 27:32 / 3:2) | ✅ PASS |
| **`X422_4K_5994p`** | Track X4 / H.264 10-bit 4:2:2 (stock encoder dimensions) | **4K Open Gate 3840×2160 @ 59.94p** (3:2 full-frame 5952×3968 packed into 16:9, framing matches 6K Open Gate. Playback requires `-aspect 3:2` remux. Pixel rate 497.2 MP/s = verified stock encoder limit 1.00×) | `MOV · 4K (3840×2160) 59.94p · H.264 10-bit 4:2:2 · 200M [NTSC]`, then reselect | `P1057925.MOV`: **H.264 High 4:2:2 `3840x2160` @59.94p** `yuv422p10le` **190.5 Mbps** (540 frames / 9.0s, `60000/1001`), `status` **OTHER 0** | ✅ PASS |

> **Track E:** All five modes (`S8`–`S12`) passed the original camera tests. See the [quantitative verification results](evidence/2026-12-08_hfr_verify.md). `S11` was subsequently withdrawn. Plan B (`S13_2kog_60p`) still awaits a recording test.

> **Plan B:** `S13_2kog_60p` produces 1920×1280 at 48/50/60p using the UHD path whose full-frame geometry was verified for `S6` and `S7`. It uses the same `_build_3kog` P06/P09 patch family and compiles offline to 110 quadwords. Its CLI entry is `mlmood.py install S13_2kog_60p --port COM3`.

### ⚠️ Chroma sampling requirements

> The `S2`–`S13` patches change the `DESC` and `TILE` entries for **10-bit HEVC 4:2:0 Long GOP** near `0x11D5509C0`, `0x11D560DA0`, and `0x11D6276E8`. The 4:2:2 encoder path retains its stock 3840×2160 settings. Combining custom dimensions with the stock 4:2:2 slice and bitrate tables can freeze live view or lock the camera when recording starts.

| Mode group | Supported sampling | What happens with the wrong setting | Recorded evidence |
|---|---|---|---|
| `S2`–`S13` (12 custom resolution/frame-rate modes) | **10-bit HEVC 4:2:0 only** | Live view can freeze while the level gauge keeps moving. Recording may lock up or stop after 1–3 seconds. | `P1057860`, `P1057892`, and other test clips use `hevc / yuv420p10le`. |
| `S0b_native_menu` (42 ProRes 422/HQ entries and 200–800 Mbps All-Intra) | **4:2:2 only** | The stock ProRes table has no 4:2:0 entry to select. | `P1057845` and `P1057846`: `prores / yuv422p10le`, 818.0 Mbps. |
| `S1_nr0_full` (28 ISP changes for 0% NR and sharpening) | Independent of chroma sampling | No sampling restriction from this patch. | `P1057853` and `P1057854`: `h264 / yuv422p10le`, 150 Mbps also works. |

Check a recorded clip with `ffprobe`. For `S2`–`S13`, the pixel format must be `yuv420p10le`.

```bash
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,profile,pix_fmt -of default=nw=1 CLIP.MOV
# Expected: codec_name=hevc  profile=Main 10  pix_fmt=yuv420p10le
# For S2–S13, yuv422p10le means the wrong quality was selected. Stop recording, power off, and remove the battery for five seconds.
```

On the camera, select a quality entry explicitly labeled **10-bit HEVC 4:2:0** for `S2`–`S13`. Entries labeled 4:2:2 or All-Intra are incompatible with those modes.

### 🎛️ Which recording quality should I select?

> Find your desired output on the left, then select the corresponding **camera recording quality**. Choosing the wrong entry can freeze the camera or stop recording.
> **Reselect** means switching to another recording quality and then switching back. This makes `calc_crop` and the encoder descriptor recalculate. Otherwise, the camera keeps the stock dimensions.

| Mode | Actual output | Required camera recording quality | System frequency | Additional action |
|---|---|---|---|---|
| `S2_cs6k_25p` | 6K widescreen 5952×2512 | **MOV · 6K (5952×3968) 25p/24p/29.97p · 10-bit HEVC 4:2:0** | Any | Reselect |
| `S3_cs4k_25p` | 4K/C4K widescreen 3840×1600 / 4096×1728 | **MOV · 4K/C4K 25p/24p/29.97p · 10-bit HEVC 4:2:0** (**avoid H.264 4:2:2**) | Any | Reselect |
| `S4_cs4k_240` | 3840×1600 / 4096×1728 @ 48/50/60p | **MOV · 4K/C4K 50p/48p/59.94p · 10-bit HEVC 4:2:0** | Any | Reselect |
| `S5_cs4k_83` | 4K XPan 8:3 3840×1440 / 4096×1536 | **MOV · 4K/C4K 50p/48p/59.94p · 10-bit HEVC 4:2:0** | Any | Reselect |
| `S6_3kog_2880` | 3K Open Gate 2880×1920 @ 48/50/60p | **MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0** | Any | Reselect |
| `S7_3kog_2976` | 3K Open Gate 2976×1984 @ 48/50/60p | **MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0** | Any | Reselect |
| `S13_2kog_60p` (awaiting camera test) | 2K Open Gate 1920×1280 @ 48/50/60p | **MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0** | Any | Turn off electronic stabilization. Reselect |
| `S8_2kog_120p` | 2K Open Gate 1920×1280 @ 100 / 119.88p | **MOV · FHD 119.88p (0x0177) or  100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M** | 100p requires **PAL** | Turn off electronic stabilization. Reselect |
| `S9_3k_cs_120p` | 3K widescreen 2880×1152 @ 100 / 119.88p | **MOV · FHD 119.88p (0x0177) or  100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M** | 100p requires **PAL** | Turn off electronic stabilization. Reselect |
| `S10_3k_us_120p` | 3K UltraScope 2880×960 @ 100 / 119.88p | **MOV · FHD 119.88p (0x0177) or  100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M** | 100p requires **PAL** | Turn off electronic stabilization. Reselect |
| ~~`S11_24k_og_100p`~~ ⚠️**withdrawn (serious bug)** | 2.4K Open Gate 2400×1600 @ 100.00p | **MOV · FHD 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M** | Requires **PAL** | Turn off electronic stabilization. Reselect |
| `S12_3kog_100p` | 3K Open Gate 2880×1920 @ 100.00p | **MOV · FHD 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M** | Requires **PAL** | Turn off electronic stabilization. Reselect |
| `S0b_native_menu` | 42 native ProRes 422/HQ + 43 200–800M All-Intra | **Recording File Format → ProRes** or **MOV bottom of list 200M–800M · 10-bit 4:2:2 All-Intra** | Any | After activation, change system frequency or recording format once to refresh the menu |
| `S1_nr0_full` | Any quality (ISP changes only) | Any (suggested: ProRes 818M or 4K 25p 150M) | Any | **Change Photo Style after activation** (Standard→V-Log→Standard) |

> The output column describes the file you record. The camera displays the stock quality entry that supplies the encoder pipeline and timing for that mode.

### 🔬 Hardware and firmware limits

See the [verified limits](docs/05_已验证边界与不可行结论.md) and the [experiment log](docs/23_实验记录_成功·失败·挂起.md). The log covers deliverable modes in §1, failed modes and their causes in §2, and untested candidates in §3.
- **Live-view changes:** The project observed USB-CDC disconnecting and re-enumerating after a runtime write to `disp_letterbox_wrapper` at `0x11CC5FA70`. The default `--no-lv` changes only the recording pipeline. The project reports stable operation and the correct aspect ratio in recorded files.
- **Open Gate at 100/120p:** Version 1.1.0 overturned the earlier finding that FHD high-frame-rate capture was limited to 16:9 and 1080 lines. The earlier patch missed PAL 100p LUT slot 50, covered only part of `calc_crop`, and lacked custom timing for `drv=0x09`. All five Track E modes subsequently passed camera tests with `k=sx/sy` of `1.0000`. See [the review in §2](docs/05_已验证边界与不可行结论.md).
- **Internal ProRes RAW and CinemaDNG:** The firmware lists 52 ProRes RAW entries (`codec=10`) and eight CDNG entries (`codec=12`). Even with `RAW_RCM=300MB`, `bIsProResRAW=1`, and all seven gates satisfied, native 4K (`res=11`, 512M/1024M ring buffers, 600M/1106M bitrates) froze at record start. The 3K entry (`res=23`) was unreachable from the menu. Forcing `res_id` from 11 to 23 failed a consistency check and produced a power-cycle prompt. `RAW_DNG=0MB`. The project concluded that the S9 encoder/kernel lacks an internal Bayer-to-RAW recording pipeline.

---

## 2. 🚀 Quick start

### 1. Run the offline preflight check

```bash
python -X utf8 tools/mlmood.py preflight
```

The check locates your DC-S9 firmware 0210 partition images (`P05`, `P06`, and `P09`). It compares the original bytes at each patch location and checks the ARM64 disassembly. The camera can remain disconnected. See the [firmware requirements](firmware/README.md).

### 2. List the recording modes

```bash
python -X utf8 tools/mlmood.py list
```

### 3. Connect the camera to install, inspect, or restore a mode

```bash
# Native menu: 42 ProRes 422/HQ entries and 43 All-Intra entries at 200–800 Mbps
python -X utf8 tools/mlmood.py install S0b_native_menu --port COM3

# Disable noise reduction and sharpening. Change Photo Style afterward to reload the ISP.
python -X utf8 tools/mlmood.py install S1_nr0_full --port COM3

# Full-frame 3K Open Gate, 2976×1984 at 48/50/60p (default: --no-lv)
python -X utf8 tools/mlmood.py install S7_3kog_2976 --port COM3

# Track E full-frame HFR: select one mode at a time. The source specifies PAL for the test procedure.
# Preferred 100p mode: 3K Open Gate, 2880×1920, 553 MP/s on one core
python -X utf8 tools/mlmood.py install S12_3kog_100p   --port COM3
# Historical example: 2.4K Open Gate at 100p was withdrawn due to a serious bug.
# python -X utf8 tools/mlmood.py install S11_24k_og_100p --port COM3
# 3K widescreen, 2880×1152 at 119.88p
python -X utf8 tools/mlmood.py install S9_3k_cs_120p   --port COM3

# Alternatives: 4K CinemaScope 4096×1728 at 50p, 4K XPan 8:3, or 6K CinemaScope
python -X utf8 tools/mlmood.py install S4_cs4k_240 --port COM3
python -X utf8 tools/mlmood.py install S5_cs4k_83  --port COM3
python -X utf8 tools/mlmood.py install S2_cs6k_25p --port COM3

# Check status, restore one mode, or restore all modes
python -X utf8 tools/mlmood.py status  S7_3kog_2976 --port COM3
python -X utf8 tools/mlmood.py restore S7_3kog_2976 --port COM3
python -X utf8 tools/mlmood.py restore-all          --port COM3
```

**Operating notes**
1. For Track E (`S8`–`S12`), activate one mode at a time. The documented test procedure specifies PAL. After installation, reselect the recording quality to recalculate `calc_crop`. See [the operating guide, §2.4](docs/03_操作指南与模式速查.md).
2. Before switching between `S2`–`S7`, run `restore` for the previous mode or turn the camera off and remove the battery for five seconds. The power switch alone or reinserting the SD card may leave RAM contents intact.
3. After activating `S2`–`S7`, switch to another recording quality and back to reload the sensor lookup table and ISP crop matrix.
4. After activating `S1_nr0_full`, change Photo Style (for example, Standard → V-Log → Standard) to rerun ISP setup and tuning.
5. `S3`–`S5` require **10-bit HEVC 4:2:0** for 4K/C4K CinemaScope or XPan. Avoid the H.264 4:2:2 entry.

---

## 3. 📚 Documentation and directory guide

```text
lumix-s9-mod/
├── README.md                                  # Overview and quick start
├── CHANGELOG.md                               # Version and archive history (v1.2.0)
├── LICENSE                                    # MIT license
├── THIRD_PARTY_NOTICES.md                     # Third-party notices and acknowledgments
├── requirements.txt                           # Dependency list (no runtime dependencies)
├── docs/
│   ├── 01_技术原理与实现方法.md                # Firmware architecture behind four verified feature groups
│   ├── 02_真机验证成果与实测台账.md            # ffprobe results, NR comparisons, and fixed-camera field-of-view measurements
│   ├── 03_操作指南与模式速查.md                # Operating procedure, mode reference, and troubleshooting
│   ├── 04_补丁地址与字节对照表.md              # P05/P06/P09 addresses, machine code, disassembly, and scratch memory map
│   ├── 05_已验证边界与不可行结论.md            # Live-view writes, Open Gate 100/120p review, ProRes RAW and CDNG findings
│   └── 23_实验记录_成功·失败·挂起.md           # Generated log of successful, failed, and pending experiments for developers
├── tools/
│   ├── mlmood.py                              # Main CLI (13 verified core modes and one awaiting a recording test)
│   ├── fw_locate.py                           # P05/P06/P09 firmware image locator
│   ├── mlunlock_s9.py                         # [S0b] Native ProRes and All-Intra menu
│   ├── mlnr0_v2.py                            # [S1] 28 changes for 0% noise reduction and sharpening
│   ├── mlmode_s9.py                           # [S2–S12] Full-frame CinemaScope, XPan, 3K Open Gate, and HFR
│   ├── mlprores.py / mlconsole.py / mlbin.py  # Serial transport and payload utilities
│   ├── mlservice.py / mlusb.py                # Temporary serial-port access from a cold start in service mode
│   └── analysis/                              # Eight verification scripts (NR, FOV, affine geometry, HFR, and documentation sync)
├── data/
│   ├── verified_modes_manifest.json           # Machine-readable test results and recorded clip inventory
│   └── patch_inventory.json                   # Machine-readable patch address and scratch memory inventory
├── firmware/
│   └── README.md                              # How to provide your own FW 0210 partition images
└── evidence/
    ├── 2026-12-07_08_实测验收原始记录.md       # Corrected on-camera test log
    ├── 2026-12-08_TrackE_HFR_验收记录.md        # Original Track E test records for five modes, including reproduction commands
    ├── 2026-12-08_hfr_verify.md / .json          # Repeat-verification results from hfr_verify.py
    └── 2026-12-08_hfr_verify.jpg                 # First-frame contact sheet for five modes, used to check circular geometry
```

---

## 4. 🛡️ Compatibility and recovery

1. **DC-S9, firmware 0210 only.** The toolkit checks the `version` response for each serial connection and compares each target quadword with the expected original bytes before writing. A mismatch aborts the operation.
2. **RAM-only changes.** The project reports no writes to flash, eMMC, or EEPROM and excludes the range `0x10F810000..0x10F9163FF`. Its recovery procedure is to power off and remove the battery for 5–10 seconds to restore stock operation.
3. **Firmware images are supplied by the owner.** The repository does not distribute Panasonic firmware binaries. Offline checks require the owner to extract `P05`, `P06`, and `P09` from the official v2.10 firmware.
