# 抖音短链接 → 完整 URL 解析

## 问题

`DouYinDownloader.get_video_info(share_url)` 在 NAS 上使用 headless Chromium 时，
短链接 `https://v.douyin.com/uXRqPK74Cg8/` 会超时（30s timeout），
但完整 URL `https://www.douyin.com/video/7638668785125313818` 可以正常加载。

## 原因

短链接经多次 302 重定向跳转到 `iesdouyin.com` 国际域名，
headless Chromium 在该过程中被反爬检测识别并挂起，
直至 30s 超时。

```
v.douyin.com/xxx
  → 302: www.iesdouyin.com/share/video/{id}/?...  (反爬检测)
  → headless 挂起 → Timeout
```

## 解决方案

### 1. 用 curl 解析短链接（推荐）

```bash
FULL_URL=$(curl -sL -o /dev/null -w "%{url_effective}" "https://v.douyin.com/uXRqPK74Cg8/")
echo "$FULL_URL"
# → https://www.douyin.com/video/7638668785125313818
```

参数说明：
- `-s` — 静默模式
- `-L` — 跟随重定向
- `-o /dev/null` — 丢弃响应体
- `-w "%{url_effective}"` — 输出最终 URL

### 2. 将完整 URL 传给下载器

```python
full_url = "https://www.douyin.com/video/7638668785125313818"
async with DouYinDownloader(state_file="...") as dl:
    info = await dl.get_video_info(full_url)  # ✅ 正常工作
```

### 3. Python 中自动解析

```python
import subprocess, json

def resolve_douyin_url(short_url: str) -> str:
    result = subprocess.run(
        ["curl", "-sL", "-o", "/dev/null", "-w", "%{url_effective}", short_url],
        capture_output=True, text=True, timeout=15
    )
    return result.stdout.strip()
```

### 4. 传给 video_pipeline.py

```bash
SHORT_URL="https://v.douyin.com/uXRqPK74Cg8/"
FULL_URL=$(curl -sL -o /dev/null -w "%{url_effective}" "$SHORT_URL")
HERMES_DATA_ROOT=/root/.hermes /usr/bin/python3.11 \
  /root/.hermes/workflows/video_pipeline.py --list-qualities "$FULL_URL"
```

## 验证记录

| 测试 | 结果 |
|------|------|
| 短链接 + headless Playwright | ❌ Timeout 30s |
| 完整 URL + headless Playwright | ✅ < 5s 加载 |
| 短链接 + full Chrome（非 headless） | ✅ 可加载（桌面端） |
| curl 解析短链接 | ✅ < 0.5s |
| 完整 URL + `--quality 1080p` | ✅ 下载成功 53MB |

## 注意事项

- Cookies 有效期约 30 天（当前 douyin_state.json 为 2026-04-26 导出）
- 即使 cookies 过期，curl 解析短链接仍然可用（不需要登录态）
- Playwright storage_state 加载 cookies 不会影响 URL 解析结果
- 短链接超时问题在多种 headless 配置下均出现（Chromium 1208 和 1217），说明是反爬逻辑层面而非版本问题
