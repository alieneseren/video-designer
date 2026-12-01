import React, { useState, useEffect, useCallback, useMemo, useRef } from "react";
import {
  BookOpen,
  Upload,
  Sparkles,
  Scissors,
  Play,
  Send,
  FolderOpen,
  CheckCircle2,
  AlertCircle,
  Loader2,
  FileText,
  Music,
  MessageSquare,
  Layers,
  RefreshCw,
} from "lucide-react";

const STORY_STYLE_BGM_OPTIONS = [
  { id: "", label: "✨ Dinamik Akıllı Müzik (Openverse CC0/CC-BY + Oto Atıf)" },
  { id: "dynamic", label: "🎵 Çok-Fazlı Dinamik Müzik (Openverse)" },
  { id: "lofi_storyteller", label: "Lofi Storyteller (Sabit Masal)" },
  { id: "dramatic_suspense", label: "Dramatik Gerilim (Sabit)" },
  { id: "underworld", label: "Karanlık Atmosfer (Sabit)" },
  { id: "space_walk", label: "Kozmik Ambient (Sabit)" },
  { id: "none", label: "Müziksiz" },
];

const FALLBACK_MASCOT_SPECIES = [
  { id: "lantern_cat", label: "Fenerli Kedi (Turuncu Kedi + Monokl)", default_name: "Fenerli Kedi", fur_hex: "#d98842", belly_hex: "#f7e3c4", cloak_hex: "#1c2a48", accent_hex: "#f59e0b", eyewear: "monocle", signature_prop: "lantern" },
  { id: "court_mouse", label: "Kraliyet Faresi (@CourtRat Tarzı)", default_name: "Kraliyet Faresi", fur_hex: "#a66e46", belly_hex: "#f5e6cf", cloak_hex: "#5e1a28", accent_hex: "#eab308", eyewear: "monocle", signature_prop: "pointer" },
  { id: "wise_owl", label: "Bilge Baykuş (Gözlüklü Üstat)", default_name: "Bilge Baykuş", fur_hex: "#6d5444", belly_hex: "#ede0cc", cloak_hex: "#283655", accent_hex: "#fbbf24", eyewear: "round", signature_prop: "book" },
  { id: "clever_fox", label: "Kurnaz Tilki (Kızıl Kürk + Fular)", default_name: "Kurnaz Tilki", fur_hex: "#d96528", belly_hex: "#fff3e0", cloak_hex: "#1f4a3d", accent_hex: "#f59e0b", eyewear: "none", signature_prop: "pointer" },
  { id: "mystic_crow", label: "Gizemci Karga (Şapkalı Kronikçi)", default_name: "Gizemci Karga", fur_hex: "#262b44", belly_hex: "#454e78", cloak_hex: "#2c1e4a", accent_hex: "#c084fc", eyewear: "monocle", signature_prop: "scroll" },
  { id: "pocket_dragon", label: "Masal Ejderhası (Zümrüt Kanatlı)", default_name: "Masal Ejderhası", fur_hex: "#2c8c6c", belly_hex: "#e8f5d8", cloak_hex: "#3b234a", accent_hex: "#fbbf24", eyewear: "none", signature_prop: "wand" },
  { id: "clockwork_bot", label: "Kurmalı Robot (Pirinç Kaşif)", default_name: "Kurmalı Kaşif", fur_hex: "#b88b3a", belly_hex: "#e6cf99", cloak_hex: "#1e293b", accent_hex: "#38bdf8", eyewear: "none", signature_prop: "magnifying_glass" },
  { id: "egghead_host", label: "Klasik Yumurta-Kafa Gezgin", default_name: "Yumurta Gezgin", fur_hex: "#ffffff", belly_hex: "#e6e1f4", cloak_hex: "#162038", accent_hex: "#f59e0b", eyewear: "none", signature_prop: "lantern" },
  { id: "wise_uncle", label: "Niyaz Dayı / Üstat (Gümüş Saç, Bıyık & Tespih)", default_name: "Niyaz Bağrıyanık", fur_hex: "#d9a984", belly_hex: "#f4ede1", cloak_hex: "#1c1b22", accent_hex: "#9b2226", eyewear: "vintage_tinted", signature_prop: "tespih" },
  { id: "custom_sprite", label: "Özel Yüklenen Maskot (.png / .webp)", default_name: "Özel Maskot", fur_hex: "#d98842", belly_hex: "#f7e3c4", cloak_hex: "#162038", accent_hex: "#f59e0b", eyewear: "none", signature_prop: "pointer" },
];

export default function StorySeriesStudioPage({ channels = [], selectedChannelId = null, onSelectChannel }) {
  const storyChannels = useMemo(
    () => channels.filter((c) => (c.topic_category || "").toLowerCase() === "story"),
    [channels]
  );

  const defaultChannel = useMemo(() => {
    if (selectedChannelId) {
      const found = channels.find((c) => c.channel_id === selectedChannelId);
      if (found) return found.channel_id;
    }
    if (storyChannels.length > 0) return storyChannels[0].channel_id;
    return channels[0]?.channel_id || "ch_story_tr";
  }, [channels, storyChannels, selectedChannelId]);

  const [channelId, setChannelId] = useState(defaultChannel);
  useEffect(() => {
    if (!channelId && defaultChannel) setChannelId(defaultChannel);
  }, [defaultChannel, channelId]);

  const activeChannel = useMemo(
    () => channels.find((c) => c.channel_id === channelId) || null,
    [channels, channelId]
  );

  const [sourceMode, setSourceMode] = useState("file"); // "file" | "auto"
  const [storyTitle, setStoryTitle] = useState("");
  const [rawText, setRawText] = useState("");
  const [keywords, setKeywords] = useState("");
  const [episodeCount, setEpisodeCount] = useState(3);
  const [targetDurationSec, setTargetDurationSec] = useState(60);
  const [isVertical, setIsVertical] = useState(true);
  const [bgmTrack, setBgmTrack] = useState("");
  const [bgmLevel, setBgmLevel] = useState("balanced");
  const [showSubtitles, setShowSubtitles] = useState(true);
  const [narrationStyle, setNarrationStyle] = useState("staccato_hud_ab");
  const [interactiveChoiceEnding, setInteractiveChoiceEnding] = useState(true);
  const [previousChoiceNote, setPreviousChoiceNote] = useState("");

  const [planRows, setPlanRows] = useState([]);
  const [loadingPlan, setLoadingPlan] = useState(false);
  const [parsingFile, setParsingFile] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [splitting, setSplitting] = useState(false);
  const [splitResult, setSplitResult] = useState(null);

  const [rendering, setRendering] = useState(false);
  const [executionTarget, setExecutionTarget] = useState("local"); // "local" | "vps"
  const [lastVpsSeries, setLastVpsSeries] = useState(null);
  const [pullingVps, setPullingVps] = useState(false);
  const [renderStatus, setRenderStatus] = useState(null);
  const [queuing, setQueuing] = useState(false);
  const [toast, setToast] = useState(null);

  const [outputVideos, setOutputVideos] = useState([]);
  const [loadingOutputs, setLoadingOutputs] = useState(false);

  const [storyProfile, setStoryProfile] = useState(null);
  const [voiceClones, setVoiceClones] = useState([]);
  const [blenderStatus, setBlenderStatus] = useState({
    blender_available: true,
    archetypes: [],
    environments: [],
    presentation_modes: [],
  });
  const [hostPreviewUrl, setHostPreviewUrl] = useState("");
  const [forgingHost, setForgingHost] = useState(false);
  const [previewingMascot, setPreviewingMascot] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [uploadingHost, setUploadingHost] = useState(false);
  const [showBpyEditor, setShowBpyEditor] = useState(false);

  const fileInputRef = useRef(null);
  const hostUploadRef = useRef(null);
  const pollTimerRef = useRef(null);

  useEffect(() => {
    if (activeChannel && typeof activeChannel.shorts_mode === "boolean") {
      setIsVertical(activeChannel.shorts_mode);
    }
  }, [activeChannel]);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    };
  }, []);

  const showToast = useCallback((text, type = "success") => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 4500);
  }, []);

  const fetchChannelPlan = useCallback(async (cid) => {
    if (!cid) return;
    setLoadingPlan(true);
    try {
      const res = await fetch(`/api/channels/${encodeURIComponent(cid)}/plan`);
      if (res.ok) {
        const data = await res.json();
        const rows = Array.isArray(data.plan) ? data.plan : [];
        setPlanRows(rows);
      }
    } catch (e) {
      console.warn("[StorySeriesStudio] Plan fetch error:", e);
    } finally {
      setLoadingPlan(false);
    }
  }, []);

  const fetchProducedSeries = useCallback(async () => {
    setLoadingOutputs(true);
    try {
      const res = await fetch("/api/output");
      if (res.ok) {
        const list = await res.json();
        setOutputVideos(Array.isArray(list) ? list : []);
      }
    } catch (e) {
      console.warn("[StorySeriesStudio] Output fetch error:", e);
    } finally {
      setLoadingOutputs(false);
    }
  }, []);

  const fetchStoryProfileAndClones = useCallback(async (cid) => {
    try {
      const [vcRes, stRes, profRes] = await Promise.all([
        fetch("/api/voice-clones"),
        fetch("/api/code-to-video/blender/status"),
        cid ? fetch(`/api/channels/${encodeURIComponent(cid)}/story-profile`) : Promise.resolve(null),
      ]);
      if (vcRes?.ok) {
        const vcData = await vcRes.json();
        setVoiceClones(Array.isArray(vcData.clones) ? vcData.clones : []);
      }
      if (stRes?.ok) {
        const stData = await stRes.json();
        setBlenderStatus(stData);
      }
      if (profRes && profRes.ok) {
        const pData = await profRes.json();
        const prof = pData.story_profile || null;
        setStoryProfile(prof);
        if (prof) {
          if (prof.narration_style) setNarrationStyle(prof.narration_style);
          if (typeof prof.interactive_choice_ending === "boolean") {
            setInteractiveChoiceEnding(prof.interactive_choice_ending);
          }
        }
        setHostPreviewUrl(pData.preview_url ? `${pData.preview_url}?t=${Date.now()}` : "");
      }
    } catch (err) {
      console.warn("[StorySeriesStudio] Story profile fetch error:", err);
    }
  }, []);

  useEffect(() => {
    fetchChannelPlan(channelId);
    fetchProducedSeries();
    fetchStoryProfileAndClones(channelId);
  }, [channelId, fetchChannelPlan, fetchProducedSeries, fetchStoryProfileAndClones]);

  const updateStoryField = (field, value) => {
    setStoryProfile((prev) => ({ ...(prev || {}), [field]: value }));
  };

  const updateHostField = (field, value) => {
    setStoryProfile((prev) => ({
      ...(prev || {}),
      host: { ...((prev && prev.host) || {}), [field]: value },
    }));
  };

  const updateVoiceCastField = (roleKey, cloneId) => {
    setStoryProfile((prev) => ({
      ...(prev || {}),
      voice_cast: { ...((prev && prev.voice_cast) || {}), [roleKey]: cloneId },
    }));
  };

  const handleSaveStoryProfile = async () => {
    if (!channelId || !storyProfile) return;
    setSavingProfile(true);
    try {
      const res = await fetch(`/api/channels/${encodeURIComponent(channelId)}/story-profile`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(storyProfile),
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.detail || "Profil kaydedilemedi.");
      setStoryProfile(data.story_profile);
      showToast("3D Anlatıcı & Çoklu Yerel Ses Kadrosu standardı kanala kaydedildi!");
    } catch (err) {
      showToast(err.message || "Profil kayıt hatası", "error");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleForgeHost = async () => {
    if (!channelId) return;
    setForgingHost(true);
    try {
      const res = await fetch(`/api/channels/${encodeURIComponent(channelId)}/story-host/forge`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ host: storyProfile?.host || {} }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.detail || "3D anlatıcı üretilemedi.");
      setHostPreviewUrl(data.preview_url || `/api/channels/${encodeURIComponent(channelId)}/story-host/preview?t=${Date.now()}`);
      showToast(`3D Anlatıcı (${data.forge_sec || "?"}s) Blender'da oluşturuldu ve kanala bağlandı!`);
    } catch (err) {
      showToast(err.message || "3D anlatıcı üretim hatası", "error");
    } finally {
      setForgingHost(false);
    }
  };

  const handlePreviewMascot = async () => {
    if (!channelId) return;
    setPreviewingMascot(true);
    try {
      const res = await fetch(`/api/channels/${encodeURIComponent(channelId)}/story-host/preview-mascot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ host: storyProfile?.host || {} }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.detail || "Maskot önizleme üretilemedi.");
      setHostPreviewUrl(`/api/channels/${encodeURIComponent(channelId)}/story-host/preview?t=${Date.now()}`);
      showToast(`Kanal maskotu (${data.species || "lantern_cat"}) önizlemesi güncellendi!`);
    } catch (err) {
      showToast(err.message || "Maskot önizleme hatası", "error");
    } finally {
      setPreviewingMascot(false);
    }
  };

  const handleSelectMascotSpecies = (speciesId) => {
    const catalog = blenderStatus.mascot_species?.length ? blenderStatus.mascot_species : FALLBACK_MASCOT_SPECIES;
    const preset = catalog.find((m) => m.id === speciesId);
    setStoryProfile((prev) => {
      const curHost = (prev && prev.host) || {};
      return {
        ...(prev || {}),
        host: {
          ...curHost,
          source_type: speciesId === "custom_sprite" ? "upload" : "archetype",
          species: speciesId,
          ...(preset
            ? {
                name: preset.default_name,
                fur_hex: preset.fur_hex,
                belly_hex: preset.belly_hex,
                cloak_hex: preset.cloak_hex,
                accent_hex: preset.accent_hex,
                eyewear: preset.eyewear,
                signature_prop: preset.signature_prop,
              }
            : {}),
        },
      };
    });
  };

  const handleUploadHostAsset = async (file) => {
    if (!file || !channelId) return;
    setUploadingHost(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`/api/channels/${encodeURIComponent(channelId)}/story-host/upload`, {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.detail || "3D model yüklenemedi.");
      if (data.story_profile) setStoryProfile(data.story_profile);
      if (data.preview_url) setHostPreviewUrl(`${data.preview_url}?t=${Date.now()}`);
      showToast(`${file.name} 3D karakteri kanala yüklendi & önizleme güncellendi!`);
    } catch (err) {
      showToast(err.message || "3D model yükleme hatası", "error");
    } finally {
      setUploadingHost(false);
    }
  };

  const handleChannelChange = (newCid) => {
    setChannelId(newCid);
    if (onSelectChannel) onSelectChannel(newCid);
    setSplitResult(null);
  };

  const handleFileUpload = async (file) => {
    if (!file) return;
    setParsingFile(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/code-to-video/parse-story-file", {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.detail || "Dosya okunamadı.");
      }
      if (!storyTitle.trim() && data.title) {
        setStoryTitle(data.title);
      }
      setRawText(data.text || "");
      setSplitResult(null);
      showToast(`${file.name} okundu (${data.word_count} kelime, ${data.format.toUpperCase()})`);
    } catch (err) {
      showToast(err.message || "Dosya okuma hatası", "error");
    } finally {
      setParsingFile(false);
    }
  };

  const handleGenerateTopicSeed = (planRow = null) => {
    const lang = (activeChannel?.language || "tr").toLowerCase();
    const isEn = lang.startsWith("en");
    const chosenTitle =
      planRow?.baslik ||
      planRow?.konu ||
      storyTitle.trim() ||
      (isEn ? "The Secret of the Sunken Lighthouse" : "Batık Fenerin Sırrı");

    if (!storyTitle.trim()) setStoryTitle(chosenTitle);
    if (planRow?.anahtar_kelimeler) setKeywords(planRow.anahtar_kelimeler);

    const sampleBody = isEn
      ? `Every winter, when the tide fell lower than usual, the bronze lantern atop the sunken rocks began to flicker with an amber flame nobody on shore could explain. Local fishermen swore they heard footsteps climbing the flooded spiral staircase from beneath the water.\n\n---\n\nWhen young archivist Thomas rowed out at midnight with his grandfather's iron key, the heavy oak door opened before he even touched the lock. Inside, dry parchment ledgers recorded names of ships that had not yet sailed.\n\n---\n\nOn the final spiral landing, a single candle still burned beside an open brass logbook bearing Thomas's own signature dated tomorrow night. Only then did he realize the lighthouse was not warning ships away from the rocks—it was calling someone home.`
      : `Her kış sular çekildiğinde, kıyıdaki kimsenin açıklayamadığı kehribar bir ışık eski fenerin tepesinde yeniden yanmaya başlardı. Balıkçılar geceleri suyun altındaki taş merdivenlerden ayak sesleri geldiğine yemin ederdi.\n\n---\n\nGenç arşivci Kerem, dedesinden kalan paslı anahtarla gece yarısı kayığa atlayıp kuleye ulaştığında demir kapı daha dokunmadan aralandı. İçerideki kuru parşömen defterlerde henüz denize bile açılmamış gemilerin isimleri yazılıydı.\n\n---\n\nEn üst kattaki bakır masada tek bir mum titriyor, açık sayfanın en altında ise yarın geceye tarihlenmiş kendi el yazısı duruyordu. Fener gemileri kayalıklardan korumak için değil, seçilmiş tek bir kişiyi geri çağırmak için yanıyordu.`;

    setRawText(
      planRow?.konu && planRow.konu.length > 80
        ? planRow.konu
        : `${chosenTitle}\n\n${sampleBody}`
    );
    setSplitResult(null);
    showToast("Otomatik hikaye taslağı dolduruldu — dilerseniz düzenleyip bölümlere ayırın.");
  };

  const handleSplitStory = async () => {
    if (!rawText.trim()) {
      showToast("Lütfen önce bir hikaye dosyası seçin veya hikaye metni girin.", "error");
      return;
    }
    setSplitting(true);
    try {
      const res = await fetch("/api/code-to-video/split-story", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_id: channelId,
          title: storyTitle.trim() || "Gizemli Hikaye",
          raw_text: rawText,
          episode_count: Number(episodeCount) ?? 3,
          target_duration_sec: Number(targetDurationSec) || 60,
          language: activeChannel?.language || "tr",
          keywords,
          narration_style: narrationStyle,
          interactive_choice_ending: interactiveChoiceEnding,
          previous_choice_note: previousChoiceNote.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.detail || "Bölümlere ayırma başarısız oldu.");
      }
      setSplitResult(data);
      showToast(`Hikaye ${data.total_episodes} bölüme ayrıldı (${data.split_mode}).`);
    } catch (err) {
      showToast(err.message || "Bölümleme hatası", "error");
    } finally {
      setSplitting(false);
    }
  };

  const updateEpisodeField = (idx, field, value) => {
    setSplitResult((prev) => {
      if (!prev) return prev;
      const nextEps = prev.episodes.map((ep, i) => (i === idx ? { ...ep, [field]: value } : ep));
      return { ...prev, episodes: nextEps };
    });
  };

  const handleRenderBackendSeries = async () => {
    if (!splitResult || !splitResult.episodes?.length) return;
    setRendering(true);
    setRenderStatus({
      status: "running",
      progress: 5,
      message: executionTarget === "vps" ? "Oracle VPS 7/24 kuyruğuna gönderiliyor..." : "Seri üretimi başlatılıyor...",
    });

    try {
      const targetSeriesFolder = splitResult.series_folder;
      const res = await fetch("/api/code-to-video/story-series/render-backend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_id: channelId,
          series_folder: targetSeriesFolder,
          series_title: splitResult.series_title,
          art_bible: splitResult.art_bible,
          language: splitResult.language || activeChannel?.language || "tr",
          is_vertical: isVertical,
          bgm_track: bgmTrack || null,
          bgm_level: bgmLevel,
          show_subtitles: showSubtitles,
          style_preset: "storybook_noir",
          media_mode: storyProfile?.visual_engine === "web" ? "web" : "auto",
          visual_engine: storyProfile?.visual_engine || "egghead_toon_story",
          presentation_mode: storyProfile?.presentation_mode || "dramatic_reenactment",
          narration_style: narrationStyle,
          interactive_choice_ending: interactiveChoiceEnding,
          previous_choice_note: previousChoiceNote.trim(),
          target_duration_sec: Number(targetDurationSec) || 60,
          execution_target: executionTarget,
          episodes: splitResult.episodes,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.success || !data.exec_id) {
        throw new Error(data.detail || "Backend seri üretimi başlatılamadı.");
      }

      const execId = data.exec_id;
      const isVps = data.execution_target === "vps" || executionTarget === "vps";
      if (isVps) {
        setLastVpsSeries({ channel_id: channelId, series_folder: targetSeriesFolder, job_id: execId });
      }
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      pollTimerRef.current = setInterval(async () => {
        try {
          const pollUrl = isVps
            ? `/api/code-to-video/story-series/vps-status/${encodeURIComponent(execId)}?channel_id=${encodeURIComponent(channelId)}&series_folder=${encodeURIComponent(targetSeriesFolder)}`
            : `/api/code-to-video/status/${encodeURIComponent(execId)}`;
          const sRes = await fetch(pollUrl);
          if (!sRes.ok) return;
          const st = await sRes.json();
          setRenderStatus(st);
          if (st.status === "success" || st.status === "completed") {
            clearInterval(pollTimerRef.current);
            setRendering(false);
            showToast(
              isVps
                ? `Tüm seri (${splitResult.total_episodes} bölüm) Oracle VPS üzerinde tamamlandı!`
                : `Tüm seri (${splitResult.total_episodes} bölüm) yuklenecek/ klasörüne üretildi!`
            );
            if (!isVps) fetchProducedSeries();
          } else if (st.status === "failed") {
            clearInterval(pollTimerRef.current);
            setRendering(false);
            showToast(st.message || "Seri üretimi başarısız oldu.", "error");
          }
        } catch (_) {}
      }, isVps ? 4000 : 2000);
    } catch (err) {
      setRendering(false);
      setRenderStatus({ status: "failed", progress: 0, message: err.message });
      showToast(err.message, "error");
    }
  };

  const handlePullVpsOutputs = async () => {
    const target = lastVpsSeries || (splitResult ? { channel_id: channelId, series_folder: splitResult.series_folder } : null);
    if (!target) return;
    setPullingVps(true);
    try {
      const res = await fetch("/api/code-to-video/story-series/vps-pull", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel_id: target.channel_id, series_folder: target.series_folder }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.detail || "VPS çıktıları çekilemedi.");
      showToast(`Oracle VPS üzerinden ${data.episodes_count} bölüm yerel yuklenecek/ klasörüne indirildi!`);
      fetchProducedSeries();
    } catch (err) {
      showToast(err.message || "VPS indirme hatası", "error");
    } finally {
      setPullingVps(false);
    }
  };

  const handleQueueForGemini = async () => {
    if (!splitResult || !splitResult.episodes?.length) return;
    setQueuing(true);
    try {
      const res = await fetch("/api/code-to-video/story-series/queue", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_id: channelId,
          series_folder: splitResult.series_folder,
          series_title: splitResult.series_title,
          art_bible: splitResult.art_bible,
          language: splitResult.language || activeChannel?.language || "tr",
          is_vertical: isVertical,
          bgm_track: bgmTrack || null,
          bgm_level: bgmLevel,
          show_subtitles: showSubtitles,
          style_preset: "storybook_noir",
          narration_style: narrationStyle,
          interactive_choice_ending: interactiveChoiceEnding,
          previous_choice_note: previousChoiceNote.trim(),
          target_duration_sec: Number(targetDurationSec) || 60,
          episodes: splitResult.episodes,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.detail || "Kuyruğa eklenemedi.");
      }
      showToast(
        `Seri Gemini Kodla Video kuyruğuna eklendi (ID: ${data.job?.job_id}). Gemini eklentisinden 1 tıkla 4x AI görselli üretebilirsiniz!`
      );
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setQueuing(false);
    }
  };

  // Group produced series videos for this channel
  const channelSeriesGroups = useMemo(() => {
    const relevant = outputVideos.filter(
      (v) =>
        !v.archived &&
        (v.channel_id === channelId || (v.folder || "").startsWith(`${channelId}/`)) &&
        (v.parent_folder || v.series_folder || (v.folder || "").includes("bolum_"))
    );
    const map = {};
    for (const v of relevant) {
      const grpKey = v.parent_folder || v.series_folder || v.folder;
      if (!map[grpKey]) {
        map[grpKey] = {
          key: grpKey,
          title: v.series_title || grpKey,
          episodes: [],
        };
      }
      map[grpKey].episodes.push(v);
    }
    return Object.values(map).map((g) => ({
      ...g,
      episodes: g.episodes.sort((a, b) => (a.episode_number || 0) - (b.episode_number || 0)),
    }));
  }, [outputVideos, channelId]);

  const wordCount = useMemo(
    () => (rawText.trim() ? rawText.trim().split(/\s+/).length : 0),
    [rawText]
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {toast && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: 10,
            border: `1px solid ${toast.type === "error" ? "rgba(244,63,94,0.45)" : "rgba(16,185,129,0.45)"}`,
            background: toast.type === "error" ? "rgba(244,63,94,0.12)" : "rgba(16,185,129,0.12)",
            color: toast.type === "error" ? "#fda4af" : "#6ee7b7",
            display: "flex",
            alignItems: "center",
            gap: 10,
            fontWeight: 600,
            fontSize: 13,
          }}
        >
          {toast.type === "error" ? <AlertCircle size={17} /> : <CheckCircle2 size={17} />}
          <span>{toast.text}</span>
        </div>
      )}

      {/* Üst Kanal & Ayar Çubuğu */}
      <div className="card" style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <BookOpen size={20} style={{ color: "#f59e0b" }} />
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700, color: "var(--text-primary)" }}>
                  Hikaye &amp; Masal Çok Bölümlü Seri Motoru
                </h2>
                {activeChannel?.youtube_handle && (
                  <span style={{ fontSize: 11.5, fontWeight: 700, padding: "2px 9px", borderRadius: 999, background: "rgba(245, 158, 11, 0.16)", border: "1px solid rgba(245, 158, 11, 0.45)", color: "#fcd34d" }}>
                    {activeChannel.youtube_handle}
                  </span>
                )}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                Yerel .txt / .rtf (TextEdit) / .docx dosyanızı veya otomatik konuyu 1–10 bölüme ayırıp <code>yuklenecek/&lt;seri&gt;/bolum_1..N/</code> olarak üretin.
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              onClick={() => setSourceMode("file")}
              style={{
                padding: "8px 14px",
                borderRadius: 8,
                fontSize: 12.5,
                fontWeight: 600,
                cursor: "pointer",
                border: "1px solid var(--border-default)",
                background: sourceMode === "file" ? "rgba(99,102,241,0.2)" : "var(--bg-secondary)",
                color: sourceMode === "file" ? "#a5b4fc" : "var(--text-secondary)",
                display: "flex",
                alignItems: "center",
                gap: 6,
              }}
            >
              <Upload size={14} /> Yerel Dosya (.txt / .rtf)
            </button>
            <button
              type="button"
              onClick={() => setSourceMode("auto")}
              style={{
                padding: "8px 14px",
                borderRadius: 8,
                fontSize: 12.5,
                fontWeight: 600,
                cursor: "pointer",
                border: "1px solid var(--border-default)",
                background: sourceMode === "auto" ? "rgba(245,158,11,0.2)" : "var(--bg-secondary)",
                color: sourceMode === "auto" ? "#fcd34d" : "var(--text-secondary)",
                display: "flex",
                alignItems: "center",
                gap: 6,
              }}
            >
              <Sparkles size={14} /> Otomatik Konu / Plan
            </button>
          </div>
        </div>

        {/* Kanal, Format, BGM ve Bölüm Sayısı Grid */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 12 }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>Hedef Kanal</span>
            <select
              value={channelId}
              onChange={(e) => handleChannelChange(e.target.value)}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
                borderRadius: 8,
                padding: "8px 10px",
                fontSize: 13,
              }}
            >
              {storyChannels.length > 0 && (
                <optgroup label="Hikaye & Masal Kanalları">
                  {storyChannels.map((c) => (
                    <option key={c.channel_id} value={c.channel_id}>
                      📖 {c.name} {c.youtube_handle ? `(${c.youtube_handle})` : `(${(c.language || "tr").toUpperCase()})`}
                    </option>
                  ))}
                </optgroup>
              )}
              <optgroup label="Tüm Kanallar">
                {channels.map((c) => (
                  <option key={c.channel_id} value={c.channel_id}>
                    {c.name} ({c.topic_category})
                  </option>
                ))}
              </optgroup>
            </select>
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>Bölüm Sayısı (Oto veya 1–10)</span>
            <select
              value={episodeCount}
              onChange={(e) => setEpisodeCount(Number(e.target.value))}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
                borderRadius: 8,
                padding: "8px 10px",
                fontSize: 13,
                fontWeight: 700,
              }}
            >
              <option value={0}>✨ Otomatik (Süreye Göre)</option>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
                <option key={n} value={n}>
                  {n} Bölüm
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>⏱️ Hedef Süre / Bölüm (Maks 3 dk)</span>
            <select
              value={targetDurationSec}
              onChange={(e) => setTargetDurationSec(Number(e.target.value))}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
                borderRadius: 8,
                padding: "8px 10px",
                fontSize: 13,
                fontWeight: 700,
              }}
            >
              <option value={30}>⚡ 30 Saniye (~65 kelime)</option>
              <option value={45}>🎯 45 Saniye (~95 kelime)</option>
              <option value={60}>🎬 1 Dakika / 60 sn (~125 kelime)</option>
              <option value={90}>📽️ 1.5 Dakika / 90 sn (~190 kelime)</option>
              <option value={120}>🎞️ 2 Dakika / 120 sn (~250 kelime)</option>
              <option value={180}>🎥 3 Dakika / 180 sn (~380 kelime)</option>
            </select>
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>Video Formatı</span>
            <select
              value={isVertical ? "9:16" : "16:9"}
              onChange={(e) => setIsVertical(e.target.value === "9:16")}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
                borderRadius: 8,
                padding: "8px 10px",
                fontSize: 13,
              }}
            >
              <option value="9:16">📱 9:16 Dikey Shorts</option>
              <option value="16:9">🖥️ 16:9 Yatay (+ Otomatik Kapak)</option>
            </select>
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 12, color: "var(--text-secondary)" }}>
            <span style={{ display: "flex", alignItems: "center", gap: 4 }}>
              <Music size={12} /> Arka Plan Müziği &amp; Ducking
            </span>
            <select
              value={bgmLevel}
              onChange={(e) => setBgmLevel(e.target.value)}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
                borderRadius: 8,
                padding: "8px 10px",
                fontSize: 13,
              }}
            >
              <option value="balanced">Dengeli (-20 dB + Ducking)</option>
              <option value="subtle">Çok Kısık (-25 dB)</option>
              <option value="off">Kapalı (Yalnız Ses)</option>
            </select>
          </label>
        </div>

        {/* 3D Anlatıcı Karakter & Çoklu Yerel Ses Klonu Standardı */}
        {storyProfile && (
          <div
            style={{
              borderRadius: 12,
              border: "1px solid rgba(245, 158, 11, 0.35)",
              background: "linear-gradient(135deg, rgba(15, 23, 42, 0.85), rgba(30, 27, 46, 0.65))",
              padding: 16,
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 700, color: "#fbbf24" }}>
                  🐾 Kanal Maskot Sunucusu &amp; Çoklu Yerel Ses Kadrosu Stüdyosu
                </div>
                <div style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                  @CourtRat Tarzı Sahne İçi Maskot Sunucu • Açılan her kanala benzersiz maskot • Openverse Dinamik BGM + Oto Atıf • Sıfır Edge-TTS
                </div>
              </div>
              <button
                type="button"
                disabled={savingProfile}
                onClick={handleSaveStoryProfile}
                style={{
                  padding: "7px 14px",
                  borderRadius: 8,
                  border: "none",
                  background: "linear-gradient(135deg, #f59e0b, #d97706)",
                  color: "#fff",
                  fontWeight: 700,
                  fontSize: 12,
                  cursor: savingProfile ? "not-allowed" : "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                {savingProfile ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
                <span>Kanal Standardını Kaydet</span>
              </button>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "minmax(150px, 170px) repeat(auto-fit, minmax(220px, 1fr))", gap: 14, alignItems: "start" }}>
              {/* Önizleme Kartı + Forge & Upload */}
              <div style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "center" }}>
                <div
                  style={{
                    width: 148,
                    height: 148,
                    borderRadius: 14,
                    overflow: "hidden",
                    border: "1.5px solid rgba(251, 191, 36, 0.45)",
                    background: "#090b10",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  {hostPreviewUrl ? (
                    <img
                      src={hostPreviewUrl}
                      alt="3D Kanal Anlatıcısı"
                      style={{ width: "100%", height: "100%", objectFit: "cover" }}
                    />
                  ) : (
                    <span style={{ fontSize: 11.5, color: "var(--text-muted)", textAlign: "center", padding: 10 }}>
                      Henüz 3D Önizleme Üretilmedi
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  disabled={previewingMascot}
                  onClick={handlePreviewMascot}
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: 7,
                    border: "1px solid rgba(16, 185, 129, 0.5)",
                    background: "rgba(16, 185, 129, 0.16)",
                    color: "#34d399",
                    fontSize: 11.5,
                    fontWeight: 700,
                    cursor: previewingMascot ? "not-allowed" : "pointer",
                  }}
                >
                  {previewingMascot ? "Önizleme Çiziliyor..." : "✨ Maskotu Önizle (~1 sn)"}
                </button>
                <button
                  type="button"
                  disabled={forgingHost}
                  onClick={handleForgeHost}
                  style={{
                    width: "100%",
                    padding: "5px 8px",
                    borderRadius: 7,
                    border: "1px solid rgba(56, 189, 248, 0.35)",
                    background: "rgba(56, 189, 248, 0.10)",
                    color: "#38bdf8",
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: forgingHost ? "not-allowed" : "pointer",
                  }}
                >
                  {forgingHost ? "Blender Üretiyor..." : "🔨 Blender 3D Üret"}
                </button>
                <input
                  ref={hostUploadRef}
                  type="file"
                  accept=".png,.webp,.glb,.gltf,.blend"
                  style={{ display: "none" }}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleUploadHostAsset(f);
                  }}
                />
                <button
                  type="button"
                  disabled={uploadingHost}
                  onClick={() => hostUploadRef.current?.click()}
                  style={{
                    width: "100%",
                    padding: "5px 8px",
                    borderRadius: 7,
                    border: "1px solid var(--border-default)",
                    background: "var(--bg-primary)",
                    color: "var(--text-secondary)",
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: uploadingHost ? "not-allowed" : "pointer",
                  }}
                >
                  {uploadingHost ? "Yükleniyor..." : "📦 .png / .webp / .glb Yükle"}
                </button>
              </div>

              {/* Görsel Motor, Maskot Türü, Sunum Modu, Gözlük, Obje ve Renkler */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 9 }}>
                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <span>🐾 Kanal Maskotu</span>
                  <select
                    value={storyProfile.host?.species || "lantern_cat"}
                    onChange={(e) => handleSelectMascotSpecies(e.target.value)}
                    style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 8px", fontSize: 12, fontWeight: 700 }}
                  >
                    {(blenderStatus.mascot_species?.length ? blenderStatus.mascot_species : FALLBACK_MASCOT_SPECIES).map((sp) => (
                      <option key={sp.id} value={sp.id}>{sp.label}</option>
                    ))}
                  </select>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <span>Görsel Üretim Motoru</span>
                  <select
                    value={storyProfile.visual_engine || "egghead_toon_story"}
                    onChange={(e) => updateStoryField("visual_engine", e.target.value)}
                    style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 8px", fontSize: 12 }}
                  >
                    <option value="egghead_toon_story">🎬 Hollywood 3D Toon (Maskot + Yumurta-Kafa)</option>
                    <option value="blender_3d_code">🎭 Saf Blender 3D Kod</option>
                    <option value="hybrid_25d_blender">🎨 Hızlı 2.5D (SDXL-Turbo + Blender)</option>
                    <option value="web">🌐 Klasik Web Fotoğraf</option>
                  </select>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <span>Sunucu Ekrandaki Modu</span>
                  <select
                    value={storyProfile.presentation_mode || "in_scene_guide"}
                    onChange={(e) => updateStoryField("presentation_mode", e.target.value)}
                    style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 8px", fontSize: 12 }}
                  >
                    {(blenderStatus.presentation_modes?.length ? blenderStatus.presentation_modes : [
                      { id: "dramatic_reenactment", label: "Olay Canlandırma + Köşe PiP Sunucu (Önerilen)" },
                      { id: "in_scene_guide", label: "Sahne İçi Maskot Sunucu (@CourtRat Tarzı)" },
                      { id: "host_bookends", label: "Açılış / Kapanış Stüdyo Sunucu" },
                      { id: "corner_pip", label: "Köşe PiP Sürekli Küçük Çerçeve" },
                    ]).map((m) => (
                      <option key={m.id} value={m.id}>{m.label}</option>
                    ))}
                  </select>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <span>⚡ Varsayılan Anlatım Stili (125 WPM)</span>
                  <select
                    value={storyProfile.narration_style || narrationStyle}
                    onChange={(e) => {
                      updateStoryField("narration_style", e.target.value);
                      setNarrationStyle(e.target.value);
                    }}
                    style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 8px", fontSize: 12, fontWeight: 700 }}
                  >
                    {(blenderStatus.narration_styles?.length ? blenderStatus.narration_styles : [
                      { id: "staccato_hud_ab", label: "Staccato & Canlı HUD (@maveratropi Stili)" },
                      { id: "sen_deneyi", label: "2. Tekil Şahıs & Geri Sayım (@merakettiler)" },
                      { id: "hibrit_viral", label: "Hibrit Viral Masal" },
                      { id: "classic_storybook", label: "Klasik Edebi Masal" },
                    ]).map((ns) => (
                      <option key={ns.id} value={ns.id}>{ns.label}</option>
                    ))}
                  </select>
                </label>

                <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 11.5, color: "#fde68a", fontWeight: 700, cursor: "pointer", paddingTop: 18 }}>
                  <input
                    type="checkbox"
                    checked={storyProfile.interactive_choice_ending !== false}
                    onChange={(e) => {
                      updateStoryField("interactive_choice_ending", e.target.checked);
                      setInteractiveChoiceEnding(e.target.checked);
                    }}
                  />
                  <span>Bölüm Sonu A/B Seçenek Kartı Varsayılanı</span>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <span>🧐 Gözlük / Monokl &amp; İmza Obje</span>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
                    <select
                      value={storyProfile.host?.eyewear || "monocle"}
                      onChange={(e) => updateHostField("eyewear", e.target.value)}
                      style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 6px", fontSize: 11.5 }}
                    >
                      <option value="monocle">🧐 Monokl</option>
                      <option value="vintage_tinted">🕶️ Vintage Koyu Gözlük</option>
                      <option value="round">👓 Yuvarlak Gözlük</option>
                      <option value="none">Gözlüksüz</option>
                    </select>
                    <select
                      value={storyProfile.host?.signature_prop || "lantern"}
                      onChange={(e) => updateHostField("signature_prop", e.target.value)}
                      style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 6px", fontSize: 11.5 }}
                    >
                      <option value="lantern">🏮 Fener</option>
                      <option value="tespih">📿 Kehribar Tespih</option>
                      <option value="tea_glass">🫖 İnce Belli Çay</option>
                      <option value="pointer">🪄 İşaret Çubuğu</option>
                      <option value="book">📖 Kitap</option>
                      <option value="wand">✨ Asa</option>
                      <option value="scroll">📜 Parşömen</option>
                      <option value="magnifying_glass">🔍 Büyüteç</option>
                      <option value="quill">🪶 Tüy Kalem</option>
                    </select>
                  </div>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <span>Stüdyo Arka Planı (Önizleme)</span>
                  <select
                    value={storyProfile.host?.studio_env || "fireplace_library"}
                    onChange={(e) => updateHostField("studio_env", e.target.value)}
                    style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 7, padding: "6px 8px", fontSize: 12 }}
                  >
                    {(blenderStatus.environments?.length ? blenderStatus.environments : [
                      { id: "fireplace_library", label: "Şömineli Eski Kütüphane" },
                      { id: "cobblestone_alley", label: "Sisli Taş Sokak" },
                      { id: "dark_forest", label: "Ay Işıklı Karanlık Orman" },
                      { id: "ancient_vault", label: "Yeraltı Taş Mahzeni" },
                      { id: "stormy_lighthouse", label: "Fırtınalı Deniz Feneri" },
                    ]).map((env) => (
                      <option key={env.id} value={env.id}>{env.label}</option>
                    ))}
                  </select>
                </label>

                <div style={{ gridColumn: "1 / -1", display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", fontSize: 11.5, color: "var(--text-secondary)" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
                    <span>Kürk:</span>
                    <input type="color" value={storyProfile.host?.fur_hex || "#d98842"} onChange={(e) => updateHostField("fur_hex", e.target.value)} />
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
                    <span>Pelerin:</span>
                    <input type="color" value={storyProfile.host?.cloak_hex || "#1c2a48"} onChange={(e) => updateHostField("cloak_hex", e.target.value)} />
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
                    <span>Vurgu:</span>
                    <input type="color" value={storyProfile.host?.accent_hex || "#f59e0b"} onChange={(e) => updateHostField("accent_hex", e.target.value)} />
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
                    <span>Göz Işığı:</span>
                    <input type="color" value={storyProfile.host?.eye_glow_hex || "#fbbf24"} onChange={(e) => updateHostField("eye_glow_hex", e.target.value)} />
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowBpyEditor((s) => !s)}
                    style={{
                      marginLeft: "auto",
                      padding: "4px 9px",
                      borderRadius: 6,
                      border: "1px solid var(--border-default)",
                      background: "var(--bg-primary)",
                      color: "var(--text-secondary)",
                      fontSize: 11,
                      cursor: "pointer",
                    }}
                  >
                    {showBpyEditor ? "bpy Kodunu Gizle" : "⚙️ Özel Gemini bpy Kodu"}
                  </button>
                </div>

                {showBpyEditor && (
                  <textarea
                    rows={4}
                    style={{
                      gridColumn: "1 / -1",
                      background: "#020617",
                      color: "#e2e8f0",
                      border: "1px solid #334155",
                      borderRadius: 7,
                      padding: 8,
                      fontSize: 11,
                      fontFamily: "monospace",
                    }}
                    placeholder="# Opsiyonel AST-korumalı Blender Python (bpy) karakter/sahne kodu..."
                    value={storyProfile.host?.custom_bpy_code || ""}
                    onChange={(e) => {
                      updateHostField("source_type", e.target.value.trim() ? "gemini_bpy" : "archetype");
                      updateHostField("custom_bpy_code", e.target.value);
                    }}
                  />
                )}
              </div>

              {/* 6-Rol Çoklu Yerel Ses Klonu Kadrosu */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                {[
                  { key: "narrator", label: "🎙️ Sunucu (Anlatıcı)", badge: "#fbbf24" },
                  { key: "male_1", label: "🗣️ Erkek Karakter 1", badge: "#38bdf8" },
                  { key: "male_2", label: "🗣️ Erkek Karakter 2", badge: "#34d399" },
                  { key: "female_1", label: "🗣️ Kadın Karakter 1", badge: "#f472b6" },
                  { key: "female_2", label: "🗣️ Kadın Karakter 2", badge: "#c084fc" },
                  { key: "elder_mystery", label: "🧙 Bilge / Gizemli", badge: "#fb7185" },
                ].map((role) => (
                  <label key={role.key} style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11, color: "var(--text-secondary)" }}>
                    <span style={{ display: "flex", alignItems: "center", gap: 5, fontWeight: 600 }}>
                      <span style={{ width: 8, height: 8, borderRadius: 99, background: role.badge }} />
                      {role.label}
                    </span>
                    <select
                      value={storyProfile.voice_cast?.[role.key] || ""}
                      onChange={(e) => updateVoiceCastField(role.key, e.target.value)}
                      style={{ background: "var(--bg-primary)", border: "1px solid var(--border-default)", color: "var(--text-primary)", borderRadius: 6, padding: "5px 7px", fontSize: 11.5 }}
                    >
                      <option value="">-- Yerel Klon Seç --</option>
                      {voiceClones.map((vc) => (
                        <option key={vc.id} value={vc.id}>
                          {vc.name} ({vc.id.replace("vc_", "")})
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Kaynak Alanı: Dosya Yükle veya Plan/Otomatik */}
        {sourceMode === "file" ? (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer?.files?.[0];
              if (f) handleFileUpload(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            style={{
              border: `1.5px dashed ${dragOver ? "#6366f1" : "rgba(255,255,255,0.16)"}`,
              background: dragOver ? "rgba(99,102,241,0.08)" : "rgba(9,11,16,0.5)",
              borderRadius: 10,
              padding: "18px 20px",
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              flexWrap: "wrap",
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt,.rtf,.md,.docx"
              style={{ display: "none" }}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFileUpload(f);
              }}
            />
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              {parsingFile ? <Loader2 size={20} className="animate-spin" /> : <FileText size={20} style={{ color: "#38bdf8" }} />}
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--text-primary)" }}>
                  TextEdit (.rtf), .txt, .md veya .docx hikaye dosyasını seçin ya da sürükleyin
                </div>
                <div style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                  Dosyada <code>---</code> veya <code>Bölüm 1</code> ayırıcıları varsa korunur; yoksa gerilimli noktalardan akıllı ayrılır.
                </div>
              </div>
            </div>
            <span style={{ fontSize: 12, fontWeight: 600, color: "#38bdf8" }}>Dosya Seç &rarr;</span>
          </div>
        ) : (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", padding: 12, borderRadius: 10, background: "rgba(9,11,16,0.45)", border: "1px solid var(--border-subtle)" }}>
            <button
              type="button"
              onClick={() => handleGenerateTopicSeed(null)}
              style={{
                padding: "8px 14px",
                borderRadius: 8,
                border: "none",
                background: "linear-gradient(135deg, #f59e0b, #d97706)",
                color: "#fff",
                fontWeight: 700,
                fontSize: 12.5,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 6,
              }}
            >
              <Sparkles size={14} /> Otomatik Çok Bölümlü Hikaye Taslağı Üret
            </button>
            {loadingPlan ? (
              <span style={{ fontSize: 12, color: "var(--text-muted)" }}>İçerik planı yükleniyor...</span>
            ) : (
              planRows
                .filter((r) => String(r.uretildi || "").toLowerCase() !== "evet")
                .slice(0, 4)
                .map((row) => (
                  <button
                    key={row.id}
                    type="button"
                    onClick={() => handleGenerateTopicSeed(row)}
                    style={{
                      padding: "6px 10px",
                      borderRadius: 7,
                      border: "1px solid var(--border-default)",
                      background: "var(--bg-primary)",
                      color: "var(--text-secondary)",
                      fontSize: 11.5,
                      cursor: "pointer",
                    }}
                  >
                    #{row.id}: {(row.baslik || row.konu || "").slice(0, 38)}
                  </button>
                ))
            )}
          </div>
        )}

        {/* Seri Başlığı & Ham Metin Editörü */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 180px", gap: 10 }}>
          <input
            type="text"
            value={storyTitle}
            onChange={(e) => setStoryTitle(e.target.value)}
            placeholder="Seri Başlığı (ör. Kadim Fenerin Sırrı)"
            style={{
              background: "var(--bg-primary)",
              border: "1px solid var(--border-default)",
              color: "var(--text-primary)",
              borderRadius: 8,
              padding: "9px 12px",
              fontSize: 13,
            }}
          />
          <input
            type="text"
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
            placeholder="Ek SEO Etiketleri (virgülle ayırın, opsiyonel)"
            style={{
              background: "var(--bg-primary)",
              border: "1px solid var(--border-default)",
              color: "var(--text-primary)",
              borderRadius: 8,
              padding: "9px 12px",
              fontSize: 13,
            }}
          />
          <select
            value={bgmTrack}
            onChange={(e) => setBgmTrack(e.target.value)}
            style={{
              background: "var(--bg-primary)",
              border: "1px solid var(--border-default)",
              color: "var(--text-primary)",
              borderRadius: 8,
              padding: "9px 10px",
              fontSize: 12.5,
            }}
          >
            {STORY_STYLE_BGM_OPTIONS.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
        </div>

        {/* V2.4 Viral Staccato Anlatım + Seçenekli / Seçeneksiz Bölüm Kontrolü */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, alignItems: "center" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#fde68a", fontWeight: 600, cursor: "pointer", padding: "8px 11px", borderRadius: 8, border: "1px solid rgba(245,158,11,0.3)", background: "rgba(15,23,42,0.55)" }}>
            <input
              type="checkbox"
              checked={interactiveChoiceEnding}
              onChange={(e) => setInteractiveChoiceEnding(e.target.checked)}
            />
            <span>Bölüm Sonu A/B Seçenek ("Yorumlara A/B" — Kapalıysa Seçeneksiz Üret)</span>
          </label>
          <input
            type="text"
            value={previousChoiceNote}
            onChange={(e) => setPreviousChoiceNote(e.target.value)}
            placeholder="Önceki Bölüm Seçimi / Devam Notu (Opsiyonel — boşsa seçeneksiz devam)"
            style={{
              background: "var(--bg-primary)",
              border: "1px solid var(--border-default)",
              color: "var(--text-primary)",
              borderRadius: 8,
              padding: "8px 11px",
              fontSize: 12,
            }}
          />
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, color: "var(--text-muted)" }}>
            <span>Hikaye Metni ({wordCount} kelime)</span>
            <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer", color: "var(--text-secondary)" }}>
              <input
                type="checkbox"
                checked={showSubtitles}
                onChange={(e) => setShowSubtitles(e.target.checked)}
              />
              <MessageSquare size={13} /> Kelime-Kelime Senkron Altyazılar (Whisper)
            </label>
          </div>
          <textarea
            rows={7}
            value={rawText}
            onChange={(e) => setRawText(e.target.value)}
            placeholder="Hikayenizi buraya yapıştırın veya yukarıdan .rtf / .txt dosyası seçin..."
            style={{
              width: "100%",
              background: "var(--bg-primary)",
              border: "1px solid var(--border-default)",
              color: "var(--text-primary)",
              borderRadius: 8,
              padding: "10px 12px",
              fontSize: 13,
              lineHeight: 1.55,
              resize: "vertical",
            }}
          />
        </div>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
          <button
            type="button"
            disabled={splitting || !rawText.trim()}
            onClick={handleSplitStory}
            style={{
              padding: "10px 18px",
              borderRadius: 9,
              border: "none",
              background: "var(--accent-primary)",
              color: "#fff",
              fontWeight: 700,
              fontSize: 13,
              cursor: splitting || !rawText.trim() ? "not-allowed" : "pointer",
              opacity: splitting || !rawText.trim() ? 0.5 : 1,
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            {splitting ? <Loader2 size={16} className="animate-spin" /> : <Scissors size={16} />}
            <span>{episodeCount > 0 ? `${episodeCount} Bölüme Ayır` : "Otomatik Bölüme Ayır"} &amp; SEO Önizle</span>
          </button>
        </div>
      </div>

      {/* Bölümler Önizleme & Üretim Kartları */}
      {splitResult && (
        <div className="card" style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Layers size={18} style={{ color: "#10b981" }} />
                <strong style={{ fontSize: 16, color: "var(--text-primary)" }}>
                  {splitResult.series_title} ({splitResult.total_episodes} Bölüm)
                </strong>
                <span style={{ fontSize: 11, padding: "2px 8px", borderRadius: 6, background: "rgba(99,102,241,0.18)", color: "#a5b4fc" }}>
                  {splitResult.split_mode}
                </span>
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 3 }}>
                Teslimat Klasörü: <code>output/{channelId}/yuklenecek/{splitResult.series_folder}/bolum_1..{splitResult.total_episodes}/</code>
              </div>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
              <div
                style={{
                  display: "inline-flex",
                  borderRadius: 8,
                  border: "1px solid var(--border-default)",
                  background: "var(--bg-primary)",
                  padding: 3,
                  gap: 3,
                }}
              >
                {[
                  { id: "local", label: "💻 Yerel Mac" },
                  { id: "vps", label: "☁️ Oracle VPS (7/24)" },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={rendering}
                    onClick={() => setExecutionTarget(opt.id)}
                    style={{
                      padding: "6px 10px",
                      borderRadius: 6,
                      border: "none",
                      fontSize: 11.5,
                      fontWeight: 700,
                      cursor: rendering ? "not-allowed" : "pointer",
                      background: executionTarget === opt.id ? (opt.id === "vps" ? "rgba(56,189,248,0.22)" : "rgba(16,185,129,0.22)") : "transparent",
                      color: executionTarget === opt.id ? (opt.id === "vps" ? "#7dd3fc" : "#6ee7b7") : "var(--text-secondary)",
                    }}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                disabled={rendering}
                onClick={handleRenderBackendSeries}
                style={{
                  padding: "9px 16px",
                  borderRadius: 8,
                  border: "none",
                  background: executionTarget === "vps"
                    ? "linear-gradient(135deg, #0284c7, #2563eb)"
                    : "linear-gradient(135deg, #10b981, #059669)",
                  color: "#fff",
                  fontWeight: 700,
                  fontSize: 12.5,
                  cursor: rendering ? "not-allowed" : "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                {rendering ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
                <span>
                  {executionTarget === "vps"
                    ? `Oracle VPS'te Üret (1→${splitResult.total_episodes})`
                    : `Backend'de Tüm Bölümleri Üret (1→${splitResult.total_episodes})`}
                </span>
              </button>

              {lastVpsSeries && (
                <button
                  type="button"
                  disabled={pullingVps}
                  onClick={handlePullVpsOutputs}
                  style={{
                    padding: "9px 13px",
                    borderRadius: 8,
                    border: "1px solid rgba(56,189,248,0.45)",
                    background: "rgba(56,189,248,0.14)",
                    color: "#7dd3fc",
                    fontWeight: 700,
                    fontSize: 12,
                    cursor: pullingVps ? "not-allowed" : "pointer",
                  }}
                >
                  {pullingVps ? "Çekiliyor..." : "⬇️ VPS Çıktılarını Mac'e Çek"}
                </button>
              )}

              <button
                type="button"
                disabled={queuing}
                onClick={handleQueueForGemini}
                style={{
                  padding: "9px 16px",
                  borderRadius: 8,
                  border: "1px solid rgba(245,158,11,0.45)",
                  background: "rgba(245,158,11,0.14)",
                  color: "#fcd34d",
                  fontWeight: 700,
                  fontSize: 12.5,
                  cursor: queuing ? "not-allowed" : "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                {queuing ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
                <span>Gemini Kodla Video Kuyruğuna Gönder</span>
              </button>
            </div>
          </div>

          {renderStatus && (
            <div style={{ padding: 12, borderRadius: 8, background: "var(--bg-primary)", border: "1px solid var(--border-default)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 6 }}>
                <span style={{ color: "var(--text-primary)", fontWeight: 600 }}>{renderStatus.message}</span>
                <span style={{ color: "#38bdf8", fontWeight: 700 }}>{renderStatus.progress || 0}%</span>
              </div>
              <div style={{ height: 6, borderRadius: 4, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                <div style={{ height: "100%", width: `${renderStatus.progress || 0}%`, background: "#10b981", transition: "width 0.3s ease" }} />
              </div>
            </div>
          )}

          <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>Ortak Görsel Evren Tarifi (artBible)</span>
            <input
              type="text"
              value={splitResult.art_bible || ""}
              onChange={(e) => setSplitResult((prev) => ({ ...prev, art_bible: e.target.value }))}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
                borderRadius: 8,
                padding: "8px 10px",
                fontSize: 12.5,
              }}
            />
          </label>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 14 }}>
            {splitResult.episodes.map((ep, idx) => (
              <div
                key={ep.episode_number}
                style={{
                  background: "var(--bg-primary)",
                  border: "1px solid var(--border-default)",
                  borderRadius: 10,
                  padding: 14,
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "#f59e0b" }}>
                    Bölüm {ep.episode_number}/{ep.total_episodes}
                  </span>
                  <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
                    ~{ep.estimated_duration_sec || Math.round((ep.word_count || 60) / 2.55)} sn · <code>bolum_{ep.episode_number}/</code>
                  </span>
                </div>

                <input
                  type="text"
                  value={ep.title || ""}
                  onChange={(e) => updateEpisodeField(idx, "title", e.target.value)}
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-subtle)",
                    color: "var(--text-primary)",
                    borderRadius: 6,
                    padding: "6px 9px",
                    fontSize: 12.5,
                    fontWeight: 600,
                  }}
                />

                <textarea
                  rows={4}
                  value={ep.narration || ""}
                  onChange={(e) => updateEpisodeField(idx, "narration", e.target.value)}
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-subtle)",
                    color: "var(--text-primary)",
                    borderRadius: 6,
                    padding: "6px 9px",
                    fontSize: 12,
                    lineHeight: 1.45,
                  }}
                />

                <textarea
                  rows={2}
                  value={ep.description || ""}
                  onChange={(e) => updateEpisodeField(idx, "description", e.target.value)}
                  placeholder="YouTube Açıklaması"
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-subtle)",
                    color: "var(--text-secondary)",
                    borderRadius: 6,
                    padding: "6px 9px",
                    fontSize: 11.5,
                  }}
                />

                <input
                  type="text"
                  value={Array.isArray(ep.tags) ? ep.tags.join(", ") : ep.tags || ""}
                  onChange={(e) =>
                    updateEpisodeField(
                      idx,
                      "tags",
                      e.target.value.split(",").map((s) => s.trim()).filter(Boolean)
                    )
                  }
                  placeholder="Etiketler (virgülle)"
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-subtle)",
                    color: "#38bdf8",
                    borderRadius: 6,
                    padding: "5px 8px",
                    fontSize: 11,
                  }}
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Üretilmiş Hikaye Serileri (yuklenecek/) */}
      <div className="card" style={{ padding: 20, display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <FolderOpen size={18} style={{ color: "#38bdf8" }} />
            <strong style={{ fontSize: 15, color: "var(--text-primary)" }}>
              Yüklenecek Klasöründeki Hazır Hikaye Serileri ({channelSeriesGroups.length})
            </strong>
          </div>
          <button
            type="button"
            onClick={fetchProducedSeries}
            style={{
              background: "transparent",
              border: "1px solid var(--border-default)",
              color: "var(--text-secondary)",
              borderRadius: 7,
              padding: "5px 10px",
              fontSize: 12,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 5,
            }}
          >
            <RefreshCw size={13} className={loadingOutputs ? "animate-spin" : ""} /> Yenile
          </button>
        </div>

        {channelSeriesGroups.length === 0 ? (
          <div style={{ fontSize: 12.5, color: "var(--text-muted)", padding: "12px 0" }}>
            Seçili kanal için henüz üretilmiş çok bölümlü seri bulunmuyor.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {channelSeriesGroups.map((grp) => (
              <div
                key={grp.key}
                style={{
                  border: "1px solid rgba(245,158,11,0.3)",
                  background: "rgba(245,158,11,0.04)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 13.5, color: "#fcd34d", marginBottom: 8 }}>
                  📚 {grp.title} ({grp.episodes.length} Bölüm)
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 10 }}>
                  {grp.episodes.map((ep) => (
                    <div
                      key={ep.folder}
                      style={{
                        background: "var(--bg-primary)",
                        border: "1px solid var(--border-default)",
                        borderRadius: 8,
                        padding: 10,
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                      }}
                    >
                      {ep.thumbnail_url ? (
                        <img
                          src={ep.thumbnail_url}
                          alt={ep.title}
                          style={{ width: 46, height: 46, objectFit: "cover", borderRadius: 6, flexShrink: 0 }}
                        />
                      ) : null}
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-primary)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                          {ep.title}
                        </div>
                        <div style={{ fontSize: 10.5, color: "var(--text-muted)", fontFamily: "monospace" }}>
                          {ep.folder.split("/").slice(-1)[0]} • YT: {ep.uploaded_youtube ? "✅" : "⏳"}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
