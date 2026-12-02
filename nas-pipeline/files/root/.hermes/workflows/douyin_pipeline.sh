#!/bin/bash
# 抖音视频下载+转写快捷脚本
# 用法: bash douyin_pipeline.sh <抖音链接> [画质: 1080p|4k|720p|wf]

QUALITY="${2:-1080p}"
VENV_PYTHON="/usr/bin/python3.11"
PIPELINE_SCRIPT="/root/.hermes/workflows/video_pipeline.py"
export HERMES_DATA_ROOT="${HERMES_DATA_ROOT:-/root/.hermes}"

if [ -z "$1" ]; then
    echo "用法: bash douyin_pipeline.sh <抖音链接> [画质]"
    echo "画质: 1080p(默认), 4k, 720p, wf"
    exit 1
fi

echo "🚀 开始处理: $1 (画质: $QUALITY)"
$VENV_PYTHON $PIPELINE_SCRIPT "$1" --quality "$QUALITY"

echo "✅ 下载+转写完成。AI 整理笔记后需手动运行:"
echo "   /root/.hermes/workflows/copy_note_to_vault.sh"
echo "   /usr/local/bin/sync-notes.sh"
