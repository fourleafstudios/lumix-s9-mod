# 把 dist_web/_app.js 的最新内容写回 dist_web/index.html 的内联 <script> 块。
# index.html 只有一个内联 app 脚本（另一个是 <script src="payload.js">），
# 用「上一个版本的 _app.js 全文」做锚点做整段替换，避免正则误伤。
import io, os, re, subprocess, sys, zipfile, shutil

ROOT = r"D:\DSH\work\lumix-s9-mod"
APP = os.path.join(ROOT, "dist_web", "_app.js")
IDX = os.path.join(ROOT, "dist_web", "index.html")

app_new = io.open(APP, encoding="utf-8").read()
html = io.open(IDX, encoding="utf-8").read()

# 1) 找到内联 script 块（无 src 属性的那个）
m = re.search(r'<script>\n(.*?)\n</script>', html, re.S)
if not m:
    sys.exit("找不到内联 <script> 块")
app_old = m.group(1)
print("index.html 内联 app: %d 字节 -> 新 %d 字节" % (len(app_old.encode()), len(app_new.encode())))

if app_old == app_new:
    print("已经是最新，无需替换")
else:
    html2 = html[:m.start(1)] + app_new + html[m.end(1):]
    io.open(IDX, "w", encoding="utf-8", newline="").write(html2)
    html = html2
    print("index.html 已更新 -> %d 字节" % len(html.encode()))

# 2) 语法自检（从 html 里重新抠出来跑 node --check）
m2 = re.search(r'<script>\n(.*?)\n</script>', html, re.S)
tmp = os.path.join(ROOT, "_check_inline.js")
io.open(tmp, "w", encoding="utf-8", newline="").write(m2.group(1))
r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
print("node --check 内联脚本:", "OK" if r.returncode == 0 else "FAIL " + r.stderr)
os.remove(tmp)
if r.returncode != 0:
    sys.exit(1)

# 3) 同步 dist_s9_web.zip 里的 index.html
ZIP = os.path.join(ROOT, "dist_s9_web.zip")
if os.path.exists(ZIP):
    bak = ZIP + ".bak"
    shutil.copy2(ZIP, bak)
    names = zipfile.ZipFile(bak).namelist()
    print("zip 内文件:", names)
    tmpdir = os.path.join(ROOT, "_zipstage")
    if os.path.isdir(tmpdir):
        shutil.rmtree(tmpdir)
    os.makedirs(tmpdir)
    with zipfile.ZipFile(bak) as z:
        z.extractall(tmpdir)
    # 目标条目名可能是 "index.html" 或 "dist_web/index.html"，按实际名字覆盖
    target = None
    for n in names:
        if n.endswith("index.html") and n.count("/") <= 1:
            target = n
            break
    if target is None:
        sys.exit("zip 内找不到 index.html 条目")
    shutil.copy2(IDX, os.path.join(tmpdir, target))
    print("zip 内覆盖条目:", target)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            p = os.path.join(tmpdir, n)
            if os.path.exists(p):
                z.write(p, n)
    shutil.rmtree(tmpdir)
    os.remove(bak)
    with zipfile.ZipFile(ZIP) as z:
        info = {i.filename: i.file_size for i in z.infolist()}
    print("zip 已同步:", info)

print("DONE")
