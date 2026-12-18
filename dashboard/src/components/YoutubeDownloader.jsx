import { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Download, FolderOpen, Loader2, ListVideo, Music, Video } from "lucide-react";

const QUALITIES = [
  ["360", "360p"],
  ["480", "480p"],
  ["720", "720p"],
  ["1080", "1080p"],
  ["best", "En yüksek"],
];

function errText(detail, fallback) {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object") return detail.message || JSON.stringify(detail);
  return fallback;
}

function fmtDuration(sec) {
  if (!sec) return "";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

export default function YoutubeDownloader() {
  const [url, setUrl] = useState("");
  const [info, setInfo] = useState(null);
  const [loadingInfo, setLoadingInfo] = useState(false);
  const [mode, setMode] = useState("video");
  const [quality, setQuality] = useState("1080");
  const [wholePlaylist, setWholePlaylist] = useState(false);
  const [execution, setExecution] = useState(null);
  const [error, setError] = useState("");
  const timer = useRef(null);

  const running = execution && execution.status === "running";

  const fetchInfo = async (value) => {
    setError("");
    setInfo(null);
    if (!value.trim()) return;
    setLoadingInfo(true);
    try {
      const res = await fetch("/api/youtube-download/info", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: value.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(errText(data.detail, "Bilgi alınamadı."));
      setInfo(data);
      setWholePlaylist(Boolean(data.is_playlist) && !data.can_choose_single);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingInfo(false);
    }
  };

  const start = async () => {
    setError("");
    setExecution(null);
    try {
      const res = await fetch("/api/youtube-download/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim(), mode, quality, whole_playlist: wholePlaylist }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(errText(data.detail, "İndirme başlatılamadı."));
      setExecution({ exec_id: data.exec_id, status: "running", progress: 0, message: "Başlatılıyor..." });
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    if (!execution?.exec_id || execution.status !== "running") return undefined;
    const poll = async () => {
      try {
        const res = await fetch(`/api/code-to-video/status/${encodeURIComponent(execution.exec_id)}`);
        const data = await res.json();
        setExecution({ ...data, exec_id: execution.exec_id });
        if (data.status === "failed") setError(errText(data.error || data.message, "İndirme başarısız."));
        if (data.status === "running") timer.current = setTimeout(poll, 1000);
      } catch (err) {
        setError(err.message);
      }
    };
    timer.current = setTimeout(poll, 800);
    return () => clearTimeout(timer.current);
  }, [execution?.exec_id, execution?.status]);

  const reveal = async (path) => {
    await fetch("/api/youtube-download/reveal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
  };

  const done = execution?.status === "success" ? execution.result : null;
  const chip = (active) => ({
    padding: "8px 14px",
    borderRadius: 10,
    cursor: "pointer",
    display: "inline-flex",
    alignItems: "center",
    gap: 6,
    border: `1px solid ${active ? "var(--accent-primary)" : "var(--border-color, #333)"}`,
    background: active ? "rgba(139,92,246,0.14)" : "transparent",
    color: "inherit",
    fontSize: 13,
  });

  return (
    <div style={{ maxWidth: 820, margin: "0 auto", paddingBottom: 36 }}>
      <section className="card" style={{ padding: 24, marginBottom: 18 }}>
        <h2 style={{ margin: "0 0 4px", fontSize: 19 }}>YouTube'dan İndir</h2>
        <p style={{ margin: "0 0 16px", opacity: 0.7, fontSize: 13 }}>
          Linki yapıştır, MP4 veya MP3 seç. Dosyalar İndirilenler klasörüne kaydedilir.
        </p>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <input
            className="input"
            style={{ flex: 1, minWidth: 260 }}
            placeholder="https://www.youtube.com/watch?v=... veya playlist linki"
            value={url}
            disabled={running}
            onChange={(e) => setUrl(e.target.value)}
            onPaste={(e) => {
              const v = e.clipboardData.getData("text");
              setTimeout(() => fetchInfo(v), 0);
            }}
            onBlur={() => !info && url && fetchInfo(url)}
            aria-label="YouTube linki"
          />
        </div>

        {loadingInfo && (
          <div style={{ marginTop: 14, display: "flex", gap: 8, alignItems: "center", opacity: 0.8 }}>
            <Loader2 size={16} className="spin" /> Bilgi alınıyor...
          </div>
        )}

        {info && (
          <div style={{ display: "flex", gap: 14, marginTop: 16, alignItems: "center" }}>
            {info.thumbnail && <img src={info.thumbnail} alt="" style={{ width: 128, borderRadius: 8 }} />}
            <div>
              <div style={{ fontWeight: 600 }}>{info.title}</div>
              <div style={{ opacity: 0.7, fontSize: 12 }}>
                {info.channel}
                {info.duration ? ` · ${fmtDuration(info.duration)}` : ""}
                {info.is_playlist ? ` · Playlist: ${info.playlist_count} video` : ""}
              </div>
            </div>
          </div>
        )}

        {info?.can_choose_single && (
          <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
            <button type="button" style={chip(!wholePlaylist)} onClick={() => setWholePlaylist(false)} disabled={running}>
              <Video size={14} /> Sadece bu video
            </button>
            <button type="button" style={chip(wholePlaylist)} onClick={() => setWholePlaylist(true)} disabled={running}>
              <ListVideo size={14} /> Tüm playlist
            </button>
          </div>
        )}

        <div style={{ display: "flex", gap: 8, marginTop: 16, flexWrap: "wrap", alignItems: "center" }}>
          <button type="button" style={chip(mode === "video")} onClick={() => setMode("video")} disabled={running}>
            <Video size={14} /> Video (MP4)
          </button>
          <button type="button" style={chip(mode === "audio")} onClick={() => setMode("audio")} disabled={running}>
            <Music size={14} /> Ses (MP3)
          </button>
          {mode === "video" && (
            <select className="input" value={quality} onChange={(e) => setQuality(e.target.value)} disabled={running} aria-label="Kalite">
              {QUALITIES.map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
          )}
          <button
            type="button"
            className="btn btn-primary"
            style={{ marginLeft: "auto", display: "inline-flex", gap: 6, alignItems: "center" }}
            onClick={start}
            disabled={running || !url.trim()}
          >
            {running ? <Loader2 size={16} className="spin" /> : <Download size={16} />} İndir
          </button>
        </div>

        {running && (
          <div style={{ marginTop: 18 }}>
            <div style={{ height: 8, borderRadius: 6, background: "rgba(255,255,255,0.1)", overflow: "hidden" }}>
              <div style={{ width: `${execution.progress || 0}%`, height: "100%", background: "var(--accent-primary)", transition: "width .4s" }} />
            </div>
            <div style={{ fontSize: 12, opacity: 0.8, marginTop: 6 }}>{execution.message}</div>
          </div>
        )}
      </section>

      {error && (
        <div className="card" style={{ padding: 14, marginBottom: 18, color: "var(--danger)", display: "flex", gap: 9, alignItems: "center" }}>
          <AlertCircle size={17} /> {error}
        </div>
      )}

      {done && (
        <section className="card" style={{ padding: 20 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 10 }}>
            <CheckCircle2 size={18} color="#22c55e" /> {done.count} dosya indirildi · {done.size_mb} MB
          </div>
          <div style={{ fontSize: 12, opacity: 0.7, marginBottom: 10, wordBreak: "break-all" }}>{done.folder}</div>
          <button type="button" className="btn btn-secondary" style={{ display: "inline-flex", gap: 6, alignItems: "center" }} onClick={() => reveal(done.files[0])}>
            <FolderOpen size={15} /> Finder'da göster
          </button>
        </section>
      )}
    </div>
  );
}
