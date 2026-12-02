#!/bin/bash
# 冒烟测试：确认「引擎 + 模型 + 权限」三件事都对
#   bash smoke-test.sh /path/to/有人声的30秒视频.mp4
#   WHISPER_MODEL=medium bash smoke-test.sh ...        # 换档位
#   bash smoke-test.sh --doctor                        # 只体检，不转写
set -uo pipefail

ENGINE=/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py
MODEL="${WHISPER_MODEL:-large-v3}"
HF_HOME="${HF_HOME:-/root/.hermes/whisper-models/models}"
export HF_HOME

echo "=== 1. Python 依赖"
python3.11 - <<'PY' || exit 1
import importlib, sys
need = {"faster_whisper": None, "ctranslate2": None, "onnxruntime": None,
        "av": None, "numpy": None, "httpx": None, "playwright": None}
bad = []
for m in need:
    try:
        mod = importlib.import_module(m)
        print(f"  {m:16s} {getattr(mod, '__version__', 'ok')}")
    except Exception as e:
        bad.append(f"{m}: {e}")
if bad:
    print("❌ 缺包：\n  " + "\n  ".join(bad)); sys.exit(1)
PY

echo "=== 2. 模型缓存（$HF_HOME）"
case "$MODEL" in
  large-*) d="$HF_HOME/models--Systran--faster-whisper-large-v3" ;;
  *)       d="$HF_HOME/models--Systran--faster-whisper-$MODEL" ;;
esac
if [[ -d "$d" ]]; then
  echo "  ✓ $(du -sh "$d" | cut -f1)  $d"
else
  echo "  ❌ 缺模型目录：$d"; echo "     先跑 bash fetch-models.sh"; exit 1
fi

echo "=== 3. 引擎脚本"
[[ -f "$ENGINE" ]] && echo "  ✓ $ENGINE" || { echo "  ❌ 缺 $ENGINE（先跑 install.sh）"; exit 1; }

if [[ "${1:-}" == "--doctor" ]]; then echo "=== 体检通过（未转写）"; exit 0; fi

MEDIA="${1:-}"
if [[ -z "$MEDIA" || ! -f "$MEDIA" ]]; then
  echo "用法: bash smoke-test.sh <媒体文件>   |   bash smoke-test.sh --doctor"; exit 1
fi

echo "=== 4. 转写（$MODEL，VAD 开，beam=5）"
OUT=$(mktemp -d /tmp/smoke.XXXXXX)
time OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}" WHISPER_MODEL="$MODEL" WHISPER_LANGUAGE="${WHISPER_LANGUAGE:-zh}" \
  python3.11 "$ENGINE" "$MEDIA" "$OUT" || { echo "❌ 转写进程失败"; exit 1; }

BASE=$(basename "${MEDIA%.*}")
echo "=== 5. 产物检查（三件套 + 644）"
fail=0
for f in "${BASE}_转写.json" "${BASE}_台词.md" "${BASE}_AI提示词.md"; do
  if [[ -f "$OUT/$f" ]]; then
    perm=$(stat -c %a "$OUT/$f")
    printf "  ✓ %-28s %6s  %s\n" "$f" "$(du -h "$OUT/$f" | cut -f1)" "$perm"
    [[ "$perm" == "644" ]] || { echo "    ⚠️ 权限不是 644（后台进程 umask 坑）"; fail=1; }
  else
    echo "  ❌ 缺 $f"; fail=1
  fi
done

SEG=$(python3.11 -c "import json,sys;print(len(json.load(open(sys.argv[1]))))" "$OUT/${BASE}_转写.json" 2>/dev/null || echo 0)
echo "  分段数: $SEG"
[[ "$SEG" -gt 0 ]] || { echo "  ❌ 0 段：可能是纯音乐（VAD 吃掉）或模型/语言不符"; fail=1; }

echo
if [[ "$fail" == 0 ]]; then
  echo "✅ 冒烟通过。产物在 $OUT"
  echo "   下一步：cp .env.example /root/.hermes/.env 填 key，再试 x_notes_zh.py 生成笔记"
else
  echo "❌ 冒烟未通过（见上）"; exit 1
fi
