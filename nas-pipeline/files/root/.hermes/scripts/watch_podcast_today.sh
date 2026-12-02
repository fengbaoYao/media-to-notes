#!/bin/bash
# 播客转写看护：乱翻书_Today（无输出=静默）
W="/home/your-user/笔记/视频转写工作区/乱翻书_Today"
STATE="/root/.hermes/tmp/watch_乱翻书_Today.state"
PIDFILE="/root/.hermes/tmp/watch_乱翻书_Today.pid"
PID=2075229
mkdir -p /root/.hermes/tmp

# 1) 已完成：JSON 产出且进程不在
if [ -f "$W/乱翻书_Today_转写.json" ] && ! kill -0 "$PID" 2>/dev/null; then
  if [ ! -f "$STATE" ] || ! grep -q "DONE" "$STATE" 2>/dev/null; then
    echo "DONE $(date +%s)" > "$STATE"
    echo "✅ 播客转写完成：《乱翻书_Today》 $(du -h "$W/乱翻书_Today_转写.json" | cut -f1) / 段数 $(python3 -c "import json;print(len(json.load(open('$W/乱翻书_Today_转写.json'))) )" 2>/dev/null || echo '?')"
    exit 0
  fi
  exit 0
fi

# 2) 进程死了但没产出 → 报警一次
if ! kill -0 "$PID" 2>/dev/null; then
  if [ ! -f "$STATE" ] || ! grep -q "DEAD" "$STATE" 2>/dev/null; then
    echo "DEAD $(date +%s)" > "$STATE"
    echo "❌ 播客转写进程已退出但未生成 _转写.json（pid $PID）。日志末尾：
$(tail -5 "$W/_transcribe.log" 2>/dev/null)"
  fi
  exit 0
fi

# 3) 卡住检测：日志 25 分钟无变化
if [ -f "$W/_transcribe.log" ]; then
  NOW=$(date +%s)
  MT=$(stat -c %Y "$W/_transcribe.log")
  if [ $((NOW-MT)) -gt 1500 ]; then
    if [ ! -f "$STATE" ] || ! grep -q "STUCK" "$STATE" 2>/dev/null; then
      echo "STUCK $(date +%s)" > "$STATE"
      echo "⚠️ 播客转写输出已 $(( (NOW-MT)/60 )) 分钟无更新（pid $PID 仍在）。日志末尾：
$(tail -3 "$W/_transcribe.log")"
    fi
  fi
fi
exit 0
