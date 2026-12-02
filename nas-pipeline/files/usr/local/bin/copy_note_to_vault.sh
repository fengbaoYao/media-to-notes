#!/bin/bash
# copy_note_to_vault.sh
# AI 整理笔记后，将 *_笔记*.md 从转写工作区复制到 Obsidian vault 视频/ 目录

WORKSPACE="/home/your-user/笔记/视频转写工作区"
VAULT="/home/your-user/笔记/Ai和我的学习笔记/视频"

if [ ! -d "$WORKSPACE" ]; then
    echo "❌ 工作区不存在: $WORKSPACE"
    exit 1
fi

mkdir -p "$VAULT"

copied=0
for dir in "$WORKSPACE"/*/; do
    [ -d "$dir" ] || continue
    video_name=$(basename "$dir")
    # 找 *_笔记.md 和 *_笔记V2.md
    for note in "$dir"/*_笔记.md "$dir"/*_笔记V2.md; do
        if [ -f "$note" ]; then
            dest="$VAULT/$(basename "$note")"
            cp "$note" "$dest"
            echo "📄 $(basename "$note") → vault/"
            ((copied++))
        fi
    done
done

echo "✅ 完成，$copied 个笔记文件复制到 vault"
