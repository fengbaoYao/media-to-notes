#!/bin/bash
# 下载 faster-whisper 模型到 HF_HOME（走 hf-mirror，国内可用）
#   bash fetch-models.sh                # 只下 large-v3（推荐，默认档）
#   bash fetch-models.sh medium         # 顺带下 medium（小视频追速度用）
set -euo pipefail

export HF_HOME="${HF_HOME:-/root/.hermes/whisper-models/models}"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
mkdir -p "$HF_HOME"

REPOS="Systran/faster-whisper-large-v3"
[[ "${1:-}" == "medium" ]] && REPOS="Systran/faster-whisper-large-v3 Systran/faster-whisper-medium"

echo "HF_HOME=$HF_HOME"
echo "HF_ENDPOINT=$HF_ENDPOINT"
echo "repo: $REPOS"

python3 - "$HF_HOME" $REPOS <<'PY'
import sys
from huggingface_hub import snapshot_download

hf_home, repos = sys.argv[1], sys.argv[2:]
for repo in repos:
    print(f"[fetch] {repo} → {hf_home}", flush=True)
    path = snapshot_download(repo_id=repo, cache_dir=hf_home)
    print(f"[ok] {path}", flush=True)
PY

du -sh "$HF_HOME"
cat <<'EOT'

⚠️ 关键约束：转写脚本一律 local_files_only=True。
   所以必须下到 HF_HOME 里、且目录名是 models--Systran--faster-whisper-<size>，
   否则进程会静默挂起（RSS<5MB、0% CPU），看起来像卡死。
EOT
