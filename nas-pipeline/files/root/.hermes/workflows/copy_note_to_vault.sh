#!/bin/bash
# copy_note_to_vault.sh
# 将 AI 整理完成的笔记从转写工作区复制到 Obsidian vault
# 仅复制最终笔记 (*_笔记*.md)，拍平到 vault 视频目录

WORK_DIR="/home/your-user/笔记/视频转写工作区"
VAULT_VIDEO_DIR="/home/your-user/笔记/Ai和我的学习笔记/视频"

mkdir -p "$VAULT_VIDEO_DIR"

find "$WORK_DIR" -maxdepth 2 -name "*_笔记*.md" -exec cp {} "$VAULT_VIDEO_DIR/" \;

echo "✅ 笔记已复制到 vault: $(ls -1 "$VAULT_VIDEO_DIR"/*_笔记*.md 2>/dev/null | wc -l) 个文件"
