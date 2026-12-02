# CDP API 拦截失败回退方案

## 背景

2026-05-17 处理抖音视频时发现：`video_pipeline.py` 下载时报 `Could not capture aweme/detail API` 错误，但 CDP 端口正常（`--list-qualities` 能获取画质选项）。

## 现象

```
[下载] 解析链接: https://www.douyin.com/video/...
[错误] 下载失败: Could not capture aweme/detail API for: ...
```

同时注意进程状态：PID 存在，CPU 几乎为 0，sleeping 状态。

## 根因

`video_pipeline.py` 的下载链路由两层组成：
1. **获取视频信息**：通过 Playwright CDP 浏览器访问抖音页面，拦截 `aweme/detail` API 请求的响应 → 提取视频资源列表
2. **实际下载**：从资源列表中选一个 URL，用 `download_file()` 下载

第 1 步依赖 CDP 浏览器能成功加载抖音页面并拦截到 API 请求。CDP 端口能连（`--list-qualities` 正常工作），是因为 `--list-qualities` 也是走同一条 CDP 路径。但实际下载时可能因为：
- 浏览器会话状态与预期不符（cookies 不全）
- 抖音反爬检测到 headless 浏览器
- CDP 连接在某些条件下（如长连接复用后）异常

导致 API 请求未被拦截到，从而报错。

## 解决方案

直接绕过 CDP 浏览器层，用 Python 异步 API 获取视频信息：

```python
import asyncio
sys.path.insert(0, '/root/.hermes/workflows')
sys.path.insert(0, '/root/.hermes')
from video_download.platforms.douyin import DouYinDownloader
from video_download.models import ResourceType
from video_download.downloader import fetch_sizes, download_file
from video_download.utils import deduplicate_resources

async def download_douyin(url):
    async with DouYinDownloader(
        state_file='/root/.hermes/video_download/douyin_state.json'
    ) as dl:
        info = await dl.get_video_info(url)
        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        # 选目标画质
        target = [r for r in videos if 'normal_720' in r.label][0]
        ok = await download_file(target.urls[0], str(filepath))
```

## 注意事项

- `DouYinDownloader` 的 `state_file` 参数指向 cookies 文件（douyin_state.json）
- 即使 cookies 缺少 `sessionid`，只要 `ttwid` 和 `passport_csrf_token` 有效，API 仍可工作
- `fetch_sizes()` 需要网络，但走的是普通 HTTP 请求，不走浏览器
- 下载完成后记得 `os.chmod(filepath, 0o644)` 修复权限
