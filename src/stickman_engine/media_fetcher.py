"""Klasörden Stickman stüdyosu için güvenilir Wikimedia Commons görsel çekici.

- Wikimedia politikasına uygun User-Agent (iletişim bilgisiyle)
- İstekler arası bekleme + 429/503 için Retry-After / üstel geri çekilme
- Dosya uzantısı URL'den değil başlıktan okunur
- Aday listesi, sorgu gevşetme, disk önbelleği
- Bulunamayan görseller SESSİZCE yutulmaz: ayrıntılı rapor döner
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = PROJECT_ROOT / "data" / "media_cache"
MIN_INTERVAL = 1.5
MAX_RETRIES = 5
THUMB_WIDTHS = (1280, 960)
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
BANNED_KEYWORDS = (
    "nude", "naked", "erotic", "nymph", "satyr", "odalisque", "harem", "breast", "lingerie",
    "logo", "signature", "autograph", "banner", "icon", "emblem", "stamp", "plaque", "certificate",
)


class MediaFetchError(RuntimeError):
    def __init__(self, message: str, missing: list[dict[str, str]]):
        super().__init__(message)
        self.missing = missing


class _HttpError(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind


def user_agent() -> str:
    contact = os.environ.get("STUDIO_CONTACT_EMAIL", "").strip() or "studio@localhost.invalid"
    return f"StickmanFolderStudio/2.0 (video production tool; contact: {contact}) python-urllib/{sys.version_info.major}.{sys.version_info.minor}"


def ca_bundle_path() -> str:
    try:
        import certifi
        return certifi.where()
    except Exception:
        pass
    for candidate in ("/etc/ssl/cert.pem", "/opt/homebrew/etc/ca-certificates/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if Path(candidate).is_file():
            return candidate
    return ""


class WikimediaClient:
    def __init__(self, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        ca = ca_bundle_path()
        self.ctx = ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()
        self._sleep = sleep
        self._clock = clock
        self._last = 0.0

    def _throttle(self) -> None:
        wait = MIN_INTERVAL - (self._clock() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = self._clock()

    def get(self, url: str, timeout: int = 40) -> bytes:
        delay = 2.0
        last: _HttpError | None = None
        for _ in range(MAX_RETRIES):
            self._throttle()
            req = urllib.request.Request(url, headers={"User-Agent": user_agent(), "Accept": "*/*"})
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as resp:
                    return resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 503):
                    last = _HttpError("429 hız sınırı" if exc.code == 429 else "503 sunucu meşgul")
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    try:
                        wait = float(retry_after) if retry_after else delay
                    except ValueError:
                        wait = delay
                    self._sleep(min(wait, 60))
                    delay = min(delay * 2, 30)
                    continue
                if exc.code == 403:
                    raise _HttpError("403 erişim reddedildi")
                raise _HttpError(f"HTTP {exc.code}")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = _HttpError("ağ hatası", str(exc))
                self._sleep(delay)
                delay = min(delay * 2, 30)
        raise last or _HttpError("ağ hatası")

    def search(self, query: str) -> list[dict[str, Any]]:
        params = urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query}",
            "gsrnamespace": 6, "gsrlimit": 15, "prop": "imageinfo",
            "iiprop": "url|size|extmetadata", "iiurlwidth": THUMB_WIDTHS[0], "format": "json",
        })
        data = json.loads(self.get(f"https://commons.wikimedia.org/w/api.php?{params}", timeout=25).decode("utf-8"))
        pages = sorted((data.get("query", {}).get("pages") or {}).values(), key=lambda p: p.get("index", 0))
        out = []
        for page in pages:
            title = str(page.get("title", ""))
            low = title.lower()
            if not low.endswith(IMAGE_EXT) or any(b in low for b in BANNED_KEYWORDS):
                continue
            ii = (page.get("imageinfo") or [{}])[0]
            if ii.get("width", 0) < 700 or ii.get("height", 0) < 450:
                continue
            meta = ii.get("extmetadata") or {}
            desc = str((meta.get("ImageDescription") or {}).get("value", "")).lower()
            if any(b in desc for b in BANNED_KEYWORDS[:9]):
                continue
            out.append({
                "title": title,
                "thumb": ii.get("thumburl") or ii.get("url"),
                "orig": ii.get("url"),
                "size": ii.get("size") or 0,
                "license": (meta.get("LicenseShortName") or {}).get("value", "CC/PD"),
            })
        return out


def _convert(raw: bytes, dest: Path) -> bool:
    tmp = dest.with_suffix(".dl")
    tmp.write_bytes(raw)
    try:
        proc = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-frames:v", "1", str(dest)],
            capture_output=True, timeout=60, check=False,
        )
    finally:
        tmp.unlink(missing_ok=True)
    return proc.returncode == 0 and dest.is_file() and dest.stat().st_size > 5000


def _query_variants(query: str) -> list[str]:
    words = query.split()
    return [q for q in dict.fromkeys([query, " ".join(words[:3]), " ".join(words[:2])]) if q]


def fetch_one(client: WikimediaClient, query: str, dest: Path, used_urls: set[str], cache_dir: Path = CACHE_DIR) -> dict[str, str]:
    """Bir sorgu için görsel indirir. Başarıda kaynak bilgisi döner, değilse MediaFetchError benzeri _HttpError/LookupError fırlatır."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(query.strip().lower().encode()).hexdigest()
    cached, cached_meta = cache_dir / f"{key}.png", cache_dir / f"{key}.json"
    if cached.is_file() and cached_meta.is_file():
        meta = json.loads(cached_meta.read_text(encoding="utf-8"))
        if meta.get("url") not in used_urls:
            shutil.copy2(cached, dest)
            used_urls.add(meta["url"])
            return meta
    reason = "eşleşen uygun görsel bulunamadı"
    for q in _query_variants(query):
        try:
            candidates = client.search(q)
        except _HttpError as exc:
            reason = exc.kind
            continue
        for cand in candidates:
            if cand["thumb"] in used_urls:
                continue
            urls = [cand["thumb"]]
            if cand["thumb"] and f"{THUMB_WIDTHS[0]}px" in cand["thumb"]:
                urls.append(cand["thumb"].replace(f"{THUMB_WIDTHS[0]}px", f"{THUMB_WIDTHS[1]}px"))
            if cand["orig"] and 0 < cand["size"] <= 12 * 1024 * 1024:
                urls.append(cand["orig"])
            for url in urls:
                try:
                    raw = client.get(url, timeout=60)
                except _HttpError as exc:
                    reason = exc.kind
                    continue
                if _convert(raw, dest):
                    meta = {"title": cand["title"], "license": cand["license"], "url": cand["thumb"].split("?")[0]}
                    used_urls.add(cand["thumb"])
                    shutil.copy2(dest, cached)
                    cached_meta.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
                    return meta
                reason = "indirilen dosya geçerli görsel değil"
    raise LookupError(reason)


_SHIM = '''
import time, urllib.request, urllib.error, os
_ua = os.environ.get("STUDIO_WIKI_UA", "")
_orig = urllib.request.urlopen
_last = [0.0]
def _urlopen(req, *a, **k):
    if isinstance(req, str):
        req = urllib.request.Request(req)
    if _ua:
        req.remove_header("User-agent")
        req.add_header("User-Agent", _ua)
    delay = 2.0
    for attempt in range(5):
        wait = 1.5 - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        try:
            return _orig(req, *a, **k)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 4:
                try:
                    ra = float(e.headers.get("Retry-After") or delay)
                except Exception:
                    ra = delay
                time.sleep(min(ra, 60)); delay = min(delay * 2, 30); continue
            raise
urllib.request.urlopen = _urlopen
'''


def run_project_script(working_dir: Path) -> None:
    script = working_dir / "scripts" / "fetch_media.py"
    if not script.is_file():
        return
    shim_dir = working_dir / ".studio_shim"
    shim_dir.mkdir(exist_ok=True)
    (shim_dir / "sitecustomize.py").write_text(_SHIM, encoding="utf-8")
    env = dict(os.environ)
    ca = ca_bundle_path()
    if ca:
        env["SSL_CERT_FILE"] = ca
    env["STUDIO_WIKI_UA"] = user_agent()
    env["PYTHONPATH"] = str(shim_dir) + os.pathsep + env.get("PYTHONPATH", "")
    try:
        subprocess.run([sys.executable, str(script)], cwd=working_dir, env=env, capture_output=True,
                       text=True, timeout=300, check=False)
    except Exception as exc:
        print(f"[MediaFetcher] proje scripti çalışmadı: {exc}")
    finally:
        shutil.rmtree(shim_dir, ignore_errors=True)


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest() if path.is_file() else ""


def fetch_media(working_dir: Path, progress=None, client: WikimediaClient | None = None) -> dict[str, Any]:
    """mediaQuery'li tüm sahnelerin görselini getirir. Eksik kalan varsa MediaFetchError fırlatır."""
    try:
        timeline = json.loads((working_dir / "src" / "timeline.json").read_text(encoding="utf-8"))
    except Exception:
        return {"ran": False, "resolved": [], "credits": []}
    wanted: dict[str, dict[str, Any]] = {}
    for scene in timeline.get("scenes", []):
        query = str(scene.get("mediaQuery") or "").strip()
        rel = str(scene.get("imageFile") or "").strip()
        if query and rel:
            entry = wanted.setdefault(rel, {"query": query, "scenes": []})
            entry["scenes"].append(str(scene.get("id") or ""))
    if not wanted:
        return {"ran": False, "resolved": [], "credits": []}

    public = (working_dir / "public").resolve()
    before = {rel: _md5(public / Path(*PurePosixPath(rel).parts)) for rel in wanted}
    client = client or WikimediaClient()
    used: set[str] = set()
    resolved: dict[str, dict[str, str]] = {}
    reasons: dict[str, str] = {}
    total = len(wanted)

    def _solve(rel: str, info: dict[str, Any]) -> None:
        dest = (public / Path(*PurePosixPath(rel).parts)).resolve()
        if not dest.is_relative_to(public):
            reasons[rel] = "geçersiz dosya yolu"
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            resolved[rel] = fetch_one(client, info["query"], dest, used)
            reasons.pop(rel, None)
        except LookupError as exc:
            reasons[rel] = str(exc)
        except _HttpError as exc:
            reasons[rel] = exc.kind

    for i, (rel, info) in enumerate(wanted.items(), start=1):
        if progress:
            progress(min(7, 2 + i * 5 // total), f"Görsel {i}/{total} çekiliyor: {info['query']}")
        _solve(rel, info)

    if reasons:  # proje script'i ikinci şans (kendi mantığı, shim'li)
        run_project_script(working_dir)
        for rel in list(reasons):
            dest = public / Path(*PurePosixPath(rel).parts)
            if _md5(dest) and _md5(dest) != before[rel]:
                resolved[rel] = {"title": "", "license": "", "url": ""}
                reasons.pop(rel)

    if reasons:
        missing = [
            {"image": rel, "query": wanted[rel]["query"], "scenes": ", ".join(wanted[rel]["scenes"]), "reason": reason}
            for rel, reason in reasons.items()
        ]
        lines = [f"- {m['image']} (sahne: {m['scenes']}) — sorgu: \"{m['query']}\" — sebep: {m['reason']}" for m in missing]
        raise MediaFetchError(
            f"{len(missing)}/{total} görsel bulunamadı/indirilemedi. Render başlatılmadı. "
            "Zip'te bu görseller için `mediaQuery` değerlerini daha basit/yaygın İngilizce terimlerle yeniden yazıp zip'i tekrar üretin:\n"
            + "\n".join(lines),
            missing,
        )

    credits = [
        {"file": rel, "title": m["title"], "license": m["license"], "url": m["url"]}
        for rel, m in resolved.items() if m.get("url")
    ]
    if credits:
        with open(working_dir / "credits.txt", "w", encoding="utf-8") as fh:
            for c in credits:
                fh.write(f"{c['file']} | {c['title']} | {c['license']} | {c['url']}\n")
    return {"ran": True, "resolved": list(resolved), "credits": credits}
