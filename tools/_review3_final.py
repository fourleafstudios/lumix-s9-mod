# -*- coding: utf-8 -*-
import os,sys,json
sys.path.insert(0,"D:/DSH/work/lumix-s9-mod/tools")
import mlphoto_inject as MI
ROOT="D:/DSH/work/lumix-s9-mod"
print("== 终检 ==")
# 1) features 命令输出健康
for k,v in MI.FEATURES.items():
    print("  %-26s trigger=%s candidate=%s settings=%d" % (k, v.get("trigger"), v.get("trigger_candidate"), len(v["settings"])))
# 2) recipes json 一致性
j=json.load(open(os.path.join(ROOT,"tmp/inject_recipes.json"),encoding="utf-8"))
assert j["live_composite"]["trigger"] is None, "recipes live_composite trigger must be None"
print("  recipes live_composite.trigger=None OK")
# 3) selftest 日志最新
st=json.load(open(os.path.join(ROOT,"tmp/inject_selftest.json"),encoding="utf-8"))
np=sum(1 for r in st["results"] if r["ok"])
print("  selftest: %d/%d PASS, captures=%d" % (np, len(st["results"]), st["captures"]))
# 4) docs 尺寸
for f in ["docs/19_注入包_TrackF_psm_Injection.md","docs/20_BUG复核与真机测试SOP_TrackF.md"]:
    p=os.path.join(ROOT,f); print("  %-46s %d bytes" % (f, os.path.getsize(p)))
print("终检完成")
