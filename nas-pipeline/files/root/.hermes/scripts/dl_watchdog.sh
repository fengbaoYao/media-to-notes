#!/bin/bash
# 深度学习合集转写流水线看门狗（cron 每小时）
# 静默运行：只在「重启了某阶段」或「全部完成」时输出（no_agent cron 空 stdout = 不打扰用户）
STATE=/root/.hermes/tmp/dl_collection
WORK="/home/your-user/笔记/视频转写工作区/深度学习"
VAULT="/home/your-user/笔记/Ai和我的学习笔记/视频/深度学习合集"
CORRECT=/root/.hermes/skills/hermes/video/scripts/correct_transcripts.py

[ -f "$STATE/notified" ] && exit 0

docs=$(ls -1 "$VAULT"/*.md 2>/dev/null | grep -v '00_课程目录.md' | wc -l)
trans=$(ls -1d "$WORK"/*/ 2>/dev/null | wc -l)

pipeline_running() { pgrep -f "dl_collection/pipeline.sh" >/dev/null 2>&1; }
correct_running()  { pgrep -f "correct_transcripts.py" >/dev/null 2>&1; }

if [ "$docs" -ge 35 ]; then
    echo "✅ 深度学习合集转写+纠错完成：转写 $trans/35、文档 $docs/35"
    echo "📁 $VAULT"
    touch "$STATE/notified"
    exit 0
fi

if [ -f "$STATE/DONE" ]; then
    # 转写已结束但文档不齐 → 只补跑纠错
    if ! correct_running && ! pipeline_running; then
        setsid nohup python3.11 "$CORRECT" --transcript-dir "$WORK" --out "$VAULT" \
            --episodes "$STATE/episodes.json" >> "$STATE/correct.log" 2>&1 </dev/null &
        sleep 2
        echo "♻️ 纠错阶段中断，已自动重启（转写 $trans/35、文档 $docs/35）"
    fi
    exit 0
fi

# 转写阶段：进程没了就重启整条流水线
if ! pipeline_running && ! correct_running; then
    setsid nohup bash "$STATE/pipeline.sh" >/dev/null 2>&1 </dev/null &
    sleep 2
    echo "♻️ 转写流水线未在运行，已自动重启（转写 $trans/35、文档 $docs/35）"
fi
exit 0
