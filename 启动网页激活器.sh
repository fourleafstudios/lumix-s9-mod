#!/data/data/com.termux/files/usr/bin/sh
# LUMIX DC-S9 网页激活器 · Termux 启动器（安卓）
# 用法：把 dist_web/ 拷到手机（如 ~/s9web），再 sh 启动网页激活器.sh
# 前提：pkg install python

DIR="$(cd "$(dirname "$0")" && pwd)"
PORT=8731

if ! command -v python >/dev/null 2>&1; then
  echo "缺 python，先跑： pkg install python"
  exit 1
fi

echo "从 $DIR/dist_web 起服务 http://127.0.0.1:$PORT/"
echo "用 Chrome 打开 http://127.0.0.1:$PORT/  （localhost 才算安全上下文）"
echo "按 Ctrl-C 停止"

cd "$DIR/dist_web" && exec python -m http.server $PORT --bind 127.0.0.1