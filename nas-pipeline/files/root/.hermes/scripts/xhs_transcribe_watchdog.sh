#!/bin/bash
# 转写看门狗（no_agent，静默=正常）：进程死掉或有文件失败/完成时才出声
W="/home/your-user/笔记/视频转写工作区/斯坦福2026秋季课"
STAMP="/root/.hermes/tmp/.transcribe_done_stamp"
running=$(pgrep -fc "transcribe_en.py" || true)
done_n=$(find "$W" -name "_转写.json" | wc -l)
total=$(ls -d "$W"/*/ 2>/dev/null | wc -l)

if [ "$running" -gt 0 ]; then
  last=$(for f in "$W"/_log_*.txt; do tail -1 "$f"; done | grep -o "[0-9.]*/[0-9.]* min" | tr '\n' ' ')
  # 进程在跑：只在超过 25 分钟没有任何进度变化时报警
  snap=$(for f in "$W"/_log_*.txt; do tail -1 "$f"; done | md5sum | cut -d' ' -f1)
  prev=$(cat /root/.hermes/tmp/.transcribe_snap 2>/dev/null || echo "")
  if [ "$snap" = "$prev" ] && [ -n "$(find /root/.hermes/tmp/.transcribe_snap -mmin +25 2>/dev/null)" ]; then
    echo "⚠️ 转写疑似卡住（25 分钟无进度变化）：$last"
    for f in "$W"/_log_*.txt; do echo "--- $(basename "$f")"; tail -2 "$f"; done
  fi
  echo "$snap" > /root/.hermes/tmp/.transcribe_snap
  exit 0
fi

if [ "$done_n" -ge "$total" ] && [ "$total" -gt 0 ]; then
  [ -f "$STAMP" ] && exit 0
  date '+%F %T' > "$STAMP"
  echo "✅ 三条转写全部完成（$done_n/$total）"
  for f in "$W"/*/_转写.json; do
    python3 - "$f" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
print(f"  {sys.argv[1].split('/')[-2][:34]}: {len(d['segments'])} 段 / {d['duration']/60:.0f} min / {d['elapsed']/60:.0f} min 用时")
PY
  done
  exit 0
fi

[ -f "$STAMP" ] && exit 0
date '+%F %T' > "$STAMP"
echo "❌ 转写进程已退出，但只完成 $done_n/$total"
for f in "$W"/_log_*.txt; do echo "--- $(basename "$f")"; tail -3 "$f"; done
