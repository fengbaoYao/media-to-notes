#!/bin/bash
# NAS ↔ 七牛云 Kodo 双向文件同步 (3-way merge)
#
# 主流程：调用 sync_files.py 执行 3-way merge 双向同步
# 视频拍平：视频/*.md → 远程 视频/ 目录（只推一次，追踪文件防重推）
#
# 算法对齐 Obsidian Remotely Save 插件，确保 NAS 和 Mac 能通过 Kodo 安全双向同步。

LOCAL_VAULT="/home/your-user/笔记/Ai和我的学习笔记"
VIDEO_FLAT="/tmp/sync-notes-flat"
REMOTE_VIDEO_PREFIX="qiniu:nas-transcripts/Ai和我的学习笔记/视频"
LOG="/var/log/sync-notes.log"
SYNC_ENGINE="/root/.hermes/sync_files.py"

echo "=== $(date) ===" >> "$LOG"

# ---- 1. 双向同步 vault（3-way merge） ----
python3 "$SYNC_ENGINE" --vault "$LOCAL_VAULT" --log "$LOG" --push-only >> "$LOG" 2>&1

# ---- 2. 拍平推送视频笔记（只推一次：追踪文件防重推） ----
# 视频笔记由 NAS 转写流程生成，只需要推送，不需要双向。
# 用 /tmp/video_synced.txt 记录已推送的文件路径（绝对路径），
# 即使远端被 Mac 删除，已推送过的文件也不会重新上传。
VIDEO_TRACK="/tmp/video_synced.txt"
touch "$VIDEO_TRACK"

rm -rf "$VIDEO_FLAT"
mkdir -p "$VIDEO_FLAT"
PUSHED_COUNT=0

for f in "$LOCAL_VAULT/视频"/*.md; do
    [ -f "$f" ] || continue
    if ! grep -Fxq "$f" "$VIDEO_TRACK"; then
        cp -p "$f" "$VIDEO_FLAT/"
        echo "$f" >> "$VIDEO_TRACK"
        PUSHED_COUNT=$((PUSHED_COUNT + 1))
    fi
done 2>/dev/null

if [ "$PUSHED_COUNT" -gt 0 ]; then
    echo "  Video sync: pushing ${PUSHED_COUNT} new file(s)" >> "$LOG"
    rclone copy "$VIDEO_FLAT" "$REMOTE_VIDEO_PREFIX/" \
      --verbose --log-file="$LOG" 2>&1
else
    echo "  Video sync: no new files" >> "$LOG"
fi

rm -rf "$VIDEO_FLAT"
echo "✅ sync done" >> "$LOG"
