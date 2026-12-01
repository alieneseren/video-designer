import React, { useState, useEffect, useMemo } from "react";
import {
  Sparkles,
  Play,
  CheckCircle2,
  AlertCircle,
  Loader2,
  RefreshCw,
  ExternalLink,
  Shield,
  Layers,
  Copy,
  Scissors,
  Radio,
  Flame,
  Laugh,
  Cpu,
  Globe
} from "lucide-react";

export default function StreamPulseClipperStudio({ channel, onNavigateMaterials }) {
  const [streamUrl, setStreamUrl] = useState("");
  const [mode, setMode] = useState("epic_sports"); // "epic_sports" | "absurd_parody"
  const [topicHint, setTopicHint] = useState("");
  const [aiSource, setAiSource] = useState("gemini_extension"); // "gemini_extension" | "local_ai" | "auto"
  const [maskFacecam, setMaskFacecam] = useState(true);
  const [maxClips, setMaxClips] = useState(0); // 0 = Tüm patlamaları otomatik üret
  const [preRoll, setPreRoll] = useState(25);
  const [postRoll, setPostRoll] = useState(15);
  
  // Execution state
  const [isProcessing, setIsProcessing] = useState(false);
  const [execId, setExecId] = useState(null);
  const [execStatus, setExecStatus] = useState(null);
  const [execMessage, setExecMessage] = useState("");
  const [execProgress, setExecProgress] = useState(0);
  const [resultData, setResultData] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");

  // Platform detection
  const detectedPlatform = useMemo(() => {
    const raw = streamUrl.trim().toLowerCase();
    if (!raw) return null;
    if (raw.includes("youtube.com") || raw.includes("youtu.be")) {
      return { id: "youtube", name: "YouTube", color: "#ef4444", icon: "🔴", badgeBg: "rgba(239, 68, 68, 0.15)", border: "#ef4444" };
    }
    if (raw.includes("twitch.tv")) {
      return { id: "twitch", name: "Twitch", color: "#a855f7", icon: "🟣", badgeBg: "rgba(168, 85, 247, 0.15)", border: "#a855f7" };
    }
    if (raw.includes("kick.com")) {
      return { id: "kick", name: "Kick", color: "#22c55e", icon: "🟢", badgeBg: "rgba(34, 197, 94, 0.15)", border: "#22c55e" };
    }
    return { id: "generic", name: "Doğrudan Video", color: "#06b6d4", icon: "🌐", badgeBg: "rgba(6, 182, 212, 0.15)", border: "#06b6d4" };
  }, [streamUrl]);

  // Clipboard paste helper
  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) setStreamUrl(text.trim());
    } catch (e) {
      console.warn("Clipboard read not permitted:", e);
    }
  };

  // Poll execution status
  useEffect(() => {
    if (!execId || !isProcessing) return;

    const interval = setInterval(async () => {
      try {
        const res = await fetch(`/api/run/status/${execId}`);
        if (res.ok) {
          const data = await res.json();
          setExecStatus(data.status);
          setExecMessage(data.message || "");
          if (data.progress !== undefined) {
            setExecProgress(data.progress);
          }

          if (data.status === "success") {
            setIsProcessing(false);
            setResultData(data.result || data);
            clearInterval(interval);
          } else if (data.status === "failed") {
            setIsProcessing(false);
            setErrorMsg(data.message || "İşlem başarısız oldu.");
            clearInterval(interval);
          }
        }
      } catch (err) {
        console.error("Status polling error:", err);
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [execId, isProcessing]);

  const handleStartProcessing = async () => {
    if (!streamUrl.trim()) {
      alert("Lütfen bir YouTube, Twitch veya Kick yayın/video linki girin.");
      return;
    }

    setIsProcessing(true);
    setErrorMsg("");
    setResultData(null);
    setExecProgress(10);
    setExecStatus("pending");
    setExecMessage("Yayın bağlantısı analiz ediliyor...");

    try {
      const res = await fetch(`/api/channels/${channel.channel_id}/stream-clip`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          video_url: streamUrl.trim(),
          mode: mode,
          topic_hint: topicHint.trim() || undefined,
          ai_source: aiSource,
          max_clips: Number(maxClips),
          pre_roll: Number(preRoll),
          post_roll: Number(postRoll),
          mask_facecam: maskFacecam
        })
      });

      if (res.ok) {
        const data = await res.json();
        if (data.success && data.exec_id) {
          setExecId(data.exec_id);
          setExecMessage(data.message || "İşlem başlatıldı...");
        } else {
          setIsProcessing(false);
          setErrorMsg(data.message || "İşlem başlatılamadı.");
        }
      } else {
        const errJson = await res.json().catch(() => ({}));
        setIsProcessing(false);
        setErrorMsg(errJson.detail || errJson.message || "Sunucu hatası.");
      }
    } catch (e) {
      setIsProcessing(false);
      setErrorMsg("Bağlantı hatası: " + e.message);
    }
  };

  return (
    <div style={{
      background: "linear-gradient(145deg, rgba(17, 24, 39, 0.95), rgba(15, 23, 42, 0.98))",
      border: "1px solid rgba(139, 92, 246, 0.25)",
      borderRadius: "14px",
      padding: "24px",
      boxShadow: "0 10px 30px rgba(0, 0, 0, 0.35)",
      position: "relative",
      overflow: "hidden",
      display: "flex",
      flexDirection: "column",
      gap: "20px"
    }}>
      {/* Vice City Ambient Glow Accent */}
      <div style={{
        position: "absolute",
        top: -60,
        right: -60,
        width: 180,
        height: 180,
        background: "radial-gradient(circle, rgba(236, 72, 153, 0.15) 0%, rgba(6, 182, 212, 0.05) 70%, transparent 100%)",
        pointerEvents: "none",
        filter: "blur(40px)"
      }} />

      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
            <span style={{ fontSize: 22 }}>⚡</span>
            <h3 style={{
              margin: 0,
              fontSize: 18,
              fontWeight: 800,
              letterSpacing: "-0.02em",
              background: "linear-gradient(135deg, #ec4899, #8b5cf6, #06b6d4)",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent"
            }}>
              StreamPulse Live Clipper Studio
            </h3>
            <span style={{
              fontSize: 10.5,
              fontWeight: 700,
              padding: "2px 8px",
              borderRadius: "12px",
              background: "rgba(139, 92, 246, 0.2)",
              color: "#c084fc",
              border: "1px solid rgba(139, 92, 246, 0.4)",
              textTransform: "uppercase"
            }}>
              6GTAmes Otonom Motoru
            </span>
          </div>
          <div style={{ fontSize: 12.5, color: "var(--text-muted)", lineHeight: 1.5 }}>
            YouTube, Twitch veya Kick yayın/video linkini ekleyin. Sistem patlama anının <strong>25s öncesinden</strong> retrospektif 40s Shorts kesiti alsın, yüzü maskeleyip yerel klon sesinizle (<strong>Yeni Kayıt 3</strong>) İngilizce seslendirsin.
          </div>
        </div>

        {/* Cloned Voice Active Indicator */}
        <div style={{
          display: "flex",
          alignItems: "center",
          gap: 6,
          background: "rgba(6, 182, 212, 0.1)",
          border: "1px solid rgba(6, 182, 212, 0.3)",
          borderRadius: "8px",
          padding: "6px 12px",
          fontSize: 11.5,
          color: "#22d3ee",
          fontWeight: 600
        }}>
          <span>🎙️</span>
          <span>Yeni Kayıt 3 (vc_1792868444)</span>
        </div>
      </div>

      {/* URL Input Box */}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <label style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-primary)", display: "flex", alignItems: "center", gap: 6 }}>
            <span>🔗</span> Canlı Yayın veya Video Linki
            {detectedPlatform && (
              <span style={{
                fontSize: 11,
                padding: "2px 8px",
                borderRadius: "6px",
                background: detectedPlatform.badgeBg,
                color: detectedPlatform.color,
                border: `1px solid ${detectedPlatform.border}`,
                display: "inline-flex",
                alignItems: "center",
                gap: 4
              }}>
                {detectedPlatform.icon} {detectedPlatform.name} Algılandı
              </span>
            )}
          </label>
          <button
            type="button"
            onClick={handlePaste}
            style={{
              background: "rgba(255, 255, 255, 0.05)",
              border: "1px solid var(--border-subtle)",
              color: "var(--text-secondary)",
              padding: "4px 8px",
              borderRadius: "6px",
              fontSize: 11,
              cursor: "pointer",
              display: "inline-flex",
              alignItems: "center",
              gap: 4
            }}
          >
            <Copy size={11} /> Panodan Yapıştır
          </button>
        </div>

        <div style={{ position: "relative" }}>
          <input
            type="text"
            className="form-input"
            value={streamUrl}
            onChange={e => setStreamUrl(e.target.value)}
            disabled={isProcessing}
            placeholder="https://www.youtube.com/watch?v=... veya https://twitch.tv/... veya https://kick.com/..."
            style={{
              width: "100%",
              boxSizing: "border-box",
              padding: "12px 14px",
              fontSize: 13,
              borderRadius: "8px",
              background: "rgba(15, 23, 42, 0.8)",
              border: detectedPlatform ? `1.5px solid ${detectedPlatform.color}` : "1px solid rgba(255, 255, 255, 0.15)",
              color: "#f8fafc",
              boxShadow: detectedPlatform ? `0 0 15px ${detectedPlatform.badgeBg}` : "none",
              transition: "all 0.2s ease"
            }}
          />
        </div>
      </div>

      {/* Mode Selection Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
        {/* Mode A: Epic Sports */}
        <div
          onClick={() => !isProcessing && setMode("epic_sports")}
          style={{
            cursor: isProcessing ? "not-allowed" : "pointer",
            padding: "14px 16px",
            borderRadius: "10px",
            background: mode === "epic_sports" ? "rgba(236, 72, 153, 0.12)" : "rgba(255, 255, 255, 0.02)",
            border: mode === "epic_sports" ? "2px solid #ec4899" : "1px solid var(--border-subtle)",
            transition: "all 0.15s ease",
            display: "flex",
            flexDirection: "column",
            gap: 6
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: 13, color: mode === "epic_sports" ? "#f472b6" : "var(--text-primary)" }}>
              <Flame size={15} color="#ec4899" />
              <span>🏆 Epic Sports Caster</span>
            </div>
            {mode === "epic_sports" && <span style={{ fontSize: 11, color: "#ec4899" }}>● Seçili</span>}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", lineHeight: 1.4 }}>
            Turnuva spikeri tarzı yüksek tempolu e-spor anlatımı. Pozisyon alma, milimetrik nişan ve imkansız geri dönüş (clutch) taktiksel analizi.
          </div>
        </div>

        {/* Mode B: Absurd Parody */}
        <div
          onClick={() => !isProcessing && setMode("absurd_parody")}
          style={{
            cursor: isProcessing ? "not-allowed" : "pointer",
            padding: "14px 16px",
            borderRadius: "10px",
            background: mode === "absurd_parody" ? "rgba(6, 182, 212, 0.12)" : "rgba(255, 255, 255, 0.02)",
            border: mode === "absurd_parody" ? "2px solid #06b6d4" : "1px solid var(--border-subtle)",
            transition: "all 0.15s ease",
            display: "flex",
            flexDirection: "column",
            gap: 6
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: 13, color: mode === "absurd_parody" ? "#22d3ee" : "var(--text-primary)" }}>
              <Laugh size={15} color="#06b6d4" />
              <span>🌿 Absurd Parody (Kara Mizah)</span>
            </div>
            {mode === "absurd_parody" && <span style={{ fontSize: 11, color: "#06b6d4" }}>● Seçili</span>}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", lineHeight: 1.4 }}>
            Deadpan komedi ve vahşi yaşam belgeseli formatı. Çatışmada fırındaki yemeği unutan ajan, bombayı kendi ayağına atan noob parodisi.
          </div>
        </div>
      </div>

      {/* Advanced Settings Row */}
      <div style={{
        display: "grid",
        gridTemplateColumns: "1.2fr 1fr 1fr 1fr",
        gap: 12,
        padding: "12px",
        background: "rgba(0,0,0,0.2)",
        borderRadius: "8px",
        border: "1px solid rgba(255,255,255,0.05)"
      }}>
        {/* Burst Count / Multi-Clip Selector */}
        <div>
          <label style={{ fontSize: 11, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 4, marginBottom: 4 }}>
            <Layers size={12} color="#ec4899" /> Üretim Adedi (Patlama Tespiti)
          </label>
          <select
            className="form-input"
            value={maxClips}
            onChange={e => setMaxClips(Number(e.target.value))}
            disabled={isProcessing}
            style={{ width: "100%", fontSize: 11.5, padding: "6px 8px" }}
          >
            <option value={0}>🎯 Tüm Patlamaları Üret (Otomatik)</option>
            <option value={1}>⚡ Sadece En Yüksek 1 Tane</option>
            <option value={3}>🔥 En İyi 3 Shorts</option>
            <option value={5}>🚀 En İyi 5 Shorts</option>
          </select>
        </div>

        {/* AI Provider Source */}
        <div>
          <label style={{ fontSize: 11, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 4, marginBottom: 4 }}>
            <Cpu size={12} /> Yapay Zekâ Kaynağı
          </label>
          <select
            className="form-input"
            value={aiSource}
            onChange={e => setAiSource(e.target.value)}
            disabled={isProcessing}
            style={{ width: "100%", fontSize: 11.5, padding: "6px 8px" }}
          >
            <option value="gemini_extension">🌐 Gemini Eklentisi (Limitsiz Web)</option>
            <option value="local_ai">🖥️ Yerel AI (Ollama: gpt-oss:20b)</option>
            <option value="auto">⚡ Otomatik / Küratörlü Şablonlar</option>
          </select>
        </div>

        {/* Topic Hint */}
        <div>
          <label style={{ fontSize: 11, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 4, marginBottom: 4 }}>
            <Sparkles size={12} /> Konu / Başlık İpucu (Opsiyonel)
          </label>
          <input
            type="text"
            className="form-input"
            value={topicHint}
            onChange={e => setTopicHint(e.target.value)}
            disabled={isProcessing}
            placeholder="Örn: Unreal 1v5 Turnaround Clutch"
            style={{ width: "100%", fontSize: 11.5, padding: "6px 8px" }}
          />
        </div>

        {/* Facecam Shield Toggle */}
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "center" }}>
          <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>Telif & Yüz Koruması</div>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, cursor: "pointer", color: "var(--text-secondary)" }}>
            <input
              type="checkbox"
              checked={maskFacecam}
              onChange={e => setMaskFacecam(e.target.checked)}
              disabled={isProcessing}
            />
            <Shield size={13} color="#22c55e" />
            <span>Yayıncı Yüzünü Maskele</span>
          </label>
        </div>
      </div>

      {/* Action Button */}
      <div>
        <button
          className="btn btn-primary"
          onClick={handleStartProcessing}
          disabled={isProcessing || !streamUrl.trim()}
          style={{
            width: "100%",
            padding: "14px 20px",
            fontSize: 14,
            fontWeight: 700,
            borderRadius: "10px",
            background: isProcessing
              ? "rgba(139, 92, 246, 0.4)"
              : "linear-gradient(135deg, #ec4899 0%, #8b5cf6 50%, #06b6d4 100%)",
            border: "none",
            color: "#ffffff",
            cursor: isProcessing ? "not-allowed" : "pointer",
            boxShadow: isProcessing ? "none" : "0 4px 20px rgba(139, 92, 246, 0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 8,
            transition: "all 0.2s ease"
          }}
        >
          {isProcessing ? (
            <>
              <Loader2 className="spin" size={16} />
              <span>Shorts Üretiliyor ({execProgress}%) - {execMessage}</span>
            </>
          ) : (
            <>
              <Play size={16} fill="currentColor" />
              <span>🚀 Başla (Patlama Anını Bul, Kes ve Klon Sesle Shortsu Üret)</span>
            </>
          )}
        </button>
      </div>

      {/* Progress & Error Feedback */}
      {isProcessing && (
        <div style={{ background: "rgba(15, 23, 42, 0.9)", border: "1px solid rgba(139, 92, 246, 0.3)", borderRadius: "8px", padding: "12px 16px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6, fontSize: 12 }}>
            <span style={{ color: "#c084fc", fontWeight: 600 }}>{execMessage}</span>
            <span style={{ color: "var(--text-muted)", fontFamily: "monospace" }}>{execProgress}%</span>
          </div>
          <div className="progress-bar-track">
            <div className="progress-bar-fill" style={{ width: `${execProgress}%`, background: "linear-gradient(90deg, #ec4899, #06b6d4)" }} />
          </div>
        </div>
      )}

      {errorMsg && (
        <div style={{
          background: "rgba(239, 68, 68, 0.1)",
          border: "1px solid rgba(239, 68, 68, 0.3)",
          color: "#fca5a5",
          padding: "10px 14px",
          borderRadius: "8px",
          fontSize: 12,
          display: "flex",
          alignItems: "center",
          gap: 8
        }}>
          <AlertCircle size={15} />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Success Result Card */}
      {resultData && !isProcessing && (
        <div style={{
          background: "rgba(16, 185, 129, 0.08)",
          border: "1px solid rgba(16, 185, 129, 0.3)",
          borderRadius: "10px",
          padding: "16px",
          display: "flex",
          flexDirection: "column",
          gap: 16
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, color: "#34d399", fontWeight: 700, fontSize: 13.5 }}>
              <CheckCircle2 size={16} />
              <span>
                {resultData.clips_count
                  ? `🎉 Toplam ${resultData.clips_count} Adet Shorts Başarıyla Üretildi ve 'Yüklenecek'e Aktarıldı!`
                  : "Shorts Videosu Başarıyla Üretildi ve 'Yüklenecek'e Aktarıldı!"}
              </span>
            </div>
            {onNavigateMaterials && (
              <button
                className="btn btn-sm"
                onClick={() => onNavigateMaterials(channel.channel_id)}
                style={{
                  background: "#059669",
                  color: "#fff",
                  fontSize: 11.5,
                  padding: "4px 10px",
                  borderRadius: "6px",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 4
                }}
              >
                <Layers size={12} /> Materyallerde Gör
              </button>
            )}
          </div>

          {/* Render all clips list */}
          {(resultData.all_results || [resultData]).map((clip, i) => (
            <div
              key={i}
              style={{
                display: "flex",
                gap: 16,
                alignItems: "flex-start",
                flexWrap: "wrap",
                padding: "12px",
                background: "rgba(0,0,0,0.3)",
                borderRadius: "8px",
                border: "1px solid rgba(255,255,255,0.06)"
              }}
            >
              {(clip.delivered_video_path || clip.video_path) && (
                <div style={{ width: 130, borderRadius: 8, overflow: "hidden", border: "1px solid var(--border-subtle)", background: "#000", flexShrink: 0 }}>
                  <video
                    src={`/api/files/${encodeURIComponent(clip.delivered_video_path || clip.video_path)}`}
                    controls
                    style={{ width: "100%", maxHeight: 200, objectFit: "cover" }}
                  />
                </div>
              )}
              <div style={{ flex: 1, minWidth: 200, fontSize: 12, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 5 }}>
                <div style={{ fontSize: 13, fontWeight: 700, color: "#f8fafc" }}>
                  🎬 #{i + 1}: {clip.title || clip.id}
                </div>
                <div><strong>Kanal:</strong> {channel.name || channel.channel_id} ({channel.language || "en"})</div>
                <div><strong>Ses Klonu:</strong> Yeni Kayıt 3 (vc_1792868444)</div>
                <div style={{ display: "flex", alignItems: "center", gap: 6, color: "#10b981", fontSize: 11.5, marginTop: 4 }}>
                  <CheckCircle2 size={13} />
                  <span>Konum: output/{channel.channel_id}/yuklenecek/{clip.id}/final.mp4</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
