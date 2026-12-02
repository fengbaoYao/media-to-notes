#!/bin/bash
# 转写系统一键还原（代码 + Python 依赖 + 目录权限）
#
#   sudo bash install.sh              # 还原到 /（与 NAS 路径完全一致）
#   sudo bash install.sh --dry-run    # 只看会写哪些文件
#   sudo TARGET=/opt/migrate bash install.sh   # 装到别的前缀（之后要跑 retarget.sh）
set -euo pipefail

PKG="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${TARGET:-/}"
DRY=""
[[ "${1:-}" == "--dry-run" ]] && DRY="--dry-run"

[[ "$(id -u)" == 0 ]] || { echo "❌ 需要 root"; exit 1; }
command -v rsync >/dev/null || { echo "❌ 缺 rsync：apt-get install -y rsync"; exit 1; }

echo "== 1/5 还原代码 → $TARGET"
# shellcheck disable=SC2086
rsync -a $DRY --info=stats1 "$PKG/files/" "$TARGET"
if [[ -n "$DRY" ]]; then echo "(dry-run 结束，未写任何文件)"; exit 0; fi

echo "== 2/5 目录与权限"
mkdir -p /root/.hermes/{tmp,downloads,cache,logs,whisper-models/models}
mkdir -p "/home/your-user/笔记/视频转写工作区"
chmod 755 /root/.hermes /root/.hermes/tmp /root/.hermes/downloads
chmod 755 "/home/your-user/笔记/视频转写工作区"
find /root/.hermes/scripts /root/.hermes/workflows \
     /root/.hermes/skills/hermes/video /root/.hermes/skills/media/podcast-download-transcribe \
     -name "*.sh" -exec chmod 755 {} + 2>/dev/null || true
chmod 755 /usr/local/bin/sync-notes.sh /usr/local/bin/copy_note_to_vault.sh 2>/dev/null || true

echo "== 3/5 Python 依赖（PEP 668：--break-system-packages）"
pip3 install -r "$PKG/requirements.txt" --break-system-packages

echo "== 4/5 系统依赖"
command -v ffmpeg >/dev/null || apt-get update && apt-get install -y ffmpeg
if python3 -c "import playwright" 2>/dev/null; then
    playwright install chromium || echo "⚠️ Chromium 下载失败：可复用旧机器 ~/.cache/ms-playwright 目录"
else
    echo "⚠️ playwright 未安装，跳过浏览器下载"
fi

echo "== 5/5 剩下的手工步骤"
cat <<'EOT'
1) 凭据：cp .env.example /root/.hermes/.env  并填 DEEPSEEK_API_KEY
2) 七牛：把 [qiniu] remote 写回 ~/.config/rclone/rclone.conf（模板见 rclone.conf.example）
         验证：rclone lsd qiniu:nas-transcripts
3) 登录态（不在包里，需单独拷）：/root/.hermes/video_download/douyin_state.json、/root/.hermes/xhs_state.json
4) 模型：bash fetch-models.sh     # 走 hf-mirror，large-v3 ≈ 2.9 GB
5) 冒烟：bash smoke-test.sh <任意有 人声 的 30 秒以上视频>
6) 新机器用户名/数据根不同：装之前先 bash retarget.sh <新家目录> <新数据根> --apply
EOT
