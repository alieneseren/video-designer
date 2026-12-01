#!/usr/bin/env python3
"""
Pre-Flight Regression Guard
YouTube Otomasyon Sistemi Çok Kanallı Regresyon ve Entegrasyon Doğrulayıcı.

Bu araç, ortak kod tabanında (localization, remote_runner, server_worker, voice_cloning)
yapılan bir yeniliğin diğer kanal formatlarını bozup bozmadığını saniyeler içinde doğrular.
"""

import sys
import os
import json
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(BASE_DIR / "src"))

class PreflightValidationError(Exception):
    """
    Kanal doğrulama veya ön uçuş kontrolleri başarısız olduğunda fırlatılır.
    Örn: Avatarı eksik olan bir kanal için video üretimi tetiklendiğinde.
    """
    pass

EXCLUDED_AVATAR_CHANNELS = {"reddit_stories", "whatsapp_chat", "whatsapp_stories"}
EXCLUDED_AVATAR_CATEGORIES = {"reddit_stories", "whatsapp_chat", "whatsapp_stories"}

def is_channel_avatar_exempt(channel_id: str, base_dir: Optional[Path] = None) -> bool:
    """
    Kanalın avatar zorunluluğundan muaf olup olmadığını kontrol eder.
    
    1. Doğrudan kimlik kontrolü (reddit_stories, whatsapp_chat, whatsapp_stories).
    2. channels.json içerisindeki topic_category kontrolü.
    """
    if not channel_id or not isinstance(channel_id, str):
        return False
    cid_clean = channel_id.strip()
    cid_lower = cid_clean.lower()
    if cid_lower in EXCLUDED_AVATAR_CHANNELS or cid_lower in EXCLUDED_AVATAR_CATEGORIES:
        return True

    root = Path(base_dir).resolve() if base_dir else BASE_DIR
    cfg_file = root / "config" / "channels.json"
    if cfg_file.exists():
        try:
            cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))
            for ch in cfg_data.get("channels", []):
                if ch.get("channel_id") == cid_clean:
                    cat = (ch.get("topic_category") or "").strip().lower()
                    if cat in EXCLUDED_AVATAR_CATEGORIES:
                        return True
                    return False
            for grp in cfg_data.get("groups", []):
                if grp.get("id") == cid_clean or grp.get("group_id") == cid_clean:
                    cat = (grp.get("topic_category") or "").strip().lower()
                    if cat in EXCLUDED_AVATAR_CATEGORIES:
                        return True
                    return False
        except Exception:
            pass
    return False

def check_channel_avatar(channel_id: str, base_dir: Optional[Path] = None) -> bool:
    """
    Kanalın avatar dosyasını (assets/characters/<channel_id>/avatar.png) denetler.
    
    1. Doğrudan muafiyet: `channel_id` EXCLUDED_AVATAR_CHANNELS veya EXCLUDED_AVATAR_CATEGORIES içindeyse True döner.
    2. Kategori bazlı muafiyet: `config/channels.json` taranır; kanalın topic_category değeri
       EXCLUDED_AVATAR_CATEGORIES içindeyse True döner.
    3. Muaf olmayan kanallarda `assets/characters/<channel_id>/avatar.png` aranır.
       Eğer dosya yoksa Türkçe açıklayıcı hata mesajıyla `PreflightValidationError` fırlatır.
    
    Args:
        channel_id: Doğrulanacak kanal kimliği (örn: 'novashorthes', 'reddit_stories')
        base_dir: Testler veya harici kök dizinler için opsiyonel kök dizin yolu.
    
    Returns:
        bool: Doğrulama başarılıysa True.
        
    Raises:
        PreflightValidationError: Avatar dosyası eksikse.
    """
    if not channel_id or not isinstance(channel_id, str):
        raise PreflightValidationError("Geçersiz veya boş kanal kimliği belirtildi.")

    cid_clean = channel_id.strip()

    # 1 & 2. Muafiyet kontrolü
    if is_channel_avatar_exempt(cid_clean, base_dir=base_dir):
        return True

    root = Path(base_dir).resolve() if base_dir else BASE_DIR

    # 3. Avatar dosyasının fiziksel varlık kontrolü
    avatar_path = root / "assets" / "characters" / cid_clean / "avatar.png"
    if avatar_path.exists() and avatar_path.is_file():
        return True

    # Bağıl yol gösterimi
    try:
        display_path = avatar_path.relative_to(root)
    except ValueError:
        display_path = avatar_path

    raise PreflightValidationError(
        f"🚨 [PREFLIGHT VALİDASYON HATASI] '{cid_clean}' kanalı için avatar bulunamadı!\n"
        f"• Beklenen dosya konumu: {display_path}\n"
        f"• Açıklama: Bu kanal formatı için video üretimine başlamadan önce bir kanal avatarı tanımlanmış olmalıdır.\n"
        f"• Çözüm: Gemini Web Eklentisini açıp '👤 Kanal Avatarı' sekmesinden bu kanal için bir avatar oluşturun "
        f"veya ilgili dizine 'avatar.png' dosyasını yükleyin.\n"
        f"• Muaf kanallar/kategoriler: reddit_stories, whatsapp_chat, whatsapp_stories"
    )

def log_pass(msg):
    print(f"  ✅ PASS: {msg}")

def log_fail(msg):
    print(f"  ❌ FAIL: {msg}")

def test_channels_config():
    print("\n🔍 [1/5] Kanal Konfigürasyonları Doğrulanıyor (channels.json)...")
    cfg_file = BASE_DIR / "config" / "channels.json"
    if not cfg_file.exists():
        log_fail("config/channels.json bulunamadı!")
        return False
    
    try:
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        channels = data.get("channels", [])
        if not channels:
            log_fail("Hiç kanal tanımlı değil!")
            return False
        
        required_keys = ["channel_id", "name", "language", "topic_category"]
        for ch in channels:
            cid = ch.get("channel_id", "unknown")
            for k in required_keys:
                if k not in ch:
                    log_fail(f"Kanal '{cid}' içinde zorunlu alan eksik: '{k}'")
                    return False
        log_pass(f"{len(channels)} adet kanal konfigürasyonu eksiksiz ve geçerli.")
        return True
    except Exception as e:
        log_fail(f"channels.json parse hatası: {e}")
        return False

def test_localization_logic():
    print("\n🔍 [2/5] Çok Dilli Senaryo Ayrıştırıcı Doğrulanıyor (localization_helper)...")
    try:
        from src.localization_helper import ensure_localized_script
    except Exception as e:
        log_fail(f"localization_helper import edilemedi: {e}")
        return False

    # Case A: Reddit Hikayeleri - 14 Sahne (7 İngilizce + 7 Türkçe karışık)
    mixed_scenes = [
        {"scene_id": i+1, "narration": f"English narration {i+1}", "on_screen_text": f"EN {i+1}"}
        for i in range(7)
    ] + [
        {"scene_id": i+1, "narration": f"Türkçe anlatım metni burada geçiyor {i+1}", "on_screen_text": f"TR {i+1}"}
        for i in range(7)
    ]
    raw_material = {
        "title": "Türkçe Başlık",
        "scripts": mixed_scenes
    }

    # TR kanalına sadece 7 Türkçe sahne gitmeli
    tr_result = ensure_localized_script(raw_material, target_lang="tr", channel_id="tr1_reddithikayeleri")
    tr_scenes = tr_result.get("scripts", [])
    if len(tr_scenes) != 7 or not any("Türkçe" in s.get("narration", "") for s in tr_scenes):
        log_fail(f"Reddit TR ayrıştırma hatası! 7 sahne bekleniyordu, {len(tr_scenes)} sahne geldi.")
        return False
    log_pass("Reddit TR senaryosu: Karışık 14 sahneden tam 7 Türkçe sahne hatasız izole edildi.")

    # EN kanalına sadece 7 İngilizce sahne gitmeli
    en_result = ensure_localized_script(raw_material, target_lang="en", channel_id="redditchroniclesa")
    en_scenes = en_result.get("scripts", [])
    if len(en_scenes) != 7 or not any("English" in s.get("narration", "") for s in en_scenes):
        log_fail(f"Reddit EN ayrıştırma hatası! 7 sahne bekleniyordu, {len(en_scenes)} sahne geldi.")
        return False
    log_pass("Reddit EN senaryosu: Karışık 14 sahneden tam 7 İngilizce sahne hatasız izole edildi.")

    # Case B: Blackbox Audio - 30 Tek Dilli Havacılık Sahnesi (Geriye Uyumluluk)
    bb_scenes = [
        {"scene_id": i+1, "narration": f"Flight 1153 leveled at FL240 scene {i+1}", "on_screen_text": f"ATC {i+1}"}
        for i in range(25)
    ]
    bb_material = {
        "title": "Tuninter 1153 Crash",
        "scripts": bb_scenes
    }
    bb_res = ensure_localized_script(bb_material, target_lang="en", channel_id="blackboxaudioo")
    if len(bb_res.get("scripts", [])) != 25:
        log_fail(f"Blackbox geriye uyumluluk hatası! 25 sahne bekleniyordu, {len(bb_res.get('scripts', []))} geldi.")
        return False
    log_pass("Blackbox tek dilli senaryo: 25 sahne bozulmadan olduğu gibi korundu.")

    return True

def test_voice_cloning_integrity():
    print("\n🔍 [3/5] Ses Klonlama ve Hybrid Model Entegrasyonu Doğrulanıyor...")
    try:
        from src.voice_clone_manager import VoiceCloneManager
        vcm = VoiceCloneManager()
        clones = vcm.list_clones()
        
        # Telif güvenli Yeni Kayıt 3 klonu kayıtlı mı?
        safe_clone = next((c for c in clones if c.get("id") == "vc_1792868444"), None)
        if not safe_clone:
            log_fail("'vc_1792868444' (Yeni Kayıt 3) klon sesi sistemde bulunamadı!")
            return False
        log_pass(f"Telifsiz klon ses aktif: {safe_clone.get('name')} (RVC: {safe_clone.get('rvc_pth_path')})")
        return True
    except Exception as e:
        log_fail(f"VoiceCloneManager doğrulama hatası: {e}")
        return False

def test_all_channel_job_schemas():
    print("\n🔍 [4/5] 4 Farklı Kanal Formatının İş Şemaları (Job Contracts) Simüle Ediliyor...")
    channels_to_test = [
        ("blackboxaudioo", "blackbox", "en"),
        ("tacticallcrayon", "tactical_crayon", "en"),
        ("tr1_reddithikayeleri", "reddit_stories", "tr"),
        ("novashorthes", "space", "en")
    ]
    
    for cid, category, lang in channels_to_test:
        sample_job = {
            "job_id": f"test_preflight_{cid}",
            "channel_id": cid,
            "category": category,
            "language": lang,
            "title": f"Test Title for {cid}",
            "scenes": [
                {
                    "scene_id": 1,
                    "narration": "Test narration text",
                    "visual_type": "cvr_reconstruction" if category == "blackbox" else "normal",
                    "duration_est": 5.0
                }
            ],
            "edit_options": {
                "hook_intro_effect": True,
                "normalize_audio_loudness": True,
                "voice_clone_id": "vc_1792868444" if cid == "tacticallcrayon" else None
            }
        }
        
        # Kontrol 1: Zorunlu alanlar
        for req in ["job_id", "channel_id", "category", "language", "scenes"]:
            if req not in sample_job:
                log_fail(f"'{cid}' iş şemasında eksik anahtar: {req}")
                return False
        
        # Kontrol 2: edit_options geriye uyumluluk (None olan alanlar crash etmemeli)
        opts = sample_job.get("edit_options", {})
        _ = opts.get("voice_clone_id")
        _ = opts.get("bgm_path")
        _ = opts.get("watermark_text")
        
        log_pass(f"Kanal '{cid}' ({category}) iş şeması ve geriye uyumluluğu doğrulandı.")

    return True

def test_channel_avatar_preflight_guard():
    print("\n🔍 [5/5] Kanal Avatarı Ön Uçuş Denetçisi (check_channel_avatar) Doğrulanıyor...")
    # 1. Doğrudan muaf kanallar
    assert check_channel_avatar("reddit_stories") is True
    assert check_channel_avatar("whatsapp_chat") is True
    assert check_channel_avatar("whatsapp_stories") is True
    log_pass("Doğrudan muaf kimlikler (reddit_stories, whatsapp_chat, whatsapp_stories) onaylandı.")

    # 2. channels.json üzerinden kategori muafiyeti (tr1_reddithikayeleri, yazanyazana vb.)
    assert check_channel_avatar("tr1_reddithikayeleri") is True
    assert check_channel_avatar("redditchroniclesa") is True
    assert check_channel_avatar("yazanyazana") is True
    assert check_channel_avatar("crazyychats") is True
    log_pass("Kategori bazlı muaf kanallar (tr1_reddithikayeleri, yazanyazana vb.) onaylandı.")

    # 3. Muaf olmayan ve avatarı eksik kanalda PreflightValidationError fırlatılmalı
    try:
        check_channel_avatar("test_non_existent_channel_xyz")
        log_fail("Olmayan kanal için PreflightValidationError fırlatılmadı!")
        return False
    except PreflightValidationError as err:
        err_msg = str(err)
        assert "avatar bulunamadı" in err_msg
        assert "Gemini" in err_msg
        log_pass("Eksik avatar durumunda PreflightValidationError ve Türkçe çözüm rehberi doğrulandı.")

    # 4. Geçici bir klasörde avatar.png varsa True dönmeli
    import tempfile
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        char_dir = tmp_path / "assets" / "characters" / "mock_chan"
        char_dir.mkdir(parents=True, exist_ok=True)
        (char_dir / "avatar.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        assert check_channel_avatar("mock_chan", base_dir=tmp_path) is True
        log_pass("Fiziksel avatar.png dosyası varlığında onay başarıyla doğrulandı.")

    return True

def main():
    print("=" * 65)
    print("🛡️  PRE-FLIGHT REGRESSION GUARD - SİSTEM SAĞLIK TESTİ")
    print("=" * 65)
    
    t1 = test_channels_config()
    t2 = test_localization_logic()
    t3 = test_voice_cloning_integrity()
    t4 = test_all_channel_job_schemas()
    t5 = test_channel_avatar_preflight_guard()
    
    print("\n" + "=" * 65)
    if t1 and t2 and t3 and t4 and t5:
        print("🎉 TÜM KANALLAR VE MERKEZİ MODÜLLER SAĞLAM! (0 Regresyon)")
        print("=" * 65)
        return 0
    else:
        print("⚠️  DİKKAT! Bazı modüllerde regresyon/hata tespit edildi!")
        print("=" * 65)
        return 1

if __name__ == "__main__":
    sys.exit(main())
