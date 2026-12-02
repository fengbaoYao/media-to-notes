#!/bin/bash
# Start Playwright Chromium headless with CDP on NAS
# Required before running video_pipeline.py on NAS.
#
# Usage:
#   ./start-chrome-cdp.sh              # start in background
#   ./start-chrome-cdp.sh --status     # check if running
#   ./start-chrome-cdp.sh --kill       # stop Chrome
#
# After starting, set CHROME_CDP_URL and run video_pipeline.py:
#   CHROME_CDP_URL=http://127.0.0.1:9222 video_pipeline.py <url> --quality 1080p

CDP_PORT="${CHROME_CDP_PORT:-9222}"
CHROME_PATH="/root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome"
PID_FILE="/tmp/chrome-cdp-${CDP_PORT}.pid"

check_running() {
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "✅ Chrome CDP running (PID $pid, port $CDP_PORT)"
            return 0
        else
            echo "⚠️  Stale PID file (PID $pid). Removing."
            rm -f "$PID_FILE"
            return 1
        fi
    fi
    # Also check port directly
    if curl -s "http://127.0.0.1:${CDP_PORT}/json/version" >/dev/null 2>&1; then
        echo "✅ Chrome CDP responding on port ${CDP_PORT} (no PID file)"
        return 0
    fi
    return 1
}

case "${1:-start}" in
    start)
        if check_running; then
            echo "Chrome CDP already running. Use --restart to force restart."
            exit 0
        fi
        echo "🚀 Starting Chrome headless on port ${CDP_PORT}..."
        nohup "$CHROME_PATH" \
            --headless \
            --remote-debugging-port="$CDP_PORT" \
            --no-sandbox \
            --disable-gpu \
            --disable-dev-shm-usage \
            --disable-extensions \
            --disable-background-networking \
            >/tmp/chrome-cdp.log 2>&1 &
        pid=$!
        echo $pid > "$PID_FILE"
        # Wait for it to be ready
        sleep 3
        if check_running; then
            echo "✅ Chrome CDP started (PID $pid)"
            echo "   Set: export CHROME_CDP_URL=http://127.0.0.1:${CDP_PORT}"
        else
            echo "❌ Chrome failed to start. Check /tmp/chrome-cdp.log"
            exit 1
        fi
        ;;
    status|--status)
        if check_running; then
            curl -s "http://127.0.0.1:${CDP_PORT}/json/version" | \
                python3 -c "import sys,json; d=json.load(sys.stdin); print(f'Browser: {d[\"Browser\"]}'); print(f'V8: {d[\"V8-Version\"]}')" 2>/dev/null
        else
            echo "❌ Chrome CDP not running on port ${CDP_PORT}"
            exit 1
        fi
        ;;
    kill|stop|--kill)
        if [ -f "$PID_FILE" ]; then
            pid=$(cat "$PID_FILE")
            kill "$pid" 2>/dev/null && echo "✅ Chrome CDP stopped (PID $pid)" || echo "⚠️  Could not kill PID $pid"
            rm -f "$PID_FILE"
        else
            # Kill by port
            pkill -f "remote-debugging-port=${CDP_PORT}" 2>/dev/null && echo "✅ Chrome CDP stopped" || echo "⚠️  No Chrome CDP found on port ${CDP_PORT}"
        fi
        ;;
    restart|--restart)
        "$0" --kill
        sleep 1
        "$0" start
        ;;
    *)
        echo "Usage: $0 [start|status|kill|restart]"
        echo "  start    — Start Chrome headless with CDP (default)"
        echo "  status   — Check if Chrome CDP is running"
        echo "  kill     — Stop Chrome CDP"
        echo "  restart  — Restart Chrome CDP"
        exit 1
        ;;
esac
