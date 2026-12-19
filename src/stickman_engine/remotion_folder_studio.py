"""Render a Remotion stickman project folder with locally cloned voices."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import hashlib
import os
import sys
import tarfile
import tempfile
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

try:
    from src.series_cast_store import (
        ALL_EXCLUDED_CLONE_IDS,
        FOLDER_STUDIO_EXTRA_CLONE_IDS,
        PREFERRED_FEMALE_CLONE_ORDER,
        PREFERRED_MALE_CLONE_ORDER,
        get_clean_voice_catalog,
        get_series_cast,
        slugify_series,
    )
except ImportError:
    from series_cast_store import (
        ALL_EXCLUDED_CLONE_IDS,
        FOLDER_STUDIO_EXTRA_CLONE_IDS,
        PREFERRED_FEMALE_CLONE_ORDER,
        PREFERRED_MALE_CLONE_ORDER,
        get_clean_voice_catalog,
        get_series_cast,
        slugify_series,
    )


try:
    from src.stickman_engine.blender_folder_runner import (
        detect_blender_binary,
        detect_blender_spec,
        get_blender_version,
        is_remotion_project_dir,
        render_standalone_blender,
        run_blender_scripts,
    )
except ImportError:
    from stickman_engine.blender_folder_runner import (
        detect_blender_binary,
        detect_blender_spec,
        get_blender_version,
        is_remotion_project_dir,
        render_standalone_blender,
        run_blender_scripts,
    )


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_ROOT = PROJECT_ROOT / "output" / "stickman_folder_studio"
GEMINI_WORKSPACE_ROOT = PROJECT_ROOT / "scratch" / "gemini_skill_projects"
MAX_ZIP_FILES = 1000
MAX_ZIP_UNCOMPRESSED_BYTES = 150 * 1024 * 1024
MAX_TIMELINE_BYTES = 2 * 1024 * 1024
MAX_SCENES = 100
VALID_RENDER_TARGETS = {"local", "vps", "colab_gpu"}
SUPPORTED_LANGUAGES = {
    "ar", "da", "de", "el", "en", "es", "fi", "fr", "he", "hi", "it",
    "ja", "ko", "nl", "no", "pl", "pt", "ru", "sv", "tr", "zh",
}
FORBIDDEN_SYSTEM_ROOTS = (
    Path("/System"),
    Path("/etc"),
    Path("/private/etc"),
    Path("/usr"),
    Path("/bin"),
    Path("/sbin"),
    Path("/dev"),
    Path("/proc"),
    Path("/sys"),
    Path("/root"),
)


def _natural_sort_key(name: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", name)]


def _reject_symlinks(folder: Path) -> None:
    if folder.is_symlink() or any(path.is_symlink() for path in folder.rglob("*")):
        raise ValueError(f"Proje kaynaklarında sembolik bağlantı kullanılamaz: {folder.name}")


def _resolve_base_dir(path: str) -> Path:
    cleaned = str(path or "").strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
        cleaned = cleaned[1:-1].strip()
    if not cleaned:
        raise ValueError("Proje klasörü yolu boş olamaz.")

    candidate = Path(cleaned).expanduser()
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"Klasör bulunamadı: {path}") from exc

    if not resolved.is_dir():
        raise ValueError(f"Seçilen yol bir klasör değil: {path}")
    if resolved == Path(resolved.anchor) or any(
        resolved == forbidden or resolved.is_relative_to(forbidden)
        for forbidden in FORBIDDEN_SYSTEM_ROOTS
    ):
        raise ValueError("Sistem dizinleri proje klasörü olarak seçilemez.")
    return resolved


def _resolve_project_dir(path: str) -> Path:
    resolved = _resolve_base_dir(path)
    if is_remotion_project_dir(resolved):
        source_dir = resolved / "src"
        if not source_dir.is_dir() or not source_dir.resolve().is_relative_to(resolved):
            raise ValueError("Proje içinde geçerli bir src/ dizini bulunmalıdır.")
        _reject_symlinks(source_dir)
        return resolved

    if detect_blender_spec(resolved) is not None:
        _reject_symlinks(resolved)
        return resolved

    package_json = resolved / "package.json"
    if package_json.is_symlink() or not package_json.is_file():
        raise ValueError("Seçilen klasörde package.json veya Blender projesi (blender_manifest.json / blender/*.py) bulunamadı.")
    source_dir = resolved / "src"
    if not source_dir.is_dir() or not source_dir.resolve().is_relative_to(resolved):
        raise ValueError("Proje içinde geçerli bir src/ dizini bulunmalıdır.")
    _reject_symlinks(source_dir)
    return resolved


def _load_project(project_dir: str) -> tuple[Path, dict[str, Any], str]:
    root = _resolve_project_dir(project_dir)
    if not is_remotion_project_dir(root):
        blender_spec = detect_blender_spec(root)
        if blender_spec is not None:
            tl_cand = root / "src" / "timeline.json"
            if not tl_cand.is_file():
                tl_cand = root / "timeline.json"
            timeline: dict[str, Any] = {
                "fps": blender_spec["fps"],
                "width": blender_spec["width"],
                "height": blender_spec["height"],
                "scenes": [],
            }
            if tl_cand.is_file():
                if tl_cand.stat().st_size > MAX_TIMELINE_BYTES:
                    raise ValueError("timeline.json boyutu izin verilen sınırı aşıyor.")
                try:
                    loaded_tl = json.loads(tl_cand.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise ValueError(f"timeline.json okunamadı: {exc}") from exc
                if not isinstance(loaded_tl, dict):
                    raise ValueError("timeline.json bir JSON nesnesi olmalıdır.")
                timeline = {**timeline, **loaded_tl}

            scenes = timeline.get("scenes")
            if scenes is None:
                scenes = []
                timeline["scenes"] = scenes
            if not isinstance(scenes, list) or len(scenes) > MAX_SCENES:
                raise ValueError(f"timeline.json en fazla {MAX_SCENES} sahne içerebilir.")
            public_candidate = root / "public"
            if public_candidate.exists():
                public_dir = public_candidate.resolve()
                if not public_dir.is_relative_to(root) or not public_dir.is_dir():
                    raise ValueError("Proje klasöründe güvenli bir public/ dizini bulunmalıdır.")
                _reject_symlinks(public_candidate)
            for index, scene in enumerate(scenes, start=1):
                if not isinstance(scene, dict):
                    raise ValueError(f"{index}. sahne geçerli bir JSON nesnesi değil.")
                text = str(scene.get("text") or "").strip()
                if text:
                    speaker = str(scene.get("speaker") or "narrator").strip() or "narrator"
                    scene["speaker"] = speaker
                audio_file = scene.get("audioFile")
                if isinstance(audio_file, str) and audio_file.strip():
                    relative_audio = PurePosixPath(audio_file)
                    if relative_audio.is_absolute() or ".." in relative_audio.parts:
                        raise ValueError(f"{index}. sahnenin audioFile yolu public/ dışına çıkamaz.")
            return root, timeline, "Blender3D"

    timeline_path = root / "src" / "timeline.json"
    root_component = root / "src" / "Root.tsx"
    entrypoint = root / "src" / "index.ts"
    if not timeline_path.is_file() or not root_component.is_file() or not entrypoint.is_file():
        raise ValueError("Klasörde src/timeline.json, src/Root.tsx ve src/index.ts bulunmalıdır.")
    if timeline_path.stat().st_size > MAX_TIMELINE_BYTES:
        raise ValueError("timeline.json boyutu izin verilen sınırı aşıyor.")

    try:
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"timeline.json okunamadı: {exc}") from exc

    scenes = timeline.get("scenes") if isinstance(timeline, dict) else None
    if not isinstance(scenes, list) or not scenes or len(scenes) > MAX_SCENES:
        raise ValueError(f"timeline.json 1 ile {MAX_SCENES} arasında sahne içermelidir.")
    try:
        fps = float(timeline.get("fps", 30))
    except (TypeError, ValueError) as exc:
        raise ValueError("timeline.json içindeki fps geçersiz.") from exc
    if not 1 <= fps <= 120:
        raise ValueError("fps değeri 1 ile 120 arasında olmalıdır.")

    public_candidate = root / "public"
    public_dir = public_candidate.resolve()
    if not public_dir.is_relative_to(root) or not public_dir.is_dir():
        raise ValueError("Proje klasöründe güvenli bir public/ dizini bulunmalıdır.")
    _reject_symlinks(public_candidate)
    speakers: list[str] = []
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            raise ValueError(f"{index}. sahne geçerli bir JSON nesnesi değil.")
        text = str(scene.get("text") or "").strip()
        if not text:
            raise ValueError(f"{index}. sahnede seslendirilecek text alanı boş.")
        speaker = str(scene.get("speaker") or "narrator").strip() or "narrator"
        scene["speaker"] = speaker
        if speaker not in speakers:
            speakers.append(speaker)

        audio_file = scene.get("audioFile")
        if not isinstance(audio_file, str) or not audio_file.strip():
            raise ValueError(f"{index}. sahnede audioFile alanı eksik.")
        relative_audio = PurePosixPath(audio_file)
        if relative_audio.is_absolute() or ".." in relative_audio.parts:
            raise ValueError(f"{index}. sahnenin audioFile yolu public/ dışına çıkamaz.")
        existing_audio = (public_dir / Path(*relative_audio.parts)).resolve()
        if not existing_audio.is_relative_to(public_dir):
            raise ValueError(f"{index}. sahnenin audioFile yolu public/ dışına çıkamaz.")

        sfx_file = scene.get("sfxFile") or scene.get("sfx")
        if sfx_file:
            scene["sfxFile"] = str(sfx_file)
            relative_sfx = PurePosixPath(str(sfx_file))
            if relative_sfx.is_absolute() or ".." in relative_sfx.parts:
                raise ValueError(f"{index}. sahnenin sfxFile yolu public/ dışına çıkamaz.")
            existing_sfx = (public_dir / Path(*relative_sfx.parts)).resolve()
            if not existing_sfx.is_relative_to(public_dir):
                raise ValueError(f"{index}. sahnenin sfxFile yolu public/ dışına çıkamaz.")

    root_source = root_component.read_text(encoding="utf-8")
    match = re.search(r"<Composition\b[^>]*\bid\s*=\s*['\"]([^'\"]+)['\"]", root_source, re.S)
    if not match:
        raise ValueError("Root.tsx içinde sabit id değerine sahip bir Remotion Composition bulunamadı.")
    return root, timeline, match.group(1)


def _read_project_metadata(root: Path) -> dict[str, Any]:
    metadata_path = root / "metadata.json"
    metadata: dict[str, Any] = {}
    if metadata_path.is_file():
        if metadata_path.stat().st_size > MAX_TIMELINE_BYTES:
            raise ValueError("metadata.json boyutu izin verilen sınırı aşıyor.")
        try:
            parsed = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"metadata.json okunamadı: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("metadata.json bir JSON nesnesi olmalıdır.")
        metadata = parsed

    tags = metadata.get("tags", metadata.get("keywords", []))
    if isinstance(tags, str):
        tags = [tag.strip() for tag in tags.split(",") if tag.strip()]
    if not isinstance(tags, list):
        tags = []

    return {
        "title": str(metadata.get("title") or root.name).strip(),
        "description": str(metadata.get("description") or metadata.get("desc") or "").strip(),
        "tags": [str(tag).strip() for tag in tags if str(tag).strip()],
        "language": str(metadata.get("language") or "tr").strip().lower(),
        "shorts_mode": metadata.get("shorts_mode", True),
        "channel_id": str(metadata.get("channel_id") or "").strip(),
    }


def _prepare_render_timeline(
    root: Path,
    timeline: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    public_dir = root / "public"
    prepared = {**timeline, "scenes": [dict(scene) for scene in timeline["scenes"]]}
    missing_sfx = []
    for scene in prepared["scenes"]:
        sfx_file = scene.get("sfxFile")
        if not sfx_file:
            continue
        sfx_path = public_dir / Path(*PurePosixPath(str(sfx_file)).parts)
        if not sfx_path.is_file():
            missing_sfx.append({
                "scene_id": str(scene.get("id") or ""),
                "path": str(sfx_file),
            })
            scene.pop("sfxFile", None)
    return prepared, missing_sfx


def _write_upload_sidecars(
    output_dir: Path,
    channel_id: str,
    channel_info: dict[str, Any],
    title: str,
    description: str,
    tags: list[str],
    language: str,
    composition_id: str,
    fps: Any,
    video_path: Path,
    missing_sfx: list[dict[str, str]],
) -> dict[str, Any]:
    channel_name = str(channel_info.get("name") or channel_id)
    metadata_document = {
        "title": title,
        "description": description,
        "tags": tags,
        "keywords": tags,
        "language": language,
        "shorts_mode": bool(channel_info.get("shorts_mode", True)),
        "channel_id": channel_id,
        "channel_name": channel_name,
        "channel_handle": channel_info.get("youtube_handle", ""),
        "topic_category": channel_info.get("topic_category", ""),
        "folder": output_dir.name,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "composition_id": composition_id,
        "fps": fps,
        "video_path": str(video_path),
        "missing_optional_sfx": missing_sfx,
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata_document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "video_info.json").write_text(
        json.dumps(
            {
                "title": title,
                "description": description,
                "tags": tags,
                "shorts_mode": bool(channel_info.get("shorts_mode", True)),
                "channel_id": channel_id,
                "channel_name": channel_name,
                "video_path": str(video_path),
                "uploaded_youtube": False,
                "uploaded_instagram": False,
                "uploaded_tiktok": False,
                "created_at": metadata_document["created_at"],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    (output_dir / "youtube_metadata.txt").write_text(
        "BAŞLIK:\n"
        f"{title}\n\nAÇIKLAMA:\n{description}\n\nETİKETLER:\n"
        f"{', '.join(tags)}\n",
        encoding="utf-8",
    )
    return metadata_document


_FEMALE_SPEAKER_WORDS = {
    "female", "woman", "girl", "kadin", "kadın", "anne", "abla", "teyze", "kiz", "kız",
    "selin", "zeynep", "elif", "ayse", "ayşe", "leyla", "derya", "defne", "merve", "eda",
    "esra", "melis", "yasemin", "clara", "elena", "sarah", "emma", "sophia", "mia",
}
_ELDER_SPEAKER_WORDS = {"elder", "yasli", "yaşlı", "bilge", "gizemli", "dede", "nine"}


def _infer_speaker_gender(
    speaker: str,
    char_meta: dict[str, Any] | None = None,
    scene_gender: str = "",
) -> str:
    explicit = str((char_meta or {}).get("gender") or scene_gender or "").strip().casefold()
    if explicit in ("female", "kadin", "kadın", "f"):
        return "female"
    if explicit in ("male", "erkek", "m"):
        return "male"
    normalized = re.sub(r"[^a-z0-9ğüşöçıİ]+", "_", speaker.casefold()).strip("_")
    tokens = set(normalized.split("_")) | {normalized}
    if any(w in tokens or w in normalized for w in _FEMALE_SPEAKER_WORDS):
        return "female"
    return "male"


def _parse_timeline_characters(timeline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw_chars = timeline.get("characters")
    parsed: dict[str, dict[str, Any]] = {}
    if isinstance(raw_chars, list):
        for entry in raw_chars:
            if not isinstance(entry, dict):
                continue
            cid = str(entry.get("id") or entry.get("speaker") or entry.get("name") or "").strip()
            if cid:
                parsed[cid] = entry
    elif isinstance(raw_chars, dict):
        for cid, entry in raw_chars.items():
            if isinstance(entry, dict):
                parsed[str(cid)] = entry
    return parsed


def _parse_timeline_series(timeline: dict[str, Any], metadata: dict[str, Any], fallback_name: str) -> dict[str, Any]:
    raw = timeline.get("series") if isinstance(timeline.get("series"), dict) else {}
    is_series = bool(raw.get("isSeries") or raw.get("is_series") or metadata.get("series_slug"))
    series_title = str(
        raw.get("seriesTitle") or raw.get("series_title") or metadata.get("series_title") or ""
    ).strip()
    raw_slug = str(
        raw.get("seriesSlug") or raw.get("series_slug") or metadata.get("series_slug") or ""
    ).strip()
    series_slug = slugify_series(raw_slug or series_title) if (raw_slug or series_title or is_series) else ""
    if not series_title and series_slug:
        series_title = fallback_name
    try:
        ep_num = int(raw.get("episodeNumber") or raw.get("episode_number") or 1)
    except (TypeError, ValueError):
        ep_num = 1
    return {
        "is_series": is_series,
        "series_slug": series_slug,
        "series_title": series_title,
        "episode_number": ep_num,
    }


def _suggest_clones_for_speakers(
    speakers: list[str],
    clones: list[dict[str, Any]],
    active_clone_id: str = "",
    speaker_meta: dict[str, dict[str, Any]] | None = None,
    locked_voice_map: dict[str, str] | None = None,
) -> dict[str, str]:
    catalog = get_clean_voice_catalog(clones, include_ids=FOLDER_STUDIO_EXTRA_CLONE_IDS)
    available_clones = [c for c in catalog["all"] if c.get("id") and c.get("voice_prompt_available")]
    if not available_clones:
        available_clones = [c for c in catalog["all"] if c.get("id")]
    clone_by_id = {str(c["id"]): c for c in available_clones}
    clone_by_name = {
        str(c.get("name") or "").casefold(): str(c["id"])
        for c in available_clones
        if c.get("name")
    }

    male_pool = [c["id"] for c in catalog["male"] if c["id"] in clone_by_id]
    female_pool = [
        c["id"] for c in catalog["female"]
        if c["id"] in clone_by_id and c.get("accent") != "foreign_tr_en"
    ]
    foreign_female_pool = [c["id"] for c in catalog["foreign_female"] if c["id"] in clone_by_id]
    if not female_pool:
        female_pool = [c["id"] for c in catalog["female"] if c["id"] in clone_by_id]

    safe_active = active_clone_id if active_clone_id not in (ALL_EXCLUDED_CLONE_IDS - FOLDER_STUDIO_EXTRA_CLONE_IDS) else ""

    def choose_clone(speaker: str, male_index: int, female_index: int) -> tuple[str, int, int]:
        meta = (speaker_meta or {}).get(speaker) or {}
        if locked_voice_map and locked_voice_map.get(speaker) in clone_by_id:
            return locked_voice_map[speaker], male_index, female_index

        gender = _infer_speaker_gender(speaker, meta)
        accent = str(meta.get("accent") or "").strip().casefold()
        target_pool = male_pool if gender == "male" else female_pool

        suggested_id = str(meta.get("suggestedVoiceId") or meta.get("suggested_voice_id") or "").strip()
        if suggested_id and suggested_id in clone_by_id and suggested_id not in (ALL_EXCLUDED_CLONE_IDS - FOLDER_STUDIO_EXTRA_CLONE_IDS):
            s_clone = clone_by_id[suggested_id]
            if s_clone.get("gender") == gender:
                return suggested_id, male_index, female_index

        normalized = re.sub(r"[^a-z0-9ğüşöçıİ]+", "_", speaker.casefold()).strip("_")
        for clone_name, clone_id in clone_by_name.items():
            if normalized and (normalized in clone_name or clone_name in normalized):
                if clone_by_id[clone_id].get("gender") == gender:
                    return clone_id, male_index, female_index

        if gender == "female":
            if accent in ("foreign_tr", "foreign_tr_en", "en_native") and foreign_female_pool:
                return foreign_female_pool[0], male_index, female_index
            if female_pool:
                return female_pool[female_index % len(female_pool)], male_index, female_index + 1

        if any(word in normalized for word in _ELDER_SPEAKER_WORDS):
            for elder_id in ("vc_1796244160", "vc_story_cast_elder_bass"):
                if elder_id in clone_by_id:
                    return elder_id, male_index, female_index

        if normalized in ("narrator", "anlatici", "anlatıcı", "host", "sunucu") or meta.get("role") == "narrator":
            if gender == "female" and female_pool:
                return female_pool[0], male_index, female_index + 1
            for candidate in (safe_active, "vc_1796244111", "vc_1796243800", "vc_story_cast_male_deep"):
                if candidate and candidate in clone_by_id and clone_by_id[candidate].get("gender") == "male":
                    return candidate, male_index, female_index

        if target_pool:
            idx = male_index if gender == "male" else female_index
            candidate = target_pool[idx % len(target_pool)]
            return candidate, male_index + (1 if gender == "male" else 0), female_index + (1 if gender == "female" else 0)

        fallback = safe_active if safe_active in clone_by_id else next(iter(clone_by_id), "")
        return fallback, male_index, female_index

    suggestions: dict[str, str] = {}
    male_index = female_index = 0
    for speaker in dict.fromkeys(speakers):
        suggestions[speaker], male_index, female_index = choose_clone(speaker, male_index, female_index)
    return suggestions


def _discover_season_episodes(season_root: Path) -> tuple[list[Path], list[dict[str, str]]]:
    def _scan_dir(scan_root: Path) -> tuple[list[Path], list[dict[str, str]]]:
        eps: list[Path] = []
        skipped: list[dict[str, str]] = []
        children = sorted(
            (
                entry for entry in scan_root.iterdir()
                if entry.is_dir()
                and not entry.name.startswith(".")
                and entry.name not in ("__pycache__", "node_modules", "blender", "scripts", "out", "public", "src")
            ),
            key=lambda p: _natural_sort_key(p.name),
        )
        for child in children:
            try:
                _load_project(str(child))
                eps.append(child.resolve())
            except ValueError as exc:
                skipped.append({"folder": child.name, "reason": str(exc)})
        return eps, skipped

    episodes, skipped_folders = _scan_dir(season_root)
    if not episodes and (season_root / "episodes").is_dir():
        ep_sub, skipped_sub = _scan_dir(season_root / "episodes")
        if ep_sub:
            return ep_sub, skipped_sub
    return episodes, skipped_folders


def _inspect_single_project(
    project_dir: str,
    clones: list[dict[str, Any]],
    active_clone_id: str = "",
    channel_id: str = "",
    series_slug: str = "",
) -> dict[str, Any]:
    root, timeline, composition_id = _load_project(project_dir)
    _, asset_warnings = _prepare_render_timeline(root, timeline)
    metadata = _read_project_metadata(root)
    scenes = timeline["scenes"]
    char_map = _parse_timeline_characters(timeline)
    series_info = _parse_timeline_series(timeline, metadata, root.name)
    effective_series_slug = slugify_series(series_slug) if series_slug else series_info["series_slug"]
    saved_cast = get_series_cast(channel_id, effective_series_slug) if effective_series_slug else None
    locked_voice_map = (saved_cast or {}).get("voice_map") or {}

    speakers_ordered = list(
        dict.fromkeys(
            str(scene.get("speaker") or "narrator")
            for scene in scenes
            if str(scene.get("text") or "").strip()
        )
    )
    scene_genders = {
        str(scene.get("speaker") or "narrator"): str(scene.get("speakerGender") or "")
        for scene in scenes
        if scene.get("speakerGender")
    }
    speaker_meta: dict[str, dict[str, Any]] = {}
    for sp in speakers_ordered:
        cm = dict(char_map.get(sp) or {})
        cm["gender"] = _infer_speaker_gender(sp, cm, scene_genders.get(sp, ""))
        speaker_meta[sp] = cm

    catalog = get_clean_voice_catalog(clones, include_ids=FOLDER_STUDIO_EXTRA_CLONE_IDS)
    suggestions = _suggest_clones_for_speakers(
        speakers_ordered,
        catalog["all"],
        active_clone_id=active_clone_id,
        speaker_meta=speaker_meta,
        locked_voice_map=locked_voice_map,
    )
    blender_spec = detect_blender_spec(root)
    render_mode_raw = str(timeline.get("renderMode") or timeline.get("render_mode") or "").strip().lower()
    is_3d = render_mode_raw == "3d" or ((root / "package.json").is_file() and _project_uses_webgl(root / "package.json"))
    if blender_spec is not None:
        render_engine = blender_spec.get("render_engine", "3d")
    else:
        render_engine = "3d" if is_3d else "2d"

    speakers_payload = []
    new_speakers: list[str] = []
    for speaker in suggestions:
        meta = speaker_meta.get(speaker) or {}
        is_locked = speaker in locked_voice_map
        if not is_locked:
            new_speakers.append(speaker)
        speakers_payload.append({
            "name": speaker,
            "display_name": str(meta.get("name") or speaker),
            "gender": meta.get("gender", "male"),
            "accent": str(meta.get("accent") or "tr_native"),
            "role": str(meta.get("role") or ""),
            "locked_from_series": is_locked,
            "suggested_clone_id": suggestions.get(speaker, ""),
            "scene_count": sum(1 for scene in scenes if scene.get("speaker") == speaker),
        })

    blender_info = (
        {
            "mode": blender_spec["mode"],
            "scripts": blender_spec["scripts"],
            "blend_file": blender_spec["blend_file"],
            "audio_script": blender_spec["audio_script"],
            "blender_available": bool(detect_blender_binary()),
            "blender_version": get_blender_version(),
        }
        if blender_spec is not None
        else None
    )

    return {
        "mode": "single",
        "render_engine": render_engine,
        "blender_info": blender_info,
        "project_dir": str(root),
        "project_name": root.name,
        "composition_id": composition_id,
        "fps": timeline.get("fps", 30),
        "width": timeline.get("width", 1080),
        "height": timeline.get("height", 1920),
        "scene_count": len(scenes),
        "metadata": metadata,
        "series": {
            **series_info,
            "series_slug": effective_series_slug or series_info["series_slug"],
            "has_saved_cast": bool(saved_cast),
            "locked_voice_map": locked_voice_map,
            "new_speakers": new_speakers,
        },
        "asset_warnings": asset_warnings,
        "speakers": speakers_payload,
        "scenes": [
            {
                "id": scene.get("id", f"scene_{index + 1}"),
                "title": scene.get("title") or f"Sahne {index + 1}",
                "speaker": str(scene.get("speaker") or ""),
                "speaker_gender": speaker_meta.get(str(scene.get("speaker") or ""), {}).get("gender", "male"),
                "text": str(scene.get("text") or ""),
            }
            for index, scene in enumerate(scenes)
        ],
        "clones": catalog["all"],
    }


def inspect_project(
    project_dir: str,
    clones: list[dict[str, Any]],
    active_clone_id: str = "",
    channel_id: str = "",
    series_slug: str = "",
) -> dict[str, Any]:
    base = _resolve_base_dir(project_dir)
    if (base / "package.json").is_file() or detect_blender_spec(base) is not None:
        return _inspect_single_project(
            str(base),
            clones,
            active_clone_id=active_clone_id,
            channel_id=channel_id,
            series_slug=series_slug,
        )

    episodes, skipped_folders = _discover_season_episodes(base)
    if not episodes:
        if skipped_folders:
            first = skipped_folders[0]
            raise ValueError(
                f"Seçilen klasörde geçerli Stickman bölümü bulunamadı ({first['folder']}: {first['reason']})."
            )
        raise ValueError("Seçilen klasörde package.json veya geçerli Stickman bölüm alt klasörü bulunamadı.")

    catalog = get_clean_voice_catalog(clones, include_ids=FOLDER_STUDIO_EXTRA_CLONE_IDS)
    season_manifest_path = base / "season_manifest.json"
    season_manifest: dict[str, Any] = {}
    if season_manifest_path.is_file():
        try:
            parsed_sm = json.loads(season_manifest_path.read_text(encoding="utf-8"))
            if isinstance(parsed_sm, dict):
                season_manifest = parsed_sm
        except Exception:
            pass

    effective_series_slug = slugify_series(
        series_slug or str(season_manifest.get("seriesSlug") or season_manifest.get("series_slug") or base.name)
    )
    saved_cast = get_series_cast(channel_id, effective_series_slug) if effective_series_slug else None
    locked_voice_map = (saved_cast or {}).get("voice_map") or {}

    episode_items: list[dict[str, Any]] = []
    speaker_scene_counts: dict[str, int] = {}
    speaker_ep_counts: dict[str, int] = {}
    merged_speaker_meta: dict[str, dict[str, Any]] = {}
    all_warnings: list[dict[str, str]] = []
    total_scenes = 0
    any_3d = False

    for idx, ep_path in enumerate(episodes, start=1):
        ep_info = _inspect_single_project(
            str(ep_path),
            catalog["all"],
            active_clone_id=active_clone_id,
            channel_id=channel_id,
            series_slug=effective_series_slug,
        )
        if ep_info.get("render_engine") == "3d":
            any_3d = True
        total_scenes += ep_info["scene_count"]
        for w in ep_info.get("asset_warnings", []):
            all_warnings.append({**w, "episode_name": ep_path.name})
        for sp in ep_info.get("speakers", []):
            sname = sp["name"]
            speaker_scene_counts[sname] = speaker_scene_counts.get(sname, 0) + sp["scene_count"]
            speaker_ep_counts[sname] = speaker_ep_counts.get(sname, 0) + 1
            if sname not in merged_speaker_meta:
                merged_speaker_meta[sname] = {
                    "name": sp.get("display_name") or sname,
                    "gender": sp.get("gender") or "male",
                    "accent": sp.get("accent") or "tr_native",
                    "role": sp.get("role") or "",
                }
        episode_items.append({
            "index": idx,
            "name": ep_path.name,
            "project_dir": str(ep_path),
            "composition_id": ep_info["composition_id"],
            "fps": ep_info["fps"],
            "scene_count": ep_info["scene_count"],
            "metadata": ep_info["metadata"],
            "speakers": [sp["name"] for sp in ep_info.get("speakers", [])],
        })

    union_speakers = list(speaker_scene_counts.keys())
    suggestions = _suggest_clones_for_speakers(
        union_speakers,
        catalog["all"],
        active_clone_id=active_clone_id,
        speaker_meta=merged_speaker_meta,
        locked_voice_map=locked_voice_map,
    )
    first_meta = episode_items[0]["metadata"]

    return {
        "mode": "season",
        "render_engine": "3d" if any_3d else "2d",
        "project_dir": str(base),
        "project_name": base.name,
        "composition_id": f"{len(episode_items)} bölüm",
        "fps": episode_items[0]["fps"],
        "scene_count": total_scenes,
        "episode_count": len(episode_items),
        "episodes": episode_items,
        "skipped_folders": skipped_folders,
        "metadata": {
            "title": str(season_manifest.get("seriesTitle") or base.name),
            "description": "",
            "tags": [],
            "language": first_meta.get("language", "tr"),
            "shorts_mode": first_meta.get("shorts_mode", True),
            "channel_id": first_meta.get("channel_id", ""),
        },
        "series": {
            "is_series": True,
            "series_slug": effective_series_slug,
            "series_title": str(season_manifest.get("seriesTitle") or base.name),
            "episode_number": 1,
            "has_saved_cast": bool(saved_cast),
            "locked_voice_map": locked_voice_map,
            "new_speakers": [s for s in union_speakers if s not in locked_voice_map],
        },
        "asset_warnings": all_warnings,
        "speakers": [
            {
                "name": sname,
                "display_name": merged_speaker_meta.get(sname, {}).get("name", sname),
                "gender": merged_speaker_meta.get(sname, {}).get("gender", "male"),
                "accent": merged_speaker_meta.get(sname, {}).get("accent", "tr_native"),
                "role": merged_speaker_meta.get(sname, {}).get("role", ""),
                "locked_from_series": sname in locked_voice_map,
                "suggested_clone_id": suggestions.get(sname, ""),
                "scene_count": speaker_scene_counts[sname],
                "episode_count": speaker_ep_counts[sname],
            }
            for sname in union_speakers
        ],
        "scenes": [],
        "clones": catalog["all"],
    }


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    duration = float(result.stdout.strip())
    if duration <= 0:
        raise RuntimeError(f"Üretilen ses süresi geçersiz: {path.name}")
    return duration


_WEBGL_PACKAGES = ("three", "@remotion/three", "@react-three/fiber", "@react-three/drei")


def _read_declared_dependencies(pkg_json: Path, include_dev: bool = False) -> dict[str, str]:
    if not pkg_json.is_file():
        return {}
    try:
        data = json.loads(pkg_json.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    deps: dict[str, str] = {}
    for key in (("dependencies", "devDependencies") if include_dev else ("dependencies",)):
        block = data.get(key)
        if isinstance(block, dict):
            for name, ver in block.items():
                if isinstance(name, str) and name.strip():
                    deps[name.strip()] = str(ver or "")
    return deps


def _missing_declared_dependencies(pkg_json: Path, modules_dir: Path) -> list[str]:
    deps = _read_declared_dependencies(pkg_json, include_dev=False)
    missing: list[str] = []
    for pkg_name in sorted(deps):
        pkg_path = modules_dir.joinpath(*pkg_name.split("/"))
        if not pkg_path.exists():
            missing.append(pkg_name)
    return missing


def _project_uses_webgl(pkg_json: Path) -> bool:
    deps = _read_declared_dependencies(pkg_json, include_dev=True)
    return any(pkg in deps for pkg in _WEBGL_PACKAGES)


def _symlink_package_entry(pkg_src: Path, pkg_dst: Path) -> None:
    if pkg_dst.exists() or pkg_dst.is_symlink():
        return
    pkg_dst.symlink_to(pkg_src.resolve(), target_is_directory=pkg_src.is_dir())


def _supplement_missing_from_fallback(
    missing: list[str], fallback_modules: Path, isolated_modules: Path
) -> None:
    for pkg_name in missing:
        src_pkg = fallback_modules.joinpath(*pkg_name.split("/"))
        if not src_pkg.exists():
            continue
        if "/" in pkg_name:
            scope, subpkg = pkg_name.split("/", 1)
            scope_dir = isolated_modules / scope
            if scope_dir.is_symlink():
                orig_scope = scope_dir.resolve()
                scope_dir.unlink()
                scope_dir.mkdir(parents=True, exist_ok=True)
                for item in orig_scope.iterdir():
                    _symlink_package_entry(item, scope_dir / item.name)
            elif not scope_dir.exists():
                scope_dir.mkdir(parents=True, exist_ok=True)
            _symlink_package_entry(src_pkg, scope_dir / subpkg)
        else:
            _symlink_package_entry(src_pkg, isolated_modules / pkg_name)


def _detect_shared_remotion_version(fallback_modules: Path) -> str:
    pkg_file = fallback_modules / "remotion" / "package.json"
    try:
        ver = str(json.loads(pkg_file.read_text(encoding="utf-8")).get("version") or "").strip()
        if ver:
            return ver
    except Exception:
        pass
    return "4.0.529"


def _normalize_remotion_package_json(pkg_json: Path, target_version: str) -> None:
    if not pkg_json.is_file():
        return
    try:
        data = json.loads(pkg_json.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(data, dict):
        return
    changed = False
    clean_ver = str(target_version or "4.0.529").lstrip("^~").strip() or "4.0.529"
    for section in ("dependencies", "devDependencies"):
        block = data.get(section)
        if not isinstance(block, dict):
            continue
        for k, v in list(block.items()):
            if k == "remotion" or k.startswith("@remotion/"):
                if str(v) != clean_ver:
                    block[k] = clean_ver
                    changed = True
            elif k == "zod" and str(v) != "4.5.4":
                block[k] = "4.5.4"
                changed = True
    if changed:
        pkg_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _copy_render_inputs(source: Path, destination: Path, is_standalone_blender: bool = False) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    if (source / "src").is_dir() and not (source / "src").is_symlink():
        shutil.copytree(source / "src", destination / "src", symlinks=False)
    else:
        (destination / "src").mkdir(parents=True, exist_ok=True)

    if (source / "public").is_dir() and not (source / "public").is_symlink():
        shutil.copytree(source / "public", destination / "public", symlinks=False)
    else:
        (destination / "public").mkdir(parents=True, exist_ok=True)

    for optional_dir in ("scripts", "blender", "assets"):
        cand_dir = source / optional_dir
        if cand_dir.is_dir() and not cand_dir.is_symlink():
            shutil.copytree(cand_dir, destination / optional_dir, symlinks=False)

    for meta_name in ("blender_manifest.json", "wan_manifest.json", "timeline.json", "metadata.json", "tsconfig.json"):
        cand_file = source / meta_name
        if cand_file.is_file() and not cand_file.is_symlink():
            shutil.copy2(cand_file, destination / meta_name)

    for extra in source.iterdir():
        if extra.is_file() and not extra.is_symlink() and extra.suffix.lower() in (".py", ".blend"):
            shutil.copy2(extra, destination / extra.name)

    if is_standalone_blender:
        (destination / "public" / "audio").mkdir(parents=True, exist_ok=True)
        (destination / "out" / "frames").mkdir(parents=True, exist_ok=True)
        return

    shutil.copy2(source / "package.json", destination / "package.json")

    source_modules = source / "node_modules"
    fallback_modules = PROJECT_ROOT / "remotion" / "node_modules"
    shared_ver = _detect_shared_remotion_version(fallback_modules)
    pkg_json = destination / "package.json"
    _normalize_remotion_package_json(pkg_json, shared_ver)

    modules = source_modules if source_modules.is_dir() else fallback_modules
    if not modules.is_dir():
        raise RuntimeError("Remotion bağımlılıkları bulunamadı (node_modules).")
    isolated_modules = destination / "node_modules"
    isolated_modules.mkdir()
    for package in modules.resolve().iterdir():
        if package.name in (".cache", ".remotion"):
            continue
        _symlink_package_entry(package, isolated_modules / package.name)

    missing = _missing_declared_dependencies(pkg_json, isolated_modules)
    if missing and source_modules.is_dir() and fallback_modules.is_dir():
        _supplement_missing_from_fallback(missing, fallback_modules, isolated_modules)
        missing = _missing_declared_dependencies(pkg_json, isolated_modules)

    if missing:
        shutil.rmtree(isolated_modules, ignore_errors=True)
        install_res = subprocess.run(
            ["npm", "install", "--no-audit", "--no-fund", "--legacy-peer-deps"],
            cwd=destination,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if install_res.returncode != 0:
            detail = (install_res.stderr or install_res.stdout or "npm install başarısız oldu.")[-2000:]
            raise RuntimeError(
                f"Eksik Remotion/3D bağımlılıkları ({', '.join(missing)}) yüklenemedi: {detail}"
            )


def _run_media_fetch(working_dir: Path, progress=None) -> dict[str, Any]:
    """Görselleri getirir; eksik kalan varsa MediaFetchError (tüm eksiklerin listesiyle) fırlatır."""
    try:
        from src.stickman_engine.media_fetcher import fetch_media
    except ImportError:
        from stickman_engine.media_fetcher import fetch_media
    result = fetch_media(working_dir, progress=progress)
    result.setdefault("warning", "")
    return result


def _credits_description_block(credits: list[dict[str, str]], language: str) -> str:
    if not credits:
        return ""
    head = "Görsel kaynakları:" if (language or "tr") == "tr" else "Image credits:"
    seen, lines = set(), []
    for c in credits:
        c = {**c, "url": c["url"].split("?")[0]}
        key = c["url"]
        if key in seen:
            continue
        seen.add(key)
        title = c["title"].replace("File:", "").strip()
        lines.append(f"- {title} ({c['license']}) via Wikimedia Commons: {c['url']}")
    return "\n\n" + head + "\n" + "\n".join(lines)


def _delete_source_project_dir(root: Path, output_dir: Path) -> tuple[bool, str | None]:
    """Delete a successfully rendered source Stickman folder if it passes safety checks."""
    resolved = root.resolve()
    resolved_out = output_dir.resolve()
    home_dir = Path.home().resolve()
    protected_user_dirs = {
        home_dir,
        home_dir / "Desktop",
        home_dir / "Downloads",
        home_dir / "Documents",
    }
    is_valid_project_files = (
        ((resolved / "package.json").is_file() and (resolved / "src" / "timeline.json").is_file())
        or detect_blender_spec(resolved) is not None
    )
    if (
        resolved == PROJECT_ROOT
        or PROJECT_ROOT.is_relative_to(resolved)
        or resolved_out == resolved
        or resolved_out.is_relative_to(resolved)
        or resolved == Path(resolved.anchor)
        or resolved in protected_user_dirs
        or any(resolved == f or resolved.is_relative_to(f) for f in FORBIDDEN_SYSTEM_ROOTS)
        or not is_valid_project_files
    ):
        return False, "Güvenlik nedeniyle kaynak klasör otomatik silinmedi."
    try:
        shutil.rmtree(resolved)
        return True, None
    except OSError as exc:
        return False, str(exc)


def _delete_empty_season_dir(season_root: Path, output_root: Path) -> tuple[bool, str | None]:
    """Delete season parent directory after all episodes succeed if only OS junk remains."""
    resolved = season_root.resolve()
    resolved_out = output_root.resolve()
    home_dir = Path.home().resolve()
    protected_user_dirs = {
        home_dir,
        home_dir / "Desktop",
        home_dir / "Downloads",
        home_dir / "Documents",
    }
    if (
        resolved == PROJECT_ROOT
        or PROJECT_ROOT.is_relative_to(resolved)
        or resolved_out == resolved
        or resolved_out.is_relative_to(resolved)
        or resolved == Path(resolved.anchor)
        or resolved in protected_user_dirs
        or any(resolved == f or resolved.is_relative_to(f) for f in FORBIDDEN_SYSTEM_ROOTS)
    ):
        return False, "Güvenlik nedeniyle sezon ana klasörü otomatik silinmedi."

    try:
        remaining = [
            entry for entry in resolved.iterdir()
            if entry.name not in (".DS_Store", "Thumbs.db")
        ]
        if remaining:
            return False, None
        shutil.rmtree(resolved)
        return True, None
    except OSError as exc:
        return False, str(exc)


def _is_valid_channel_id(channel_id: str | None) -> bool:
    cid = str(channel_id or "").strip()
    if not cid or cid in (".", "..") or "/" in cid or "\\" in cid or "\x00" in cid:
        return False
    if not re.fullmatch(r"[\w-]+", cid):
        return False
    output_root = (PROJECT_ROOT / "output").resolve()
    return (output_root / cid).resolve().is_relative_to(output_root)


def _unique_upload_dir(base_yuklenecek: Path, safe_name: str, stamp: str) -> Path:
    candidate = base_yuklenecek / f"{safe_name}_{stamp}"
    counter = 2
    while candidate.exists():
        candidate = base_yuklenecek / f"{safe_name}_{stamp}_{counter}"
        counter += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def _render_remotion_on_vps(
    working_dir: Path,
    composition_id: str,
    local_video_path: Path,
    progress=None,
) -> None:
    try:
        from src.remote_runner import RemoteRunner
    except ImportError:
        from remote_runner import RemoteRunner

    runner = RemoteRunner()
    if not runner.host or not runner.key_path or not Path(runner.key_path).is_file():
        raise RuntimeError("VPS bağlantı ayarları (REMOTE_WORKER_HOST / SSH anahtarı) eksik veya bulunamadı.")

    job_id = f"stickman_vps_{uuid.uuid4().hex[:10]}"
    remote_job = f"{runner.remote_dir.rstrip('/')}/jobs/{job_id}"
    remote_work = f"{remote_job}/work"
    remote_bundle = f"{remote_job}/bundle.tar.gz"
    remote_mp4 = f"{remote_job}/final.mp4"
    remote_mods = f"{runner.remote_dir.rstrip('/')}/remotion/node_modules"
    remote_cli = f"{remote_mods}/.bin/remotion"

    ssh_opts = [
        "-i", runner.key_path,
        "-o", f"StrictHostKeyChecking={runner.strict_host_key_checking}",
        "-o", "ConnectTimeout=15",
    ]

    with tempfile.NamedTemporaryFile(prefix="stickman_vps_", suffix=".tar.gz", delete=False) as tf:
        tar_path = Path(tf.name)

    try:
        if progress:
            progress(82, "Klon sesler hazır. Proje paketi VPS sunucusuna yükleniyor...")
        with tarfile.open(tar_path, "w:gz") as tar:
            for item_name in ("src", "public", "package.json", "tsconfig.json"):
                src_item = working_dir / item_name
                if src_item.exists():
                    tar.add(src_item, arcname=item_name)

        rc, _, err = runner._run_ssh_cmd(f"mkdir -p {shlex.quote(remote_work)}", timeout=20)
        if rc != 0:
            raise RuntimeError(f"VPS iş klasörü oluşturulamadı: {err.strip()}")

        scp_up = subprocess.run(
            ["scp", *ssh_opts, str(tar_path), f"{runner.user}@{runner.host}:{remote_bundle}"],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if scp_up.returncode != 0:
            raise RuntimeError(f"Proje paketi VPS'e yüklenemedi: {(scp_up.stderr or scp_up.stdout)[-1000:]}")

        if progress:
            progress(86, "VPS sunucusunda Remotion videosu derleniyor (nice 19)...")

        gl_flag = " --gl swangle" if _project_uses_webgl(working_dir / "package.json") else ""
        remote_script = (
            f"tar -xzf {shlex.quote(remote_bundle)} -C {shlex.quote(remote_work)} && "
            f"mkdir -p {shlex.quote(remote_work + '/node_modules')} && "
            f"shopt -s dotglob nullglob && "
            f"for pkg in {shlex.quote(remote_mods)}/*; do "
            f"b=$(basename \"$pkg\"); [ \"$b\" = \".cache\" ] && continue; "
            f"ln -sfn \"$pkg\" {shlex.quote(remote_work + '/node_modules')}/\"$b\"; done && "
            f"cd {shlex.quote(remote_work)} && "
            f"nice -n 19 node {shlex.quote(remote_cli)} render src/index.ts {shlex.quote(composition_id)} "
            f"{shlex.quote(remote_mp4)} --codec h264 --crf 18 --concurrency=2{gl_flag}"
        )
        ssh_render = subprocess.run(
            [
                "ssh",
                *ssh_opts,
                "-o", "ServerAliveInterval=15",
                "-o", "ServerAliveCountMax=6",
                f"{runner.user}@{runner.host}",
                f"bash -lc {shlex.quote(remote_script)}",
            ],
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
        )
        if ssh_render.returncode != 0:
            detail = (ssh_render.stderr or ssh_render.stdout or "VPS Remotion render başarısız oldu.")[-4000:]
            raise RuntimeError(detail)

        if progress:
            progress(96, "VPS render tamamlandı, video Mac'e indiriliyor...")

        scp_down = subprocess.run(
            ["scp", *ssh_opts, f"{runner.user}@{runner.host}:{remote_mp4}", str(local_video_path)],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if scp_down.returncode != 0:
            raise RuntimeError(f"VPS'ten final.mp4 indirilemedi: {(scp_down.stderr or scp_down.stdout)[-1000:]}")
    finally:
        tar_path.unlink(missing_ok=True)
        try:
            runner._run_ssh_cmd(f"rm -rf {shlex.quote(remote_job)}", timeout=20)
        except Exception:
            pass


def _render_blender_on_colab_gpu(
    working_dir: Path,
    blender_spec: dict[str, Any],
    output_mp4: Path,
    timeline: dict[str, Any],
    channel_id: str,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    language: str = "tr",
    progress=None,
    broker_client=None,
) -> None:
    """Package Blender working_dir into a ZIP, dispatch to Oracle GPU Broker for Colab Pro, and download final.mp4."""
    if broker_client is None:
        try:
            from src.gpu_broker_client import GpuBrokerClient
        except ImportError:
            from gpu_broker_client import GpuBrokerClient
        broker_client = GpuBrokerClient()

    if not broker_client.is_configured():
        raise RuntimeError("Colab Pro GPU (Oracle Broker) bağlantısı henüz yapılandırılmamış.")

    with tempfile.NamedTemporaryFile(prefix="colab_gpu_pkg_", suffix=".zip", delete=False) as tf:
        zip_path = Path(tf.name)

    try:
        if progress:
            progress(45, "Klon sesler hazır. Proje paketi Colab Pro GPU kuyruğuna yükleniyor...")

        import zipfile as _zipfile
        with _zipfile.ZipFile(zip_path, "w", compression=_zipfile.ZIP_DEFLATED) as zf:
            for item in working_dir.rglob("*"):
                if not item.is_file():
                    continue
                rel = item.relative_to(working_dir)
                if "node_modules" in rel.parts or "__pycache__" in rel.parts or ".git" in rel.parts:
                    continue
                zf.write(item, arcname=rel.as_posix())

        meta = {
            "job_type": "blender_remotion" if blender_spec.get("mode") == "hybrid" else "blender_3d",
            "channel_id": channel_id or "default",
            "title": title or working_dir.name,
            "description": description or "",
            "tags": list(tags or []),
            "language": language or "tr",
            "tts_mode": "pre_synthesized",
            "blender_engine": "auto",
            "source": "mac_dashboard",
        }
        submitted = broker_client.submit_zip_job(zip_path, meta)
        job_id = submitted["job_id"]
        if progress:
            worker_msg = "Colab GPU Worker aktif, iş alınıyor..." if submitted.get("worker_online") else "Oracle kuyruğuna eklendi (Colab Pro uyanması bekleniyor)..."
            progress(50, worker_msg)

        deadline = time.monotonic() + 3600.0
        while time.monotonic() < deadline:
            job = broker_client.get_job(job_id)
            st = str(job.get("status") or "")
            if st == "completed":
                if progress:
                    progress(95, "Colab GPU render tamamlandı, video Mac'e indiriliyor...")
                output_mp4.parent.mkdir(parents=True, exist_ok=True)
                broker_client.download_result(job_id, output_mp4)
                if not output_mp4.is_file() or output_mp4.stat().st_size < 2000:
                    raise RuntimeError("Colab GPU çıktı dosyası (final.mp4) boş veya eksik.")
                try:
                    broker_client.ack_synced(job_id)
                except Exception:
                    pass
                return
            if st in ("failed", "cancelled"):
                raise RuntimeError(job.get("last_error") or job.get("message") or f"Colab GPU render başarısız ({st}).")
            if progress:
                pct = max(50, min(94, 50 + int(int(job.get("progress") or 0) * 0.44)))
                progress(pct, job.get("message") or "Colab GPU üzerinde işleniyor...")
            time.sleep(3.5)

        raise RuntimeError(f"Colab GPU render zaman aşımına uğradı ({job_id}).")
    finally:
        zip_path.unlink(missing_ok=True)


def _render_single_project(
    project_dir: str,
    voice_map: dict[str, str],
    language: str,
    progress=None,
    channel_id: str | None = None,
    upload_metadata: dict[str, Any] | None = None,
    channel_info: dict[str, Any] | None = None,
    delete_source: bool = True,
    render_target: str = "local",
) -> dict[str, Any]:
    render_target = (render_target or "local").strip().lower()
    if render_target not in VALID_RENDER_TARGETS:
        raise ValueError("Geçersiz üretim ortamı seçildi (local, vps veya colab_gpu olmalıdır).")
    root, timeline, composition_id = _load_project(project_dir)
    blender_spec = detect_blender_spec(root)
    is_standalone_blender = blender_spec is not None and blender_spec["mode"] == "standalone"
    if blender_spec is not None and render_target == "vps":
        raise ValueError("Blender projeleri yalnızca Yerel (Mac) veya Colab Pro GPU ortamında üretilebilir; VPS sunucusunda Blender kurulu değil.")
    if blender_spec is not None and blender_spec.get("is_wan_i2v") and render_target != "colab_gpu":
        raise ValueError("Wan I2V anime projeleri yalnızca Colab Pro GPU (colab_gpu) ortamında üretilebilir.")
    if not isinstance(voice_map, dict):
        raise ValueError("Konuşmacı-klon eşlemesi geçersiz.")
    language = (language or "tr").strip().lower()
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Desteklenmeyen seslendirme dili: {language}")
    if not _is_valid_channel_id(channel_id):
        raise ValueError("Video üretmek için geçerli bir kanal seçilmelidir.")
    if not isinstance(channel_info, dict) or channel_info.get("channel_id") != channel_id:
        raise ValueError("Seçilen kanal bulunamadı veya geçersiz.")
    upload_metadata = upload_metadata or {}
    title = str(upload_metadata.get("title") or "").strip()
    if not title:
        raise ValueError("Yükleme başlığı boş olamaz.")
    description = str(upload_metadata.get("description") or "").strip()
    tags = upload_metadata.get("tags") or []
    if isinstance(tags, str):
        tags = [tag.strip() for tag in tags.split(",") if tag.strip()]
    if not isinstance(tags, list):
        raise ValueError("Yükleme etiketleri liste biçiminde olmalıdır.")
    tags = list(dict.fromkeys(str(tag).strip() for tag in tags if str(tag).strip()))[:30]
    speakers = {
        str(scene["speaker"])
        for scene in timeline.get("scenes", [])
        if str(scene.get("text") or "").strip() and scene.get("speaker")
    }
    voice_manager = None
    if speakers:
        try:
            from src.voice_clone_manager import VoiceCloneManager
        except ImportError:
            from voice_clone_manager import VoiceCloneManager
        voice_manager = VoiceCloneManager()
        clones = {str(c.get("id")): c for c in voice_manager.list_clones() if c.get("id")}
        missing = sorted(s for s in speakers if not voice_map.get(s))
        if missing:
            raise ValueError(f"Şu konuşmacılara klon sesi seçilmedi: {', '.join(missing)}")
        for speaker in speakers:
            clone_id = voice_map[speaker]
            if not isinstance(clone_id, str) or not clone_id:
                raise ValueError(f"'{speaker}' için geçersiz klon sesi seçildi.")
            clone = clones.get(clone_id)
            if not clone:
                raise ValueError(f"'{speaker}' için seçilen klon bulunamadı: {clone_id}")
            if not any(
                path and Path(str(path)).is_file()
                for path in (clone.get("voice_pt_path"), clone.get("voice_wav_path"))
            ):
                raise ValueError(f"'{clone.get('name') or clone_id}' klonunun kullanılabilir ses örneği yok.")
    elif not is_standalone_blender:
        raise ValueError("Proje sahnelerinde seslendirilecek metin bulunamadı.")

    remotion_cli: Path | None = None
    if render_target == "local" and not is_standalone_blender:
        remotion_cli = root / "node_modules" / ".bin" / "remotion"
        if not remotion_cli.is_file():
            remotion_cli = PROJECT_ROOT / "remotion" / "node_modules" / ".bin" / "remotion"
        if not remotion_cli.is_file():
            raise RuntimeError("Remotion CLI bulunamadı. Proje bağımlılıklarını yükleyin.")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", root.name).strip("_")[:60] or "stickman"
    output_dir = _unique_upload_dir(PROJECT_ROOT / "output" / channel_id / "yuklenecek", safe_name, stamp)

    media_warning = ""
    try:
        with tempfile.TemporaryDirectory(prefix="stickman_folder_") as temp_dir:
            working_dir = Path(temp_dir) / root.name
            _copy_render_inputs(root, working_dir, is_standalone_blender=is_standalone_blender)
            has_media_queries = any(
                isinstance(sc, dict) and sc.get("mediaQuery")
                for sc in timeline.get("scenes", [])
            )
            if has_media_queries or (working_dir / "scripts" / "fetch_media.py").is_file():
                fetch_info = _run_media_fetch(working_dir, progress=progress)
                media_warning = fetch_info["warning"]
                description = description + _credits_description_block(fetch_info["credits"], language)
                if (working_dir / "credits.txt").is_file():
                    output_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(working_dir / "credits.txt", output_dir / "credits.txt")
            if blender_spec is not None:
                try:
                    try:
                        from src.stickman_engine.pbr_asset_fetcher import prepare_project_pbr_assets
                    except ImportError:
                        from stickman_engine.pbr_asset_fetcher import prepare_project_pbr_assets
                    pbr_res = prepare_project_pbr_assets(working_dir, progress=progress)
                    for pbr_warn in pbr_res.get("warnings") or []:
                        print(f"[RemotionFolderStudio] {pbr_warn}")
                except Exception as pbr_exc:
                    print(f"[RemotionFolderStudio] PBR doku hazırlama uyarısı: {pbr_exc}")
            temp_public = working_dir / "public"
            timeline, missing_sfx = _prepare_render_timeline(root, timeline)
            scenes = timeline.get("scenes", [])
            scene_total = len(scenes)
            scene_audio_paths: list[Path] = []
            for index, scene in enumerate(scenes, start=1):
                if not str(scene.get("text") or "").strip() or not voice_manager:
                    continue
                speaker = str(scene["speaker"])
                clone_id = voice_map[speaker]
                audio_rel = PurePosixPath("audio") / f"folder_studio_scene_{index}.wav"
                audio_path = temp_public / Path(*audio_rel.parts)
                audio_path.parent.mkdir(parents=True, exist_ok=True)
                if progress:
                    progress(
                        min(35 if blender_spec else 80, 8 + int((index - 1) * (25 if blender_spec else 70) / max(1, scene_total))),
                        f"Sahne {index}/{scene_total}: {speaker} klon sesi üretiliyor...",
                    )
                synth_kwargs = {
                    "text": str(scene["text"]),
                    "output_path": str(audio_path),
                    "lang": language or "tr",
                    "clone_id": clone_id,
                }
                scene_emo = scene.get("emotion") or scene.get("voiceEmotion")
                scene_inst = scene.get("instruct")
                if scene_emo:
                    synth_kwargs["emotion"] = scene_emo
                if scene_inst:
                    synth_kwargs["instruct"] = scene_inst
                ok = voice_manager.synthesize_speech(**synth_kwargs)
                if not ok or not audio_path.is_file() or audio_path.stat().st_size < 1000:
                    raise RuntimeError(f"{index}. sahnenin klon seslendirmesi üretilemedi ({clone_id}).")
                scene["audioFile"] = audio_rel.as_posix()
                scene["durationInSeconds"] = round(_probe_duration(audio_path) + 0.25, 2)
                scene["durationSec"] = scene["durationInSeconds"]
                scene_audio_paths.append(audio_path)

            (working_dir / "src").mkdir(parents=True, exist_ok=True)
            (working_dir / "src" / "timeline.json").write_text(
                json.dumps(timeline, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            if timeline.get("adaptiveBgm") and scenes:
                try:
                    try:
                        from src.connectome.adaptive_film_scorer import render_adaptive_film_bgm
                    except ImportError:
                        from connectome.adaptive_film_scorer import render_adaptive_film_bgm
                    if progress:
                        progress(38 if blender_spec else 81, "Sinek Beyni harmonik film müziği sahnelere uyarlanıyor...")
                    bgm_rel = str(timeline.get("bgmFile") or "audio/bgm_connectome.wav")
                    render_adaptive_film_bgm(
                        scenes=scenes,
                        output_wav_path=temp_public / Path(*PurePosixPath(bgm_rel).parts),
                        seed=int(timeline.get("bgmSeed") or 42),
                        duck_during_speech=True,
                    )
                except Exception as bgm_exc:
                    print(f"[RemotionFolderStudio] Adaptive BGM uyarısı: {bgm_exc}")
            video_path = output_dir / "final.mp4"
            if render_target == "colab_gpu" and blender_spec is not None:
                output_dir.mkdir(parents=True, exist_ok=True)
                _render_blender_on_colab_gpu(
                    working_dir=working_dir,
                    blender_spec=blender_spec,
                    output_mp4=video_path,
                    timeline=timeline,
                    channel_id=channel_id,
                    title=title,
                    description=description,
                    tags=tags,
                    language=language,
                    progress=progress,
                )
            elif is_standalone_blender and blender_spec is not None:
                output_dir.mkdir(parents=True, exist_ok=True)
                render_standalone_blender(
                    working_dir,
                    blender_spec,
                    output_mp4=video_path,
                    timeline=timeline,
                    scene_audio_paths=scene_audio_paths,
                    progress=progress,
                )
                if not video_path.is_file() or video_path.stat().st_size < 2_000:
                    raise RuntimeError("Blender çıktı dosyası (final.mp4) oluşturulamadı veya boş.")
            elif render_target == "vps":
                _render_remotion_on_vps(working_dir, composition_id, video_path, progress=progress)
                if not video_path.is_file() or video_path.stat().st_size < 100_000:
                    raise RuntimeError("Remotion çıktı dosyası (final.mp4) oluşturulamadı veya boş.")
            else:
                if blender_spec is not None and blender_spec["mode"] == "hybrid":
                    run_blender_scripts(
                        working_dir,
                        blender_spec,
                        timeline_path=working_dir / "src" / "timeline.json",
                        progress=progress,
                    )
                if progress:
                    progress(82, "Klon sesler hazır. Remotion videosu derleniyor...")
                effective_cli = working_dir / "node_modules" / ".bin" / "remotion"
                if not effective_cli.is_file():
                    effective_cli = remotion_cli
                render_cmd = [
                    "node",
                    str(effective_cli.resolve()),
                    "render",
                    "src/index.ts",
                    composition_id,
                    str(video_path),
                    "--codec",
                    "h264",
                    "--crf",
                    "18",
                ]
                if _project_uses_webgl(working_dir / "package.json"):
                    render_cmd.extend(["--gl", "angle" if sys.platform in ("darwin", "win32") else "swangle"])
                result = subprocess.run(
                    render_cmd,
                    cwd=working_dir,
                    capture_output=True,
                    text=True,
                    timeout=1800,
                    check=False,
                )
                if result.returncode != 0:
                    detail = (result.stderr or result.stdout or "Remotion render başarısız oldu.")[-4000:]
                    raise RuntimeError(detail)
                if not video_path.is_file() or video_path.stat().st_size < 100_000:
                    raise RuntimeError("Remotion çıktı dosyası (final.mp4) oluşturulamadı veya boş.")

        try:
            thumb_path = output_dir / "thumbnail.jpg"
            for seek_ts in ("1.5", "0"):
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-ss", seek_ts, "-i", str(video_path),
                        "-vframes", "1", "-q:v", "2", str(thumb_path),
                    ],
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                if thumb_path.is_file() and thumb_path.stat().st_size > 200:
                    break
        except Exception:
            pass

        render_engine_label = (
            blender_spec.get("render_engine", "3d")
            if blender_spec is not None
            else ("3d" if (root / "package.json").is_file() and _project_uses_webgl(root / "package.json") else "2d")
        )
        manifest_path = output_dir / "render_manifest.json"
        _write_upload_sidecars(
            output_dir=output_dir,
            channel_id=channel_id,
            channel_info=channel_info,
            title=title,
            description=description,
            tags=tags,
            language=language,
            composition_id=composition_id,
            fps=timeline.get("fps", 30),
            video_path=video_path,
            missing_sfx=missing_sfx,
        )
        manifest_path.write_text(
            json.dumps(
                {
                    "project_dir": str(root),
                    "composition_id": composition_id,
                    "render_engine": render_engine_label,
                    "language": language or "tr",
                    "voice_map": voice_map,
                    "video_path": str(video_path),
                    "channel_id": channel_id,
                    "render_target": render_target,
                    "missing_optional_sfx": missing_sfx,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        source_deleted = False
        source_delete_error = None
        if delete_source:
            source_deleted, source_delete_error = _delete_source_project_dir(root, output_dir)

        if progress:
            progress(
                100,
                "Video başarıyla oluşturuldu ve kaynak üretim klasörü silindi."
                if source_deleted
                else "Video başarıyla oluşturuldu.",
            )
        return {
            "mode": "single",
            "render_target": render_target,
            "video_path": str(video_path),
            "output_dir": str(output_dir),
            "size_mb": round(video_path.stat().st_size / (1024 * 1024), 2),
            "missing_optional_sfx": missing_sfx,
            "media_warning": media_warning,
            "source_deleted": source_deleted,
            "deleted_project_dir": str(root) if source_deleted else None,
            "source_delete_error": source_delete_error,
        }
    except Exception:
        final_file = output_dir / "final.mp4"
        if not final_file.is_file() or final_file.stat().st_size < 10_000:
            shutil.rmtree(output_dir, ignore_errors=True)
        raise


def render_season(
    season_dir: str,
    voice_map: dict[str, str],
    language: str,
    progress=None,
    channel_id: str | None = None,
    channel_info: dict[str, Any] | None = None,
    delete_source: bool = True,
    render_target: str = "local",
) -> dict[str, Any]:
    render_target = (render_target or "local").strip().lower()
    if render_target not in VALID_RENDER_TARGETS:
        raise ValueError("Geçersiz üretim ortamı seçildi (local, vps veya colab_gpu olmalıdır).")
    season_root = _resolve_base_dir(season_dir)
    if not isinstance(voice_map, dict):
        raise ValueError("Konuşmacı-klon eşlemesi geçersiz.")
    language = (language or "tr").strip().lower()
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Desteklenmeyen seslendirme dili: {language}")
    if not _is_valid_channel_id(channel_id):
        raise ValueError("Video üretmek için geçerli bir kanal seçilmelidir.")
    if not isinstance(channel_info, dict) or channel_info.get("channel_id") != channel_id:
        raise ValueError("Seçilen kanal bulunamadı veya geçersiz.")

    episodes, _ = _discover_season_episodes(season_root)
    if not episodes:
        raise ValueError("Sezon klasöründe geçerli Stickman bölüm alt klasörü bulunamadı.")

    try:
        from src.voice_clone_manager import VoiceCloneManager
    except ImportError:
        from voice_clone_manager import VoiceCloneManager
    voice_manager = VoiceCloneManager()
    clones = {str(c.get("id")): c for c in voice_manager.list_clones() if c.get("id")}

    all_speakers: set[str] = set()
    ep_meta_map: dict[Path, dict[str, Any]] = {}
    for ep_path in episodes:
        _, timeline, _ = _load_project(str(ep_path))
        all_speakers.update(str(scene["speaker"]) for scene in timeline["scenes"])
        ep_meta_map[ep_path] = _read_project_metadata(ep_path)

    missing = sorted(s for s in all_speakers if not voice_map.get(s))
    if missing:
        raise ValueError(f"Şu konuşmacılara klon sesi seçilmedi: {', '.join(missing)}")
    for speaker in sorted(all_speakers):
        clone_id = voice_map[speaker]
        if not isinstance(clone_id, str) or not clone_id:
            raise ValueError(f"'{speaker}' için geçersiz klon sesi seçildi.")
        clone = clones.get(clone_id)
        if not clone:
            raise ValueError(f"'{speaker}' için seçilen klon bulunamadı: {clone_id}")
        if not any(
            path and Path(str(path)).is_file()
            for path in (clone.get("voice_pt_path"), clone.get("voice_wav_path"))
        ):
            raise ValueError(f"'{clone.get('name') or clone_id}' klonunun kullanılabilir ses örneği yok.")

    total = len(episodes)
    episode_results: list[dict[str, Any]] = []
    all_missing_sfx: list[dict[str, str]] = []
    completed_count = 0
    failed_count = 0
    total_size_mb = 0.0
    last_video_path = ""
    first_error = ""

    for idx, ep_path in enumerate(episodes, start=1):
        ep_meta = ep_meta_map[ep_path]
        ep_title = ep_meta.get("title") or ep_path.name
        ep_lang = ep_meta.get("language") if ep_meta.get("language") in SUPPORTED_LANGUAGES else language

        def _ep_progress(pct: int, msg: str, _idx: int = idx, _name: str = ep_path.name) -> None:
            if progress:
                base_pct = ((_idx - 1) * 98.0) / total
                span = 98.0 / total
                overall = min(98, int(round(base_pct + (max(0, min(100, pct)) / 100.0) * span)))
                progress(overall, f"Bölüm {_idx}/{total} ({_name}): {msg}")

        try:
            res = _render_single_project(
                project_dir=str(ep_path),
                voice_map=voice_map,
                language=ep_lang,
                progress=_ep_progress,
                channel_id=channel_id,
                upload_metadata=ep_meta,
                channel_info=channel_info,
                delete_source=delete_source,
                render_target=render_target,
            )
            completed_count += 1
            total_size_mb += float(res.get("size_mb") or 0.0)
            last_video_path = res.get("video_path") or last_video_path
            for w in res.get("missing_optional_sfx", []):
                all_missing_sfx.append({**w, "episode_name": ep_path.name})
            episode_results.append({
                "index": idx,
                "episode_name": ep_path.name,
                "title": ep_title,
                "status": "success",
                "video_path": res.get("video_path"),
                "output_dir": res.get("output_dir"),
                "size_mb": res.get("size_mb", 0.0),
                "source_deleted": bool(res.get("source_deleted")),
                "source_delete_error": res.get("source_delete_error"),
                "error": None,
            })
        except Exception as exc:
            failed_count += 1
            if not first_error:
                first_error = f"{ep_path.name}: {exc}"
            episode_results.append({
                "index": idx,
                "episode_name": ep_path.name,
                "title": ep_title,
                "status": "failed",
                "video_path": None,
                "output_dir": None,
                "size_mb": 0.0,
                "source_deleted": False,
                "source_delete_error": None,
                "error": str(exc),
            })

    if completed_count == 0:
        raise RuntimeError(first_error or "Sezon üretimi sırasında hiçbir bölüm oluşturulamadı.")

    channel_out_root = PROJECT_ROOT / "output" / channel_id
    yuklenecek_dir = channel_out_root / "yuklenecek"
    season_dir_deleted = False
    season_delete_error = None
    if delete_source and failed_count == 0:
        season_dir_deleted, season_delete_error = _delete_empty_season_dir(season_root, channel_out_root)

    if progress:
        if season_dir_deleted:
            summary_msg = f"Sezon tamamlandı ({completed_count}/{total} bölüm) ve kaynak sezon klasörü temizlendi."
        elif failed_count:
            summary_msg = f"Sezon kısmen tamamlandı ({completed_count}/{total} bölüm başarılı, {failed_count} hatalı)."
        else:
            summary_msg = f"Sezon tamamlandı ({completed_count}/{total} bölüm üretildi)."
        progress(100, summary_msg)

    return {
        "mode": "season",
        "render_target": render_target,
        "season_name": season_root.name,
        "episodes_total": total,
        "episodes_completed": completed_count,
        "episodes_failed": failed_count,
        "episodes": episode_results,
        "video_path": last_video_path,
        "output_dir": str(yuklenecek_dir),
        "size_mb": round(total_size_mb, 2),
        "missing_optional_sfx": all_missing_sfx,
        "source_deleted": any(ep["source_deleted"] for ep in episode_results) or season_dir_deleted,
        "season_dir_deleted": season_dir_deleted,
        "deleted_project_dir": str(season_root) if season_dir_deleted else None,
        "source_delete_error": season_delete_error,
    }


def render_project(
    project_dir: str,
    voice_map: dict[str, str],
    language: str,
    progress=None,
    channel_id: str | None = None,
    upload_metadata: dict[str, Any] | None = None,
    channel_info: dict[str, Any] | None = None,
    delete_source: bool = True,
    render_target: str = "local",
) -> dict[str, Any]:
    render_target = (render_target or "local").strip().lower()
    if render_target not in VALID_RENDER_TARGETS:
        raise ValueError("Geçersiz üretim ortamı seçildi (local, vps veya colab_gpu olmalıdır).")
    try:
        base = _resolve_base_dir(project_dir)
    except ValueError:
        return _render_single_project(
            project_dir=project_dir,
            voice_map=voice_map,
            language=language,
            progress=progress,
            channel_id=channel_id,
            upload_metadata=upload_metadata,
            channel_info=channel_info,
            delete_source=delete_source,
            render_target=render_target,
        )

    if not (base / "package.json").is_file() and detect_blender_spec(base) is None:
        episodes, _ = _discover_season_episodes(base)
        if episodes:
            return render_season(
                season_dir=str(base),
                voice_map=voice_map,
                language=language,
                progress=progress,
                channel_id=channel_id,
                channel_info=channel_info,
                delete_source=delete_source,
                render_target=render_target,
            )

    return _render_single_project(
        project_dir=project_dir,
        voice_map=voice_map,
        language=language,
        progress=progress,
        channel_id=channel_id,
        upload_metadata=upload_metadata,
        channel_info=channel_info,
        delete_source=delete_source,
        render_target=render_target,
    )


def _unwrap_extracted_project_root(dest_dir: Path) -> Path:
    if (
        (dest_dir / "package.json").is_file()
        or (dest_dir / "season_manifest.json").is_file()
        or detect_blender_spec(dest_dir) is not None
    ):
        return dest_dir
    subdirs = [
        p for p in dest_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name != "__MACOSX"
    ]
    if len(subdirs) == 1:
        inner = subdirs[0]
        if (
            (inner / "package.json").is_file()
            or (inner / "season_manifest.json").is_file()
            or detect_blender_spec(inner) is not None
            or _discover_season_episodes(inner)[0]
        ):
            return inner
    if _discover_season_episodes(dest_dir)[0]:
        return dest_dir
    return dest_dir


def extract_zip_to_workspace(
    zip_source: bytes | str | Path,
    target_base_dir: Path | None = None,
    label: str = "gemini_project",
) -> Path:
    """Extracts a Gemini Remotion single-episode or season ZIP safely into scratch workspace."""
    workspace_root = Path(target_base_dir) if target_base_dir else GEMINI_WORKSPACE_ROOT
    workspace_root.mkdir(parents=True, exist_ok=True)
    safe_label = slugify_series(label)[:48] or "gemini-project"
    dest_dir = (workspace_root / f"{time.strftime('%Y%m%d_%H%M%S')}_{safe_label}_{uuid.uuid4().hex[:6]}").resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    import io

    try:
        zf_input: Any = io.BytesIO(zip_source) if isinstance(zip_source, (bytes, bytearray)) else Path(zip_source)
        with zipfile.ZipFile(zf_input, "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_FILES:
                raise ValueError(f"ZIP içinde çok fazla dosya var (maksimum {MAX_ZIP_FILES}).")

            total_uncompressed = 0
            extracted_any = False
            for info in infos:
                rel_posix = PurePosixPath(info.filename.replace("\\", "/"))
                if not info.filename or "__MACOSX" in rel_posix.parts or rel_posix.name == ".DS_Store":
                    continue
                if rel_posix.is_absolute() or ".." in rel_posix.parts:
                    raise ValueError(f"Güvensiz ZIP yolu reddedildi: {info.filename}")
                if info.file_size < 0:
                    continue
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ValueError("ZIP açılmış boyutu 150 MB güvenlik sınırını aşıyor.")

                clean_parts = [part for part in rel_posix.parts if part not in ("", ".")]
                if not clean_parts:
                    continue
                target_path = (dest_dir / Path(*clean_parts)).resolve()
                if not target_path.is_relative_to(dest_dir):
                    raise ValueError(f"Güvensiz ZIP hedef yolu reddedildi: {info.filename}")

                if info.is_dir():
                    target_path.mkdir(parents=True, exist_ok=True)
                    continue

                target_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src_fp, open(target_path, "wb") as dst_fp:
                    shutil.copyfileobj(src_fp, dst_fp)
                extracted_any = True

            if not extracted_any:
                raise ValueError("ZIP arşivi boş veya geçerli proje dosyası içermiyor.")
    except zipfile.BadZipFile as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise ValueError("Geçersiz veya bozuk .zip dosyası.") from exc
    except Exception:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise

    return _unwrap_extracted_project_root(dest_dir)


def _zip_contains_remotion_project(zip_path: Path) -> bool:
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = [n.replace("\\", "/") for n in zf.namelist()]
            has_pkg = any(n.endswith("package.json") for n in names)
            has_tl = any(n.endswith("src/timeline.json") or n.endswith("season_manifest.json") for n in names)
            if has_pkg and has_tl:
                return True
            has_blender = any(
                n.endswith("blender_manifest.json")
                or "/blender/" in f"/{n}" and n.endswith(".py")
                or n.endswith("scripts/render_blender.py")
                or n.endswith("scripts/blender_render.py")
                or n.endswith("/render_blender.py")
                or n == "render_blender.py"
                or n.lower().endswith(".blend")
                for n in names
            )
            return has_blender
    except Exception:
        return False


def find_latest_downloads_zip(
    downloads_dir: Path | None = None,
    max_age_minutes: int = 180,
) -> Path | None:
    """Finds the newest Remotion/Gemini .zip inside ~/Downloads."""
    dl_root = Path(downloads_dir) if downloads_dir else (Path.home() / "Downloads")
    if not dl_root.is_dir():
        return None
    cutoff = time.time() - (max_age_minutes * 60)
    candidates = sorted(
        (
            p for p in dl_root.glob("*.zip")
            if p.is_file() and p.stat().st_mtime >= cutoff
        ),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for cand in candidates:
        if _zip_contains_remotion_project(cand):
            return cand
    return None


def materialize_project_bundle(
    files_map: dict[str, str],
    label: str = "gemini_bundle",
    target_base_dir: Path | None = None,
) -> Path:
    """Writes an inline Gemini JSON file map ({path: content}) safely to disk."""
    if not isinstance(files_map, dict) or not files_map:
        raise ValueError("Paket dosya haritası boş olamaz.")
    workspace_root = Path(target_base_dir) if target_base_dir else GEMINI_WORKSPACE_ROOT
    workspace_root.mkdir(parents=True, exist_ok=True)
    safe_label = slugify_series(label)[:48] or "gemini-bundle"
    dest_dir = (workspace_root / f"{time.strftime('%Y%m%d_%H%M%S')}_{safe_label}_{uuid.uuid4().hex[:6]}").resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        for raw_rel, content in files_map.items():
            rel_posix = PurePosixPath(str(raw_rel).replace("\\", "/").lstrip("/"))
            if not rel_posix.parts or ".." in rel_posix.parts:
                raise ValueError(f"Güvensiz dosya yolu: {raw_rel}")
            target = (dest_dir / Path(*rel_posix.parts)).resolve()
            if not target.is_relative_to(dest_dir):
                raise ValueError(f"Güvensiz hedef yol: {raw_rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(content), encoding="utf-8")
        (dest_dir / "public" / "sfx").mkdir(parents=True, exist_ok=True)
        (dest_dir / "public" / "audio").mkdir(parents=True, exist_ok=True)
    except Exception:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise
    return dest_dir

