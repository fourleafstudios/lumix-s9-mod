# -*- coding: utf-8 -*-
import io,os,re
ROOT="D:/DSH/work/lumix-s9-mod"

# ---- docs/19: 修正 live_composite 行 + 追加复核记录 ----
p19=os.path.join(ROOT,"docs/19_注入包_TrackF_psm_Injection.md")
t=open(p19,encoding="utf-8").read()
t=t.replace("| live_composite | DRIVE_MODE=bracket | live_composite_start | 回读 DRIVE_MODE |",
            "| live_composite | DRIVE_MODE=bracket | 无(候选 live_composite_start, 通道未证实) | 回读 DRIVE_MODE |")

t += chr(10).join([
"","## 9. 复核记录(R1-R3)",
"- R1 协议面：psm 中存在的 cam.cgi?mode= 字面量仅 camcmd/getinfo/getstate/setsetting/startstream/stopstream/wirelesstwin。**getsetting 不是已证实 CGI 模式**（仅有裸 token，位于 mode 分发警告旁）→ 工具已把 getsetting 降级为未证实通道，读回失败自动回退 capability 解析。",
"- R2 live_composite：live_composite_ready/start 与 interval_ng_mode/interval_canceled/image_stabilizer_on 同簇，是**状态键**而非 <camcmd> 值（<camcmd>live_composite_start</camcmd> 整串不存在）→ 配方触发改为 None+候选，等抓包证实。",
"- R3 依赖复核：8 条配方依赖的全部 18 个 NET_DATA_SETTING_TYPE_* 在 psm 均命中(x1-x4)，无缺失。docs/18 九个符号字节级复核全 TRUE，P05 4K_PHOTO@0x19C284F / 4KphotoMarking@0x19BCC51 命中。",
"- 复核后 selftest 复跑：8/8 PASS（live_composite 触发跳过、标注候选）。"])
open(p19,"w",encoding="utf-8").write(t)
print("docs/19 updated", os.path.getsize(p19))

# ---- docs/20: 追加 B11 ----
p20=os.path.join(ROOT,"docs/20_BUG复核与真机测试SOP_TrackF.md")
t=open(p20,encoding="utf-8").read()
t += chr(10).join([
"","## 6. 复核补充(第二轮)","",
"- B11 getsetting 未证实：psm 无 cam.cgi?mode=getsetting 字面量。**复核后行为**：setsetting 后回读改判 CONFIRMED / UNVERIFIED / FAIL 三级；UNVERIFIED(读不到值)不判失败，改走 capability 解析值域；真机首日以 capability 为唯一事实源。","",
"- B12 live_composite 触发未证实：live_composite_ready/start 为状态键非 camcmd 值；在抓包证实前该配方只做设置+回读，不触发。","",
"- 复核后演练：8/8 PASS，live_composite 触发跳过。"])
open(p20,"w",encoding="utf-8").write(t)
print("docs/20 updated", os.path.getsize(p20))

# ---- 一致性校验: 不应再有把 live_composite_start 当已证实触发的地方 ----
bad=[]
for f in [p19,p20,os.path.join(ROOT,"tmp/inject_recipes.json")]:
    s=open(f,encoding="utf-8").read()
    if "trigger\":\"live_composite_start\"" in s or ("| live_composite | DRIVE_MODE=bracket | live_composite_start |" in s):
        bad.append(f)
print("残留未修正引用:", bad or "无")
