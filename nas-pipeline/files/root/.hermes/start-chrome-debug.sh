#!/bin/bash
# Hermes Video Download - Chrome Debug Launcher
# 使用方法: bash ~/.hermes/start-chrome-debug.sh
#
# 持久化 profile: ~/.hermes/chrome-profile/
# Debug 端口: 9222
# 第一次运行需要手动登录抖音，之后 cookies 会持久化

PROFILE_DIR="$HOME/.hermes/chrome-profile"
PORT=9222

# 检查 Chrome 是否已在运行
if lsof -i :$PORT > /dev/null 2>&1; then
    echo "✅ Chrome debug 已在运行 (端口 $PORT)"
    exit 0
fi

echo "🚀 启动 Chrome (persistent profile, debug port $PORT)..."

# macOS 下需要完全退出已有的 Chrome
pkill -9 "Google Chrome" 2>/dev/null || true
sleep 1

"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    --remote-debugging-port=$PORT \
    --user-data-dir="$PROFILE_DIR" \
    --no-first-run \
    --no-default-browser-check \
    2>/dev/null &

sleep 3

if lsof -i :$PORT > /dev/null 2>&1; then
    echo "✅ Chrome 启动成功 (端口 $PORT)"
    echo "   Profile: $PROFILE_DIR"
    echo "   第一次使用需要在打开的 Chrome 里登录抖音一次"
else
    echo "❌ Chrome 启动失败"
fi
