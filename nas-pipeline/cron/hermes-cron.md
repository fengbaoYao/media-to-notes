# Hermes 定时任务（转写看门狗）怎么恢复

## 结论先说

迁移当天 NAS 上的 `~/.hermes/cron/jobs.json` 里**只剩 1 个任务**（「记忆审查与精简」，每 7 天），
转写相关的看门狗都是**一次性、交付后即删**的，所以没有"要备份的 cron 配置"。
需要时按下面的模板重建即可，脚本已在 `files/root/.hermes/scripts/` 里。

## 现有看门狗脚本（都是 no_agent，静默=正常）

| 脚本 | 盯什么 | 输出时机 |
|---|---|---|
| `scripts/dl_watchdog.sh` | 深度学习合集 35 集：下载→转写→纠错 全链路 | 重启了某阶段 / 全部完成 |
| `scripts/xhs_transcribe_watchdog.sh` | 斯坦福课程 目录批量转写 | 进程死 / 单文件失败 / 25 分钟无进度 / 完成 |
| `scripts/watch_jqg_jiang.sh` | 单条长音频（AI炼金术_蒋冠军） | DONE / DEAD / STUCK，每事件只报一次 |
| `scripts/watch_podcast_today.sh` | 单条播客（乱翻书_Today） | 同上 |
| `skills/media/podcast-download-transcribe/templates/watch_transcribe.sh` | 通用模板 | 复制成 `scripts/watch_<短名>.sh` 改 4 个变量 |

## 重建命令（在 Hermes 里对 agent 说，或自己调 cronjob 工具）

```python
cronjob(action='create', name='watch-<短名>', no_agent=True,
        schedule='every 1h', script='watch_<短名>.sh')   # 只传文件名！
```

## 三个坑

1. **`script=` 只认相对文件名**，绝对路径会被拒绝（P15）。文件必须放在 `~/.hermes/scripts/`。
2. **空 stdout = 不打扰**，所以脚本"正常"时必须不打印任何东西；有输出才会推飞书。
3. **交付后记得 `cronjob(action='remove', job_id=...)`**，否则每小时来一次完成通知。

## 检查现状

```bash
python3 -c "import json;d=json.load(open('/root/.hermes/cron/jobs.json'));\
print([(j.get('name'),j.get('schedule'),j.get('enabled')) for j in (d.get('jobs') or d)])"
```
