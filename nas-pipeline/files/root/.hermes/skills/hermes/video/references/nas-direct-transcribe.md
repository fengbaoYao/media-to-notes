# NAS 直接转写（video_pipeline.py 转写步骤失败时使用）

## 场景

video_pipeline.py 成功下载视频但转写失败，原因是 `transcribe_nas.py` 不存在
（路径: `/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py`）。

## 步骤

1. **定位已下载的视频文件**

   先检查 `/root/.hermes/downloads/`，如果为空，检查用户笔记目录：
   ```bash
   find /home/your-user/笔记/downloads/ -mmin -30 -name "*.mp4"
   # 或更广泛的搜索
   find /home/ -mmin -10 -name "*.mp4" 2>/dev/null
   ```

2. **获取视频信息**
   ```bash
   VIDEO_PATH="/path/to/下载的视频.mp4"
   VIDEO_NAME=$(basename "$VIDEO_PATH" .mp4)
   OUTPUT_DIR="/home/your-user/笔记/视频转写工作区/$VIDEO_NAME"
   mkdir -p "$OUTPUT_DIR"
   ```

3. **写入转写脚本到 /tmp/（而非 Python -c 内联，避免中文编码问题）**

   将转写代码写入 `/tmp/transcribe_video.py`，内容如下：

   ```python
   #!/usr/bin/env python3
   import os, sys, json, time

   os.umask(0o022)
   os.environ["HF_HOME"] = "/root/.hermes/whisper-models/models"

   from faster_whisper import WhisperModel

   VIDEO_PATH = "..."  # 替换
   VIDEO_NAME = "..."  # 替换
   OUTPUT_BASE = "/home/your-user/笔记/视频转写工作区"
   WHISPER_MODEL = "medium"  # 根据语言选择
   WHISPER_LANG = "zh"       # 中文用zh，英文留空auto检测

   output_dir = os.path.join(OUTPUT_BASE, VIDEO_NAME)
   os.makedirs(output_dir, exist_ok=True)

   model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8",
                        local_files_only=True,
                        download_root="/root/.hermes/whisper-models/models")

   segments, seg_info = model.transcribe(VIDEO_PATH, language=WHISPER_LANG,
                                          beam_size=5, vad_filter=True)
   results = []
   for seg in segments:
       results.append({
           "start": round(seg.start, 2),
           "end": round(seg.end, 2),
           "text": seg.text.strip()
       })

   # 保存 JSON
   with open(os.path.join(output_dir, f"{VIDEO_NAME}_转写.json"), "w", encoding="utf-8") as f:
       json.dump(results, f, ensure_ascii=False, indent=2)

   # 保存台词.md
   with open(os.path.join(output_dir, f"{VIDEO_NAME}_台词.md"), "w", encoding="utf-8") as f:
       f.write(f"# {VIDEO_NAME}\n\n> 模型: {WHISPER_MODEL}\n\n---\n\n")
       for r in results:
           m, s = int(r["start"]//60), int(r["start"]%60)
           f.write(f"**[{m:02d}:{s:02d}]** {r['text']}\n\n")

   # 保存 AI提示词.md
   transcript_text = "\n".join(
       [f"[{int(r['start']//60):02d}:{int(r['start']%60):02d}] {r['text']}" for r in results]
   )
   prompt = f"""你是一个视频笔记整理助手。请根据以下视频转写内容整理笔记：

   【要求】
   1. 按语义分段整理，去除时间戳，合并碎句
   2. 保留视频中的所有观点和细节，不要遗漏，不要归纳总结
   3. 如果视频有清晰的结构，按结构分章节

   【视频信息】
   标题：{VIDEO_NAME}

   【转写内容】
   {transcript_text}"""
   with open(os.path.join(output_dir, f"{VIDEO_NAME}_AI提示词.md"), "w", encoding="utf-8") as f:
       f.write(prompt)

   print(f"\n✅ ALL DONE\n📁 {output_dir}")
   ```

4. **后台执行**
   ```bash
   OMP_NUM_THREADS=4 /usr/bin/python3.11 /tmp/transcribe_video.py
   ```
   使用 `background=true` + `notify_on_complete=true`，timeout 设为 600s。

5. **完成后** → 进入 Phase 2（AI 整理笔记）
