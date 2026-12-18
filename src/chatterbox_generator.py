import os
import sys
import torch
import torchaudio as ta

# Ensure chatterbox is on the path if needed
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "chatterbox", "src"))

try:
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
except ImportError:
    # Fallback to local import if needed
    try:
        from chatterbox.src.chatterbox.mtl_tts import ChatterboxMultilingualTTS
    except ImportError:
        ChatterboxMultilingualTTS = None


class ChatterboxAudioGenerator:
    """Resemble AI Chatterbox Multilingual TTS modelini kullanarak yerel ses sentezler."""
    
    _model = None
    
    @classmethod
    def get_model(cls):
        if cls._model is None:
            if ChatterboxMultilingualTTS is None:
                raise ImportError("Chatterbox kütüphanesi yüklenemedi. Lütfen 'chatterbox' bağımlılıklarını kontrol edin.")
            
            # Cihaz tespiti (macOS MPS, CUDA GPU, veya CPU)
            if torch.cuda.is_available():
                device = "cuda"
            elif torch.backends.mps.is_available():
                device = "mps"
            else:
                device = "cpu"
                
            print(f"[CHATTERBOX] Model yükleniyor (Cihaz: {device})...")
            
            # Mac MPS için torch.load yaması
            if device == "mps":
                map_location = torch.device(device)
                torch_load_original = torch.load
                def patched_torch_load(*args, **kwargs):
                    if 'map_location' not in kwargs:
                        kwargs['map_location'] = map_location
                    return torch_load_original(*args, **kwargs)
                torch.load = patched_torch_load

            cls._model = ChatterboxMultilingualTTS.from_pretrained(device=device)
            print("[CHATTERBOX] Model başarıyla yüklendi.")
            
        return cls._model

    def generate(
        self,
        text: str,
        lang: str,
        output_path: str,
        audio_prompt_path: str = None,
        exaggeration: float = 0.5,
        scenes: list = None,
        character_name: str = None,
        require_audio_prompt: bool = False,
        style: str = "default",
        role: str = None,
    ) -> tuple[bool, list[dict]]:
        """
        Yerel Chatterbox modelini kullanarak ses üretir ve kaydeder.
        Sahneler veya cümleler halinde parçalara bölerek sentezler ve sessizlik ekleyerek birleştirir.
        """
        try:
            model = self.get_model()
            
            # Dil eşlemesi: Sadece küçük harfli ISO2 kodları
            lang_id = lang.lower().strip()
            # Eğer dil desteklenmiyorsa varsayılan 'en'
            from chatterbox.mtl_tts import SUPPORTED_LANGUAGES
            if lang_id not in SUPPORTED_LANGUAGES:
                print(f"[CHATTERBOX] Uyarı: '{lang_id}' dili desteklenmiyor. Varsayılan 'en' kullanılacak.")
                lang_id = "en"

            # Casper AI: Karakter RAG ile TTS Ses ve Ton Eşleme
            if character_name:
                try:
                    from character_rag import CharacterRAGManager
                    c_voice = CharacterRAGManager.get_voice_for_character(character_name)
                    if c_voice.get("voice_id") and os.path.exists(str(c_voice["voice_id"])):
                        audio_prompt_path = str(c_voice["voice_id"])
                    p_set = c_voice.get("pitch_settings") or {}
                    if isinstance(p_set, dict) and p_set.get("exaggeration"):
                        exaggeration = float(p_set["exaggeration"])
                    print(f"[CHATTERBOX] 🎙️ Karakter RAG ses profili devrede: '{character_name}' (Ses: {c_voice.get('voice_id')})")
                except Exception as rag_err:
                    print(f"[CHATTERBOX] RAG ses eşleme uyarısı: {rag_err}")

            # Varsayılan Türkçe ses için onaylı yerel Türkçe klon referansı (Yapildi 1)
            if not audio_prompt_path and lang_id == "tr":
                for c in [
                    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "voice_clones", "vc_1796243800", "voice.pt")),
                    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "voice_clones", "vc_1796243800", "voice.wav")),
                    "/home/ubuntu/yt-render-server/assets/whatsapp/assets/voice_samples/hybrid_male.wav",
                    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "config", "assets", "whatsapp", "assets", "voice_samples", "hybrid_male.wav")),
                    os.path.abspath(os.path.join(os.path.dirname(__file__), "assets", "whatsapp", "assets", "voice_samples", "hybrid_male.wav")),
                    "config/assets/whatsapp/assets/voice_samples/hybrid_male.wav"
                ]:
                    if os.path.exists(c):
                        audio_prompt_path = c
                        break
                
            import numpy as np
            import re
            
            def _has_word(text_l: str, words: list[str]) -> bool:
                for kw in words:
                    if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", text_l):
                        return True
                return False

            # Duygu durumunu tahmin eden tam kelime bazlı analiz fonksiyonu
            def analyze_emotion(seg_txt: str) -> str:
                t_low = seg_txt.lower()
                laugh = ["haha", "ahah", "hehe", "hihi", "kıkır", "sjsj", "lol", "lmao"]
                angry = [
                    "yeter", "kes", "sus", "defol", "saçmalama", "ne diyorsun", "nasıl yaparsın",
                    "sinir", "öfke", "kızgın", "yalan", "yalancı", "hain", "bıktım", "hesap soracağım",
                    "angry", "furious", "shut up", "liar", "enough", "betrayed",
                ]
                sigh = ["uff", "pff", "oof", "aman", "of", "ah", "eyvah", "vah", "yuh", "çüş"]
                whisper = ["şşş", "fısır", "fısıldadı", "sessizce", "gizlice", "psst", "çaktırma"]
                excited = [
                    "heyecan", "inanılmaz", "mükemmel", "harika", "süper", "şok", "büyük", "patlama", "hızlı", "onaylandı",
                    "incredible", "amazing", "exciting", "shocking", "explosion", "awesome", "unbelievable", "huge",
                ]
                dramatic = [
                    "gizem", "karanlık", "tehlike", "korku", "ölüm", "sır", "dehşet", "derin", "tuzak", "fırtına",
                    "donup", "kurudu", "uyarı", "kayıtlarda", "kural", "geri sayım", "yasak", "imkansız", "kaybedecek", "şartı",
                    "mystery", "dark", "danger", "fear", "death", "secret", "horror", "deep", "hidden", "dramatic",
                ]
                sad = [
                    "üzgün", "yalnız", "kayıp", "sessiz", "hoşçakal", "ağla", "hüzün", "kırgın", "özledim",
                    "sad", "lonely", "lost", "silent", "goodbye", "cry", "grief", "melancholy",
                ]
                happy = [
                    "mutlu", "neşeli", "keyif", "sevinç", "başarı", "zafer",
                    "happy", "smile", "joy", "success", "victory", "celebrate", "glad",
                ]

                if _has_word(t_low, laugh):
                    return "laugh"
                if _has_word(t_low, angry):
                    return "angry"
                if _has_word(t_low, whisper):
                    return "whisper"
                if _has_word(t_low, sigh):
                    return "sigh"
                if _has_word(t_low, excited):
                    return "excited"
                if _has_word(t_low, dramatic):
                    return "dramatic"
                if _has_word(t_low, sad):
                    return "sad"
                if _has_word(t_low, happy):
                    return "happy"
                if seg_txt.strip().endswith("!"):
                    return "angry" if len(seg_txt.split()) <= 5 else "excited"
                if seg_txt.strip().endswith(("?", "?!")):
                    return "excited"
                return "neutral"

            def get_emotion_params(emo: str, synth_style: str = "default", synth_role: str = None) -> tuple[float, float, float, float]:
                """Duyguya göre genişletilmiş (exaggeration, temperature, cfg_weight, repetition_penalty) döndürür."""
                e = emo.lower().strip()
                st = (synth_style or "default").lower().strip()
                rl = (synth_role or "").lower().strip()

                if st == "storytelling":
                    if e == "whisper":
                        return 0.20, 0.38, 0.72, 1.36
                    if e in ("sad", "sigh"):
                        return 0.35, 0.48, 0.62, 1.32
                    if e == "angry":
                        return 1.25, 0.65, 0.26, 1.38
                    if e in ("excited", "laugh"):
                        return 1.10, 0.70, 0.28, 1.34
                    if e in ("dramatic", "mysterious", "shocked"):
                        return 0.95, 0.65, 0.32, 1.32
                    if e == "happy":
                        return 0.85, 0.68, 0.36, 1.30
                    if rl in ("male_1", "male_2", "female_1", "female_2", "elder_mystery"):
                        return 0.58, 0.60, 0.46, 1.28
                    return 0.55, 0.60, 0.48, 1.28

                # default mod
                if e == "whisper":
                    return 0.20, 0.34, 0.78, 1.38
                elif e in ("sad", "sigh"):
                    return 0.32, 0.44, 0.66, 1.32
                elif e == "angry":
                    return 1.15, 0.60, 0.28, 1.38
                elif e in ("excited", "laugh"):
                    return 1.00, 0.64, 0.32, 1.34
                elif e in ("dramatic", "mysterious", "shocked"):
                    return 0.88, 0.60, 0.36, 1.32
                elif e == "happy":
                    return 0.78, 0.60, 0.40, 1.30
                return 0.50, 0.54, 0.52, 1.30

            def clean_tts_text(raw: str) -> str:
                if not raw:
                    return ""
                # Emojileri ve garip unicode işaretlerini temizle
                cleaned = re.sub(r'[\U00010000-\U0010ffff]', '', raw)
                # Reddit etiketlerini Türkçeleştir / sadeleştir
                cleaned = re.sub(r'\br/[A-Za-z0-9_]+\b', 'Reddit', cleaned)
                cleaned = re.sub(r'\bu/[A-Za-z0-9_]+\b', 'kullanıcı', cleaned)
                cleaned = re.sub(r'\bAITAH?\b', 'ben mi hatalıyım', cleaned, flags=re.IGNORECASE)
                cleaned = re.sub(r'\bTIFU\b', 'büyük bir hata yaptım', cleaned, flags=re.IGNORECASE)
                cleaned = re.sub(r'\bOP\b', 'yazar', cleaned)
                cleaned = re.sub(r'\bTL;?DR\b', 'özetle', cleaned, flags=re.IGNORECASE)
                # Türkçe metin normalizasyonu (sayılar: 2026 -> iki bin yirmi altı, saatler, kısaltmalar)
                if lang_id == "tr":
                    try:
                        from text_normalizer import normalize_turkish_tts_text
                    except ImportError:
                        from src.text_normalizer import normalize_turkish_tts_text
                    cleaned = normalize_turkish_tts_text(cleaned)
                # Üç nokta ve benzerlerini tek noktaya indir (kekelemeyi engeller)
                cleaned = re.sub(r'\.{2,}', '.', cleaned)
                cleaned = re.sub(r'\?{2,}', '?', cleaned)
                cleaned = re.sub(r'\!{2,}', '!', cleaned)
                cleaned = re.sub(r'\?\!|\!\?', '?', cleaned)
                # Markdown, tırnak, parantez ve çizgi karakterlerini temizle
                cleaned = re.sub(r'[\*#_~`"“”‘’«»\'\[\]\(\)\{\}\<\>\\]', '', cleaned)
                # Kelime arasındaki kısa çizgileri boşluğa çevir (Örn: forty-eight -> forty eight, triple-doubles -> triple doubles)
                cleaned = re.sub(r'(\b\w+)\s*[-]\s*(\w+\b)', r'\1 \2', cleaned)
                # Cümleler arası uzun tire veya em-dash'leri virgüle çevir
                cleaned = re.sub(r'\s*[\—–]\s*', ', ', cleaned)
                cleaned = re.sub(r'\s+[-]\s+', ', ', cleaned)
                # Fazla boşlukları düzelt
                cleaned = re.sub(r'\s+', ' ', cleaned).strip()
                return cleaned

            def split_into_tts_chunks(raw_text: str, max_words: int = 16) -> list[str]:
                text_clean = clean_tts_text(raw_text)
                if not text_clean:
                    return []
                
                # 1. Cümle bitişlerinden böl (. ! ?)
                raw_sents = re.split(r'(?<=[.!?])\s+', text_clean)
                chunks = []
                
                for sent in raw_sents:
                    sent = sent.strip()
                    if not sent:
                        continue
                    words = sent.split()
                    if len(words) <= max_words:
                        chunks.append(sent)
                        continue
                    
                    # Cümle uzun (> max_words), yan cümle / virgül / bağlaçlardan böl
                    sub_clauses = re.split(r'(?<=[,;:])\s+', sent)
                    curr_chunk = []
                    curr_wc = 0
                    
                    for sc in sub_clauses:
                        sc = sc.strip()
                        if not sc:
                            continue
                        sc_words = sc.split()
                        if curr_wc + len(sc_words) <= max_words:
                            curr_chunk.append(sc)
                            curr_wc += len(sc_words)
                        else:
                            if curr_chunk:
                                chunks.append(" ".join(curr_chunk))
                                curr_chunk = []
                                curr_wc = 0
                            
                            # Eğer tek bir yan cümle bile max_words'ten büyükse bağlaçlardan böl
                            if len(sc_words) > max_words:
                                conj_pattern = r'\b(and|but|that|which|because|while|although|to|ve|ama|fakat|çünkü|ancak|oysa|halbuki|lakin|ki)\b'
                                parts = re.split(conj_pattern, sc, flags=re.IGNORECASE)
                                sub_buf = []
                                sub_wc = 0
                                for p in parts:
                                    p = p.strip()
                                    if not p:
                                        continue
                                    p_words = p.split()
                                    if sub_wc + len(p_words) <= max_words:
                                        sub_buf.append(p)
                                        sub_wc += len(p_words)
                                    else:
                                        if sub_buf:
                                            chunks.append(" ".join(sub_buf))
                                            sub_buf = []
                                            sub_wc = 0
                                        if len(p_words) > max_words:
                                            for k in range(0, len(p_words), max_words):
                                                chunk_slice = " ".join(p_words[k:k+max_words])
                                                if chunk_slice:
                                                    chunks.append(chunk_slice)
                                        else:
                                            sub_buf.append(p)
                                            sub_wc = len(p_words)
                                if sub_buf:
                                    chunks.append(" ".join(sub_buf))
                            else:
                                curr_chunk.append(sc)
                                curr_wc = len(sc_words)
                                
                    if curr_chunk:
                        chunks.append(" ".join(curr_chunk))
                        
                return [c.strip() for c in chunks if c.strip()]

            is_story_style = (style or "").lower().strip() == "storytelling"
            chunk_word_limit = 14 if is_story_style else 13

            segments = []
            if scenes:
                for s_idx, s in enumerate(scenes):
                    narr_text = s.get("narration", "")
                    chunks = split_into_tts_chunks(narr_text, max_words=chunk_word_limit)
                    emo = s.get("emotion", "").strip()
                    for c in chunks:
                        segments.append({
                            "text": c,
                            "emotion": emo,
                            "scene_idx": s_idx
                        })
            
            if not segments:
                chunks = split_into_tts_chunks(text.strip(), max_words=chunk_word_limit)
                for c in chunks:
                    segments.append({
                        "text": c,
                        "emotion": "",
                        "scene_idx": 0
                    })
                
            if not segments:
                segments = [{
                    "text": clean_tts_text(text),
                    "emotion": "",
                    "scene_idx": 0
                }]
                
            print(f"[CHATTERBOX] Ses segmentler halinde üretiliyor. Toplam segment sayısı: {len(segments)}")
            
            boundaries = []
            scene_wavs = []
            current_offset = 0.0
            
            def _trim_silence_and_tail_hallucination(wav_arr: np.ndarray, sr: int) -> np.ndarray:
                """Baş/son sessizlikleri ve sondaki uzun boşluk sonrası gelen kısa halüsinasyon gürültüsünü temizler."""
                abs_w = np.abs(wav_arr)
                above = np.where(abs_w > 0.005)[0]
                if len(above) == 0:
                    return wav_arr
                s_i = max(0, above[0] - int(sr * 0.02))
                e_i = min(len(wav_arr), above[-1] + int(sr * 0.03))
                trimmed = wav_arr[s_i:e_i]

                # 25ms pencerelerle son %35'lik kısımda >= 0.55s sessizlik sonrası izole kısa gürültü adası var mı kontrol et
                win = max(1, int(sr * 0.025))
                n_frames = len(trimmed) // win
                if n_frames >= 32:
                    frames = trimmed[: n_frames * win].reshape(n_frames, win)
                    rms_env = np.sqrt(np.mean(frames ** 2, axis=1))
                    silent = rms_env < 0.008
                    min_gap_frames = int(0.55 / 0.025)  # 22 frame
                    max_tail_frames = int(0.95 / 0.025)  # 38 frame
                    start_scan = int(n_frames * 0.55)
                    run_len = 0
                    gap_start = -1
                    for fi in range(start_scan, n_frames):
                        if silent[fi]:
                            if run_len == 0:
                                gap_start = fi
                            run_len += 1
                        else:
                            if run_len >= min_gap_frames and (n_frames - fi) <= max_tail_frames:
                                cut_sample = min(len(trimmed), (gap_start + 1) * win + int(sr * 0.02))
                                print(f"[CHATTERBOX] Sondaki izole halüsinasyon kuyruğu temizlendi ({(len(trimmed)-cut_sample)/sr:.2f}s kesildi).")
                                return trimmed[:cut_sample]
                            run_len = 0
                            gap_start = -1
                return trimmed

            def _detect_hallucination(wav_arr: np.ndarray, sr: int, n_words: int) -> tuple[bool, float, str]:
                """Çok metrikli ses halüsinasyonu tespiti: (anomali_mi, skor, neden)."""
                dur_s = len(wav_arr) / sr
                wc = max(n_words, 1)
                w_rate = dur_s / wc
                rms = float(np.sqrt(np.mean(wav_arr ** 2))) if len(wav_arr) > 0 else 0.0
                clip_ratio = float(np.mean(np.abs(wav_arr) > 0.99)) if len(wav_arr) > 0 else 0.0

                # İçeride 0.95s'den uzun ölü sessizlik boşluğu (konuşma bitip tekrar saçmalama belirtisi)
                max_internal_gap = 0.0
                win = max(1, int(sr * 0.025))
                n_frames = len(wav_arr) // win
                if n_frames > 12:
                    frames = wav_arr[: n_frames * win].reshape(n_frames, win)
                    rms_env = np.sqrt(np.mean(frames ** 2, axis=1))
                    run = 0
                    max_run = 0
                    for v in (rms_env < 0.007):
                        if v:
                            run += 1
                            if run > max_run:
                                max_run = run
                        else:
                            run = 0
                    max_internal_gap = max_run * 0.025

                reasons = []
                if dur_s < 0.15 or (wc >= 3 and w_rate < 0.16):
                    reasons.append(f"aşırı hızlı/yutulmuş ({w_rate:.2f}s/kelime)")
                if (w_rate > 0.92 and dur_s > 2.4) or dur_s > max(3.6, wc * 0.95 + 1.5):
                    reasons.append(f"uzamış/kekeleme ({dur_s:.2f}s, {w_rate:.2f}s/kelime)")
                if max_internal_gap >= 0.95:
                    reasons.append(f"iç ölü boşluk ({max_internal_gap:.2f}s)")
                if rms < 0.004:
                    reasons.append(f"sessiz/çökmüş sinyal (rms={rms:.4f})")
                if clip_ratio > 0.04:
                    reasons.append(f"aşırı patlama/gürültü (clip={clip_ratio:.2%})")

                # Doğal konuşma hızı (~0.38s/kelime) + iç boşluk + patlama bazlı kalite skoru (düşük = daha iyi)
                score = abs(w_rate - 0.38) + max(0.0, max_internal_gap - 0.45) * 2.0 + clip_ratio * 10.0 + (2.0 if rms < 0.004 else 0.0)
                return (len(reasons) > 0), score, ", ".join(reasons)

            prompt_path_valid = audio_prompt_path if audio_prompt_path and os.path.exists(audio_prompt_path) else None

            for idx, seg in enumerate(segments):
                seg_text = seg["text"].strip()
                # Sonu noktalama olmadan biten parçalarda Chatterbox kuyruk halüsinasyonuna yatkındır
                tts_text = seg_text if seg_text.endswith((".", "!", "?", ",", ";", ":")) else (seg_text + ".")
                emotion_tag = seg.get("emotion", "")
                scene_idx = seg.get("scene_idx", 0)
                
                # Eğer duygu belirtilmemişse metinden otomatik analiz et
                if not emotion_tag:
                    emotion_tag = analyze_emotion(seg_text)
                    
                exg, tmp, cfg, rep_pen = get_emotion_params(emotion_tag, synth_style=style, synth_role=role)
                
                print(f"[CHATTERBOX] Segment {idx+1}/{len(segments)} (Sahne {scene_idx}) sentezleniyor: '{seg_text[:35]}...' | Duygu: {emotion_tag} (Exg: {exg}, Tmp: {tmp}, CFG: {cfg}, RepPen: {rep_pen})")
                
                try:
                    wav = model.generate(
                        text=tts_text,
                        language_id=lang_id,
                        audio_prompt_path=prompt_path_valid,
                        exaggeration=exg,
                        temperature=tmp,
                        cfg_weight=cfg,
                        repetition_penalty=rep_pen
                    )
                    wav_np = wav.squeeze(0).cpu().numpy()
                except Exception as gen_err:
                    if require_audio_prompt and audio_prompt_path:
                        raise RuntimeError("Seçilen klon ses sentez sırasında uygulanamadı.") from gen_err
                    print(f"[CHATTERBOX] Segment üretim hatası: {gen_err}, güvenli fallback deneniyor...")
                    wav = model.generate(
                        text=tts_text,
                        language_id=lang_id,
                        audio_prompt_path=None,
                        exaggeration=0.32,
                        temperature=0.36,
                        cfg_weight=0.76,
                        repetition_penalty=1.42
                    )
                    wav_np = wav.squeeze(0).cpu().numpy()
                
                wav_np = _trim_silence_and_tail_hallucination(wav_np, model.sr)
                seg_words_count = max(len(seg_text.split()), 1)
                is_bad, best_score, bad_reason = _detect_hallucination(wav_np, model.sr, seg_words_count)
                dur = len(wav_np) / model.sr
                
                # 2 AŞAMALI HALÜSİNASYON KORUMASI: önce duyguyu hafifçe dizginle, yetmezse ultra-güvenli çıpaya geç
                if is_bad:
                    print(f"[CHATTERBOX] Halüsinasyon/anomali tespit edildi ({bad_reason}). Kademeli düzeltme başlatılıyor...")
                    retry_profiles = [
                        (
                            "duygu-dengeli",
                            max(0.45, round(exg - 0.28, 2)),
                            max(0.42, round(tmp - 0.10, 2)),
                            min(0.68, round(cfg + 0.14, 2)),
                            min(1.42, round(rep_pen + 0.06, 2)),
                        ),
                        ("ultra-güvenli", 0.35, 0.36, 0.74, 1.45),
                    ]
                    for label, r_exg, r_tmp, r_cfg, r_rep in retry_profiles:
                        try:
                            wav_retry = model.generate(
                                text=tts_text,
                                language_id=lang_id,
                                audio_prompt_path=prompt_path_valid,
                                exaggeration=r_exg,
                                temperature=r_tmp,
                                cfg_weight=r_cfg,
                                repetition_penalty=r_rep
                            )
                            cand = _trim_silence_and_tail_hallucination(wav_retry.squeeze(0).cpu().numpy(), model.sr)
                            cand_bad, cand_score, cand_reason = _detect_hallucination(cand, model.sr, seg_words_count)
                            if cand_score < best_score or not cand_bad:
                                wav_np = cand
                                best_score = cand_score
                                dur = len(wav_np) / model.sr
                                print(f"[CHATTERBOX] '{label}' denemesi seçildi (süre={dur:.2f}s, temiz={not cand_bad}).")
                            if not cand_bad:
                                break
                            print(f"[CHATTERBOX] '{label}' denemesinde kalan uyarı: {cand_reason}")
                        except Exception as ret_err:
                            print(f"[CHATTERBOX] '{label}' yeniden deneme hatası: {ret_err}")

                # Duyguya özel saf dinamik seviye ayarı (phase-vocoder / time_stretch / pitch_shift YOK — %100 doğal klon sesi)
                def _apply_emotion_dsp(arr: np.ndarray, sr: int, emo: str) -> np.ndarray:
                    e = (emo or "neutral").lower().strip()
                    if e == "neutral" or len(arr) < int(sr * 0.15):
                        return arr
                    gain_map = {
                        "whisper": 0.68,
                        "sad": 0.88,
                        "sigh": 0.88,
                        "dramatic": 0.98,
                        "mysterious": 0.95,
                        "shocked": 1.04,
                        "happy": 1.04,
                        "excited": 1.06,
                        "laugh": 1.05,
                        "angry": 1.12,
                    }
                    gain = gain_map.get(e, 1.0)
                    y = arr.astype(np.float32, copy=True) * gain
                    peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
                    if peak > 0.95:
                        y = y * (0.95 / peak)
                    return y

                wav_np = _apply_emotion_dsp(wav_np, model.sr, emotion_tag)
                dur = len(wav_np) / model.sr

                # Yumuşak cosine micro-fade (15ms giriş / 25ms çıkış) ile sert dijtal kesmeleri önle
                fade_in_n = int(model.sr * 0.015)
                fade_out_n = int(model.sr * 0.025)
                if len(wav_np) > fade_in_n + fade_out_n:
                    wav_np = wav_np.astype(np.float32, copy=True)
                    in_curve = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_in_n, dtype=np.float32)))
                    out_curve = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_out_n, dtype=np.float32)))
                    wav_np[:fade_in_n] *= in_curve
                    wav_np[-fade_out_n:] *= out_curve

                # Casper AI: Mikro-Duygu ve Noktalamaya Göre Inter-Speech Pause Ölçeklendirme
                is_last_in_total = (idx == len(segments) - 1)
                is_last_in_scene = is_last_in_total or (idx < len(segments) - 1 and segments[idx + 1].get("scene_idx") != scene_idx)
                if is_story_style:
                    base_pause = 0.42 if is_last_in_total else (0.36 if is_last_in_scene else 0.24)
                else:
                    base_pause = 0.40 if is_last_in_total else (0.12 if is_last_in_scene else 0.06)

                seg_raw = seg_text.strip()
                seg_wc = len(seg_raw.split())
                if is_last_in_total:
                    pause_duration = 0.42 if is_story_style else 0.40
                elif emotion_tag == "sigh" or _has_word(seg_raw.lower(), ["uff", "aman", "of", "oof", "pff"]):
                    pause_duration = max(base_pause, 0.30 if is_story_style else 0.22)
                elif emotion_tag == "laugh" or _has_word(seg_raw.lower(), ["haha", "hehe", "sjsj", "lol"]):
                    pause_duration = max(base_pause, 0.24 if is_story_style else 0.18)
                elif seg_raw.endswith("?") or seg_raw.endswith("?!"):
                    pause_duration = max(base_pause, 0.46 if is_story_style else 0.18)
                elif seg_raw.endswith("!"):
                    pause_duration = max(base_pause, 0.44 if is_story_style else 0.16)
                elif seg_raw.endswith("...") or seg_raw.endswith("…"):
                    pause_duration = max(base_pause, 0.42 if is_story_style else 0.25)
                elif is_story_style and seg_wc <= 5 and seg_raw.endswith("."):
                    pause_duration = max(base_pause, 0.42)
                elif seg_raw.endswith(",") or seg_raw.endswith(";"):
                    pause_duration = max(base_pause, 0.20 if is_story_style else 0.10)
                else:
                    pause_duration = max(base_pause, 0.34) if is_story_style and seg_raw.endswith(".") else base_pause
                
                # Her segmentin süresi duraklamayı da içermelidir; böylece video ve altyazı süresi
                # ses dosyası uzunluğuyla tamı tamına eşleşir ve son cümle asla kesilmez!
                boundaries.append({
                    "text": seg_text,
                    "offset": current_offset,
                    "duration": dur + pause_duration,
                    "scene_idx": scene_idx,
                    "pause_duration": pause_duration
                })
                scene_wavs.append(wav_np)
                current_offset += dur + pause_duration
                
            if not scene_wavs:
                print("[CHATTERBOX] Hata: Sentezlenecek segment bulunamadı.")
                return False, []
                
            combined_wavs = []
            for i, wav_np in enumerate(scene_wavs):
                combined_wavs.append(wav_np)
                pause_s = boundaries[i].get("pause_duration", 0.06)
                silence_samples = int(model.sr * pause_s)
                silence = np.zeros(silence_samples, dtype=np.float32)
                combined_wavs.append(silence)
                    
            final_wav = np.concatenate(combined_wavs)
            
            if output_path.endswith(".mp3"):
                output_path = output_path.replace(".mp3", ".wav")
                
            import soundfile as sf
            sf.write(output_path, final_wav, model.sr)
            print(f"[CHATTERBOX] Ses dosyası kaydedildi → {output_path} | Toplam Süre: {len(final_wav)/model.sr:.2f}s | Segment Sayısı: {len(segments)}")
            return True, boundaries
            
        except Exception as e:
            print(f"[CHATTERBOX] Hata: {e}")
            import traceback
            traceback.print_exc()
            if require_audio_prompt and audio_prompt_path:
                raise RuntimeError("Seçilen klon sesle sentez başarısız oldu.") from e
            return False, []
