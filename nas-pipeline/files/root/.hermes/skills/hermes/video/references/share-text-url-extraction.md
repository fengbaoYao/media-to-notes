# 抖音分享文本的 URL 提取

## 问题

用户从抖音 App 复制分享文本发到飞书/微信时，纯文本提取不包含视频 URL。

### 原始分享文本格式

```
X.xx 复制打开抖音，看看【作者名】标题... #标签 - 抖音 https://v.douyin.com/XXXXX/ b@N.wF rEU:/ :1pm MM/DD
```

### 飞书/微信渲染后

- `https://v.douyin.com/XXXXX/` → 渲染为可点击链接
- 纯文本提取（Hermes 收到的内容）：只剩前后文字，URL 丢失

### 典型表现

用户发送：
```
2.56 复制打开抖音，看看【未来奇点的作品】Codex一键配置国产大模型... - 抖音 b@N.wF rEU:/ :1pm 02/21
```
URL（位于「抖音」和「b@N.wF」之间）完全消失。

## 正确做法

1. **不要尝试用浏览器搜索** — Douyin 搜索页和 Baidu 都会触发 CAPTCHA
2. **不要尝试用 API 搜索** — DouYinDownloader 只有 `get_video_info(share_url)`，没有搜索方法
3. **直接请用户发 URL** — 回复：「飞书渲染了链接但文字提取中没有 URL，请直接发一下 v.douyin.com 格式的链接」

## 验证

- 2026-06-03 实测：Douyin 搜索页 Playwright 头模式 → 验证码中间页
- 2026-06-03 实测：Baidu 搜索 → 百度安全验证
- 2026-06-03 实测：DouYinDownloader.search_videos() → AttributeError（不存在此方法）
