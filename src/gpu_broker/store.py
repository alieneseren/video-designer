"""SQLite WAL-backed job queue, worker lease tracker, and disk-guarded file store."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

CLONE_ID_RE = re.compile(r"^[\w-]+$")
MAX_VOICE_REF_BYTES = 2 * 1024 * 1024
DEFAULT_MAX_ATTEMPTS = 2


class InsufficientStorageError(RuntimeError):
    """Raised when Oracle VPS free disk drops below the configured safety threshold."""


class BrokerStore:
    """Thread-safe SQLite WAL + filesystem store for Oracle GPU Broker."""

    def __init__(
        self,
        root_dir: Path | str,
        min_free_disk_mb: int = 1500,
        lease_timeout_sec: int = 180,
        grace_seconds: int = 45,
        worker_online_ttl_sec: int = 75,
        disk_usage_fn: Optional[Callable[[Path], Any]] = None,
        clock_fn: Optional[Callable[[], float]] = None,
    ) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.jobs_dir = self.root_dir / "jobs"
        self.voices_dir = self.root_dir / "voices"
        self.db_path = self.root_dir / "broker.db"
        self.min_free_disk_mb = int(min_free_disk_mb)
        self.lease_timeout_sec = int(lease_timeout_sec)
        self.grace_seconds = int(grace_seconds)
        self.worker_online_ttl_sec = int(worker_online_ttl_sec)
        self._disk_usage_fn = disk_usage_fn or shutil.disk_usage
        self._now = clock_fn or time.time

        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.voices_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    channel_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'api',
                    tts_mode TEXT NOT NULL DEFAULT 'pre_synthesized',
                    blender_engine TEXT NOT NULL DEFAULT 'auto',
                    priority INTEGER NOT NULL DEFAULT 5,
                    worker_id TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 2,
                    last_error TEXT NOT NULL DEFAULT '',
                    log_tail TEXT NOT NULL DEFAULT '',
                    meta_json TEXT NOT NULL,
                    report_json TEXT,
                    created_at REAL NOT NULL,
                    started_at REAL,
                    completed_at REAL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_status_prio
                    ON jobs(status, priority DESC, created_at ASC);

                CREATE TABLE IF NOT EXISTS workers (
                    worker_id TEXT PRIMARY KEY,
                    gpu_name TEXT NOT NULL DEFAULT '',
                    vram_gb REAL NOT NULL DEFAULT 0.0,
                    capabilities_json TEXT NOT NULL DEFAULT '[]',
                    active_job_id TEXT,
                    status TEXT NOT NULL DEFAULT 'idle',
                    last_seen REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS voice_refs (
                    clone_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                );
                """
            )

    def free_disk_mb(self) -> int:
        """Return available disk space in MiB for the broker root directory."""
        usage = self._disk_usage_fn(self.root_dir)
        free_bytes = getattr(usage, "free", None)
        if free_bytes is None and isinstance(usage, tuple) and len(usage) >= 3:
            free_bytes = usage[2]
        return int((free_bytes or 0) // (1024 * 1024))

    def check_disk_guard(self, incoming_bytes: int = 0) -> int:
        """Verify free disk stays above min_free_disk_mb after writing incoming_bytes."""
        free_mb = self.free_disk_mb()
        incoming_mb = incoming_bytes / (1024 * 1024)
        if (free_mb - incoming_mb) < self.min_free_disk_mb:
            raise InsufficientStorageError(
                f"Oracle VPS boş disk alanı yetersiz ({free_mb} MB boş, "
                f"minimum {self.min_free_disk_mb} MB gerekli)."
            )
        return free_mb

    def _job_dir(self, job_id: str) -> Path:
        if not re.fullmatch(r"[\w-]+", job_id):
            raise ValueError("Geçersiz job_id formatı.")
        p = (self.jobs_dir / job_id).resolve()
        if not p.is_relative_to(self.jobs_dir):
            raise ValueError("Geçersiz job dizini.")
        return p

    def _row_to_job(self, row: sqlite3.Row) -> Dict[str, Any]:
        meta = json.loads(row["meta_json"] or "{}")
        report = json.loads(row["report_json"]) if row["report_json"] else None
        jdir = self._job_dir(row["job_id"])
        has_result = (jdir / "final.mp4").is_file()
        return {
            "job_id": row["job_id"],
            "job_type": row["job_type"],
            "status": row["status"],
            "progress": int(row["progress"] or 0),
            "message": row["message"] or "",
            "channel_id": row["channel_id"],
            "title": row["title"],
            "source": row["source"],
            "tts_mode": row["tts_mode"],
            "blender_engine": row["blender_engine"],
            "priority": int(row["priority"] or 5),
            "worker_id": row["worker_id"],
            "attempts": int(row["attempts"] or 0),
            "max_attempts": int(row["max_attempts"] or DEFAULT_MAX_ATTEMPTS),
            "last_error": row["last_error"] or "",
            "log_tail": row["log_tail"] or "",
            "meta": meta,
            "report": report,
            "created_at": float(row["created_at"]),
            "started_at": float(row["started_at"]) if row["started_at"] is not None else None,
            "completed_at": float(row["completed_at"]) if row["completed_at"] is not None else None,
            "updated_at": float(row["updated_at"]),
            "has_result": has_result,
        }

    def create_job(self, meta_dict: Dict[str, Any], bundle_bytes: bytes) -> Dict[str, Any]:
        """Store bundle.zip under disk guard and enqueue a new render job."""
        if not bundle_bytes:
            raise ValueError("Boş iş paketi (.zip) gönderildi.")
        self.check_disk_guard(incoming_bytes=len(bundle_bytes))

        job_id = f"gpu_{uuid.uuid4().hex[:12]}"
        jdir = self._job_dir(job_id)
        jdir.mkdir(parents=True, exist_ok=True)
        tmp_zip = jdir / "bundle.zip.tmp"
        final_zip = jdir / "bundle.zip"
        try:
            tmp_zip.write_bytes(bundle_bytes)
            tmp_zip.replace(final_zip)

            now = self._now()
            with self._connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO jobs (
                        job_id, job_type, status, progress, message,
                        channel_id, title, source, tts_mode, blender_engine,
                        priority, attempts, max_attempts, meta_json,
                        created_at, updated_at
                    ) VALUES (?, ?, 'queued', 0, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        str(meta_dict.get("job_type") or "blender_3d"),
                        "Kuyrukta bekliyor...",
                        str(meta_dict["channel_id"]),
                        str(meta_dict.get("title") or "Render"),
                        str(meta_dict.get("source") or "api"),
                        str(meta_dict.get("tts_mode") or "pre_synthesized"),
                        str(meta_dict.get("blender_engine") or "auto"),
                        int(meta_dict.get("priority") or 5),
                        DEFAULT_MAX_ATTEMPTS,
                        json.dumps(meta_dict, ensure_ascii=False),
                        now,
                        now,
                    ),
                )
                conn.execute("COMMIT")
        except Exception:
            shutil.rmtree(jdir, ignore_errors=True)
            raise

        state = self.get_queue_state()
        job = self.get_job(job_id)
        assert job is not None
        return {
            **job,
            "worker_online": state["worker_online"],
            "queued_count": state["queued_count"],
        }

    def recover_stale_jobs(self) -> int:
        """Re-queue or fail claimed/running jobs whose worker heartbeat expired."""
        now = self._now()
        cutoff = now - self.lease_timeout_sec
        recovered = 0
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                """
                SELECT j.job_id, j.attempts, j.max_attempts, j.updated_at, w.last_seen AS w_seen
                FROM jobs j
                LEFT JOIN workers w ON j.worker_id = w.worker_id
                WHERE j.status IN ('claimed', 'running')
                """
            ).fetchall()
            for row in rows:
                last_contact = max(float(row["updated_at"]), float(row["w_seen"] or 0.0))
                if last_contact < cutoff:
                    if int(row["attempts"]) < int(row["max_attempts"]):
                        conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'queued',
                                worker_id = NULL,
                                progress = 0,
                                message = 'Worker zaman aşımına uğradı; iş tekrar kuyruğa alındı.',
                                last_error = 'Heartbeat timeout',
                                updated_at = ?
                            WHERE job_id = ?
                            """,
                            (now, row["job_id"]),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'failed',
                                message = 'Worker yanıt vermedi (maksimum deneme aşıldı).',
                                last_error = 'Heartbeat timeout (max attempts reached)',
                                updated_at = ?
                            WHERE job_id = ?
                            """,
                            (now, row["job_id"]),
                        )
                        (self._job_dir(row["job_id"]) / "bundle.zip").unlink(missing_ok=True)
                    recovered += 1
            conn.execute("COMMIT")
        return recovered

    def claim_next_job(self, worker_id: str, capabilities: List[str]) -> Optional[Dict[str, Any]]:
        """Atomically claim the highest-priority queued job matching worker capabilities."""
        self.recover_stale_jobs()
        caps = {str(c).strip() for c in capabilities if str(c).strip()} or {
            "blender_3d",
            "blender_remotion",
        }
        now = self._now()
        claimed_id: Optional[str] = None
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                """
                SELECT job_id, job_type
                FROM jobs
                WHERE status = 'queued'
                ORDER BY priority DESC, created_at ASC
                """
            ).fetchall()
            for row in rows:
                if row["job_type"] in caps or (
                    row["job_type"] == "script_command" and "blender_3d" in caps
                ):
                    claimed_id = row["job_id"]
                    break
            if claimed_id:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'claimed',
                        worker_id = ?,
                        attempts = attempts + 1,
                        progress = 5,
                        message = 'Colab GPU Worker işi teslim aldı...',
                        started_at = COALESCE(started_at, ?),
                        updated_at = ?
                    WHERE job_id = ? AND status = 'queued'
                    """,
                    (worker_id, now, now, claimed_id),
                )
            conn.execute("COMMIT")
        return self.get_job(claimed_id) if claimed_id else None

    def record_heartbeat(
        self,
        worker_id: str,
        gpu_name: str = "",
        vram_gb: float = 0.0,
        capabilities: Optional[List[str]] = None,
        active_job_id: Optional[str] = None,
        status: str = "idle",
    ) -> None:
        """Upsert worker liveness row and refresh active job lease timestamp."""
        now = self._now()
        caps_json = json.dumps(capabilities or ["blender_3d", "blender_remotion"])
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO workers (worker_id, gpu_name, vram_gb, capabilities_json, active_job_id, status, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(worker_id) DO UPDATE SET
                    gpu_name = excluded.gpu_name,
                    vram_gb = excluded.vram_gb,
                    capabilities_json = excluded.capabilities_json,
                    active_job_id = excluded.active_job_id,
                    status = excluded.status,
                    last_seen = excluded.last_seen
                """,
                (worker_id, gpu_name, float(vram_gb), caps_json, active_job_id, status, now),
            )
            if active_job_id:
                conn.execute(
                    "UPDATE jobs SET updated_at = ? WHERE job_id = ? AND worker_id = ?",
                    (now, active_job_id, worker_id),
                )
            conn.execute("COMMIT")

    def update_progress(
        self,
        job_id: str,
        worker_id: str,
        progress: int,
        message: str = "",
        log_tail: str = "",
    ) -> Dict[str, Any]:
        """Update running job progress percentage, message, and recent log lines."""
        now = self._now()
        clamped = max(0, min(100, int(progress)))
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT job_id, status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                conn.execute("COMMIT")
                raise KeyError(job_id)
            if row["status"] in ("cancelled", "synced"):
                conn.execute("COMMIT")
                raise ValueError(f"İş artık aktif değil ({row['status']}).")
            conn.execute(
                """
                UPDATE jobs
                SET status = 'running',
                    worker_id = ?,
                    progress = ?,
                    message = COALESCE(NULLIF(?, ''), message),
                    log_tail = COALESCE(NULLIF(?, ''), log_tail),
                    updated_at = ?
                WHERE job_id = ?
                """,
                (worker_id, clamped, message, log_tail[-3000:], now, job_id),
            )
            conn.execute("COMMIT")
        job = self.get_job(job_id)
        assert job is not None
        return job

    def complete_job(
        self,
        job_id: str,
        worker_id: str,
        mp4_bytes: bytes,
        report_dict: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save rendered final.mp4, delete input bundle.zip to reclaim disk, mark completed."""
        if not mp4_bytes:
            raise ValueError("Boş video çıktısı (final.mp4) gönderildi.")
        self.check_disk_guard(incoming_bytes=len(mp4_bytes))

        jdir = self._job_dir(job_id)
        if not self.get_job(job_id):
            raise KeyError(job_id)
        jdir.mkdir(parents=True, exist_ok=True)
        tmp_mp4 = jdir / "final.mp4.tmp"
        final_mp4 = jdir / "final.mp4"
        tmp_mp4.write_bytes(mp4_bytes)
        tmp_mp4.replace(final_mp4)

        if report_dict is not None:
            (jdir / "render_report.json").write_text(
                json.dumps(report_dict, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        # Immediately remove uploaded input bundle to keep Oracle disk clean
        (jdir / "bundle.zip").unlink(missing_ok=True)

        now = self._now()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE jobs
                SET status = 'completed',
                    worker_id = ?,
                    progress = 100,
                    message = 'Render tamamlandı; Mac senkronizasyonu bekleniyor.',
                    report_json = ?,
                    completed_at = ?,
                    updated_at = ?
                WHERE job_id = ?
                """,
                (
                    worker_id,
                    json.dumps(report_dict, ensure_ascii=False) if report_dict else None,
                    now,
                    now,
                    job_id,
                ),
            )
            conn.execute("COMMIT")
        job = self.get_job(job_id)
        assert job is not None
        return job

    def fail_job(
        self,
        job_id: str,
        worker_id: str,
        error: str,
        retryable: bool = True,
    ) -> Dict[str, Any]:
        """Mark job failed or return to queue if retryable and attempts remain."""
        now = self._now()
        err_text = str(error or "Bilinmeyen worker hatası.")[-4000:]
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT attempts, max_attempts FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if not row:
                conn.execute("COMMIT")
                raise KeyError(job_id)
            can_retry = retryable and int(row["attempts"]) < int(row["max_attempts"])
            if can_retry:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'queued',
                        worker_id = NULL,
                        progress = 0,
                        message = 'Hata sonrası yeniden kuyruğa alındı.',
                        last_error = ?,
                        updated_at = ?
                    WHERE job_id = ?
                    """,
                    (err_text, now, job_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed',
                        worker_id = ?,
                        message = 'Render başarısız oldu.',
                        last_error = ?,
                        updated_at = ?
                    WHERE job_id = ?
                    """,
                    (worker_id, err_text, now, job_id),
                )
                (self._job_dir(job_id) / "bundle.zip").unlink(missing_ok=True)
            conn.execute("COMMIT")
        job = self.get_job(job_id)
        assert job is not None
        return job

    def ack_synced(self, job_id: str) -> Dict[str, Any]:
        """Confirm Mac downloaded final.mp4 and immediately purge job files from Oracle VPS."""
        now = self._now()
        jdir = self._job_dir(job_id)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT job_id FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                conn.execute("COMMIT")
                raise KeyError(job_id)
            conn.execute(
                """
                UPDATE jobs
                SET status = 'synced',
                    message = 'Mac stüdyoya indirildi ve Oracle VPS üzerinden temizlendi.',
                    updated_at = ?
                WHERE job_id = ?
                """,
                (now, job_id),
            )
            conn.execute("COMMIT")
        shutil.rmtree(jdir, ignore_errors=True)
        job = self.get_job(job_id)
        assert job is not None
        return job

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        """Cancel a job and delete any stored bundle or output artifacts."""
        now = self._now()
        jdir = self._job_dir(job_id)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT job_id FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                conn.execute("COMMIT")
                raise KeyError(job_id)
            conn.execute(
                """
                UPDATE jobs
                SET status = 'cancelled',
                    message = 'Kullanıcı tarafından iptal edildi.',
                    updated_at = ?
                WHERE job_id = ?
                """,
                (now, job_id),
            )
            conn.execute("COMMIT")
        shutil.rmtree(jdir, ignore_errors=True)
        job = self.get_job(job_id)
        assert job is not None
        return job

    def purge_expired(self, ttl_hours: int = 48) -> int:
        """Delete stale files from old completed/failed/cancelled jobs."""
        now = self._now()
        completed_cutoff = now - (ttl_hours * 3600)
        failed_cutoff = now - (12 * 3600)
        removed = 0
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT job_id, status, updated_at FROM jobs
                WHERE (status = 'completed' AND updated_at < ?)
                   OR (status IN ('failed', 'cancelled', 'synced') AND updated_at < ?)
                """,
                (completed_cutoff, failed_cutoff),
            ).fetchall()
            for row in rows:
                jdir = self._job_dir(row["job_id"])
                if jdir.exists():
                    shutil.rmtree(jdir, ignore_errors=True)
                    removed += 1
        return removed

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(self, status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        self.recover_stale_jobs()
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def get_bundle_path(self, job_id: str) -> Path:
        job = self.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        p = self._job_dir(job_id) / "bundle.zip"
        if not p.is_file():
            raise FileNotFoundError(f"{job_id} için bundle.zip bulunamadı.")
        return p

    def get_result_path(self, job_id: str) -> Path:
        job = self.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        p = self._job_dir(job_id) / "final.mp4"
        if not p.is_file():
            raise FileNotFoundError(f"{job_id} için final.mp4 hazır değil.")
        return p

    def get_queue_state(self) -> Dict[str, Any]:
        """Return live queue counts, online workers, and whether worker can shut down."""
        self.recover_stale_jobs()
        now = self._now()
        online_cutoff = now - self.worker_online_ttl_sec
        with self._connect() as conn:
            counts = {
                row["status"]: int(row["cnt"])
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
                ).fetchall()
            }
            worker_rows = conn.execute(
                """
                SELECT worker_id, gpu_name, vram_gb, active_job_id, status, last_seen
                FROM workers
                WHERE last_seen >= ? AND status != 'stopping'
                ORDER BY last_seen DESC
                """,
                (online_cutoff,),
            ).fetchall()

        online_workers = [
            {
                "worker_id": w["worker_id"],
                "gpu_name": w["gpu_name"],
                "vram_gb": float(w["vram_gb"] or 0.0),
                "active_job_id": w["active_job_id"],
                "status": w["status"],
                "last_seen_sec_ago": round(max(0.0, now - float(w["last_seen"])), 1),
            }
            for w in worker_rows
        ]
        queued_count = counts.get("queued", 0)
        running_count = counts.get("claimed", 0) + counts.get("running", 0)
        return {
            "queued_count": queued_count,
            "running_count": running_count,
            "completed_unsynced_count": counts.get("completed", 0),
            "failed_count": counts.get("failed", 0),
            "online_workers": online_workers,
            "worker_online": len(online_workers) > 0,
            "grace_seconds": self.grace_seconds,
            "free_disk_mb": self.free_disk_mb(),
            "min_free_disk_mb": self.min_free_disk_mb,
            "has_pending_work": (queued_count + running_count) > 0,
        }

    def save_voice_ref(self, clone_id: str, wav_bytes: bytes, name: str = "") -> Dict[str, Any]:
        """Store a trimmed 14s VoxCPM2 reference WAV (~450 KB) for Colab fallback."""
        if not CLONE_ID_RE.fullmatch(clone_id):
            raise ValueError("Geçersiz clone_id formatı.")
        if not wav_bytes or len(wav_bytes) > MAX_VOICE_REF_BYTES:
            raise ValueError("Ses referansı boş veya 2 MB sınırını aşıyor.")
        self.check_disk_guard(incoming_bytes=len(wav_bytes))

        dest = (self.voices_dir / f"{clone_id}.wav").resolve()
        if not dest.is_relative_to(self.voices_dir):
            raise ValueError("Geçersiz ses referansı yolu.")
        tmp = dest.with_suffix(".wav.tmp")
        tmp.write_bytes(wav_bytes)
        tmp.replace(dest)

        now = self._now()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO voice_refs (clone_id, name, size_bytes, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(clone_id) DO UPDATE SET
                    name = excluded.name,
                    size_bytes = excluded.size_bytes,
                    updated_at = excluded.updated_at
                """,
                (clone_id, name or clone_id, len(wav_bytes), now),
            )
            conn.execute("COMMIT")
        return {"clone_id": clone_id, "name": name or clone_id, "size_bytes": len(wav_bytes)}

    def get_voice_ref_path(self, clone_id: str) -> Path:
        if not CLONE_ID_RE.fullmatch(clone_id):
            raise ValueError("Geçersiz clone_id formatı.")
        p = (self.voices_dir / f"{clone_id}.wav").resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Ses referansı bulunamadı: {clone_id}")
        return p

    def list_voice_refs(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT clone_id, name, size_bytes, updated_at FROM voice_refs ORDER BY clone_id ASC"
            ).fetchall()
        return [
            {
                "clone_id": r["clone_id"],
                "name": r["name"],
                "size_bytes": int(r["size_bytes"]),
                "updated_at": float(r["updated_at"]),
            }
            for r in rows
        ]
