#!/usr/bin/env python3.11
"""从教学视频里抽取「幻灯片关键帧」（场景切换 + 去重 + 去纯人脸/近黑帧），产出图片与索引。

用法:
  python3.11 extract_slides.py --video <视频> --out-dir <图片目录> [--prefix 05] \
      [--scene 0.30] [--min-gap 12] [--max-frames 26] [--width 1280] [--sheet 联系表.jpg]

产物：
  <out-dir>/<prefix>_<mmss>.jpg      保留的关键帧（时间戳命名）
  <sheet>                            联系表（带序号+时间，供人工/模型挑选）
  <out-dir>/frames_index.json        帧索引：序号/时间/文件名/差异分/尺寸
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def fmt(sec):
    sec = int(sec)
    return f'{sec // 60:02d}{sec % 60:02d}'


def run_ffmpeg(video, tmpdir, scene, width):
    meta = Path(tmpdir) / 'meta.txt'
    out = Path(tmpdir) / 'f_%05d.jpg'
    vf = (f"select='gt(scene,{scene})',metadata=print:file={meta},"
          f"scale={width}:-2")
    cmd = ['ffmpeg', '-v', 'error', '-i', str(video), '-vf', vf,
           '-fps_mode', 'vfr', '-q:v', '3', str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        print('ffmpeg 失败:', r.stderr[-800:])
        return [], []
    times = []
    for line in meta.read_text(errors='replace').splitlines():
        m = re.search(r'pts_time:([0-9.]+)', line)
        if m:
            times.append(float(m.group(1)))
    frames = sorted(Path(tmpdir).glob('f_*.jpg'))
    return times, frames


def gray_small(path, size=48):
    im = Image.open(path).convert('L').resize((size, size))
    return np.asarray(im, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--prefix', default='')
    ap.add_argument('--scene', type=float, default=0.30)
    ap.add_argument('--min-gap', type=float, default=12.0, help='两张保留帧的最小时间间隔（秒）')
    ap.add_argument('--max-frames', type=int, default=26)
    ap.add_argument('--width', type=int, default=1280)
    ap.add_argument('--diff-threshold', type=float, default=6.0, help='与上一张保留帧的平均灰度差阈值')
    ap.add_argument('--sheet', default='', help='联系表输出路径')
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(out_dir, 0o755)
    tmpdir = tempfile.mkdtemp(prefix='slides_')
    times, frames = run_ffmpeg(args.video, tmpdir, args.scene, args.width)
    print(f'场景切换候选: {len(frames)} 帧 / {len(times)} 个时间点', flush=True)
    if not frames:
        return 1

    kept = []          # (time, tmp_path)
    prev = None
    for t, f in zip(times, frames):
        if kept and t - kept[-1][0] < args.min_gap:
            continue
        g = gray_small(f)
        if g.std() < 4.0:          # 近乎纯色（切换黑帧）
            continue
        if prev is not None and float(np.abs(g - prev).mean()) < args.diff_threshold:
            continue
        kept.append((t, f))
        prev = g

    if len(kept) > args.max_frames:   # 太多则按时间均匀抽样
        step = len(kept) / args.max_frames
        kept = [kept[int(i * step)] for i in range(args.max_frames)]
    print(f'初筛保留: {len(kept)} 帧', flush=True)

    prefix = (args.prefix + '_') if args.prefix else ''
    index = []
    for i, (t, src) in enumerate(kept, 1):
        name = f'{prefix}{fmt(t)}.jpg'
        dst = out_dir / name
        im = Image.open(src)
        if im.width > args.width:
            im = im.resize((args.width, int(im.height * args.width / im.width)), Image.LANCZOS)
        im.convert('RGB').save(dst, 'JPEG', quality=86, optimize=True)
        os.chmod(dst, 0o644)
        index.append({'idx': i, 'time': fmt(t), 'sec': round(t, 1), 'file': name,
                      'w': im.width, 'h': im.height, 'kb': round(dst.stat().st_size / 1024)})

    (out_dir / 'frames_index.json').write_text(
        json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8')
    for r in index:
        print(f"  {r['idx']:02d}  [{r['time'][:2]}:{r['time'][2:]}]  {r['file']}  {r['kb']}KB", flush=True)

    # 联系表
    if args.sheet:
        cols = 5
        rows = (len(index) + cols - 1) // cols
        tw, th, pad, cap = 320, 180, 6, 18
        sheet = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + cap + pad) + pad), 'white')
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(index):
            im = Image.open(out_dir / r['file']).resize((tw, th))
            x = pad + (i % cols) * (tw + pad)
            y = pad + (i // cols) * (th + cap + pad)
            sheet.paste(im, (x, y))
            d.text((x + 2, y + th + 2), f"#{r['idx']:02d} {r['time'][:2]}:{r['time'][2:]}", fill='black')
        sheet.save(args.sheet, 'JPEG', quality=80)
        os.chmod(args.sheet, 0o644)
        print('联系表:', args.sheet, flush=True)

    shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
