# -*- coding: utf-8 -*-
"""把 dist_web/index.html（内联 native_serial.js）与 payload.js 同步进 APK assets。

dist_web/index.html 是唯一真源（由 tools/webgen/_sync_inline.py 从 _app.js 生成）；
本脚本只做"内联 shim + 拷贝"，不碰任何业务逻辑。
"""
import io, os, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(ROOT), "dist_web")
AST = os.path.join(ROOT, "S9Mod", "app", "src", "main", "assets")

idx = io.open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
shim = io.open(os.path.join(AST, "native_serial.js"), encoding="utf-8").read()

marker = '  <script src="native_serial.js"></script>'
if marker in idx:
    idx = idx.replace(marker, '  <script>\n' + shim + '\n  </script>')

io.open(os.path.join(AST, "index.html"), "w", encoding="utf-8").write(idx)
shutil.copy2(os.path.join(WEB, "payload.js"), os.path.join(AST, "payload.js"))
print("assets/index.html %d bytes" % os.path.getsize(os.path.join(AST, "index.html")))
print("assets/payload.js %d bytes" % os.path.getsize(os.path.join(AST, "payload.js")))
