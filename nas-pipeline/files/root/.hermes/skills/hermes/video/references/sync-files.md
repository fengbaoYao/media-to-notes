# NAS ↔ Kodo 3-Way Merge Sync

详见 `/root/.hermes/docs/sync-files.md`（用户编写的主文档）。

## 快速参考

**引擎**: `/root/.hermes/sync_files.py` (Python, boto3 S3)
**状态DB**: `/root/.hermes/sync_files.db` (SQLite prevSync)
**包装脚本**: `/usr/local/bin/sync-notes.sh`
**日志**: `/var/log/sync-notes.log`
**Kodo凭证**: `/root/.config/rclone/rclone.conf`

**操作**:
- `python3 /root/.hermes/sync_files.py` — 手动同步
- `python3 /root/.hermes/sync_files.py --dry-run` — 预览
- `python3 /root/.hermes/sync_files.py --resync` — 重置状态
- `tail -50 /var/log/sync-notes.log` — 查看日志

**Cron**: 每天 0:00 (`crontab -l | grep sync`)

**Mac协作**: Obsidian Remotely Save 插件指向同一 Kodo bucket，各自独立维护 prevSync。
