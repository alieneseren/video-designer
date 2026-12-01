"""Render a Remotion stickman project folder with locally cloned voices."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_ROOT = PROJECT_ROOT / "output" / "stickman_folder_studio"
MAX_TIMELINE_BYTES = 2 * 1024 * 1024
MAX_SCENES = 100
SUPPORTED_LANGUAGES = {
    "ar", "da", "de", "el", "en", "es", "fi", "fr", "he", "hi", "it",
    "ja", "ko", "nl", "no", "pl", "pt", "ru", "sv", "tr", "zh",
}


def _reject_symlinks(folder: Path) -> None:
    if folder.is_symlink() or any(path.is_symlink() for path in folder.rglob("*")):
        raise ValueError(f"Proje kaynaklarında sembolik bağlantı kullanılamaz: {folder.name}")


def _resolve_project_dir(path: str) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"Klasör bulunamadı: {path}") from exc

    if not resolved.is_dir() or not resolved.is_relative_to(PROJECT_ROOT):
        raise ValueError("Proje klasörü yalnızca bu uygulamanın proje dizini içinde olabilir.")
    package_json = resolved / "package.json"
    if package_json.is_symlink() or not package_json.is_file():
        raise ValueError("Seçilen klasörde package.json bulunamadı.")
    source_dir = resolved / "src"
    if not source_dir.is_dir() or not source_dir.resolve().is_relative_to(resolved):
        raise ValueError("Proje içinde geçerli bir src/ dizini bulunmalıdır.")
    _reject_symlinks(source_dir)
    return resolved


def _load_project(project_dir: str) -> tuple[Path, dict[str, Any], str]:
    root = _resolve_project_dir(project_dir)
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

        sfx_file = scene.get("sfxFile")
        if sfx_file:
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
    (output_dir / "youtube_metadata.txt").write_text(
        "BAŞLIK:\n"
        f"{title}\n\nAÇIKLAMA:\n{description}\n\nETİKETLER:\n"
        f"{', '.join(tags)}\n",
        encoding="utf-8",
    )
    return metadata_document


def inspect_project(project_dir: str, clones: list[dict[str, Any]], active_clone_id: str = "") -> dict[str, Any]:
    root, timeline, composition_id = _load_project(project_dir)
    _, asset_warnings = _prepare_render_timeline(root, timeline)
    scenes = timeline["scenes"]
    clone_by_id = {
        str(c.get("id")): c
        for c in clones
        if c.get("id") and c.get("voice_prompt_available")
    }
    clone_by_name = {
        str(c.get("name") or "").casefold(): str(c.get("id"))
        for c in clones if c.get("id") and c.get("name") and c.get("voice_prompt_available")
    }

    def choose_clone(speaker: str, male_index: int, female_index: int) -> tuple[str, int, int]:
        normalized = re.sub(r"[^a-z0-9ğüşöçıİ]+", "_", speaker.casefold()).strip("_")
        for clone_name, clone_id in clone_by_name.items():
            if normalized and (normalized in clone_name.casefold() or clone_name.casefold() in normalized):
                return clone_id, male_index, female_index

        female_ids = ["vc_story_cast_female_young", "vc_story_cast_female_warm"]
        if any(word in normalized for word in ("female", "woman", "girl", "kadin", "kadın", "anne", "abla", "teyze")):
            candidate = next((cid for cid in female_ids[female_index:] if cid in clone_by_id), "")
            if candidate:
                return candidate, male_index, female_index + 1
        if any(word in normalized for word in ("elder", "yasli", "yaşlı", "bilge", "gizemli", "dede", "nine")):
            if "vc_story_cast_elder_bass" in clone_by_id:
                return "vc_story_cast_elder_bass", male_index, female_index
        if normalized in ("narrator", "anlatici", "anlatıcı", "host", "sunucu"):
            for candidate in (active_clone_id, "vc_story_cast_male_deep", "vc_1792868444"):
                if candidate in clone_by_id:
                    return candidate, male_index, female_index

        if normalized in ("male_1", "male1", "erkek_1", "erkek1"):
            candidate = "vc_story_cast_male_warm"
            if candidate in clone_by_id:
                return candidate, max(male_index, 1), female_index
        if normalized in ("male_2", "male2", "erkek_2", "erkek2"):
            candidate = "vc_story_cast_male_deep"
            if candidate in clone_by_id:
                return candidate, max(male_index, 2), female_index

        male_ids = ["vc_story_cast_male_warm", "vc_story_cast_male_deep"]
        candidate = next((cid for cid in male_ids[male_index:] if cid in clone_by_id), "")
        if candidate:
            return candidate, male_index + 1, female_index
        fallback = active_clone_id if active_clone_id in clone_by_id else next(iter(clone_by_id), "")
        return fallback, male_index, female_index

    suggestions: dict[str, str] = {}
    male_index = female_index = 0
    for speaker in dict.fromkeys(str(scene.get("speaker") or "narrator") for scene in scenes):
        suggestions[speaker], male_index, female_index = choose_clone(speaker, male_index, female_index)

    return {
        "project_dir": str(root),
        "project_name": root.name,
        "composition_id": composition_id,
        "fps": timeline.get("fps", 30),
        "scene_count": len(scenes),
        "metadata": _read_project_metadata(root),
        "asset_warnings": asset_warnings,
        "speakers": [
            {
                "name": speaker,
                "suggested_clone_id": suggestions.get(speaker, ""),
                "scene_count": sum(1 for scene in scenes if scene["speaker"] == speaker),
            }
            for speaker in suggestions
        ],
        "scenes": [
            {
                "id": scene.get("id", f"scene_{index + 1}"),
                "title": scene.get("title") or f"Sahne {index + 1}",
                "speaker": scene["speaker"],
                "text": scene["text"],
            }
            for index, scene in enumerate(scenes)
        ],
        "clones": [
            {
                "id": str(clone.get("id")),
                "name": str(clone.get("name") or clone.get("id")),
                "description": str(clone.get("description") or ""),
                "available": bool(clone.get("voice_prompt_available")),
            }
            for clone in clones
            if clone.get("id")
        ],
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


def _copy_render_inputs(source: Path, destination: Path) -> None:
    shutil.copytree(source / "src", destination / "src")
    shutil.copytree(source / "public", destination / "public")
    shutil.copy2(source / "package.json", destination / "package.json")
    tsconfig = source / "tsconfig.json"
    if tsconfig.is_file():
        shutil.copy2(tsconfig, destination / "tsconfig.json")

    source_modules = source / "node_modules"
    fallback_modules = PROJECT_ROOT / "remotion" / "node_modules"
    modules = source_modules if source_modules.is_dir() else fallback_modules
    if not modules.is_dir():
        raise RuntimeError("Remotion bağımlılıkları bulunamadı (node_modules).")
    isolated_modules = destination / "node_modules"
    isolated_modules.mkdir()
    for package in modules.resolve().iterdir():
        if package.name in (".cache", ".remotion"):
            continue
        (isolated_modules / package.name).symlink_to(package.resolve(), target_is_directory=package.is_dir())


def render_project(
    project_dir: str,
    voice_map: dict[str, str],
    language: str,
    progress=None,
    channel_id: str | None = None,
    upload_metadata: dict[str, Any] | None = None,
    channel_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root, timeline, composition_id = _load_project(project_dir)
    if not isinstance(voice_map, dict):
        raise ValueError("Konuşmacı-klon eşlemesi geçersiz.")
    language = (language or "tr").strip().lower()
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Desteklenmeyen seslendirme dili: {language}")
    if not channel_id or not re.fullmatch(r"[A-Za-z0-9_-]+", channel_id):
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
    try:
        from src.voice_clone_manager import VoiceCloneManager
    except ImportError:
        from voice_clone_manager import VoiceCloneManager
    voice_manager = VoiceCloneManager()
    clones = {str(c.get("id")): c for c in voice_manager.list_clones() if c.get("id")}
    speakers = {str(scene["speaker"]) for scene in timeline["scenes"]}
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

    remotion_cli = root / "node_modules" / ".bin" / "remotion"
    if not remotion_cli.is_file():
        remotion_cli = PROJECT_ROOT / "remotion" / "node_modules" / ".bin" / "remotion"
    if not remotion_cli.is_file():
        raise RuntimeError("Remotion CLI bulunamadı. Proje bağımlılıklarını yükleyin.")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", root.name).strip("_")[:60] or "stickman"
    output_dir = PROJECT_ROOT / "output" / channel_id / "yuklenecek" / f"{safe_name}_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    try:
        with tempfile.TemporaryDirectory(prefix="stickman_folder_") as temp_dir:
            working_dir = Path(temp_dir) / root.name
            _copy_render_inputs(root, working_dir)
            temp_public = working_dir / "public"
            timeline, missing_sfx = _prepare_render_timeline(root, timeline)
            scenes = timeline["scenes"]
            scene_total = len(scenes)
            for index, scene in enumerate(scenes, start=1):
                speaker = str(scene["speaker"])
                clone_id = voice_map[speaker]
                audio_rel = PurePosixPath("audio") / f"folder_studio_scene_{index}.wav"
                audio_path = temp_public / Path(*audio_rel.parts)
                if progress:
                    progress(
                        min(80, 8 + int((index - 1) * 70 / scene_total)),
                        f"Sahne {index}/{scene_total}: {speaker} klon sesi üretiliyor...",
                    )
                ok = voice_manager.synthesize_speech(
                    text=str(scene["text"]),
                    output_path=str(audio_path),
                    lang=language or "tr",
                    clone_id=clone_id,
                )
                if not ok or not audio_path.is_file() or audio_path.stat().st_size < 1000:
                    raise RuntimeError(f"{index}. sahnenin klon seslendirmesi üretilemedi ({clone_id}).")
                scene["audioFile"] = audio_rel.as_posix()
                scene["durationInSeconds"] = round(_probe_duration(audio_path) + 0.25, 2)

            (working_dir / "src" / "timeline.json").write_text(
                json.dumps(timeline, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            video_path = output_dir / f"{safe_name}.mp4"
            if progress:
                progress(82, "Klon sesler hazır. Remotion videosu derleniyor...")
            result = subprocess.run(
                [
                    "node",
                    str(remotion_cli.resolve()),
                    "render",
                    "src/index.ts",
                    composition_id,
                    str(video_path),
                    "--codec",
                    "h264",
                    "--crf",
                    "18",
                ],
                cwd=working_dir,
                capture_output=True,
                text=True,
                timeout=1800,
                check=False,
            )
            if result.returncode != 0 or not video_path.is_file() or video_path.stat().st_size < 100_000:
                detail = (result.stderr or result.stdout or "Remotion render başarısız oldu.")[-4000:]
                raise RuntimeError(detail)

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
                    "language": language or "tr",
                    "voice_map": voice_map,
                    "video_path": str(video_path),
                    "channel_id": channel_id,
                    "missing_optional_sfx": missing_sfx,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        if progress:
            progress(100, "Video başarıyla oluşturuldu.")
        return {
            "video_path": str(video_path),
            "output_dir": str(output_dir),
            "size_mb": round(video_path.stat().st_size / (1024 * 1024), 2),
            "missing_optional_sfx": missing_sfx,
        }
    except Exception:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise
