"""
Code-to-Video Engine for Remotion & React Motion Graphics
Validates incoming AI-generated code (AST security filter),
prepares dynamic props, runs pre-flight Frame 0 validation,
executes headless Remotion rendering,
synthesizes cloned voice narration ("Yeni Kayıt 3") with audio-duration sync,
and delivers completed video directly to output/{channel_id}/yuklenecek/.
"""

import base64
import hashlib
import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import wave
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, List, Callable

logger = logging.getLogger("code_to_video.engine")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
REMOTION_DIR = PROJECT_ROOT / "remotion"
PUBLIC_MEDIA_DIR = REMOTION_DIR / "public" / "media"

_REMOTION_RENDER_LOCK = threading.Lock()
_WHISPER_LOCK = threading.Lock()
_WHISPER_MODEL_CACHE = None
ALLOWED_EXTERNAL_PACKAGES = {"react", "remotion", "lucide-react"}

CATEGORY_DEFAULT_BGM = {
    "story": "lofi_storyteller",
    "basketball_analysis": "underworld",
    "space": "space_walk",
    "aviation": "dramatic_suspense",
    "travel": "sunny_days",
    "gaming": "underworld",
    "reddit_stories": "reddit_official_bgm",
    "whatsapp_stories": "sneaky_snitch",
    "crayon_combat": "dramatic_suspense",
}
BGM_LEVEL_TARGETS_LUFS = {
    "balanced": -34.0,
    "subtle": -39.0,
    "off": None,
}
AI_IMAGE_PREFERRED_CATEGORIES = {"story", "crayon_combat"}
WEB_PHOTO_CATEGORIES = {"basketball_analysis", "space", "aviation", "travel", "gaming"}

CATEGORY_CLIP_PROFILES: Dict[str, Dict[str, Any]] = {
    "basketball_analysis": {
        "positives": [
            "a real photograph of basketball players playing basketball on an NBA court or arena",
            "a real photograph of a professional basketball athlete in a basketball jersey",
        ],
        "min_pos": 0.55,
    },
    "space": {
        "positives": [
            "a real photograph or telescope image of outer space, galaxies, nebulae, planets, stars, or astronauts",
            "a real photograph of a space rocket, spacecraft, or astronomical observatory",
        ],
        "min_pos": 0.55,
    },
    "history": {
        "positives": [
            "a real historical photograph, archival monument, artifact, or documentary scene",
            "a realistic editorial historical photograph",
        ],
        "min_pos": 0.45,
    },
    "finance": {
        "positives": [
            "a real photograph of financial markets, stock exchange, currency, skyline, or business analysis",
            "modern corporate finance workspace photography",
        ],
        "min_pos": 0.45,
    },
    "tech": {
        "positives": [
            "a real photograph of modern technology, computer hardware, servers, robotics, or software engineering",
            "modern engineering laboratory photography",
        ],
        "min_pos": 0.45,
    },
    "aviation": {
        "positives": [
            "a real photograph of a commercial airplane, aircraft cockpit, airport runway, or aviation flight",
            "dramatic aviation aircraft sky photography",
        ],
        "min_pos": 0.50,
    },
    "travel": {
        "positives": [
            "a real travel photograph of a city skyline, nature landscape, architecture, or scenic destination",
        ],
        "min_pos": 0.45,
    },
    "gaming": {
        "positives": [
            "esports arena, gaming setup, video game controller, or competitive gaming photography",
        ],
        "min_pos": 0.45,
    },
    "story": {
        "positives": [
            "cinematic atmospheric dramatic photograph or moody artistic night scene",
        ],
        "min_pos": 0.40,
    },
    "general": {
        "positives": [
            "a clean high quality real photograph matching the documentary topic",
        ],
        "min_pos": 0.45,
    },
}

CATEGORY_SAFE_PIXABAY_QUERIES: Dict[str, List[str]] = {
    "basketball_analysis": [
        "basketball game arena court",
        "basketball player hoop court",
        "basketball stadium court action",
        "basketball dribbling hoop",
    ],
    "space": [
        "galaxy nebula outer space",
        "planets stars astronomy",
        "space rocket launch",
    ],
    "history": [
        "ancient historical architecture museum",
        "vintage archive library",
    ],
    "finance": [
        "stock market trading financial",
        "modern city skyline banking",
    ],
    "tech": [
        "server room microchip technology",
        "modern computer engineering",
    ],
    "aviation": [
        "commercial airplane takeoff sky",
        "aircraft cockpit runway",
    ],
    "travel": [
        "scenic travel landscape city",
        "landmark sunset photography",
    ],
    "gaming": [
        "esports gaming arena pc",
        "gaming controller neon desk",
    ],
    "general": [
        "cinematic dramatic landscape photography",
    ],
}

CATEGORY_PIXABAY_REQUIRED_TAGS: Dict[str, List[str]] = {
    "basketball_analysis": ["basketball", "nba", "hoop", "court", "arena", "dunk", "sport", "athlete"],
    "space": ["space", "galaxy", "nebula", "planet", "star", "cosmos", "astronomy", "rocket"],
    "aviation": ["airplane", "aircraft", "plane", "flight", "airport", "cockpit", "jet"],
}


def _get_whisper_model():
    """Returns a process-cached faster_whisper WhisperModel, or None if unavailable."""
    global _WHISPER_MODEL_CACHE
    if _WHISPER_MODEL_CACHE is not None:
        return _WHISPER_MODEL_CACHE
    with _WHISPER_LOCK:
        if _WHISPER_MODEL_CACHE is not None:
            return _WHISPER_MODEL_CACHE
        try:
            from faster_whisper import WhisperModel
            _WHISPER_MODEL_CACHE = WhisperModel("base", device="cpu", compute_type="int8")
            return _WHISPER_MODEL_CACHE
        except Exception as exc:
            logger.warning(f"[CODE-VIDEO] faster_whisper unavailable, will use timing fallback: {exc}")
            return None

STUB_COMPONENT_TSX = (
    "// @ts-nocheck\n"
    'import React from "react";\n\n'
    "export const GeneratedComponent: React.FC<any> = () => null;\n"
    "export const hasCustomComponent = false;\n"
)


class CodeVideoRenderError(RuntimeError):
    """Structured error carrying error_type and concise error_detail for UI/self-healing."""

    def __init__(
        self,
        message: str,
        error_type: str = "render_error",
        error_detail: Optional[str] = None,
    ):
        super().__init__(message)
        self.error_type = error_type
        self.error_detail = error_detail or message


PRESETS = [
    {
        "id": "storybook_noir",
        "name": "🕯️ Sinematik 2.5D Masal & Gizem (Özel İmza Stil)",
        "description": "Karanlık hacimsel ışık + el çizimi mürekkep dokusu, 2.5D kamera hareketi, atmosfer parçacıkları ve editoryal altyazı",
        "default_duration": 35.0,
        "recommended_fps": 60,
    },
    {
        "id": "visual_explainer",
        "name": "🎨 Görsel Açıklayıcı & Bilgi Animasyonu (0'dan İnfografik)",
        "description": "Modern bilgi kartları, neon diyagramlar, açıklayıcı ikonlar ve akıcı 60 FPS geçişler",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
    {
        "id": "kinetic_typography",
        "name": "✍️ Kinetik Tipografi & Vurucu Kelime Shorts",
        "description": "Kelime kelime yaylanan metinler, neon vuruşlar ve yüksek tempo spring animasyonu",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
    {
        "id": "data_charts",
        "name": "📊 Dinamik Veri, İstatistik & Borsa Grafiği",
        "description": "Yükselen yeşil/kırmızı mum grafikleri, dönen veri halkaları ve canlı sayaçlar",
        "default_duration": 35.0,
        "recommended_fps": 60,
    },
    {
        "id": "math_physics",
        "name": "🧮 Matematik, Fizik & Parçacık Simülasyonu",
        "description": "Yörünge animasyonları, kuantum parçacık alanları, dalga fonksiyonları ve formül kartları",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
    {
        "id": "timeline_history",
        "name": "⏳ Tarihsel Çizelge & Kronoloji Yol Haritası",
        "description": "Aydınlanan kilometre taşları, tarihi dönüm noktası kartları ve kronolojik ilerleme çubuğu",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
    {
        "id": "code_terminal",
        "name": "💻 SaaS Mockup, Kod Terminali & Hacker Ekranı",
        "description": "Dracula tema kod yazımı, modern sahte tarayıcı penceresi ve derleme animasyonu",
        "default_duration": 40.0,
        "recommended_fps": 60,
    },
    {
        "id": "custom_code",
        "name": "✨ Serbest Remotion TSX Kod Tasarımı (0'dan Üretim)",
        "description": "Gemini tarafından 0'dan yazılmış özel React Remotion animasyon ve grafik bileşeni",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
    # Geriye dönük uyumluluk takma adları (Backwards compatibility)
    {
        "id": "finance_charts",
        "name": "📈 Dinamik Finans / Borsa / Kripto Grafiği",
        "description": "Yükselen yeşil/kırmızı mum grafikleri, dönen veri halkaları ve canlı sayaçlar",
        "default_duration": 35.0,
        "recommended_fps": 60,
    },
    {
        "id": "saas_terminal",
        "name": "💻 SaaS Mockup / Kod Editörü & Terminal",
        "description": "Dracula tema kod yazımı, modern sahte tarayıcı penceresi ve buton tıklama efektleri",
        "default_duration": 40.0,
        "recommended_fps": 60,
    },
    {
        "id": "bio_ai_infographic",
        "name": "🧠 Biyo-AI / Bilimsel Veri İnfografiği",
        "description": "Nöron ateşlemeleri, radar ızgaraları, fütüristik telemetri panelleri",
        "default_duration": 35.0,
        "recommended_fps": 60,
    },
    {
        "id": "gaming_hud",
        "name": "🎮 Oyun / GTA 6 İstatistik HUD",
        "description": "Kompakt oyun içi göstergeler, clutch sayacı, hız kadranı ve aksiyon rozetleri",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
    {
        "id": "custom_prompt",
        "name": "🚀 Özel Prompt / Serbest Kod Üretimi",
        "description": "Kendi özel isteğinize göre Gemini tarafından yazılmış tam serbest Remotion kodu",
        "default_duration": 30.0,
        "recommended_fps": 60,
    },
]


PROHIBITED_TOKENS = [
    "child_process",
    "require('child_process')",
    'require("child_process")',
    "fs.unlink",
    "fs.rm",
    "fs.rmdir",
    "eval(",
    "Function(",
    "process.exit",
    "__proto__",
    "localStorage",
    "sessionStorage",
    "window.location",
]


def _extract_js_string_at(src: str, start_idx: int) -> Tuple[Optional[str], int]:
    """Parses single-quoted, double-quoted, or backtick literal (+ '+' concatenations) starting near start_idx."""
    n = len(src)
    i = start_idx
    parts: List[str] = []

    while i < n:
        while i < n and src[i].isspace():
            i += 1
        if i >= n or src[i] not in ('"', "'", "`"):
            break

        quote = src[i]
        i += 1
        buf: List[str] = []
        closed = False

        while i < n:
            ch = src[i]
            if ch == "\\" and i + 1 < n:
                nxt = src[i + 1]
                if nxt == "n":
                    buf.append(" ")
                elif nxt == "r":
                    pass
                elif nxt == "t":
                    buf.append(" ")
                else:
                    buf.append(nxt)
                i += 2
            elif ch == quote:
                closed = True
                i += 1
                break
            else:
                buf.append(ch)
                i += 1

        if not closed:
            break

        parts.append("".join(buf))

        # Support '+' string concatenation
        j = i
        while j < n and src[j].isspace():
            j += 1
        if j < n and src[j] == "+":
            i = j + 1
            continue
        break

    if not parts:
        return None, start_idx
    return "".join(parts), i


def _extract_prop_string(src: str, keys: Tuple[str, ...]) -> Optional[str]:
    """Finds string property value across quotes, escapes, and multiline layouts."""
    key_group = "|".join(re.escape(k) for k in keys)
    pattern = re.compile(rf'["\']?(?:{key_group})["\']?\s*[:=]\s*', re.MULTILINE)
    for match in pattern.finditer(src):
        val, _ = _extract_js_string_at(src, match.end())
        if val is not None:
            cleaned = re.sub(r"\s+", " ", val).strip()
            if cleaned:
                return cleaned
    return None


def _extract_balanced_block(src: str, open_idx: int, open_ch: str, close_ch: str) -> Optional[str]:
    """Extracts balanced {...} or [...] block cleanly ignoring brackets inside strings."""
    if open_idx < 0 or open_idx >= len(src) or src[open_idx] != open_ch:
        return None
    depth = 0
    i = open_idx
    n = len(src)
    in_quote: Optional[str] = None
    while i < n:
        ch = src[i]
        if in_quote:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ('"', "'", "`"):
                in_quote = ch
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return src[open_idx : i + 1]
        i += 1
    return None


def _binding_rhs_kind(name: str, src: str) -> str:
    """
    Distinguishes plain value objects/arrays/primitives ('value', e.g. VideoConfig = {...})
    from callable React components ('function') so React Error #130 never recurs.
    """
    if re.search(rf"\bfunction\s+{re.escape(name)}\s*\(", src):
        return "function"

    decl_pat = re.compile(rf"\b(?:const|let|var)\s+{re.escape(name)}\b")
    for m in decl_pat.finditer(src):
        pos = m.end()
        n = len(src)
        # Skip optional type annotation to reach the assignment '=' at bracket depth 0
        angle = paren = brace = bracket = 0
        in_quote: Optional[str] = None
        assign_idx = -1
        type_slice_start = pos

        i = pos
        while i < n:
            ch = src[i]
            if in_quote:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                i += 1
                continue

            if ch in ('"', "'", "`"):
                in_quote = ch
            elif ch == "<":
                angle += 1
            elif ch == ">":
                if angle > 0 and (i == 0 or src[i - 1] != "="):
                    angle -= 1
            elif ch == "(":
                paren += 1
            elif ch == ")":
                paren = max(0, paren - 1)
            elif ch == "{":
                brace += 1
            elif ch == "}":
                brace = max(0, brace - 1)
            elif ch == "[":
                bracket += 1
            elif ch == "]":
                bracket = max(0, bracket - 1)
            elif (
                ch == "="
                and angle == 0
                and paren == 0
                and brace == 0
                and bracket == 0
                and i + 1 < n
                and src[i + 1] != ">"
            ):
                assign_idx = i
                break
            elif ch in (";", "\n") and angle == 0 and paren == 0 and brace == 0 and bracket == 0:
                if ch == ";":
                    break
            i += 1

        if assign_idx == -1:
            continue

        type_ann = src[type_slice_start:assign_idx]
        if re.search(r"\b(?:React\.)?(?:FC|FunctionComponent|VFC)\b", type_ann):
            return "function"

        rhs = src[assign_idx + 1 :].lstrip()
        if not rhs:
            continue

        if rhs[0] in ("{", "[", '"', "'", "`") or rhs[0].isdigit():
            return "value"
        if rhs.startswith(("true", "false", "null", "undefined")):
            return "value"
        if rhs.startswith("function") or re.match(r"^(?:async\s+)?(?:\([^)]*\)|[A-Za-z_]\w*)\s*(?::[^=]+)?=>", rhs):
            return "function"
        if rhs.startswith(("React.memo", "memo(", "React.forwardRef", "forwardRef(")):
            return "function"

    return "unknown"


class CodeToVideoEngine:
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = Path(base_dir).resolve() if base_dir else PROJECT_ROOT

    @staticmethod
    def validate_code(code_str: str) -> Tuple[bool, str]:
        """Validates that the code does not contain malicious tokens or unauthorized execution."""
        if not code_str or not code_str.strip():
            return False, "Kod boş olamaz."

        for token in PROHIBITED_TOKENS:
            if token in code_str:
                return False, f"Güvenlik Uyarısı: Kod yasaklı token içeriyor: '{token}'"

        return True, "Kod güvenlik kontrolünden geçti."

    @staticmethod
    def clean_code_fences(code: str) -> str:
        """Strips markdown fences and stray Gemini UI headers (e.g. 'tsx\\nKodu kopyala')."""
        cleaned = code.strip()
        # If there's a fenced block inside surrounding prose, prefer the largest TSX/React fence
        fences = re.findall(
            r"```(?:tsx|typescript|jsx|javascript|ts|js)?\s*\r?\n([\s\S]*?)```",
            cleaned,
            flags=re.IGNORECASE,
        )
        if fences:
            cleaned = max(fences, key=len).strip()
        else:
            cleaned = re.sub(
                r"^```(?:tsx|typescript|jsx|javascript|ts|js)?\s*\r?\n?",
                "",
                cleaned,
                flags=re.IGNORECASE,
            )
            cleaned = re.sub(r"\r?\n?```\s*$", "", cleaned).strip()

        cleaned = re.sub(
            r"^(?:tsx|typescript|jsx|javascript|ts|js)\s*\r?\n(?:(?:Copy code|Kodu kopyala)\s*\r?\n)?",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        return cleaned

    @staticmethod
    def check_unsupported_imports(code: str) -> Optional[str]:
        """Detects imports from packages not installed in remotion/package.json."""
        import_mods = re.findall(
            r'^[ \t]*import\s+(?:type\s+)?[\s\S]*?\s+from\s+["\']([^"\']+)["\']',
            code,
            flags=re.MULTILINE,
        )
        import_mods += re.findall(
            r'^[ \t]*import\s+["\']([^"\']+)["\']',
            code,
            flags=re.MULTILINE,
        )
        for mod in import_mods:
            m = mod.strip()
            if not m or m.startswith(("./", "../", "@/")):
                continue
            pkg_root = "/".join(m.split("/")[:2]) if m.startswith("@") else m.split("/")[0]
            if pkg_root not in ALLOWED_EXTERNAL_PACKAGES and m not in ALLOWED_EXTERNAL_PACKAGES:
                return m
        return None

    @staticmethod
    def extract_voice_text(code: str) -> Optional[str]:
        """Robustly parses voiceText/narration/voiceover supporting apostrophes, escapes, multiline & backticks."""
        if not code:
            return None
        val = _extract_prop_string(code, ("voiceText", "narration", "voiceover"))
        if val and len(val) >= 5:
            return val[:3500]
        return None

    @staticmethod
    def extract_video_config_metadata(code: str) -> Dict[str, Any]:
        """Extracts metadata, description, tags, elements, mediaQueries, imagePrompts, and bgmTrack from TSX code."""
        meta: Dict[str, Any] = {
            "voiceText": CodeToVideoEngine.extract_voice_text(code),
            "title": None,
            "description": None,
            "tags": [],
            "hashtags": [],
            "themeColor": None,
            "accentColor": None,
            "durationInSeconds": None,
            "bgmTrack": None,
            "elements": [],
            "mediaQueries": [],
            "imagePrompts": [],
        }
        if not code:
            return meta

        # Narrow search to VideoConfig object if present so JSX svg/div attributes don't collide
        cfg_scope = code
        cfg_match = re.search(r"\bVideoConfig\b[^=]*=\s*\{", code)
        if cfg_match:
            block = _extract_balanced_block(code, cfg_match.end() - 1, "{", "}")
            if block:
                cfg_scope = block

        meta["title"] = _extract_prop_string(cfg_scope, ("title",))
        meta["description"] = _extract_prop_string(cfg_scope, ("description", "seoDescription", "youtubeDescription"))
        meta["bgmTrack"] = _extract_prop_string(cfg_scope, ("bgmTrack", "bgm"))

        for field_key, aliases in (("tags", ("tags", "seoTags")), ("hashtags", ("hashtags",))):
            alias_pat = "|".join(re.escape(a) for a in aliases)
            arr_m = re.search(rf'["\']?(?:{alias_pat})["\']?\s*:\s*\[', cfg_scope)
            if arr_m:
                arr_str = _extract_balanced_block(cfg_scope, arr_m.end() - 1, "[", "]")
                if arr_str:
                    str_items = re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\'\\]*(?:\\.[^\'\\]*)*)\'', arr_str)
                    parsed_items = [
                        (g1 or g2).replace('\\"', '"').replace("\\'", "'").strip()
                        for g1, g2 in str_items
                        if (g1 or g2).strip()
                    ]
                    if parsed_items:
                        meta[field_key] = parsed_items
            elif field_key == "hashtags":
                h_str = _extract_prop_string(cfg_scope, ("hashtags",))
                if h_str:
                    meta["hashtags"] = [x.strip() for x in h_str.split() if x.strip()]

        theme_m = re.search(r'["\']?(?:themeColor|primaryColor)["\']?\s*:\s*["\'](#[0-9a-fA-F]{3,8})["\']', cfg_scope)
        if theme_m:
            meta["themeColor"] = theme_m.group(1)

        accent_m = re.search(r'["\']?accentColor["\']?\s*:\s*["\'](#[0-9a-fA-F]{3,8})["\']', cfg_scope)
        if accent_m:
            meta["accentColor"] = accent_m.group(1)

        dur_m = re.search(r'["\']?durationInSeconds["\']?\s*:\s*(\d+(?:\.\d+)?)', cfg_scope)
        if dur_m:
            try:
                meta["durationInSeconds"] = float(dur_m.group(1))
            except ValueError:
                pass

        # Parse VideoConfig.elements array if present
        el_m = re.search(r'["\']?elements["\']?\s*:\s*\[', cfg_scope)
        if el_m:
            arr_str = _extract_balanced_block(cfg_scope, el_m.end() - 1, "[", "]")
            if arr_str:
                elements: List[Dict[str, Any]] = []
                idx = 1
                while idx < len(arr_str) - 1:
                    if arr_str[idx] == "{":
                        item_str = _extract_balanced_block(arr_str, idx, "{", "}")
                        if item_str:
                            item: Dict[str, Any] = {}
                            t_val = _extract_prop_string(item_str, ("type",))
                            txt_val = _extract_prop_string(item_str, ("text",))
                            ttl_val = _extract_prop_string(item_str, ("title",))
                            desc_val = _extract_prop_string(item_str, ("description",))
                            if t_val:
                                item["type"] = t_val
                            if txt_val:
                                item["text"] = txt_val
                            if ttl_val:
                                item["title"] = ttl_val
                            if desc_val:
                                item["description"] = desc_val
                            fs_m = re.search(r"\bframeStart\s*:\s*(\d+)", item_str)
                            fe_m = re.search(r"\bframeEnd\s*:\s*(\d+)", item_str)
                            if fs_m:
                                item["frameStart"] = int(fs_m.group(1))
                            if fe_m:
                                item["frameEnd"] = int(fe_m.group(1))
                            if item.get("text") or item.get("title"):
                                elements.append(item)
                            idx += len(item_str)
                            continue
                    idx += 1
                meta["elements"] = elements

        # Parse VideoConfig.mediaQueries array if present
        mq_m = re.search(r'["\']?mediaQueries["\']?\s*:\s*\[', cfg_scope)
        if mq_m:
            arr_str = _extract_balanced_block(cfg_scope, mq_m.end() - 1, "[", "]")
            if arr_str:
                mqueries: List[Dict[str, str]] = []
                idx = 1
                while idx < len(arr_str) - 1:
                    if arr_str[idx] == "{":
                        item_str = _extract_balanced_block(arr_str, idx, "{", "}")
                        if item_str:
                            k_val = _extract_prop_string(item_str, ("key", "id"))
                            q_val = _extract_prop_string(item_str, ("query", "search"))
                            fb_val = _extract_prop_string(item_str, ("fallbackQuery", "fallback"))
                            if k_val and q_val:
                                entry = {"key": k_val, "query": q_val}
                                if fb_val:
                                    entry["fallbackQuery"] = fb_val
                                mqueries.append(entry)
                            idx += len(item_str)
                            continue
                    idx += 1
                meta["mediaQueries"] = mqueries

        # Parse VideoConfig.imagePrompts array if present
        ip_m = re.search(r'["\']?imagePrompts["\']?\s*:\s*\[', cfg_scope)
        if ip_m:
            arr_str = _extract_balanced_block(cfg_scope, ip_m.end() - 1, "[", "]")
            if arr_str:
                iprompts: List[Dict[str, str]] = []
                idx = 1
                while idx < len(arr_str) - 1:
                    if arr_str[idx] == "{":
                        item_str = _extract_balanced_block(arr_str, idx, "{", "}")
                        if item_str:
                            k_val = _extract_prop_string(item_str, ("key", "id"))
                            p_val = _extract_prop_string(item_str, ("prompt", "description"))
                            if k_val and p_val:
                                iprompts.append({"key": k_val, "prompt": p_val})
                            idx += len(item_str)
                            continue
                    idx += 1
                meta["imagePrompts"] = iprompts

        return meta

    @staticmethod
    def measure_audio_duration(audio_path: Path) -> Optional[float]:
        """Measures synthesized audio duration via wave module (fast) or ffprobe fallback."""
        if not audio_path.exists() or audio_path.stat().st_size < 100:
            return None
        try:
            with wave.open(str(audio_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0 and frames > 0:
                    return round(frames / float(rate), 3)
        except Exception:
            pass

        try:
            res = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if isinstance(getattr(res, "returncode", None), int) and res.returncode == 0:
                val = float((res.stdout or "").strip())
                if val > 0:
                    return round(val, 3)
        except Exception:
            pass
        return None

    @staticmethod
    def measure_volume_stats(audio_path: Path) -> Dict[str, Optional[float]]:
        """Measures mean_volume and max_volume (dB) via ffmpeg volumedetect."""
        stats: Dict[str, Optional[float]] = {"mean_volume_db": None, "max_volume_db": None}
        if not audio_path or not audio_path.exists() or audio_path.stat().st_size < 100:
            return stats
        try:
            res = subprocess.run(
                ["ffmpeg", "-i", str(audio_path), "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            txt = (getattr(res, "stderr", "") or "") + "\n" + (getattr(res, "stdout", "") or "")
            m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", txt)
            m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", txt)
            if m_mean:
                stats["mean_volume_db"] = round(float(m_mean.group(1)), 2)
            if m_max:
                stats["max_volume_db"] = round(float(m_max.group(1)), 2)
        except Exception:
            pass
        return stats

    def master_voice_audio(self, raw_voice_wav: Path, out_wav: Path, style: str = "default") -> bool:
        """
        Broadcast-masters voice narration to -14 LUFS with highpass cleanup,
        EQ sculpting (warm cinema body for storytelling, 3kHz clarity for tech/shorts),
        and gentle dynamic compression.
        """
        if not raw_voice_wav or not raw_voice_wav.exists() or raw_voice_wav.stat().st_size < 500:
            return False
        if (style or "").lower().strip() == "storytelling":
            af = (
                "aformat=sample_rates=48000:channel_layouts=stereo,"
                "highpass=f=65,"
                "equalizer=f=135:t=q:w=1.0:g=2.2,"
                "equalizer=f=320:t=q:w=1.2:g=-1.8,"
                "equalizer=f=3400:t=q:w=1.4:g=1.2,"
                "treble=g=1.0:f=9500,"
                "acompressor=threshold=-20dB:ratio=2.2:attack=15:release=180,"
                "loudnorm=I=-14:TP=-1.2:LRA=9"
            )
        else:
            af = (
                "aformat=sample_rates=48000:channel_layouts=stereo,"
                "highpass=f=80,"
                "equalizer=f=3000:t=q:w=1.2:g=2.5,"
                "acompressor=threshold=-20dB:ratio=2.5:attack=10:release=150,"
                "loudnorm=I=-14:TP=-1.5:LRA=8"
            )
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_voice_wav),
            "-af",
            af,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            rc = getattr(res, "returncode", None)
            return isinstance(rc, int) and rc == 0 and out_wav.exists() and out_wav.stat().st_size > 500
        except Exception as exc:
            logger.warning(f"[CODE-VIDEO] master_voice_audio failed: {exc}")
            return False

    def master_and_mix_audio(
        self,
        master_voice_wav: Path,
        bgm_source_path: Optional[Path],
        out_mix_wav: Path,
        total_duration_sec: float,
        bgm_level: str = "balanced",
    ) -> Dict[str, Any]:
        """
        Mixes mastered voice (-14 LUFS) with loudness-normalized BGM (-34/-39 LUFS),
        carves a 2.2 kHz vocal pocket EQ, and applies sidechain ducking (-6 dB under speech).
        """
        if not master_voice_wav or not master_voice_wav.exists() or master_voice_wav.stat().st_size < 500:
            return {"mixed": False}

        lvl = (bgm_level or "balanced").lower().strip()
        bgm_lufs = BGM_LEVEL_TARGETS_LUFS.get(lvl, -34.0)
        if lvl not in BGM_LEVEL_TARGETS_LUFS:
            bgm_lufs = -34.0
        safe_dur = max(1.0, float(total_duration_sec or 10.0))
        voice_stats = self.measure_volume_stats(master_voice_wav)

        if bgm_lufs is None or not bgm_source_path or not bgm_source_path.exists():
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(master_voice_wav),
                "-af",
                f"aformat=sample_rates=48000:channel_layouts=stereo,apad=whole_dur={safe_dur:.2f}",
                "-t",
                f"{safe_dur:.2f}",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_mix_wav),
            ]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
                rc = getattr(res, "returncode", None)
                if isinstance(rc, int) and rc == 0 and out_mix_wav.exists() and out_mix_wav.stat().st_size > 500:
                    return {
                        "mixed": True,
                        "bgm_active": False,
                        "bgm_level": lvl,
                        "voice_stats": voice_stats,
                        "mix_stats": self.measure_volume_stats(out_mix_wav),
                    }
            except Exception as exc:
                logger.warning(f"[CODE-VIDEO] voice-only mix failed: {exc}")
            return {"mixed": False}

        fade_out_st = max(0.8, safe_dur - 1.5)
        fc = (
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,apad=whole_dur={safe_dur:.2f},asplit=2[vox_main][vox_sc];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{safe_dur:.2f},asetpts=PTS-STARTPTS,"
            f"loudnorm=I={bgm_lufs:.1f}:TP=-3.0:LRA=11,"
            f"equalizer=f=2200:t=q:w=1.0:g=-5.5,lowpass=f=6500,"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_st:.2f}:d=1.5[bgm_eq];"
            f"[bgm_eq][vox_sc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350:makeup=1[bgm_ducked];"
            f"[vox_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
        )
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(master_voice_wav),
            "-stream_loop",
            "-1",
            "-i",
            str(bgm_source_path),
            "-filter_complex",
            fc,
            "-map",
            "[aout]",
            "-t",
            f"{safe_dur:.2f}",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_mix_wav),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            rc = getattr(res, "returncode", None)
            if isinstance(rc, int) and rc == 0 and out_mix_wav.exists() and out_mix_wav.stat().st_size > 1000:
                mix_stats = self.measure_volume_stats(out_mix_wav)
                return {
                    "mixed": True,
                    "bgm_active": True,
                    "bgm_level": lvl,
                    "bgm_target_lufs": bgm_lufs,
                    "voice_stats": voice_stats,
                    "mix_stats": mix_stats,
                }
            logger.warning(f"[CODE-VIDEO] FFmpeg sidechain mix nonzero ({rc}): {getattr(res, 'stderr', '')[-400:]}")
        except Exception as exc:
            logger.warning(f"[CODE-VIDEO] master_and_mix_audio exception: {exc}")
        return {"mixed": False}

    @staticmethod
    def chunk_timed_words_to_captions(
        timed_words: List[Dict[str, Any]],
        fps: int,
        total_frames: int,
    ) -> List[Dict[str, Any]]:
        """Groups word highlights into punchy 2-4 word CaptionSegment entries."""
        if not timed_words:
            return []

        cleaned: List[Dict[str, Any]] = []
        max_f = max(2, int(total_frames))
        prev_start = 0
        for item in timed_words:
            word = str(item.get("word") or "").strip()
            if not word:
                continue
            sf = max(prev_start, min(max_f - 2, int(item.get("startFrame", 0))))
            ef = max(sf + 1, min(max_f, int(item.get("endFrame", sf + max(2, int(fps * 0.25))))))
            cleaned.append({"word": word, "startFrame": sf, "endFrame": ef})
            prev_start = sf

        if not cleaned:
            return []

        chunks: List[List[Dict[str, Any]]] = []
        buf: List[Dict[str, Any]] = []
        for idx, w in enumerate(cleaned):
            buf.append(w)
            rem = len(cleaned) - 1 - idx
            ends_sentence = w["word"].endswith((".", "?", "!", "…"))
            reached_max = len(buf) >= 4
            reached_ideal = len(buf) >= 3
            if rem == 1 and len(buf) < 4 and not ends_sentence:
                continue
            if ends_sentence or reached_max or (reached_ideal and rem >= 2):
                chunks.append(buf)
                buf = []
        if buf:
            if len(buf) == 1 and chunks and not chunks[-1][-1]["word"].endswith((".", "?", "!")):
                chunks[-1].append(buf[0])
            else:
                chunks.append(buf)

        segments: List[Dict[str, Any]] = []
        for c_idx, grp in enumerate(chunks):
            start_f = grp[0]["startFrame"]
            if c_idx + 1 < len(chunks):
                end_f = max(grp[-1]["endFrame"], min(chunks[c_idx + 1][0]["startFrame"], grp[-1]["endFrame"] + int(fps * 0.35)))
            else:
                end_f = min(max_f, max(grp[-1]["endFrame"], start_f + 2))
            dur_f = max(2, end_f - start_f)
            segments.append(
                {
                    "text": " ".join(x["word"] for x in grp),
                    "startFrame": start_f,
                    "durationInFrames": dur_f,
                    "words": grp,
                }
            )
        return segments

    def generate_word_captions(
        self,
        master_voice_wav: Optional[Path],
        narration_text: str,
        language: str,
        fps: int,
        audio_duration: float,
        total_frames: int,
    ) -> List[Dict[str, Any]]:
        """
        Extracts word-level frame timestamps via faster_whisper, falling back smoothly
        to weighted proportional distribution from narration_text if Whisper is unavailable.
        """
        timed_words: List[Dict[str, Any]] = []
        lang_hint = "tr" if (language or "en").lower().startswith("tr") else "en"

        if master_voice_wav and master_voice_wav.exists() and master_voice_wav.stat().st_size > 1000:
            model = _get_whisper_model()
            if model is not None:
                try:
                    segs, _ = model.transcribe(
                        str(master_voice_wav),
                        word_timestamps=True,
                        vad_filter=True,
                        language=lang_hint,
                    )
                    for seg in segs:
                        for w in getattr(seg, "words", None) or []:
                            txt = (getattr(w, "word", "") or "").strip()
                            if not txt:
                                continue
                            sf = int(round(float(getattr(w, "start", 0.0)) * fps))
                            ef = int(round(float(getattr(w, "end", 0.0)) * fps))
                            timed_words.append({"word": txt, "startFrame": sf, "endFrame": max(sf + 1, ef)})
                except Exception as w_err:
                    logger.warning(f"[CODE-VIDEO] Whisper word alignment fallback: {w_err}")
                    timed_words = []

        if not timed_words and narration_text:
            tokens = [t.strip() for t in re.split(r"\s+", narration_text.strip()) if t.strip()]
            if tokens:
                safe_audio_s = max(1.0, min(float(audio_duration or total_frames / float(fps)), total_frames / float(fps)))
                start_offset_s = min(0.15, safe_audio_s * 0.05)
                usable_s = max(0.8, safe_audio_s - start_offset_s - 0.1)

                weights: List[float] = []
                for tok in tokens:
                    alpha_len = len(re.sub(r"[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ]", "", tok))
                    w = float(max(2, alpha_len))
                    if tok.endswith((".", "?", "!", "…")):
                        w += 2.5
                    elif tok.endswith((",", ";", ":")):
                        w += 1.2
                    weights.append(w)

                total_w = max(1.0, sum(weights))
                cur_s = start_offset_s
                for tok, wt in zip(tokens, weights):
                    slice_s = (wt / total_w) * usable_s
                    sf = int(round(cur_s * fps))
                    ef = int(round((cur_s + slice_s) * fps))
                    timed_words.append({"word": tok, "startFrame": sf, "endFrame": max(sf + 1, ef)})
                    cur_s += slice_s

        return self.chunk_timed_words_to_captions(timed_words, fps=fps, total_frames=total_frames)

    def get_presets(self) -> List[Dict[str, Any]]:
        return PRESETS

    def _component_target_path(self) -> Path:
        return self.base_dir / "remotion" / "src" / "compositions" / "UserGeneratedComponent.tsx"

    def materialize_component(self, code: Optional[str]) -> bool:
        """
        Materializes TSX React component into remotion/src/compositions/UserGeneratedComponent.tsx.
        Resolves callable React components safely (never binding plain config objects like VideoConfig).
        """
        target_file = self._component_target_path()
        target_file.parent.mkdir(parents=True, exist_ok=True)

        if not code or not code.strip():
            target_file.write_text(STUB_COMPONENT_TSX, encoding="utf-8")
            return False

        cleaned_code = self.clean_code_fences(code)

        # Reject uninstalled packages early with clear repair instructions
        bad_pkg = self.check_unsupported_imports(cleaned_code)
        if bad_pkg:
            target_file.write_text(STUB_COMPONENT_TSX, encoding="utf-8")
            raise CodeVideoRenderError(
                f"Kurulu olmayan paket kullanıldı: '{bad_pkg}'. "
                "Sadece 'react', 'remotion', 'lucide-react' ve inline SVG/CSS kullanın.",
                error_type="compile_error",
                error_detail=f"Unsupported import '{bad_pkg}'. Allowed packages: react, remotion, lucide-react.",
            )

        # True JSX detection (avoids matching TS generics like React.FC<Props>)
        has_jsx = bool(
            re.search(
                r"</[A-Za-z][A-Za-z0-9_.]*\s*>|<[A-Za-z][A-Za-z0-9_.]*(?:\s+[a-zA-Z_:][\w:.-]*\s*=|\s*/>)|<>",
                cleaned_code,
            )
        )
        has_component_sig = bool(
            re.search(r"(?:return\s*\(|=>\s*\(|=>\s*<|\bfunction\s+[A-Z])", cleaned_code)
        )

        if not (has_jsx and has_component_sig):
            target_file.write_text(STUB_COMPONENT_TSX, encoding="utf-8")
            return False

        react_named = {"useMemo", "useState", "useEffect", "useCallback", "useRef"}
        remotion_named = {
            "useCurrentFrame",
            "useVideoConfig",
            "interpolate",
            "spring",
            "staticFile",
            "Audio",
            "AbsoluteFill",
            "Sequence",
            "Img",
            "Series",
            "interpolateColors",
            "Easing",
        }
        lucide_named = {
            "Sparkles",
            "Activity",
            "Shield",
            "Zap",
            "Cpu",
            "Radio",
            "BarChart3",
            "Atom",
            "Clock",
            "Layers",
            "CheckCircle2",
            "Code2",
            "Rocket",
            "TrendingUp",
            "Flame",
            "Star",
            "AlertCircle",
            "Play",
            "Info",
            "Video",
            "Terminal",
            "Compass",
        }

        extra_namespace_aliases: List[str] = []

        # Parse import statements anchored at line start so prose/comments/strings aren't altered
        import_pattern = re.compile(
            r'^[ \t]*import\s+(?:(type)\s+)?([\s\S]*?)\s+from\s+["\']([^"\']+)["\'];?',
            re.MULTILINE,
        )
        for match in import_pattern.finditer(cleaned_code):
            is_type, imported_part, module = match.groups()
            if is_type:
                continue
            module = module.strip()

            ns_match = re.search(r"\*\s+as\s+([A-Za-z_][A-Za-z0-9_]*)", imported_part)
            if ns_match and module == "lucide-react":
                ns_name = ns_match.group(1)
                if ns_name != "LucideIcons":
                    extra_namespace_aliases.append(f"const {ns_name} = LucideIcons;")

            bracket_match = re.search(r"\{([\s\S]*?)\}", imported_part)
            if bracket_match:
                raw_items = re.sub(r"//.*?$|/\*[\s\S]*?\*/", "", bracket_match.group(1), flags=re.MULTILINE)
                names: List[str] = []
                for item in raw_items.split(","):
                    item = item.strip()
                    if not item or item.startswith("type "):
                        continue
                    names.append(re.sub(r"\s+", " ", item))
                if module == "react":
                    react_named.update(names)
                elif module == "remotion":
                    remotion_named.update(names)
                elif module == "lucide-react":
                    lucide_named.update(names)

        # Strip all import lines (including side-effect imports)
        sanitized_code = import_pattern.sub("", cleaned_code)
        sanitized_code = re.sub(
            r'^[ \t]*import\s+["\'][^"\']+["\'];?[ \t]*\r?\n?',
            "",
            sanitized_code,
            flags=re.MULTILINE,
        )
        # Strip any pre-existing hasCustomComponent declaration to avoid redeclare errors
        sanitized_code = re.sub(
            r"^[ \t]*export\s+const\s+hasCustomComponent\b[^;\n]*;?[ \t]*$",
            "",
            sanitized_code,
            flags=re.MULTILINE,
        ).strip()

        # Normalize export default forms before resolving component name
        default_export_name: Optional[str] = None

        m_def_fn = re.search(r"^[ \t]*export\s+default\s+function\s+([A-Z][A-Za-z0-9_]*)\s*\(", sanitized_code, flags=re.MULTILINE)
        if m_def_fn:
            default_export_name = m_def_fn.group(1)
            sanitized_code = re.sub(
                r"^[ \t]*export\s+default\s+function\s+([A-Z][A-Za-z0-9_]*)\s*\(",
                r"function \1(",
                sanitized_code,
                count=1,
                flags=re.MULTILINE,
            )
        elif re.search(r"^[ \t]*export\s+default\s+function\s*\(", sanitized_code, flags=re.MULTILINE):
            default_export_name = "__DefaultSceneComponent"
            sanitized_code = re.sub(
                r"^[ \t]*export\s+default\s+function\s*\(",
                "function __DefaultSceneComponent(",
                sanitized_code,
                count=1,
                flags=re.MULTILINE,
            )
        elif re.search(r"^[ \t]*export\s+default\s+(?=(?:\(|[a-zA-Z_]\w*\s*=>))", sanitized_code, flags=re.MULTILINE):
            default_export_name = "__DefaultSceneComponent"
            sanitized_code = re.sub(
                r"^[ \t]*export\s+default\s+",
                "const __DefaultSceneComponent = ",
                sanitized_code,
                count=1,
                flags=re.MULTILINE,
            )
        else:
            m_def_id = re.search(r"^[ \t]*export\s+default\s+([A-Za-z_][A-Za-z0-9_]*)\s*;?[ \t]*$", sanitized_code, flags=re.MULTILINE)
            if m_def_id:
                default_export_name = m_def_id.group(1)
                sanitized_code = re.sub(
                    r"^[ \t]*export\s+default\s+[A-Za-z_][A-Za-z0-9_]*\s*;?[ \t]*$",
                    "",
                    sanitized_code,
                    flags=re.MULTILINE,
                ).strip()

        # Prevent Identifier 'Clock' / 'Activity' already declared collisions when user defines custom helpers
        declared_locals = set(
            re.findall(
                r"\b(?:const|let|var|function|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b",
                sanitized_code,
            )
        )

        def _filter_collisions(named_set: set) -> List[str]:
            kept = []
            for entry in sorted(named_set):
                local_name = entry.split(" as ")[-1].strip()
                if local_name not in declared_locals:
                    kept.append(entry)
            return kept

        react_list = _filter_collisions(react_named)
        remotion_list = _filter_collisions(remotion_named)
        lucide_list = _filter_collisions(lucide_named)

        # Resolve the primary callable React component (explicitly rejecting plain objects like VideoConfig)
        target_comp: Optional[str] = None
        has_generated_already = bool(
            re.search(r"\bexport\s+(?:const|function)\s+GeneratedComponent\b", sanitized_code)
            and _binding_rhs_kind("GeneratedComponent", sanitized_code) != "value"
        )

        if has_generated_already:
            target_comp = "GeneratedComponent"
        elif re.search(r"\b(?:const|function)\s+GeneratedComponent\b", sanitized_code) and _binding_rhs_kind("GeneratedComponent", sanitized_code) != "value":
            sanitized_code += "\n\nexport { GeneratedComponent };"
            target_comp = "GeneratedComponent"
        elif default_export_name and _binding_rhs_kind(default_export_name, sanitized_code) != "value":
            target_comp = default_export_name
        else:
            candidates: List[Tuple[str, bool]] = []
            # 1) React.FC declarations
            for m in re.finditer(r"^[ \t]*(export\s+)?(?:const|let)\s+([A-Z][A-Za-z0-9_]*)\s*:\s*(?:React\.)?(?:FC|FunctionComponent)\b", sanitized_code, re.MULTILINE):
                is_exp, cname = bool(m.group(1)), m.group(2)
                if _binding_rhs_kind(cname, sanitized_code) != "value":
                    candidates.append((cname, is_exp))
            # 2) Function declarations
            for m in re.finditer(r"^[ \t]*(export\s+)?function\s+([A-Z][A-Za-z0-9_]*)\s*\(", sanitized_code, re.MULTILINE):
                is_exp, cname = bool(m.group(1)), m.group(2)
                if cname not in [c[0] for c in candidates]:
                    candidates.append((cname, is_exp))
            # 3) Arrow components
            for m in re.finditer(
                r"^[ \t]*(export\s+)?(?:const|let)\s+([A-Z][A-Za-z0-9_]*)\s*(?::[^=\n]+)?=\s*(?:\([^)]*\)|[a-zA-Z_]\w*)\s*(?::[^=\n]+)?=>",
                sanitized_code,
                re.MULTILINE,
            ):
                is_exp, cname = bool(m.group(1)), m.group(2)
                if cname not in [c[0] for c in candidates] and _binding_rhs_kind(cname, sanitized_code) != "value":
                    candidates.append((cname, is_exp))

            if candidates:
                scene_named = [
                    c for c in candidates
                    if re.search(r"(?:Generated|Scene|Video|Main|Short|Story|App|Comp)", c[0])
                ]
                exported = [c for c in (scene_named or candidates) if c[1]]
                chosen = (exported or scene_named or candidates)[-1]
                target_comp = chosen[0]

        if target_comp == "GeneratedComponent":
            sanitized_code += "\n\nexport const hasCustomComponent = true;\n"
        elif target_comp:
            sanitized_code += (
                f"\n\nconst __ResolvedGeneratedComponent: any = {target_comp};\n"
                "export const GeneratedComponent: React.FC<any> =\n"
                '  typeof __ResolvedGeneratedComponent === "function"\n'
                "    ? __ResolvedGeneratedComponent\n"
                "    : () => {\n"
                f'        throw new Error("Resolved symbol \'{target_comp}\' is not a React component function.");\n'
                "      };\n"
                "export const hasCustomComponent = true;\n"
            )
        else:
            # Raw JSX snippet fallback (only if not just a VideoConfig object)
            sanitized_code = (
                "export const GeneratedComponent: React.FC<any> = () => {\n"
                "  return (\n"
                "    <AbsoluteFill>\n"
                f"{sanitized_code}\n"
                "    </AbsoluteFill>\n"
                "  );\n"
                "};\n"
                "export const hasCustomComponent = true;\n"
            )

        header_imports = [
            "// @ts-nocheck",
            f'import React, {{ {", ".join(react_list)} }} from "react";' if react_list else 'import React from "react";',
            f'import {{ {", ".join(remotion_list)} }} from "remotion";' if remotion_list else "",
            f'import {{ {", ".join(lucide_list)} }} from "lucide-react";' if lucide_list else "",
            'import * as LucideIcons from "lucide-react";',
        ]
        header_imports.extend(extra_namespace_aliases)
        header_block = "\n".join(line for line in header_imports if line)

        final_tsx = f"{header_block}\n\n{sanitized_code}\n"
        target_file.write_text(final_tsx, encoding="utf-8")
        return True

    @staticmethod
    def _extract_remotion_error_summary(lines: List[str]) -> str:
        """Extracts concise, readable error lines from Remotion bundler/render stdout+stderr."""
        clean_lines = [ln.strip() for ln in lines if ln and ln.strip()]
        if not clean_lines:
            return "Remotion süreç çıktısı boş."

        err_markers = re.compile(
            r"(?:Error:|Minified React error|SyntaxError|ReferenceError|TypeError|"
            r"Module not found|Cannot find|interpolate\(\)|Failed to compile|TS\d{4}:|"
            r"ERROR in|Expected |is not a function|cancelRender|invariant=)",
            re.IGNORECASE,
        )
        matched = [ln for ln in clean_lines if err_markers.search(ln)]
        if matched:
            return "\n".join(matched[:8])[:1200]
        return "\n".join(clean_lines[-8:])[:1200]

    def _run_preflight_still(
        self,
        comp_id: str,
        props_file: Path,
        scratch_dir: Path,
    ) -> None:
        """Runs a fast Frame-0 `remotion still` smoke test to catch compile/React errors early."""
        remotion_dir = self.base_dir / "remotion"
        public_dir = remotion_dir / "public"
        tmp_png = scratch_dir / f"preflight_{uuid.uuid4().hex[:8]}.png"
        cmd = [
            "npx",
            "remotion",
            "still",
            "src/index.ts",
            comp_id,
            str(tmp_png.resolve()),
            "--frame=0",
            f"--props={str(props_file.resolve())}",
            f"--public-dir={str(public_dir.resolve())}",
        ]
        try:
            res = subprocess.run(
                cmd,
                cwd=str(remotion_dir),
                capture_output=True,
                text=True,
                timeout=120,
            )
            rc = getattr(res, "returncode", None)
            if isinstance(rc, int) and rc != 0:
                combined = ((getattr(res, "stdout", "") or "") + "\n" + (getattr(res, "stderr", "") or "")).splitlines()
                summary = self._extract_remotion_error_summary(combined)
                raise CodeVideoRenderError(
                    f"Ön-doğrulama (Frame 0) başarısız: {summary}",
                    error_type="runtime_error",
                    error_detail=summary,
                )
        finally:
            tmp_png.unlink(missing_ok=True)

    def verify_image_relevance(
        self,
        img: Any,
        query: str,
        channel_category: str,
        topic_title: str = "",
    ) -> Tuple[bool, float, str]:
        """
        Uses cached singleton CLIP zero-shot classification to block off-topic
        stock leaks (dogs, gadgets/Walkmans, science diagrams, cartoons, watermarks).
        """
        try:
            import torch
            from src.core.asset_validator import AssetValidator

            validator = AssetValidator()
            if not validator._load_vision_model():
                return True, 0.5, "clip_unavailable"
            model = validator._vision_model
            proc = validator._vision_processor
            device = validator._device
        except Exception as exc:
            logger.debug(f"[CODE-VIDEO] CLIP gate unavailable, passing with rule filters: {exc}")
            return True, 0.5, "clip_unavailable"

        cat = (channel_category or "general").strip().lower()
        profile = CATEGORY_CLIP_PROFILES.get(cat, CATEGORY_CLIP_PROFILES["general"])
        min_pos = float(profile.get("min_pos", 0.45))

        context_str = " ".join(
            [s.strip() for s in (topic_title or "", query or "") if s and s.strip()]
        )
        clean_ctx = re.sub(r"[^a-zA-Z0-9\s'-]", " ", context_str).strip()
        clean_ctx = " ".join(clean_ctx.split()[:14])
        ctx_low = clean_ctx.lower()

        pos_labels: List[str] = list(profile.get("positives") or [])
        if clean_ctx:
            pos_labels.append(f"a real authentic photograph clearly depicting {clean_ctx}")

        neg_labels: List[str] = [
            "a cartoon, anime, vector graphic, watermarked stock photo, or unrelated random object"
        ]
        # Only skip pet negative when a pet animal is explicitly requested (avoids "Larry Bird" false skip)
        if not any(w in ctx_low for w in ("dog", "puppy", "terrier", "cat", "kitten", "pet", "wildlife", "animal")):
            neg_labels.append("a photograph of a dog, cat, puppy, terrier, or household pet")
        if cat != "tech" and not any(
            w in ctx_low for w in ("walkman", "cassette", "radio", "gadget", "headphone", "laptop", "phone", "microchip", "device")
        ):
            neg_labels.append("a photograph of an electronic gadget, cassette player, walkman, or consumer product")
        if not any(w in ctx_low for w in ("diagram", "chart", "map", "infographic", "blueprint", "geometry")):
            neg_labels.append("a scientific diagram, chart, map, box score text sheet, or scanned paper document")

        labels = pos_labels + neg_labels
        try:
            rgb_img = img.convert("RGB")
            inputs = proc(text=labels, images=rgb_img, return_tensors="pt", padding=True, truncation=True).to(device)
            with torch.no_grad():
                probs = model(**inputs).logits_per_image.softmax(dim=-1)[0].cpu().tolist()
            n_pos = len(pos_labels)
            pos_score = float(sum(probs[:n_pos]))
            neg_probs = probs[n_pos:]
            neg_max = float(max(neg_probs)) if neg_probs else 0.0
            worst_neg_idx = neg_probs.index(neg_max) if neg_probs else 0
            worst_neg = neg_labels[worst_neg_idx] if neg_labels else ""
            is_valid = (pos_score >= min_pos) and (pos_score > neg_max)
            reason = "ok" if is_valid else f"pos={pos_score:.3f} < threshold/neg ({worst_neg[:40]}={neg_max:.3f})"
            return is_valid, round(pos_score, 3), reason
        except Exception as infer_err:
            logger.debug(f"[CODE-VIDEO] CLIP relevance check skipped on error: {infer_err}")
            return True, 0.5, "clip_error"

    def resolve_scene_media(
        self,
        media_queries: List[Dict[str, Any]],
        custom_images: Optional[Dict[str, str]],
        media_mode: str,
        channel_category: str,
        now_ts: str,
        public_media_dir: Path,
        is_vertical: bool = True,
        topic_title: str = "",
    ) -> Dict[str, str]:
        """
        Resolves hybrid scene media for Remotion TSX components:
        1. Persists Gemini-generated base64 scene illustrations (custom_images)
        2. Fetches unique, non-watermarked real web photos via Wikipedia -> Wikimedia -> Openverse -> DDG -> Safe-Pixabay
        3. Enforces MD5 + perceptual dHash deduplication and CLIP semantic relevance gate.
        """
        resolved: Dict[str, str] = {}
        self._last_media_audit: List[Dict[str, Any]] = []
        mode = (media_mode or "auto").lower().strip()
        if mode == "none":
            return resolved

        public_media_dir.mkdir(parents=True, exist_ok=True)

        # Step A: Save Gemini AI base64 images
        if custom_images and isinstance(custom_images, dict):
            for raw_key, raw_b64 in list(custom_images.items())[:6]:
                if not raw_b64 or not isinstance(raw_b64, str):
                    continue
                safe_key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(raw_key))[:40]
                if not safe_key:
                    continue
                try:
                    b64_payload = raw_b64.split(",", 1)[1] if "," in raw_b64 else raw_b64
                    raw_bytes = base64.b64decode(b64_payload, validate=False)
                    if len(raw_bytes) < 200:
                        continue
                    out_name = f"code_ai_{now_ts}_{safe_key}.jpg"
                    out_path = public_media_dir / out_name
                    try:
                        from PIL import Image
                        img = Image.open(BytesIO(raw_bytes)).convert("RGB")
                        img.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
                        img.save(out_path, format="JPEG", quality=92)
                    except Exception:
                        out_path.write_bytes(raw_bytes)
                    resolved[str(raw_key)] = f"media/{out_name}"
                    self._last_media_audit.append({"key": str(raw_key), "source": "custom_base64", "score": 1.0, "query": "ai_image"})
                except Exception as img_err:
                    logger.warning(f"[CODE-VIDEO] Failed to decode custom_image '{raw_key}': {img_err}")

        # Step B: Decide whether web photo fetching should run for remaining mediaQueries
        should_fetch_web = (
            mode == "web"
            or (mode == "auto" and (channel_category in WEB_PHOTO_CATEGORIES or bool(media_queries)))
            or (mode == "gemini_ai" and bool(media_queries))
        )
        if not should_fetch_web or not media_queries:
            return resolved

        # Step C: Web image fetch using Wikipedia / Wikimedia / Openverse / DDG / Safe-Pixabay + CLIP Quality Gate
        try:
            import requests
            from PIL import Image, ImageStat
            from src.core.asset_fetcher import (
                AssetFetcher,
                COMMERCIAL_STOCK_DOMAINS,
                BROWSER_USER_AGENT,
                WIKIMEDIA_USER_AGENT,
            )
            from src.core.asset_validator import AssetValidator
            fetcher = AssetFetcher()
        except Exception as imp_err:
            logger.warning(f"[CODE-VIDEO] AssetFetcher unavailable for web media: {imp_err}")
            return resolved

        used_urls = set()
        used_md5s = set()
        used_dhashes: List[str] = []

        # Pre-fetch Wikipedia entity photos once for the main topic so all scenes can draw distinct photos
        topic_wiki_urls: List[str] = []
        if topic_title and topic_title.strip():
            try:
                topic_wiki_urls = fetcher.search_wikipedia_entity_images(topic_title.strip(), limit=10) or []
            except Exception:
                topic_wiki_urls = []

        safe_pix_queries = CATEGORY_SAFE_PIXABAY_QUERIES.get(
            (channel_category or "general").strip().lower(),
            CATEGORY_SAFE_PIXABAY_QUERIES["general"],
        )
        req_pix_tags = CATEGORY_PIXABAY_REQUIRED_TAGS.get((channel_category or "").strip().lower())

        for q_idx, entry in enumerate(list(media_queries)[:6]):
            key = str(entry.get("key") or "").strip()
            query = str(entry.get("query") or "").strip()
            fb_query = str(entry.get("fallbackQuery") or "").strip()
            if not key or not query or key in resolved:
                continue

            safe_key = re.sub(r"[^a-zA-Z0-9_-]", "_", key)[:40]
            saved = False

            def _try_candidate(source_name: str, url: str, active_q: str) -> bool:
                if not url or url in used_urls:
                    return False
                low_url = url.lower()
                if any(dom in low_url for dom in COMMERCIAL_STOCK_DOMAINS):
                    return False
                if low_url.split("?")[0].endswith((".svg", ".gif", ".ico", ".pdf", ".tif", ".tiff")):
                    return False
                try:
                    req_headers = {
                        "User-Agent": WIKIMEDIA_USER_AGENT if source_name in ("wikipedia", "wikimedia", "openverse") else BROWSER_USER_AGENT,
                    }
                    if source_name == "duckduckgo":
                        req_headers["Referer"] = "https://duckduckgo.com/"
                    resp = requests.get(url, headers=req_headers, timeout=9)
                    if resp.status_code != 200 or len(resp.content) < 12000:
                        return False

                    raw_md5 = hashlib.md5(resp.content).hexdigest()
                    if raw_md5 in used_md5s:
                        return False

                    img = Image.open(BytesIO(resp.content)).convert("RGB")
                    w, h = img.size
                    if min(w, h) < 360:
                        return False
                    ratio = w / float(max(1, h))
                    if ratio < 0.35 or ratio > 2.8:
                        return False
                    avg_std = sum(v ** 0.5 for v in ImageStat.Stat(img).var) / 3.0
                    if avg_std < 10.0:
                        return False

                    d_hash = AssetValidator.compute_dhash(img)
                    if d_hash and any(AssetValidator.hamming_distance(d_hash, prev) <= 8 for prev in used_dhashes):
                        logger.info(f"🔁 [MEDIA-SHIELD] Duplicate/near-dup perceptual hash skipped ({source_name}): {key}")
                        return False

                    ok_rel, rel_score, rel_reason = self.verify_image_relevance(
                        img,
                        query=active_q,
                        channel_category=channel_category,
                        topic_title=topic_title,
                    )
                    if not ok_rel:
                        logger.info(f"🛡️ [MEDIA-SHIELD] Rejected off-topic candidate ({source_name}, {rel_reason}) for {key}")
                        return False

                    img.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
                    out_name = f"code_web_{now_ts}_{safe_key}.jpg"
                    out_path = public_media_dir / out_name
                    img.save(out_path, format="JPEG", quality=90)

                    used_urls.add(url)
                    used_md5s.add(raw_md5)
                    if d_hash:
                        used_dhashes.append(d_hash)
                    resolved[key] = f"media/{out_name}"
                    self._last_media_audit.append({
                        "key": key,
                        "source": source_name,
                        "score": rel_score,
                        "query": active_q,
                        "url": url[:180],
                    })
                    return True
                except Exception:
                    return False

            # Tier 1-4: Authoritative & CC sources (Wikipedia -> Wikimedia -> Openverse -> DuckDuckGo)
            for q_text in [q for q in (query, fb_query) if q]:
                tagged_candidates: List[Tuple[str, str]] = []
                try:
                    for wu in fetcher.search_wikipedia_entity_images(q_text, limit=6) or []:
                        tagged_candidates.append(("wikipedia", wu))
                    for twu in topic_wiki_urls:
                        tagged_candidates.append(("wikipedia", twu))
                    for wmu in fetcher.search_wikimedia_commons(q_text, limit=8) or []:
                        tagged_candidates.append(("wikimedia", wmu))
                    for ovu in fetcher.search_openverse_images(q_text, limit=6) or []:
                        tagged_candidates.append(("openverse", ovu))
                    for ddu in fetcher.search_duckduckgo_images(q_text, limit=6) or []:
                        tagged_candidates.append(("duckduckgo", ddu))
                except Exception as s_err:
                    logger.debug(f"[CODE-VIDEO] Web search error for '{q_text}': {s_err}")

                seen_local = set()
                for src_name, cand_u in tagged_candidates:
                    if not cand_u or cand_u in seen_local:
                        continue
                    seen_local.add(cand_u)
                    if _try_candidate(src_name, cand_u, q_text):
                        saved = True
                        break
                if saved:
                    break

            # Tier 5: Category-clean Pixabay LAST RESORT (never passes raw team/decade strings like 'Boston 1980s')
            if not saved:
                safe_q = safe_pix_queries[q_idx % len(safe_pix_queries)]
                try:
                    pix_urls = fetcher.search_pixabay_photos(
                        safe_q,
                        limit=6,
                        required_tags=req_pix_tags,
                    ) or []
                    for pu in pix_urls:
                        if _try_candidate("pixabay", pu, safe_q):
                            saved = True
                            break
                except Exception as px_err:
                    logger.debug(f"[CODE-VIDEO] Pixabay safe fallback error: {px_err}")

        return resolved

    def resolve_bgm_track(
        self,
        bgm_track: Optional[str],
        channel_category: str,
        now_ts: str,
        public_media_dir: Path,
        topic_text: str = "",
        title: str = "",
        channel_id: str = "default",
        duration_sec: float = 30.0,
        work_dir: Optional[Path] = None,
    ) -> Optional[str]:
        """Resolves dynamic Openverse/cached BGM (with auto-attribution) or an explicit static track."""
        raw_track = (bgm_track or "").strip()
        self._last_bgm_package: Dict[str, Any] = {
            "path": None,
            "track_id": "",
            "track_title": "",
            "source": "none",
            "credits": [],
            "attribution_text": "",
            "multi_mood": False,
        }
        if raw_track.lower() in ("none", "off", "yok", "false", "0"):
            return None

        if not raw_track or raw_track.lower() in ("auto", "dynamic", "otomatik"):
            try:
                from src.dynamic_audio_provider import resolve_dynamic_bgm_package
                pkg = resolve_dynamic_bgm_package(
                    topic=topic_text,
                    title=title,
                    category=channel_category,
                    channel_id=channel_id,
                    duration_sec=float(duration_sec or 30.0),
                    work_dir=work_dir or (self.base_dir / "scratch"),
                    base_dir=self.base_dir,
                    allow_cc_by=True,
                    prefer_multi_mood=True,
                )
                self._last_bgm_package = pkg
                dyn_p = pkg.get("path")
                if dyn_p and Path(dyn_p).exists() and Path(dyn_p).stat().st_size > 4096:
                    public_media_dir.mkdir(parents=True, exist_ok=True)
                    src_p = Path(dyn_p)
                    safe_tid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(pkg.get("track_id") or "dynamic"))[:32]
                    ext_b = src_p.suffix if src_p.suffix.lower() in (".mp3", ".wav") else ".mp3"
                    pub_bgm = public_media_dir / f"code_bgm_{now_ts}_{safe_tid}{ext_b}"
                    shutil.copy2(str(src_p), str(pub_bgm))
                    return f"media/{pub_bgm.name}"
            except Exception as dyn_err:
                logger.warning(f"[CODE-VIDEO] Dynamic BGM lookup fallback: {dyn_err}")

        track_id = (raw_track if raw_track.lower() not in ("auto", "dynamic", "otomatik") else "") or CATEGORY_DEFAULT_BGM.get(channel_category, "lofi_storyteller")
        if not track_id:
            return None

        candidate_files = [
            self.base_dir / "assets" / "music" / f"{track_id}.mp3",
            self.base_dir / "config" / "bgm" / f"{track_id}.mp3",
            self.base_dir / "audio_cache" / f"{track_id}.mp3",
        ]
        found_path: Optional[Path] = next(
            (p for p in candidate_files if p.exists() and p.stat().st_size > 10240),
            None,
        )

        if not found_path:
            try:
                from audio_library import download_track
                found_path = download_track(track_id, self.base_dir / "audio_cache")
            except Exception as bgm_err:
                logger.warning(f"[CODE-VIDEO] BGM track '{track_id}' download/lookup failed: {bgm_err}")

        if found_path and found_path.exists() and found_path.stat().st_size > 10240:
            public_media_dir.mkdir(parents=True, exist_ok=True)
            safe_tid = re.sub(r"[^a-zA-Z0-9_-]", "_", track_id)[:32]
            pub_bgm = public_media_dir / f"code_bgm_{now_ts}_{safe_tid}.mp3"
            shutil.copy2(str(found_path), str(pub_bgm))
            self._last_bgm_package = {
                "path": found_path,
                "track_id": track_id,
                "track_title": track_id.replace("_", " ").title(),
                "source": "local_static",
                "credits": [],
                "attribution_text": "",
                "multi_mood": False,
            }
            return f"media/{pub_bgm.name}"
        return None

    @staticmethod
    def _extract_storyboard_json(code: Optional[str]) -> Optional[Dict[str, Any]]:
        if not code:
            return None
        m = re.search(r"#\s*STORYBOARD_JSON\s*\n\s*(\{[\s\S]*\})", code)
        if not m:
            m = re.search(r"STORYBOARD_JSON\s*=\s*(\{[\s\S]*?\})\s*(?:$|```)", code)
        if not m:
            return None
        try:
            parsed = json.loads(m.group(1).strip())
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    @staticmethod
    def _extract_blender_meta_json(blender_code: Optional[str]) -> Dict[str, Any]:
        """Extracts metadata from `# BLENDER_META_JSON {...}` or `# CITY_DIRECTOR_JSON` screenplay."""
        if not blender_code:
            return {}
        for line in blender_code.splitlines():
            m = re.match(r"^\s*#\s*BLENDER_META_JSON\s+(\{.*\})\s*$", line)
            if not m:
                continue
            try:
                parsed = json.loads(m.group(1).strip())
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue
        try:
            from src.modules.code_to_video.city_director import extract_city_director_json, is_city_director_payload
            if is_city_director_payload(blender_code):
                spec = extract_city_director_json(blender_code)
                if isinstance(spec, dict):
                    return {
                        k: spec[k]
                        for k in ("voiceText", "title", "description", "tags", "hashtags", "overlayCaptions", "impactFlashFrames", "watermarkText")
                        if spec.get(k)
                    }
        except Exception:
            pass
        return {}

    @staticmethod
    def _extract_story_scenes_json(code: Optional[str]) -> Optional[Dict[str, Any]]:
        """Extracts optional ```story-scenes-json``` block containing custom_sets and scene_beats."""
        if not code:
            return None
        patterns = [
            r"```story-scenes-json\s*\r?\n([\s\S]*?)```",
            r"#\s*STORY_SCENES_JSON\s*\r?\n\s*(\{[\s\S]*?\})\s*(?:$|```)",
            r"STORY_SCENES_JSON\s*=\s*(\{[\s\S]*?\})\s*(?:$|```)",
        ]
        for pat in patterns:
            m = re.search(pat, code, re.IGNORECASE)
            if not m:
                continue
            try:
                parsed = json.loads(m.group(1).strip())
                if isinstance(parsed, dict) and ("custom_sets" in parsed or "scene_beats" in parsed):
                    return parsed
            except Exception:
                continue
        return None

    def render_code_video(
        self,
        channel_id: str,
        prompt_topic: str,
        style_preset: str = "visual_explainer",
        code: Optional[str] = None,
        is_vertical: bool = True,
        fps: int = 60,
        duration_sec: float = 30.0,
        voice_clone_id: str = "vc_1792868444",
        progress_cb: Optional[Callable[[str, int], None]] = None,
        language: Optional[str] = None,
        voice_text: Optional[str] = None,
        group_id: Optional[str] = None,
        row_id: Optional[str] = None,
        plan_title: Optional[str] = None,
        keywords: Optional[str] = None,
        bgm_track: Optional[str] = None,
        media_mode: str = "auto",
        custom_images: Optional[Dict[str, str]] = None,
        bgm_level: str = "balanced",
        show_subtitles: bool = True,
        series_folder: Optional[str] = None,
        series_title: Optional[str] = None,
        episode_number: Optional[int] = None,
        total_episodes: Optional[int] = None,
        seo_description: Optional[str] = None,
        seo_tags: Optional[List[str]] = None,
        visual_engine: str = "auto",
        blender_code: Optional[str] = None,
        presentation_mode: Optional[str] = None,
        use_story_voice_cast: Optional[bool] = None,
        narration_style: Optional[str] = None,
        interactive_choice_ending: Optional[bool] = None,
        scene_beats: Optional[List[Dict[str, Any]]] = None,
        custom_sets: Optional[Dict[str, Any]] = None,
        storyboard_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Renders a programmatic video using Remotion, resolves hybrid web/AI scene media,
        masters voice + BGM with sidechain ducking, extracts Whisper word captions,
        and delivers completed video to output/{channel_id}/yuklenecek/.
        """
        def update_progress(msg: str, pct: int):
            if progress_cb:
                try:
                    progress_cb(msg, pct)
                except Exception:
                    pass

        update_progress("Kod güvenlik kontrolü ve ortam doğrulaması yapılıyor...", 8)

        if code:
            ok, reason = self.validate_code(code)
            if not ok:
                raise CodeVideoRenderError(reason, error_type="validation_error", error_detail=reason)

        is_standalone = channel_id in ("standalone_zero_to_one", "zero_to_one", "genel", "genel_video")
        resolved_group_id: Optional[str] = group_id
        effective_channel_id = "genel_kodla_video" if is_standalone else channel_id

        from src.channel_manager import ChannelManager
        ch_mgr = ChannelManager()
        group_cfg: Dict[str, Any] = {}

        if not is_standalone and (channel_id.startswith("group:") or resolved_group_id):
            resolved_group_id = resolved_group_id or channel_id.split("group:", 1)[1]
            group_cfg = ch_mgr.get_group(resolved_group_id) or {}
            member_ids = group_cfg.get("channel_ids", [])
            picked_member = None
            if language and member_ids:
                req_l = language.lower().strip()
                for mcid in member_ids:
                    mc = ch_mgr.get_channel(mcid) or {}
                    mc_lang = (mc.get("language") or "").lower()
                    if mc_lang == req_l or mc_lang.startswith(req_l):
                        picked_member = mcid
                        break
            effective_channel_id = picked_member or (member_ids[0] if member_ids else resolved_group_id)

        ch_cfg = ch_mgr.get_channel(effective_channel_id) or {} if not is_standalone else {}
        channel_category = ch_cfg.get("topic_category") or group_cfg.get("topic_category") or "general"

        is_story_channel = (
            (channel_category or "").lower() in ("story", "masal", "hikaye", "hikaye_masal")
            or style_preset == "storybook_noir"
        )
        story_profile: Dict[str, Any] = {}
        if not is_standalone:
            try:
                story_profile = ch_mgr.get_story_profile(effective_channel_id)
            except Exception:
                story_profile = {}
        if not story_profile and is_story_channel:
            from src.channel_manager import DEFAULT_STORY_PROFILE
            story_profile = json.loads(json.dumps(DEFAULT_STORY_PROFILE))

        if presentation_mode and isinstance(story_profile, dict):
            story_profile["presentation_mode"] = str(presentation_mode).strip().lower()
        if narration_style and isinstance(story_profile, dict):
            story_profile["narration_style"] = str(narration_style).strip()
        if interactive_choice_ending is not None and isinstance(story_profile, dict):
            story_profile["interactive_choice_ending"] = bool(interactive_choice_ending)

        active_narr_style = str((story_profile or {}).get("narration_style") or "staccato_hud_ab").strip()
        active_pres_mode = str(story_profile.get("presentation_mode") or "host_bookends").strip().lower() if story_profile else "host_bookends"
        eff_visual_engine = (visual_engine or "auto").strip().lower()
        if eff_visual_engine in ("auto", ""):
            if is_story_channel:
                eff_visual_engine = str(story_profile.get("visual_engine") or "egghead_toon_story").strip().lower()
            else:
                eff_visual_engine = "remotion"

        if eff_visual_engine == "egghead_toon_story":
            fps = int((story_profile or {}).get("egghead_fps") or 30)
        elif eff_visual_engine == "puppet_comedy":
            fps = 30
            is_vertical = True

        if language:
            channel_lang = language.lower().strip()
        elif is_standalone:
            channel_lang = (
                "en"
                if (
                    prompt_topic
                    and any(
                        w in prompt_topic.lower().split()
                        for w in ["the", "and", "of", "in", "to", "is", "a", "for", "on", "with", "how", "why"]
                    )
                )
                else "tr"
            )
        else:
            channel_lang = ch_cfg.get("language") or (
                ch_cfg.get("languages", ["tr"])[0] if ch_cfg.get("languages") else "tr"
            )

        if is_standalone:
            channel_name = "✨ Genel / Özgür Video (0'dan Üretim)"
            effective_clone = voice_clone_id or "vc_1792868444"
        else:
            channel_name = ch_cfg.get("name", effective_channel_id)
            story_narrator = (story_profile or {}).get("voice_cast", {}).get("narrator")
            if is_story_channel and story_narrator and (not voice_clone_id or voice_clone_id == "vc_1792868444"):
                effective_clone = story_narrator
            else:
                effective_clone = voice_clone_id or ch_cfg.get("voice_clone_id") or "vc_1792868444"

        cfg_meta = self.extract_video_config_metadata(code) if code else {}
        blender_meta = self._extract_blender_meta_json(blender_code)
        if blender_meta:
            for mk in ("voiceText", "title", "description", "tags", "hashtags", "overlayCaptions", "impactFlashFrames", "watermarkText"):
                if not cfg_meta.get(mk) and blender_meta.get(mk):
                    cfg_meta[mk] = blender_meta[mk]
        extracted_scenes = self._extract_story_scenes_json(code) or {}
        eff_custom_sets = custom_sets if custom_sets is not None else (extracted_scenes.get("custom_sets") or cfg_meta.get("customSets"))
        eff_scene_beats = scene_beats if scene_beats is not None else (extracted_scenes.get("scene_beats") or cfg_meta.get("sceneBeats"))
        from src.modules.code_to_video.story_voice_cast import sanitize_story_narration, sanitize_story_title
        effective_title = sanitize_story_title((plan_title or "").strip() or cfg_meta.get("title") or prompt_topic) or "Yeni Hikaye"

        # 0. Fail-Fast Blender 3D validation BEFORE spending minutes on Chatterbox TTS!
        precompiled_blender_py: Optional[str] = None
        is_city_json_input = False
        if eff_visual_engine == "blender_3d_cartoon":
            from src.modules.code_to_video.blender_story_engine import BlenderStoryEngine, validate_blender_code
            from src.modules.code_to_video.city_director import is_city_director_payload

            pre_b_eng = BlenderStoryEngine(base_dir=self.base_dir)
            if not pre_b_eng.is_available():
                raise CodeVideoRenderError(
                    "Tam 3B Blender Çizgi Film motoru (Blender 5.0+) bu cihazda hazır değil.",
                    error_type="runtime_error",
                    error_detail="BlenderStoryEngine prerequisites unavailable for blender_3d_cartoon",
                )
            raw_b_code = (blender_code or "").strip()
            if not raw_b_code:
                raise CodeVideoRenderError(
                    "Gemini'den bu hikayeye özel # CITY_DIRECTOR_JSON / # BLENDER_SCENE_CODE kodu gelmedi — lütfen eklentideki 'Kodu Gör / Düzenle' alanını kontrol edin.",
                    error_type="validation_error",
                    error_detail="blender_code is empty for blender_3d_cartoon",
                )
            is_city_json_input = is_city_director_payload(raw_b_code)
            try:
                precompiled_blender_py = pre_b_eng.resolve_scene_script(raw_b_code)
            except ValueError as conv_err:
                raise CodeVideoRenderError(
                    str(conv_err),
                    error_type="validation_error",
                    error_detail=str(conv_err),
                )
            ok_b, reason_b = validate_blender_code(precompiled_blender_py or "")
            if not ok_b:
                raise CodeVideoRenderError(
                    reason_b,
                    error_type="validation_error",
                    error_detail=reason_b,
                )

        now_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug_preset = style_preset.replace("_", "-")
        row_tag = f"_row{re.sub(r'[^a-zA-Z0-9_-]', '', str(row_id))}" if row_id else ""
        folder_name = f"code_vid_{now_ts}_{effective_channel_id}{row_tag}_{slug_preset}"

        # 1. Output & scratch directories
        safe_series_slug = (
            re.sub(r"[^a-zA-Z0-9_-]", "_", series_folder).strip("_")[:80]
            if series_folder
            else None
        )
        if safe_series_slug and episode_number:
            series_dir = self.base_dir / "output" / effective_channel_id / "yuklenecek" / safe_series_slug
            series_dir.mkdir(parents=True, exist_ok=True)
            upload_dir = series_dir / f"bolum_{int(episode_number)}"
            series_meta_file = series_dir / "series_meta.json"
            series_meta_payload = {
                "series_folder": safe_series_slug,
                "series_title": (series_title or effective_title).strip(),
                "total_episodes": int(total_episodes or episode_number),
                "channel_id": effective_channel_id,
                "channel_name": channel_name,
                "language": channel_lang,
                "is_vertical": bool(is_vertical),
                "style_preset": style_preset,
                "updated_at": datetime.now().isoformat(),
            }
            series_meta_file.write_text(json.dumps(series_meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            upload_dir = self.base_dir / "output" / effective_channel_id / "yuklenecek" / folder_name

        upload_dir.mkdir(parents=True, exist_ok=True)
        final_video_path = upload_dir / "final.mp4"
        thumbnail_path = upload_dir / "thumbnail.jpg"

        scratch_dir = self.base_dir / "scratch"
        scratch_dir.mkdir(parents=True, exist_ok=True)
        props_file = scratch_dir / f"code_video_props_{uuid.uuid4().hex[:8]}.json"
        master_vox_path = scratch_dir / f"vox_master_{uuid.uuid4().hex[:8]}.wav"

        remotion_dir = self.base_dir / "remotion"
        public_media_dir = remotion_dir / "public" / "media"

        try:
            if eff_visual_engine == "puppet_comedy":
                from src.modules.puppet_comedy.produce import produce_episode, sanitize_episode_dict

                update_progress("🎭 2D Kukla Komedi bölümü hazırlanıyor & render ediliyor...", 20)
                raw_ep = dict(storyboard_override) if isinstance(storyboard_override, dict) else {}
                ep_dict = sanitize_episode_dict(
                    raw_ep,
                    fallback_title=effective_title,
                    fallback_text=(voice_text or cfg_meta.get("voiceText") or prompt_topic or effective_title),
                    language=channel_lang,
                    show_subtitles=show_subtitles,
                    bgm_level=bgm_level,
                )
                (upload_dir / "episode.json").write_text(
                    json.dumps(ep_dict, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                produce_episode(
                    ep_dict,
                    out_override=str(final_video_path),
                    dry_run_silence=bool(raw_ep.get("_dry_run_silence")),
                )
                if not final_video_path.exists() or final_video_path.stat().st_size == 0:
                    raise CodeVideoRenderError(
                        "2D Kukla Komedi render çıktısı oluşturulamadı.",
                        error_type="runtime_error",
                        error_detail=f"Missing or empty {final_video_path}",
                    )
                update_progress("Kapak resmi çıkarılıyor & paket tamamlanıyor...", 94)
                eff_dur = self.measure_audio_duration(final_video_path) or float(duration_sec or 30.0)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-ss", str(min(2.0, eff_dur / 2.0)),
                        "-i", str(final_video_path), "-vframes", "1", "-q:v", "2", str(thumbnail_path),
                    ],
                    capture_output=True,
                )
                plan_marked = False
                if row_id and not is_standalone:
                    try:
                        from src.content_planner import ContentPlanner
                        ch_planner = ContentPlanner(self.base_dir / "output" / effective_channel_id)
                        if ch_planner.plan_exists():
                            plan_marked = ch_planner.mark_as_produced(row_id) or plan_marked
                        if resolved_group_id:
                            grp_planner = ContentPlanner(self.base_dir / "output" / "groups" / resolved_group_id)
                            if grp_planner.plan_exists():
                                plan_marked = grp_planner.mark_as_produced(row_id) or plan_marked
                    except Exception as plan_err:
                        logger.warning(f"[CODE-VIDEO] Plan row #{row_id} mark_as_produced failed: {plan_err}")

                narr_joined = " ".join(
                    str((b.get("speech") or {}).get("text") or "").strip()
                    for b in ep_dict.get("beats", [])
                    if isinstance(b.get("speech"), dict)
                ).strip()
                final_tags = [t.strip() for t in (seo_tags or []) if str(t).strip()] or [effective_title]
                created_iso = datetime.now().isoformat()
                delivery_meta = {
                    "id": folder_name,
                    "row_id": str(row_id) if row_id else None,
                    "group_id": resolved_group_id,
                    "title": ep_dict["title"],
                    "display_title": f"{ep_dict['title']} | {channel_name}",
                    "description": (seo_description or "").strip() or f"{ep_dict['title']}\n\n{narr_joined[:220]}",
                    "narration": narr_joined,
                    "keywords": final_tags,
                    "tags": final_tags,
                    "bgm_track": None if (bgm_level or "") == "off" else ep_dict.get("bgm"),
                    "bgm_level": ep_dict.get("bgm_level"),
                    "show_subtitles": bool(ep_dict.get("show_subtitles", True)),
                    "plan_marked_produced": plan_marked,
                    "channel_id": effective_channel_id,
                    "channel_name": channel_name,
                    "language": channel_lang,
                    "shorts_mode": True,
                    "series_folder": safe_series_slug,
                    "series_title": (series_title or "").strip() or None,
                    "episode_number": int(episode_number) if episode_number else None,
                    "total_episodes": int(total_episodes) if total_episodes else None,
                    "video_path": str(final_video_path),
                    "delivered_video_path": str(final_video_path),
                    "final_video_path": str(final_video_path),
                    "thumbnail_path": str(thumbnail_path) if thumbnail_path.exists() else None,
                    "voice_clone_id": effective_clone,
                    "fps": 30,
                    "duration": round(eff_dur, 2),
                    "visual_engine": "puppet_comedy",
                    "created_at": created_iso,
                    "status": "ready_to_upload",
                    "category": "yuklenecek",
                }
                (upload_dir / "meta.json").write_text(json.dumps(delivery_meta, ensure_ascii=False, indent=2), encoding="utf-8")
                (upload_dir / "metadata.json").write_text(json.dumps({
                    "title": ep_dict["title"],
                    "description": delivery_meta["description"],
                    "tags": final_tags,
                    "narration": narr_joined,
                    "language": channel_lang,
                    "created_at": created_iso,
                    "shorts_mode": True,
                    "thumbnail_path": delivery_meta["thumbnail_path"],
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                (upload_dir / "video_info.json").write_text(json.dumps({
                    "title": ep_dict["title"],
                    "description": delivery_meta["description"],
                    "tags": final_tags,
                    "shorts_mode": True,
                    "duration_sec": round(eff_dur, 2),
                    "resolution": "1080x1920",
                    "uploaded_youtube": False,
                    "uploaded_instagram": False,
                    "uploaded_tiktok": False,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                update_progress("✅ 2D Kukla Komedi videosu 'Yüklenecek'e teslim edildi!", 100)
                return delivery_meta

            # 2. Narration text extraction & Chatterbox cloned voice synthesis
            explicit_voice_input = (
                (voice_text or "").strip()
                or (cfg_meta.get("voiceText") or "").strip()
            )
            skip_cartoon_tts = (eff_visual_engine == "blender_3d_cartoon" and not explicit_voice_input)
            voice_audio_path = scratch_dir / f"voice_{uuid.uuid4().hex[:8]}.wav"

            narration_text = sanitize_story_narration(explicit_voice_input)
            if not narration_text and not skip_cartoon_tts:
                if channel_lang.startswith("tr"):
                    narration_text = (
                        f"{effective_title} hakkında bilmeniz gereken en çarpıcı gerçekler."
                    )
                else:
                    narration_text = (
                        f"Here is what you need to know about {effective_title}."
                    )

            speaker_timeline: List[Dict[str, Any]] = []
            amplitude_curve: List[float] = []
            voice_cast_roles_used: List[str] = []
            is_egghead = eff_visual_engine == "egghead_toon_story"
            blend_fps = fps if is_egghead else int((story_profile or {}).get("render_fps") or 24)
            viral_tempo = float((story_profile or {}).get("viral_tempo") or 1.04) if is_egghead else 1.0
            pacing_profile = "classic" if active_narr_style == "classic_storybook" else "staccato_viral"
            should_use_cast = (not skip_cartoon_tts) and (
                (use_story_voice_cast is True) or (
                    use_story_voice_cast is not False
                    and is_story_channel
                    and bool((story_profile or {}).get("voice_cast"))
                )
            )

            if skip_cartoon_tts:
                update_progress("🔊 Diyalogsuz @capybluh / SFX 3B modu — ses sentezi atlandı, doğrudan Blender sahnesine geçiliyor...", 24)
            else:
                update_progress(f"Yeni Kayıt 3 klon sesi ({effective_clone}) ile seslendirme üretiliyor...", 16)

            if should_use_cast:
                try:
                    from src.modules.code_to_video.story_voice_cast import (
                        parse_story_dialogue,
                        synthesize_multi_voice_track,
                    )
                    turns = parse_story_dialogue(narration_text, default_role="narrator")
                    cast_map = dict((story_profile or {}).get("voice_cast") or {})
                    if effective_clone and not cast_map.get("narrator"):
                        cast_map["narrator"] = effective_clone
                    cast_colors = dict((story_profile or {}).get("subtitle_speaker_colors") or {})
                    update_progress(f"🎭 Çoklu yerel klon kadrosu ({len(turns)} replik) seslendiriliyor...", 17)
                    mv_res = synthesize_multi_voice_track(
                        turns=turns,
                        voice_cast=cast_map,
                        lang=channel_lang,
                        out_wav=voice_audio_path,
                        speaker_colors=cast_colors,
                        pause_sec=0.28,
                        fps=blend_fps,
                        trim_pauses=is_egghead,
                        viral_tempo=viral_tempo,
                        pacing_profile=pacing_profile,
                    )
                    speaker_timeline = list(mv_res.get("speaker_timeline") or [])
                    amplitude_curve = list(mv_res.get("amplitude_curve") or [])
                    voice_cast_roles_used = list(mv_res.get("roles_used") or [])
                except Exception as mv_err:
                    logger.warning(f"[CODE-VIDEO] Multi-voice story cast fallback to single clone: {mv_err}")

            if (not skip_cartoon_tts) and (not voice_audio_path.exists() or voice_audio_path.stat().st_size <= 500):
                try:
                    try:
                        from src.voice_clone_manager import VoiceCloneManager
                    except ImportError:
                        from voice_clone_manager import VoiceCloneManager
                    vcm = VoiceCloneManager()
                    vcm.synthesize_speech(
                        text=narration_text,
                        output_path=str(voice_audio_path),
                        lang=channel_lang,
                        clone_id=effective_clone,
                        style="storytelling" if is_story_channel else "default",
                        role="narrator" if is_story_channel else None,
                    )
                except Exception as e:
                    logger.warning(f"[CODE-VIDEO] Cloned voice synthesis fallback: {e}")

            if is_egghead and not speaker_timeline and voice_audio_path.exists() and voice_audio_path.stat().st_size > 500:
                try:
                    from src.modules.code_to_video.story_voice_cast import (
                        ROLE_LABELS_EN,
                        ROLE_LABELS_TR,
                        trim_speech_pauses_and_pace,
                    )
                    paced_single = scratch_dir / f"voice_paced_{uuid.uuid4().hex[:8]}.wav"
                    trim_res = trim_speech_pauses_and_pace(
                        voice_audio_path,
                        paced_single,
                        text=narration_text,
                        tempo=viral_tempo,
                        pacing_profile=pacing_profile,
                    )
                    if paced_single.exists() and paced_single.stat().st_size > 500:
                        shutil.move(str(paced_single), str(voice_audio_path))
                    single_dur = float(trim_res.get("out_dur") or self.measure_audio_duration(voice_audio_path) or 15.0)
                    lbls = ROLE_LABELS_TR if channel_lang.startswith("tr") else ROLE_LABELS_EN
                    speaker_timeline = [
                        {
                            "role": "narrator",
                            "label": lbls.get("narrator", "ANLATICI"),
                            "color": "#fbbf24",
                            "clone_id": effective_clone,
                            "start_sec": 0.0,
                            "end_sec": single_dur,
                            "text": narration_text,
                        }
                    ]
                    voice_cast_roles_used = ["narrator"]
                except Exception as pace_err:
                    logger.warning(f"[CODE-VIDEO] Single-voice egghead pacing skipped: {pace_err}")

            rel_audio = None
            audio_dur: Optional[float] = None
            effective_vox_path: Optional[Path] = None
            if voice_audio_path.exists() and voice_audio_path.stat().st_size > 500:
                update_progress("🎙️ Seslendirme -14 LUFS broadcast seviyesine getiriliyor...", 21)
                if self.master_voice_audio(
                    voice_audio_path,
                    master_vox_path,
                    style="storytelling" if is_story_channel else "default",
                ):
                    effective_vox_path = master_vox_path
                else:
                    effective_vox_path = voice_audio_path

                public_media_dir.mkdir(parents=True, exist_ok=True)
                pub_audio = public_media_dir / f"code_vox_{now_ts}.wav"
                shutil.copy2(str(effective_vox_path), str(pub_audio))
                rel_audio = f"media/{pub_audio.name}"
                audio_dur = self.measure_audio_duration(effective_vox_path)

            use_egghead_pipeline = (
                eff_visual_engine == "egghead_toon_story"
                and not custom_images
            )
            use_blender_pipeline = (
                eff_visual_engine in ("blender_3d_code", "hybrid_25d_blender", "blender_3d_cartoon")
                and not custom_images
            )

            # 2b. Hybrid media resolution (skipped when Egg-Head 3D Toon or Blender renders scene directly)
            resolved_media: Dict[str, str] = {}
            if not use_blender_pipeline and not use_egghead_pipeline:
                update_progress("Konu görselleri & sahne medyası doğrulanıyor...", 26)
                resolved_media = self.resolve_scene_media(
                    media_queries=cfg_meta.get("mediaQueries") or [],
                    custom_images=custom_images,
                    media_mode=media_mode,
                    channel_category=channel_category,
                    now_ts=now_ts,
                    public_media_dir=public_media_dir,
                    is_vertical=is_vertical,
                    topic_title=effective_title,
                )

            # 2c. Resolve BGM track (dynamic Openverse CC0/CC-BY + multi-mood) & apply broadcast sidechain ducking
            effective_bgm_name = (bgm_track or cfg_meta.get("bgmTrack") or "").strip() or None
            if effective_bgm_name and effective_bgm_name.lower() in ("space_walk", "upbeat"):
                effective_bgm_name = None
            eff_bgm_level = (bgm_level or "balanced").lower().strip()
            est_bgm_dur = float(audio_dur or cfg_meta.get("durationInSeconds") or duration_sec or 30.0)
            self._last_bgm_package = {"path": None, "track_id": "", "track_title": "", "source": "off", "credits": [], "attribution_text": "", "multi_mood": False}
            rel_bgm = (
                None
                if (eff_bgm_level == "off" or skip_cartoon_tts)
                else self.resolve_bgm_track(
                    bgm_track=effective_bgm_name,
                    channel_category=channel_category,
                    now_ts=now_ts,
                    public_media_dir=public_media_dir,
                    topic_text=narration_text[:500],
                    title=effective_title,
                    channel_id=effective_channel_id,
                    duration_sec=est_bgm_dur,
                    work_dir=scratch_dir if "scratch_dir" in locals() else (self.base_dir / "scratch"),
                )
            )

            # 3. Dynamic audio-video duration synchronization (up to 610s for 16:9 cartoons / non-story channels, 185s for 9:16 story Shorts)
            max_allowed_dur = 185.0 if (is_story_channel and is_vertical) else 610.0
            base_requested_dur = float(cfg_meta.get("durationInSeconds") or duration_sec or 30.0)
            if audio_dur and audio_dur > 1.0:
                pad_tail = 0.45 if use_egghead_pipeline else 1.5
                effective_duration_sec = round(min(max_allowed_dur, max(6.0 if use_egghead_pipeline else 10.0, audio_dur + pad_tail)), 2)
            else:
                effective_duration_sec = round(min(max_allowed_dur, max(5.0, base_requested_dur)), 2)

            if effective_duration_sec > 180.0 and (not is_story_channel or not is_vertical) and fps > 30:
                fps = 30
            if effective_duration_sec > 180.0 and use_egghead_pipeline and not is_vertical:
                fps = min(fps, 24)

            total_frames = max(60, int(math.ceil(effective_duration_sec * fps)))
            width = 1080 if is_vertical else 1920
            height = 1920 if is_vertical else 1080

            mix_info: Dict[str, Any] = {"mixed": False}
            remotion_bgm_path = rel_bgm
            remotion_bgm_vol = 0.0 if eff_bgm_level == "off" else 0.04

            if effective_vox_path and effective_vox_path.exists() and not use_egghead_pipeline:
                bgm_abs = (remotion_dir / "public" / rel_bgm) if rel_bgm else None
                pub_mix_wav = public_media_dir / f"code_mix_{now_ts}.wav"
                mix_info = self.master_and_mix_audio(
                    master_voice_wav=effective_vox_path,
                    bgm_source_path=bgm_abs,
                    out_mix_wav=pub_mix_wav,
                    total_duration_sec=effective_duration_sec,
                    bgm_level=eff_bgm_level,
                )
                if mix_info.get("mixed") and pub_mix_wav.exists():
                    rel_audio = f"media/{pub_mix_wav.name}"
                    remotion_bgm_path = None
                    remotion_bgm_vol = 0.0

            captions: List[Dict[str, Any]] = []
            captions_count_override: Optional[int] = None
            scene_videos_rel: List[str] = []
            scene_durations_sec: List[float] = []
            host_pip_rel: Optional[str] = None
            has_custom = False
            ran_egghead = False
            ran_blender_cartoon = False
            ardy_enabled_flag = False
            ardy_clips_used_list: List[str] = []
            qa_report_data: Dict[str, Any] = {}

            if use_egghead_pipeline and effective_vox_path and effective_vox_path.exists():
                from src.modules.code_to_video.egghead_story_engine import EggheadStoryEngine
                egg_engine = EggheadStoryEngine(base_dir=self.base_dir)
                if not egg_engine.is_available():
                    raise CodeVideoRenderError(
                        "Hollywood 3D Toon motoru (Chrome/Three.js) hazır değil.",
                        error_type="runtime_error",
                        error_detail="EggheadStoryEngine prerequisites unavailable",
                    )
                bgm_abs_egg = (remotion_dir / "public" / rel_bgm) if rel_bgm else None
                sb_override = dict(self._extract_storyboard_json(code) or {})
                if isinstance(storyboard_override, dict):
                    sb_override.update(storyboard_override)
                if not sb_override:
                    sb_override = None
                egg_res = egg_engine.render_story_episode(
                    title=effective_title,
                    narration_text=narration_text,
                    speaker_timeline=speaker_timeline,
                    voice_wav_path=effective_vox_path,
                    out_mp4=final_video_path,
                    duration_sec=effective_duration_sec,
                    lang=channel_lang,
                    bgm_source_path=bgm_abs_egg,
                    bgm_level=eff_bgm_level,
                    story_profile=story_profile,
                    storyboard_override=sb_override,
                    width=width,
                    height=height,
                    fps=fps,
                    show_subtitles=show_subtitles,
                    progress_cb=update_progress,
                    scene_beats=eff_scene_beats,
                    custom_sets=eff_custom_sets,
                )
                mix_info = egg_res.get("audio_mix") or {"mixed": True}
                scene_videos_rel = list(egg_res.get("sets_used") or [])
                captions_count_override = int(egg_res.get("words_count") or 0) if show_subtitles else 0
                effective_duration_sec = float(egg_res.get("duration_sec") or effective_duration_sec)
                ardy_enabled_flag = bool(egg_res.get("ardy_enabled"))
                ardy_clips_used_list = list(egg_res.get("ardy_clips_used") or [])
                qa_report_data = dict(egg_res.get("qa_report") or {})
                ran_egghead = True

            if show_subtitles and not ran_egghead and eff_visual_engine != "blender_3d_cartoon":
                if speaker_timeline:
                    update_progress("💬 Çoklu konuşmacı replik zamanlamalı renkli altyazılar oluşturuluyor...", 30)
                    from src.modules.code_to_video.story_voice_cast import build_speaker_timeline_captions
                    captions = build_speaker_timeline_captions(
                        speaker_timeline=speaker_timeline,
                        fps=fps,
                        total_frames=total_frames,
                        max_words=3,
                    )
                else:
                    update_progress("💬 Whisper ile kelime-kelime senkron altyazılar çıkarılıyor...", 30)
                    captions = self.generate_word_captions(
                        master_voice_wav=effective_vox_path,
                        narration_text=narration_text,
                        language=channel_lang,
                        fps=fps,
                        audio_duration=audio_dur or effective_duration_sec,
                        total_frames=total_frames,
                    )

            # 3b. Blender 3D / Hybrid 2.5D Story Rendering (or standalone Full 3D Cartoon MP4)
            if use_blender_pipeline and not ran_egghead:
                try:
                    from src.modules.code_to_video.blender_story_engine import BlenderStoryEngine
                    from src.modules.code_to_video.story_voice_cast import compute_rms_amplitude_curve
                    b_engine = BlenderStoryEngine(base_dir=self.base_dir)
                    if eff_visual_engine == "blender_3d_cartoon" and not b_engine.is_available():
                        raise CodeVideoRenderError(
                            "Tam 3B Blender Çizgi Film motoru (Blender 5.0+) bu cihazda hazır değil.",
                            error_type="runtime_error",
                            error_detail="BlenderStoryEngine prerequisites unavailable for blender_3d_cartoon",
                        )
                    if b_engine.is_available():
                        if eff_visual_engine == "blender_3d_cartoon":
                            raw_b_input = (blender_code or "").strip()
                            active_bpy = (precompiled_blender_py or raw_b_input).strip()
                            if not active_bpy:
                                raise CodeVideoRenderError(
                                    "Gemini'den bu hikayeye özel # CITY_DIRECTOR_JSON / # BLENDER_SCENE_CODE kodu gelmedi — lütfen eklentideki 'Kodu Gör / Düzenle' alanını kontrol edin.",
                                    error_type="validation_error",
                                    error_detail="blender_code is empty for blender_3d_cartoon",
                                )
                            cartoon_fps = 24 if effective_duration_sec > 10.0 else min(30, max(24, int(fps or 30)))
                            raw_samples = int((story_profile or {}).get("render_samples") or 0)
                            cartoon_samples = raw_samples if raw_samples > 0 else None
                            raw_res_pct = int((story_profile or {}).get("render_resolution_percentage") or 0)
                            cartoon_res_pct = raw_res_pct if 35 <= raw_res_pct <= 100 else None
                            update_progress("🧱 Blender 5.0.1 Tam 3B Şehir & Çizgi Film sahnesi hazırlanıyor (ARDY + AgX + .blend)...", 36)
                            blender_scene_file = upload_dir / "blender_scene.py"
                            blender_scene_file.write_text(active_bpy, encoding="utf-8")
                            if is_city_json_input and raw_b_input:
                                (upload_dir / "city_director.json").write_text(raw_b_input, encoding="utf-8")
                            has_explicit_voice = bool((voice_text or cfg_meta.get("voiceText") or "").strip())
                            mixed_wav_cand = (public_media_dir / f"code_mix_{now_ts}.wav") if (mix_info.get("mixed")) else effective_vox_path
                            cartoon_audio = mixed_wav_cand if (has_explicit_voice and mixed_wav_cand and mixed_wav_cand.exists()) else None
                            resolved_cartoon_bgm: Optional[Path] = None
                            eff_cartoon_bgm_vol = 0.26
                            if not cartoon_audio:
                                ch_edit_opts = (ch_cfg.get("edit_options") or {}) if isinstance(ch_cfg, dict) else {}
                                eff_bgm_lvl_c = (bgm_level or "balanced").lower().strip()
                                if eff_bgm_lvl_c != "off":
                                    bgm_cand_raw = (bgm_track or cfg_meta.get("bgmTrack") or ch_edit_opts.get("bgm_path") or "").strip()
                                    if bgm_cand_raw and bgm_cand_raw.lower() not in ("auto", "upbeat", "dynamic"):
                                        p_bgm = Path(bgm_cand_raw)
                                        if not p_bgm.is_absolute():
                                            p_bgm = self.base_dir / p_bgm
                                        if not p_bgm.exists() and not p_bgm.suffix:
                                            p_bgm = self.base_dir / "assets" / "music" / f"{bgm_cand_raw}.mp3"
                                        if p_bgm.exists():
                                            resolved_cartoon_bgm = p_bgm
                                            self._last_bgm_package = {
                                                "path": p_bgm,
                                                "track_id": p_bgm.stem,
                                                "track_title": p_bgm.stem.replace("_", " ").title(),
                                                "source": "local_static",
                                                "credits": [],
                                                "attribution_text": "",
                                                "multi_mood": False,
                                            }
                                    if resolved_cartoon_bgm is None:
                                        try:
                                            from src.dynamic_audio_provider import resolve_dynamic_bgm_package
                                            pkg_c = resolve_dynamic_bgm_package(
                                                topic=prompt_topic,
                                                title=effective_title,
                                                category=channel_category,
                                                channel_id=effective_channel_id,
                                                duration_sec=float(effective_duration_sec or 20.0),
                                                work_dir=self.base_dir / "scratch",
                                                base_dir=self.base_dir,
                                                allow_cc_by=True,
                                                prefer_multi_mood=False,
                                            )
                                            self._last_bgm_package = pkg_c
                                            dyn_c = pkg_c.get("path")
                                            if dyn_c and Path(dyn_c).exists() and Path(dyn_c).stat().st_size > 4096:
                                                resolved_cartoon_bgm = Path(dyn_c)
                                        except Exception as dyn_err:
                                            logger.warning(f"[CODE-VIDEO] Cartoon dynamic BGM fallback: {dyn_err}")
                                if ch_edit_opts.get("bgm_volume") is not None:
                                    try:
                                        eff_cartoon_bgm_vol = max(0.04, min(0.5, float(ch_edit_opts["bgm_volume"])))
                                    except Exception:
                                        pass
                            b_cartoon_res = b_engine.render_blender_3d_code(
                                bpy_code=active_bpy,
                                out_mp4=final_video_path,
                                width=width,
                                height=height,
                                fps=cartoon_fps,
                                duration_sec=effective_duration_sec,
                                samples=cartoon_samples,
                                resolution_percentage=cartoon_res_pct,
                                timeout_sec=None,
                                audio_wav=cartoon_audio,
                                synthesize_sfx_if_no_audio=not bool(cartoon_audio),
                                bgm_path=resolved_cartoon_bgm,
                                bgm_volume=eff_cartoon_bgm_vol,
                                overlay_captions=cfg_meta.get("overlayCaptions"),
                                impact_flash_frames=cfg_meta.get("impactFlashFrames"),
                                watermark_text=cfg_meta.get("watermarkText"),
                                crf=16,
                                save_blend_path=final_video_path.with_suffix(".blend"),
                                progress_cb=update_progress,
                            )
                            fps = cartoon_fps
                            effective_duration_sec = float(b_cartoon_res.get("duration_sec") or effective_duration_sec)
                            ardy_enabled_flag = bool(b_cartoon_res.get("ardy_enabled"))
                            ardy_clips_used_list = list(b_cartoon_res.get("ardy_clips_used") or [])
                            qa_report_data = dict(b_cartoon_res.get("qa_report") or {})
                            scene_videos_rel = ["blender_3d_cartoon"]
                            ran_blender_cartoon = True
                        else:
                            if not amplitude_curve and effective_vox_path and effective_vox_path.exists():
                                amplitude_curve = compute_rms_amplitude_curve(effective_vox_path, fps=blend_fps)

                            combined_story_hint = f"{effective_title} {narration_text[:400]}".lower()
                            inferred_story_env = "cobblestone_alley"
                            if re.search(r"fener|lighthouse|deniz|ocean|ship|storm|fırtına|ada", combined_story_hint):
                                inferred_story_env = "stormy_lighthouse"
                            elif re.search(r"orman|forest|trees|wolf|kurt|witch|cadı|woods", combined_story_hint):
                                inferred_story_env = "dark_forest"
                            elif re.search(r"mahzen|vault|dungeon|catacomb|castle|şato|kript|tünel", combined_story_hint):
                                inferred_story_env = "ancient_vault"
                            elif re.search(r"kütüphane|library|archive|arşiv|kitap|book|şömine|fireplace", combined_story_hint):
                                inferred_story_env = "fireplace_library"

                            public_media_dir.mkdir(parents=True, exist_ok=True)
                            with tempfile.TemporaryDirectory(prefix="story_blender_ep_") as b_tmp:
                                b_tmp_dir = Path(b_tmp)
                                if eff_visual_engine == "blender_3d_code":
                                    update_progress("🎬 Blender 5.0.1 3D Anlatıcı & Hikaye sahneleri render ediliyor...", 32)
                                    b_res = b_engine.render_story_episode_blender(
                                        channel_id=effective_channel_id,
                                        story_profile=story_profile,
                                        duration_sec=effective_duration_sec,
                                        out_dir=b_tmp_dir,
                                        amplitude_curve=amplitude_curve,
                                        blender_code=blender_code,
                                        story_env=inferred_story_env,
                                        width=width,
                                        height=height,
                                    )
                                else:
                                    update_progress("🎨 Hızlı 2.5D (SDXL-Turbo + MiDaS + Blender) sahneler üretiliyor...", 32)
                                    h_prompt = f"{effective_title}, atmospheric dark cinematic illustration, volumetric candlelight, no text"
                                    blend_samples = int((story_profile or {}).get("render_samples") or 12)
                                    host_cfg = dict((story_profile or {}).get("host") or {})
                                    if active_pres_mode == "host_bookends":
                                        opener_sec = round(min(3.2, max(1.8, effective_duration_sec * 0.28)), 2)
                                        story_sec = round(max(3.0, effective_duration_sec - opener_sec + 0.4), 2)
                                        opener_mp4 = b_tmp_dir / "story_host_opener.mp4"
                                        hybrid_mp4 = b_tmp_dir / "story_hybrid_25d.mp4"
                                        opener_frames = max(24, int(round(opener_sec * blend_fps)))
                                        b_engine._render_presentation_pass(
                                            host_cfg=host_cfg,
                                            story_env=inferred_story_env,
                                            presentation_mode="host_bookends",
                                            out_mp4=opener_mp4,
                                            width=width,
                                            height=height,
                                            fps=blend_fps,
                                            frames=opener_frames,
                                            samples=blend_samples,
                                            amplitude_curve=amplitude_curve,
                                            phase="opener",
                                            is_pip=False,
                                            timeout_sec=240,
                                        )
                                        b_engine.render_hybrid_25d_scene(
                                            prompt=h_prompt,
                                            out_mp4=hybrid_mp4,
                                            width=width,
                                            height=height,
                                            fps=blend_fps,
                                            duration_sec=story_sec,
                                            samples=blend_samples,
                                        )
                                        b_res = {
                                            "scene_videos": [str(opener_mp4), str(hybrid_mp4)],
                                            "scene_durations": [opener_sec, story_sec],
                                            "host_pip_video": None,
                                        }
                                    elif active_pres_mode == "corner_pip":
                                        story_sec = round(effective_duration_sec + 0.35, 2)
                                        hybrid_mp4 = b_tmp_dir / "story_hybrid_25d.mp4"
                                        pip_mp4 = b_tmp_dir / "story_host_pip.mp4"
                                        pip_sec = round(min(4.0, effective_duration_sec), 2)
                                        pip_frames = max(24, int(round(pip_sec * blend_fps)))
                                        b_engine.render_hybrid_25d_scene(
                                            prompt=h_prompt,
                                            out_mp4=hybrid_mp4,
                                            width=width,
                                            height=height,
                                            fps=blend_fps,
                                            duration_sec=story_sec,
                                            samples=blend_samples,
                                        )
                                        b_engine._render_presentation_pass(
                                            host_cfg=host_cfg,
                                            story_env=inferred_story_env,
                                            presentation_mode="corner_pip",
                                            out_mp4=pip_mp4,
                                            width=540,
                                            height=540,
                                            fps=blend_fps,
                                            frames=pip_frames,
                                            samples=blend_samples,
                                            amplitude_curve=amplitude_curve[:pip_frames],
                                            phase="pip",
                                            is_pip=True,
                                            timeout_sec=180,
                                        )
                                        b_res = {
                                            "scene_videos": [str(hybrid_mp4)],
                                            "scene_durations": [story_sec],
                                            "host_pip_video": str(pip_mp4),
                                        }
                                    else:
                                        story_sec = round(effective_duration_sec + 0.35, 2)
                                        hybrid_mp4 = b_tmp_dir / "story_hybrid_25d.mp4"
                                        b_engine.render_hybrid_25d_scene(
                                            prompt=h_prompt,
                                            out_mp4=hybrid_mp4,
                                            width=width,
                                            height=height,
                                            fps=blend_fps,
                                            duration_sec=story_sec,
                                            samples=blend_samples,
                                        )
                                        b_res = {
                                            "scene_videos": [str(hybrid_mp4)],
                                            "scene_durations": [story_sec],
                                            "host_pip_video": None,
                                        }

                                copied_scene_cache: Dict[str, str] = {}
                                for sv in b_res.get("scene_videos") or []:
                                    src_p = Path(sv)
                                    key_sv = str(src_p)
                                    if key_sv in copied_scene_cache:
                                        scene_videos_rel.append(copied_scene_cache[key_sv])
                                    elif src_p.exists():
                                        dest_p = public_media_dir / f"story_{now_ts}_{src_p.name}"
                                        shutil.copy2(str(src_p), str(dest_p))
                                        rel_sv = f"media/{dest_p.name}"
                                        copied_scene_cache[key_sv] = rel_sv
                                        scene_videos_rel.append(rel_sv)
                                scene_durations_sec = [float(d) for d in (b_res.get("scene_durations") or [])]

                                pip_src = b_res.get("host_pip_video")
                                if pip_src and Path(pip_src).exists():
                                    pip_dest = public_media_dir / f"story_{now_ts}_{Path(pip_src).name}"
                                    shutil.copy2(str(pip_src), str(pip_dest))
                                    host_pip_rel = f"media/{pip_dest.name}"
                except CodeVideoRenderError:
                    raise
                except Exception as bl_err:
                    if eff_visual_engine == "blender_3d_cartoon":
                        raise CodeVideoRenderError(
                            f"Tam 3B Blender Çizgi Film render hatası: {bl_err}",
                            error_type="runtime_error",
                            error_detail=str(bl_err),
                        ) from bl_err
                    logger.warning(f"[CODE-VIDEO] Blender 3D/2.5D story render fallback to web media: {bl_err}")
                    resolved_media = self.resolve_scene_media(
                        media_queries=cfg_meta.get("mediaQueries") or [],
                        custom_images=custom_images,
                        media_mode="web",
                        channel_category=channel_category,
                        now_ts=now_ts,
                        public_media_dir=public_media_dir,
                        is_vertical=is_vertical,
                        topic_title=effective_title,
                    )

            if not ran_egghead and not ran_blender_cartoon:
                update_progress(
                    f"🎙️ Ses ({eff_bgm_level}), {len(captions)} altyazı grubu, {len(resolved_media)} görsel hazır — {effective_duration_sec:.1f}s senkronlandı",
                    33,
                )

                props = {
                    "title": effective_title.upper() if len(effective_title) < 60 else effective_title,
                    "channelName": channel_name,
                    "language": channel_lang,
                    "stylePreset": style_preset,
                    "isVertical": is_vertical,
                    "width": width,
                    "height": height,
                    "fps": fps,
                    "durationInFrames": total_frames,
                    "audioPath": rel_audio,
                    "bgmPath": remotion_bgm_path,
                    "bgmVolume": remotion_bgm_vol,
                    "media": resolved_media,
                    "sceneVideos": scene_videos_rel,
                    "sceneDurations": scene_durations_sec,
                    "hostPipVideo": host_pip_rel or "",
                    "presentationMode": active_pres_mode,
                    "episodeNumber": int(episode_number) if episode_number else None,
                    "totalEpisodes": int(total_episodes) if total_episodes else None,
                    "captions": captions,
                    "showSubtitles": bool(show_subtitles),
                    "customCode": "",
                    "primaryColor": cfg_meta.get("themeColor") or "#8b5cf6",
                    "accentColor": cfg_meta.get("accentColor") or "#06b6d4",
                    "elements": cfg_meta.get("elements") or [],
                }
                props_file.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")

                # 4. Critical section: materialize component, pre-flight Frame 0, and render
                with _REMOTION_RENDER_LOCK:
                    try:
                        update_progress("Remotion React TSX bileşeni hazırlanıyor...", 36)
                        if scene_videos_rel:
                            # Blender 3D / Hybrid 2.5D klipleri otoriter görsel katmandır; opak Gemini TSX sahneyi kapatamaz.
                            self.materialize_component(None)
                            has_custom = False
                        else:
                            has_custom = self.materialize_component(code)

                        if code and code.strip() and not has_custom and not cfg_meta.get("elements") and not scene_videos_rel:
                            raise CodeVideoRenderError(
                                "Kod bloğunda geçerli bir React/Remotion bileşeni (GeneratedComponent) veya VideoConfig.elements bulunamadı.",
                                error_type="validation_error",
                                error_detail="Missing valid React/Remotion component (export const GeneratedComponent) and VideoConfig.elements.",
                            )

                        if has_custom:
                            comp_file = self._component_target_path()
                            if comp_file.exists():
                                shutil.copy2(str(comp_file), str(upload_dir / "scene.tsx"))

                        comp_id = "UserGeneratedScene"
                        update_progress("Ön-doğrulama (Frame 0 derleme & çalışma testi) yapılıyor...", 40)
                        self._run_preflight_still(comp_id, props_file, scratch_dir)

                        update_progress(
                            f"Remotion motoru başlatılıyor ({fps} FPS, {width}x{height}, {total_frames} kare)...",
                            45,
                        )

                        cmd = [
                            "npx",
                            "remotion",
                            "render",
                            "src/index.ts",
                            comp_id,
                            str(final_video_path.resolve()),
                            f"--props={str(props_file.resolve())}",
                            f"--public-dir={str((remotion_dir / 'public').resolve())}",
                            "--concurrency=4",
                            "--overwrite",
                        ]

                        logger.info(f"[CODE-VIDEO] Executing Remotion render: {' '.join(cmd)}")
                        proc = subprocess.Popen(
                            cmd,
                            cwd=str(remotion_dir),
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True,
                            bufsize=1,
                        )

                        output_lines: List[str] = []
                        if proc.stdout is not None:
                            for line in proc.stdout:
                                line_str = line.strip()
                                if not line_str:
                                    continue
                                output_lines.append(line_str)
                                if len(output_lines) > 300:
                                    output_lines = output_lines[-300:]

                                m_bundle = re.search(r"Bundling\s+(\d+)%", line_str)
                                m_rendered = re.search(r"Rendered\s+(\d+)\s*/\s*(\d+)", line_str)
                                m_frame_pct = re.search(r"(\d+)%", line_str)

                                if m_bundle:
                                    bpct = int(m_bundle.group(1))
                                    update_progress(f"Remotion paketi derleniyor: %{bpct}", 45 + int(bpct * 0.10))
                                elif m_rendered:
                                    done_f = int(m_rendered.group(1))
                                    tot_f = max(int(m_rendered.group(2)), 1)
                                    fpct = int((done_f * 100) / tot_f)
                                    update_progress(
                                        f"Kareler işleniyor: {done_f}/{tot_f} (%{fpct})",
                                        55 + int(fpct * 0.35),
                                    )
                                elif "Stitching" in line_str or "Encoding" in line_str:
                                    update_progress("Video birleştiriliyor (FFmpeg)...", 92)
                                elif "Rendering frame" in line_str and m_frame_pct:
                                    fpct = int(m_frame_pct.group(1))
                                    update_progress(f"Video derleniyor: %{fpct}", 55 + int(fpct * 0.35))

                        remotion_timeout = max(900, int(effective_duration_sec * 5))
                        proc.wait(timeout=remotion_timeout)
                        if proc.returncode != 0:
                            summary = self._extract_remotion_error_summary(output_lines)
                            raise CodeVideoRenderError(
                                f"Remotion render başarısız (kod {proc.returncode}): {summary}",
                                error_type="runtime_error",
                                error_detail=summary,
                            )
                    finally:
                        # Always restore clean stub so a broken TSX never pollutes remotion/
                        self.materialize_component(None)

            # 5. Extract thumbnail
            update_progress("Kapak resmi çıkarılıyor & paket tamamlanıyor...", 96)
            snap_cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                str(min(2.0, effective_duration_sec / 2.0)),
                "-i",
                str(final_video_path),
                "-vframes",
                "1",
                "-q:v",
                "2",
                str(thumbnail_path),
            ]
            subprocess.run(snap_cmd, capture_output=True)

            # 6. Mark icerik_plani.csv produced if row_id supplied
            plan_marked = False
            if row_id and not is_standalone:
                try:
                    from src.content_planner import ContentPlanner
                    ch_planner = ContentPlanner(self.base_dir / "output" / effective_channel_id)
                    if ch_planner.plan_exists():
                        plan_marked = ch_planner.mark_as_produced(row_id) or plan_marked
                    if resolved_group_id:
                        grp_planner = ContentPlanner(self.base_dir / "output" / "groups" / resolved_group_id)
                        if grp_planner.plan_exists():
                            plan_marked = grp_planner.mark_as_produced(row_id) or plan_marked
                except Exception as plan_err:
                    logger.warning(f"[CODE-VIDEO] Plan row #{row_id} mark_as_produced failed: {plan_err}")

            # 7. Write meta.json, metadata.json, and video_info.json for full Dashboard/Studio compatibility
            channel_style = (ch_cfg.get("code_video_style") or {}) if isinstance(ch_cfg, dict) else {}
            meta_rules = (channel_style.get("metadata_rules") or {}) if isinstance(channel_style, dict) else {}
            forbidden_tags_norm = {
                re.sub(r"[,#\s]+", "", str(ft)).lower()
                for ft in (meta_rules.get("forbidden_tags") or [])
                if str(ft).strip()
            }

            keywords_list = (
                [k.strip() for k in keywords.split(",") if k.strip()]
                if isinstance(keywords, str) and keywords.strip()
                else []
            )
            cfg_tags = [str(t).strip() for t in (cfg_meta.get("tags") or []) if str(t).strip()]
            style_default_tags = [str(t).strip() for t in (meta_rules.get("default_tags") or []) if str(t).strip()]
            raw_tag_pool = (
                [str(t).strip() for t in (seo_tags or []) if str(t).strip()]
                or (cfg_tags if cfg_tags else keywords_list)
            )
            if not raw_tag_pool:
                raw_tag_pool = [effective_title]
            if not is_standalone and channel_name:
                raw_tag_pool = raw_tag_pool + style_default_tags + [channel_name]
            else:
                raw_tag_pool = raw_tag_pool + style_default_tags

            final_tags: List[str] = []
            seen_tags = set()
            for t in raw_tag_pool:
                clean_t = re.sub(r"\s+", " ", t.strip().lstrip("#"))
                norm_t = re.sub(r"[,#\s]+", "", clean_t).lower()
                if not clean_t or norm_t in forbidden_tags_norm or norm_t in seen_tags:
                    continue
                seen_tags.add(norm_t)
                final_tags.append(clean_t)
                if len(final_tags) >= 25:
                    break

            bgm_pkg = getattr(self, "_last_bgm_package", {}) or {}
            bgm_credits = list(bgm_pkg.get("credits") or [])
            bgm_attr_text = str(bgm_pkg.get("attribution_text") or "").strip()

            style_hashtags = [
                (h if str(h).startswith("#") else f"#{str(h).strip()}")
                for h in (meta_rules.get("default_hashtags") or [])
                if str(h).strip()
            ] + [
                (h if str(h).startswith("#") else f"#{str(h).strip()}")
                for h in (cfg_meta.get("hashtags") or [])
                if str(h).strip()
            ]
            # Filter hashtags by forbidden list too
            clean_hash_list: List[str] = []
            seen_h = set()
            for h in style_hashtags:
                nh = re.sub(r"[,#\s]+", "", h).lower()
                if nh and nh not in forbidden_tags_norm and nh not in seen_h:
                    seen_h.add(nh)
                    clean_hash_list.append(h)

            if (seo_description or "").strip():
                raw_description = seo_description.strip()
            elif (cfg_meta.get("description") or "").strip():
                raw_description = cfg_meta["description"].strip()
            else:
                clean_narr_snip = re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]\s*:?\s*", "", narration_text or "").strip()
                desc_body = clean_narr_snip[:240].rstrip() + ("..." if len(clean_narr_snip) > 240 else "")
                chan_line = "" if is_standalone else f"\n\nKanal: {channel_name}" if channel_lang.startswith("tr") else f"\n\nChannel: {channel_name}"
                fallback_tags_line = " ".join(clean_hash_list[:5])
                if not fallback_tags_line:
                    fallback_tags_line = " ".join(f"#{re.sub(r'[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ]', '', t)}" for t in final_tags[:4] if re.sub(r'[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ]', '', t))
                raw_description = f"{effective_title}\n\n{desc_body}{chan_line}"
                if fallback_tags_line:
                    raw_description = f"{raw_description}\n{fallback_tags_line}"

            # Ensure style default hashtags are included if description didn't come verbatim from seo_description with hashtags
            if clean_hash_list and not (seo_description or "").strip():
                missing_hs = [h for h in clean_hash_list[:5] if h.lower() not in raw_description.lower()]
                if missing_hs:
                    raw_description = f"{raw_description}\n{' '.join(missing_hs)}"
            try:
                from src.dynamic_audio_provider import append_attribution_to_description
                final_description = append_attribution_to_description(raw_description, bgm_credits)
            except Exception:
                final_description = raw_description
            scene_tsx_file = upload_dir / "scene.tsx"
            blender_scene_file = upload_dir / "blender_scene.py"
            created_iso = datetime.now().isoformat()
            resolved_bgm_label = bgm_pkg.get("track_id") or effective_bgm_name or CATEGORY_DEFAULT_BGM.get(channel_category)
            delivery_meta = {
                "id": folder_name,
                "row_id": str(row_id) if row_id else None,
                "group_id": resolved_group_id,
                "title": effective_title,
                "display_title": f"{effective_title} | {channel_name}",
                "description": final_description,
                "narration": narration_text,
                "keywords": final_tags,
                "tags": final_tags,
                "bgm_track": None if eff_bgm_level == "off" else resolved_bgm_label,
                "bgm_source": bgm_pkg.get("source"),
                "bgm_credits": bgm_credits,
                "bgm_attribution": bgm_attr_text,
                "bgm_level": eff_bgm_level,
                "show_subtitles": bool(show_subtitles),
                "captions_count": captions_count_override if captions_count_override is not None else len(captions),
                "audio_mastering": mix_info,
                "media_count": len(resolved_media),
                "media_mode": media_mode,
                "media_audit": list(getattr(self, "_last_media_audit", [])),
                "plan_marked_produced": plan_marked,
                "channel_id": effective_channel_id,
                "channel_name": channel_name,
                "language": channel_lang,
                "shorts_mode": bool(is_vertical),
                "series_folder": safe_series_slug,
                "series_title": (series_title or "").strip() or None,
                "episode_number": int(episode_number) if episode_number else None,
                "total_episodes": int(total_episodes) if total_episodes else None,
                "video_path": str(final_video_path),
                "delivered_video_path": str(final_video_path),
                "final_video_path": str(final_video_path),
                "thumbnail_path": str(thumbnail_path) if thumbnail_path.exists() else None,
                "scene_tsx_path": str(scene_tsx_file) if scene_tsx_file.exists() else None,
                "blender_scene_path": str(blender_scene_file) if blender_scene_file.exists() else None,
                "voice_clone_id": effective_clone,
                "fps": fps,
                "duration": effective_duration_sec,
                "audio_duration": audio_dur,
                "has_custom_component": has_custom,
                "style_preset": style_preset,
                "visual_engine": eff_visual_engine,
                "presentation_mode": active_pres_mode,
                "voice_cast_roles": voice_cast_roles_used,
                "scene_videos_count": len(scene_videos_rel),
                "ardy_enabled": ardy_enabled_flag,
                "ardy_clips_used": ardy_clips_used_list,
                "qa_report": qa_report_data,
                "created_at": created_iso,
                "status": "ready_to_upload",
                "category": "yuklenecek",
            }
            (upload_dir / "meta.json").write_text(json.dumps(delivery_meta, ensure_ascii=False, indent=2), encoding="utf-8")

            legacy_metadata = {
                "title": effective_title,
                "description": final_description,
                "tags": final_tags,
                "bgm_credits": bgm_credits,
                "bgm_attribution": bgm_attr_text,
                "narration": narration_text,
                "plan_id": str(row_id) if row_id else "",
                "language": channel_lang,
                "created_at": created_iso,
                "shorts_mode": bool(is_vertical),
                "series_folder": safe_series_slug,
                "series_title": (series_title or "").strip() or None,
                "episode_number": int(episode_number) if episode_number else None,
                "total_episodes": int(total_episodes) if total_episodes else None,
                "thumbnail_path": str(thumbnail_path) if thumbnail_path.exists() else None,
            }
            (upload_dir / "metadata.json").write_text(json.dumps(legacy_metadata, ensure_ascii=False, indent=2), encoding="utf-8")

            video_info = {
                "title": effective_title,
                "description": final_description,
                "tags": final_tags,
                "bgm_credits": bgm_credits,
                "bgm_attribution": bgm_attr_text,
                "shorts_mode": bool(is_vertical),
                "duration_sec": effective_duration_sec,
                "resolution": f"{width}x{height}",
                "uploaded_youtube": False,
                "uploaded_instagram": False,
                "uploaded_tiktok": False,
                "series_folder": safe_series_slug,
                "series_title": (series_title or "").strip() or None,
                "episode_number": int(episode_number) if episode_number else None,
                "total_episodes": int(total_episodes) if total_episodes else None,
            }
            (upload_dir / "video_info.json").write_text(json.dumps(video_info, ensure_ascii=False, indent=2), encoding="utf-8")

            update_progress("✅ Video başarıyla derlendi ve 'Yüklenecek'e teslim edildi!", 100)
            return delivery_meta

        except Exception:
            if not final_video_path.exists() or final_video_path.stat().st_size == 0:
                shutil.rmtree(upload_dir, ignore_errors=True)
            raise
        finally:
            props_file.unlink(missing_ok=True)
            master_vox_path.unlink(missing_ok=True)
