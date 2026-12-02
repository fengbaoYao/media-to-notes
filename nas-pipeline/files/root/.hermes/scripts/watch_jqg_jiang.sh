#!/bin/bash
# 单条长音频/视频转写看护（no_agent cron 用：正常静默，异常/完成才输出）

set -u
W="/home/your-user/笔记/视频转写工作区/AI炼金术_蒋冠军"
BASENAME="AI炼金术_蒋冠军"
PID=3075230
STATE="/root/.hermes/tmp/watch_${BASENAME}.state"

mkdir -p /root/.hermes/tmp

# 1) 完成：JSON 已产出且进程已退出
if [ -f "$W/${BASENAME}_转写.json" ] && ! kill -0 "$PID" 2>/dev/null; then
  if [ ! -f "$STATE" ] || ! grep -q "DONE" "$STATE" 2>/dev/null; then
    echo "DONE $(date +%s)" > "$STATE"
    echo "✅ 转写完成：${BASENAME}（$(du -h "$W/${BASENAME}_转写.json" | cut -f1)）"
    exit 0
  fi
  exit 0
fi

# 2) 进程死了但没产物
if ! kill -0 "$PID" 2>/dev/null; then
  if [ ! -f "$STATE" ] || ! grep -q "DEAD" "$STATE" 2>/dev/null; then
    echo "DEAD $(date +%s)" > "$STATE"
    echo "❌ ${BASENAME} 转写进程已退出但未生成 _转写.json（pid $PID）。日志末尾：
$(tail -5 "$W/_transcribe.log" 2>/dev/null)"
  fi
  exit 0
fi

# 3) 卡住：日志 25 分钟无更新
if [ -f "$W/_transcribe.log" ]; then
  NOW=$(date +%s)
  MT=$(stat -c %Y "$W/_transcribe.log")
  if [ $((NOW - MT)) -gt 1500 ]; then
    if [ ! -f "$STATE" ] || ! grep -q "STUCK" "$STATE" 2>/dev/null; then
      echo "STUCK $(date +%s)" > "$STATE"
      echo "⚠️ ${BASENAME} 转写输出已 $(( (NOW - MT) / 60 )) 分钟无更新（pid $PID 仍在）。日志末尾：
$(tail -3 "$W/_transcribe.log")"
    fi
  fi
fi
exit 0
