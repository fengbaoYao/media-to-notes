#!/usr/bin/env python3
"""Read the AI提示词.md content and prepare for note generation."""
from pathlib import Path

output_base = Path("/home/your-user/笔记/视频转写工作区")
# Find the right directory
dirs = [d for d in output_base.iterdir() if "沉默" in d.name]
if not dirs:
    print("No matching directory found")
    exit(1)

d = dirs[0]
print(f"Directory: {d}", flush=True)

files = list(d.iterdir())
for f in files:
    print(f"  {f.name} ({f.stat().st_size} bytes)", flush=True)

# Read AI提示词
ai_file = [f for f in files if "AI提示词" in f.name]
if ai_file:
    content = ai_file[0].read_text(encoding='utf-8')
    print(f"\n--- AI提示词内容 ({len(content)} chars) ---", flush=True)
    print(content, flush=True)
