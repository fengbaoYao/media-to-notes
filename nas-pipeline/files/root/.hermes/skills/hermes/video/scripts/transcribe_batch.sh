#!/bin/bash
# 批量转写目录下的视频（跳过已完成），用于「抖音合集/多集」这类批量场景。
#
# 用法:
#   bash transcribe_batch.sh <视频目录> <输出根目录> [模型]
#
# 例:
#   OMP_NUM_THREADS=4 bash transcribe_batch.sh \
#     "/home/your-user/抖音视频/深度学习" \
#     "/home/your-user/笔记/视频转写工作区/深度学习" medium
#
# 行为:
#   - 按文件名排序处理（NN_xxx.mp4 → 课程顺序）
#   - 每集输出到 <输出根>/<视频名>/（_转写.json / _台词.md / _AI提示词.md）
#   - 已有 _转写.json 则跳过（可断点续跑）
#   - 进度日志: <输出根>/_progress.log（含 DONE/FAIL 与耗时）
#
# 环境变量:
#   OMP_NUM_THREADS  建议 4（NAS Intel 8505 最优）
#   WHISPER_MODEL    默认 medium
#   WHISPER_LANGUAGE 默认 zh；空串=自动检测
#   HF_HOME          whisper 模型缓存（默认 /root/.hermes/whisper-models/models）

set -u

VIDEO_DIR="${1:?用法: transcribe_batch.sh <视频目录> <输出根目录> [模型] [分片 k/n]}"
OUT_ROOT="${2:?用法: transcribe_batch.sh <视频目录> <输出根目录> [模型] [分片 k/n]}"
MODEL="${3:-${WHISPER_MODEL:-medium}}"
SHARD_K="${4:-1}"
SHARD_N="${4:+${4#*/}}"
SHARD_K="${4:+${4%%/*}}"
SHARD_N="${SHARD_N:-1}"

SCRIPT="/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py"
export HF_HOME="${HF_HOME:-/root/.hermes/whisper-models/models}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
export WHISPER_MODEL="$MODEL"
export WHISPER_LANGUAGE="${WHISPER_LANGUAGE:-zh}"
export WHISPER_BEAM="${WHISPER_BEAM:-5}"
export WHISPER_COND_PREV="${WHISPER_COND_PREV:-1}"

mkdir -p "$OUT_ROOT"
chmod 755 "$OUT_ROOT"
LOG="$OUT_ROOT/_progress.log"
touch "$LOG"
chmod 644 "$LOG"

total=$(find "$VIDEO_DIR" -maxdepth 1 -type f \( -iname '*.mp4' -o -iname '*.mkv' -o -iname '*.mov' \) | wc -l)
done_n=$(grep -c '^DONE' "$LOG" 2>/dev/null || echo 0)
echo "=== 批量转写开始 $(date '+%F %T') 模型=$MODEL 语言=$WHISPER_LANGUAGE 共 $total 个视频（已完成 $done_n）===" | tee -a "$LOG"

i=0
find "$VIDEO_DIR" -maxdepth 1 -type f \( -iname '*.mp4' -o -iname '*.mkv' -o -iname '*.mov' \) -print0 \
  | sort -z | while IFS= read -r -d '' v; do
    i=$((i+1))
    if [ "$SHARD_N" -gt 1 ] && [ $(( (i - 1) % SHARD_N + 1 )) -ne "$SHARD_K" ]; then
        continue   # 多进程分片：本进程只处理属于自己的那些
    fi
    base=$(basename "$v")
    name="${base%.*}"
    out="$OUT_ROOT/$name"
    mkdir -p "$out"; chmod 755 "$out"
    if [ -f "$out/${name}_转写.json" ]; then
        echo "[$i/$total] SKIP  $base（已转写）" | tee -a "$LOG"
        continue
    fi
    t0=$(date +%s)
    echo "[$i/$total] START $base $(date '+%T')" | tee -a "$LOG"
    if python3.11 "$SCRIPT" "$v" "$out" >>"$out/_transcribe.log" 2>&1; then
        dt=$(( $(date +%s) - t0 ))
        echo "DONE [$i/$total] $base 耗时 ${dt}s" | tee -a "$LOG"
    else
        dt=$(( $(date +%s) - t0 ))
        echo "FAIL [$i/$total] $base 耗时 ${dt}s（详见 $out/_transcribe.log）" | tee -a "$LOG"
    fi
    chmod -R u+rw,go+r "$out" 2>/dev/null
done

echo "=== 批量转写结束 $(date '+%F %T') 成功 $(grep -c '^DONE' "$LOG") / $total ===" | tee -a "$LOG"
