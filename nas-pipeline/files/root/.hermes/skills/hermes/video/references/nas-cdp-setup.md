# NAS CDP Setup Guide

## Why CDP?

On NAS, video_pipeline.py downloads Douyin/TikTok videos using Playwright's CDP
(Chrome DevTools Protocol) mode. This requires a running Chrome/Chromium instance
with `--remote-debugging-port` before the pipeline starts.

## Quick Start

```bash
# 1. Start Chrome headless with CDP
/root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh start

# 2. Verify it's running
/root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh status

# 3. Run the video pipeline (CDP URL auto-detected via environment)
CHROME_CDP_URL=http://127.0.0.1:9222 \
  /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py \
  "https://www.douyin.com/video/..." --quality 1080p --model medium
```

## Status Management

```bash
# Check if Chrome CDP is running
./scripts/start-chrome-cdp.sh status

# Stop Chrome CDP
./scripts/start-chrome-cdp.sh kill

# Restart (kill + start)
./scripts/start-chrome-cdp.sh restart
```

## Manual Start (if script unavailable)

```bash
/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome \
  --headless \
  --remote-debugging-port=9222 \
  --no-sandbox \
  --disable-gpu \
  --disable-dev-shm-usage
```

## Common Pitfalls

### 1. CDP URL not set
Error message: `CDP connect failed at None`
→ Forgot to set `CHROME_CDP_URL=http://127.0.0.1:9222` or Chrome isn't started.

### 2. Stale Chrome from previous session
If the download fails with port already in use, kill the old instance:
```bash
/root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh kill
/root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh start
```

### 3. CDP port behind proxy
If the NAS uses a proxy that interferes with `127.0.0.1` connections,
use `--disable-features=ChromeWhatsNewUI` and verify connectivity:
```bash
curl -s http://127.0.0.1:9222/json/version
```

## Background Process Lifecycle

Since video downloads can take 5-60 seconds, Chrome CDP must stay alive
for the duration of the pipeline. The `start-chrome-cdp.sh` script uses
`nohup` so Chrome persists across session disconnects.

**Recommended workflow**: Start Chrome CDP once, then run multiple
pipelines in sequence before killing it.

## Verifying Cookies (Troubleshooting)

If the download gets stuck or returns no video resources:

1. Check if Chrome CDP is responding:
   ```bash
   curl -s http://127.0.0.1:9222/json/version
   ```

2. Check if douyin_state.json exists and has valid cookies:
   ```bash
   ls -la /root/.hermes/video_download/douyin_state.json
   ```

3. If cookies expired, refresh on Mac:
   ```bash
   # On Mac:
   python3 ~/.hermes/video_download/export_cookies.py --cdp
   scp ~/.hermes/video_download/douyin_state.json root@nas:/root/.hermes/video_download/
   ```
