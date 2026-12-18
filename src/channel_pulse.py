"""
Kanal Nabzı & Üretim Radarı (Channel Pulse) motoru.

Çoklu YouTube kanallarını yayın temposuna göre izler, geçerli .mp4 videolarını
bozuk/yarım klasörlerden ayırır, hızlı eleme (Onayla / Karantina) ve yalnızca
onaylı videolar için zamanlamalı YouTube API yükleme akışını yönetir.
"""

from __future__ import annotations

import json
import math
import shutil
import threading
import uuid
import zoneinfo
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

try:
    from src.channel_manager import ChannelManager
except ImportError:
    from channel_manager import ChannelManager

CADENCE_DAYS: dict[str, float | None] = {
    "daily": 1.0,
    "every_2_days": 2.0,
    "twice_weekly": 3.5,
    "weekly": 7.0,
    "paused": None,
}

CADENCE_LABELS: dict[str, str] = {
    "daily": "Günde 1",
    "every_2_days": "2 günde 1",
    "twice_weekly": "Haftada 2",
    "weekly": "Haftada 1",
    "paused": "Duraklatıldı",
}

VALID_VIDEO_FILENAMES: tuple[str, ...] = (
    "final.mp4",
    "final_video.mp4",
    "video.mp4",
    "base.mp4",
)
MIN_VALID_VIDEO_BYTES = 10_000

_UPLOAD_JOBS: dict[str, dict[str, Any]] = {}
_UPLOAD_LOCK = threading.RLock()


def _import_upload_deps():
    try:
        from src.content_planner import ContentPlanner
        from src.youtube_uploader import YouTubeUploader
        from src.youtube_scheduler import calculate_channel_next_schedule_slot, get_channel_timezone
    except ImportError:
        from content_planner import ContentPlanner
        from youtube_uploader import YouTubeUploader
        from youtube_scheduler import calculate_channel_next_schedule_slot, get_channel_timezone
    return ContentPlanner, YouTubeUploader, calculate_channel_next_schedule_slot, get_channel_timezone


def _load_manager(config_path: Path | None = None) -> ChannelManager:
    if config_path is not None:
        return ChannelManager(str(config_path))
    return ChannelManager()


def _validate_simple_segment(segment: str, label: str = "isim") -> str:
    if not isinstance(segment, str):
        raise ValueError(f"Geçersiz {label}.")
    cleaned = segment.strip()
    if (
        not cleaned
        or cleaned in (".", "..")
        or cleaned.startswith(".")
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
    ):
        raise ValueError(f"Güvensiz veya geçersiz {label}: {segment!r}")
    return cleaned


def resolve_channel_output_dir(output_root: Path, channel_id: str) -> Path:
    """Kanal çıktı klasörünü güvenli biçimde çözer (büyük/küçük harf toleranslı)."""
    cid = _validate_simple_segment(channel_id, "kanal kimliği")
    root_resolved = Path(output_root).resolve()
    direct = root_resolved / cid
    if direct.exists() and direct.is_dir():
        resolved = direct.resolve()
        if not resolved.is_relative_to(root_resolved):
            raise ValueError(f"Geçersiz kanal yolu: {channel_id}")
        return resolved

    if root_resolved.exists() and root_resolved.is_dir():
        lowered = cid.lower()
        for entry in root_resolved.iterdir():
            if entry.is_dir() and entry.name.lower() == lowered:
                resolved = entry.resolve()
                if resolved.is_relative_to(root_resolved):
                    return resolved

    target = direct.resolve()
    if not target.is_relative_to(root_resolved):
        raise ValueError(f"Geçersiz kanal yolu: {channel_id}")
    return target


def resolve_safe_subfolder(parent_dir: Path, folder_name: str) -> Path:
    """Alt klasör yolunu path traversal ve gizli dosyalara karşı doğrular."""
    clean = _validate_simple_segment(folder_name, "klasör adı")
    parent_resolved = Path(parent_dir).resolve()
    candidate = (parent_resolved / clean).resolve()
    if not candidate.is_relative_to(parent_resolved) or candidate == parent_resolved:
        raise ValueError(f"Güvensiz klasör yolu: {folder_name!r}")
    return candidate


def infer_preferred_studio(channel: dict[str, Any]) -> str:
    """Kanal için en uygun üretim stüdyosu sayfasını belirler."""
    explicit = (channel.get("preferred_studio") or "").strip()
    if explicit:
        return explicit
    cid = str(channel.get("channel_id") or "").strip().lower()
    topic = str(channel.get("topic_category") or "").strip().lower()
    if cid in ("ali_enes", "the_simulated_mind"):
        return "sim_film_studio"
    if topic == "story":
        return "story_studio"
    if topic in ("crayon_combat", "basketball_analysis", "aviation", "tech_finance_essay", "what_if"):
        return "stickman_folder"
    return "automation"


def _find_valid_video_file(folder: Path) -> Path | None:
    for fname in VALID_VIDEO_FILENAMES:
        candidate = folder / fname
        try:
            if candidate.is_file() and candidate.stat().st_size > MIN_VALID_VIDEO_BYTES:
                return candidate
        except OSError:
            continue
    return None


def _read_video_meta(folder: Path) -> dict[str, Any]:
    """video_info.json, metadata.json, meta.json dosyalarını öncelik sırasıyla birleştirir."""
    merged: dict[str, Any] = {
        "title": folder.name,
        "description": "",
        "tags": [],
        "created_at": "",
        "triage_status": "unreviewed",
        "uploaded_youtube": False,
        "thumbnail_path": "",
        "plan_id": "",
    }
    for filename in ("meta.json", "metadata.json", "video_info.json"):
        path = folder / filename
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        if data.get("title"):
            merged["title"] = str(data["title"])
        if data.get("description"):
            merged["description"] = str(data["description"])
        if isinstance(data.get("tags"), list) and data.get("tags"):
            merged["tags"] = [str(t) for t in data["tags"]]
        if data.get("created_at"):
            merged["created_at"] = str(data["created_at"])
        if data.get("triage_status") in ("unreviewed", "approved"):
            merged["triage_status"] = str(data["triage_status"])
        if "uploaded_youtube" in data:
            merged["uploaded_youtube"] = bool(data["uploaded_youtube"])
        if data.get("thumbnail_path"):
            merged["thumbnail_path"] = str(data["thumbnail_path"])
        if data.get("plan_id") or data.get("row_id"):
            merged["plan_id"] = str(data.get("plan_id") or data.get("row_id") or "")

    if not merged["thumbnail_path"]:
        for thumb_name in ("thumbnail.jpg", "thumbnail.png", "cover.jpg", "cover.png"):
            tp = folder / thumb_name
            if tp.is_file():
                merged["thumbnail_path"] = str(tp)
                break
    return merged


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _move_to_dir_unique(src: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / src.name
    if target.exists():
        suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = dest_dir / f"{src.name}_{suffix}_{uuid.uuid4().hex[:4]}"
    shutil.move(str(src), str(target))
    return target


def scan_channel_stock(channel: dict[str, Any], output_root: Path) -> dict[str, Any]:
    """Kanalın yuklenecek ve yuklenen klasörlerini tarar; geçerli video ile bozuk klasörü ayırır."""
    cid = str(channel.get("channel_id") or "")
    ch_dir = resolve_channel_output_dir(output_root, cid)
    yuklenecek_dir = ch_dir / "yuklenecek"
    yuklenen_dir = ch_dir / "yuklenen"

    videos: list[dict[str, Any]] = []
    broken_folders: list[dict[str, Any]] = []
    latest_video_mtime: float | None = None

    if yuklenecek_dir.is_dir():
        for entry in sorted(yuklenecek_dir.iterdir(), key=lambda p: p.name):
            if entry.name.startswith(".") or not entry.is_dir():
                continue
            video_file = _find_valid_video_file(entry)
            try:
                dir_mtime = entry.stat().st_mtime
            except OSError:
                dir_mtime = 0.0

            if video_file is not None:
                v_stat = video_file.stat()
                v_mtime = float(v_stat.st_mtime)
                if latest_video_mtime is None or v_mtime > latest_video_mtime:
                    latest_video_mtime = v_mtime
                meta = _read_video_meta(entry)
                videos.append(
                    {
                        "folder_name": entry.name,
                        "title": meta["title"],
                        "description": meta["description"],
                        "tags": meta["tags"],
                        "triage_status": meta["triage_status"],
                        "uploaded_youtube": meta["uploaded_youtube"],
                        "video_path": str(video_file),
                        "thumbnail_path": meta["thumbnail_path"],
                        "plan_id": meta["plan_id"],
                        "size_mb": round(v_stat.st_size / (1024 * 1024), 2),
                        "mtime": v_mtime,
                        "created_at": meta["created_at"]
                        or datetime.fromtimestamp(v_mtime, tz=timezone.utc).isoformat(),
                    }
                )
            else:
                files_count = sum(
                    1 for f in entry.rglob("*") if f.is_file() and not f.name.startswith(".")
                )
                broken_folders.append(
                    {
                        "folder_name": entry.name,
                        "reason": "no_valid_mp4",
                        "files_count": files_count,
                        "mtime": float(dir_mtime),
                    }
                )

    uploaded_count = 0
    if yuklenen_dir.is_dir():
        for entry in yuklenen_dir.iterdir():
            if entry.name.startswith(".") or not entry.is_dir():
                continue
            vf = _find_valid_video_file(entry)
            if vf is not None:
                uploaded_count += 1
                try:
                    mtime = float(vf.stat().st_mtime)
                    if latest_video_mtime is None or mtime > latest_video_mtime:
                        latest_video_mtime = mtime
                except OSError:
                    pass

    if ch_dir.is_dir():
        for entry in ch_dir.iterdir():
            if entry.name.startswith(".") or entry.name in ("yuklenecek", "yuklenen", "arsiv"):
                continue
            if entry.is_dir():
                vf = _find_valid_video_file(entry)
                if vf is not None:
                    try:
                        mtime = float(vf.stat().st_mtime)
                        if latest_video_mtime is None or mtime > latest_video_mtime:
                            latest_video_mtime = mtime
                    except OSError:
                        pass
            elif entry.is_file() and entry.suffix.lower() == ".mp4":
                try:
                    st = entry.stat()
                    if st.st_size > MIN_VALID_VIDEO_BYTES:
                        mtime = float(st.st_mtime)
                        if latest_video_mtime is None or mtime > latest_video_mtime:
                            latest_video_mtime = mtime
                except OSError:
                    pass

    return {
        "channel_dir": str(ch_dir),
        "videos": videos,
        "broken_folders": broken_folders,
        "uploaded_count": uploaded_count,
        "latest_video_mtime": latest_video_mtime,
    }


def _parse_iso_ts(val: str | None) -> float | None:
    if not val or not isinstance(val, str):
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def compute_channel_pulse(
    channel: dict[str, Any],
    output_root: Path,
    credentials_dir: Path,
    now: datetime | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Tek kanal için nabız metriklerini ve taranmış stok verisini döndürür."""
    now_dt = now or datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    now_ts = now_dt.timestamp()

    cid = str(channel.get("channel_id") or "")
    active = bool(channel.get("active", True))
    raw_cadence = channel.get("cadence")
    cadence = raw_cadence if raw_cadence in CADENCE_DAYS else ("paused" if not active else "every_2_days")
    cadence_days = CADENCE_DAYS[cadence]

    stock = scan_channel_stock(channel, output_root)
    videos = stock["videos"]
    broken_folders = stock["broken_folders"]

    approved_count = sum(1 for v in videos if v["triage_status"] == "approved")
    unreviewed_count = sum(1 for v in videos if v["triage_status"] != "approved")
    broken_count = len(broken_folders)

    last_ts = stock["latest_video_mtime"] or _parse_iso_ts(channel.get("last_run"))
    days_since_last: float | None = None
    last_video_date: str | None = None
    if last_ts is not None:
        days_since_last = round(max(0.0, (now_ts - last_ts) / 86400.0), 1)
        last_video_date = datetime.fromtimestamp(last_ts, tz=timezone.utc).strftime("%Y-%m-%d")

    stock_days = round(approved_count * cadence_days, 1) if cadence_days else 0.0

    if cadence == "paused" or not active:
        urgency = "paused"
        priority_score = 0.0
        reason = "Duraklatıldı"
    elif approved_count == 0 and (days_since_last is None or days_since_last >= (cadence_days or 1.0)):
        urgency = "critical"
        if days_since_last is None:
            priority_score = 190.0
            reason = "Hiç geçerli video üretilmemiş"
        else:
            ratio = days_since_last / max(cadence_days or 1.0, 0.5)
            priority_score = round(100.0 + min(ratio * 10.0, 90.0), 2)
            reason = f"{int(days_since_last)} gündür video yok (onaylı stok 0)"
    elif (
        approved_count <= 1
        or unreviewed_count > 0
        or (days_since_last is not None and cadence_days is not None and days_since_last >= cadence_days * 0.7)
    ):
        urgency = "warning"
        priority_score = round(
            50.0 + (15.0 if approved_count == 0 else 5.0) + min(unreviewed_count, 20),
            2,
        )
        if unreviewed_count > 0 and approved_count == 0:
            reason = f"{unreviewed_count} video eleme bekliyor (onaylı stok 0)"
        elif unreviewed_count > 0:
            reason = f"{unreviewed_count} video eleme bekliyor"
        else:
            reason = f"Onaylı stok az ({approved_count} video)"
    else:
        urgency = "healthy"
        priority_score = 10.0
        reason = f"{approved_count} onaylı video (~{stock_days} gün stok)"

    has_youtube_token = (Path(credentials_dir) / f"{cid}_token.json").is_file()
    preferred_studio = infer_preferred_studio(channel)

    item = {
        "channel_id": cid,
        "name": str(channel.get("name") or cid),
        "language": str(channel.get("language") or "tr"),
        "topic_category": str(channel.get("topic_category") or ""),
        "active": active,
        "cadence": cadence,
        "cadence_label": CADENCE_LABELS[cadence],
        "cadence_days": cadence_days,
        "preferred_studio": preferred_studio,
        "pulse_notes": str(channel.get("pulse_notes") or ""),
        "urgency": urgency,
        "priority_score": priority_score,
        "reason": reason,
        "approved_count": approved_count,
        "unreviewed_count": unreviewed_count,
        "broken_count": broken_count,
        "uploaded_count": stock["uploaded_count"],
        "stock_days": stock_days,
        "days_since_last": days_since_last,
        "last_video_date": last_video_date,
        "has_youtube_token": has_youtube_token,
    }
    return item, stock


def get_pulse_summary(
    output_root: Path,
    credentials_dir: Path,
    config_path: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Tüm kanalların nabız özetini ve günlük öncelik sırasını hesaplar."""
    mgr = _load_manager(config_path)
    items: list[dict[str, Any]] = []
    for ch in mgr.all_channels():
        pulse, _ = compute_channel_pulse(ch, output_root, credentials_dir, now=now)
        items.append(pulse)

    items.sort(
        key=lambda x: (
            -float(x["priority_score"]),
            -(x["days_since_last"] if x["days_since_last"] is not None else 9999.0),
            x["name"].lower(),
        )
    )

    critical_count = sum(1 for x in items if x["urgency"] == "critical")
    warning_count = sum(1 for x in items if x["urgency"] == "warning")
    healthy_count = sum(1 for x in items if x["urgency"] == "healthy")
    paused_count = sum(1 for x in items if x["urgency"] == "paused")
    approved_total = sum(x["approved_count"] for x in items)
    unreviewed_total = sum(x["unreviewed_count"] for x in items)
    broken_total = sum(x["broken_count"] for x in items)

    today_queue = [x for x in items if x["urgency"] in ("critical", "warning")][:5]

    return {
        "success": True,
        "summary": {
            "total_channels": len(items),
            "critical_count": critical_count,
            "warning_count": warning_count,
            "healthy_count": healthy_count,
            "paused_count": paused_count,
            "approved_total": approved_total,
            "unreviewed_total": unreviewed_total,
            "broken_total": broken_total,
        },
        "today_queue": today_queue,
        "channels": items,
    }


def get_channel_videos(
    channel_id: str,
    output_root: Path,
    credentials_dir: Path,
    config_path: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Tek bir kanalın geçerli videolarını ve bozuk klasörlerini döndürür."""
    mgr = _load_manager(config_path)
    ch = mgr.get_channel(channel_id)
    if not ch:
        raise LookupError(f"Kanal bulunamadı: {channel_id}")

    pulse, stock = compute_channel_pulse(ch, output_root, credentials_dir, now=now)
    videos = sorted(
        stock["videos"],
        key=lambda v: (0 if v["triage_status"] == "unreviewed" else 1, -v["mtime"]),
    )
    broken = sorted(stock["broken_folders"], key=lambda b: -b["mtime"])
    return {
        "success": True,
        "channel": pulse,
        "videos": videos,
        "broken_folders": broken,
    }


def set_video_triage(
    channel_id: str,
    folder_name: str,
    status: str,
    output_root: Path,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Videoyu 'approved', 'unreviewed' veya 'rejected' (karantina) olarak işaretler."""
    if status not in ("approved", "unreviewed", "rejected"):
        raise ValueError(f"Geçersiz triage durumu: {status}")

    mgr = _load_manager(config_path)
    if not mgr.get_channel(channel_id):
        raise LookupError(f"Kanal bulunamadı: {channel_id}")

    ch_dir = resolve_channel_output_dir(output_root, channel_id)
    yuklenecek_dir = ch_dir / "yuklenecek"
    folder_path = resolve_safe_subfolder(yuklenecek_dir, folder_name)
    if not folder_path.is_dir():
        raise LookupError(f"Video klasörü bulunamadı: {folder_name}")

    if status == "rejected":
        quarantine_dir = Path(output_root).resolve() / "quarantine" / _validate_simple_segment(channel_id)
        dest = _move_to_dir_unique(folder_path, quarantine_dir)
        return {
            "success": True,
            "channel_id": channel_id,
            "folder_name": folder_name,
            "status": "rejected",
            "quarantine_path": str(dest),
        }

    if _find_valid_video_file(folder_path) is None:
        raise ValueError(f"Klasörde geçerli (.mp4) video bulunamadı, onaylanamaz: {folder_name}")

    vinfo_path = folder_path / "video_info.json"
    existing: dict[str, Any] = {}
    if vinfo_path.is_file():
        try:
            loaded = json.loads(vinfo_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except Exception:
            existing = {}

    if not existing:
        meta = _read_video_meta(folder_path)
        existing = {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
        }
        if meta["created_at"]:
            existing["created_at"] = meta["created_at"]
        if meta["plan_id"]:
            existing["plan_id"] = meta["plan_id"]

    existing["triage_status"] = status
    existing["triaged_at"] = datetime.now(timezone.utc).isoformat()
    _write_json_atomic(vinfo_path, existing)

    return {
        "success": True,
        "channel_id": channel_id,
        "folder_name": folder_name,
        "status": status,
    }


def cleanup_broken_folders(
    output_root: Path,
    channel_id: str | None = None,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Geçerli .mp4 içermeyen yarım/bozuk klasörleri quarantine/_broken altına taşır."""
    mgr = _load_manager(config_path)
    if channel_id:
        ch = mgr.get_channel(channel_id)
        if not ch:
            raise LookupError(f"Kanal bulunamadı: {channel_id}")
        targets = [ch]
    else:
        targets = mgr.all_channels()

    root_resolved = Path(output_root).resolve()
    moved: list[dict[str, str]] = []

    for ch in targets:
        cid = str(ch.get("channel_id") or "")
        stock = scan_channel_stock(ch, root_resolved)
        if not stock["broken_folders"]:
            continue
        yuklenecek_dir = Path(stock["channel_dir"]) / "yuklenecek"
        broken_dest_root = root_resolved / "quarantine" / "_broken" / _validate_simple_segment(cid)
        for item in stock["broken_folders"]:
            fname = item["folder_name"]
            src = resolve_safe_subfolder(yuklenecek_dir, fname)
            if src.is_dir() and _find_valid_video_file(src) is None:
                dest = _move_to_dir_unique(src, broken_dest_root)
                moved.append(
                    {
                        "channel_id": cid,
                        "folder_name": fname,
                        "quarantine_path": str(dest),
                    }
                )

    return {
        "success": True,
        "moved_count": len(moved),
        "moved": moved,
    }


def _update_job(job_id: str, **updates: Any) -> None:
    with _UPLOAD_LOCK:
        job = _UPLOAD_JOBS.get(job_id)
        if job is not None:
            job.update(updates)


def _append_job_log(job_id: str, msg: str) -> None:
    with _UPLOAD_LOCK:
        job = _UPLOAD_JOBS.get(job_id)
        if job is not None:
            job["logs"].append(msg)


def get_upload_job_status(job_id: str) -> dict[str, Any]:
    with _UPLOAD_LOCK:
        job = _UPLOAD_JOBS.get(job_id)
        if not job:
            raise LookupError(f"Yükleme işi bulunamadı: {job_id}")
        return {
            **job,
            "items": list(job.get("items", [])),
            "logs": list(job.get("logs", [])),
        }


def start_approved_upload_batch(
    channel_id: str,
    folder_names: list[str],
    output_root: Path,
    credentials_dir: Path,
    config_path: Path | None = None,
    uploader_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Yalnızca 'approved' durumundaki videoları kanal temposuna göre sırayla YouTube'a yükler."""
    if not folder_names:
        raise ValueError("Yüklenecek en az bir onaylı video seçmelisiniz.")

    mgr = _load_manager(config_path)
    ch = mgr.get_channel(channel_id)
    if not ch:
        raise LookupError(f"Kanal bulunamadı: {channel_id}")

    cred_dir = Path(credentials_dir)
    token_file = cred_dir / f"{channel_id}_token.json"
    if not token_file.is_file():
        raise PermissionError(
            f"'{channel_id}' kanalı için YouTube API token dosyası bulunamadı. Önce YouTube Yükle ekranından kanalı yetkilendirin."
        )

    ch_dir = resolve_channel_output_dir(output_root, channel_id)
    yuklenecek_dir = ch_dir / "yuklenecek"

    seen: set[str] = set()
    validated_items: list[dict[str, Any]] = []
    for raw_name in folder_names:
        folder_path = resolve_safe_subfolder(yuklenecek_dir, raw_name)
        if folder_path.name in seen:
            continue
        seen.add(folder_path.name)

        if not folder_path.is_dir():
            raise LookupError(f"Video klasörü bulunamadı: {raw_name}")
        video_file = _find_valid_video_file(folder_path)
        if video_file is None:
            raise ValueError(f"'{raw_name}' klasöründe geçerli .mp4 dosyası yok.")
        meta = _read_video_meta(folder_path)
        if meta["triage_status"] != "approved":
            raise ValueError(
                f"'{raw_name}' henüz onaylanmamış (durum: {meta['triage_status']}). Yalnızca onaylı videolar yüklenebilir."
            )
        validated_items.append(
            {
                "folder_name": folder_path.name,
                "folder_path": folder_path,
                "video_file": video_file,
                "meta": meta,
            }
        )

    job_id = uuid.uuid4().hex[:12]
    job_record: dict[str, Any] = {
        "job_id": job_id,
        "channel_id": channel_id,
        "status": "running",
        "total": len(validated_items),
        "completed": 0,
        "failed": 0,
        "current_folder": None,
        "items": [],
        "logs": [f"{len(validated_items)} onaylı video için yükleme kuyruğu başlatıldı."],
    }
    with _UPLOAD_LOCK:
        _UPLOAD_JOBS[job_id] = job_record

    def _worker() -> None:
        ContentPlanner, YouTubeUploader, calculate_channel_next_schedule_slot, get_channel_timezone = _import_upload_deps()
        try:
            uploader = uploader_factory() if uploader_factory else YouTubeUploader(credentials_dir=str(cred_dir))
        except Exception as exc:
            _append_job_log(job_id, f"Uploader başlatılamadı: {exc}")
            _update_job(job_id, status="failed", failed=len(validated_items), current_folder=None)
            return

        tz_name = get_channel_timezone(str(ch.get("language") or "tr"))
        try:
            tz = zoneinfo.ZoneInfo(tz_name)
        except Exception:
            tz = zoneinfo.ZoneInfo("Europe/Istanbul")

        try:
            plan_rows = ContentPlanner(ch_dir).get_plan()
        except Exception:
            plan_rows = []

        slot = calculate_channel_next_schedule_slot(ch, plan_rows=plan_rows)
        base_dt_local: datetime = slot.get("scheduled_datetime") or (datetime.now() + timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)

        cadence = ch.get("cadence") or "every_2_days"
        cadence_days = CADENCE_DAYS.get(cadence) or 1.0
        step_days = max(1, int(math.ceil(cadence_days)))

        category = "entertainment" if ("yazan" in channel_id or "whatsapp" in channel_id) else "education"
        completed = 0
        failed = 0
        results: list[dict[str, Any]] = []

        for idx, item in enumerate(validated_items):
            folder_name = item["folder_name"]
            folder_path: Path = item["folder_path"]
            video_file: Path = item["video_file"]
            meta = item["meta"]

            _update_job(job_id, current_folder=folder_name)
            dt_local = base_dt_local + timedelta(days=idx * step_days)
            dt_utc = dt_local.replace(tzinfo=tz).astimezone(timezone.utc)
            publish_at_iso = dt_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            scheduled_display = dt_local.strftime("%Y-%m-%d %H:%M")

            thumb_str = meta.get("thumbnail_path") or ""
            thumb_path = thumb_str if (thumb_str and Path(thumb_str).is_file()) else None

            try:
                upload_res = uploader.upload(
                    channel_id=channel_id,
                    video_path=str(video_file),
                    title=meta["title"] or folder_name,
                    description=meta["description"] or "#Shorts",
                    tags=meta["tags"] or ["Shorts"],
                    category=category,
                    privacy="private",
                    thumbnail_path=thumb_path,
                    publish_at=publish_at_iso,
                )

                vinfo_path = folder_path / "video_info.json"
                vdata: dict[str, Any] = {}
                if vinfo_path.is_file():
                    try:
                        loaded = json.loads(vinfo_path.read_text(encoding="utf-8"))
                        if isinstance(loaded, dict):
                            vdata = loaded
                    except Exception:
                        vdata = {}
                vdata.update(
                    {
                        "uploaded_youtube": True,
                        "youtube_video_id": upload_res.get("video_id", ""),
                        "youtube_url": upload_res.get("url", ""),
                        "scheduled_for": scheduled_display,
                        "scheduled_publish_at": publish_at_iso,
                    }
                )
                _write_json_atomic(vinfo_path, vdata)
                _move_to_dir_unique(folder_path, ch_dir / "yuklenen")

                completed += 1
                results.append(
                    {
                        "folder_name": folder_name,
                        "status": "uploaded",
                        "video_id": upload_res.get("video_id", ""),
                        "url": upload_res.get("url", ""),
                        "scheduled_for": scheduled_display,
                    }
                )
                _append_job_log(job_id, f"✅ {folder_name} -> {scheduled_display}")
            except Exception as exc:
                failed += 1
                results.append(
                    {
                        "folder_name": folder_name,
                        "status": "failed",
                        "error": str(exc),
                    }
                )
                _append_job_log(job_id, f"❌ {folder_name}: {exc}")

            _update_job(job_id, completed=completed, failed=failed, items=list(results))

        final_status = "completed" if failed == 0 else ("failed" if completed == 0 else "partial")
        _update_job(job_id, status=final_status, current_folder=None, items=results)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return {
        "success": True,
        "job_id": job_id,
        "channel_id": channel_id,
        "total": len(validated_items),
        "status": "running",
    }
