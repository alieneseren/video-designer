"""
Story & Fairytale Multi-Episode Series Engine for Kodla Video Studio v4
- Parses local story files (.txt, .md, macOS TextEdit .rtf, .docx) into clean UTF-8 text
- Hybrid smart episode splitter (respects manual --- / Bölüm X / Part X markers or splits
  cleanly on dramatic cliffhanger sentence boundaries into 1..10 episodes)
- Generates shared artBible, localized SEO titles/descriptions, spam-free tags, and 4 scene
  image prompts per episode
- Persists Dashboard -> Extension story series queue jobs
"""

import json
import re
import subprocess
import threading
import time
import uuid
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
QUEUE_FILE_PATH = PROJECT_ROOT / "scratch" / "story_series_jobs.json"
_QUEUE_LOCK = threading.Lock()

FORBIDDEN_SPAM_TAGS = {
    "shorts",
    "short",
    "viral",
    "trend",
    "trending",
    "kesfet",
    "keşfet",
    "kesfetteyiz",
    "keşfetteyiz",
    "fyp",
    "foryou",
    "foryoupage",
    "video",
    "reels",
    "tiktok",
    "akim",
    "akım",
    "explore",
}


def _strip_rtf_python(raw_bytes: bytes) -> str:
    """Pure-Python RTF text extractor supporting Turkish/Unicode escapes and control groups."""
    text = raw_bytes.decode("latin-1", errors="ignore")
    out: List[str] = []
    stack: List[tuple[int, bool]] = []
    uc_skip = 1
    ignorable = False
    skip_chars = 0
    i = 0
    n = len(text)
    skip_destinations = {
        "fonttbl",
        "colortbl",
        "stylesheet",
        "info",
        "pict",
        "object",
        "header",
        "footer",
        "headerl",
        "headerr",
        "headerf",
        "footerl",
        "footerr",
        "footerf",
        "listtable",
        "listoverridetable",
        "revtbl",
        "rsidtbl",
        "generator",
        "expandedcolortbl",
        "cocoartf",
    }

    while i < n:
        ch = text[i]
        if ch == "{":
            stack.append((uc_skip, ignorable))
            i += 1
            continue
        if ch == "}":
            if stack:
                uc_skip, ignorable = stack.pop()
            skip_chars = 0
            i += 1
            continue
        if ch == "\\":
            i += 1
            if i >= n:
                break
            nxt = text[i]
            if nxt in ("\\", "{", "}"):
                if not ignorable:
                    if skip_chars > 0:
                        skip_chars -= 1
                    else:
                        out.append(nxt)
                i += 1
                continue
            if nxt == "*":
                ignorable = True
                i += 1
                continue
            if nxt == "'":
                hex_part = text[i + 1 : i + 3]
                if len(hex_part) == 2 and all(c in "0123456789abcdefABCDEF" for c in hex_part):
                    if not ignorable:
                        if skip_chars > 0:
                            skip_chars -= 1
                        else:
                            b_val = bytes([int(hex_part, 16)])
                            try:
                                out.append(b_val.decode("cp1254"))
                            except Exception:
                                out.append(b_val.decode("latin-1", errors="ignore"))
                    i += 3
                else:
                    i += 1
                continue
            if nxt in ("~",):
                if not ignorable:
                    out.append(" ")
                i += 1
                continue
            if nxt in ("-", "_"):
                if not ignorable:
                    out.append("-")
                i += 1
                continue
            if nxt in ("\r", "\n"):
                if not ignorable:
                    out.append("\n")
                i += 1
                continue

            # Parse control word
            m = re.match(r"([a-zA-Z]+)(-?\d+)? ?", text[i:])
            if m:
                word = m.group(1)
                arg = m.group(2)
                i += len(m.group(0))
                if word in skip_destinations:
                    ignorable = True
                elif word == "uc" and arg is not None:
                    try:
                        uc_skip = max(0, int(arg))
                    except ValueError:
                        uc_skip = 1
                elif word == "u" and arg is not None:
                    try:
                        code = int(arg)
                        if code < 0:
                            code += 65536
                        if not ignorable:
                            out.append(chr(code))
                        skip_chars = uc_skip
                    except Exception:
                        pass
                elif word in ("par", "line") and not ignorable:
                    out.append("\n")
                elif word == "tab" and not ignorable:
                    out.append(" ")
                elif word == "emdash" and not ignorable:
                    out.append("—")
                elif word == "endash" and not ignorable:
                    out.append("–")
                elif word in ("lquote", "rquote") and not ignorable:
                    out.append("'")
                elif word in ("ldblquote", "rdblquote") and not ignorable:
                    out.append('"')
                continue

            i += 1
            continue

        if ch in ("\r", "\n"):
            i += 1
            continue

        if not ignorable:
            if skip_chars > 0:
                skip_chars -= 1
            else:
                out.append(ch)
        i += 1

    joined = "".join(out)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


def _infer_title_from_filename(filename: str) -> str:
    stem = Path(filename or "hikaye").stem
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    return cleaned.title() if cleaned.islower() else (cleaned or "Hikaye")


def extract_text_from_upload(filename: str, raw_bytes: bytes) -> Dict[str, Any]:
    """Extracts clean UTF-8 story text from .txt, .md, macOS TextEdit .rtf, or .docx."""
    if not raw_bytes:
        raise ValueError("Yüklenen dosya boş.")

    ext = Path(filename or "story.txt").suffix.lower().lstrip(".") or "txt"
    text = ""

    if ext == "rtf" or raw_bytes.lstrip().startswith(b"{\\rtf"):
        ext = "rtf"
        # Prefer native macOS textutil for flawless Unicode/RTF table conversion
        try:
            proc = subprocess.run(
                ["textutil", "-convert", "txt", "-stdin", "-stdout"],
                input=raw_bytes,
                capture_output=True,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout:
                text = proc.stdout.decode("utf-8", errors="ignore").strip()
        except Exception:
            text = ""
        if not text:
            text = _strip_rtf_python(raw_bytes)
    elif ext == "docx":
        try:
            with zipfile.ZipFile(BytesIO(raw_bytes)) as zf:
                doc_xml = zf.read("word/document.xml")
            root = ET.fromstring(doc_xml)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paragraphs: List[str] = []
            for p_el in root.findall(".//w:p", ns):
                runs = [t_el.text for t_el in p_el.findall(".//w:t", ns) if t_el.text]
                line = "".join(runs).strip()
                if line:
                    paragraphs.append(line)
            text = "\n\n".join(paragraphs).strip()
        except Exception as exc:
            raise ValueError(f"DOCX dosyası okunamadı: {exc}")
    else:
        for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1254", "latin-1"):
            try:
                text = raw_bytes.decode(encoding).strip()
                break
            except Exception:
                continue

    text = re.sub(r"\r\n?", "\n", text or "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("Dosyadan okunabilir metin çıkarılamadı.")

    words = [w for w in text.split() if w]
    return {
        "title": _infer_title_from_filename(filename),
        "text": text,
        "word_count": len(words),
        "char_count": len(text),
        "format": ext,
    }


_RULE_DIVIDER_RE = re.compile(r"^\s*(?:---+|===+|\*\*\*+)\s*$")
_CHAPTER_HEADER_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?(?:B[ÖO]L[ÜU]M|PART|CHAPTER|EPISODE|KISIM)\s*(\d+)\b(?:[:.\-\s]+(.*))?$",
    re.IGNORECASE,
)
_PREAMBLE_META_LINE_RE = re.compile(
    r"^\s*(?:PROJE\s*ADI|FORMAT|GÖRSEL\s*STİL|VISUAL\s*STYLE|STİL|TON|NOT|HEDEF|SÜRE)\s*:",
    re.IGNORECASE,
)
_SECTION_TAG_RE = re.compile(
    r"^\s*\[(KONU\s*[ÖO]ZET[İI]|SAHNE\s*/\s*BEAT\s*PLANI|BEAT\s*PLANI|SESLEND[İI]RME\s*METN[İI](?:\s*\([^)]*\))?)\]\s*:?\s*(.*)$",
    re.IGNORECASE,
)
_BEAT_ITEM_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?Beat\s*(\d+)\s*(?:\(\s*(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(?:sn|s|sec)?\s*\))?\s*:?\s*(.+)$",
    re.IGNORECASE,
)


def _parse_structured_episode_body(raw_body: str) -> Dict[str, Any]:
    """
    Separates structured scenario sections ([KONU ÖZETİ], [SAHNE / BEAT PLANI], [SESLENDİRME METNİ])
    so TTS speaks ONLY the voice script while scene_beats drive 3D character reenactment & set timing.
    """
    raw = (raw_body or "").strip()
    if not raw:
        return {"summary": "", "scene_beats": [], "narration": ""}

    has_tags = any(_SECTION_TAG_RE.match(ln) for ln in raw.splitlines())
    if not has_tags:
        clean_plain = "\n".join(
            ln for ln in raw.splitlines() if not _RULE_DIVIDER_RE.match(ln)
        ).strip()
        return {"summary": "", "scene_beats": [], "narration": clean_plain}

    buckets: Dict[str, List[str]] = {"summary": [], "beats": [], "narration": []}
    cur_bucket: Optional[str] = None
    for line in raw.splitlines():
        if _RULE_DIVIDER_RE.match(line):
            continue
        m_tag = _SECTION_TAG_RE.match(line)
        if m_tag:
            tag_name = m_tag.group(1).lower()
            inline = (m_tag.group(2) or "").strip()
            if "özet" in tag_name or "ozet" in tag_name:
                cur_bucket = "summary"
            elif "beat" in tag_name or "sahne" in tag_name:
                cur_bucket = "beats"
            else:
                cur_bucket = "narration"
            if inline:
                buckets[cur_bucket].append(inline)
            continue
        if cur_bucket:
            stripped = line.strip()
            if stripped:
                buckets[cur_bucket].append(stripped)

    scene_beats: List[Dict[str, Any]] = []
    for b_line in buckets["beats"]:
        bm = _BEAT_ITEM_RE.match(b_line)
        if not bm:
            continue
        desc = bm.group(4).strip()
        m_head = re.search(r'(?:Başlık|Title)\s*:\s*"([^"]+)"', desc, re.IGNORECASE)
        scene_beats.append(
            {
                "beat_index": int(bm.group(1)),
                "start_sec": float(bm.group(2)) if bm.group(2) is not None else None,
                "end_sec": float(bm.group(3)) if bm.group(3) is not None else None,
                "description": desc,
                "headline": m_head.group(1).strip() if m_head else "",
            }
        )

    narration_txt = " ".join(buckets["narration"]).strip()
    narration_txt = re.sub(r"\s+", " ", narration_txt).strip()
    summary_txt = " ".join(buckets["summary"]).strip()
    if not narration_txt:
        # Fallback if template omitted [SESLENDİRME METNİ] header
        narration_txt = summary_txt or raw

    return {
        "summary": summary_txt,
        "scene_beats": scene_beats,
        "narration": narration_txt,
    }


def _is_preamble_metadata_block(heading: str, body: str) -> bool:
    if heading:
        return False
    lines = [ln.strip() for ln in (body or "").splitlines() if ln.strip() and not _RULE_DIVIDER_RE.match(ln)]
    if not lines:
        return True
    if any(_SECTION_TAG_RE.match(ln) for ln in lines):
        return False
    return all(_PREAMBLE_META_LINE_RE.match(ln) for ln in lines)


def detect_manual_episode_splits(raw_text: str) -> List[Dict[str, str]]:
    """Detects explicit episode dividers (--- or Bölüm X / Part X headers)."""
    lines = (raw_text or "").splitlines()
    if not lines:
        return []

    sections: List[Dict[str, str]] = []
    cur_heading = ""
    cur_lines: List[str] = []

    def _flush():
        nonlocal cur_heading, cur_lines
        body = "\n".join(cur_lines).strip()
        if body and not (len(sections) == 0 and _is_preamble_metadata_block(cur_heading, body)):
            sections.append({"heading": cur_heading.strip(), "text": body})
        cur_heading = ""
        cur_lines = []

    for line in lines:
        if _RULE_DIVIDER_RE.match(line):
            _flush()
            continue
        m_ch = _CHAPTER_HEADER_RE.match(line)
        if m_ch:
            _flush()
            sub = (m_ch.group(2) or "").strip()
            cur_heading = sub if sub else f"Bölüm {m_ch.group(1)}"
            continue
        cur_lines.append(line)

    _flush()
    return sections if len(sections) >= 2 else []


def _split_into_sentences(text: str) -> List[str]:
    """Splits text into sentences/clauses preserving punctuation cleanly."""
    normalized = re.sub(r"\s+", " ", (text or "").strip())
    if not normalized:
        return []
    parts = re.split(r"(?<=[.!?…—])\s+", normalized)
    return [p.strip() for p in parts if p.strip()]


def _split_sentences_cliffhanger(sentences: List[str], episode_count: int) -> List[str]:
    """Partitions sentences into balanced N episodes preferring suspenseful boundary endings."""
    if episode_count <= 1 or len(sentences) <= 1:
        return [" ".join(sentences).strip()]

    if len(sentences) < episode_count:
        # Spread long text by words so we always return requested N episodes cleanly
        words = " ".join(sentences).split()
        chunk_sz = max(1, (len(words) + episode_count - 1) // episode_count)
        return [
            " ".join(words[i * chunk_sz : (i + 1) * chunk_sz]).strip()
            for i in range(episode_count)
            if words[i * chunk_sz : (i + 1) * chunk_sz]
        ]

    word_counts = [max(1, len(s.split())) for s in sentences]
    total_words = sum(word_counts)
    cum_words: List[int] = []
    acc = 0
    for wc in word_counts:
        acc += wc
        cum_words.append(acc)

    boundaries: List[int] = [0]
    prev_idx = 0
    for ep_idx in range(1, episode_count):
        target_words = (total_words * ep_idx) / float(episode_count)
        remaining_eps = episode_count - ep_idx
        min_idx = prev_idx + 1
        max_idx = len(sentences) - remaining_eps
        if min_idx >= max_idx:
            boundaries.append(min_idx)
            prev_idx = min_idx
            continue

        best_idx = min_idx
        best_score = -1e9
        for cand_end in range(min_idx, max_idx + 1):
            w_pos = cum_words[cand_end - 1]
            dist_ratio = abs(w_pos - target_words) / max(1.0, float(total_words))
            score = -dist_ratio * 10.0
            last_sent = sentences[cand_end - 1]
            if last_sent.endswith(("?", "!", "...", "…", "—")):
                score += 0.9
            if cand_end - 1 > 0 and sentences[cand_end - 1].endswith("."):
                score += 0.2
            if score > best_score:
                best_score = score
                best_idx = cand_end

        boundaries.append(best_idx)
        prev_idx = best_idx

    boundaries.append(len(sentences))
    chunks: List[str] = []
    for k in range(episode_count):
        seg = " ".join(sentences[boundaries[k] : boundaries[k + 1]]).strip()
        if seg:
            chunks.append(seg)
    return chunks


def _clean_seo_tags(
    raw_tags: List[str],
    limit: int = 15,
    extra_forbidden: Optional[List[str]] = None,
) -> List[str]:
    out: List[str] = []
    seen = set()
    forbidden_norm = set(FORBIDDEN_SPAM_TAGS)
    for ft in extra_forbidden or []:
        f_clean = re.sub(r"[,#]+", " ", str(ft or "")).strip()
        if f_clean:
            forbidden_norm.add(f_clean.lower().replace(" ", ""))
            forbidden_norm.add(f_clean.lower())
    for t in raw_tags:
        clean = re.sub(r"[,#]+", " ", str(t or "")).strip()
        clean = re.sub(r"\s+", " ", clean)
        if not clean or len(clean) < 2:
            continue
        norm = clean.lower().replace(" ", "")
        if norm in forbidden_norm or clean.lower() in forbidden_norm or norm in seen:
            continue
        seen.add(norm)
        out.append(clean)
        if len(out) >= limit:
            break
    return out


def _clean_hashtags(raw_tags: List[str], limit: int = 6) -> List[str]:
    out: List[str] = []
    seen = set()
    for t in raw_tags:
        s = re.sub(r"[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ_]", "", str(t or "").strip().lstrip("#"))
        if len(s) < 2:
            continue
        norm = s.lower()
        if norm in seen:
            continue
        seen.add(norm)
        out.append(f"#{s}")
        if len(out) >= limit:
            break
    return out


def _infer_story_genre_and_tags(
    title: str,
    summary: str,
    narration: str,
    language: str,
    channel_name: str = "",
    channel_style: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Classifies story genre from actual episode content + extracts topic-grounded tags/hashtags
    instead of hardcoding horror/mystery labels on romance or real-life stories.
    """
    blob = f"{title} {summary} {narration}".lower()
    scores = {
        "romance_drama": sum(
            blob.count(k)
            for k in (
                "aşk", "aşık", "sevgi", "sevgili", "lise", "okul", "otobüs", "kalp",
                "ayrılık", "ihanet", "duygu", "kız", "gözyaş", "love", "heart", "school",
                "crush", "relationship", "betrayal",
            )
        ),
        "real_life": sum(
            blob.count(k)
            for k in (
                "gerçek hikaye", "yaşanmış", "hayat", "arkadaş", "kardeş", "aile", "baba",
                "anne", "dost", "meslek lisesi", "mahalle", "true story", "real life",
                "family", "friend", "lesson",
            )
        ),
        "mystery_thriller": sum(
            blob.count(k)
            for k in (
                "gizem", "gerilim", "korku", "lanet", "hayalet", "cinayet", "karanlık",
                "kayıp", "fener", "katil", "komplo", "ceset", "mystery", "horror",
                "suspense", "ghost", "murder", "thriller", "haunted",
            )
        ),
        "fantasy": sum(
            blob.count(k)
            for k in (
                "ejderha", "büyü", "sihir", "krallık", "cadı", "portal", "efsane",
                "dragon", "magic", "kingdom", "fantasy", "wizard", "curse",
            )
        ),
        "history": sum(
            blob.count(k)
            for k in (
                "osmanlı", "tarih", "savaş", "padişah", "imparator", "antik", "yüzyıl",
                "history", "empire", "war", "ancient", "king", "battle",
            )
        ),
    }

    best_genre = max(scores, key=lambda g: scores[g])
    if scores[best_genre] == 0:
        best_genre = "general"

    meta_rules = (channel_style or {}).get("metadata_rules") or {}
    style_tags = list(meta_rules.get("default_tags") or [])
    style_hashtags = list(meta_rules.get("default_hashtags") or [])
    forbidden_tags = list(meta_rules.get("forbidden_tags") or [])

    if language == "en":
        genre_tags_map = {
            "romance_drama": ["Love Story", "True Drama", "Emotional Story", "Audio Story"],
            "real_life": ["True Story", "Real Life Story", "Storytime", "Life Lesson"],
            "mystery_thriller": ["Mystery Story", "Suspense", "Dark Mystery", "Audio Story"],
            "fantasy": ["Fantasy Story", "Audio Tale", "Mythic Story"],
            "history": ["Historical Story", "True History", "Documentary Story"],
            "general": ["Audio Story", "Storytelling", "Short Story"],
        }
        genre_hash_map = {
            "romance_drama": ["Storytime", "LoveStory", "TrueStory", "AudioStory"],
            "real_life": ["TrueStory", "RealLife", "Storytime", "LifeStory"],
            "mystery_thriller": ["Mystery", "Suspense", "AudioStory", "Storytime"],
            "fantasy": ["Fantasy", "Storytime", "AudioStory"],
            "history": ["History", "TrueStory", "Storytime"],
            "general": ["Storytime", "AudioStory"],
        }
    else:
        genre_tags_map = {
            "romance_drama": ["Gerçek Hikaye", "Duygusal Hikaye", "Hayat Hikayeleri", "Sesli Hikaye"],
            "real_life": ["Gerçek Hikaye", "Yaşanmış Hikaye", "Hayat Hikayeleri", "Sesli Hikaye"],
            "mystery_thriller": ["Sesli Hikaye", "Gizemli Hikayeler", "Gerilim Hikayesi", "Hikaye Anlatımı"],
            "fantasy": ["Sesli Masal", "Fantastik Hikaye", "Hikaye Anlatımı"],
            "history": ["Tarihi Hikaye", "Gerçek Tarih", "Sesli Hikaye"],
            "general": ["Sesli Hikaye", "Hikaye Anlatımı", "Kısa Hikaye"],
        }
        genre_hash_map = {
            "romance_drama": ["GerçekHikaye", "HayatHikayesi", "SesliHikaye", "Hikaye"],
            "real_life": ["GerçekHikaye", "HayatHikayeleri", "SesliHikaye", "Hikaye"],
            "mystery_thriller": ["Gizem", "Gerilim", "SesliHikaye", "Hikaye"],
            "fantasy": ["Masal", "Fantastik", "SesliHikaye"],
            "history": ["Tarih", "GerçekHikaye", "SesliHikaye"],
            "general": ["Hikaye", "SesliHikaye"],
        }

    # Extract up to 2 salient clean words from title for topic-specific tagging
    stop_w = {
        "bir", "ve", "ile", "için", "ama", "bu", "şu", "bölüm", "part", "final",
        "the", "and", "of", "in", "to", "a", "an", "for", "with", "on", "hikaye",
    }
    title_clean = re.sub(r"\b(?:Bölüm|Part)\s*\d+(?:/\d+)?\b|\(Final\)", "", title, flags=re.IGNORECASE)
    title_words = [
        w.strip(".,:;!?\"'()-—–")
        for w in title_clean.split()
        if len(w.strip(".,:;!?\"'()-—–")) >= 4 and w.strip(".,:;!?\"'()-—–").lower() not in stop_w
    ]

    tags_pool: List[str] = [title_clean.strip()] if title_clean.strip() else []
    if channel_name and channel_name.strip():
        tags_pool.append(channel_name.strip())
    tags_pool.extend(style_tags)
    tags_pool.extend(genre_tags_map.get(best_genre, []))
    tags_pool.extend(title_words[:2])

    hash_pool: List[str] = []
    if channel_name and channel_name.strip():
        hash_pool.append(re.sub(r"\s+", "", channel_name.strip()))
    hash_pool.extend(style_hashtags)
    hash_pool.extend(genre_hash_map.get(best_genre, []))
    if best_genre in ("romance_drama", "real_life") and "lise" in blob:
        tags_pool.append("Lise Hikayesi")
        hash_pool.append("Lise")

    forbidden_norm = {
        re.sub(r"[,#\s]+", "", str(f)).lower()
        for f in forbidden_tags
        if str(f).strip()
    }
    cleaned_hashtags = [
        h for h in _clean_hashtags(hash_pool, limit=5)
        if re.sub(r"[,#\s]+", "", h).lower() not in forbidden_norm
    ]
    cleaned_tags = _clean_seo_tags(tags_pool, limit=15, extra_forbidden=forbidden_tags)

    return {
        "genre": best_genre,
        "tags": cleaned_tags,
        "hashtags": cleaned_hashtags,
    }


def _build_episode_image_prompts(episode_text: str, art_bible: str, ep_num: int, total_eps: int) -> List[Dict[str, str]]:
    """Builds 4 cohesive visual scene prompts anchored to shared series artBible."""
    sentences = _split_into_sentences(episode_text)
    if not sentences:
        sentences = [episode_text or f"Mystery story scene part {ep_num}"]

    picks: List[str] = []
    for s_idx in range(4):
        src_idx = min(len(sentences) - 1, int((s_idx / 4.0) * len(sentences)))
        snippet = re.sub(r"[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ\s,'-]", " ", sentences[src_idx])
        snippet = re.sub(r"\s+", " ", snippet).strip()[:140]
        picks.append(snippet)

    beats = ["Opening hook atmosphere", "Rising mystery discovery", "Dramatic tension climax", "Lingering final shadow"]
    prompts: List[Dict[str, str]] = []
    for idx, beat in enumerate(beats):
        prompts.append(
            {
                "key": f"scene_{idx + 1}",
                "prompt": (
                    f"{beat} for Episode {ep_num}/{total_eps}: {picks[idx]}. "
                    f"Visual Style: {art_bible}. Strict: NO text, NO letters, NO watermarks."
                ),
            }
        )
    return prompts


def extract_story_hud_metadata(text: str, ep_num: int = 1, total_eps: int = 1) -> Dict[str, Any]:
    """Extracts HUD counter/day/budget & optional A/B interactive choice pairs from an episode script."""
    raw = (text or "").strip()
    clean = re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]\s*:?\s*", "", raw)

    day_label = f"BÖLÜM {ep_num}/{total_eps}" if total_eps > 1 else f"BÖLÜM {ep_num}"
    m_day_slash = re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})\s*(?:g[uü]n|b[oö]l[uü]m)?\b", clean, re.IGNORECASE)
    m_day_ord = re.search(r"\b(\d{1,2})\.\s*g[uü]n\b|\bg[uü]n\s*(\d{1,2})\b", clean, re.IGNORECASE)
    if m_day_slash:
        day_label = f"GÜN {m_day_slash.group(1)}/{m_day_slash.group(2)}"
    elif m_day_ord:
        d_num = m_day_ord.group(1) or m_day_ord.group(2)
        day_label = f"{d_num}. GÜN"

    money_iter = list(re.finditer(
        r"(?:\$?\s*\d[\d\.\,]*\s*(?:milyon|milyar|bin|million|billion)?\s*(?:dolar|tl|euro|\$))",
        clean,
        flags=re.IGNORECASE,
    ))
    non_expense_money = [
        mm.group(0).strip()
        for idx_m, mm in enumerate(money_iter)
        if idx_m == 0 or not any(
            w in clean[max(0, mm.start() - 28) : min(len(clean), mm.end() + 28)].lower()
            for w in ("ücret", "ucret", "fatura", "kesildi", "ceza", "harcanan", "harcadı", "ödedi", "fee", "spent", "cost", "fine", "tax", "vergi")
        )
    ]
    remaining_value = (
        non_expense_money[-1]
        if non_expense_money
        else (money_iter[-1].group(0).strip() if money_iter else "")
    )

    def _clean_choice(raw_opt: str, max_len: int = 80) -> str:
        txt = re.split(r"\s+(?:[AB][.:)]|Yorumlara\b|Comment\b)", raw_opt or "", maxsplit=1, flags=re.IGNORECASE)[0]
        return re.sub(r"\s+", " ", txt).strip(" .,:;!?\"“”")[:max_len]

    m_a = re.search(r"(?:^|\n|\s)A[.:)]\s*([^\n.!?]{4,85})", clean)
    m_b = re.search(r"(?:^|\n|\s)B[.:)]\s*([^\n.!?]{4,85})", clean)
    opt_a = _clean_choice(m_a.group(1), 80) if m_a else ""
    opt_b = _clean_choice(m_b.group(1), 80) if m_b else ""

    return {
        "day_label": day_label,
        "remaining_value": remaining_value,
        "has_choices": bool(opt_a and opt_b),
        "option_a": opt_a,
        "option_b": opt_b,
    }


def split_story_hybrid(
    raw_text: str,
    episode_count: int = 3,
    title: str = "",
    language: str = "tr",
    channel_name: str = "",
    keywords: str = "",
    target_duration_sec: int = 60,
    narration_style: str = "staccato_hud_ab",
    interactive_choice_ending: bool = True,
    previous_choice_note: str = "",
    channel_handle: str = "",
    channel_style: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Splits raw story text into N cohesive episodes using hybrid detection:
    - Respects explicit --- / Bölüm X / Part X dividers if present
    - Otherwise performs cliffhanger-aware sentence boundary splitting
    - Supports target_duration_sec (15..180s per episode) calibrated to ~125 WPM (2.10 words/sec)
    - Supports both interactive A/B voting endings and choice-free continuous storytelling
    - Produces shared artBible, localized titles/descriptions, spam-free tags, HUD metadata, and 4 scene prompts per part
    """
    cleaned_raw = (raw_text or "").strip()
    if not cleaned_raw:
        raise ValueError("Hikaye metni boş olamaz.")

    eff_style = (narration_style or "staccato_hud_ab").strip()
    eff_choice = bool(interactive_choice_ending)
    prev_choice = (previous_choice_note or "").strip()
    words_per_sec = 2.55 if eff_style == "classic_storybook" else 2.10

    clamped_dur = max(15, min(180, int(target_duration_sec or 60)))
    total_raw_words = max(1, len(cleaned_raw.split()))
    if int(episode_count or 0) <= 0:
        words_per_ep = max(30.0, float(clamped_dur) * words_per_sec)
        ep_target = max(1, min(10, int(round(total_raw_words / words_per_ep)) or 1))
    else:
        ep_target = max(1, min(10, int(episode_count)))
    lang_code = "en" if (language or "tr").lower().startswith("en") else "tr"
    clean_title = (title or "").strip() or (
        "Mysterious Chronicles" if lang_code == "en" else "Gizemli Hikaye"
    )
    clean_title = clean_title[:75]

    manual_sections = detect_manual_episode_splits(cleaned_raw)
    split_mode = "smart_cliffhanger"
    section_texts: List[Dict[str, str]] = []

    if manual_sections:
        if len(manual_sections) == ep_target:
            split_mode = "manual_markers"
            section_texts = manual_sections
        elif len(manual_sections) > ep_target:
            split_mode = "manual_rebalanced"
            bucket_sz = len(manual_sections) / float(ep_target)
            for idx in range(ep_target):
                s_i = int(round(idx * bucket_sz))
                e_i = int(round((idx + 1) * bucket_sz))
                grp = manual_sections[s_i:max(s_i + 1, e_i)]
                merged_text = "\n\n".join(g["text"] for g in grp).strip()
                heading = grp[0].get("heading") or ""
                section_texts.append({"heading": heading, "text": merged_text})
        else:
            split_mode = "manual_expanded"
            all_sents = _split_into_sentences("\n\n".join(g["text"] for g in manual_sections))
            for ch_txt in _split_sentences_cliffhanger(all_sents, ep_target):
                section_texts.append({"heading": "", "text": ch_txt})
    else:
        all_sents = _split_into_sentences(cleaned_raw)
        for ch_txt in _split_sentences_cliffhanger(all_sents, ep_target):
            section_texts.append({"heading": "", "text": ch_txt})

    actual_n = max(1, len(section_texts))
    art_bible = (
        "Atmospheric Obsidian Storybook Cinema style — dark volumetric amber candlelight and cool "
        "moonlight shadows blending crisp 3D depth with hand-inked painterly oil strokes, cohesive "
        f"world continuity for '{clean_title}', zero text or watermarks inside images"
    )

    kw_list = [k.strip() for k in (keywords or "").split(",") if k.strip()]

    slug = re.sub(r"[^a-zA-Z0-9]+", "_", clean_title.lower()).strip("_")[:28] or "story"
    ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    prefix = "story" if lang_code == "en" else "hikaye"
    series_folder = f"{prefix}_{ts_str}_{slug}"

    clean_chan_name = (channel_name or "").strip()
    clean_handle = (channel_handle or "").strip()
    if clean_chan_name and clean_handle and clean_handle.lower() not in clean_chan_name.lower():
        channel_line_en = f"Channel: {clean_chan_name} ({clean_handle})"
        channel_line_tr = f"Kanal: {clean_chan_name} ({clean_handle})"
    elif clean_chan_name:
        channel_line_en = f"Channel: {clean_chan_name}"
        channel_line_tr = f"Kanal: {clean_chan_name}"
    else:
        channel_line_en = ""
        channel_line_tr = ""

    meta_rules = (channel_style or {}).get("metadata_rules") or {}
    forbidden_tags = list(meta_rules.get("forbidden_tags") or [])

    episodes: List[Dict[str, Any]] = []
    for idx, sec in enumerate(section_texts):
        ep_num = idx + 1
        raw_body = sec["text"].strip()
        parsed_ep = _parse_structured_episode_body(raw_body)
        body_text = parsed_ep["narration"].strip() or raw_body
        scene_beats = parsed_ep["scene_beats"]
        ep_summary = parsed_ep["summary"]
        sub_head = sec.get("heading", "").strip()
        sub_head_clean = re.sub(r"^(?:Bölüm|Part)\s*\d+\s*[:.\-]?\s*", "", sub_head, flags=re.IGNORECASE).strip()

        genre_pack = _infer_story_genre_and_tags(
            title=clean_title,
            summary=ep_summary,
            narration=body_text,
            language=lang_code,
            channel_name=clean_chan_name,
            channel_style=channel_style,
        )
        hash_line = " ".join(genre_pack["hashtags"])

        if lang_code == "en":
            ep_title = (
                f"{clean_title} — Part {ep_num}/{actual_n}"
                + (" (Final)" if actual_n > 1 and ep_num == actual_n else "")
                + (f": {sub_head_clean}" if sub_head_clean else "")
            )[:95]
            if eff_choice and ep_num < actual_n:
                cta_line = "Comment A or B — you decide what happens in the next episode!"
            elif ep_num < actual_n:
                cta_line = f"Part {ep_num + 1}/{actual_n} drops next — follow so you don't miss the continuation!"
            else:
                cta_line = f"Final Part ({ep_num}/{actual_n}). Subscribe for more real stories!"
            src_snip = ep_summary or re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]\s*:?\s*", "", body_text)
            snippet = src_snip[:200].rstrip() + ("..." if len(src_snip) > 200 else "")
            desc_parts = [ep_title, snippet, cta_line]
            footer_bits = [b for b in (channel_line_en, hash_line) if b]
            if footer_bits:
                desc_parts.append("\n".join(footer_bits))
            ep_desc = "\n\n".join(p for p in desc_parts if p)
            ep_tags = _clean_seo_tags(
                genre_pack["tags"] + [f"Part {ep_num}"] + kw_list,
                extra_forbidden=forbidden_tags,
            )
        else:
            ep_title = (
                f"{clean_title} — Bölüm {ep_num}/{actual_n}"
                + (" (Final)" if actual_n > 1 and ep_num == actual_n else "")
                + (f": {sub_head_clean}" if sub_head_clean else "")
            )[:95]
            if eff_choice and ep_num < actual_n:
                cta_line = "Yorumlara A ya da B yazın — sıradaki bölümü siz belirleyin!"
            elif ep_num < actual_n:
                cta_line = f"Devamı Bölüm {ep_num + 1}/{actual_n}'de — sıradaki bölümü kaçırmamak için abone olmayı unutmayın!"
            else:
                outro_tpl = ((channel_style or {}).get("narration_style") or {}).get("outro_formula") or ""
                if "yaşanmış gerçek" in body_text.lower() or "gerçek bir hikaye" in body_text.lower() or "gerçek bir hikâye" in body_text.lower():
                    cta_line = f"Final Bölümü ({ep_num}/{actual_n}). Yaşanmış gerçek hikayeler için abone olmayı unutmayın!"
                elif outro_tpl:
                    cta_line = f"Final Bölümü ({ep_num}/{actual_n})."
                else:
                    cta_line = f"Final Bölümü ({ep_num}/{actual_n}). Yeni hikayeler için abone olmayı unutmayın!"
            src_snip = ep_summary or re.sub(r"\[[A-Za-zÇĞİÖŞÜçğıöşü0-9_\-\s]+\]\s*:?\s*", "", body_text)
            snippet = src_snip[:200].rstrip() + ("..." if len(src_snip) > 200 else "")
            desc_parts = [ep_title, snippet, cta_line]
            footer_bits = [b for b in (channel_line_tr, hash_line) if b]
            if footer_bits:
                desc_parts.append("\n".join(footer_bits))
            ep_desc = "\n\n".join(p for p in desc_parts if p)
            ep_tags = _clean_seo_tags(
                genre_pack["tags"] + [f"Bölüm {ep_num}"] + kw_list,
                extra_forbidden=forbidden_tags,
            )

        word_cnt = len(body_text.split())
        episodes.append(
            {
                "episode_number": ep_num,
                "total_episodes": actual_n,
                "title": ep_title,
                "narration": body_text,
                "summary": ep_summary,
                "scene_beats": scene_beats,
                "description": ep_desc,
                "tags": ep_tags,
                "word_count": word_cnt,
                "target_duration_sec": clamped_dur,
                "estimated_duration_sec": round(word_cnt / words_per_sec, 1),
                "hud_metadata": extract_story_hud_metadata(body_text, ep_num=ep_num, total_eps=actual_n),
                "image_prompts": _build_episode_image_prompts(body_text, art_bible, ep_num, actual_n),
            }
        )

    return {
        "series_folder": series_folder,
        "series_title": clean_title,
        "language": lang_code,
        "split_mode": split_mode,
        "narration_style": eff_style,
        "interactive_choice_ending": eff_choice,
        "previous_choice_note": prev_choice,
        "target_duration_sec": clamped_dur,
        "total_episodes": len(episodes),
        "art_bible": art_bible,
        "episodes": episodes,
    }


class StorySeriesQueueStore:
    """Thread-safe JSON persistence for Dashboard -> Gemini Extension multi-episode story jobs."""

    def __init__(self, store_path: Optional[Path] = None):
        self.store_path = Path(store_path) if store_path else QUEUE_FILE_PATH

    def _read_all(self) -> List[Dict[str, Any]]:
        if not self.store_path.exists():
            return []
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _write_all(self, items: List[Dict[str, Any]]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(json.dumps(items[-50:], ensure_ascii=False, indent=2), encoding="utf-8")

    def enqueue_job(self, job_payload: Dict[str, Any]) -> Dict[str, Any]:
        with _QUEUE_LOCK:
            items = self._read_all()
            job = {
                "job_id": f"story_job_{int(time.time())}_{uuid.uuid4().hex[:6]}",
                "status": "pending",
                "created_at": datetime.now().isoformat(),
                **job_payload,
            }
            items.append(job)
            self._write_all(items)
            return job

    def list_pending(self, channel_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with _QUEUE_LOCK:
            items = self._read_all()
            pending = [j for j in items if j.get("status") == "pending"]
            if channel_id:
                pending = [j for j in pending if j.get("channel_id") == channel_id]
            return pending

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with _QUEUE_LOCK:
            for j in self._read_all():
                if j.get("job_id") == job_id:
                    return j
            return None

    def mark_completed(self, job_id: str, result: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        with _QUEUE_LOCK:
            items = self._read_all()
            updated = None
            for j in items:
                if j.get("job_id") == job_id:
                    j["status"] = "completed"
                    j["completed_at"] = datetime.now().isoformat()
                    if result is not None:
                        j["result"] = result
                    updated = j
                    break
            if updated is not None:
                self._write_all(items)
            return updated
