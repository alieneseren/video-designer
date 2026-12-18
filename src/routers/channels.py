"""
Channels and Channel Groups router.
"""
import io
import re
import json
import base64
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException, Body
from fastapi.responses import FileResponse
from pydantic import BaseModel
from PIL import Image

from channel_manager import ChannelManager
from models.channel import ChannelSchema, ToggleSchema, SocialSchema, GroupSchema
from preflight_guard import is_channel_avatar_exempt, EXCLUDED_AVATAR_CHANNELS, EXCLUDED_AVATAR_CATEGORIES

router = APIRouter(tags=["Channels"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CHANNEL_ID_REGEX = re.compile(r"^[a-zA-Z0-9_-]+$")


class AvatarUploadSchema(BaseModel):
    image_base64: str
    metadata: Optional[dict] = None


def validate_channel_id(channel_id: str) -> str:
    """Kanal kimliğini format ve path traversal açıklarına karşı doğrular."""
    if not channel_id or not isinstance(channel_id, str):
        raise HTTPException(status_code=400, detail="Geçersiz veya boş kanal kimliği.")
    cid = channel_id.strip()
    if not CHANNEL_ID_REGEX.match(cid):
        raise HTTPException(
            status_code=400,
            detail="Geçersiz kanal kimliği formatı. Sadece alfanümerik, alt çizgi ve tire karakterlerine izin verilir."
        )
    return cid


def get_channel_or_404(channel_id: str, mgr: Optional[ChannelManager] = None):
    """Kanal veya grup varlığını denetler; sistemde yoksa 404 fırlatır."""
    if mgr is None:
        mgr = ChannelManager()
    ch = mgr.get_channel(channel_id)
    if ch:
        return ch
    for g in mgr.all_groups():
        if g.get("id") == channel_id or g.get("group_id") == channel_id:
            return g
    if channel_id in EXCLUDED_AVATAR_CHANNELS or channel_id in EXCLUDED_AVATAR_CATEGORIES:
        return {"channel_id": channel_id, "name": channel_id, "topic_category": channel_id}
    raise HTTPException(status_code=404, detail="Kanal veya grup bulunamadı.")


def get_avatar_info(channel_id: str, base_dir: Optional[Path] = None) -> dict:
    """Kanalın avatar durumunu, muafiyetini ve dosya yollarını döner."""
    root = base_dir or BASE_DIR
    char_dir = root / "assets" / "characters" / channel_id
    avatar_file = char_dir / "avatar.png"
    meta_file = char_dir / "avatar_metadata.json"

    is_exempt = is_channel_avatar_exempt(channel_id, base_dir=root)
    has_avatar = avatar_file.exists() and avatar_file.is_file()

    metadata = None
    if meta_file.exists():
        try:
            metadata = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            metadata = None

    return {
        "channel_id": channel_id,
        "is_exempt": is_exempt,
        "avatar_exempt": is_exempt,
        "has_avatar": has_avatar,
        "avatar_ready": is_exempt or has_avatar,
        "avatar_url": f"/api/channels/{channel_id}/avatar" if has_avatar else None,
        "avatar_path": f"assets/characters/{channel_id}/avatar.png" if has_avatar else None,
        "metadata": metadata
    }


@router.get("/api/channels")
def get_channels():
    channels = ChannelManager().all_channels()
    for ch in channels:
        cid = ch.get("channel_id")
        if cid:
            info = get_avatar_info(cid)
            ch["is_exempt"] = info["is_exempt"]
            ch["avatar_exempt"] = info["avatar_exempt"]
            ch["has_avatar"] = info["has_avatar"]
            ch["avatar_ready"] = info["avatar_ready"]
            ch["avatar_url"] = info["avatar_url"]
            ch["has_custom_style"] = bool(ch.get("code_video_style"))
    return channels


@router.get("/api/channels/{channel_id}/code-style")
def get_channel_code_style(channel_id: str):
    """Kanalın Gemini sohbetiyle belirlenmiş özel Kodla Video stil profilini döner."""
    cid = validate_channel_id(channel_id)
    mgr = ChannelManager()
    get_channel_or_404(cid, mgr=mgr)
    style = mgr.get_code_video_style(cid)
    return {
        "channel_id": cid,
        "has_custom_style": bool(style),
        "code_video_style": style,
    }


@router.put("/api/channels/{channel_id}/code-style")
def update_channel_code_style(channel_id: str, payload: Dict[str, Any] = Body(...)):
    """Kanalın özel Kodla Video stil profilini kaydeder / günceller."""
    cid = validate_channel_id(channel_id)
    mgr = ChannelManager()
    if not mgr.get_channel(cid):
        raise HTTPException(status_code=404, detail="Kanal bulunamadı.")
    raw_style = payload.get("code_video_style") or payload.get("style") or payload
    try:
        saved = mgr.update_code_video_style(cid, raw_style)
        return {
            "success": True,
            "channel_id": cid,
            "has_custom_style": True,
            "code_video_style": saved,
        }
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@router.delete("/api/channels/{channel_id}/code-style")
def delete_channel_code_style(channel_id: str):
    """Kanalın özel Kodla Video stil profilini sıfırlar."""
    cid = validate_channel_id(channel_id)
    mgr = ChannelManager()
    if not mgr.get_channel(cid):
        raise HTTPException(status_code=404, detail="Kanal bulunamadı.")
    deleted = mgr.delete_code_video_style(cid)
    return {"success": True, "channel_id": cid, "deleted": deleted}


@router.get("/api/channels/{channel_id}/avatar-status")
def get_channel_avatar_status(channel_id: str):
    """
    Kanalın avatar durumunu döner.
    Eklenti ve Dashboard için avatar_ready, is_exempt ve has_avatar bilgilerini içerir.
    """
    cid = validate_channel_id(channel_id)
    get_channel_or_404(cid)
    return get_avatar_info(cid)


@router.get("/api/channels/{channel_id}/avatar")
def get_channel_avatar_image(channel_id: str):
    """Kanalın avatar PNG görselini FileResponse olarak döner."""
    cid = validate_channel_id(channel_id)
    avatar_file = BASE_DIR / "assets" / "characters" / cid / "avatar.png"
    if not avatar_file.exists() or not avatar_file.is_file():
        raise HTTPException(status_code=404, detail="Kanal için avatar görseli bulunamadı.")
    return FileResponse(str(avatar_file), media_type="image/png")


@router.post("/api/channels/{channel_id}/avatar")
def upload_channel_avatar(channel_id: str, payload: AvatarUploadSchema):
    """
    Gemini Eklentisinden gelen base64 avatar görselini kaydeder.
    Görsel Pillow ile doğrulanıp assets/characters/<channel_id>/avatar.png olarak kaydedilir.
    """
    cid = validate_channel_id(channel_id)
    get_channel_or_404(cid)

    raw_b64 = (payload.image_base64 or "").strip()
    if not raw_b64:
        raise HTTPException(status_code=400, detail="Boş görsel verisi gönderildi.")

    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1].strip()

    try:
        decoded_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Geçersiz Base64 verisi: {e}")

    try:
        img_check = Image.open(io.BytesIO(decoded_bytes))
        img_check.verify()
        img = Image.open(io.BytesIO(decoded_bytes))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Geçersiz görsel formatı: {e}")

    char_dir = BASE_DIR / "assets" / "characters" / cid
    char_dir.mkdir(parents=True, exist_ok=True)
    avatar_file = char_dir / "avatar.png"
    img.save(str(avatar_file), format="PNG")

    meta_file = char_dir / "avatar_metadata.json"
    meta_data = dict(payload.metadata or {})
    meta_data["channel_id"] = cid
    meta_data.setdefault("saved_at", datetime.now().isoformat())
    meta_file.write_text(json.dumps(meta_data, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "success": True,
        "channel_id": cid,
        "path": f"assets/characters/{cid}/avatar.png",
        "avatar_url": f"/api/channels/{cid}/avatar"
    }


@router.post("/api/channels")
def add_channel(channel: ChannelSchema):
    try:
        mgr = ChannelManager()
        created = mgr.add_channel(
            channel_id=channel.channel_id,
            name=channel.name,
            language=channel.language,
            topic_category=channel.topic_category,
            custom_topics=channel.custom_topics,
            schedule_hour=channel.schedule_hour,
            active=channel.active,
            shorts_mode=channel.shorts_mode,
            transition=channel.transition,
            edit_options=channel.edit_options,
            voice_clone_id=channel.voice_clone_id,
            instagram=bool(channel.instagram),
            instagram_username=channel.instagram_username,
            instagram_user_id=channel.instagram_user_id,
            youtube_handle=channel.youtube_handle,
            youtube_url=channel.youtube_url,
        )
        out_dir = mgr.ensure_channel_output_dirs(channel.channel_id)
        return {**created, "output_dir": str(out_dir)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/channels/{channel_id}/toggle")
def toggle_channel(channel_id: str, payload: ToggleSchema):
    mgr = ChannelManager()
    if not mgr.get_channel(channel_id):
        raise HTTPException(status_code=404, detail="Kanal bulunamadı.")
    mgr.set_active(channel_id, payload.active)
    return {"success": True, "active": payload.active}


@router.put("/api/channels/{channel_id}/social")
def toggle_channel_social(channel_id: str, payload: SocialSchema):
    mgr = ChannelManager()
    channel = mgr.get_channel(channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Kanal bulunamadı.")
    
    if payload.instagram is not None:
        channel["instagram"] = payload.instagram
    if payload.instagram_username is not None:
        channel["instagram_username"] = payload.instagram_username.strip().lstrip("@")
    if payload.tiktok is not None:
        channel["tiktok"] = payload.tiktok
        
    mgr._save()
    return {
        "success": True,
        "channel_id": channel_id,
        "instagram": channel.get("instagram", False),
        "instagram_username": channel.get("instagram_username", ""),
        "instagram_user_id": channel.get("instagram_user_id", ""),
        "tiktok": channel.get("tiktok", False)
    }


@router.put("/api/channels/{channel_id}")
def update_channel(channel_id: str, channel: ChannelSchema):
    mgr = ChannelManager()
    existing = mgr.get_channel(channel_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Kanal bulunamadı.")
    return mgr.add_channel(
        channel_id=channel.channel_id,
        name=channel.name,
        language=channel.language,
        topic_category=channel.topic_category,
        custom_topics=channel.custom_topics,
        schedule_hour=channel.schedule_hour,
        active=channel.active,
        shorts_mode=channel.shorts_mode,
        transition=channel.transition,
        edit_options=channel.edit_options,
        voice_clone_id=channel.voice_clone_id,
        instagram=channel.instagram if channel.instagram is not None else existing.get("instagram", False),
        instagram_username=channel.instagram_username,
        instagram_user_id=channel.instagram_user_id,
    )


@router.delete("/api/channels/{channel_id}")
def delete_channel(channel_id: str):
    mgr = ChannelManager()
    if not mgr.get_channel(channel_id):
        raise HTTPException(status_code=404, detail="Kanal bulunamadı.")
    mgr.remove_channel(channel_id)
    return {"success": True}


@router.get("/api/groups")
def get_groups():
    mgr = ChannelManager()
    groups = mgr.all_groups()
    res = []
    for g in groups:
        member_channels = []
        for cid in g.get("channel_ids", []):
            ch = mgr.get_channel(cid)
            if ch:
                member_channels.append({
                    "channel_id": ch["channel_id"],
                    "name": ch["name"],
                    "language": ch["language"],
                    "topic_category": ch["topic_category"],
                    "active": ch.get("active", True),
                })
        res.append({
            **g,
            "channels": member_channels,
            "languages": list({ch["language"] for ch in member_channels}),
        })
    return res


@router.post("/api/groups")
def create_group(payload: GroupSchema):
    mgr = ChannelManager()
    try:
        group = mgr.add_group(
            name=payload.name,
            topic_category=payload.topic_category,
            channel_ids=payload.channel_ids,
            reddit_avatar_path=payload.reddit_avatar_path,
            reddit_username=payload.reddit_username,
        )
        return {"success": True, "group": group}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/groups/{group_id}")
def update_group(group_id: str, payload: GroupSchema):
    mgr = ChannelManager()
    try:
        group = mgr.update_group(
            group_id=group_id,
            name=payload.name,
            channel_ids=payload.channel_ids,
            reddit_avatar_path=payload.reddit_avatar_path,
            reddit_username=payload.reddit_username,
        )
        return {"success": True, "group": group}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/groups/{group_id}")
def delete_group(group_id: str):
    mgr = ChannelManager()
    mgr.delete_group(group_id)
    return {"success": True}


@router.get("/api/channels-and-groups")
def get_channels_and_groups():
    """
    Eklenti ve Dashboard için birleşik liste.
    Gruplara dahil olan münferit kanallar gizlenir, sadece Gruplar ve Bağımsız Kanallar listelenir.
    Kanal ve grupların içerik planı ve kalan üretilmemiş konu sayıları da eklenir.
    """
    from pathlib import Path
    from content_planner import ContentPlanner
    from settings_manager import SettingsManager

    settings_mgr = SettingsManager()
    output_dir = settings_mgr.get("output_dir", "output")
    mgr = ChannelManager()
    all_chans = mgr.all_channels()
    groups = mgr.all_groups()
    grouped_ids = mgr.get_grouped_channel_ids()

    items = []
    # 1. Grupları ekle
    for g in groups:
        member_channels = [mgr.get_channel(cid) for cid in g.get("channel_ids", []) if mgr.get_channel(cid)]
        langs = [ch["language"] for ch in member_channels]
        lang_str = "/".join(langs).upper() if langs else ""
        grp_dir = Path(output_dir) / "groups" / g["id"]
        grp_rows = []
        try:
            grp_planner = ContentPlanner(grp_dir)
            grp_rows = grp_planner.get_plan()
        except Exception:
            pass
        grp_unproduced = sum(1 for r in grp_rows if r.get("uretildi") != "Evet")
        has_plan = len(grp_rows) > 0

        grp_style = next(
            (m.get("code_video_style") for m in member_channels if isinstance(m.get("code_video_style"), dict)),
            None,
        )
        items.append({
            "type": "group",
            "id": g["id"],
            "group_id": g["id"],
            "name": f"👥 [Grup] {g['name']} ({lang_str})",
            "raw_name": g["name"],
            "topic_category": g["topic_category"],
            "channel_ids": g.get("channel_ids", []),
            "language": langs[0] if langs else "tr",
            "languages": langs,
            "shorts_mode": any(ch.get("shorts_mode", False) for ch in member_channels) if member_channels else True,
            "has_plan": has_plan,
            "unproduced_count": grp_unproduced,
            "total_plan_count": len(grp_rows),
            "is_exempt": True,
            "avatar_exempt": True,
            "has_avatar": True,
            "avatar_ready": True,
            "avatar_url": None,
            "has_custom_style": bool(grp_style),
            "code_video_style": grp_style,
        })

    # 2. Yalnızca bağımsız (gruba dahil olmayan) kanalları ekle
    for ch in all_chans:
        if ch["channel_id"] not in grouped_ids:
            ch_dir = Path(output_dir) / ch["channel_id"]
            ch_rows = []
            try:
                ch_planner = ContentPlanner(ch_dir)
                ch_rows = ch_planner.get_plan()
            except Exception:
                pass
            ch_unproduced = sum(1 for r in ch_rows if r.get("uretildi") != "Evet")
            has_plan = len(ch_rows) > 0

            info = get_avatar_info(ch["channel_id"])
            sp_host = ((ch.get("story_profile") or {}).get("host") or {}) if ch.get("story_profile") else {}
            items.append({
                "type": "channel",
                "id": ch["channel_id"],
                "channel_id": ch["channel_id"],
                "name": f"{ch['name']} ({ch.get('language', 'en').upper()})",
                "raw_name": ch["name"],
                "youtube_handle": ch.get("youtube_handle", ""),
                "youtube_url": ch.get("youtube_url", ""),
                "story_host": {
                    "name": sp_host.get("name"),
                    "species": sp_host.get("species"),
                    "persona_style": sp_host.get("persona_style"),
                    "persona_prompt": sp_host.get("persona_prompt"),
                } if sp_host else None,
                "topic_category": ch.get("topic_category", "space"),
                "channel_ids": [ch["channel_id"]],
                "language": ch.get("language", "en"),
                "languages": [ch.get("language", "en")],
                "shorts_mode": ch.get("shorts_mode", False),
                "has_plan": has_plan,
                "unproduced_count": ch_unproduced,
                "total_plan_count": len(ch_rows),
                "is_exempt": info["is_exempt"],
                "avatar_exempt": info["avatar_exempt"],
                "has_avatar": info["has_avatar"],
                "avatar_ready": info["avatar_ready"],
                "avatar_url": info["avatar_url"],
                "has_custom_style": bool(ch.get("code_video_style")),
                "code_video_style": ch.get("code_video_style") if isinstance(ch.get("code_video_style"), dict) else None,
            })

    return items
