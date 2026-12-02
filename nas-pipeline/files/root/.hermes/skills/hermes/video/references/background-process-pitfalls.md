# Background Process Pitfalls (NAS)

## Problem 1: `-c` Inline Code with Chinese Characters Hangs

**Symptom**: Process starts, VmRSS ~4-5MB, state=S (sleeping), zero CPU. No output ever produced.
Killing the process reveals it never actually executed any Python bytecode.

**Root cause**: `bash -lic` in the background process launcher + Python `-c` with Chinese string literals.
The shell's locale handling with `-lic` (login interactive) seems to interact badly with Unicode
string parsing in the `-c` heredoc, especially when nested quotes and `\n` escape sequences are present.

**Fix**: Always write Python code to a `.py` file before running it in the background:

```bash
# ❌ BROKEN: inline -c with Chinese
/usr/bin/python3.11 -u -c "import json; print('中文')"  # may hang

# ✅ WORKS: .py file
/usr/bin/python3.11 -u /path/to/script.py
```

If you must use `-c`, avoid Chinese string literals entirely. Use English variable names
and inject Chinese at runtime via file reads.

**Detection**: Check process VmRSS. If < 6MB after 10 seconds, the process is stuck:
```bash
cat /proc/$PID/status | grep VmRSS
# If < 6000 kB, kill and restart as .py file
```

---

## Problem 2: File Permissions Set to 0000

**Symptom**: Files created by background processes (`open()`, `os.makedirs()`) have `0000` permissions.
`ls -la` shows `----------` for files and `d---------` for directories. `read_file()` fails.

**Root cause**: The background process `umask` is set to `0777` (or the filesystem's default mask
is being overridden by the process launcher). When Python opens a file, the effective umask
strips all permission bits, resulting in `0000`.

**Fix**: Two options:

Option A — chmod after writing (quick fix):
```python
with open(path, 'w') as f:
    f.write(content)
os.chmod(path, 0o644)
os.chmod(parent_dir, 0o755)
```

Option B — set umask in the script (recommended):
```python
import os
os.umask(0o022)  # 644 for files, 755 for dirs
```

**Detection**: After any background process that writes files, check permissions:
```bash
ls -la $OUTPUT_DIR
# If files show ----------, run:
chmod -R +r $OUTPUT_DIR
```

---

## Problem 3: `OMP_NUM_THREADS` Too High

**Symptom**: Whisper transcription is slow or uses excessive memory despite VmRSS being low.

**Root cause**: Without `OMP_NUM_THREADS` set, CTranslate2 will use all CPU cores (6 on this NAS).
This can cause thread contention, especially on Intel hybrid architectures (P-cores + E-cores).

**Fix**: Always set `OMP_NUM_THREADS=4` when loading WhisperModel:
```bash
OMP_NUM_THREADS=4 /usr/bin/python3.11 -u script.py
```

---

## Problem 4: Output Not Visible During Polling

**Symptom**: `process(action="poll")` shows `output_preview: ""` even though the process
is actively producing output. Output only becomes visible in the completion notification.

**Root cause**: The stdout pipe buffer between the background process and the process manager
isn't flushed until the process exits. Using `flush=True` on print statements or `-u` flag
doesn't guarantee immediate visibility.

**Workaround**: Don't rely on `output_preview` during polling for Python background processes.
Use one of these:
- Kill the process to see accumulated output
- Write progress to a log file and read it separately
- Add a periodic status file update that can be checked with `tail`

**Recommendation**: Just wait for `notify_on_complete`. For long-running processes (>10 min),
add periodic progress logging to a file:
```python
import json
with open('/tmp/transcribe_progress.json', 'w') as f:
    json.dump({"segments": len(results), "elapsed": time.time()-start}, f)
```

---

## Problem 5: Environment Variables Not Inherited by Background Process

**Symptom**: A command that works perfectly in the foreground (e.g. `video_pipeline.py` with CDP mode)
fails when run in the background with `endpoint_url: expected string, got undefined` or similar
"missing env var" errors.

**Root cause**: Background processes spawned via `terminal(action="run", background=true)`
run in a **new minimal shell session** that does NOT inherit environment variables set in the
current agent session or shell. Even if `export CHROME_CDP_URL=...` was run earlier, the
background process doesn't see it.

**Fix**: Always inline environment variables in the command string itself:

```bash
# ❌ BROKEN: relies on inherited env
terminal(command="cd /root/.hermes && /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <URL> --quality 1080p", background=true)

# ✅ WORKS: env var inlined
terminal(command="CHROME_CDP_URL=http://127.0.0.1:9222 /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <URL> --quality 1080p", background=true)
```

**Scope**: This affects ALL environment variables, not just `CHROME_CDP_URL`:
- `OMP_NUM_THREADS`
- `HF_HOME` / `HF_ENDPOINT`
- `HERMES_DATA_ROOT`
- Any custom env var

**Detection**: Before running a background command, check what env vars the pipeline needs,
then inline them. If a foreground run works but the same command in background fails, this
is the likely cause.

**Rule of thumb**: When using `background=true`, treat every env var as if it doesn't exist.
Inline everything the command needs.
