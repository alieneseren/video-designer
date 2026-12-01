from __future__ import annotations

import json
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List


_CACHE_PATH = Path(__file__).resolve().parent.parent.parent.parent / "scratch" / "live_trends_cache.json"
_CACHE_TTL_SEC = 1800  # 30 minutes

_EVERGREEN_FALLBACKS: List[Dict[str, str]] = [
    {"topic": "GTA 6", "category": "gaming", "source": "fallback"},
    {"topic": "Minecraft", "category": "gaming", "source": "fallback"},
    {"topic": "Fortnite", "category": "gaming", "source": "fallback"},
    {"topic": "Elden Ring", "category": "gaming", "source": "fallback"},
    {"topic": "Roblox", "category": "gaming", "source": "fallback"},
    {"topic": "Valorant", "category": "gaming", "source": "fallback"},
    {"topic": "AI NPCs", "category": "pop_culture", "source": "fallback"},
    {"topic": "VR Gaming", "category": "gaming", "source": "fallback"},
]

_VIRAL_FORMATS = [
    "{topic} Logic",
    "Me playing {topic} :",
    "{topic} in Real Life",
    "When {topic} Finally Drops",
    "NPCs in {topic} Be Like",
]

_GAMING_KEYWORDS = (
    "gta", "minecraft", "fortnite", "elden", "roblox", "valorant", "steam",
    "playstation", "ps5", "xbox", "nintendo", "switch", "game", "gaming",
    "palworld", "helldivers", "cyberpunk", "witcher", "call of duty", "cod",
    "league of legends", "cs2", "apex", "zelda", "mario", "hollow knight",
    "silksong", "doom", "halo", "arc raiders", "monster hunter", "trailer",
)

_KNOWN_TITLES = [
    ("gta 6", "GTA 6"),
    ("gta vi", "GTA 6"),
    ("grand theft auto vi", "GTA 6"),
    ("grand theft auto 6", "GTA 6"),
    ("grand theft auto", "GTA"),
    ("minecraft", "Minecraft"),
    ("fortnite", "Fortnite"),
    ("elden ring", "Elden Ring"),
    ("roblox", "Roblox"),
    ("valorant", "Valorant"),
    ("cyberpunk", "Cyberpunk"),
    ("switch 2", "Switch 2"),
    ("nintendo switch 2", "Switch 2"),
    ("nintendo", "Nintendo"),
    ("silksong", "Silksong"),
    ("helldivers", "Helldivers 2"),
    ("monster hunter", "Monster Hunter"),
    ("call of duty", "Call of Duty"),
    ("palworld", "Palworld"),
    ("witcher 4", "Witcher 4"),
    ("doom", "DOOM"),
    ("mario kart", "Mario Kart"),
    ("pokemon", "Pokemon"),
    ("zelda", "Zelda"),
    ("steam", "Steam"),
    ("playstation", "PlayStation"),
    ("ps5", "PS5"),
    ("xbox", "Xbox"),
    ("marvel", "Marvel"),
    ("batman", "Batman"),
    ("spider-man", "Spider-Man"),
    ("spiderman", "Spider-Man"),
    ("john wick", "John Wick"),
    ("arc raiders", "ARC Raiders"),
    ("counter-strike", "CS2"),
    ("cs2", "CS2"),
    ("valorant", "Valorant"),
    ("league of legends", "LoL"),
]

_NOISE_PREFIXES = (
    "what time", "how to ", "when is ", "why is ", "where is ",
    "winter storm", "weather", "forecast", "jetblue", "flight",
    "lottery", "powerball", "mega millions", "obituary", "walmart",
    "black friday", "cyber monday", "small business",
)


def _extract_short_topic(raw_title: str) -> str:
    low = (raw_title or "").lower()
    for needle, canonical in _KNOWN_TITLES:
        if needle in low:
            return canonical
    return ""


def _fetch_gaming_rss(url: str, source_name: str, timeout: float = 4.0) -> List[Dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BluhBoxTrendBot/1.0"})
    items: List[Dict[str, str]] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    for item in root.findall(".//item")[:14]:
        title_el = item.find("title")
        title = (title_el.text or "").strip() if title_el is not None else ""
        if not title:
            continue
        short = _extract_short_topic(title)
        if not short:
            continue
        items.append({
            "topic": short,
            "raw_title": title[:140],
            "category": "gaming",
            "source": source_name,
        })
    return items


def _fetch_reddit_hot(subreddit: str, timeout: float = 4.0) -> List[Dict[str, str]]:
    url = f"https://www.reddit.com/r/{subreddit}/hot.json?limit=8"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BluhBoxTrendFetcher/1.0 (+https://youtube.com/@BluhBox)"},
    )
    items: List[Dict[str, str]] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    children = ((data or {}).get("data") or {}).get("children") or []
    for child in children:
        post = (child or {}).get("data") or {}
        if post.get("stickied"):
            continue
        title = str(post.get("title") or "").strip()
        if not title:
            continue
        short = _extract_short_topic(title)
        items.append({
            "topic": short,
            "raw_title": title[:140],
            "category": "gaming" if any(k in title.lower() for k in _GAMING_KEYWORDS) else "pop_culture",
            "source": f"reddit:r/{subreddit}",
        })
    return items


def _fetch_google_trends_rss(timeout: float = 4.0) -> List[Dict[str, str]]:
    url = "https://trends.google.com/trending/rss?geo=US"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BluhBoxTrendFetcher/1.0"},
    )
    items: List[Dict[str, str]] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    for item in root.findall(".//item")[:12]:
        title_el = item.find("title")
        title = (title_el.text or "").strip() if title_el is not None else ""
        if not title:
            continue
        low = title.lower()
        if any(np in low for np in _NOISE_PREFIXES):
            continue
        short = _extract_short_topic(title)
        if not short:
            continue
        cat = "gaming" if any(k in low for k in _GAMING_KEYWORDS) else "pop_culture"
        items.append({
            "topic": short,
            "raw_title": title[:140],
            "category": cat,
            "source": "google_trends:US",
        })
    return items


_PLATFORM_TOPICS = {"xbox", "playstation", "ps5", "steam", "nintendo", "switch 2"}


def _dedupe_and_format(raw_items: List[Dict[str, str]], limit: int = 8) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for item in raw_items:
        topic = str(item.get("topic") or "").strip()
        if not topic:
            continue
        key = topic.lower()
        if key in seen:
            continue
        seen.add(key)
        fmt = _VIRAL_FORMATS[len(out) % len(_VIRAL_FORMATS)]
        if key in _PLATFORM_TOPICS and fmt == "Me playing {topic} :":
            fmt = "{topic} Logic"
        out.append({
            "topic": topic,
            "raw_title": item.get("raw_title") or topic,
            "category": item.get("category") or "gaming",
            "source": item.get("source") or "fallback",
            "suggested_hook": fmt.format(topic=topic),
            "suggested_prompt": (
                f"Create a hilarious 15s 3D blocky-city Shorts comedy about '{fmt.format(topic=topic)}' "
                f"starring our Retro Mini-TV Head mascot and shocked human NPCs."
            ),
        })
        if len(out) >= limit:
            break
    return out


def get_live_trends(limit: int = 6, force_refresh: bool = False) -> Dict[str, Any]:
    """Fetches current viral gaming & pop-culture trends with 30-min cache + safe offline fallback."""
    now = time.time()
    if not force_refresh and _CACHE_PATH.exists():
        try:
            cached = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
            if now - float(cached.get("fetched_at", 0)) < _CACHE_TTL_SEC and cached.get("trends"):
                return {
                    "ok": True,
                    "cached": True,
                    "fetched_at": cached["fetched_at"],
                    "trends": cached["trends"][:limit],
                }
        except Exception:
            pass

    collected: List[Dict[str, str]] = []
    for sub in ("gaming", "Games"):
        try:
            collected.extend(_fetch_reddit_hot(sub, timeout=3.5))
        except Exception:
            pass

    for rss_url, src_nm in (
        ("https://feeds.feedburner.com/ign/games-all", "ign:games"),
        ("https://www.pcgamer.com/rss/", "pcgamer"),
    ):
        try:
            collected.extend(_fetch_gaming_rss(rss_url, src_nm, timeout=3.5))
        except Exception:
            pass

    try:
        gt = _fetch_google_trends_rss(timeout=3.5)
        gaming_gt = [g for g in gt if g.get("category") == "gaming"]
        other_gt = [g for g in gt if g.get("category") != "gaming"]
        collected.extend(gaming_gt + other_gt)
    except Exception:
        pass

    live_count = len(collected)
    # Keep specific game titles ahead of platform/store names & general news
    gaming_games = [
        x for x in collected
        if x.get("category") == "gaming" and str(x.get("topic") or "").lower() not in _PLATFORM_TOPICS
    ]
    gaming_platforms = [
        x for x in collected
        if x.get("category") == "gaming" and str(x.get("topic") or "").lower() in _PLATFORM_TOPICS
    ]
    pop_next = [x for x in collected if x.get("category") != "gaming"]
    collected = gaming_games + _EVERGREEN_FALLBACKS + gaming_platforms + pop_next

    trends = _dedupe_and_format(collected, limit=max(limit, 8))
    payload = {
        "ok": True,
        "cached": False,
        "live_hits": live_count,
        "fetched_at": int(now),
        "trends": trends,
    }
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

    return {
        "ok": True,
        "cached": False,
        "live_hits": live_count,
        "fetched_at": payload["fetched_at"],
        "trends": trends[:limit],
    }
