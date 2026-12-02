#!/usr/bin/env bash
# Run 2 shards of the transcribe with staggered start (avoid memory spike on simultaneous model load)
set -u
VIDEO="$1"; OUT="$2"; N="${3:-2}"
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$VIDEO")
mkdir -p "$OUT"
export X_MODEL=large-v3 X_LANG=en WHISPER_BEAM=1 OMP_NUM_THREADS=1
python3.11 - "$DUR" "$N" <<'EOF' > /tmp/shard_bounds.txt
import sys
dur=float(sys.argv[1]); n=int(sys.argv[2]); step=dur/n
for i in range(n):
    s = max(0.0, i*step - (5.0 if i>0 else 0.0)); e = dur if i==n-1 else (i+1)*step
    print(i, f"{s:.3f}", f"{e:.3f}")
EOF
cat /tmp/shard_bounds.txt
while read -r IDX S E; do
  if [ -s "$OUT/_shard${IDX}.json" ]; then echo "[skip] shard $IDX exists"; continue; fi
  nohup python3.11 /root/.hermes/tmp/x_shard_one.py "$VIDEO" "$OUT/_shard${IDX}.json" "$IDX" "$S" "$E" 2 >> "$OUT/_shard${IDX}.log" &
  echo "[start] shard $IDX ($S-$E)"
  sleep 75
done < /tmp/shard_bounds.txt
wait
echo "[all shards exited]"
ls -l "$OUT"/_shard*.json 2>/dev/null
