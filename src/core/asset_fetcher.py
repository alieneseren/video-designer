"""
core/asset_fetcher.py
=====================
Çoklu Sorgu Genişletmesi & Minimum İndirme Kotası Motoru.
(Multi-Query Expansion & Minimum Asset Quota Engine)

Amaç:
- Aday Havuzu Kıtlığı (Fetch Starvation) ve 3 Görselli Sonsuz Döngü hatasını
  ortadan kaldırmak için arama motorunu çoklu-sorgu ile zenginleştirir.
- Her video için tek bir sorguyla yetinmeyip en az 5-10 farklı aksiyon varyasyonu üretir.
- MediaWiki API'sine uygun unquoted ve aşamalı anahtar kelime gevşetmesi (term relaxation)
  ile yüksek aday getirisi sağlar.
- İndirilen her adayı SigLIP / CLIP vizyon motoruyla denetler (Quality Gate).
- Minimum havuz kotası (min_unique_assets = 15) dolana kadar arama ve doğrulamaya devam eder.
- Tekrarları (MD5 hash + URL tracking) engeller.
"""

from __future__ import annotations

import re
import os
import time
import shutil
import logging
import urllib.parse
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Union, Iterable
from PIL import Image, ImageEnhance, ImageFilter

import requests

try:
    from core.query_builder import query_builder, QueryBuilder
except ImportError:
    try:
        from src.core.query_builder import query_builder, QueryBuilder
    except ImportError:
        query_builder = None
        QueryBuilder = None

try:
    from core.asset_validator import asset_validator, AssetValidator
except ImportError:
    try:
        from src.core.asset_validator import asset_validator, AssetValidator
    except ImportError:
        asset_validator = None
        AssetValidator = None

logger = logging.getLogger("AssetFetcher")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

WIKIMEDIA_USER_AGENT = "YouTubeAutomatedSportsVideoEngine/2.2 (contact: admin@basketballshows.internal)"
COMMERCIAL_STOCK_DOMAINS = [
    "gettyimages", "istockphoto", "shutterstock", "alamy",
    "dreamstime", "depositphotos", "stock.adobe", "123rf",
    "vectorstock", "bigstockphoto", "canstockphoto", "imagebank",
    "watermark", "stockphoto", "gty.im", "gty", "wireimage"
]

BROWSER_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

def get_pixabay_key() -> str:
    """Aktif Pixabay API anahtarını ortam değişkeni veya SettingsManager'dan alır."""
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        try:
            from settings_manager import SettingsManager
            sm = SettingsManager()
            val = sm.get("pixabay_api_key")
            if val and str(val).strip():
                api_key = str(val).strip()
        except Exception:
            pass
    return api_key

# Spor dışı, kara liste veya alakasız etiketler (Query-aware koruma ile aktif sorguyu asla sansürlemez)
BLACK_LISTED_TERMS = [
    "offensive lineman", "lineman", "football", "nfl", "soccer", "baseball",
    "hockey", "rugby", "helmet", "tennis", "golf", "bengals", "panthers",
    "logo", "signature", "sig.", "icon", "symbol", "diagram", "robinho",
    "brazil", "world cup", "fifa", "military", "atsugi", "signing",
    "rural", "backyard", "driveway", "cargo", "pink_house", "house", "playground",
    "drawing", "clipart", "illustration", "cartoon", "vector",
    "anime", "manga", "comic", "boalls", "tiktok", "emoji",
    "trading card", "trading_card", "cardboard", "rookie card", "fleer", "nbahoops", "collectible",
    "mockup", "frame", "framed poster", "wall art", "ncaa", "kansas", "jayhawks",
    # Bilet, Belge, Diyagram ve Boş Salon Sızıntıları
    "ticket", "stub", "ticket stub", "ticket_stub", "jumbotron", "scoreboard",
    "concession", "arena bar", "arena seats", "empty arena", "crowd in stands",
    "admission", "admission ticket", "receipt", "document",
    "box score", "box_score", "scorer's report", "official scorer", "scoresheet",
    "scale factor", "infographic", "earth-moon", "autograph",
]


def format_sports_image(src_path: Union[str, Path], dst_path: Union[str, Path], target_w: int = 1080, target_h: int = 1920) -> bool:
    """Görseli 9:16 dikey oranına akıllı crop edip sinematik kontrast/keskinlik ekler."""
    try:
        src_p = Path(src_path)
        dst_p = Path(dst_path)
        dst_p.parent.mkdir(parents=True, exist_ok=True)

        im = Image.open(src_p).convert("RGB")
        src_w, src_h = im.size
        src_ratio = src_w / src_h
        tgt_ratio = target_w / target_h

        if src_ratio > tgt_ratio:
            new_h = target_h
            new_w = int(new_h * src_ratio)
        else:
            new_w = target_w
            new_h = int(new_w / src_ratio)

        im = im.resize((new_w, new_h), Image.LANCZOS)
        left = (new_w - target_w) // 2
        top = (new_h - target_h) // 2
        im = im.crop((left, top, left + target_w, top + target_h))

        # Kontrast ve doygunluk
        enh = ImageEnhance.Contrast(im)
        im = enh.enhance(1.08)
        col = ImageEnhance.Color(im)
        im = col.enhance(1.05)

        im.save(dst_p, "JPEG", quality=95)
        return True
    except Exception as e:
        logger.warning(f"format_sports_image hatası ({src_path}): {e}")
        return False


class AssetFetcher:
    """
    Çoklu-sorgu genişletmesi ve deterministik kalite kapısı ile
    minimum 15-20 zengin NBA maç görseli toplayan otonom varlık motoru.
    """

    _ddg_cooldown_until: float = 0.0

    def __init__(self, validator: Optional[AssetValidator] = None, q_builder: Optional[QueryBuilder] = None):
        self.validator = validator or asset_validator or AssetValidator()
        self.q_builder = q_builder or query_builder or QueryBuilder()

    @staticmethod
    def _active_bad_words(query: str, base_bad: Iterable[str]) -> Set[str]:
        """Aktif sorgu kelimelerinin kara liste tarafından kendi kendini sansürlemesini önler."""
        q_low = (query or "").lower()
        q_tokens = set(re.findall(r"[a-z0-9]{3,}", q_low))
        active: Set[str] = set()
        for raw in base_bad:
            term = str(raw or "").strip().lower()
            if not term:
                continue
            norm = term.replace("_", " ").strip()
            if norm in q_low:
                continue
            term_tokens = re.findall(r"[a-z0-9]{3,}", norm)
            if term_tokens and all(tok in q_tokens for tok in term_tokens):
                continue
            active.add(term)
        return active

    @staticmethod
    def _matches_bad_term(text_low: str, bad_words: Set[str]) -> bool:
        for bad in bad_words:
            if len(bad) <= 4 and " " not in bad and "_" not in bad:
                if re.search(rf"\b{re.escape(bad)}\b", text_low):
                    return True
            elif bad in text_low:
                return True
        return False

    @staticmethod
    def clean_query_for_wikimedia(raw_query: str) -> List[str]:
        """
        MediaWiki API'sinin 0 sonuç dönmesini engelleyen temiz arama varyantları türetir.
        Karakter adını KESİNLİKLE korur; asla salt takım veya genel salon sorgusu üretmez.
        Kural 1: Negatif '-' kelimeler asla Wikimedia veya harici arama API'lerine gönderilmez.
        """
        # Negatif belirteçleri (-ticket, -stub vb.) arama sorgusundan tamamen ayıkla
        cleaned_base = re.sub(r'-\S+', '', raw_query).strip()
        cleaned_base = re.sub(r'\s+', ' ', cleaned_base)
        if not cleaned_base:
            cleaned_base = raw_query

        # Tırnaklı ana karakter(ler)i tespit et (örn: '"Hakeem Olajuwon"')
        quoted_entities = re.findall(r'"([^"]+)"', cleaned_base)
        unquoted_rest = re.sub(r'"[^"]+"', '', cleaned_base).strip()
        rest_words = [w for w in unquoted_rest.split() if w.strip()]

        variants: List[str] = [cleaned_base]

        if quoted_entities:
            main_ent = quoted_entities[0]
            # 1. Tırnaklı tam eşleşme varyantları
            if rest_words:
                variants.append(f'"{main_ent}" {" ".join(rest_words[:3])}')
                variants.append(f'"{main_ent}" {" ".join(rest_words[:2])}')
            variants.append(f'"{main_ent}" basketball')
            variants.append(f'"{main_ent}" NBA')

            # 2. MediaWiki esnek tam isim varyantları (Karakter adı daima korunur)
            if rest_words:
                variants.append(f"{main_ent} {' '.join(rest_words[:2])}")
            variants.append(f"{main_ent} basketball")
            variants.append(f"{main_ent} NBA")
        else:
            # Tırnak yoksa kelimelerden türet ama en az ilk 2 kelimeyi (oyuncu adı) zorunlu tut
            clean = re.sub(r'["\']', '', cleaned_base).strip()
            words = clean.split()
            variants.append(clean)
            if len(words) >= 2:
                player_base = f"{words[0]} {words[1]}"
                if len(words) > 3:
                    variants.append(f"{player_base} {' '.join(words[2:4])}")
                variants.append(f"{player_base} basketball")
                variants.append(f"{player_base} NBA")

        seen = set()
        out = []
        for v in variants:
            v_s = v.strip()
            if v_s and v_s.lower() not in seen:
                seen.add(v_s.lower())
                out.append(v_s)
        return out

    @classmethod
    def search_wikimedia_commons(cls, query: str, limit: int = 15, bad_keywords: Optional[List[str]] = None) -> List[str]:
        """Wikimedia Commons API üzerinden gerçek fotoğrafları arar ve sorgu eşleşmesine göre sıralar."""
        bad_words = cls._active_bad_words(query, list(bad_keywords or []) + BLACK_LISTED_TERMS)
        query_variants = cls.clean_query_for_wikimedia(query)
        q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", (query or "").lower()) if t not in {"nba", "photo", "game", "action", "1980s", "1990s"}]
        scored_urls: List[tuple] = []
        seen_urls: Set[str] = set()

        for q_try in query_variants:
            if len(scored_urls) >= limit * 2:
                break
            try:
                api_url = "https://commons.wikimedia.org/w/api.php"
                clean_terms = re.sub(r'["\'-]', ' ', q_try).strip()
                words_list = [w for w in clean_terms.split() if w.strip()]
                search_query = " ".join(words_list[:4]) if words_list else q_try

                params = {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": search_query,
                    "gsrnamespace": 6,
                    "gsrlimit": max(limit * 2, 20),
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime",
                    "format": "json"
                }
                headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
                resp = requests.get(api_url, params=params, headers=headers, timeout=8)
                if resp.status_code != 200:
                    continue

                try:
                    data = resp.json()
                except Exception:
                    continue

                pages = data.get("query", {}).get("pages", {})
                for _, pdata in pages.items():
                    title = str(pdata.get("title", "")).lower()
                    if cls._matches_bad_term(title, bad_words):
                        continue

                    infos = pdata.get("imageinfo", [])
                    if not infos:
                        continue
                    info = infos[0]
                    mime = str(info.get("mime", "")).lower()
                    if "pdf" in mime or "svg" in mime or "tiff" in mime:
                        continue
                    w_px = int(info.get("width") or 0)
                    h_px = int(info.get("height") or 0)
                    if (w_px and w_px < 320) or (h_px and h_px < 240):
                        continue

                    u = info.get("url")
                    if not u or u in seen_urls:
                        continue

                    u_lower = u.lower()
                    if cls._matches_bad_term(u_lower, bad_words):
                        continue

                    clean_u = u_lower.split("?")[0]
                    if clean_u.endswith((".jpg", ".jpeg", ".png", ".webp")):
                        seen_urls.add(u)
                        token_hits = sum(1 for tok in q_tokens if tok in title or tok in clean_u)
                        res_bonus = min(w_px, h_px) / 2000.0 if (w_px and h_px) else 0.0
                        scored_urls.append((token_hits + res_bonus, u))
            except Exception as e:
                logger.debug(f"Wikimedia sorgu uyarısı ('{q_try}'): {e}")

        scored_urls.sort(key=lambda item: item[0], reverse=True)
        return [u for _, u in scored_urls[:limit]]

    @classmethod
    def search_wikipedia_entity_images(cls, query: str, limit: int = 10, bad_keywords: Optional[List[str]] = None) -> List[str]:
        """Wikipedia madde sayfalarından doğrudan konunun yüksek çözünürlüklü ansiklopedik fotoğraflarını çeker."""
        bad_words = cls._active_bad_words(
            query,
            list(bad_keywords or [])
            + BLACK_LISTED_TERMS
            + [
                "commons-logo", "flag_of", "ambox", "wiki", "edit-clear", "question_book",
                "padlock", "crystal_clear", "red_pog", "green_check", "x_mark",
                "portal-puzzle", "nuvola", "oojs", "sound-icon", "speakerlink", "disambig",
            ],
        )
        clean_raw = re.sub(r'["\'()\[\],:;]', ' ', re.sub(r'-\S+', '', query or '')).strip()
        words = [w for w in clean_raw.split() if len(w) >= 2]
        if not words:
            return []

        q_candidates = [" ".join(words[:6])]
        if len(words) > 2:
            q_candidates.append(" ".join(words[:3]))
            q_candidates.append(" ".join(words[:2]))

        search_hits: List[str] = []
        seen_titles: Set[str] = set()
        wp_api = "https://en.wikipedia.org/w/api.php"
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}

        for sq in q_candidates:
            try:
                r_s = requests.get(
                    wp_api,
                    params={"action": "query", "list": "search", "srsearch": sq, "srlimit": 3, "format": "json"},
                    headers=headers,
                    timeout=8,
                )
                if r_s.status_code != 200:
                    continue
                hits = r_s.json().get("query", {}).get("search", [])
                for h in hits:
                    t = str(h.get("title") or "").strip()
                    if t and t not in seen_titles:
                        seen_titles.add(t)
                        search_hits.append(t)
                if search_hits:
                    break
            except Exception as e:
                logger.debug(f"Wikipedia arama uyarısı ('{sq}'): {e}")

        if not search_hits:
            return []

        q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", clean_raw.lower()) if t not in {"nba", "photo", "game", "action"}]
        scored: List[tuple] = []
        seen_urls: Set[str] = set()

        for rank_idx, art_title in enumerate(search_hits[:2]):
            try:
                r_img = requests.get(
                    wp_api,
                    params={
                        "action": "query",
                        "titles": art_title,
                        "generator": "images",
                        "gimlimit": 30,
                        "prop": "imageinfo",
                        "iiprop": "url|size|mime",
                        "format": "json",
                    },
                    headers=headers,
                    timeout=8,
                )
                if r_img.status_code != 200:
                    continue
                pages = r_img.json().get("query", {}).get("pages", {})
                for _, pdata in pages.items():
                    title_low = str(pdata.get("title", "")).lower()
                    if cls._matches_bad_term(title_low, bad_words):
                        continue
                    infos = pdata.get("imageinfo", [])
                    if not infos:
                        continue
                    info = infos[0]
                    mime = str(info.get("mime", "")).lower()
                    if any(bad_m in mime for bad_m in ("svg", "pdf", "tiff", "gif", "icon")):
                        continue
                    w_px = int(info.get("width") or 0)
                    h_px = int(info.get("height") or 0)
                    if w_px < 360 or h_px < 280:
                        continue
                    ratio = w_px / float(max(1, h_px))
                    if ratio > 3.2 or ratio < (1.0 / 3.2):
                        continue
                    u = info.get("url")
                    if not u or u in seen_urls:
                        continue
                    u_low = u.lower()
                    if any(dom in u_low for dom in COMMERCIAL_STOCK_DOMAINS):
                        continue
                    if cls._matches_bad_term(u_low, bad_words):
                        continue
                    clean_u = u_low.split("?")[0]
                    if not clean_u.endswith((".jpg", ".jpeg", ".png", ".webp")):
                        continue
                    seen_urls.add(u)
                    tok_score = sum(1 for tok in q_tokens if tok in title_low or tok in clean_u)
                    article_bonus = 1.5 if rank_idx == 0 else 0.5
                    res_bonus = min(w_px, h_px) / 2000.0
                    scored.append((tok_score + article_bonus + res_bonus, u))
            except Exception as e:
                logger.debug(f"Wikipedia görsel listesi uyarısı ('{art_title}'): {e}")

        scored.sort(key=lambda item: item[0], reverse=True)
        return [u for _, u in scored[:limit]]

    @classmethod
    def search_openverse_images(cls, query: str, limit: int = 8, bad_keywords: Optional[List[str]] = None) -> List[str]:
        """API anahtarsız Openverse CC görsel arşivinden temiz editoryal fotoğraf çeker."""
        bad_words = cls._active_bad_words(query, list(bad_keywords or []) + BLACK_LISTED_TERMS)
        clean_terms = re.sub(r'["\'()\[\],:;]', ' ', re.sub(r'-\S+', '', query or '')).strip()
        q_str = " ".join(clean_terms.split()[:5])
        if not q_str:
            return []

        q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", clean_terms.lower())]
        scored: List[tuple] = []
        seen_urls: Set[str] = set()

        try:
            resp = requests.get(
                "https://api.openverse.org/v1/images/",
                params={"q": q_str, "page_size": max(limit * 2, 16), "mature": "false"},
                headers={"User-Agent": WIKIMEDIA_USER_AGENT},
                timeout=8,
            )
            if resp.status_code != 200:
                return []
            results = resp.json().get("results", []) or []
            for item in results:
                u = item.get("url")
                if not u or u in seen_urls:
                    continue
                u_low = u.lower()
                clean_u = u_low.split("?")[0]
                if clean_u.endswith((".svg", ".gif", ".ico", ".pdf")):
                    continue
                if any(dom in u_low for dom in COMMERCIAL_STOCK_DOMAINS):
                    continue
                w_px = int(item.get("width") or 0)
                h_px = int(item.get("height") or 0)
                if (w_px and w_px < 360) or (h_px and h_px < 280):
                    continue

                title_txt = str(item.get("title") or "").lower()
                tags_txt = " ".join(
                    str(t.get("name", "") if isinstance(t, dict) else t).lower()
                    for t in (item.get("tags") or [])
                )
                combined_txt = f"{title_txt} {tags_txt} {u_low}"
                if cls._matches_bad_term(combined_txt, bad_words):
                    continue

                seen_urls.add(u)
                tok_score = sum(1 for tok in q_tokens if tok in combined_txt)
                res_bonus = (min(w_px, h_px) / 2000.0) if (w_px and h_px) else 0.0
                scored.append((tok_score + res_bonus, u))
        except Exception as e:
            logger.debug(f"Openverse arama uyarısı ('{q_str}'): {e}")

        scored.sort(key=lambda item: item[0], reverse=True)
        return [u for _, u in scored[:limit]]

    @classmethod
    def search_pixabay_photos(
        cls,
        query: str,
        limit: int = 5,
        required_tags: Optional[List[str]] = None,
        blocked_tags: Optional[List[str]] = None,
    ) -> List[str]:
        """Pixabay API üzerinden etiket kilitli stok fotoğraf arar."""
        api_key = get_pixabay_key()
        if not api_key:
            return []
        default_blocked = [
            "cartoon", "drawing", "illustration", "child", "yard", "kid",
            "dog", "puppy", "terrier", "cat", "kitten", "pet", "animal",
            "walkman", "cassette", "radio", "flower", "food", "cake", "coffee",
            "diagram", "chart",
        ]
        active_blocked = cls._active_bad_words(query, list(blocked_tags or []) + default_blocked)
        req_low = [rt.strip().lower() for rt in (required_tags or []) if rt and rt.strip()]
        try:
            clean_q = re.sub(r'["\']', '', query).strip()
            api_url = (
                f"https://pixabay.com/api/?key={api_key}"
                f"&q={urllib.parse.quote(clean_q)}"
                f"&image_type=photo&per_page=15&safesearch=true"
            )
            resp = requests.get(api_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
            if resp.status_code == 200:
                hits = resp.json().get("hits", [])
                urls = []
                for h in hits:
                    u = h.get("largeImageURL") or h.get("webformatURL")
                    tags = str(h.get("tags", "")).lower()
                    if cls._matches_bad_term(tags, active_blocked):
                        continue
                    if req_low and not any(rt in tags for rt in req_low):
                        continue
                    if u:
                        urls.append(u)
                        if len(urls) >= limit:
                            break
                return urls
        except Exception as e:
            logger.debug(f"Pixabay fotoğraf arama hatası: {e}")
        return []

    def search_duckduckgo_images(self, query: str, limit: int = 20) -> List[str]:
        """
        DuckDuckGo / DDGS API üzerinden doğrudan web editoryal maç fotoğraflarını çeker.
        RatelimitException (202) durumunda 120 saniyelik devre kesici (cooldown) uygular.
        """
        now = time.time()
        if now < type(self)._ddg_cooldown_until:
            return []

        bad_words = self._active_bad_words(
            query,
            [
                "ticket", "stub", "scoreboard", "jumbotron", "concession", "watermark",
                "gty.im", "gty", "anime", "manga", "cartoon", "comic", "boalls",
                "tiktok", "emoji", "trading card", "cardboard", "fleer", "nbahoops",
                "collectible", "mockup", "frame", "poster", "wall art", "ncaa",
                "kansas", "jayhawks", "rookie card", "rookie of the year",
                "box score", "scorer's report", "scale factor", "diagram",
            ],
        )

        urls: List[str] = []
        try:
            try:
                from ddgs import DDGS
            except ImportError:
                from duckduckgo_search import DDGS

            clean_q = query.strip()
            search_str = f"{clean_q} -ticket -stub -scoreboard -concession -getty -alamy -shutterstock -stock -gty"
            with DDGS() as ddgs:
                results = list(ddgs.images(search_str, max_results=max(limit * 2, 35)))
                for r in results:
                    img_url = r.get("image")
                    if not img_url:
                        continue
                    title = (r.get("title") or "").lower()
                    u_low = img_url.lower()

                    if any(sd in u_low for sd in COMMERCIAL_STOCK_DOMAINS):
                        continue
                    if self._matches_bad_term(f"{title} {u_low}", bad_words):
                        continue
                    if any(ext in u_low for ext in [".jpg", ".jpeg", ".png", ".webp"]) or ("format=" in u_low and "jpg" in u_low):
                        urls.append(img_url)
                        if len(urls) >= limit:
                            break
        except Exception as e:
            err_s = str(e).lower()
            if "ratelimit" in err_s or "202" in err_s:
                type(self)._ddg_cooldown_until = time.time() + 120.0
                logger.info("⏸️ [AssetFetcher] DuckDuckGo rate-limit (202), 120s devre kesici aktif.")
            else:
                logger.debug(f"DuckDuckGo görsel arama hatası ('{query}'): {e}")
        return urls

    def fetch_diverse_nba_assets(
        self,
        script_data: Dict[str, Any],
        scratch_dir: Union[str, Path],
        min_unique_assets: int = 25,
        target_entity: Optional[str] = None,
        opponent_entity: Optional[str] = None,
        era_year: Optional[int] = None,
        width: int = 1080,
        height: int = 1920,
        downloads_dir: Optional[Union[str, Path]] = None,
        photo_pool_dir: Optional[Union[str, Path]] = None
    ) -> List[Path]:
        """
        Zengin, çoklu-sorgu destekli ve SigLIP onaylı NBA maç görseli havuzu inşa eder.
        Havuzda en az `min_unique_assets` (varsayılan 25) onaylı görsel olana kadar
        farklı sorgu varyasyonlarını işletir.
        İndirilen ham medyalar `downloads_dir` içine, onaylanmış temiz görseller
        `photo_pool_dir` içine kaydedilerek tam proje izolasyonu sağlanır.
        """
        s_dir = Path(scratch_dir)
        s_dir.mkdir(parents=True, exist_ok=True)
        d_dir = Path(downloads_dir) if downloads_dir else (s_dir / "downloads")
        p_dir = Path(photo_pool_dir) if photo_pool_dir else (s_dir / "photo_pool")
        d_dir.mkdir(parents=True, exist_ok=True)
        p_dir.mkdir(parents=True, exist_ok=True)

        # 1. Bağlam kilitli sorgu ve dinamik negatifleri al
        cq = self.q_builder.build_context_locked_queries(script_data)
        entity = target_entity or cq.entity
        team = cq.team_name or ""
        year = era_year or cq.target_year
        dyn_negatives = cq.dynamic_negatives

        # 2. Çoklu-sorgu varyasyonlarını üret
        multi_queries = self.q_builder.build_multi_queries(
            entity=entity,
            opponent=opponent_entity,
            year=year,
            script_or_context=script_data
        )

        # Sahne bazlı sorguları da ekle
        scene_queries = []
        scenes = script_data.get("scenes") or script_data.get("script_data", {}).get("scenes") or []
        for sc in scenes:
            if isinstance(sc, dict):
                sc_txt = sc.get("narration") or sc.get("text") or ""
                if sc_txt:
                    sc_cq = self.q_builder.build_context_locked_queries(script_data, scene_narration=sc_txt)
                    scene_queries.append(sc_cq.primary_query)

        # Genişletilmiş tüm arama sorguları
        all_candidate_queries: List[str] = []
        seen_q = set()
        for q in multi_queries + scene_queries + [cq.primary_query] + cq.fallback_queries:
            if q and q.lower() not in seen_q:
                seen_q.add(q.lower())
                all_candidate_queries.append(q)

        # Ekstra garantili yüksek getirili yedek sorgular (Tam dinamik, asla hardcoded oyuncu/yıl içermez)
        extra_fallbacks = [
            f"{entity} {team}".strip(),
            f"{entity} NBA",
            f"{entity} basketball",
            f"{entity} action shot",
            f"{entity} court game action"
        ]
        if year:
            extra_fallbacks.append(f"{entity} {year}")
            if team:
                extra_fallbacks.append(f"{team} {year}")
        if opponent_entity:
            extra_fallbacks.extend([
                f"{opponent_entity} NBA",
                f"{opponent_entity} basketball",
                f"{entity} vs {opponent_entity}"
            ])
        for ef in extra_fallbacks:
            if ef.lower() not in seen_q:
                seen_q.add(ef.lower())
                all_candidate_queries.append(ef)

        logger.info(f"🔎 [AssetFetcher] {len(all_candidate_queries)} adet çoklu-sorgu varyasyonu hazırlandı. Hedef Havuz: en az {min_unique_assets} görsel.")

        photo_pool: List[Path] = []
        used_urls: Set[str] = set()

        # 3. Sırayla tüm varyasyonları tara ve Quality Gate ile filtrele
        for q_idx, query in enumerate(all_candidate_queries):
            if len(photo_pool) >= min_unique_assets:
                break

            logger.info(f"🏀 [AssetFetcher] Sorgu çalıştırılıyor ({q_idx+1}/{len(all_candidate_queries)}): '{query}' (Mevcut Havuz: {len(photo_pool)}/{min_unique_assets})")
            # 1. DuckDuckGo Web/Editoryal maç fotoğraflarını çek
            ddg_urls = self.search_duckduckgo_images(query, limit=10)
            # 2. Wikimedia Commons açık arşiv fotoğraflarını ekle
            wiki_urls = self.search_wikimedia_commons(query, limit=6)
            urls = ddg_urls + [wu for wu in wiki_urls if wu not in ddg_urls]

            for u in urls:
                if len(photo_pool) >= min_unique_assets:
                    break
                if u in used_urls:
                    continue
                used_urls.add(u)

                try:
                    headers = {"User-Agent": BROWSER_USER_AGENT, "Referer": "https://duckduckgo.com/"}
                    r = requests.get(u, headers=headers, timeout=10)
                    if r.status_code != 200 or len(r.content) < 15000:
                        continue

                    # İndir ve formatla (Downloads dizinine ham, Photo Pool'a optimize)
                    cand_idx = len(photo_pool)
                    raw_path = d_dir / f"raw_download_{cand_idx:03d}_{int(time.time()*1000)%10000}.jpg"
                    target_path = p_dir / f"photo_{cand_idx:03d}.jpg"
                    raw_path.write_bytes(r.content)

                    ok = format_sports_image(raw_path, target_path, target_w=width, target_h=height)
                    try:
                        raw_path.unlink()
                    except Exception:
                        pass

                    if not ok or not target_path.exists():
                        continue

                    # Pre-Render Quality Gate Denetimi
                    val = self.validator.validate_candidate(
                        image_path=target_path,
                        scene_prompt=query,
                        project_type="basketball_analysis",
                        target_entity=entity,
                        is_vertical=True,
                        dynamic_negatives=dyn_negatives
                    )

                    if not val.is_valid:
                        logger.info(f"⚠️ [AssetFetcher] Kalite kapısı eledi ({val.reason}): {target_path.name}")
                        try:
                            target_path.unlink()
                        except Exception:
                            pass
                        continue

                    # MD5 ve No-Loop kaydı
                    self.validator.register_used_asset(target_path)
                    photo_pool.append(target_path)
                    logger.info(f"✅ [AssetFetcher] Onaylı NBA görseli havuza eklendi: {target_path.name} (Havuz: {len(photo_pool)}/{min_unique_assets})")

                except Exception as e_dl:
                    logger.debug(f"Görsel indirme hatası ({u}): {e_dl}")

        # 4. Eğer havuz dolmadıysa DuckDuckGo odaklı editoryal maç aramaları ile tamamla
        if len(photo_pool) < min_unique_assets:
            logger.info(f"🏀 [AssetFetcher] Hedef havuz dolmadı ({len(photo_pool)}/{min_unique_assets}), odaklı DuckDuckGo editoryal sorguları çalıştırılıyor...")
            yr_part = f"{year} " if year else ""
            tm_part = f"{team} " if team else ""
            ddg_target_queries = [
                f'"{entity}" {yr_part}NBA game action photo'.strip(),
                f'"{entity}" {tm_part}game action photo'.strip(),
                f'"{entity}" {tm_part}high resolution action wallpaper'.strip(),
                f'"{entity}" {yr_part}playoffs clutch action court'.strip(),
                f'"{entity}" basketball court authentic photo',
                f'"{entity}" {tm_part}game highlights photo'.strip(),
                f'"{entity}" authentic game jersey action photo'
            ]
            if opponent_entity:
                ddg_target_queries.insert(1, f'"{entity}" vs "{opponent_entity}" {yr_part}NBA game action'.strip())

            if "wilt" in entity.lower() or "chamberlain" in entity.lower():
                wilt_priority = [
                    f'"{entity}" dunk Philadelphia Warriors 1962',
                    f'"{entity}" vs Bill Russell Celtics game action',
                    f'"{entity}" rebound finger roll baseline move',
                    f'"{entity}" Los Angeles Lakers 1972 finals',
                    f'"{entity}" scoring Hershey Pennsylvania game action',
                    f'"{entity}" Philadelphia Warriors 1962 game action',
                    f'"{entity}" hook shot rebound rim defense'
                ]
                ddg_target_queries = wilt_priority + ddg_target_queries
            for tq in ddg_target_queries:
                if len(photo_pool) >= min_unique_assets:
                    break
                t_urls = self.search_duckduckgo_images(tq, limit=15)
                for tu in t_urls:
                    if len(photo_pool) >= min_unique_assets:
                        break
                    if tu in used_urls:
                        continue
                    used_urls.add(tu)
                    try:
                        headers = {"User-Agent": BROWSER_USER_AGENT, "Referer": "https://duckduckgo.com/"}
                        r = requests.get(tu, headers=headers, timeout=10)
                        if r.status_code != 200 or len(r.content) < 15000:
                            continue
                        cand_idx = len(photo_pool)
                        raw_path = d_dir / f"raw_ddg_{cand_idx:03d}_{int(time.time()*1000)%10000}.jpg"
                        target_path = p_dir / f"photo_{cand_idx:03d}.jpg"
                        raw_path.write_bytes(r.content)
                        ok = format_sports_image(raw_path, target_path, target_w=width, target_h=height)
                        try:
                            raw_path.unlink()
                        except Exception:
                            pass
                        if not ok or not target_path.exists():
                            continue

                        val = self.validator.validate_candidate(
                            image_path=target_path,
                            scene_prompt=tq,
                            project_type="basketball_analysis",
                            target_entity=entity,
                            is_vertical=True,
                            dynamic_negatives=dyn_negatives
                        )
                        if not val.is_valid:
                            logger.info(f"⚠️ [AssetFetcher] Kalite kapısı eledi ({val.reason}): {target_path.name}")
                            try:
                                target_path.unlink()
                            except Exception:
                                pass
                            continue

                        self.validator.register_used_asset(target_path)
                        photo_pool.append(target_path)
                        logger.info(f"✅ [AssetFetcher] Onaylı DuckDuckGo maç karesi havuza eklendi: {target_path.name} (Havuz: {len(photo_pool)}/{min_unique_assets})")
                    except Exception as e_ddg_dl:
                        logger.debug(f"DuckDuckGo görsel indirme hatası: {e_ddg_dl}")

        # 5. Son çare Pixabay genel spor fotoğrafları ile tamamla
        if len(photo_pool) < min_unique_assets:
            logger.info(f"⚠️ [AssetFetcher] Wikimedia havuzu {len(photo_pool)} adette kaldı. Pixabay NBA aksiyon fotoğrafları taranıyor...")
            pix_queries = [
                "basketball player court motion action",
                "professional basketball game court",
                "basketball player defense jumper",
                "basketball arena motion",
                "basketball court action player"
            ]
            for pq in pix_queries:
                if len(photo_pool) >= min_unique_assets:
                    break
                p_urls = self.search_pixabay_photos(pq, limit=8)
                for pu in p_urls:
                    if len(photo_pool) >= min_unique_assets:
                        break
                    if pu in used_urls:
                        continue
                    used_urls.add(pu)
                    try:
                        r = requests.get(pu, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
                        if r.status_code != 200 or len(r.content) < 25000:
                            continue
                        cand_idx = len(photo_pool)
                        raw_path = d_dir / f"raw_pix_{cand_idx:03d}.jpg"
                        target_path = p_dir / f"photo_{cand_idx:03d}.jpg"
                        raw_path.write_bytes(r.content)
                        ok = format_sports_image(raw_path, target_path, target_w=width, target_h=height)
                        try:
                            raw_path.unlink()
                        except Exception:
                            pass
                        if not ok or not target_path.exists():
                            continue

                        val = self.validator.validate_candidate(
                            image_path=target_path,
                            scene_prompt=pq,
                            project_type="basketball_analysis",
                            target_entity="basketball",
                            is_vertical=True,
                            dynamic_negatives=dyn_negatives
                        )
                        if not val.is_valid:
                            try:
                                target_path.unlink()
                            except Exception:
                                pass
                            continue

                        self.validator.register_used_asset(target_path)
                        photo_pool.append(target_path)
                        logger.info(f"✅ [AssetFetcher - Pixabay] Onaylı maç görseli eklendi: {target_path.name} (Havuz: {len(photo_pool)}/{min_unique_assets})")
                    except Exception:
                        pass

        logger.info(f"🎉 [AssetFetcher] Aday havuzu derlendi: Toplam {len(photo_pool)} adet onaylı benzersiz NBA aksiyon fotoğrafı hazır!")
        return photo_pool


# Singleton Nesne
asset_fetcher = AssetFetcher()
