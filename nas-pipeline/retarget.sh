#!/bin/bash
# 改路径：新机器的用户名 / 数据根不同时，装之前先跑这个
#
#   bash retarget.sh /home/alice                 # 只替换 家目录，数据根仍是 /root/.hermes
#   bash retarget.sh /home/alice /opt/hermes     # 家目录 + 数据根都换
#   加 --apply 才真改；不加只打印会改哪些文件
#
# 替换范围：files/ 下的代码与 skill 文档（不含 docs/ 里那两份历史说明）
set -euo pipefail
PKG="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NEW_HOME="${1:?用法: bash retarget.sh <新家目录> [新数据根] [--apply]}"
NEW_DATA="${2:-/root/.hermes}"
APPLY="no"
for a in "$@"; do [[ "$a" == "--apply" ]] && APPLY="yes"; done
[[ "$NEW_DATA" == "--apply" ]] && NEW_DATA=/root/.hermes

OLD_HOME="/home/your-user"
OLD_DATA="/root/.hermes"

echo "家目录:   $OLD_HOME  →  $NEW_HOME"
echo "数据根:   $OLD_DATA  →  $NEW_DATA"
echo "模式:     $([[ $APPLY == yes ]] && echo 写入 || echo 预览)"
echo

mapfile -t HIT < <(grep -rlF -e "$OLD_HOME" -e "$OLD_DATA" "$PKG/files" 2>/dev/null || true)
printf '受影响文件 %d 个:\n' "${#HIT[@]}"
for f in "${HIT[@]}"; do printf '  %-72s %s 处\n' "${f#$PKG/}" "$(grep -cF -e "$OLD_HOME" -e "$OLD_DATA" "$f")"; done

if [[ "$APPLY" != yes ]]; then
  echo; echo "预览结束。确认后加 --apply 执行（会自动重算 CHECKSUMS.sha256）"; exit 0
fi

for f in "${HIT[@]}"; do
  sed -i "s|$OLD_HOME|$NEW_HOME|g; s|$OLD_DATA|$NEW_DATA|g" "$f"
done

mkdir -p "$NEW_HOME/笔记"
echo "✓ 已替换 ${#HIT[@]} 个文件"
: > "$PKG/CHECKSUMS.sha256"
while IFS= read -r f; do (cd "$PKG" && sha256sum "${f#$PKG/}") >> "$PKG/CHECKSUMS.sha256"; done \
  < <(find "$PKG/files" -type f | sort)
echo "✓ CHECKSUMS.sha256 已重算"
cat <<EOT

下一步：
  sudo bash install.sh
  mkdir -p "$NEW_HOME/笔记/视频转写工作区"
  确认 vault 路径：$NEW_HOME/笔记/Ai和我的学习笔记
  若 vault 名不同：sed -i "s|$NEW_HOME/笔记/Ai和我的学习笔记|<新vault>|g" \\
     files/root/.hermes/sync_files.py files/usr/local/bin/sync-notes.sh
EOT
