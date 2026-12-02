#!/bin/bash
# 包自检：语法、敏感文件、完整性
#   bash verify-package.sh
set -uo pipefail
PKG="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PKG" || exit 1
fail=0

echo "=== 1. Python 语法"
python3 -m compileall -q files >/dev/null 2>&1 && echo "  ✓ 全部 .py 通过" || { echo "  ❌ py 语法错误"; fail=1; }
find files -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null

echo "=== 2. Shell 语法"
n=0
while IFS= read -r f; do
  bash -n "$f" || { echo "  ❌ $f"; fail=1; }
  n=$((n+1))
done < <(find files -name "*.sh"; echo install.sh; echo fetch-models.sh; echo smoke-test.sh; echo retarget.sh)
echo "  ✓ $n 个脚本"

echo "=== 3. 敏感文件 / 大文件扫描"
bad=$(find files -type f \( -name ".env" -o -name "*state*.json" -o -name "rclone.conf" \
      -o -name "*.onnx" -o -name "*.bin" -o -name "*.mp4" -o -name "*.mp3" -o -name "*.m4a" \
      -o -name "*.log" -o -name "*.pyc" \) 2>/dev/null)
[[ -z "$bad" ]] && echo "  ✓ 无 .env / 登录态 / 模型 / 媒体 / 日志 / pyc" || { echo "  ❌ 混入："; echo "$bad"; fail=1; }

big=$(find . -type f -size +2M -not -name "*.tar.gz")
[[ -z "$big" ]] && echo "  ✓ 无 >2 MB 文件" || { echo "  ⚠️ 大文件："; echo "$big"; }

echo "=== 3b. 权限审计（本机 umask=0777，新建文件容易变 000）"
zero=$(find . \( -type f -o -type d \) -perm 000 2>/dev/null)
if [[ -z "$zero" ]]; then echo "  ✓ 无 000 权限"
else
  echo "  ❌ 以下条目权限为 000："; echo "$zero"
  echo "     修：chmod -R u+rwX,go+rX . && find . -type d -exec chmod 755 {} +"; fail=1
fi

echo "=== 4. 明文密钥扫描"
leak=$(grep -rInE "sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|secret_access_key *= *[A-Za-z0-9]{16,}" \
       --include="*.py" --include="*.sh" --include="*.md" --include="*.txt" . 2>/dev/null | grep -v "sk-xxxx")
[[ -z "$leak" ]] && echo "  ✓ 未发现真实密钥" || { echo "  ❌ 疑似密钥："; echo "$leak"; fail=1; }

echo "=== 5. 校验和"
if [[ -f CHECKSUMS.sha256 ]]; then
  sha256sum -c CHECKSUMS.sha256 --quiet && echo "  ✓ $(wc -l < CHECKSUMS.sha256) 个文件一致" || { echo "  ❌ 校验失败"; fail=1; }
else
  echo "  (未生成 CHECKSUMS.sha256)"
fi

echo
echo "文件数: $(find files -type f | wc -l)   包大小: $(du -sh . | cut -f1)"
[[ "$fail" == 0 ]] && echo "✅ 包自检通过" || { echo "❌ 包自检有问题"; exit 1; }
