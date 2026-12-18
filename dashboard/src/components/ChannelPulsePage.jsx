import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  Check,
  CheckCircle2,
  Clock,
  Film,
  Flame,
  FolderX,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";

const CADENCE_OPTIONS = [
  { value: "daily", label: "Günde 1" },
  { value: "every_2_days", label: "2 günde 1" },
  { value: "twice_weekly", label: "Haftada 2" },
  { value: "weekly", label: "Haftada 1" },
  { value: "paused", label: "Duraklatıldı" },
];

const STUDIO_OPTIONS = [
  { value: "stickman_folder", label: "Klasörden Stickman" },
  { value: "automation", label: "Otomasyon" },
  { value: "story_studio", label: "Hikaye Atölyesi" },
  { value: "sim_film_studio", label: "Dijital İkiz Film" },
  { value: "dashboard", label: "Dashboard" },
];

const FILTERS = [
  { id: "all", label: "Tümü" },
  { id: "critical", label: "Acil / Unutulan" },
  { id: "warning", label: "Eleme / Az Stok" },
  { id: "healthy", label: "Güvende" },
  { id: "paused", label: "Duraklatıldı" },
];

const URGENCY_META = {
  critical: { label: "Acil", color: "#e11d48", bg: "#fff1f2", border: "#fecdd3" },
  warning: { label: "Dikkat", color: "#d97706", bg: "#fffbeb", border: "#fde68a" },
  healthy: { label: "Güvende", color: "#059669", bg: "#ecfdf5", border: "#a7f3d0" },
  paused: { label: "Duraklatıldı", color: "#64748b", bg: "#f1f5f9", border: "#cbd5e1" },
};

function fmtDaysAgo(days) {
  if (days === null || days === undefined) return "Hiç video yok";
  if (days < 1) return "Bugün";
  const rounded = Math.round(days);
  return `${rounded} gün önce`;
}

function errMessage(detail, fallback) {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object") return detail.message || JSON.stringify(detail);
  return fallback;
}

export default function ChannelPulsePage({
  onNavigateStudio,
  onNavigateUpload,
  onSummaryChange,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState(null);
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [cleaningBroken, setCleaningBroken] = useState(false);
  const [savingId, setSavingId] = useState(null);

  // Triage drawer state
  const [drawerChannel, setDrawerChannel] = useState(null);
  const [drawerData, setDrawerData] = useState(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [selectedVideo, setSelectedVideo] = useState(null);
  const [triagingFolder, setTriagingFolder] = useState(null);
  const [selectedApproved, setSelectedApproved] = useState([]);
  const [uploadJob, setUploadJob] = useState(null);
  const pollRef = useRef(null);

  const showToast = (text, type = "success") => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 3800);
  };

  const fetchSummary = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/channel-pulse/summary");
      const json = await res.json();
      if (!res.ok) throw new Error(errMessage(json.detail, "Kanal nabzı yüklenemedi."));
      setData(json);
      if (onSummaryChange && json.summary) onSummaryChange(json.summary);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [onSummaryChange]);

  useEffect(() => {
    fetchSummary();
    return () => {
      if (pollRef.current) clearTimeout(pollRef.current);
    };
  }, [fetchSummary]);

  const openDrawer = async (ch) => {
    setDrawerChannel(ch);
    setDrawerLoading(true);
    setUploadJob(null);
    try {
      const res = await fetch(`/api/channel-pulse/channels/${encodeURIComponent(ch.channel_id)}/videos`);
      const json = await res.json();
      if (!res.ok) throw new Error(errMessage(json.detail, "Kanal videoları yüklenemedi."));
      setDrawerData(json);
      const vids = json.videos || [];
      setSelectedVideo((prev) => {
        if (prev && vids.some((v) => v.folder_name === prev.folder_name)) {
          return vids.find((v) => v.folder_name === prev.folder_name);
        }
        return vids[0] || null;
      });
      setSelectedApproved(
        vids.filter((v) => v.triage_status === "approved").map((v) => v.folder_name)
      );
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setDrawerLoading(false);
    }
  };

  const refreshDrawerAndSummary = async (channelId) => {
    const [resVid] = await Promise.all([
      fetch(`/api/channel-pulse/channels/${encodeURIComponent(channelId)}/videos`),
      fetchSummary(true),
    ]);
    if (resVid.ok) {
      const json = await resVid.json();
      setDrawerData(json);
      const vids = json.videos || [];
      setSelectedVideo((prev) => {
        if (prev && vids.some((v) => v.folder_name === prev.folder_name)) {
          return vids.find((v) => v.folder_name === prev.folder_name);
        }
        return vids[0] || null;
      });
      setSelectedApproved(
        vids.filter((v) => v.triage_status === "approved").map((v) => v.folder_name)
      );
    }
  };

  const updateChannelSetting = async (channelId, patch) => {
    setSavingId(channelId);
    try {
      const res = await fetch(
        `/api/channel-pulse/channels/${encodeURIComponent(channelId)}/settings`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(patch),
        }
      );
      const json = await res.json();
      if (!res.ok) throw new Error(errMessage(json.detail, "Ayar güncellenemedi."));
      await fetchSummary(true);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSavingId(null);
    }
  };

  const handleTriage = async (channelId, folderName, status) => {
    setTriagingFolder(folderName);
    try {
      const res = await fetch(
        `/api/channel-pulse/channels/${encodeURIComponent(channelId)}/triage`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ folder_name: folderName, status }),
        }
      );
      const json = await res.json();
      if (!res.ok) throw new Error(errMessage(json.detail, "Video durumu güncellenemedi."));
      if (status === "approved") showToast("Video yayına onaylandı.");
      else if (status === "rejected") showToast("Video karantinaya taşındı.");
      else showToast("Video tekrar eleme bekleyenlere alındı.");
      await refreshDrawerAndSummary(channelId);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setTriagingFolder(null);
    }
  };

  const handleCleanupBroken = async (channelId = null) => {
    setCleaningBroken(true);
    try {
      const res = await fetch("/api/channel-pulse/cleanup-broken", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(channelId ? { channel_id: channelId } : {}),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(errMessage(json.detail, "Yarım klasörler temizlenemedi."));
      showToast(`${json.moved_count} yarım klasör output/quarantine/_broken altına taşındı.`);
      if (channelId) {
        await refreshDrawerAndSummary(channelId);
      } else {
        await fetchSummary(true);
      }
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setCleaningBroken(false);
    }
  };

  const pollUploadJob = useCallback((jobId, channelId) => {
    const tick = async () => {
      try {
        const res = await fetch(`/api/channel-pulse/upload-status/${encodeURIComponent(jobId)}`);
        if (!res.ok) return;
        const job = await res.json();
        setUploadJob(job);
        if (job.status === "running") {
          pollRef.current = setTimeout(tick, 1200);
        } else {
          await refreshDrawerAndSummary(channelId);
          showToast(
            job.status === "completed"
              ? `${job.completed} onaylı video YouTube'a zamanlandı.`
              : `Yükleme bitti: ${job.completed} başarılı, ${job.failed} hatalı.`,
            job.failed > 0 ? "error" : "success"
          );
        }
      } catch {
        // ignore transient poll errors
      }
    };
    pollRef.current = setTimeout(tick, 800);
  }, []);

  const handleStartUploadApproved = async () => {
    if (!drawerChannel || !selectedApproved.length) return;
    try {
      const res = await fetch(
        `/api/channel-pulse/channels/${encodeURIComponent(drawerChannel.channel_id)}/upload-approved`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ folder_names: selectedApproved }),
        }
      );
      const json = await res.json();
      if (!res.ok) throw new Error(errMessage(json.detail, "Yükleme başlatılamadı."));
      setUploadJob({
        job_id: json.job_id,
        status: "running",
        total: json.total,
        completed: 0,
        failed: 0,
        logs: ["Yükleme başlatılıyor..."],
      });
      pollUploadJob(json.job_id, drawerChannel.channel_id);
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  const filteredChannels = useMemo(() => {
    const list = data?.channels || [];
    const q = search.trim().toLowerCase();
    return list.filter((ch) => {
      if (filter !== "all" && ch.urgency !== filter) return false;
      if (q && !ch.name.toLowerCase().includes(q) && !ch.channel_id.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [data, filter, search]);

  const summary = data?.summary || {};
  const todayQueue = data?.today_queue || [];

  return (
    <div style={{ paddingBottom: 40 }}>
      {toast && (
        <div
          style={{
            position: "fixed",
            bottom: 24,
            right: 24,
            zIndex: 1200,
            padding: "10px 16px",
            borderRadius: 10,
            fontSize: 13,
            fontWeight: 500,
            background: toast.type === "error" ? "#fff1f2" : "#ecfdf5",
            color: toast.type === "error" ? "#be123c" : "#047857",
            border: `1px solid ${toast.type === "error" ? "#fecdd3" : "#a7f3d0"}`,
            boxShadow: "var(--shadow-md)",
          }}
        >
          {toast.text}
        </div>
      )}

      {error && (
        <div
          className="card"
          style={{
            padding: 14,
            marginBottom: 16,
            borderColor: "#fecdd3",
            background: "#fff1f2",
            color: "#be123c",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13 }}>
            <AlertCircle size={16} /> {error}
          </span>
          <button className="btn btn-ghost btn-sm" onClick={() => fetchSummary()}>
            Tekrar Dene
          </button>
        </div>
      )}

      {/* KPI Kartları */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
          gap: 12,
          marginBottom: 18,
        }}
      >
        <div className="stat-card" style={{ padding: 16, borderRadius: 12, border: "1px solid var(--border-subtle)" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 600 }}>ACİL / UNUTULAN</span>
            <Flame size={16} color="#e11d48" />
          </div>
          <div style={{ fontSize: 26, fontWeight: 700, color: summary.critical_count > 0 ? "#e11d48" : "var(--text-primary)" }}>
            {summary.critical_count ?? "-"}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>
            Temposunu aşmış & onaysız kanal
          </div>
        </div>

        <div className="stat-card" style={{ padding: 16, borderRadius: 12, border: "1px solid var(--border-subtle)" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 600 }}>ONAYLI HAZIR STOK</span>
            <CheckCircle2 size={16} color="#059669" />
          </div>
          <div style={{ fontSize: 26, fontWeight: 700, color: "#059669" }}>
            {summary.approved_total ?? "-"}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>
            Yayına seçilmiş net .mp4 video
          </div>
        </div>

        <div className="stat-card" style={{ padding: 16, borderRadius: 12, border: "1px solid var(--border-subtle)" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 600 }}>ELEME BEKLEYEN</span>
            <Film size={16} color="#d97706" />
          </div>
          <div style={{ fontSize: 26, fontWeight: 700, color: "#d97706" }}>
            {summary.unreviewed_total ?? "-"}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>
            İzlenip Onayla / Çöpe At bekliyor
          </div>
        </div>

        <div className="stat-card" style={{ padding: 16, borderRadius: 12, border: "1px solid var(--border-subtle)" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 600 }}>YARIM / BOŞ KLASÖR</span>
            <FolderX size={16} color="#64748b" />
          </div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <span style={{ fontSize: 26, fontWeight: 700, color: "var(--text-primary)" }}>
              {summary.broken_total ?? "-"}
            </span>
            {(summary.broken_total || 0) > 0 && (
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => handleCleanupBroken(null)}
                disabled={cleaningBroken}
                title="İçinde .mp4 olmayan yarım klasörleri quarantine/_broken içine taşır"
              >
                {cleaningBroken ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
                Tümünü Temizle
              </button>
            )}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>
            .mp4 içermeyen hatalı renderlar
          </div>
        </div>
      </div>

      {/* Bugün Öncelikli Kanallar */}
      {todayQueue.length > 0 && (
        <section className="card" style={{ padding: 16, marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
            <Sparkles size={15} color="var(--accent-primary)" />
            <strong style={{ fontSize: 13.5 }}>Bugün Öncelikli Sıra</strong>
            <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
              — uzun süredir video bekleyen veya eleme gereken ilk kanallar
            </span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {todayQueue.map((ch) => {
              const meta = URGENCY_META[ch.urgency] || URGENCY_META.warning;
              return (
                <div
                  key={ch.channel_id}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "7px 10px",
                    borderRadius: 10,
                    background: meta.bg,
                    border: `1px solid ${meta.border}`,
                    fontSize: 12.5,
                  }}
                >
                  <span
                    style={{
                      width: 8,
                      height: 8,
                      borderRadius: "50%",
                      background: meta.color,
                      flexShrink: 0,
                    }}
                  />
                  <div>
                    <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>{ch.name}</div>
                    <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>{ch.reason}</div>
                  </div>
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() => onNavigateStudio?.(ch.channel_id, ch.preferred_studio)}
                    style={{ padding: "4px 9px", fontSize: 11.5 }}
                  >
                    Üret
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Filtre & Arama Barı */}
      <div
        className="card"
        style={{
          padding: "12px 16px",
          marginBottom: 14,
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 10,
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {FILTERS.map((f) => {
            const active = filter === f.id;
            return (
              <button
                key={f.id}
                className={`btn btn-sm ${active ? "btn-primary" : "btn-ghost"}`}
                onClick={() => setFilter(f.id)}
              >
                {f.label}
              </button>
            );
          })}
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{ position: "relative" }}>
            <Search
              size={14}
              style={{
                position: "absolute",
                left: 10,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--text-muted)",
              }}
            />
            <input
              type="text"
              className="form-input"
              placeholder="Kanal ara..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ paddingLeft: 30, height: 32, fontSize: 12.5, width: 190 }}
            />
          </div>
          <button
            className="btn btn-ghost btn-sm"
            onClick={() => fetchSummary()}
            disabled={loading}
            title="Nabzı yenile"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {/* Kanal Tablosu */}
      <section className="card" style={{ overflowX: "auto" }}>
        {loading && !data ? (
          <div style={{ padding: 36, textAlign: "center", color: "var(--text-muted)" }}>
            <Loader2 size={20} className="animate-spin" style={{ marginBottom: 8 }} />
            <div>Kanallar taranıyor...</div>
          </div>
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border-subtle)", textAlign: "left" }}>
                <th style={{ padding: "11px 14px" }}>Durum & Kanal</th>
                <th style={{ padding: "11px 10px" }}>Tempo</th>
                <th style={{ padding: "11px 10px" }}>Son Üretim</th>
                <th style={{ padding: "11px 10px" }}>Stok (Onaylı / Elenmemiş / Bozuk)</th>
                <th style={{ padding: "11px 10px" }}>Üretim Stüdyosu</th>
                <th style={{ padding: "11px 14px", textAlign: "right" }}>İşlem</th>
              </tr>
            </thead>
            <tbody>
              {filteredChannels.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ padding: 28, textAlign: "center", color: "var(--text-muted)" }}>
                    Bu filtreye uyan kanal bulunamadı.
                  </td>
                </tr>
              ) : (
                filteredChannels.map((ch) => {
                  const meta = URGENCY_META[ch.urgency] || URGENCY_META.warning;
                  const totalValid = ch.approved_count + ch.unreviewed_count;
                  return (
                    <tr key={ch.channel_id} style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                      <td style={{ padding: "11px 14px" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <span
                            title={meta.label}
                            style={{
                              width: 9,
                              height: 9,
                              borderRadius: "50%",
                              background: meta.color,
                              flexShrink: 0,
                            }}
                          />
                          <div>
                            <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                              <strong style={{ color: "var(--text-primary)" }}>{ch.name}</strong>
                              <span className="chip-muted" style={{ fontSize: 10.5, padding: "1px 6px", borderRadius: 4 }}>
                                {ch.language.toUpperCase()}
                              </span>
                              <span
                                style={{
                                  fontSize: 10.5,
                                  padding: "1px 6px",
                                  borderRadius: 4,
                                  background: ch.has_youtube_token ? "#ecfdf5" : "#f1f5f9",
                                  color: ch.has_youtube_token ? "#047857" : "#64748b",
                                  border: `1px solid ${ch.has_youtube_token ? "#a7f3d0" : "#e2e8f0"}`,
                                }}
                              >
                                {ch.has_youtube_token ? "YT API Bağlı" : "Token Yok"}
                              </span>
                            </div>
                            <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>
                              {ch.reason}
                            </div>
                          </div>
                        </div>
                      </td>

                      <td style={{ padding: "11px 10px" }}>
                        <select
                          className="form-input"
                          value={ch.cadence}
                          disabled={savingId === ch.channel_id}
                          onChange={(e) =>
                            updateChannelSetting(ch.channel_id, { cadence: e.target.value })
                          }
                          style={{ height: 30, fontSize: 12, padding: "2px 8px", minWidth: 118 }}
                        >
                          {CADENCE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>

                      <td style={{ padding: "11px 10px", whiteSpace: "nowrap" }}>
                        <div style={{ color: "var(--text-primary)", fontWeight: 500 }}>
                          {fmtDaysAgo(ch.days_since_last)}
                        </div>
                        {ch.last_video_date && (
                          <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{ch.last_video_date}</div>
                        )}
                      </td>

                      <td style={{ padding: "11px 10px" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                          <span
                            style={{
                              fontSize: 11.5,
                              fontWeight: 600,
                              padding: "2px 7px",
                              borderRadius: 6,
                              background: ch.approved_count > 0 ? "#ecfdf5" : "#f8fafc",
                              color: ch.approved_count > 0 ? "#047857" : "#64748b",
                              border: `1px solid ${ch.approved_count > 0 ? "#a7f3d0" : "#e2e8f0"}`,
                            }}
                          >
                            {ch.approved_count} onaylı
                            {ch.approved_count > 0 && ch.stock_days > 0 ? ` (~${ch.stock_days}g)` : ""}
                          </span>
                          {ch.unreviewed_count > 0 && (
                            <span
                              style={{
                                fontSize: 11.5,
                                fontWeight: 600,
                                padding: "2px 7px",
                                borderRadius: 6,
                                background: "#fffbeb",
                                color: "#b45309",
                                border: "1px solid #fde68a",
                              }}
                            >
                              {ch.unreviewed_count} eleme
                            </span>
                          )}
                          {ch.broken_count > 0 && (
                            <span
                              style={{
                                fontSize: 11.5,
                                padding: "2px 7px",
                                borderRadius: 6,
                                background: "#f1f5f9",
                                color: "#64748b",
                                border: "1px solid #cbd5e1",
                              }}
                            >
                              {ch.broken_count} bozuk
                            </span>
                          )}
                        </div>
                      </td>

                      <td style={{ padding: "11px 10px" }}>
                        <select
                          className="form-input"
                          value={ch.preferred_studio}
                          disabled={savingId === ch.channel_id}
                          onChange={(e) =>
                            updateChannelSetting(ch.channel_id, { preferred_studio: e.target.value })
                          }
                          style={{ height: 30, fontSize: 12, padding: "2px 8px", minWidth: 140 }}
                        >
                          {STUDIO_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>

                      <td style={{ padding: "11px 14px", textAlign: "right", whiteSpace: "nowrap" }}>
                        <div style={{ display: "inline-flex", gap: 6 }}>
                          <button
                            className="btn btn-primary btn-sm"
                            onClick={() => onNavigateStudio?.(ch.channel_id, ch.preferred_studio)}
                            title="Bu kanal için üretim sayfasını aç"
                          >
                            <Play size={12} /> Üret
                          </button>
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => openDrawer(ch)}
                            disabled={totalValid === 0 && ch.broken_count === 0}
                            title="Hazır videoları izle, onayla veya çöpe at"
                          >
                            <Activity size={12} /> Stoku Ele ({totalValid})
                          </button>
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() =>
                              ch.approved_count > 0
                                ? openDrawer(ch)
                                : onNavigateUpload?.(ch.channel_id)
                            }
                            title="Onaylı videoları YouTube'a zamanla"
                          >
                            <Upload size={12} /> Yükle ({ch.approved_count})
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        )}
      </section>

      {/* Hızlı Eleme & Seçici Yükleme Modalı */}
      {drawerChannel && (
        <div className="modal-backdrop" onClick={() => setDrawerChannel(null)}>
          <div
            className="modal-panel"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: 960, width: "94vw", maxHeight: "90vh", display: "flex", flexDirection: "column" }}
          >
            <div className="modal-header">
              <div>
                <h3 className="modal-title" style={{ margin: 0 }}>
                  {drawerChannel.name} — Stok Eleme & Seçici Yükleme
                </h3>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
                  {(drawerData?.videos || []).length} geçerli .mp4 video ·{" "}
                  {(drawerData?.broken_folders || []).length} yarım/bozuk klasör
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                {(drawerData?.broken_folders || []).length > 0 && (
                  <button
                    className="btn btn-ghost btn-sm"
                    disabled={cleaningBroken}
                    onClick={() => handleCleanupBroken(drawerChannel.channel_id)}
                  >
                    <Trash2 size={13} />
                    {drawerData.broken_folders.length} Bozuk Klasörü Temizle
                  </button>
                )}
                <button className="modal-close" onClick={() => setDrawerChannel(null)}>
                  <X size={18} />
                </button>
              </div>
            </div>

            <div className="modal-body" style={{ overflowY: "auto", flex: 1 }}>
              {drawerLoading ? (
                <div style={{ padding: 36, textAlign: "center", color: "var(--text-muted)" }}>
                  <Loader2 size={20} className="animate-spin" />
                </div>
              ) : (drawerData?.videos || []).length === 0 ? (
                <div style={{ padding: 32, textAlign: "center", color: "var(--text-muted)" }}>
                  Bu kanalın <code>yuklenecek/</code> klasöründe geçerli .mp4 videosu yok.
                </div>
              ) : (
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1.15fr", gap: 16 }}>
                  {/* Sol: Video Listesi */}
                  <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 430, overflowY: "auto", paddingRight: 4 }}>
                    {(drawerData?.videos || []).map((v) => {
                      const isSelected = selectedVideo?.folder_name === v.folder_name;
                      const isApproved = v.triage_status === "approved";
                      const isChecked = selectedApproved.includes(v.folder_name);
                      return (
                        <div
                          key={v.folder_name}
                          onClick={() => setSelectedVideo(v)}
                          style={{
                            padding: "10px 12px",
                            borderRadius: 10,
                            cursor: "pointer",
                            border: `1px solid ${isSelected ? "var(--accent-primary)" : "var(--border-subtle)"}`,
                            background: isSelected ? "var(--accent-muted)" : "var(--bg-surface)",
                            display: "flex",
                            alignItems: "flex-start",
                            justifyContent: "space-between",
                            gap: 8,
                          }}
                        >
                          <div style={{ display: "flex", alignItems: "flex-start", gap: 8, minWidth: 0 }}>
                            {isApproved && (
                              <input
                                type="checkbox"
                                checked={isChecked}
                                onClick={(e) => e.stopPropagation()}
                                onChange={(e) => {
                                  if (e.target.checked) {
                                    setSelectedApproved((prev) => [...prev, v.folder_name]);
                                  } else {
                                    setSelectedApproved((prev) =>
                                      prev.filter((name) => name !== v.folder_name)
                                    );
                                  }
                                }}
                                style={{ marginTop: 3 }}
                              />
                            )}
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontWeight: 600, fontSize: 12.5, wordBreak: "break-word" }}>
                                {v.title || v.folder_name}
                              </div>
                              <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
                                {v.size_mb} MB · {(v.created_at || "").slice(0, 10)}
                              </div>
                            </div>
                          </div>

                          <span
                            style={{
                              fontSize: 10.5,
                              fontWeight: 600,
                              padding: "2px 7px",
                              borderRadius: 6,
                              flexShrink: 0,
                              background: isApproved ? "#ecfdf5" : "#fffbeb",
                              color: isApproved ? "#047857" : "#b45309",
                              border: `1px solid ${isApproved ? "#a7f3d0" : "#fde68a"}`,
                            }}
                          >
                            {isApproved ? "Onaylı" : "Bekliyor"}
                          </span>
                        </div>
                      );
                    })}
                  </div>

                  {/* Sağ: Önizleme & Eleme Aksiyonları */}
                  <div>
                    {selectedVideo && (
                      <div className="card" style={{ padding: 12 }}>
                        <video
                          key={selectedVideo.video_path}
                          controls
                          preload="metadata"
                          src={`/api/video-file?path=${encodeURIComponent(selectedVideo.video_path)}`}
                          style={{
                            width: "100%",
                            maxHeight: 300,
                            borderRadius: 8,
                            background: "#0f172a",
                            marginBottom: 10,
                          }}
                        />
                        <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 4 }}>
                          {selectedVideo.title || selectedVideo.folder_name}
                        </div>
                        <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginBottom: 12, wordBreak: "break-all" }}>
                          Klasör: {selectedVideo.folder_name} · {selectedVideo.size_mb} MB
                        </div>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                          <button
                            className="btn btn-primary btn-sm"
                            disabled={
                              triagingFolder === selectedVideo.folder_name ||
                              selectedVideo.triage_status === "approved"
                            }
                            onClick={() =>
                              handleTriage(
                                drawerChannel.channel_id,
                                selectedVideo.folder_name,
                                "approved"
                              )
                            }
                          >
                            <Check size={13} /> Yayına Onayla
                          </button>

                          {selectedVideo.triage_status === "approved" && (
                            <button
                              className="btn btn-ghost btn-sm"
                              disabled={triagingFolder === selectedVideo.folder_name}
                              onClick={() =>
                                handleTriage(
                                  drawerChannel.channel_id,
                                  selectedVideo.folder_name,
                                  "unreviewed"
                                )
                              }
                            >
                              <RotateCcw size={13} /> Elenmedi Yap
                            </button>
                          )}

                          <button
                            className="btn btn-ghost btn-sm"
                            disabled={triagingFolder === selectedVideo.folder_name}
                            onClick={() =>
                              handleTriage(
                                drawerChannel.channel_id,
                                selectedVideo.folder_name,
                                "rejected"
                              )
                            }
                            style={{ color: "#be123c", borderColor: "#fecdd3" }}
                          >
                            <Trash2 size={13} /> Çöpe At (Karantina)
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Alt Yükleme Barı */}
              <div
                style={{
                  marginTop: 16,
                  paddingTop: 14,
                  borderTop: "1px solid var(--border-subtle)",
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 10,
                }}
              >
                <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                  <Clock size={14} style={{ verticalAlign: "text-bottom", marginRight: 5 }} />
                  Seçili onaylı videolar kanal temposuna (<strong>{drawerChannel.cadence_label}</strong>) göre zamanlanır.
                </div>

                {drawerData?.channel?.has_youtube_token ? (
                  <button
                    className="btn btn-run btn-sm"
                    disabled={
                      selectedApproved.length === 0 || uploadJob?.status === "running"
                    }
                    onClick={handleStartUploadApproved}
                  >
                    {uploadJob?.status === "running" ? (
                      <Loader2 size={13} className="animate-spin" />
                    ) : (
                      <Upload size={13} />
                    )}
                    Seçili Onaylıları YouTube'a Zamanla ({selectedApproved.length})
                  </button>
                ) : (
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() => {
                      const cid = drawerChannel.channel_id;
                      setDrawerChannel(null);
                      onNavigateUpload?.(cid);
                    }}
                  >
                    <Upload size={13} /> YouTube Yükle Ekranına Git (Token Gerekli)
                  </button>
                )}
              </div>

              {uploadJob && (
                <div className="card" style={{ marginTop: 12, padding: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 6 }}>
                    <strong>
                      Yükleme Durumu: {uploadJob.completed + uploadJob.failed} / {uploadJob.total}
                    </strong>
                    <span>
                      Başarılı: {uploadJob.completed} · Hatalı: {uploadJob.failed}
                    </span>
                  </div>
                  <div className="progress-bar-track" style={{ height: 7, borderRadius: 99, marginBottom: 8 }}>
                    <div
                      className="progress-bar-fill"
                      style={{
                        width: `${Math.round(((uploadJob.completed + uploadJob.failed) / Math.max(1, uploadJob.total)) * 100)}%`,
                        height: "100%",
                        borderRadius: 99,
                      }}
                    />
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--text-secondary)", maxHeight: 90, overflowY: "auto" }}>
                    {(uploadJob.logs || []).map((line, i) => (
                      <div key={i}>{line}</div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
