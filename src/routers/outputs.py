"""
Outputs router: List output videos, archiving/unarchiving, status updates, and video editing.
"""
import os
import re
import json
import shutil
import subprocess
from pathlib import Path
from datetime import datetime
from urllib.parse import unquote
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from channel_manager import ChannelManager, get_localized_metadata, is_bogus_fallback
from settings_manager import SettingsManager
from models.video import EditVideoPayload
from retention_manager import tag_archived_folder, clean_expired_yuklenen_folders, get_folder_retention_info

router = APIRouter(tags=["Outputs"])
settings_mgr = SettingsManager()


def _natural_subfolder_key(path_obj: Path) -> tuple:
    name = path_obj.name
    m = re.match(r"^(?:bolum|part|shorts)_(\d+)", name, flags=re.IGNORECASE)
    if m:
        return (0, int(m.group(1)), name)
    return (1, 0, name)


def _read_series_meta(folder: Path) -> dict:
    meta_path = folder / "series_meta.json"
    if not meta_path.exists():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _parse_metadata(folder: Path) -> dict:
    """meta.json, metadata.json, video_info.json veya metadata.txt dosyasını parse eder."""
    result = {
        "title": "",
        "description": "",
        "tags": [],
        "narration": "",
        "plan_id": "",
        "language": "en",
        "created_at": "",
        "series_folder": "",
        "series_title": "",
        "episode_number": None,
        "total_episodes": None,
        "thumbnail_path": "",
    }
    json_path = folder / "metadata.json"
    meta_json_path = folder / "meta.json"
    info_json_path = folder / "video_info.json"
    txt_path = folder / "metadata.txt"

    for candidate in (json_path, meta_json_path, info_json_path):
        if not candidate.exists():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            if not result["title"] and data.get("title"):
                result["title"] = data.get("title", "")
            if not result["description"] and data.get("description"):
                result["description"] = data.get("description", "")
            if not result["tags"] and data.get("tags"):
                result["tags"] = data.get("tags", [])
            if not result["narration"] and (data.get("narration") or data.get("script_text")):
                result["narration"] = data.get("narration") or data.get("script_text") or ""
            if not result["plan_id"] and (data.get("plan_id") or data.get("row_id")):
                result["plan_id"] = str(data.get("plan_id") or data.get("row_id") or "")
            if data.get("language") and result["language"] == "en":
                result["language"] = data.get("language", "en")
            if not result["created_at"] and data.get("created_at"):
                result["created_at"] = data.get("created_at", "")
            if not result["series_folder"] and data.get("series_folder"):
                result["series_folder"] = data.get("series_folder", "")
            if not result["series_title"] and data.get("series_title"):
                result["series_title"] = data.get("series_title", "")
            if result["episode_number"] is None and data.get("episode_number") is not None:
                result["episode_number"] = data.get("episode_number")
            if result["total_episodes"] is None and data.get("total_episodes") is not None:
                result["total_episodes"] = data.get("total_episodes")
            if not result["thumbnail_path"] and data.get("thumbnail_path"):
                result["thumbnail_path"] = data.get("thumbnail_path", "")
        except Exception as e:
            print(f"[META] JSON Parse hatası ({candidate}): {e}")

    if (not result["title"] or not result["description"]) and txt_path.exists():
        try:
            content = txt_path.read_text(encoding="utf-8")
            lines = content.splitlines()
            sections = {}
            current_section = None
            section_lines = []
            
            for line in lines:
                line_str = line.strip()
                if not line_str:
                    if current_section:
                        section_lines.append(line)
                    continue
                if line_str.startswith("#") and not current_section:
                    continue
                if line_str.startswith("═"):
                    continue
                
                upper_line = line_str.upper()
                if "BAŞLIK" in upper_line or "TITLE" in upper_line:
                    if current_section and section_lines:
                        sections[current_section] = "\n".join(section_lines).strip()
                    current_section = "TITLE"
                    section_lines = []
                elif "AÇIKLAMA" in upper_line or "DESCRIPTION" in upper_line:
                    if current_section and section_lines:
                        sections[current_section] = "\n".join(section_lines).strip()
                    current_section = "DESCRIPTION"
                    section_lines = []
                elif "ETIKETLER" in upper_line or "TAGS" in upper_line:
                    if current_section and section_lines:
                        sections[current_section] = "\n".join(section_lines).strip()
                    current_section = "TAGS"
                    section_lines = []
                elif "SESLENDIRME" in upper_line or "NARRATION" in upper_line:
                    if current_section and section_lines:
                        sections[current_section] = "\n".join(section_lines).strip()
                    current_section = "NARRATION"
                    section_lines = []
                elif "ANAHTAR" in upper_line or "KEYWORDS" in upper_line:
                    if current_section and section_lines:
                        sections[current_section] = "\n".join(section_lines).strip()
                    current_section = "KEYWORDS"
                    section_lines = []
                else:
                    if current_section:
                        section_lines.append(line)
                        
            if current_section and section_lines:
                sections[current_section] = "\n".join(section_lines).strip()
                
                result["title"] = result["title"] or sections.get("TITLE", "")
            result["description"] = result["description"] or sections.get("DESCRIPTION", "")
            if not result["tags"]:
                tags_raw = sections.get("TAGS", "")
                result["tags"] = [t.strip() for t in tags_raw.split(",") if t.strip()]
            result["narration"] = result["narration"] or sections.get("NARRATION", "")
        except Exception as e:
            print(f"[META] TXT Parse hatası ({txt_path}): {e}")
            
    return result


def _parse_video_folder(
    folder: Path,
    channel_id: str,
    category: str,
    out_path: Path,
    channel_map: dict,
    parent_folder_name: str = None,
    channel_config: dict = None,
    series_meta: dict = None,
):
    video_file = folder / "final.mp4"
    meta_parsed = _parse_metadata(folder)
    
    extra = {}
    info_file = folder / "video_info.json"
    if info_file.exists():
        try:
            extra = json.loads(info_file.read_text(encoding="utf-8"))
        except Exception:
            pass
            
    archived = (category == "yuklenen") or (folder / ".archived").exists()
    uploaded_youtube = extra.get("uploaded_youtube", archived)
    uploaded_instagram = extra.get("uploaded_instagram", archived)
    uploaded_tiktok = extra.get("uploaded_tiktok", archived)
    
    # Yerel meta verileri (açıklama ve etiketler) kanala ve dile uygun hale getir
    ch_lang = (channel_config.get("language") if channel_config else None) or meta_parsed.get("language") or "en"
    ch_cat = (channel_config.get("topic_category") if channel_config else None) or "reddit_stories"
    meta_parsed["language"] = ch_lang

    desc = meta_parsed.get("description", "")
    tags = meta_parsed.get("tags", [])
    need_desc = (not desc) or is_bogus_fallback(desc, [], ch_lang, ch_cat)
    need_tags = (not tags) or is_bogus_fallback("", tags, ch_lang, ch_cat)
    if need_desc or need_tags:
        clean_desc, clean_tags = get_localized_metadata(
            meta_parsed.get("title", ""), ch_lang, ch_cat, channel_config=channel_config
        )
        if need_desc:
            meta_parsed["description"] = clean_desc
        if need_tags:
            meta_parsed["tags"] = clean_tags
    
    try:
        rel_folder = folder.relative_to(out_path)
        folder_name = str(rel_folder)
    except Exception:
        if parent_folder_name:
            folder_name = f"{channel_id}/{category}/{parent_folder_name}/{folder.name}"
        else:
            folder_name = f"{channel_id}/{category}/{folder.name}"
        
    folder_basename = folder.name
    try:
        to_parse = parent_folder_name if parent_folder_name else folder_basename
        parts = to_parse.rsplit("_", 2)
        ts_str = f"{parts[-2]}_{parts[-1].split('_shorts')[0]}"
        created_dt = datetime.strptime(ts_str[:15], "%Y%m%d_%H%M%S").isoformat()
    except Exception:
        created_dt = ""
        
    created_at = meta_parsed.get("created_at") or created_dt

    thumb_path = meta_parsed.get("thumbnail_path") or extra.get("thumbnail_path") or ""
    if not thumb_path:
        for tname in ("thumbnail.jpg", "thumbnail.png", "thumbnail.webp"):
            if (folder / tname).exists():
                thumb_path = str(folder / tname)
                break
    thumb_url = ""
    if thumb_path:
        try:
            rel_thumb = Path(thumb_path).relative_to(out_path)
            thumb_url = f"/output/{str(rel_thumb).replace(os.sep, '/')}"
        except Exception:
            if (folder / Path(thumb_path).name).exists():
                thumb_url = f"/output/{folder_name}/{Path(thumb_path).name}"

    ep_num = meta_parsed.get("episode_number") if meta_parsed.get("episode_number") is not None else extra.get("episode_number")
    if ep_num is None:
        m_ep = re.match(r"^(?:bolum|part)_(\d+)", folder.name, flags=re.IGNORECASE)
        if m_ep:
            ep_num = int(m_ep.group(1))

    s_meta = series_meta if isinstance(series_meta, dict) else {}
    total_eps = meta_parsed.get("total_episodes") or extra.get("total_episodes") or s_meta.get("total_episodes")
    series_folder = meta_parsed.get("series_folder") or s_meta.get("series_folder") or (parent_folder_name if (ep_num is not None or bool(s_meta)) else "")
    series_title = meta_parsed.get("series_title") or s_meta.get("series_title") or ""

    return {
        "folder": folder_name,
        "folder_path": str(folder),
        "video_path": str(video_file),
        "title": meta_parsed["title"],
        "description": meta_parsed["description"],
        "tags": meta_parsed["tags"],
        "narration": meta_parsed["narration"],
        "plan_id": meta_parsed["plan_id"],
        "language": meta_parsed["language"],
        "channel_id": channel_id,
        "channel_name": channel_map.get(channel_id, channel_id),
        "category": ch_cat,
        "topic_category": ch_cat,
        "youtube_handle": (channel_config.get("youtube_handle") or "") if channel_config else "",
        "parent_folder": parent_folder_name or "",
        "series_folder": series_folder,
        "series_title": series_title,
        "episode_number": ep_num,
        "total_episodes": total_eps,
        "thumbnail_path": thumb_path,
        "thumbnail_url": thumb_url,
        "shorts_mode": extra.get("shorts_mode", False) or (parent_folder_name is not None) or ("shorts_" in folder.name),
        "transition": extra.get("transition", "fade"),
        "resolution": extra.get("resolution", ""),
        "duration_sec": extra.get("duration_sec", 0.0),
        "created_at": created_at,
        "archived": archived,
        "uploaded_youtube": uploaded_youtube,
        "uploaded_instagram": uploaded_instagram,
        "uploaded_tiktok": uploaded_tiktok,
    }


def _get_video_segments_and_audio(folder_path: Path) -> tuple[list[dict], str]:
    info_file = folder_path / "video_info.json"
    meta_file = folder_path / "metadata.json"
    
    audio_path = ""
    for ext in ["wav", "mp3"]:
        p = folder_path / f"narration.{ext}"
        if p.exists():
            audio_path = str(p)
            break
            
    if info_file.exists():
        try:
            info = json.loads(info_file.read_text(encoding="utf-8"))
            if "segments" in info and info["segments"]:
                segments = info["segments"]
                first_seg = segments[0] if segments else {}
                is_fallback_empty = len(segments) == 1 and not first_seg.get("text")
                if not is_fallback_empty:
                    for seg in segments:
                        if seg.get("image_path"):
                            img_name = Path(seg["image_path"]).name
                            seg["image_path"] = str(folder_path / img_name)
                    return segments, audio_path
        except Exception as e:
            print(f"[RECONSTRUCT] Failed to read segments from info_file: {e}")
            
    segments = []
    if meta_file.exists() and audio_path:
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            from moviepy import AudioFileClip as AFC
            audio_clip = AFC(audio_path)
            real_duration = audio_clip.duration
            audio_clip.close()
            
            scenes = meta.get("scenes", [])
            images = sorted(list(folder_path.glob("scene_*.jpg")), key=lambda p: int(re.search(r"scene_(\d+)", p.name).group(1)) if re.search(r"scene_(\d+)", p.name) else 99)
            
            if scenes:
                word_counts = [len(s.get("narration", "").split()) for s in scenes]
                total_words = sum(word_counts)
                for idx, scene in enumerate(scenes):
                    wc = word_counts[idx]
                    dur_each = real_duration * (wc / total_words) if total_words > 0 else real_duration / len(scenes)
                    img_path = str(images[idx % len(images)]) if images else ""
                    
                    words = scene.get("narration", "").split()
                    sub_parts = []
                    if words:
                        max_words = 6
                        chunks = []
                        current_chunk = []
                        for w in words:
                            current_chunk.append(w)
                            if len(current_chunk) >= max_words:
                                chunks.append(" ".join(current_chunk))
                                current_chunk = []
                        if current_chunk:
                            chunks.append(" ".join(current_chunk))
                        total_chars = sum(len(c) for c in chunks)
                        for c in chunks:
                            c_dur = dur_each * (len(c) / total_chars) if total_chars > 0 else dur_each / len(chunks)
                            sub_parts.append((c, c_dur))
                    else:
                        sub_parts = [("", dur_each)]
                        
                    for sub_text, sub_dur in sub_parts:
                        segments.append({
                            "text": sub_text,
                            "duration": sub_dur,
                            "image_path": img_path
                        })
            else:
                narration = meta.get("narration", "")
                sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", narration) if s.strip()]
                if not sentences:
                    sentences = [narration]
                word_counts = [len(s.split()) for s in sentences]
                total_words = sum(word_counts)
                
                for idx, (sent, wc) in enumerate(zip(sentences, word_counts)):
                    dur_each = real_duration * (wc / total_words) if total_words > 0 else real_duration / len(sentences)
                    img_path = str(images[idx % len(images)]) if images else ""
                    
                    words = sent.split()
                    sub_parts = []
                    if words:
                        max_words = 6
                        chunks = []
                        current_chunk = []
                        for w in words:
                            current_chunk.append(w)
                            if len(current_chunk) >= max_words:
                                chunks.append(" ".join(current_chunk))
                                current_chunk = []
                        if current_chunk:
                            chunks.append(" ".join(current_chunk))
                        total_chars = sum(len(c) for c in chunks)
                        for c in chunks:
                            c_dur = dur_each * (len(c) / total_chars) if total_chars > 0 else dur_each / len(chunks)
                            sub_parts.append((c, c_dur))
                    else:
                        sub_parts = [("", dur_each)]
                        
                    for sub_text, sub_dur in sub_parts:
                        segments.append({
                            "text": sub_text,
                            "duration": sub_dur,
                            "image_path": img_path
                        })
        except Exception as e:
            print(f"[RECONSTRUCT] Failed to reconstruct segments: {e}")
            
    if not segments:
        try:
            from moviepy import AudioFileClip as AFC
            audio_clip = AFC(audio_path)
            real_duration = audio_clip.duration
            audio_clip.close()
        except:
            real_duration = 10.0
        images = sorted(list(folder_path.glob("scene_*.jpg")), key=lambda p: int(re.search(r"scene_(\d+)", p.name).group(1)) if re.search(r"scene_(\d+)", p.name) else 99)
        img_path = str(images[0]) if images else ""
        segments = [{
            "text": "",
            "duration": real_duration,
            "image_path": img_path
        }]
            
    return segments, audio_path


@router.get("/api/output")
def list_output_videos():
    """output/ klasöründeki tüm video klasörlerini listeler."""
    output_dir = settings_mgr.get("output_dir", "output")
    out_path   = Path(output_dir)
    videos     = []

    if not out_path.exists():
        return []

    cfg_file = Path(__file__).resolve().parent.parent.parent / "config" / "channels.json"
    mgr = ChannelManager(str(cfg_file) if cfg_file.exists() else "config/channels.json")
    channels = mgr.all_channels()
    channel_map = {ch["channel_id"]: ch.get("name", ch["channel_id"]) for ch in channels}
    channel_obj_map = {ch["channel_id"]: ch for ch in channels}

    # 1. Yeni yapıyı tara: output/<channel_id>/yuklenecek/ ve output/<channel_id>/yuklenen/
    for channel_folder in out_path.iterdir():
        if not channel_folder.is_dir() or channel_folder.name.startswith("."):
            continue
        ch_cfg = channel_obj_map.get(channel_folder.name)
        for category in ["yuklenecek", "yuklenen"]:
            cat_dir = channel_folder / category
            if cat_dir.exists() and cat_dir.is_dir():
                for folder in cat_dir.iterdir():
                    if not folder.is_dir() or folder.name.startswith("."):
                        continue
                    
                    s_meta = _read_series_meta(folder)
                    video_file = folder / "final.mp4"
                    if video_file.exists():
                        videos.append(
                            _parse_video_folder(
                                folder,
                                channel_folder.name,
                                category,
                                out_path,
                                channel_map,
                                channel_config=ch_cfg,
                                series_meta=s_meta,
                            )
                        )

                    for subfolder in sorted(folder.iterdir(), key=_natural_subfolder_key):
                        if not subfolder.is_dir():
                            continue
                        is_nested_video = (
                            subfolder.name.startswith("shorts_")
                            or subfolder.name.startswith("bolum_")
                            or subfolder.name.startswith("part_")
                            or bool(s_meta)
                        )
                        if is_nested_video and (subfolder / "final.mp4").exists():
                            videos.append(
                                _parse_video_folder(
                                    subfolder,
                                    channel_folder.name,
                                    category,
                                    out_path,
                                    channel_map,
                                    parent_folder_name=folder.name,
                                    channel_config=ch_cfg,
                                    series_meta=s_meta,
                                )
                            )

    # 2. Eski yapıyı tara
    for folder in out_path.iterdir():
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        if (folder / "yuklenecek").exists() or (folder / "yuklenen").exists():
            continue
            
        video_file = folder / "final.mp4"
        if not video_file.exists():
            continue

        meta_parsed = _parse_metadata(folder)
        extra = {}
        info_file = folder / "video_info.json"
        if info_file.exists():
            try:
                extra = json.loads(info_file.read_text(encoding="utf-8"))
            except Exception:
                pass

        archived = (folder / ".archived").exists()
        uploaded_youtube = extra.get("uploaded_youtube", archived)
        uploaded_instagram = extra.get("uploaded_instagram", archived)
        uploaded_tiktok = extra.get("uploaded_tiktok", archived)
        
        folder_name = folder.name
        try:
            parts = folder_name.rsplit("_", 2)
            ts_str = f"{parts[-2]}_{parts[-1].split('_shorts')[0]}"
            created_dt = datetime.strptime(ts_str[:15], "%Y%m%d_%H%M%S").isoformat()
        except Exception:
            created_dt = ""
            
        created_at = meta_parsed.get("created_at") or created_dt

        channel_id_guess = ""
        try:
            name_parts = folder_name.split("_")
            if name_parts[0].isdigit() and len(name_parts[0]) == 4 and len(name_parts) > 1:
                channel_id_guess = name_parts[1]
            else:
                channel_id_guess = name_parts[0]
        except Exception:
            pass

        ch_cfg = channel_obj_map.get(channel_id_guess, {})
        ch_lang = ch_cfg.get("language") or meta_parsed.get("language") or "en"
        ch_cat = ch_cfg.get("topic_category") or "reddit_stories"
        meta_parsed["language"] = ch_lang
        desc = meta_parsed.get("description", "")
        tags = meta_parsed.get("tags", [])
        need_desc = (not desc) or is_bogus_fallback(desc, [], ch_lang, ch_cat)
        need_tags = (not tags) or is_bogus_fallback("", tags, ch_lang, ch_cat)
        if need_desc or need_tags:
            clean_desc, clean_tags = get_localized_metadata(
                meta_parsed.get("title", ""), ch_lang, ch_cat, channel_config=ch_cfg
            )
            if need_desc:
                meta_parsed["description"] = clean_desc
            if need_tags:
                meta_parsed["tags"] = clean_tags

        videos.append({
            "folder": folder_name,
            "folder_path": str(folder),
            "video_path": str(video_file),
            "title": meta_parsed["title"],
            "description": meta_parsed["description"],
            "tags": meta_parsed["tags"],
            "narration": meta_parsed.get("narration", ""),
            "plan_id": meta_parsed.get("plan_id", ""),
            "language": meta_parsed.get("language", "en"),
            "channel_id": channel_id_guess,
            "channel_name": channel_map.get(channel_id_guess, channel_id_guess),
            "category": ch_cat,
            "topic_category": ch_cat,
            "shorts_mode": extra.get("shorts_mode", False) or ("shorts_" in folder_name),
            "transition": extra.get("transition", "fade"),
            "resolution": extra.get("resolution", ""),
            "duration_sec": extra.get("duration_sec", 0.0),
            "created_at": created_at,
            "archived": archived,
            "uploaded_youtube": uploaded_youtube,
            "uploaded_instagram": uploaded_instagram,
            "uploaded_tiktok": uploaded_tiktok,
        })

    series_anchor = {}
    for item in videos:
        sf = item.get("series_folder")
        if sf:
            prev = series_anchor.get(sf, "")
            cur = item.get("created_at") or ""
            if cur >= prev:
                series_anchor[sf] = cur

    videos.sort(
        key=lambda x: (
            (series_anchor.get(x["series_folder"]) if x.get("series_folder") else x.get("created_at")) or "",
            -(int(x.get("episode_number") or 0)),
        ),
        reverse=True,
    )
    return videos


@router.post("/api/output/{folder_name:path}/archive")
def archive_video(folder_name: str):
    """Video klasörünü yuklenecek/ altından yuklenen/ altına taşır."""
    output_dir = settings_mgr.get("output_dir", "output")
    clean_name = unquote(folder_name)
    folder     = Path(output_dir) / clean_name
    if not folder.exists():
        folder = Path(output_dir) / folder_name
        if not folder.exists():
            raise HTTPException(status_code=404, detail="Klasör bulunamadı.")

    parts = Path(clean_name).parts
    if len(parts) >= 4 and parts[1] == "yuklenecek":
        channel_id = parts[0]
        folder_basename = parts[2]
        sub_rel = Path(*parts[3:])
        dest_parent = Path(output_dir) / channel_id / "yuklenen" / folder_basename
        dest_parent.mkdir(parents=True, exist_ok=True)
        src_series_meta = Path(output_dir) / channel_id / "yuklenecek" / folder_basename / "series_meta.json"
        if src_series_meta.exists() and not (dest_parent / "series_meta.json").exists():
            shutil.copy2(src_series_meta, dest_parent / "series_meta.json")
        dest_folder = dest_parent / sub_rel
        dest_folder.parent.mkdir(parents=True, exist_ok=True)
        if dest_folder.exists():
            shutil.rmtree(dest_folder)
        folder.rename(dest_folder)
        tag_archived_folder(dest_folder, retention_days=20)
        new_folder_name = f"{channel_id}/yuklenen/{folder_basename}/{sub_rel.as_posix()}"
        return {"success": True, "folder": new_folder_name, "archived": True}
    if len(parts) >= 3 and parts[1] == "yuklenecek":
        channel_id = parts[0]
        folder_basename = parts[2]
        dest_parent = Path(output_dir) / channel_id / "yuklenen"
        dest_parent.mkdir(parents=True, exist_ok=True)
        dest_folder = dest_parent / folder_basename
        
        if dest_folder.exists():
            shutil.rmtree(dest_folder)
            
        folder.rename(dest_folder)
        tag_archived_folder(dest_folder, retention_days=20)
        new_folder_name = f"{channel_id}/yuklenen/{folder_basename}"
        return {"success": True, "folder": new_folder_name, "archived": True}
    else:
        (folder / ".archived").touch()
        tag_archived_folder(folder, retention_days=20)
        return {"success": True, "folder": folder_name, "archived": True}


@router.delete("/api/output/{folder_name:path}/archive")
def unarchive_video(folder_name: str):
    """Arşivlenmiş videoyu yuklenen/ altından yuklenecek/ altına geri taşır."""
    output_dir = settings_mgr.get("output_dir", "output")
    clean_name = unquote(folder_name)
    folder     = Path(output_dir) / clean_name
    if not folder.exists():
        folder = Path(output_dir) / folder_name

    parts = Path(clean_name).parts
    if len(parts) >= 4 and parts[1] == "yuklenen":
        channel_id = parts[0]
        folder_basename = parts[2]
        sub_rel = Path(*parts[3:])
        dest_parent = Path(output_dir) / channel_id / "yuklenecek" / folder_basename
        dest_parent.mkdir(parents=True, exist_ok=True)
        src_series_meta = Path(output_dir) / channel_id / "yuklenen" / folder_basename / "series_meta.json"
        if src_series_meta.exists() and not (dest_parent / "series_meta.json").exists():
            shutil.copy2(src_series_meta, dest_parent / "series_meta.json")
        dest_folder = dest_parent / sub_rel
        dest_folder.parent.mkdir(parents=True, exist_ok=True)
        if folder.exists():
            if dest_folder.exists():
                shutil.rmtree(dest_folder)
            folder.rename(dest_folder)
            new_folder_name = f"{channel_id}/yuklenecek/{folder_basename}/{sub_rel.as_posix()}"
            return {"success": True, "folder": new_folder_name, "archived": False}
        raise HTTPException(status_code=404, detail="Klasör bulunamadı.")
    if len(parts) >= 3 and parts[1] == "yuklenen":
        channel_id = parts[0]
        folder_basename = parts[2]
        dest_parent = Path(output_dir) / channel_id / "yuklenecek"
        dest_parent.mkdir(parents=True, exist_ok=True)
        dest_folder = dest_parent / folder_basename
        
        if folder.exists():
            if dest_folder.exists():
                shutil.rmtree(dest_folder)
            folder.rename(dest_folder)
            new_folder_name = f"{channel_id}/yuklenecek/{folder_basename}"
            return {"success": True, "folder": new_folder_name, "archived": False}
        raise HTTPException(status_code=404, detail="Klasör bulunamadı.")
    else:
        flag_file = folder / ".archived"
        if flag_file.exists():
            flag_file.unlink()
        return {"success": True, "folder": folder_name, "archived": False}


@router.post("/api/output/{folder_name:path}/status")
def update_upload_status(folder_name: str, payload: dict):
    """Videonun platform yükleme durumlarını günceller ve hepsi yüklendi ise otomatik arşivler."""
    output_dir = settings_mgr.get("output_dir", "output")
    folder     = Path(output_dir) / folder_name
    if not folder.exists():
        folder = Path(output_dir) / unquote(folder_name)
        if not folder.exists():
            raise HTTPException(status_code=404, detail=f"Klasör bulunamadı: {folder_name}")
        
    info_file = folder / "video_info.json"
    extra = {}
    if info_file.exists():
        try:
            extra = json.loads(info_file.read_text(encoding="utf-8"))
        except Exception:
            pass
            
    if "youtube" in payload:
        extra["uploaded_youtube"] = bool(payload["youtube"])
    if "instagram" in payload:
        extra["uploaded_instagram"] = bool(payload["instagram"])
    if "tiktok" in payload:
        extra["uploaded_tiktok"] = bool(payload["tiktok"])
        
    try:
        info_file.write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Durum kaydedilemedi: {e}")
        
    archived = False
    new_folder_name = folder_name
    parts = Path(unquote(folder_name)).parts
    channel_id = parts[0] if len(parts) >= 1 else ""

    if len(parts) >= 4:
        parent_folder = Path(output_dir) / parts[0] / parts[1] / parts[2]
    else:
        parent_folder = folder

    cfg_file = Path(__file__).resolve().parent.parent.parent / "config" / "channels.json"
    ch_mgr = ChannelManager(str(cfg_file) if cfg_file.exists() else "config/channels.json")
    channel = ch_mgr.get_channel(channel_id)
    
    def is_item_all_uploaded(info_file_path: Path):
        if not info_file_path.exists():
            return False
        try:
            item_extra = json.loads(info_file_path.read_text(encoding="utf-8"))
        except Exception:
            return False
            
        if channel:
            if not item_extra.get("uploaded_youtube"):
                return False
            if channel.get("instagram", False) and not item_extra.get("uploaded_instagram"):
                return False
            if channel.get("tiktok", False) and not item_extra.get("uploaded_tiktok"):
                return False
        else:
            if not (item_extra.get("uploaded_youtube") and item_extra.get("uploaded_instagram") and item_extra.get("uploaded_tiktok")):
                return False
        return True

    is_group_completed = False
    if len(parts) >= 3 and parts[1] == "yuklenecek":
        parent_info = parent_folder / "video_info.json"
        nested_items = [
            sub
            for sub in parent_folder.iterdir()
            if sub.is_dir()
            and (
                sub.name.startswith("shorts_")
                or sub.name.startswith("bolum_")
                or sub.name.startswith("part_")
                or ((parent_folder / "series_meta.json").exists() and (sub / "final.mp4").exists())
            )
        ]
        parent_has_video = (parent_folder / "final.mp4").exists() or parent_info.exists()
        if parent_has_video:
            if is_item_all_uploaded(parent_info):
                is_group_completed = all(is_item_all_uploaded(sub / "video_info.json") for sub in nested_items)
        elif nested_items:
            is_group_completed = all(is_item_all_uploaded(sub / "video_info.json") for sub in nested_items)

    if is_group_completed:
        folder_basename = parts[2]
        dest_parent = Path(output_dir) / channel_id / "yuklenen"
        dest_parent.mkdir(parents=True, exist_ok=True)
        dest_folder = dest_parent / folder_basename
        
        if dest_folder.exists():
            shutil.rmtree(dest_folder)
            
        try:
            parent_folder.rename(dest_folder)
            tag_archived_folder(dest_folder, retention_days=20)
            print(f"[STATUS] Incident group archived successfully: {parent_folder.name}")
            if len(parts) >= 4:
                new_folder_name = f"{channel_id}/yuklenen/{folder_basename}/{parts[3]}"
            else:
                new_folder_name = f"{channel_id}/yuklenen/{folder_basename}"
            archived = True
        except Exception as e:
            print(f"[STATUS] Taşıma hatası: {e}")

    if extra.get("uploaded_youtube") and channel_id:
        try:
            from content_planner import ContentPlanner
            planner = ContentPlanner(Path(output_dir) / channel_id)
            plan_id = extra.get("plan_id") or extra.get("row_id")
            if not plan_id:
                meta_fallback = _parse_metadata(folder)
                plan_id = meta_fallback.get("plan_id")
            if plan_id:
                planner.mark_as_uploaded(plan_id)
        except Exception as plan_sync_err:
            print(f"[STATUS] Plan sync warning: {plan_sync_err}")

    return {
        "success": True,
        "folder": new_folder_name,
        "archived": archived,
        "uploaded_youtube": extra.get("uploaded_youtube", False),
        "uploaded_instagram": extra.get("uploaded_instagram", False),
        "uploaded_tiktok": extra.get("uploaded_tiktok", False)
    }


@router.post("/api/output/edit")
def edit_output_video(payload: EditVideoPayload):
    """Üretilmiş videonun görsel geçiş ve alt yazı ayarlarını günceller ve videoyu yeniden derler."""
    output_dir = settings_mgr.get("output_dir", "output")
    folder_path = Path(output_dir) / payload.folder
    
    if not folder_path.exists() or not folder_path.is_dir():
        raise HTTPException(status_code=404, detail="Video klasörü bulunamadı.")
        
    info_file = folder_path / "video_info.json"
    if not info_file.exists():
        meta_extra = {
            "shorts_mode": "shorts" in payload.folder.lower(),
            "transition": "fade",
            "resolution": "1080x1920" if "shorts" in payload.folder.lower() else "1920x1080",
        }
        info_file.write_text(json.dumps(meta_extra, ensure_ascii=False, indent=2))

    try:
        info = json.loads(info_file.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"video_info.json okuma hatası: {str(e)}")

    if payload.transition is not None:
        info["transition"] = payload.transition
    
    segments, audio_path = _get_video_segments_and_audio(folder_path)
    if not segments:
        raise HTTPException(status_code=400, detail="Segment bilgisi alınamadı veya oluşturulamadı.")
    if not audio_path:
        raise HTTPException(status_code=400, detail="Ses dosyası bulunamadı.")
        
    shorts_mode = info.get("shorts_mode", False)
    W = 1080 if shorts_mode else 1920
    H = 1920 if shorts_mode else 1080
    
    parts = payload.folder.split("/")
    channel_id = parts[0] if parts else ""
    ch_mgr = ChannelManager()
    channel = ch_mgr.get_channel(channel_id)
    edit_options = ch_mgr.get_resolved_edit_options(channel_id) if channel else {}
    
    transition = payload.transition if payload.transition is not None else info.get("transition", edit_options.get("transition", "fade"))
    transition_dur = payload.transition_dur if payload.transition_dur is not None else edit_options.get("transition_dur", 0.5)
    subtitle_preset = payload.subtitle_preset if payload.subtitle_preset is not None else edit_options.get("subtitle_preset", "bold")
    subtitle_animation = payload.subtitle_animation if payload.subtitle_animation is not None else edit_options.get("subtitle_animation", "fade")
    bgm_path = payload.bgm_path if payload.bgm_path is not None else edit_options.get("bgm_path")
    bgm_volume = payload.bgm_volume if payload.bgm_volume is not None else edit_options.get("bgm_volume", 0.15)
    watermark_text = payload.watermark_text if payload.watermark_text is not None else edit_options.get("watermark_text")
    censor_faces = payload.censor_faces if payload.censor_faces is not None else edit_options.get("censor_faces", False)
    auto_editor = payload.auto_editor if payload.auto_editor is not None else edit_options.get("auto_editor", False)

    if censor_faces:
        from video_generator import VideoGenerator
        generator = VideoGenerator()
        for seg in segments:
            img = seg.get("image_path")
            if img and Path(img).exists():
                generator._censor_faces(img)

    from video_editor import EditConfig, VideoEditor
    edit_cfg = EditConfig(
        transition=transition,
        transition_dur=float(transition_dur),
        kenburns_intensity=float(edit_options.get("kenburns_intensity", 0.04)),
        fps=24,
        width=W,
        height=H,
        shorts_mode=shorts_mode,
        bgm_path=bgm_path,
        bgm_volume=float(bgm_volume),
        watermark_path=edit_options.get("watermark_path"),
        watermark_text=watermark_text,
        watermark_position=edit_options.get("watermark_position", "top-right"),
        intro_clip_path=edit_options.get("intro_clip_path"),
        outro_clip_path=edit_options.get("outro_clip_path"),
        subtitle_preset=subtitle_preset,
        subtitle_animation=subtitle_animation,
    )

    video_path = str(folder_path / "final.mp4")
    editor = VideoEditor(edit_cfg)
    edit_log = editor.compose(
        segments=segments,
        audio_path=audio_path,
        output_path=video_path,
        work_dir=str(folder_path),
    )

    if not edit_log.get("success"):
        raise HTTPException(status_code=500, detail=f"Yeniden derleme başarısız: {edit_log.get('error')}")

    info["transition"] = transition
    info["edit_log"] = {
        "groups": edit_log.get("groups"),
        "captions": edit_log.get("captions"),
        "ass_path": edit_log.get("ass_path"),
        "base_path": edit_log.get("base_path"),
    }
    info["segments"] = segments
    info_file.write_text(json.dumps(info, ensure_ascii=False, indent=2))

    return {
        "success": True,
        "video_path": video_path,
        "transition": transition,
    }


# ─────────────────────────────────────────────────────────────
# KONTROLDEKI VİDEOLAR MODÜLÜ (Approval & Review Hub)
# ─────────────────────────────────────────────────────────────

class KontrolApprovePayload(BaseModel):
    channel_id: str
    folder_name: str

class KontrolApproveAllPayload(BaseModel):
    channel_id: str

class KontrolOpenFolderPayload(BaseModel):
    folder_path: str

class KontrolReproducePayload(BaseModel):
    channel_id: str
    folder_name: str
    mode: str = "local"  # "local" or "server"


def _get_output_path() -> Path:
    """Proje kök dizinindeki output klasörünü güvenilir şekilde döner."""
    base = Path(__file__).resolve().parent.parent.parent
    cfg = settings_mgr.get("output_dir", "output")
    p = Path(cfg)
    if p.is_absolute() and p.exists():
        return p
    if (base / cfg).exists():
        return (base / cfg).resolve()
    return (base / "output").resolve()


@router.get("/api/kontrol/videos")
def get_kontrol_videos():
    """Tüm kanallardaki 'kontrol/' klasöründe bulunan videoları kanal bazında kategorize edip döndürür."""
    output_dir = _get_output_path()
    if not output_dir.exists():
        return {"success": True, "channels": [], "total_videos": 0, "total_channels": 0}

    cfg_file = Path(__file__).resolve().parent.parent.parent / "config" / "channels.json"
    mgr = ChannelManager(str(cfg_file) if cfg_file.exists() else "config/channels.json")
    channels_cfg = mgr.all_channels()
    channel_map = {ch["channel_id"]: ch for ch in channels_cfg}

    categorized_channels = []
    total_videos = 0

    for ch_dir in sorted(output_dir.iterdir(), key=lambda p: p.name.lower()):
        if not ch_dir.is_dir() or ch_dir.name.startswith("."):
            continue
        kontrol_dir = ch_dir / "kontrol"
        if not kontrol_dir.exists() or not kontrol_dir.is_dir():
            continue

        ch_id = ch_dir.name
        ch_cfg = channel_map.get(ch_id, {})
        ch_name = ch_cfg.get("name") or ch_id
        topic_cat = ch_cfg.get("topic_category") or "general"
        lang = ch_cfg.get("language") or "tr"

        videos = []
        for folder in sorted(kontrol_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not folder.is_dir() or folder.name.startswith("."):
                continue

            v_file = folder / "final.mp4"
            if not v_file.exists():
                v_file = folder / "video.mp4"
            if not v_file.exists():
                v_file = folder / "final_video.mp4"
            if not v_file.exists():
                continue

            meta = _parse_metadata(folder)
            extra = {}
            for info_name in ["video_info.json", "metadata.json"]:
                ip = folder / info_name
                if ip.exists():
                    try:
                        data = json.loads(ip.read_text(encoding="utf-8"))
                        if isinstance(data, dict):
                            extra.update(data)
                    except Exception:
                        pass

            # Eğer metadata'da klon adı yoksa kanal ayarlarından çöz
            ch_clone_id = ch_cfg.get("voice_clone_id") or (ch_cfg.get("edit_options") or {}).get("voice_clone_id")
            vc_name = extra.get("voice_clone_name")
            if not vc_name and extra.get("voice_clone_applied") and ch_clone_id:
                try:
                    from voice_clone_manager import VoiceCloneManager
                    c_info = VoiceCloneManager().get_clone(ch_clone_id)
                    if c_info:
                        vc_name = c_info.get("name")
                except Exception:
                    pass

            title = meta.get("title") or extra.get("title") or folder.name
            desc = meta.get("description") or extra.get("description") or ""
            tags = meta.get("tags") or extra.get("tags") or []
            dur = extra.get("duration") or extra.get("duration_sec") or 0.0

            if dur <= 0.0:
                try:
                    cmd_dur = [
                        "ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(v_file)
                    ]
                    r = subprocess.run(cmd_dur, capture_output=True, text=True, timeout=5)
                    if r.returncode == 0 and r.stdout.strip():
                        dur = round(float(r.stdout.strip()), 1)
                except Exception:
                    pass

            size_mb = round(v_file.stat().st_size / (1024 * 1024), 2)

            # Thumbnail keşfi
            thumb_url = None
            for thumb_name in ["final_thumbnail.jpg", "thumbnail.jpg", "thumbnail.png", "scene_0.jpg"]:
                tp = folder / thumb_name
                if tp.exists():
                    thumb_url = f"/output/{ch_id}/kontrol/{folder.name}/{thumb_name}"
                    break

            created_at = meta.get("created_at") or extra.get("created_at")
            if not created_at:
                try:
                    created_at = datetime.fromtimestamp(folder.stat().st_mtime).isoformat()
                except Exception:
                    created_at = ""

            video_url = f"/output/{ch_id}/kontrol/{folder.name}/{v_file.name}"

            videos.append({
                "folder_name": folder.name,
                "folder_path": str(folder),
                "video_file": str(v_file),
                "video_url": video_url,
                "thumbnail_url": thumb_url,
                "title": title,
                "description": desc,
                "tags": tags,
                "duration": dur,
                "size_mb": size_mb,
                "created_at": created_at,
                "channel_id": ch_id,
                "channel_name": ch_name,
                "is_shorts": extra.get("shorts_mode", True) or ("shorts" in folder.name.lower()),
                "voice_clone_name": vc_name or extra.get("voice_clone_name"),
                "voice_clone_applied": bool(extra.get("voice_clone_applied", False))
            })

        if videos:
            total_videos += len(videos)
            categorized_channels.append({
                "channel_id": ch_id,
                "channel_name": ch_name,
                "topic_category": topic_cat,
                "language": lang,
                "video_count": len(videos),
                "videos": videos
            })

    return {
        "success": True,
        "channels": categorized_channels,
        "total_videos": total_videos,
        "total_channels": len(categorized_channels)
    }


@router.post("/api/kontrol/approve")
def approve_kontrol_video(payload: KontrolApprovePayload):
    """Videoyu 'kontrol/' klasöründen 'yuklenecek/' klasörüne taşır ve yayın kuyruğuna aktarır."""
    output_dir = _get_output_path()
    src_folder = (output_dir / payload.channel_id / "kontrol" / payload.folder_name).resolve()

    if not src_folder.exists() or not src_folder.is_dir():
        raise HTTPException(status_code=404, detail=f"Kontrol klasörü bulunamadı: {payload.folder_name}")

    yuklenecek_dir = output_dir / payload.channel_id / "yuklenecek"
    yuklenecek_dir.mkdir(parents=True, exist_ok=True)

    dest_folder = yuklenecek_dir / payload.folder_name
    if dest_folder.exists():
        backup_name = f"{dest_folder.name}_replaced_{int(datetime.now().timestamp())}"
        shutil.move(str(dest_folder), str(yuklenecek_dir / backup_name))

    # Onay metadatası kaydet
    approval_info = {
        "status": "APPROVED",
        "approved_at": datetime.now().isoformat(),
        "from_folder": str(src_folder),
        "target_folder": str(dest_folder)
    }
    try:
        (src_folder / "approval.json").write_text(json.dumps(approval_info, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

    # Taşıma işlemi
    shutil.move(str(src_folder), str(dest_folder))

    # Yükleme durumunu sıfırla (eklenti tarafından derhal algılanması için)
    try:
        vinfo_path = dest_folder / "video_info.json"
        if vinfo_path.exists():
            vdata = json.loads(vinfo_path.read_text(encoding="utf-8"))
            vdata["uploaded_youtube"] = False
            vdata["uploaded_instagram"] = False
            vdata["uploaded_tiktok"] = False
            vdata["video_path"] = str(dest_folder / "final.mp4")
            vinfo_path.write_text(json.dumps(vdata, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

    # İlgili materyalleri eşitle (varsa)
    try:
        from material_status_sync import sync_materials_with_generated_videos
        from materials_manager import ProductionMaterialsManager
        mat_mgr = ProductionMaterialsManager()
        ch_mats = mat_mgr.load_materials(payload.channel_id)
        if ch_mats:
            sync_materials_with_generated_videos(mat_mgr, ch_mats)
            mat_mgr.save_materials(payload.channel_id, ch_mats)
    except Exception as e:
        print(f"[KONTROL-APPROVE] Materyal senkronizasyon uyarısı: {e}")

    return {
        "success": True,
        "message": f"'{payload.folder_name}' başarıyla 'yuklenecek' klasörüne aktarıldı.",
        "channel_id": payload.channel_id,
        "destination": str(dest_folder)
    }


@router.post("/api/kontrol/approve-all")
def approve_all_kontrol_videos(payload: KontrolApproveAllPayload):
    """Bir kanala ait kontrol klasöründeki tüm videoları topluca 'yuklenecek/' klasörüne taşır."""
    output_dir = _get_output_path()
    kontrol_dir = (output_dir / payload.channel_id / "kontrol").resolve()

    if not kontrol_dir.exists() or not kontrol_dir.is_dir():
        raise HTTPException(status_code=404, detail="Kontrol klasörü bulunamadı.")

    yuklenecek_dir = output_dir / payload.channel_id / "yuklenecek"
    yuklenecek_dir.mkdir(parents=True, exist_ok=True)

    moved_count = 0
    for folder in list(kontrol_dir.iterdir()):
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        v_file = folder / "final.mp4"
        if not v_file.exists():
            v_file = folder / "video.mp4"
        if not v_file.exists():
            continue

        dest_folder = yuklenecek_dir / folder.name
        if dest_folder.exists():
            backup_name = f"{dest_folder.name}_replaced_{int(datetime.now().timestamp())}"
            shutil.move(str(dest_folder), str(yuklenecek_dir / backup_name))

        shutil.move(str(folder), str(dest_folder))
        moved_count += 1

    return {
        "success": True,
        "message": f"{payload.channel_id} kanalından {moved_count} video 'yuklenecek' klasörüne aktarıldı.",
        "moved_count": moved_count
    }


@router.post("/api/kontrol/open-folder")
def open_kontrol_folder(payload: KontrolOpenFolderPayload):
    """Klasörü yerel dosya yöneticisinde (Finder) açar."""
    p = Path(payload.folder_path).resolve()
    if p.exists():
        subprocess.run(["open", str(p)])
        return {"success": True}
    raise HTTPException(status_code=404, detail="Klasör bulunamadı")


@router.post("/api/kontrol/reproduce")
def reproduce_kontrol_video(payload: KontrolReproducePayload, background_tasks: BackgroundTasks):
    """
    Kontrol klasöründeki bir videoyu yerelde (Apple Silicon M4) veya sunucuda (Cloud Worker)
    baştan yeniden üretir.
    """
    output_dir = _get_output_path()
    folder_path = (output_dir / payload.channel_id / "kontrol" / payload.folder_name).resolve()

    if not folder_path.exists() or not folder_path.is_dir():
        raise HTTPException(status_code=404, detail=f"Kontrol klasörü bulunamadı: {payload.folder_name}")

    meta = _parse_metadata(folder_path)
    extra = {}
    for info_name in ["video_info.json", "metadata.json"]:
        ip = folder_path / info_name
        if ip.exists():
            try:
                data = json.loads(ip.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    extra.update(data)
            except Exception:
                pass

    # İş ID'sini tespit et
    job_id = meta.get("job_id") or extra.get("job_id")
    if not job_id:
        m = re.search(r"(exec_mat_[A-Za-z0-9_]+)", payload.folder_name)
        job_id = m.group(1) if m else payload.folder_name

    row_id = str(meta.get("row_id") or extra.get("row_id") or "")
    title = meta.get("title") or extra.get("title") or payload.folder_name
    topic = meta.get("topic") or title
    voice_clone_id = meta.get("voice_clone_id") or extra.get("voice_clone_id") or "vc_1792868444"

    from core.state import execution_manager
    exec_id = f"exec_{payload.channel_id}_reproduce_{int(datetime.now().timestamp())}"

    # 1. YERELDE YENİDEN ÜRETİM (Local / Apple Silicon M4 / Remotion)
    if payload.mode == "local":
        is_basketball = payload.channel_id == "thebasketballshows" or "basketball" in payload.channel_id.lower() or any(
            k in (payload.folder_name + " " + title).lower() for k in ["jokic", "fisher", "harden", "nba"]
        )

        if is_basketball:
            manifest_file = folder_path / "timeline_manifest.json"
            athlete_key = ""
            if manifest_file.exists():
                try:
                    m_data = json.loads(manifest_file.read_text(encoding="utf-8"))
                    athlete_key = m_data.get("athlete_key", "")
                except Exception:
                    pass

            if not athlete_key:
                f_lower = (payload.folder_name + " " + title).lower()
                if "jokic" in f_lower or "nikola" in f_lower:
                    athlete_key = "nikola_jokic"
                elif "fisher" in f_lower or "derek" in f_lower:
                    athlete_key = "derek_fisher"
                elif "harden" in f_lower or "james" in f_lower:
                    athlete_key = "james_harden"
                else:
                    athlete_key = "nikola_jokic"

            execution_manager.create(
                exec_id=exec_id,
                channel_id=payload.channel_id,
                total_steps=4,
                metadata={
                    "mode": "local",
                    "channel_id": payload.channel_id,
                    "folder_name": payload.folder_name,
                    "title": title,
                    "athlete_key": athlete_key,
                    "job_id": job_id
                }
            )

            def _local_basketball_worker():
                try:
                    execution_manager.update(exec_id, status="running", step=1, message="Basketball Engine 2.0 yerel üretim başlatılıyor...")
                    from modules.basketball.orchestrator import BasketballOrchestrator
                    orchestrator = BasketballOrchestrator(channel_id=payload.channel_id)
                    execution_manager.update(exec_id, status="running", step=2, message="Kurgu, Remotion ve M4 RVC render ediliyor...")
                    out_path = orchestrator.produce_video(
                        job_id=payload.folder_name,
                        athlete_key=athlete_key,
                        topic=topic,
                        voice_clone_id=voice_clone_id,
                        force_rebuild=True,
                        bypass_cache=True
                    )
                    execution_manager.update(exec_id, status="completed", step=4, message="Yerel üretim başarıyla tamamlandı!", result={"video_path": str(out_path)})
                except Exception as e_b:
                    print(f"❌ [KONTROL-REPRODUCE LOCAL BASKETBALL ERROR] {e_b}")
                    execution_manager.fail(exec_id, str(e_b))

            background_tasks.add_task(_local_basketball_worker)

            return {
                "success": True,
                "mode": "local",
                "exec_id": exec_id,
                "message": f"'{title}' için yerel Basketball Engine 2.0 üretimi başlatıldı."
            }

        else:
            execution_manager.create(
                exec_id=exec_id,
                channel_id=payload.channel_id,
                total_steps=4,
                metadata={
                    "mode": "local",
                    "channel_id": payload.channel_id,
                    "folder_name": payload.folder_name,
                    "title": title,
                    "row_id": row_id
                }
            )

            def _local_general_worker():
                try:
                    execution_manager.update(exec_id, status="running", step=1, message="Yerel video üretimi başlatılıyor...")
                    from server import run_automation_task
                    run_automation_task(
                        channel_id=payload.channel_id,
                        exec_id=exec_id,
                        loop_count=1,
                        loop_delay=10,
                        force_row_id=row_id if row_id else None
                    )
                except Exception as e_g:
                    print(f"❌ [KONTROL-REPRODUCE GENERAL LOCAL ERROR] {e_g}")
                    execution_manager.fail(exec_id, str(e_g))

            background_tasks.add_task(_local_general_worker)

            return {
                "success": True,
                "mode": "local",
                "exec_id": exec_id,
                "message": f"'{title}' için yerel üretim başlatıldı."
            }

    # 2. SUNUCUDA YENİDEN ÜRETİM (Cloud Worker / Oracle Cloud)
    elif payload.mode == "server":
        try:
            from remote_runner import RemoteRunner
            runner = RemoteRunner()
            if not runner.is_reachable():
                raise HTTPException(status_code=503, detail="Oracle Cloud VPS sunucusuna SSH üzerinden ulaşılamadı.")

            target_job_id = None
            try:
                server_res = runner.regenerate_server_video(payload.channel_id, job_id)
                target_job_id = server_res.get("job_id") or server_res.get("new_job_id")
            except Exception as e_reg:
                rc, out, _ = runner._run_ssh_cmd(f"test -f {runner.remote_dir}/jobs/{job_id}.json && echo 'EXISTS'")
                if "EXISTS" in out:
                    run_cmd = f"nohup bash {runner.remote_dir}/run_job.sh {runner.remote_dir}/jobs/{job_id}.json > {runner.remote_dir}/logs/{job_id}.log 2>&1 &"
                    runner._run_ssh_cmd(run_cmd)
                    target_job_id = job_id
                else:
                    raise RuntimeError(f"Sunucuda iş materyali ({job_id}.json) bulunamadı: {e_reg}")

            execution_manager.create(
                exec_id=exec_id,
                channel_id=payload.channel_id,
                total_steps=4,
                metadata={
                    "mode": "server",
                    "channel_id": payload.channel_id,
                    "folder_name": payload.folder_name,
                    "title": title,
                    "job_id": target_job_id
                }
            )

            # Arka planda sunucuyu izle ve tamamlandığında doğrudan 'kontrol/' klasörüne indir
            def _watch_server_and_auto_download(tgt_id):
                import time
                max_wait = 1800  # 30 dakika
                poll_interval = 8
                elapsed = 0
                while elapsed < max_wait:
                    time.sleep(poll_interval)
                    elapsed += poll_interval
                    try:
                        st = runner.get_job_status(tgt_id)
                        status_str = st.get("status")
                        if status_str in ["rendering", "running"]:
                            execution_manager.update(exec_id, status="running", step=2, message=f"Sunucu: Render ediliyor (%{st.get('progress', 30)})...")
                        elif status_str == "completed":
                            execution_manager.update(exec_id, status="running", step=3, message="Video sunucuda tamamlandı. 'kontrol/' klasörüne indiriliyor...")
                            dl_res = runner.download_and_cleanup_job(
                                channel_id=payload.channel_id,
                                job_id=tgt_id,
                                delete_remote=True,
                                force=True
                            )
                            print(f"[KONTROL-AUTO-SYNC] ✅ {tgt_id} sunucudan 'kontrol/' klasörüne indirildi: {dl_res.get('video_path')}")
                            execution_manager.update(
                                exec_id,
                                status="completed",
                                step=4,
                                message="Video sunucuda başarıyla üretildi ve doğrudan 'kontrol' klasörüne indirildi!",
                                result=dl_res
                            )
                            break
                        elif status_str == "failed":
                            err_msg = st.get("error", "Sunucuda render başarısız oldu.")
                            execution_manager.fail(exec_id, err_msg)
                            break
                    except Exception as e_poll:
                        pass

            background_tasks.add_task(_watch_server_and_auto_download, target_job_id)

            return {
                "success": True,
                "mode": "server",
                "exec_id": exec_id,
                "job_id": target_job_id,
                "message": f"'{title}' sunucuda yeniden üretime alındı. Tamamlandığında doğrudan 'kontrol' klasörüne indirilecek."
            }

        except HTTPException:
            raise
        except Exception as e_srv:
            raise HTTPException(status_code=500, detail=f"Sunucu yeniden üretim hatası: {str(e_srv)}")

    else:
        raise HTTPException(status_code=400, detail=f"Geçersiz mod: '{payload.mode}'. 'local' veya 'server' olmalıdır.")


@router.post("/api/retention/clean")
def trigger_retention_clean(retention_days: int = 20):
    """20 günlük saklama süresi dolmuş tüm yüklenen video klasörlerini temizler."""
    res = clean_expired_yuklenen_folders(retention_days=retention_days)
    return res


@router.get("/api/retention/status")
def get_retention_status():
    """Tüm kanalların yüklenen klasöründeki saklama sürelerini ve durumlarını listeler."""
    output_dir = _get_output_path()
    items = []
    if output_dir.exists():
        for ch in output_dir.iterdir():
            if not ch.is_dir():
                continue
            yk = ch / "yuklenen"
            if yk.exists() and yk.is_dir():
                for d in yk.iterdir():
                    if d.is_dir() and not d.name.startswith("."):
                        info = get_folder_retention_info(d, default_days=20)
                        info["channel_id"] = ch.name
                        items.append(info)
    return {
        "success": True,
        "policy": "20 Günlük Saklama Politikası (TTL = 20 gün)",
        "total_folders": len(items),
        "folders": items
    }

