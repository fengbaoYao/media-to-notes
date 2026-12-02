#!/bin/bash
# 单条长音频/视频转写看护（no_agent cron 用：正常静默，异常/完成才输出）
#
# 用法：
#   1) 复制到 ~/.hermes/scripts/watch_<短名>.sh 并改下面 4 个变量
#   2) chmod +x，先手动跑一次确认静默（正常时应无输出）
#   3) cronjob(action='create', no_agent=true, schedule='every 1h',
#             script='watch_<短名>.sh')   # ⚠️ 只传文件名，绝对路径会被拒绝
#   4) 交付后 cronjob(action='remove', job_id=...) 删掉，否则每小时都会来一次完成通知
#
# 输出含义：DONE=转写完成 / DEAD=进程退出但没产物 / STUCK=25 分钟无新日志
# 每个事件只报一次（靠 STATE 文件去重），避免每小时刷屏。

set -u
W="/home/your-user/笔记/视频转写工作区/<短名>"   # 工作区
BASENAME="<短名>"                                      # 产物前缀：{BASENAME}_转写.json
PID=000000                                             # 转写进程 pid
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
