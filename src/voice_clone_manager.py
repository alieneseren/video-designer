"""
voice_clone_manager.py
======================
Yerel Gerçekçi Ses Klonlama Stüdyosu Yönetim Motoru.
Apple Silicon (MPS) hızlandırması ile kullanıcıdan alınan ses örneğini analiz eder,
tını ve speaker embedding'lerini çıkarır, .pt ses profili üretir ve
saniyeler içinde kullanıma hazır hale getirir.
"""

import os
import sys
import time
import json
import shutil
import logging
import threading
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, List, Union

import torch
import soundfile as sf

logger = logging.getLogger("VoiceCloneManager")

BASE_DIR = Path(__file__).resolve().parent.parent
CLONES_DIR = BASE_DIR / "data" / "voice_clones"
TEMP_DIR = CLONES_DIR / "temp"
REGISTRY_FILE = CLONES_DIR / "registry.json"

SAFE_DEFAULT_CLONE_ID = "vc_1792868444"
BANNED_CLONE_IDS = {
    "vc_1792868444",
    "vc_alienes_kayit3_hybrid",
    "vc_alienes_rvc",
}
BLOCKED_COPYRIGHT_CLONE_IDS = {
    "vc_hybrid_marcus_chris_enes",
    "vc_ttsmaker_enes_hybrid",
    "vc_ttsmaker_female_hybrid",
}


def blend_speaker_embeddings(
    tensors: List[torch.Tensor],
    weights: List[float],
) -> torch.Tensor:
    """Blend speaker embeddings cleanly via SLERP (2 inputs) or L2-normalized barycentric mixing (3+).

    Preserves the weighted average L2 magnitude so Chatterbox T3 and S3Gen conditionals
    maintain natural timbre energy without norm collapse.
    """
    if not tensors or len(tensors) != len(weights):
        raise ValueError("tensors and weights must be non-empty and equal length")

    clean_weights = [float(w) for w in weights]
    w_sum = sum(clean_weights)
    if w_sum <= 0.0:
        raise ValueError("weights sum must be positive")
    wn = [w / w_sum for w in clean_weights]

    float_tensors = [t.detach().to(dtype=torch.float32, device="cpu") for t in tensors]
    ref_shape = float_tensors[0].shape
    flat_vecs = [t.reshape(-1) for t in float_tensors]
    norms = [float(torch.linalg.vector_norm(v).clamp_min(1e-8).item()) for v in flat_vecs]
    unit_vecs = [v / n for v, n in zip(flat_vecs, norms)]
    target_norm = sum(w * n for w, n in zip(wn, norms))

    if len(unit_vecs) == 2:
        u0, u1 = unit_vecs
        dot = float(torch.clamp(torch.dot(u0, u1), -0.9995, 0.9995).item())
        omega = float(torch.acos(torch.tensor(dot)).item())
        if omega < 1e-4:
            blended_unit = wn[0] * u0 + wn[1] * u1
        else:
            sin_omega = float(torch.sin(torch.tensor(omega)).item())
            t = wn[1]
            c0 = float(torch.sin(torch.tensor((1.0 - t) * omega)).item()) / sin_omega
            c1 = float(torch.sin(torch.tensor(t * omega)).item()) / sin_omega
            blended_unit = c0 * u0 + c1 * u1
    else:
        blended_unit = torch.zeros_like(unit_vecs[0])
        for w, u in zip(wn, unit_vecs):
            blended_unit = blended_unit + (w * u)

    blended_norm = torch.linalg.vector_norm(blended_unit).clamp_min(1e-8)
    blended_vec = (blended_unit / blended_norm) * target_norm
    return blended_vec.reshape(ref_shape).to(dtype=tensors[0].dtype)

def resolve_safe_clone_id(clone_id: Optional[str]) -> Optional[str]:
    """Blocks third-party / triple-hybrid voice IDs and redirects safely to clean local clones."""
    cid = (clone_id or "").strip()
    if not cid:
        return None
    if cid == "vc_ttsmaker_female_hybrid":
        logger.warning(f"[VoiceCloneManager] Telif güvenlik engeli: '{cid}' devre dışı -> 'vc_story_cast_female_young'")
        return "vc_story_cast_female_young"
    if cid in BLOCKED_COPYRIGHT_CLONE_IDS:
        logger.warning(f"[VoiceCloneManager] Telif güvenlik engeli: '{cid}' devre dışı -> '{SAFE_DEFAULT_CLONE_ID}'")
        return SAFE_DEFAULT_CLONE_ID
    return cid

# Chatterbox ve src modül yollarını garanti et
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

CHATTERBOX_ROOT = BASE_DIR / "chatterbox" / "src"
if str(CHATTERBOX_ROOT) not in sys.path:
    sys.path.insert(0, str(CHATTERBOX_ROOT))


class VoiceCloneManager:
    _instance = None
    _lock = threading.Lock()
    _jobs: Dict[str, Dict[str, Any]] = {}

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(VoiceCloneManager, cls).__new__(cls)
                    cls._instance._init_storage()
        return cls._instance

    def _init_storage(self):
        CLONES_DIR.mkdir(parents=True, exist_ok=True)
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        if not REGISTRY_FILE.exists():
            with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
                json.dump({"active_id": "", "clones": []}, f, indent=2, ensure_ascii=False)

    def _read_registry(self) -> Dict[str, Any]:
        data = {"active_id": "", "clones": []}
        try:
            if REGISTRY_FILE.exists():
                with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
        except Exception as e:
            logger.warning(f"Registry okunamadı: {e}")

        # Otomatik tarama: Klasörlerde meta.json varsa ve listede yoksa ekle (telif engelli klonlar hariç)
        raw_clones = [
            c for c in (data.get("clones") or [])
            if isinstance(c, dict) and c.get("id") and c.get("id") not in BLOCKED_COPYRIGHT_CLONE_IDS
        ]
        deduped_by_id: Dict[str, Dict[str, Any]] = {}
        for entry in raw_clones:
            cid = str(entry.get("id"))
            if cid in deduped_by_id:
                del deduped_by_id[cid]
            deduped_by_id[cid] = entry
        had_duplicates = len(deduped_by_id) != len(raw_clones)
        data["clones"] = list(deduped_by_id.values())

        if data.get("active_id") in BLOCKED_COPYRIGHT_CLONE_IDS or not data.get("active_id"):
            data["active_id"] = SAFE_DEFAULT_CLONE_ID

        known_ids = set(deduped_by_id.keys())
        found_any_new = False
        if CLONES_DIR.exists():
            for folder in CLONES_DIR.iterdir():
                if folder.is_dir() and folder.name != "temp" and folder.name not in BLOCKED_COPYRIGHT_CLONE_IDS:
                    meta_p = folder / "meta.json"
                    if meta_p.exists() and folder.name not in known_ids:
                        try:
                            with open(meta_p, "r", encoding="utf-8") as mf:
                                meta = json.load(mf)
                                meta_id = str(meta.get("id") or folder.name)
                                if meta_id not in BLOCKED_COPYRIGHT_CLONE_IDS and meta_id not in known_ids:
                                    data.setdefault("clones", []).append(meta)
                                    known_ids.add(folder.name)
                                    known_ids.add(meta_id)
                                    found_any_new = True
                        except Exception as me:
                            logger.warning(f"Meta okunamadı: {meta_p} -> {me}")

        # Relocate any stored absolute paths (e.g. synced from macOS to Linux VPS) onto local CLONES_DIR
        for c in data.get("clones", []):
            if not isinstance(c, dict) or not c.get("id"):
                continue
            cid_dir = CLONES_DIR / str(c["id"])
            if cid_dir.exists():
                for key, fname in (("voice_wav_path", "voice.wav"), ("voice_pt_path", "voice.pt"), ("preview_audio_path", "preview.wav")):
                    cur_v = c.get(key)
                    local_cand = cid_dir / fname
                    if local_cand.exists() and (not cur_v or not os.path.exists(str(cur_v))):
                        c[key] = str(local_cand)

        if found_any_new or had_duplicates:
            self._write_registry(data)

        return data

    def _write_registry(self, data: Dict[str, Any]):
        with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def get_device(self) -> str:
        if torch.backends.mps.is_available():
            return "mps"
        elif torch.cuda.is_available():
            return "cuda"
        return "cpu"

    def list_clones(self) -> List[Dict[str, Any]]:
        reg = self._read_registry()
        active_id = reg.get("active_id", "")
        clones = reg.get("clones", [])
        for c in clones:
            c["is_active"] = (c.get("id") == active_id)
        # En yeni en başta
        return sorted(clones, key=lambda x: x.get("created_at", ""), reverse=True)

    def get_active_clone(self) -> Optional[Dict[str, Any]]:
        reg = self._read_registry()
        active_id = reg.get("active_id", "")
        if not active_id:
            return None
        for c in reg.get("clones", []):
            if c.get("id") == active_id:
                c["is_active"] = True
                return c
        return None

    def get_clone(self, clone_id: str) -> Optional[Dict[str, Any]]:
        safe_id = resolve_safe_clone_id(clone_id) or clone_id
        reg = self._read_registry()
        for c in reg.get("clones", []):
            if c.get("id") == safe_id:
                c["is_active"] = (c.get("id") == reg.get("active_id", ""))
                return c
        return None

    def activate_clone(self, clone_id: str) -> bool:
        reg = self._read_registry()
        found = None
        for c in reg.get("clones", []):
            if c.get("id") == clone_id:
                found = c
                break
        if not found:
            return False

        reg["active_id"] = clone_id
        self._write_registry(reg)

        # settings_manager'a kaydet (mevcut voxcpm2 seçimini koru; boş/edge-tts ise uygun motoru seç)
        voice_path = found.get("voice_pt_path") or found.get("voice_wav_path")
        target_engine = self._resolve_clone_tts_engine()
        update_dict = {
            "tts_engine": target_engine,
            "chatterbox_voice": str(voice_path),
            "active_voice_clone_id": clone_id,
            "rvc_pth_path": str(found.get("rvc_pth_path") or ""),
            "rvc_index_path": str(found.get("rvc_index_path") or "")
        }
        try:
            import server
            server.settings_mgr.update(update_dict)
        except Exception:
            try:
                from settings_manager import SettingsManager
            except ImportError:
                from src.settings_manager import SettingsManager
            mgr = SettingsManager()
            mgr.update(update_dict)

        logger.info(f"Ses profili aktif edildi: {found.get('name')} ({voice_path})")
        return True

    def delete_clone(self, clone_id: str) -> bool:
        reg = self._read_registry()
        reg["clones"] = [c for c in reg.get("clones", []) if c.get("id") != clone_id]
        if reg.get("active_id") == clone_id:
            reg["active_id"] = ""
            try:
                from settings_manager import SettingsManager
            except ImportError:
                from src.settings_manager import SettingsManager
            mgr = SettingsManager()
            mgr.update({"chatterbox_voice": "", "active_voice_clone_id": "", "rvc_pth_path": "", "rvc_index_path": ""})

        self._write_registry(reg)

        clone_folder = CLONES_DIR / clone_id
        if clone_folder.exists():
            shutil.rmtree(clone_folder, ignore_errors=True)
        return True

    def start_cloning_job(self, name: str, temp_audio_path: str, description: str = "") -> str:
        job_id = f"vc_job_{int(time.time() * 1000)}"
        with self._lock:
            self._jobs[job_id] = {
                "job_id": job_id,
                "name": name.strip() or "Özel Ses Profili",
                "description": description.strip(),
                "temp_audio_path": temp_audio_path,
                "status": "queued",
                "progress": 5,
                "current_stage": "İşlem sıraya alındı...",
                "start_time": time.perf_counter(),
                "elapsed_seconds": 0.0,
                "total_duration": None,
                "error": None,
                "result": None
            }

        worker_thread = threading.Thread(
            target=self._run_cloning_worker,
            args=(job_id,),
            daemon=True
        )
        worker_thread.start()
        return job_id

    def get_job_status(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return {"status": "not_found", "error": "İş bulunamadı"}

            res = dict(job)
            if res["status"] in ("queued", "processing"):
                res["elapsed_seconds"] = round(time.perf_counter() - res["start_time"], 2)
            return res

    def _update_job(self, job_id: str, **kwargs):
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)
                if self._jobs[job_id]["status"] in ("queued", "processing"):
                    self._jobs[job_id]["elapsed_seconds"] = round(
                        time.perf_counter() - self._jobs[job_id]["start_time"], 2
                    )

    def _run_cloning_worker(self, job_id: str):
        job = self.get_job_status(job_id)
        name = job["name"]
        desc = job.get("description", "")
        src_path = Path(job["temp_audio_path"])
        clone_id = f"vc_{int(time.time())}"
        out_dir = CLONES_DIR / clone_id
        out_dir.mkdir(parents=True, exist_ok=True)

        t_start = time.perf_counter()

        try:
            # ── 1. Doğrulama ──
            self._update_job(job_id, status="processing", progress=15, current_stage="Ses dosyası doğrulanıyor...")
            if not src_path.exists():
                raise FileNotFoundError(f"Yüklenen ses dosyası bulunamadı: {src_path}")

            # ── 2. FFmpeg Temizleme & Mastering ──
            self._update_job(job_id, progress=35, current_stage="FFmpeg ile 24kHz mastering, gürültü temizleme ve normalizasyon...")
            clean_wav = out_dir / "voice.wav"
            cmd = [
                "ffmpeg", "-y", "-i", str(src_path),
                "-vn", "-ac", "1", "-ar", "24000",
                "-filter:a", "loudnorm=I=-16:TP=-1.5:LRA=11,silenceremove=start_periods=1:start_threshold=-50dB:start_duration=0.2",
                str(clean_wav)
            ]
            subprocess.run(cmd, capture_output=True, check=True)

            # Ses süresini oku
            try:
                audio_info = sf.info(str(clean_wav))
                sample_duration = round(audio_info.duration, 2)
            except Exception:
                sample_duration = 0.0

            # ── 3. Sinir Ağı ile Conditionals Çıkarma ──
            device = self.get_device()
            self._update_job(job_id, progress=60, current_stage=f"Apple Silicon ({device.upper()}) ile tını ve speaker embedding'ler çıkarılıyor...")
            
            from chatterbox.tts import ChatterboxTTS, Conditionals
            from chatterbox_voice import ChatterboxVoiceEngine
            
            engine = ChatterboxVoiceEngine()
            model = engine.get_model()
            
            # Sesi hazırla
            model.prepare_conditionals(str(clean_wav), exaggeration=0.5)

            # ── 4. Ses Profilini (.pt) Kaydet ──
            self._update_job(job_id, progress=80, current_stage="Ses profili (.pt) sinir ağı parametrelerine kaydediliyor...")
            clone_pt_path = out_dir / "voice.pt"
            model.conds.save(clone_pt_path)

            # ── 5. Test Önizleme Sentezi ──
            self._update_job(job_id, progress=92, current_stage="Örnek ses önizlemesi sentezleniyor...")
            preview_wav = out_dir / "preview.wav"
            test_phrase = "Merhaba! Yerel ses klonlama işlemi başarıyla tamamlandı. Artık tüm YouTube ve video projelerinizde benim sesimi kullanabilirsiniz."
            
            try:
                from chatterbox_generator import ChatterboxAudioGenerator
                gen = ChatterboxAudioGenerator()
                gen.generate(
                    text=test_phrase,
                    lang="tr",
                    output_path=str(preview_wav),
                    audio_prompt_path=str(clone_pt_path)
                )
            except Exception as synth_err:
                logger.warning(f"Önizleme sentezi uyarısı: {synth_err}")
                # Hata olsa bile ham wav'dan basit bir kopya veya sessizlik oluştur
                if not preview_wav.exists() and clean_wav.exists():
                    shutil.copyfile(clean_wav, preview_wav)

            total_elapsed = round(time.perf_counter() - t_start, 2)

            meta = {
                "id": clone_id,
                "name": name,
                "description": desc,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "audio_duration_sec": sample_duration,
                "processing_time_sec": total_elapsed,
                "voice_pt_path": str(clone_pt_path.resolve()),
                "voice_wav_path": str(clean_wav.resolve()),
                "preview_audio_path": str(preview_wav.resolve()),
                "device": device
            }

            meta_file = out_dir / "meta.json"
            with open(meta_file, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)

            reg = self._read_registry()
            reg["clones"] = [c for c in reg.get("clones", []) if c.get("id") != clone_id]
            reg["clones"].append(meta)
            self._write_registry(reg)
            # Eğer kayıtlı aktif ses yoksa doğrudan aktif et
            if not reg.get("active_id"):
                self.activate_clone(clone_id)

            self._update_job(
                job_id,
                status="completed",
                progress=100,
                current_stage=f"Tebrikler! Klonlama {total_elapsed} saniyede tamamlandı.",
                total_duration=total_elapsed,
                result=meta
            )
            logger.info(f"✅ Klonlama tamamlandı: {name} ({total_elapsed} sn)")

        except Exception as e:
            total_elapsed = round(time.perf_counter() - t_start, 2)
            logger.error(f"Klonlama hatası: {e}", exc_info=True)
            self._update_job(
                job_id,
                status="failed",
                progress=100,
                current_stage=f"Klonlama başarısız oldu: {str(e)}",
                total_duration=total_elapsed,
                error=str(e)
            )

    def import_local_audio_clone(
        self,
        clone_id: str,
        name: str,
        src_audio_path: str,
        description: str = "",
        gender: str = "",
        role_hint: str = "",
        force: bool = False,
    ) -> Dict[str, Any]:
        """
        Yerel bir MP3/WAV dosyasından senkron & idempotent olarak Chatterbox ses klonu (.pt + .wav + meta.json)
        üretip registry.json'a kaydeder. Aktif global active_id değerini değiştirmez.
        """
        src_path = Path(src_audio_path).expanduser().resolve()
        if not src_path.exists():
            raise FileNotFoundError(f"Kaynak ses dosyası bulunamadı: {src_path}")

        safe_id = "".join(c if (c.isalnum() or c in ("_", "-")) else "_" for c in clone_id.strip())
        if not safe_id:
            raise ValueError("Geçersiz clone_id")

        out_dir = CLONES_DIR / safe_id
        out_dir.mkdir(parents=True, exist_ok=True)
        clean_wav = out_dir / "voice.wav"
        clone_pt_path = out_dir / "voice.pt"
        preview_wav = out_dir / "preview.wav"
        meta_file = out_dir / "meta.json"

        existing = self.get_clone(safe_id)
        if not force and existing and clone_pt_path.exists() and clean_wav.exists():
            return existing

        t_start = time.perf_counter()
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-filter:a",
            "loudnorm=I=-16:TP=-1.5:LRA=11,silenceremove=start_periods=1:start_threshold=-50dB:start_duration=0.15",
            str(clean_wav),
        ]
        subprocess.run(cmd, capture_output=True, check=True, timeout=60)

        try:
            audio_info = sf.info(str(clean_wav))
            sample_duration = round(audio_info.duration, 2)
        except Exception:
            sample_duration = 0.0

        device = self.get_device()
        from chatterbox_voice import ChatterboxVoiceEngine

        engine = ChatterboxVoiceEngine()
        model = engine.get_model()
        model.prepare_conditionals(str(clean_wav), exaggeration=0.5)
        model.conds.save(clone_pt_path)

        shutil.copyfile(clean_wav, preview_wav)
        total_elapsed = round(time.perf_counter() - t_start, 2)

        meta = {
            "id": safe_id,
            "name": name.strip() or safe_id,
            "description": description.strip(),
            "gender": gender.strip() if gender else None,
            "role_hint": role_hint.strip() if role_hint else None,
            "source_file": str(src_path),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "audio_duration_sec": sample_duration,
            "processing_time_sec": total_elapsed,
            "voice_pt_path": str(clone_pt_path.resolve()),
            "voice_wav_path": str(clean_wav.resolve()),
            "preview_audio_path": str(preview_wav.resolve()),
            "device": device,
        }
        meta = {k: v for k, v in meta.items() if v is not None}
        with open(meta_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

        reg = self._read_registry()
        reg["clones"] = [c for c in reg.get("clones", []) if c.get("id") != safe_id]
        reg["clones"].append(meta)
        self._write_registry(reg)
        logger.info(f"✅ Yerel ses klonu eklendi: {name} ({safe_id}, {total_elapsed} sn)")
        return meta

    @staticmethod
    def run_rvc_inference(
        input_wav: str,
        output_wav: str,
        pth_path: str,
        index_path: str,
        pitch: int = 0,
        formant: float = 1.0
    ) -> bool:
        """Applio CLI üzerinden RVC ses dönüşümü (Voice Conversion) koşturur.
        pitch: Perde kaydırma (-24..24)
        formant: Ses yolu uzunluğu (1.0 = normal, 1.25 = çocuk, 0.92 = yaşlı)
        """
        applio_dir = Path(os.environ.get("APPLIO_DIR", str(Path.home() / "Applio")))
        applio_python = applio_dir / "env" / "bin" / "python"
        applio_core = applio_dir / "core.py"
        if not (applio_python.exists() and applio_core.exists()):
            logger.warning(f"Applio ortamı bulunamadı: {applio_python}")
            return False

        pth_abs = Path(pth_path).resolve()
        idx_abs = Path(index_path).resolve()
        in_abs = Path(input_wav).resolve()
        out_abs = Path(output_wav).resolve()

        if not (pth_abs.exists() and idx_abs.exists()):
            logger.warning(f"RVC model veya index dosyası eksik: {pth_abs}, {idx_abs}")
            return False

        out_abs.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            str(applio_python), str(applio_core), "infer",
            "--input-path", str(in_abs),
            "--output-path", str(out_abs),
            "--pth-path", str(pth_abs),
            "--index-path", str(idx_abs),
            "--pitch", str(pitch),
            "--f0-method", "rmvpe"
        ]
        if formant and abs(float(formant) - 1.0) > 0.01:
            f_val = str(round(float(formant), 2))
            cmd.extend([
                "--formant-shifting",
                "--formant-qfrency", f_val,
                "--formant-timbre", f_val
            ])

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=str(applio_core.parent))
            if res.returncode == 0 and out_abs.exists():
                return True
            logger.error(f"RVC infer çıkış kodu: {res.returncode}, stderr: {res.stderr}")
            return False
        except Exception as e:
            logger.error(f"RVC inference hatası: {e}")
            return False

    def _resolve_clone_tts_engine(self, explicit_engine: Optional[str] = None) -> str:
        """Resolve whether local voice clones should use VoxCPM2 (if available) or Chatterbox."""
        try:
            from voxcpm2_generator import VoxCPM2AudioGenerator
        except ImportError:
            from src.voxcpm2_generator import VoxCPM2AudioGenerator

        cur_setting = ""
        try:
            from settings_manager import SettingsManager
            cur_setting = str(SettingsManager().get("tts_engine", "") or "").strip().lower()
        except Exception:
            try:
                from src.settings_manager import SettingsManager
                cur_setting = str(SettingsManager().get("tts_engine", "") or "").strip().lower()
            except Exception:
                cur_setting = ""

        req = str(explicit_engine or cur_setting or "").strip().lower()
        vox_ok = VoxCPM2AudioGenerator.is_available()
        if req == "voxcpm2":
            return "voxcpm2" if vox_ok else "chatterbox"
        if req == "chatterbox":
            return "chatterbox"
        if not req or req == "edge-tts":
            return "voxcpm2" if vox_ok else "chatterbox"
        return "chatterbox"

    def synthesize_speech(
        self,
        text: str,
        output_path: str,
        lang: str = "auto",
        pitch: int = 0,
        formant: float = 1.0,
        clone_id: Optional[str] = None,
        style: str = "default",
        role: Optional[str] = None,
        emotion: Optional[str] = None,
        instruct: Optional[str] = None,
        tts_engine: Optional[str] = None,
    ) -> bool:
        """Belirtilen metni aktif veya seçili klon ses ile (VoxCPM2 / Chatterbox + RVC + Watermark) sentezler.
        Çıktıyı doğrudan output_path dosyasına kaydeder.
        """
        reg = self._read_registry()
        safe_clone = resolve_safe_clone_id(clone_id)
        target_id = safe_clone or reg.get("active_id") or SAFE_DEFAULT_CLONE_ID
        clone = next((c for c in reg.get("clones", []) if c.get("id") == target_id), None)
        if not clone and reg.get("clones"):
            clone = reg["clones"][0]
        if not clone:
            logger.error("[VoiceCloneManager] Hiç kayıtlı klon ses bulunamadı.")
            return False

        # 23 Dilde Akıllı Dil Algılama
        SUPPORTED_CHATTERBOX_LANGS = {
            "tr", "en", "de", "fr", "es", "it", "ru", "ar", "ja", "ko",
            "zh", "pt", "nl", "pl", "sv", "da", "no", "fi", "el", "he", "hi"
        }

        try:
            from voxcpm2_generator import VoxCPM2AudioGenerator, strip_emotion_tags
        except ImportError:
            from src.voxcpm2_generator import VoxCPM2AudioGenerator, strip_emotion_tags

        detect_src = strip_emotion_tags(text) or text
        if not lang or lang == "auto":
            try:
                from langdetect import detect
                detected_lang = detect(detect_src[:600])
                if detected_lang in SUPPORTED_CHATTERBOX_LANGS:
                    lang = detected_lang
                    logger.info(f"[SYNTH] 🌐 Dil otomatik algılandı: {lang}")
                else:
                    lang = "tr"
            except Exception as det_err:
                logger.warning(f"Dil algılama uyarısı: {det_err}, varsayılan 'tr' kullanılıyor.")
                lang = "tr"

        engine = self._resolve_clone_tts_engine(tts_engine)
        out_p = Path(output_path).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        base_out = out_p.parent / f"base_{out_p.stem}_{int(time.time()*1000)%100000}.wav"

        used_voxcpm2 = False
        if engine == "voxcpm2":
            wav_candidates = [
                clone.get("voice_wav_path"),
                str(CLONES_DIR / target_id / "voice.wav"),
            ]
            wav_prompt = next((p for p in wav_candidates if p and os.path.exists(str(p))), None)
            try:
                vox_gen = VoxCPM2AudioGenerator()
                ok_vox, _ = vox_gen.generate(
                    text=text,
                    lang=lang,
                    output_path=str(base_out),
                    audio_prompt_path=wav_prompt,
                    style=style,
                    role=role,
                    emotion=emotion,
                    instruct=instruct,
                )
                if ok_vox and base_out.exists() and base_out.stat().st_size > 500:
                    used_voxcpm2 = True
                else:
                    logger.warning("[VoiceCloneManager] VoxCPM2 ses üretemedi, Chatterbox'a dönülüyor.")
            except Exception as vox_err:
                logger.warning(f"[VoiceCloneManager] VoxCPM2 hatası ({vox_err}), Chatterbox'a dönülüyor.")

        if not used_voxcpm2:
            cb_text = strip_emotion_tags(text)
            if lang.lower().strip() == "tr":
                try:
                    from text_normalizer import normalize_turkish_tts_text
                    cb_text = normalize_turkish_tts_text(cb_text)
                except Exception:
                    pass

            prompt_candidates = [
                clone.get("voice_pt_path"),
                clone.get("voice_wav_path"),
                str(CLONES_DIR / target_id / "voice.pt"),
                str(CLONES_DIR / target_id / "voice.wav"),
            ]
            # On pure CPU (e.g. Linux ARM64 VPS), prefer portable WAV prompt if .pt was saved on MPS
            if self.get_device() == "cpu":
                prompt_candidates = [
                    clone.get("voice_wav_path"),
                    str(CLONES_DIR / target_id / "voice.wav"),
                    clone.get("voice_pt_path"),
                    str(CLONES_DIR / target_id / "voice.pt"),
                ]
            prompt_path = next((p for p in prompt_candidates if p and os.path.exists(str(p))), None)

            from chatterbox_generator import ChatterboxAudioGenerator
            gen = ChatterboxAudioGenerator()
            ok, _ = gen.generate(
                text=cb_text,
                lang=lang,
                output_path=str(base_out),
                audio_prompt_path=str(prompt_path) if prompt_path and os.path.exists(str(prompt_path)) else None,
                style=style,
                role=role,
            )
            if not ok or not base_out.exists():
                logger.error("[VoiceCloneManager] Taban Chatterbox sesi üretilemedi.")
                return False

        # VoxCPM2 zaten voice.wav'ı doğrudan klonlayıp fısıltı/duygu ürettiği için RVC atlanır
        pth = clone.get("rvc_pth_path")
        idx = clone.get("rvc_index_path")
        if (not used_voxcpm2) and pth and idx and os.path.exists(pth) and os.path.exists(idx):
            rvc_ok = self.run_rvc_inference(str(base_out), str(out_p), pth, idx, pitch=pitch, formant=formant)
            if rvc_ok and out_p.exists():
                try:
                    if base_out.exists():
                        os.remove(base_out)
                except Exception:
                    pass
            else:
                logger.warning("[VoiceCloneManager] RVC dönüşümü başarısız, taban ses taşınıyor.")
                shutil.move(str(base_out), str(out_p))
        else:
            if pitch and int(pitch) != 0:
                p_val = int(pitch)
                scale = 2.0 ** (p_val / 12.0)
                target_sr = 48000 if used_voxcpm2 else 24000
                cmd_p = [
                    "ffmpeg", "-y", "-i", str(base_out),
                    "-af", f"asetrate={target_sr}*{scale:.4f},atempo={1.0/scale:.4f},aresample={target_sr}",
                    str(out_p)
                ]
                subprocess.run(cmd_p, capture_output=True)
                if not out_p.exists() or out_p.stat().st_size < 1000:
                    shutil.move(str(base_out), str(out_p))
                else:
                    try:
                        os.remove(base_out)
                    except Exception:
                        pass
            else:
                shutil.move(str(base_out), str(out_p))

        # Adli Ultrasonik Filigran Mühürleme
        if out_p.exists():
            try:
                from audio_watermark import AudioWatermarker
                AudioWatermarker.embed(str(out_p), signature="ALIENES!")
            except Exception as wm_err:
                logger.warning(f"Filigran ekleme uyarısı: {wm_err}")

        return out_p.exists() and out_p.stat().st_size > 500

    def synthesize_custom_test(
        self,
        clone_id: str,
        text: str,
        lang: str = "tr",
        pitch: int = 0,
        formant: float = 1.0,
        emotion: Optional[str] = None,
        instruct: Optional[str] = None,
        tts_engine: Optional[str] = None,
    ) -> Optional[str]:
        """Klonlanan sesle özel bir test cümlesi sentezleyip dosya yolunu döner.
        Çocuk, genç, yaşlı ve kadın tonları için pitch/formant; VoxCPM2 için emotion/instruct destekler.
        """
        out_dir = CLONES_DIR / clone_id
        timestamp = int(time.time())
        test_out = out_dir / f"test_{timestamp}.wav"
        ok = self.synthesize_speech(
            text=text,
            output_path=str(test_out),
            lang=lang,
            pitch=pitch,
            formant=formant,
            clone_id=clone_id,
            emotion=emotion,
            instruct=instruct,
            tts_engine=tts_engine,
        )
        return str(test_out) if ok else None

    def apply_voice_clone_to_video(
        self,
        video_path: Union[str, Path],
        clone_id: Optional[str] = None,
        pitch: Optional[int] = None,
        formant: Optional[float] = None,
        output_path: Optional[Union[str, Path]] = None,
        embed_watermark: bool = True,
        bgm_path: Optional[Union[str, Path]] = None,
        bgm_volume: float = 0.18,
        clean_audio_path: Optional[Union[str, Path]] = None
    ) -> Dict[str, Any]:
        """
        Yerel Apple Silicon (MPS/CPU) hızlandırmasıyla videonun sesini çıkarır (veya sağlanan
        saf dış ses dosyasını kullanır), aktif RVC ses klon modelini (Applio) giydirir, adli ultrasonik
        filigranı ekler ve videoyu YENİDEN KODLAMADAN (-c:v copy) saniyeler içinde birleştirir.
        """
        v_path = Path(video_path).resolve()
        # Eğer bir klasör verildiyse klasör içindeki video dosyasını otomatik bul
        if v_path.is_dir():
            found_v = None
            for v_name in ["final.mp4", "final_video.mp4", "video.mp4"]:
                cand = v_path / v_name
                if cand.is_file() and cand.stat().st_size > 10000:
                    found_v = cand
                    break
            if found_v:
                v_path = found_v
            else:
                logger.error(f"[VoiceCloneManager] Klasörde geçerli video dosyası bulunamadı: {v_path}")
                return {"success": False, "reason": "no_video_in_dir", "video_path": str(v_path)}

        if not v_path.exists() or v_path.stat().st_size < 10000:
            logger.error(f"[VoiceCloneManager] Geçersiz video dosyası: {v_path}")
            return {"success": False, "reason": "invalid_video_file", "video_path": str(v_path)}

        # clone_id belirtilmemişse metadata.json veya klasörden kanal ayarını oku
        if not clone_id:
            try:
                meta_p = v_path.parent / "metadata.json"
                if meta_p.exists():
                    m_data = json.loads(meta_p.read_text(encoding="utf-8"))
                    cid = m_data.get("channel_id")
                    if cid:
                        from channel_manager import ChannelManager
                        ch = ChannelManager().get_channel(cid)
                        if ch:
                            clone_id = (
                                ch.get("voice_clone_id")
                                or ch.get("edit_options", {}).get("voice_clone_id")
                            )
            except Exception as e_cid:
                logger.debug(f"[VoiceCloneManager] Kanal klon tespiti atlandı: {e_cid}")

        reg = self._read_registry()
        safe_clone = resolve_safe_clone_id(clone_id)
        target_id = safe_clone or reg.get("active_id") or SAFE_DEFAULT_CLONE_ID
        clone = next((c for c in reg.get("clones", []) if c.get("id") == target_id), None)
        if not clone and reg.get("clones"):
            clone = reg["clones"][0]

        if not clone:
            logger.warning("[VoiceCloneManager] Kayıtlı klon ses profili bulunamadı.")
            return {"success": False, "reason": "no_clone_found", "video_path": str(v_path)}

        pth = clone.get("rvc_pth_path")
        idx = clone.get("rvc_index_path")
        if not (pth and idx and os.path.exists(pth) and os.path.exists(idx)):
            # Akıllı Model Eşleştirme & Aktif Klon Fallback
            fallback_clone = None
            for cand in reg.get("clones", []):
                if cand.get("rvc_pth_path") and os.path.exists(cand["rvc_pth_path"]) and (
                    clone.get("id") in cand.get("id", "") or clone.get("name", "") in cand.get("name", "")
                ):
                    fallback_clone = cand
                    break
            if not fallback_clone:
                active_id = reg.get("active_id")
                active_c = next((c for c in reg.get("clones", []) if c.get("id") == active_id), None)
                if active_c and active_c.get("rvc_pth_path") and os.path.exists(active_c["rvc_pth_path"]):
                    fallback_clone = active_c

            if fallback_clone:
                logger.info(f"[VoiceCloneManager] '{clone.get('name')}' doğrudan RVC içermiyor, ilişkili/aktif RVC modeline ('{fallback_clone.get('name')}') devrediliyor.")
                clone = fallback_clone
                pth = clone.get("rvc_pth_path")
                idx = clone.get("rvc_index_path")
                target_id = clone.get("id")
            else:
                logger.info(f"[VoiceCloneManager] Seçili ses profilinde RVC modeli tanımlı değil ({clone.get('name')}). Orijinal ses korunuyor.")
                return {"success": False, "reason": "no_rvc_model", "video_path": str(v_path), "clone_name": clone.get("name")}

        ts = int(time.time() * 1000) % 1000000
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        raw_audio = TEMP_DIR / f"extract_{ts}.wav"
        cloned_audio = TEMP_DIR / f"cloned_{ts}.wav"
        temp_video_out = TEMP_DIR / f"remux_{ts}.mp4"
        dest_video = Path(output_path).resolve() if output_path else v_path

        t_start = time.perf_counter()
        try:
            # 1. Saf 44.1kHz mono dış sesi hazırla (Varsa temiz ses dosyasından, yoksa videodan ayıkla)
            clean_cand = Path(clean_audio_path) if clean_audio_path else (v_path.parent / "clean_voiceover.wav")
            if clean_cand.is_file() and clean_cand.stat().st_size > 1000:
                logger.info(f"[VoiceCloneManager] 💎 Saf dış ses dosyası bulundu ve kullanılıyor: {clean_cand.name}")
                cmd_extract = [
                    "ffmpeg", "-y", "-i", str(clean_cand),
                    "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "1",
                    str(raw_audio)
                ]
            else:
                logger.info(f"[VoiceCloneManager] 🎬 Videodan ses çıkarılıyor: {v_path.name}")
                cmd_extract = [
                    "ffmpeg", "-y", "-i", str(v_path),
                    "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "1",
                    str(raw_audio)
                ]
            subprocess.run(cmd_extract, capture_output=True, check=True, timeout=120)

            if not raw_audio.exists() or raw_audio.stat().st_size < 1000:
                logger.error("[VoiceCloneManager] Videodan ses çıkarılamadı.")
                return {"success": False, "reason": "audio_extraction_failed", "video_path": str(v_path)}

            # 2. Applio RVC modeli ile ses tonunu dönüştür
            p_val = pitch if pitch is not None else 0
            f_val = formant if formant is not None else 1.0
            logger.info(f"[VoiceCloneManager] 🎙️ RVC ses dönüşümü başlatılıyor ({clone.get('name')}, pitch={p_val}, formant={f_val})...")

            rvc_ok = self.run_rvc_inference(
                input_wav=str(raw_audio),
                output_wav=str(cloned_audio),
                pth_path=str(pth),
                index_path=str(idx),
                pitch=p_val,
                formant=f_val
            )

            if not rvc_ok or not cloned_audio.exists() or cloned_audio.stat().st_size < 1000:
                logger.warning("[VoiceCloneManager] RVC dönüşümü başarısız oldu, orijinal ses korunuyor.")
                return {"success": False, "reason": "rvc_inference_failed", "video_path": str(v_path)}

            # 3. Adli Ultrasonik Filigran Mühürleme
            if embed_watermark:
                try:
                    from audio_watermark import AudioWatermarker
                    AudioWatermarker.embed(str(cloned_audio), signature="ALIENES!")
                    logger.info("[VoiceCloneManager] 🛡️ Ultrasonik telif filigranı (ALIENES!) mühürlendi.")
                except Exception as wm_err:
                    logger.warning(f"[VoiceCloneManager] Filigran uyarısı: {wm_err}")

            # 4. Hızlı Remux (Video Akışını Yeniden Kodlamadan: -c:v copy)
            logger.info("[VoiceCloneManager] ⚡ Hızlı remux yapılıyor (-c:v copy)...")
            resolved_bgm = None
            if bgm_path:
                bp = Path(bgm_path).resolve()
                if bp.exists():
                    resolved_bgm = bp

            # Sesi YouTube/Shorts standartlarına (EBU R128: -14 LUFS, True Peak -1.5dB) normalize et
            # Fon müziğini vokal frekanslarını baskılamayacak seviyeye (0.05 - 0.06 / -25dB) çek
            effective_bgm_vol = min(float(bgm_volume), 0.06) if float(bgm_volume) > 0.06 else float(bgm_volume)

            # Kaynak videonun tam süresini oku (Kırpılma / -shortest hatasını önlemek için)
            v_dur = 0.0
            try:
                p_run = subprocess.run([
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(v_path)
                ], capture_output=True, text=True, check=True)
                v_dur = float(p_run.stdout.strip())
            except Exception:
                v_dur = 0.0

            dur_flags = ["-t", f"{v_dur:.3f}"] if v_dur > 0 else ["-shortest"]
            apad_filter = f",apad=whole_dur={v_dur:.3f}" if v_dur > 0 else ",apad"

            if resolved_bgm:
                logger.info(f"[VoiceCloneManager] 🎵 Fon müziği temiz ve dengeli miksleniyor ({resolved_bgm.name}, vol={effective_bgm_vol})...")
                cmd_remux = [
                    "ffmpeg", "-y",
                    "-i", str(v_path),
                    "-i", str(cloned_audio),
                    "-stream_loop", "-1", "-i", str(resolved_bgm),
                    "-filter_complex", (
                        f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11{apad_filter}[vocal_norm];"
                        f"[2:a]volume={effective_bgm_vol}[bgm];"
                        f"[vocal_norm][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
                    ),
                    "-c:v", "copy",
                    "-map", "0:v:0",
                    "-map", "[aout]",
                    "-c:a", "aac",
                    "-b:a", "192k"
                ] + dur_flags + [str(temp_video_out)]
            else:
                cmd_remux = [
                    "ffmpeg", "-y",
                    "-i", str(v_path),
                    "-i", str(cloned_audio),
                    "-filter_complex", f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11{apad_filter}[aout]",
                    "-c:v", "copy",
                    "-map", "0:v:0",
                    "-map", "[aout]",
                    "-c:a", "aac",
                    "-b:a", "192k"
                ] + dur_flags + [str(temp_video_out)]
            subprocess.run(cmd_remux, capture_output=True, check=True, timeout=120)

            if not temp_video_out.exists() or temp_video_out.stat().st_size < 10000:
                logger.error("[VoiceCloneManager] Remux işlemi başarısız veya boş dosya üretti.")
                return {"success": False, "reason": "remux_failed", "video_path": str(v_path)}

            # 5. Orijinal dosyanın yerine taşı (Atomik)
            shutil.move(str(temp_video_out), str(dest_video))
            elapsed = round(time.perf_counter() - t_start, 2)
            logger.info(f"✅ [VoiceCloneManager] Klon ses ve filigran {elapsed} sn içinde başarıyla giydirildi: {dest_video.name}")

            # 6. Kardeş video dosyalarını senkronize et (video.mp4, final.mp4, final_video.mp4)
            parent_dir = dest_video.parent
            for sib_name in ["video.mp4", "final.mp4", "final_video.mp4"]:
                sib_path = parent_dir / sib_name
                try:
                    if sib_path.resolve() != dest_video.resolve():
                        shutil.copy2(str(dest_video), str(sib_path))
                except Exception as cp_err:
                    logger.warning(f"[VoiceCloneManager] Kardeş video senkronizasyon uyarısı ({sib_name}): {cp_err}")

            # 7. metadata.json dosyasını güncelle
            meta_path = parent_dir / "metadata.json"
            if meta_path.exists():
                try:
                    meta_json = json.loads(meta_path.read_text(encoding="utf-8"))
                    meta_json["voice_clone_applied"] = True
                    meta_json["voice_clone_id"] = target_id
                    meta_json["voice_clone_name"] = clone.get("name", "")
                    meta_json["watermarked"] = embed_watermark
                    meta_path.write_text(json.dumps(meta_json, ensure_ascii=False, indent=2), encoding="utf-8")
                except Exception as me:
                    logger.warning(f"[VoiceCloneManager] metadata.json güncelleme uyarısı: {me}")

            return {
                "success": True,
                "video_path": str(dest_video),
                "clone_id": target_id,
                "clone_name": clone.get("name", ""),
                "processing_time_sec": elapsed,
                "watermarked": embed_watermark
            }

        except Exception as e:
            logger.error(f"[VoiceCloneManager] apply_voice_clone_to_video hatası: {e}", exc_info=True)
            return {"success": False, "reason": str(e), "video_path": str(v_path)}
        finally:
            # Geçici dosyaları temizle
            for tmp_f in [raw_audio, cloned_audio, temp_video_out]:
                if tmp_f and tmp_f.exists():
                    try:
                        tmp_f.unlink(missing_ok=True)
                    except Exception:
                        pass

    def tag_clone_metadata(self, clone_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        """Update and persist custom metadata fields (tags, gender, note, role_hint) on an existing clone."""
        reg = self._read_registry()
        target = next((c for c in reg.get("clones", []) if c.get("id") == clone_id), None)
        if not target:
            return None
        for k, v in fields.items():
            if v is not None:
                target[k] = v
        meta_path = CLONES_DIR / clone_id / "meta.json"
        if meta_path.parent.exists():
            meta_obj = {}
            if meta_path.exists():
                try:
                    meta_obj = json.loads(meta_path.read_text(encoding="utf-8"))
                except Exception:
                    meta_obj = {}
            meta_obj.update(target)
            meta_path.write_text(json.dumps(meta_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        self._write_registry(reg)
        return target

    def create_hybrid_clone(
        self,
        clone_id: str,
        name: str,
        sources: List[tuple],
        *,
        gender: str = "male",
        tags: Optional[List[str]] = None,
        preview_text: Optional[str] = None,
        description: str = "",
        overwrite: bool = False,
        generator: Any = None,
    ) -> Dict[str, Any]:
        """Create and register a persistent local hybrid voice clone from approved source clones.

        Blends both T3 speaker embeddings ([1, 256]) and S3Gen vocoder embeddings ([1, 192]) via
        SLERP / L2-normalized barycentric interpolation while preserving the primary Turkish anchor's
        acoustic prompt tokens so pronunciation remains crystal clear.
        """
        forbidden = BANNED_CLONE_IDS | BLOCKED_COPYRIGHT_CLONE_IDS
        if clone_id in forbidden:
            raise ValueError(f"Yasaklı klon kimliği kullanılamaz: {clone_id}")
        if not sources or len(sources) < 2:
            raise ValueError("Melez ses oluşturmak için en az 2 onaylı kaynak klon gereklidir.")

        clean_sources: List[tuple[str, float]] = []
        for src_id, w in sources:
            sid = str(src_id).strip()
            if sid in forbidden:
                raise ValueError(f"Yasaklı klon kaynak olarak kullanılamaz: {sid}")
            fw = float(w)
            if fw <= 0.0:
                raise ValueError(f"Geçersiz ağırlık ({sid}: {w})")
            clean_sources.append((sid, fw))

        total_w = sum(w for _, w in clean_sources)
        norm_sources = [(sid, round(w / total_w, 4)) for sid, w in clean_sources]

        out_dir = CLONES_DIR / clone_id
        pt_path = out_dir / "voice.pt"
        wav_path = out_dir / "voice.wav"
        preview_path = out_dir / "preview.wav"
        meta_path = out_dir / "meta.json"

        reg = self._read_registry()
        existing = next((c for c in reg.get("clones", []) if c.get("id") == clone_id), None)
        if existing and not overwrite and pt_path.exists() and wav_path.exists() and preview_path.exists():
            return existing

        # Load source voice.pt conditionals
        loaded_conds = []
        for sid, fw in norm_sources:
            src_pt = CLONES_DIR / sid / "voice.pt"
            if not src_pt.exists():
                raise FileNotFoundError(f"Kaynak voice.pt bulunamadı: {src_pt}")
            payload = torch.load(str(src_pt), map_location="cpu", weights_only=True)
            if not isinstance(payload, dict) or "t3" not in payload or "gen" not in payload:
                raise ValueError(f"Beklenmeyen voice.pt yapısı: {src_pt}")
            loaded_conds.append((sid, fw, payload))

        # Anchor acoustic prompt tokens on the strongest source to protect Turkish phonetics
        _, _, anchor = max(loaded_conds, key=lambda item: item[1])
        weights = [fw for _, fw, _ in loaded_conds]

        blended_t3_emb = blend_speaker_embeddings(
            [p["t3"]["speaker_emb"] for _, _, p in loaded_conds],
            weights,
        )
        blended_gen_emb = blend_speaker_embeddings(
            [p["gen"]["embedding"] for _, _, p in loaded_conds],
            weights,
        )

        t3_dict = {
            k: (v.detach().cpu().clone() if torch.is_tensor(v) else v)
            for k, v in anchor["t3"].items()
        }
        t3_dict["speaker_emb"] = blended_t3_emb

        gen_dict = {
            k: (v.detach().cpu().clone() if torch.is_tensor(v) else v)
            for k, v in anchor["gen"].items()
        }
        gen_dict["embedding"] = blended_gen_emb

        blended_pt = {
            "t3": t3_dict,
            "gen": gen_dict,
        }

        out_dir.mkdir(parents=True, exist_ok=True)
        torch.save(blended_pt, str(pt_path))

        ref_text = preview_text or (
            "İstanbul gecesinde her saniye yeni bir hesap açılır. "
            "Zamanı geri alanlar asla iz bırakmadıklarını sanır."
        )
        if generator is None:
            from chatterbox_generator import ChatterboxAudioGenerator
            generator = ChatterboxAudioGenerator()

        t0 = time.perf_counter()
        ok_ref, dur_ref = generator.generate(
            text=ref_text,
            lang="tr",
            output_path=str(wav_path),
            audio_prompt_path=str(pt_path),
            style="storytelling",
            require_audio_prompt=True,
        )
        if not ok_ref or not wav_path.exists():
            raise RuntimeError(f"Melez referans voice.wav üretilemedi: {clone_id}")

        ok_prev, _ = generator.generate(
            text="Merhaba, ben yeni nesil melez Türkçe ses klonuyum. Her sahnede net ve doğal konuşurum.",
            lang="tr",
            output_path=str(preview_path),
            audio_prompt_path=str(pt_path),
            style="storytelling",
            require_audio_prompt=True,
        )
        if not ok_prev or not preview_path.exists():
            shutil.copy2(str(wav_path), str(preview_path))

        info = sf.info(str(wav_path))
        dur_sec = round(float(info.duration or dur_ref or 0.0), 2)
        elapsed = round(time.perf_counter() - t0, 2)

        desc_str = description or (
            "Onaylı yerel Türkçe klonlardan SLERP ile harmanlanan kalıcı melez ses profili: "
            + ", ".join(f"{sid} ({int(round(fw * 100))}%)" for sid, fw in norm_sources)
        )
        entry: Dict[str, Any] = {
            "id": clone_id,
            "name": name,
            "description": desc_str,
            "gender": gender,
            "is_hybrid": True,
            "hybrid_sources": [{"id": sid, "weight": fw} for sid, fw in norm_sources],
            "tags": list(tags or [gender, "tr_clean", "hybrid"]),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "audio_duration_sec": dur_sec,
            "duration_sec": dur_sec,
            "processing_time_sec": elapsed,
            "voice_pt_path": str(pt_path),
            "voice_wav_path": str(wav_path),
            "preview_audio_path": str(preview_path),
            "preview_wav_path": str(preview_path),
            "device": self.get_device(),
        }
        meta_path.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")

        reg = self._read_registry()
        clones = [c for c in reg.get("clones", []) if c.get("id") != clone_id]
        clones.append(entry)
        reg["clones"] = clones
        self._write_registry(reg)
        logger.info(f"[VoiceCloneManager] ✅ Melez klon oluşturuldu: {clone_id} ({name}, {dur_sec}s)")
        return entry




