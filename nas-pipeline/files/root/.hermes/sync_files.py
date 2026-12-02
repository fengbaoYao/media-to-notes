#!/usr/bin/env python3
"""
NAS ↔ 七牛云 Kodo 双向文件同步 (3-way merge)

用 3-way merge 算法（local / remote / prevSync）实现真正的双向同步，
算法对齐 Obsidian Remotely Save 插件，确保 NAS 和 Mac 能通过 Kodo 安全地双向同步文件。

状态存储在 SQLite 中（/root/.hermes/sync_files.db），每次同步后更新。

用法:
  python3 sync_files.py                           # 同步默认 vault
  python3 sync_files.py --vault /path/to/vault     # 同步指定 vault
  python3 sync_files.py --dry-run                 # 预览操作，不实际执行
"""

import argparse
import hashlib
import os
import sqlite3
import sys
import time
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import boto3
from botocore.config import Config as BotoConfig

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_VAULT = "/home/your-user/笔记/Ai和我的学习笔记"
DEFAULT_BUCKET = "nas-transcripts"
DEFAULT_REMOTE_PREFIX = "Ai和我的学习笔记"
DB_PATH = os.path.expanduser("~/.hermes/sync_files.db")
LOG_PATH = "/var/log/sync-notes.log"

RCLONE_CONF = os.path.expanduser("~/.config/rclone/rclone.conf")

EXCLUDE_PATTERNS = [
    ".DS_Store",
    ".obsidian/workspace*.json",
    ".trash/",
    ".DS_Store/",
]


# ---------------------------------------------------------------------------
# SQLite helpers
# ---------------------------------------------------------------------------

class SyncStateDB:
    """Persist prevSync state so we can do 3-way merge across runs."""

    def __init__(self, path: str):
        self._path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._migrate()

    def _migrate(self):
        with self._lock:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS prev_sync (
                    rel_path TEXT PRIMARY KEY,
                    local_mtime REAL NOT NULL,
                    local_size INTEGER NOT NULL,
                    remote_etag TEXT NOT NULL,
                    remote_size INTEGER NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS sync_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            self._conn.commit()

    # ---- prevSync CRUD ----

    def load_all(self) -> Dict[str, dict]:
        """Return {rel_path: {local_mtime, local_size, remote_etag, remote_size}}."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT rel_path, local_mtime, local_size, remote_etag, remote_size FROM prev_sync"
            ).fetchall()
        return {
            r["rel_path"]: {
                "local_mtime": r["local_mtime"],
                "local_size": r["local_size"],
                "remote_etag": r["remote_etag"],
                "remote_size": r["remote_size"],
            }
            for r in rows
        }

    def upsert(self, rel_path: str, local_mtime: float, local_size: int,
               remote_etag: str, remote_size: int):
        now = time.time()
        with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO prev_sync (rel_path, local_mtime, local_size, remote_etag, remote_size, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (rel_path, local_mtime, local_size, remote_etag, remote_size, now),
            )
            self._conn.commit()

    def remove(self, rel_path: str):
        with self._lock:
            self._conn.execute("DELETE FROM prev_sync WHERE rel_path = ?", (rel_path,))
            self._conn.commit()

    def clear(self):
        with self._lock:
            self._conn.execute("DELETE FROM prev_sync")
            self._conn.commit()

    # ---- sync meta (generic key-value) ----

    def set_meta(self, key: str, value: str):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO sync_meta (key, value) VALUES (?, ?)",
                (key, value),
            )
            self._conn.commit()

    def get_meta(self, key: str) -> Optional[str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM sync_meta WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row else None


# ---------------------------------------------------------------------------
# Kodo S3 helpers
# ---------------------------------------------------------------------------

def _load_rclone_s3_config(path: str) -> Tuple[str, str, str]:
    """Extract endpoint, access_key_id, secret_access_key from rclone.conf."""
    endpoint = ak = sk = None
    in_section = False
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line == "[qiniu]":
                in_section = True
            elif line.startswith("[") and in_section:
                in_section = False
            elif in_section and "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if k == "endpoint": endpoint = v
                elif k == "access_key_id": ak = v
                elif k == "secret_access_key": sk = v
    if not all([endpoint, ak, sk]):
        raise RuntimeError("Failed to parse qiniu credentials from rclone.conf")
    return endpoint, ak, sk


def _make_s3_client(endpoint: str, ak: str, sk: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=ak,
        aws_secret_access_key=sk,
        region_name="cn-south-1",
        config=BotoConfig(retries={"max_attempts": 3, "mode": "standard"}),
    )


def _should_exclude(rel_path: str) -> bool:
    for pat in EXCLUDE_PATTERNS:
        if pat.endswith("/"):
            if rel_path.startswith(pat) or ("/" + pat) in ("/" + rel_path):
                return True
        else:
            if rel_path == pat or rel_path.endswith("/" + pat):
                return True
    return False


# ---------------------------------------------------------------------------
# State builders
# ---------------------------------------------------------------------------

def build_local_state(vault: str) -> Dict[str, Tuple[float, int]]:
    """Walk local vault, return {rel_path: (mtime, size)} for all .md files."""
    result = {}
    vault = os.path.abspath(vault)
    for dirpath, dirnames, filenames in os.walk(vault):
        rel_dir = os.path.relpath(dirpath, vault)
        if rel_dir == ".":
            rel_dir = ""

        for fname in filenames:
            full = os.path.join(dirpath, fname)
            rel = os.path.join(rel_dir, fname) if rel_dir else fname
            if _should_exclude(rel):
                continue
            try:
                st = os.stat(full)
                result[rel] = (st.st_mtime, st.st_size)
            except OSError:
                continue
    return result


def build_remote_state(s3, bucket: str, prefix: str) -> Dict[str, Tuple[str, int]]:
    """List S3 bucket, return {rel_path: (etag, size)}.

    rel_path is relative to prefix.  ETag is used for change detection
    (single-part upload ETag == MD5 of content).
    """
    result = {}
    paginator = s3.get_paginator("list_objects_v2")
    prefix = prefix.rstrip("/") + "/" if prefix else ""

    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            rel = key[len(prefix):]  # strip prefix
            if not rel or rel.endswith("/"):
                continue  # skip folder markers
            if _should_exclude(rel):
                continue
            etag = (obj.get("ETag") or "").strip('"')
            size = obj["Size"]
            result[rel] = (etag, size)
    return result


# ---------------------------------------------------------------------------
# 3-way merge core
# ---------------------------------------------------------------------------

class Action:
    UPLOAD = "upload"
    DOWNLOAD = "download"
    DELETE_LOCAL = "delete_local"
    DELETE_REMOTE = "delete_remote"
    CONFLICT = "conflict"
    SKIP = "skip"


@dataclass
class SyncAction:
    action: str
    rel_path: str
    local_mtime: float = 0.0
    local_size: int = 0
    remote_etag: str = ""
    remote_size: int = 0
    reason: str = ""
    # For conflict resolution
    winner: str = ""  # "local" or "remote"


def _file_status(current_state, prev_state, key):
    """Determine status of a file relative to prevSync.

    Returns: 'unchanged', 'modified', 'created', 'deleted', 'absent'
    """
    in_current = key in current_state
    in_prev = key in prev_state

    if in_current and in_prev:
        if current_state[key] == prev_state[key]:
            return "unchanged"
        else:
            return "modified"
    elif in_current and not in_prev:
        return "created"
    elif not in_current and in_prev:
        return "deleted"
    else:
        return "absent"


def three_way_merge(
    local_state: Dict[str, Tuple[float, int]],
    remote_state: Dict[str, Tuple[str, int]],
    prev_sync: Dict[str, dict],
    push_only: bool = False,
) -> List[SyncAction]:
    """Compare local / remote / prevSync and produce a list of SyncActions.

    Uses the same 3-way merge decision matrix as Remotely Save.
    When push_only=True, only local changes trigger actions; remote changes are ignored.
    """
    all_paths = set(local_state.keys()) | set(remote_state.keys()) | set(prev_sync.keys())
    actions: List[SyncAction] = []

    # Pre-compute local/remote "previous" views from prevSync
    prev_local = {k: (v["local_mtime"], v["local_size"]) for k, v in prev_sync.items()}
    prev_remote = {k: (v["remote_etag"], v["remote_size"]) for k, v in prev_sync.items()}

    for rel_path in all_paths:
        local_info = local_state.get(rel_path)
        remote_info = remote_state.get(rel_path)

        local_status = _file_status(
            {rel_path: local_info} if local_info else {}, prev_local, rel_path
        )
        # For prev_remote comparison, use ETag+size as the value
        remote_status = _file_status(
            {rel_path: remote_info} if remote_info else {}, prev_remote, rel_path
        )

        # ---- Apply decision matrix ----
        action = _decide(local_status, remote_status, rel_path,
                         local_info, remote_info, push_only)
        actions.append(action)

    return actions


def _decide(local_status: str, remote_status: str, rel_path: str,
            local_info, remote_info, push_only: bool = False) -> SyncAction:
    """Apply the 3-way merge decision matrix for a single file."""

    l_mtime, l_size = local_info if local_info else (0.0, 0)
    r_etag, r_size = remote_info if remote_info else ("", 0)

    # --- Push-only mode: only act on local changes, ignore remote ---
    if push_only:
        if local_status == "created":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="push-only: local created")
        elif local_status == "modified":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="push-only: local modified")
        elif local_status == "deleted":
            return SyncAction(Action.DELETE_REMOTE, rel_path,
                              reason="push-only: local deleted")
        else:
            return SyncAction(Action.SKIP, rel_path,
                              reason=f"push-only: skip (local {local_status})")

    # --- Handle "absent" case (not in local AND not in prevSync) ---
    # This means the file only exists on remote — it was created there.
    if local_status == "absent":
        if remote_status in ("unchanged", "modified", "created"):
            return SyncAction(Action.DOWNLOAD, rel_path,
                              remote_etag=r_etag, remote_size=r_size,
                              reason="remote created")

    # --- Local unchanged ---
    if local_status == "unchanged":
        if remote_status == "unchanged":
            return SyncAction(Action.SKIP, rel_path, reason="both unchanged")
        elif remote_status == "modified":
            return SyncAction(Action.DOWNLOAD, rel_path,
                              remote_etag=r_etag, remote_size=r_size,
                              reason="remote modified")
        elif remote_status == "deleted":
            return SyncAction(Action.DELETE_LOCAL, rel_path,
                              reason="remote deleted")
        elif remote_status == "created":
            return SyncAction(Action.DOWNLOAD, rel_path,
                              remote_etag=r_etag, remote_size=r_size,
                              reason="remote created")
        elif remote_status == "absent":
            # File only exists locally, was synced before, remote disappeared
            return SyncAction(Action.DELETE_LOCAL, rel_path,
                              reason="remote absent (was deleted)")

    # --- Local modified ---
    if local_status == "modified":
        if remote_status == "unchanged":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="local modified")
        elif remote_status == "modified":
            return _resolve_conflict(rel_path, l_mtime, l_size, r_etag, r_size,
                                     "both modified")
        elif remote_status == "deleted":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="local modified, remote deleted → push")
        elif remote_status == "created":
            return _resolve_conflict(rel_path, l_mtime, l_size, r_etag, r_size,
                                     "local modified + remote created")

    # --- Local deleted ---
    if local_status == "deleted":
        if remote_status == "unchanged":
            return SyncAction(Action.DELETE_REMOTE, rel_path,
                              reason="local deleted")
        elif remote_status == "modified":
            return SyncAction(Action.DOWNLOAD, rel_path,
                              remote_etag=r_etag, remote_size=r_size,
                              reason="local deleted, remote modified → restore from remote")
        elif remote_status == "deleted":
            return SyncAction(Action.SKIP, rel_path,
                              reason="both deleted, clear from history")
        elif remote_status == "created":
            return SyncAction(Action.DOWNLOAD, rel_path,
                              remote_etag=r_etag, remote_size=r_size,
                              reason="local deleted, remote created → pull")

    # --- Local created ---
    if local_status == "created":
        if remote_status == "unchanged":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="local created")
        elif remote_status == "modified":
            return _resolve_conflict(rel_path, l_mtime, l_size, r_etag, r_size,
                                     "local created + remote modified")
        elif remote_status == "deleted":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="local created, remote deleted → push")
        elif remote_status == "created":
            return _resolve_conflict(rel_path, l_mtime, l_size, r_etag, r_size,
                                     "local created + remote created")
        elif remote_status == "absent":
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason="local created")

    # --- Fallback ---
    return SyncAction(Action.SKIP, rel_path, reason=f"no rule: local={local_status} remote={remote_status}")


def _resolve_conflict(rel_path: str, l_mtime: float, l_size: int,
                      r_etag: str, r_size: int, reason: str) -> SyncAction:
    """Resolve conflict: keep_newer strategy (default)."""
    # S3 LastModified would be ideal but we only have ETag here.
    # Use local size vs remote size as heuristic, then fall back to
    # local wins (since we can't get remote mtime without extra API call).
    #
    # In practice, for Obsidian notes (<100KB), the newer file almost always
    # has different content → different size.  Same-size conflicts are rare.
    if l_size != r_size:
        if l_size > r_size:
            winner = "local"
            return SyncAction(Action.UPLOAD, rel_path,
                              local_mtime=l_mtime, local_size=l_size,
                              reason=f"conflict ({reason}) → keep local (larger)",
                              winner=winner)
        else:
            winner = "remote"
            return SyncAction(Action.DOWNLOAD, rel_path,
                              remote_etag=r_etag, remote_size=r_size,
                              reason=f"conflict ({reason}) → keep remote (larger)",
                              winner=winner)
    else:
        # Same size, keep local by default (conservative: don't lose local edits)
        return SyncAction(Action.UPLOAD, rel_path,
                          local_mtime=l_mtime, local_size=l_size,
                          reason=f"conflict ({reason}, same size) → keep local",
                          winner="local")


# ---------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------

class SyncExecutor:
    """Execute sync actions: upload, download, delete."""

    def __init__(self, s3, bucket: str, remote_prefix: str, vault: str,
                 db: SyncStateDB, dry_run: bool = False, log_file: str = None):
        self.s3 = s3
        self.bucket = bucket
        self.prefix = remote_prefix.rstrip("/")
        self.vault = os.path.abspath(vault)
        self.db = db
        self.dry_run = dry_run
        self.log_file = log_file
        self.stats = {"upload": 0, "download": 0, "delete_local": 0,
                      "delete_remote": 0, "conflict": 0, "skip": 0}

    def log(self, msg: str):
        line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        if self.log_file:
            try:
                with open(self.log_file, "a") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    def execute(self, actions: List[SyncAction]):
        total = len(actions)
        self.log(f"Syncing {total} files (dry_run={self.dry_run})...")

        for i, act in enumerate(actions):
            if act.action == Action.SKIP:
                self.stats["skip"] += 1
                if act.reason not in ("both unchanged",):
                    self.log(f"  [{i+1}/{total}] SKIP: {act.rel_path} ({act.reason})")
                continue

            self.log(f"  [{i+1}/{total}] {act.action.upper()}: {act.rel_path} ({act.reason})")

            if act.action == Action.UPLOAD:
                self._do_upload(act)
            elif act.action == Action.DOWNLOAD:
                self._do_download(act)
            elif act.action == Action.DELETE_LOCAL:
                self._do_delete_local(act)
            elif act.action == Action.DELETE_REMOTE:
                self._do_delete_remote(act)
            elif act.action == Action.CONFLICT:
                self.stats["conflict"] += 1
                self.log(f"    ⚠ CONFLICT: {act.rel_path} — {act.reason}")

            # Update prevSync after each successful action
            if act.action != Action.SKIP and act.action != Action.CONFLICT:
                self._update_prev_sync(act)

    def _s3_key(self, rel_path: str) -> str:
        return f"{self.prefix}/{rel_path}"

    def _local_path(self, rel_path: str) -> str:
        return os.path.join(self.vault, rel_path)

    def _do_upload(self, act: SyncAction):
        if self.dry_run:
            return
        local_path = self._local_path(act.rel_path)
        s3_key = self._s3_key(act.rel_path)
        try:
            self.s3.upload_file(
                local_path, self.bucket, s3_key,
                ExtraArgs={"Metadata": {"sync-mtime": str(int(act.local_mtime))}},
            )
            self.stats["upload"] += 1
        except Exception as e:
            self.log(f"    ✗ Upload failed: {e}")

    def _do_download(self, act: SyncAction):
        if self.dry_run:
            return
        local_path = self._local_path(act.rel_path)
        s3_key = self._s3_key(act.rel_path)
        try:
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            self.s3.download_file(self.bucket, s3_key, local_path)
            self.stats["download"] += 1
        except Exception as e:
            self.log(f"    ✗ Download failed: {e}")

    def _do_delete_local(self, act: SyncAction):
        if self.dry_run:
            return
        local_path = self._local_path(act.rel_path)
        try:
            if os.path.exists(local_path):
                os.remove(local_path)
            self.db.remove(act.rel_path)
            self.stats["delete_local"] += 1
        except OSError as e:
            self.log(f"    ✗ Delete local failed: {e}")

    def _do_delete_remote(self, act: SyncAction):
        if self.dry_run:
            return
        s3_key = self._s3_key(act.rel_path)
        try:
            self.s3.delete_object(Bucket=self.bucket, Key=s3_key)
            self.stats["delete_remote"] += 1
        except Exception as e:
            self.log(f"    ✗ Delete remote failed: {e}")

    def _update_prev_sync(self, act: SyncAction):
        """After executing an action, update prevSync to reflect new state."""
        if self.dry_run:
            return

        if act.action in (Action.UPLOAD, Action.DELETE_REMOTE):
            # After upload or remote delete: local state becomes the new truth
            local_path = self._local_path(act.rel_path)
            try:
                st = os.stat(local_path)
                local_mtime = st.st_mtime
                local_size = st.st_size
            except OSError:
                # File was deleted locally
                self.db.remove(act.rel_path)
                return

            # Get the new ETag + size from remote
            try:
                resp = self.s3.head_object(Bucket=self.bucket, Key=self._s3_key(act.rel_path))
                remote_etag = (resp.get("ETag") or "").strip('"')
                remote_size = resp["ContentLength"]
            except Exception:
                # Remote object doesn't exist (deleted)
                self.db.remove(act.rel_path)
                return

            self.db.upsert(act.rel_path, local_mtime, local_size, remote_etag, remote_size)

        elif act.action == Action.DOWNLOAD:
            # After download: remote state and local state should match
            local_path = self._local_path(act.rel_path)
            try:
                st = os.stat(local_path)
                local_mtime = st.st_mtime
                local_size = st.st_size
            except OSError:
                return

            self.db.upsert(act.rel_path, local_mtime, local_size,
                          act.remote_etag, act.remote_size)

        elif act.action == Action.DELETE_LOCAL:
            self.db.remove(act.rel_path)


# ---------------------------------------------------------------------------
# Initial sync (cold start)
# ---------------------------------------------------------------------------

def initial_sync(local_state, remote_state, db: SyncStateDB,
                 executor: SyncExecutor, dry_run: bool = False):
    """Handle the case where prevSync is empty.

    For each file:
    - Present in both: record in prevSync (no action)
    - Only local: upload
    - Only remote: download
    """
    all_paths = set(local_state.keys()) | set(remote_state.keys())
    actions = []

    for rel_path in all_paths:
        in_local = rel_path in local_state
        in_remote = rel_path in remote_state

        if in_local and in_remote:
            actions.append(SyncAction(Action.SKIP, rel_path,
                                       reason="initial sync — both exist"))
        elif in_local:
            l_mtime, l_size = local_state[rel_path]
            actions.append(SyncAction(Action.UPLOAD, rel_path,
                                       local_mtime=l_mtime, local_size=l_size,
                                       reason="initial sync — local only"))
        else:
            r_etag, r_size = remote_state[rel_path]
            actions.append(SyncAction(Action.DOWNLOAD, rel_path,
                                       remote_etag=r_etag, remote_size=r_size,
                                       reason="initial sync — remote only"))

    executor.log(f"Initial sync: {len(actions)} files to process")
    executor.execute(actions)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _load_kodo_config() -> Tuple[str, str, str]:
    """Load Kodo credentials from rclone.conf or environment."""
    # Prefer rclone.conf
    if os.path.exists(RCLONE_CONF):
        return _load_rclone_s3_config(RCLONE_CONF)
    # Fallback to env
    ep = os.environ.get("KODO_ENDPOINT", "https://s3-cn-south-1.qiniucs.com")
    ak = os.environ.get("KODO_ACCESS_KEY")
    sk = os.environ.get("KODO_SECRET_KEY")
    if ak and sk:
        return ep, ak, sk
    raise RuntimeError(
        "No Kodo credentials found. Set up rclone.conf or KODO_ACCESS_KEY/KODO_SECRET_KEY env vars."
    )


def main():
    parser = argparse.ArgumentParser(description="NAS ↔ Kodo bidirectional file sync (3-way merge)")
    parser.add_argument("--vault", default=DEFAULT_VAULT,
                        help=f"Local vault path (default: {DEFAULT_VAULT})")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET,
                        help=f"S3 bucket name (default: {DEFAULT_BUCKET})")
    parser.add_argument("--prefix", default=DEFAULT_REMOTE_PREFIX,
                        help=f"Remote key prefix (default: {DEFAULT_REMOTE_PREFIX})")
    parser.add_argument("--db", default=DB_PATH,
                        help=f"SQLite state DB path (default: {DB_PATH})")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview actions without executing")
    parser.add_argument("--resync", action="store_true",
                        help="Clear prevSync and do a fresh initial sync")
    parser.add_argument("--push-only", action="store_true",
                        help="Push-only mode: upload local changes, ignore all remote changes")
    parser.add_argument("--log", default=LOG_PATH,
                        help=f"Log file path (default: {LOG_PATH})")
    args = parser.parse_args()

    # Validate vault
    if not os.path.isdir(args.vault):
        print(f"ERROR: Local vault not found: {args.vault}")
        sys.exit(1)

    # Connect
    print("Loading Kodo credentials...")
    endpoint, ak, sk = _load_kodo_config()
    s3 = _make_s3_client(endpoint, ak, sk)

    # Verify bucket access
    try:
        s3.head_bucket(Bucket=args.bucket)
    except Exception as e:
        print(f"ERROR: Cannot access bucket '{args.bucket}': {e}")
        sys.exit(1)

    print(f"Bucket OK: {args.bucket}")
    print(f"Local vault: {args.vault}")

    # Init state DB
    db = SyncStateDB(args.db)

    if args.resync:
        print("Resync requested — clearing prevSync...")
        db.clear()
        db.set_meta("last_resync", datetime.now(timezone.utc).isoformat())

    # Build state snapshots
    print("Building local state...")
    local_state = build_local_state(args.vault)
    print(f"  {len(local_state)} local files")

    print("Building remote state...")
    remote_state = build_remote_state(s3, args.bucket, args.prefix)
    print(f"  {len(remote_state)} remote objects")

    prev_sync = db.load_all()
    is_initial = len(prev_sync) == 0
    print(f"  {len(prev_sync)} prevSync entries {'(INITIAL SYNC)' if is_initial else ''}")

    # Create executor
    executor = SyncExecutor(
        s3, args.bucket, args.prefix, args.vault, db,
        dry_run=args.dry_run,
        log_file=args.log,
    )

    if is_initial:
        initial_sync(local_state, remote_state, db, executor, dry_run=args.dry_run)
        # After initial sync, record all files in prevSync
        if not args.dry_run:
            _finalize_initial_sync(local_state, remote_state, s3, args.bucket,
                                   args.prefix, args.vault, db)
    else:
        mode = "PUSH-ONLY" if args.push_only else "3-WAY MERGE"
        executor.log(f"Mode: {mode}")
        actions = three_way_merge(local_state, remote_state, prev_sync,
                                  push_only=args.push_only)
        executor.execute(actions)

    # Summary
    s = executor.stats
    print(f"\nDone. upload={s['upload']} download={s['download']} "
          f"del_local={s['delete_local']} del_remote={s['delete_remote']} "
          f"conflict={s['conflict']} skip={s['skip']}")

    if args.dry_run:
        print("(DRY RUN — no changes made)")


def _finalize_initial_sync(local_state, remote_state, s3, bucket, prefix, vault, db):
    """After initial sync, record current state as the baseline prevSync."""
    print("Recording initial prevSync baseline...")
    count = 0
    for rel_path in set(local_state.keys()) | set(remote_state.keys()):
        local_info = local_state.get(rel_path)
        remote_info = remote_state.get(rel_path)

        if local_info:
            l_mtime, l_size = local_info
        else:
            l_mtime, l_size = 0.0, 0

        if remote_info:
            r_etag, r_size = remote_info
        else:
            # File only local — need to check remote after upload
            r_etag, r_size = "", 0
            try:
                resp = s3.head_object(Bucket=bucket, Key=f"{prefix.rstrip('/')}/{rel_path}")
                r_etag = (resp.get("ETag") or "").strip('"')
                r_size = resp["ContentLength"]
            except Exception:
                pass

        if l_mtime > 0 and r_etag:
            db.upsert(rel_path, l_mtime, l_size, r_etag, r_size)
            count += 1

    db.set_meta("last_sync", datetime.now(timezone.utc).isoformat())
    db.set_meta("vault_path", vault)
    print(f"  {count} files recorded in prevSync")


if __name__ == "__main__":
    main()
