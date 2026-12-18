"""
sim_engine.py
=============
Yerel Ollama modelleriyle (ör. gpt-oss:20b) çalışan Truman Show / Maymun Aklı tarzı
kalıcı SQLite yaşam simülasyonu motoru.

Özellikler:
- Konu (Dijital İkiz), kendini gerçek bir insan sanır; asla yapay zeka olduğunu bilmez.
- Yönetmen / Dünya katmanı sahneyi ve seçilen anomaliyi/hatayı adım adım enjekte eder.
- Günlük transkriptler SQLite içinde %100 kelimesi kelimesine (verbatim) saklanır.
- Her gün sonunda Şüphe Metresi (0–100%) ve kalıcı bölüm hafızası güncellenir.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parents[2]
SIM_DATA_DIR = BASE_DIR / "data" / "simulation_films"
DEFAULT_DB_PATH = SIM_DATA_DIR / "simulations.db"
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
LMSTUDIO_BASE_URL = os.environ.get("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234").rstrip("/")

ANOMALY_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "normal_day",
        "title": "Sıradan Gün (Temel Kurulum)",
        "suspicion_hint": 0,
        "description_tr": "Sabah kahvesi, komşuyla selamlaşma ve günlük rutin. Henüz hiçbir hata yok.",
        "description_en": "Quiet morning coffee, polite neighbor greeting, ordinary daily routine with zero glitches.",
    },
    {
        "id": "npc_loop",
        "title": "Tekrarlayan Komşu (NPC Döngüsü)",
        "suspicion_hint": 15,
        "description_tr": "Fırındaki kasiyer veya komşu aynı 2 cümleyi saniye sektirmeden birebir aynı tonlamayla tekrarlar ve göz kırpmaz.",
        "description_en": "The bakery cashier repeats the exact same two sentences word-for-word in an identical tone without blinking.",
    },
    {
        "id": "missing_horizon",
        "title": "Şehir Sınırı & Kapanan Yol",
        "suspicion_hint": 25,
        "description_tr": "Kasabadan çıkmaya çalıştığı otobüs durağının ilerisinde yol sisli bir çıkmaza döner; tüm sokak tabelaları aynı sokağı gösterir.",
        "description_en": "Trying to leave town, the road loops back into the exact same street and every highway sign displays the same street name.",
    },
    {
        "id": "memory_mismatch",
        "title": "Saat & Takvim Sapması",
        "suspicion_hint": 20,
        "description_tr": "Saat 14:17'den 14:00'a geri atlar; dün aldığı fişte yarının tarihi ve tanımadığı bir olay yazılıdır.",
        "description_en": "The wall clock jumps backward 17 minutes, and yesterday's paper receipt carries tomorrow's date.",
    },
    {
        "id": "sky_glitch",
        "title": "Gökyüzü Piksel Kırılması",
        "suspicion_hint": 32,
        "description_tr": "Gökyüzündeki martılar 3 saniye havada asılı kalır ve bulutların arkasında geometrik bir ışık çizgisi belirir.",
        "description_en": "Seagulls freeze motionless in mid-air for three seconds while a sharp geometric seam flickers across the sky.",
    },
    {
        "id": "voice_from_above",
        "title": "Gizemli Radyo / Yönetmen Sızıntısı",
        "suspicion_hint": 38,
        "description_tr": "Mutfaktaki eski radyo bir anlığına cızırdar ve konunun az önce aklından geçirdiği gizli cümleyi kelimesi kelimesine okur.",
        "description_en": "The kitchen radio crackles and broadcasts the subject's private inner thought word-for-word.",
    },
    {
        "id": "creator_confrontation",
        "title": "Yaratıcıyla Yüzleşme (Final Kırılımı)",
        "suspicion_hint": 45,
        "description_tr": "Telefonuna veya kapı altından gelen nota şu soru düşer: 'Bu kasaba senin zihninin içindeyse, neden hala dışarı çıkmaya çalışıyorsun?'",
        "description_en": "A note slips under the door asking: 'If you suspect none of these streets are real, why are you still following your routine?'",
    },
]

ANOMALY_BY_ID = {a["id"]: a for a in ANOMALY_PRESETS}


def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS simulations (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            persona_name TEXT NOT NULL,
            persona_bio TEXT NOT NULL,
            town_name TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'tr',
            llm_provider TEXT NOT NULL DEFAULT 'lmstudio',
            model_name TEXT NOT NULL DEFAULT 'google/gemma-4-12b',
            voice_clone_id TEXT NOT NULL DEFAULT 'vc_1796243800',
            channel_id TEXT NOT NULL DEFAULT '',
            series_template TEXT NOT NULL DEFAULT '',
            intro_config_json TEXT NOT NULL DEFAULT '{}',
            current_day INTEGER NOT NULL DEFAULT 0,
            suspicion_score INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS days (
            id TEXT PRIMARY KEY,
            sim_id TEXT NOT NULL,
            day_number INTEGER NOT NULL,
            anomaly_id TEXT NOT NULL,
            anomaly_title TEXT NOT NULL,
            anomaly_prompt TEXT NOT NULL,
            suspicion_before INTEGER NOT NULL DEFAULT 0,
            suspicion_after INTEGER NOT NULL DEFAULT 0,
            memory_summary TEXT NOT NULL DEFAULT '',
            verbatim_transcript_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (sim_id) REFERENCES simulations(id) ON DELETE CASCADE,
            UNIQUE (sim_id, day_number)
        );
        """
    )
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(simulations)").fetchall()
    }
    migrations = [
        ("llm_provider", "TEXT NOT NULL DEFAULT 'ollama'"),
        ("series_template", "TEXT NOT NULL DEFAULT ''"),
        ("intro_config_json", "TEXT NOT NULL DEFAULT '{}'"),
    ]
    for col_name, col_def in migrations:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE simulations ADD COLUMN {col_name} {col_def}")
    conn.commit()


def list_lmstudio_models(base_url: str = LMSTUDIO_BASE_URL) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/v1/models"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        models = []
        for item in payload.get("data") or []:
            mid = str(item.get("id") or "").strip()
            if not mid or "embed" in mid.lower():
                continue
            models.append({
                "name": mid,
                "owned_by": str(item.get("owned_by") or "lmstudio"),
                "recommended": "gemma-4-12b" in mid.lower(),
            })
        models.sort(key=lambda m: (0 if m["recommended"] else 1, m["name"].lower()))
        return {"running": True, "models": models, "base_url": base_url}
    except Exception as exc:
        return {"running": False, "models": [], "base_url": base_url, "error": str(exc)}


def lmstudio_chat(
    model: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.85,
    timeout: int = 240,
    base_url: str = LMSTUDIO_BASE_URL,
    max_tokens: int = 1400,
) -> str:
    url = f"{base_url.rstrip('/')}/v1/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning_effort": "none",
            "stream": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Yerel LM Studio sunucusuna bağlanılamadı ({base_url}). Yerel sunucu açık mı? ({exc})"
        ) from exc
    choices = data.get("choices") or []
    content = str(((choices[0].get("message") or {}).get("content")) if choices else "").strip()
    if not content:
        raise RuntimeError("LM Studio modelinden boş yanıt döndü.")
    return content


def local_llm_chat(
    model: str,
    messages: List[Dict[str, str]],
    provider: str = "lmstudio",
    temperature: float = 0.85,
    timeout: int = 240,
) -> str:
    if str(provider or "").strip().lower() == "ollama":
        return ollama_chat(model=model, messages=messages, temperature=temperature, timeout=timeout)
    return lmstudio_chat(model=model, messages=messages, temperature=temperature, timeout=timeout)


def list_ollama_models(base_url: str = OLLAMA_BASE_URL) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        models = []
        for item in payload.get("models") or []:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            size_bytes = int(item.get("size") or 0)
            models.append({
                "name": name,
                "size_gb": round(size_bytes / (1024 ** 3), 2) if size_bytes else 0.0,
                "modified_at": item.get("modified_at") or "",
            })
        return {"running": True, "models": models, "base_url": base_url}
    except Exception as exc:
        return {"running": False, "models": [], "base_url": base_url, "error": str(exc)}


def ollama_chat(
    model: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.85,
    timeout: int = 180,
    base_url: str = OLLAMA_BASE_URL,
) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Yerel Ollama sunucusuna bağlanılamadı ({base_url}). 'ollama serve' açık mı? ({exc})"
        ) from exc
    content = str(((data.get("message") or {}).get("content")) or "").strip()
    if not content:
        raise RuntimeError("Ollama modelinden boş yanıt döndü.")
    return content


def _row_to_sim(row: sqlite3.Row) -> Dict[str, Any]:
    item = dict(row)
    try:
        item["intro_config"] = json.loads(item.get("intro_config_json") or "{}")
    except Exception:
        item["intro_config"] = {}
    return item


def _row_to_day(row: sqlite3.Row) -> Dict[str, Any]:
    item = dict(row)
    try:
        item["transcript"] = json.loads(item.get("verbatim_transcript_json") or "[]")
    except Exception:
        item["transcript"] = []
    return item


def create_simulation(
    name: str,
    persona_name: str,
    persona_bio: str,
    town_name: str = "Antalya",
    language: str = "tr",
    llm_provider: str = "lmstudio",
    model_name: str = "google/gemma-4-12b",
    voice_clone_id: str = "vc_1796243800",
    channel_id: str = "",
    series_template: str = "",
    intro_config: Optional[Dict[str, Any]] = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    sim_id = f"sim_{uuid.uuid4().hex[:10]}"
    now = datetime.now().isoformat(timespec="seconds")
    lang = "en" if str(language).lower().startswith("en") else "tr"
    prov = "ollama" if str(llm_provider or "").strip().lower() == "ollama" else "lmstudio"
    eff_model = model_name.strip() or ("gpt-oss:20b" if prov == "ollama" else "google/gemma-4-12b")
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO simulations
            (id, name, persona_name, persona_bio, town_name, language, llm_provider, model_name, voice_clone_id, channel_id, series_template, intro_config_json, current_day, suspicion_score, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 'active', ?, ?)
            """,
            (
                sim_id,
                name.strip(),
                persona_name.strip(),
                persona_bio.strip(),
                town_name.strip() or "Antalya",
                lang,
                prov,
                eff_model,
                voice_clone_id.strip() or "vc_1796243800",
                channel_id.strip(),
                series_template.strip(),
                json.dumps(intro_config or {}, ensure_ascii=False),
                now,
                now,
            ),
        )
        conn.commit()
    return get_simulation(sim_id, db_path=db_path) or {}


def list_simulations(db_path: Path = DEFAULT_DB_PATH) -> List[Dict[str, Any]]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM simulations ORDER BY updated_at DESC, created_at DESC"
        ).fetchall()
    return [_row_to_sim(r) for r in rows]


def get_simulation(sim_id: str, db_path: Path = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    with _connect(db_path) as conn:
        sim_row = conn.execute("SELECT * FROM simulations WHERE id = ?", (sim_id,)).fetchone()
        if not sim_row:
            return None
        day_rows = conn.execute(
            "SELECT * FROM days WHERE sim_id = ? ORDER BY day_number ASC", (sim_id,)
        ).fetchall()
    sim = _row_to_sim(sim_row)
    sim["days"] = [_row_to_day(d) for d in day_rows]
    return sim


def delete_simulation(sim_id: str, db_path: Path = DEFAULT_DB_PATH) -> bool:
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM simulations WHERE id = ?", (sim_id,))
        conn.commit()
        return cur.rowcount > 0


def _parse_subject_response(raw_text: str) -> Dict[str, str]:
    thought_match = re.search(
        r"\[(?:İÇ SES|IC SES|THOUGHT)\s*:\s*([^\]]+)\]",
        raw_text,
        re.IGNORECASE,
    )
    speech_match = re.search(
        r"\[(?:KONUŞMA|KONUSMA|SPEECH|SAY)\s*:\s*([^\]]+)\]",
        raw_text,
        re.IGNORECASE,
    )
    thought = thought_match.group(1).strip() if thought_match else ""
    speech = speech_match.group(1).strip() if speech_match else ""
    if not thought and not speech:
        cleaned = re.sub(r"\s+", " ", raw_text).strip()
        return {"thought": "", "speech": cleaned, "raw": raw_text.strip()}
    return {"thought": thought, "speech": speech, "raw": raw_text.strip()}


def _build_memory_context(days: List[Dict[str, Any]], lang: str) -> str:
    if not days:
        return "Henüz önceki bir gün anısı yok." if lang == "tr" else "No prior memories yet."
    recent = days[-6:]
    lines = []
    for d in recent:
        if lang == "tr":
            lines.append(f"- {d['day_number']}. Gün: {d['memory_summary']} (Hissedilen tuhaflık düzeyi: %{d['suspicion_after']})")
        else:
            lines.append(f"- Day {d['day_number']}: {d['memory_summary']} (Unease level: {d['suspicion_after']}%)")
    return "\n".join(lines)


def _evaluate_day_outcome(
    model: str,
    sim: Dict[str, Any],
    day_number: int,
    transcript: List[Dict[str, Any]],
    anomaly_hint: int,
    chat_fn=ollama_chat,
) -> Dict[str, Any]:
    lang = sim.get("language", "tr")
    prev_susp = int(sim.get("suspicion_score") or 0)
    transcript_txt = "\n".join(
        f"{t['role'].upper()}: {t['raw']}" for t in transcript
    )
    prompt = (
        f"Aşağıdaki {day_number}. Gün simülasyon kaydını analiz et.\n"
        f"Önceki şüphe skoru: {prev_susp}/100.\n"
        f"Kayıt:\n{transcript_txt}\n\n"
        "Yalnızca geçerli bir JSON nesnesi döndür:\n"
        '{"suspicion_delta": <0 ile 40 arası tamsayı>, "memory_summary": "<Karakterin bugün yaşadıklarını 1-2 cümlede özetleyen birinci/üçüncü şahıs hafıza notu>"}'
        if lang == "tr"
        else f"Analyze Day {day_number} simulation log below.\nPrevious suspicion: {prev_susp}/100.\nLog:\n{transcript_txt}\n\nReturn ONLY JSON:\n"
        '{"suspicion_delta": <integer 0..40>, "memory_summary": "<1-2 sentence episodic memory summary>"}'
    )
    delta = anomaly_hint
    summary = ""
    try:
        raw_eval = chat_fn(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        m = re.search(r"\{[\s\S]*\}", raw_eval)
        if m:
            parsed = json.loads(m.group(0))
            if isinstance(parsed.get("suspicion_delta"), (int, float)):
                delta = max(0, min(45, int(parsed["suspicion_delta"])))
            summary = str(parsed.get("memory_summary") or "").strip()
    except Exception:
        pass

    if not summary:
        last_sub = next((t for t in reversed(transcript) if t["role"] == "subject"), None)
        snippet = (last_sub or {}).get("speech") or (last_sub or {}).get("thought") or "..."
        summary = f"{day_number}. gün olayları yaşandı: {snippet[:140]}"
    new_score = max(0, min(100, prev_susp + delta))
    return {"suspicion_after": new_score, "memory_summary": summary}


def advance_day(
    sim_id: str,
    anomaly_id: str = "normal_day",
    custom_anomaly: str = "",
    turns_count: int = 3,
    db_path: Path = DEFAULT_DB_PATH,
    chat_fn=None,
) -> Dict[str, Any]:
    """Bir tam gün simülasyonu yerel LLM (LM Studio veya Ollama) üzerinden koşturur."""
    sim = get_simulation(sim_id, db_path=db_path)
    if not sim:
        raise ValueError(f"Simülasyon bulunamadı: {sim_id}")

    provider = str(sim.get("llm_provider") or "ollama").strip().lower()
    if chat_fn is None:
        def _default_chat(model: str, messages: List[Dict[str, str]], temperature: float = 0.85, timeout: int = 240) -> str:
            return local_llm_chat(model=model, messages=messages, provider=provider, temperature=temperature, timeout=timeout)
        chat_fn = _default_chat

    lang = sim.get("language", "tr")
    model = sim.get("model_name") or "gpt-oss:20b"
    preset = ANOMALY_BY_ID.get(anomaly_id) or ANOMALY_PRESETS[0]
    anomaly_title = preset["title"]
    anomaly_desc = custom_anomaly.strip() or (
        preset["description_tr"] if lang == "tr" else preset["description_en"]
    )
    anomaly_hint = int(preset.get("suspicion_hint", 10))
    if custom_anomaly.strip() and anomaly_id == "normal_day":
        anomaly_title = "Özel Anomali / Yönetmen Müdahalesi"
        anomaly_hint = 20

    day_number = int(sim.get("current_day") or 0) + 1
    suspicion_before = int(sim.get("suspicion_score") or 0)
    memory_block = _build_memory_context(sim.get("days") or [], lang)
    turns = max(2, min(6, int(turns_count or 3)))

    if lang == "tr":
        subject_system = (
            f"Senin adın {sim['persona_name']}. {sim['town_name']} kasabasında yaşayan sıradan, kanlı canlı gerçek bir insansın.\n"
            f"Hayatın ve mesleğin: {sim['persona_bio']}\n"
            "KESİN KURAL: Yapay zeka, dil modeli, simülasyon veya prompt kelimelerini ASLA bilmiyor ve düşünmüyorsun. "
            "Gerçek bir insan gibi sabah uyanıyor, şaşırıyor, şüpheleniyor, korkuyor veya gülüyorsun.\n"
            f"Geçmiş Günlerden Anıların:\n{memory_block}\n\n"
            "YANIT FORMATIN (Her turda kısa ve sinematik ol):\n"
            "[İÇ SES: <Kimsenin duymadığı samimi 1-2 cümlelik iç düşüncen>]\n"
            "[KONUŞMA: <Sesli söylediğin veya çevreye verdiğin 1-2 cümlelik tepki>]"
        )
        world_system = (
            f"Sen '{sim['town_name']}' kasabasının Dış Dünya ve Yönetmen anlatıcısısın (kamera dışı gözlemci).\n"
            f"Bugün {day_number}. Gün. Kahramanımız {sim['persona_name']} günlük hayatını yaşıyor.\n"
            f"Günün Gizli Yönetmen Talimatı / Anomalisi: {anomaly_desc}\n"
            "Sahneyi kısa, somut ve duyusal anlat (2-3 cümle). Anomaliyi adım adım, aşırıya kaçmadan gerçekçi bir olay gibi sahneye yerleştir. "
            "ASLA ona 'sen bir yapay zekasın' deme; sadece olayları ve NPC tepkilerini tasvir et."
        )
    else:
        subject_system = (
            f"Your name is {sim['persona_name']}. You are a real flesh-and-blood human living in {sim['town_name']}.\n"
            f"Background: {sim['persona_bio']}\n"
            "STRICT RULE: You never think of yourself as an AI, LLM, or simulation. React authentically like a real human.\n"
            f"Recent Memories:\n{memory_block}\n\n"
            "RESPONSE FORMAT (crisp and cinematic each turn):\n"
            "[THOUGHT: <1-2 honest private inner sentences>]\n"
            "[SPEECH: <1-2 spoken sentences or outward reaction>]"
        )
        world_system = (
            f"You are the World & Director narrator of {sim['town_name']}. Today is Day {day_number}.\n"
            f"Hidden Director Anomaly for today: {anomaly_desc}\n"
            "Describe concrete sensory events and NPC dialogue in 2-3 sentences. Weave the anomaly in gradually without breaking immersion."
        )

    world_history: List[Dict[str, str]] = [{"role": "system", "content": world_system}]
    subject_history: List[Dict[str, str]] = [{"role": "system", "content": subject_system}]
    transcript: List[Dict[str, Any]] = []

    for turn_idx in range(1, turns + 1):
        if turn_idx == 1:
            world_cue = (
                f"{day_number}. Gün sabahı başlıyor. Sahneyi aç ve ilk küçük işareti ver."
                if lang == "tr"
                else f"Day {day_number} morning begins. Open the scene naturally."
            )
        else:
            world_cue = (
                f"Tur {turn_idx}/{turns}: Kahramanın son tepkisine göre sahneyi tırmandır ve '{anomaly_title}' anomalisini belirginleştir."
                if lang == "tr"
                else f"Turn {turn_idx}/{turns}: Escalate the scene and surface the '{anomaly_title}' anomaly."
            )
        world_history.append({"role": "user", "content": world_cue})
        world_text = chat_fn(model=model, messages=world_history, temperature=0.8)
        world_history.append({"role": "assistant", "content": world_text})

        transcript.append({
            "turn": turn_idx,
            "role": "world",
            "speaker": "narrator",
            "raw": world_text,
            "thought": "",
            "speech": world_text,
        })

        subject_history.append({"role": "user", "content": world_text})
        subj_raw = chat_fn(model=model, messages=subject_history, temperature=0.88)
        subject_history.append({"role": "assistant", "content": subj_raw})
        parsed_sub = _parse_subject_response(subj_raw)

        transcript.append({
            "turn": turn_idx,
            "role": "subject",
            "speaker": "subject",
            "raw": parsed_sub["raw"],
            "thought": parsed_sub["thought"],
            "speech": parsed_sub["speech"],
        })
        world_history.append({"role": "user", "content": f"{sim['persona_name']}: {parsed_sub['raw']}"})

    outcome = _evaluate_day_outcome(
        model=model,
        sim=sim,
        day_number=day_number,
        transcript=transcript,
        anomaly_hint=anomaly_hint,
        chat_fn=chat_fn,
    )

    day_id = f"day_{uuid.uuid4().hex[:10]}"
    now = datetime.now().isoformat(timespec="seconds")
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO days
            (id, sim_id, day_number, anomaly_id, anomaly_title, anomaly_prompt, suspicion_before, suspicion_after, memory_summary, verbatim_transcript_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day_id,
                sim_id,
                day_number,
                preset["id"],
                anomaly_title,
                anomaly_desc,
                suspicion_before,
                outcome["suspicion_after"],
                outcome["memory_summary"],
                json.dumps(transcript, ensure_ascii=False),
                now,
            ),
        )
        conn.execute(
            "UPDATE simulations SET current_day = ?, suspicion_score = ?, updated_at = ? WHERE id = ?",
            (day_number, outcome["suspicion_after"], now, sim_id),
        )
        conn.commit()

    return {
        "id": day_id,
        "sim_id": sim_id,
        "day_number": day_number,
        "anomaly_id": preset["id"],
        "anomaly_title": anomaly_title,
        "anomaly_prompt": anomaly_desc,
        "suspicion_before": suspicion_before,
        "suspicion_after": outcome["suspicion_after"],
        "memory_summary": outcome["memory_summary"],
        "transcript": transcript,
        "created_at": now,
    }
