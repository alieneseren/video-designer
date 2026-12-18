import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ClipboardCopy,
  Download,
  FolderOpen,
  Loader2,
  Lock,
  Mic,
  Play,
  RefreshCw,
  TriangleAlert,
  Upload,
  Video,
} from "lucide-react";

const EXAMPLE_PROJECT = "./projects/ornek-proje";
const SUPPORTED_UI_LANGUAGES = ["tr", "en", "de", "es", "fr"];

function formatApiError(detail, fallback) {
  if (typeof detail === "string") return detail.trim() || fallback;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (typeof item === "string") return item;
      if (!item || typeof item !== "object") return String(item);
      const location = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body").join(".") : "";
      const message = item.msg || item.message || JSON.stringify(item);
      return location ? `${location}: ${message}` : message;
    }).filter(Boolean);
    return messages.join("; ") || fallback;
  }
  if (detail && typeof detail === "object") {
    return detail.message || detail.msg || JSON.stringify(detail);
  }
  return fallback;
}

function clampYoutubeTitle(raw, maxLen = 100) {
  const text = String(raw || "").trim();
  if (text.length <= maxLen) return text;
  const sliced = text.slice(0, maxLen);
  const lastSpace = sliced.lastIndexOf(" ");
  return (lastSpace > 40 ? sliced.slice(0, lastSpace) : sliced).trim();
}

export default function StickmanFolderStudio() {
  const [projectDir, setProjectDir] = useState(EXAMPLE_PROJECT);
  const [project, setProject] = useState(null);
  const [channels, setChannels] = useState([]);
  const [channelsError, setChannelsError] = useState("");
  const [channelId, setChannelId] = useState("");
  const [voiceMap, setVoiceMap] = useState({});
  const [language, setLanguage] = useState("tr");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState("");
  const [inspecting, setInspecting] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState("");
  const [execution, setExecution] = useState(null);
  const [selectedEpisodeVideo, setSelectedEpisodeVideo] = useState("");
  const [renderTarget, setRenderTarget] = useState("local");
  const [seriesList, setSeriesList] = useState([]);
  const [selectedSeriesSlug, setSelectedSeriesSlug] = useState("");
  const [saveSeriesCast, setSaveSeriesCast] = useState(false);
  const [seriesTitle, setSeriesTitle] = useState("");
  const [showAllVoicesMap, setShowAllVoicesMap] = useState({});
  const [skillCopied, setSkillCopied] = useState(false);
  const [gpuBrokerStatus, setGpuBrokerStatus] = useState(null);

  const loadSeriesList = async (chId = channelId) => {
    try {
      const qs = chId ? `?channel_id=${encodeURIComponent(chId)}` : "";
      const res = await fetch(`/api/series-casts${qs}`);
      const data = await res.json();
      if (res.ok && Array.isArray(data.series)) {
        setSeriesList(data.series);
      }
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    loadSeriesList(channelId);
  }, [channelId]);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/gpu-broker/status")
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data) setGpuBrokerStatus(data);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/channels")
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(formatApiError(data.detail, "Kanallar alınamadı."));
        if (!Array.isArray(data)) throw new Error("Kanal listesi beklenen biçimde değil.");
        if (!cancelled) setChannels(data);
      })
      .catch((err) => {
        if (!cancelled) setChannelsError(err.message || "Kanallar alınamadı.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const availableClones = useMemo(
    () => (project?.clones || []).filter((clone) => clone.available),
    [project]
  );

  const isSeason = project?.mode === "season";
  const isBlender = project?.render_engine === "blender" || project?.render_engine === "blender_remotion";

  const applyInspectedData = (data) => {
    setProject(data);
    if (data.project_dir) setProjectDir(data.project_dir);
    const nextIsBlender = data.render_engine === "blender" || data.render_engine === "blender_remotion";
    if (nextIsBlender) {
      setRenderTarget((prev) => (prev === "vps" ? "local" : prev));
    } else {
      setRenderTarget((prev) => (prev === "colab_gpu" ? "vps" : prev));
    }
    setTitle(clampYoutubeTitle(data.metadata?.title || data.project_name));
    setDescription(data.metadata?.description || "");
    setTags((data.metadata?.tags || []).slice(0, 30).join(", "));
    setLanguage(SUPPORTED_UI_LANGUAGES.includes(data.metadata?.language) ? data.metadata.language : "tr");
    const hasSeries = Boolean(data.series?.is_series || data.series?.series_title || data.series?.has_saved_cast);
    setSaveSeriesCast(hasSeries);
    setSeriesTitle(data.series?.series_title || "");
    if (data.series?.series_slug) setSelectedSeriesSlug(data.series.series_slug);
    setShowAllVoicesMap({});
    setVoiceMap(Object.fromEntries(
      (data.speakers || []).map((speaker) => [speaker.name, speaker.suggested_clone_id || ""])
    ));
  };

  const inspectFolder = async () => {
    setInspecting(true);
    setError("");
    setExecution(null);
    setSelectedEpisodeVideo("");
    try {
      const response = await fetch("/api/stickman-folder/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_dir: projectDir.trim(),
          channel_id: channelId,
          series_slug: selectedSeriesSlug,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(formatApiError(data.detail, "Klasör okunamadı."));
      applyInspectedData(data);
    } catch (err) {
      setProject(null);
      setTitle("");
      setDescription("");
      setTags("");
      setError(err.message || "Klasör incelenirken hata oluştu.");
    } finally {
      setInspecting(false);
    }
  };

  const ingestZipFile = async (file) => {
    if (!file) return;
    setInspecting(true);
    setError("");
    setExecution(null);
    setSelectedEpisodeVideo("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("channel_id", channelId || "");
      fd.append("series_slug", selectedSeriesSlug || "");
      const response = await fetch("/api/stickman-folder/ingest-zip", {
        method: "POST",
        body: fd,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(formatApiError(data.detail, "ZIP dosyası okunamadı."));
      applyInspectedData(data);
    } catch (err) {
      setError(err.message || "ZIP açılırken hata oluştu.");
    } finally {
      setInspecting(false);
    }
  };

  const ingestLatestDownloadZip = async () => {
    setInspecting(true);
    setError("");
    setExecution(null);
    setSelectedEpisodeVideo("");
    try {
      const response = await fetch("/api/stickman-folder/ingest-latest-download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_id: channelId || "",
          series_slug: selectedSeriesSlug || "",
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(formatApiError(data.detail, "Downloads klasöründe Gemini .zip bulunamadı."));
      applyInspectedData(data);
    } catch (err) {
      setError(err.message || "Son Gemini .zip alınamadı.");
    } finally {
      setInspecting(false);
    }
  };

  const copyUniversalSkill = async () => {
    try {
      const res = await fetch("/api/stickman-folder/skill-template");
      const data = await res.json();
      if (!res.ok || !data.content) throw new Error("Skill şablonu alınamadı.");
      await navigator.clipboard.writeText(data.content);
      setSkillCopied(true);
      setTimeout(() => setSkillCopied(false), 2500);
    } catch (err) {
      setError(err.message || "Skill panoya kopyalanamadı.");
    }
  };

  const startRender = async () => {
    setRendering(true);
    setError("");
    setExecution(null);
    setSelectedEpisodeVideo("");
    try {
      const effectiveTitle = isSeason
        ? (project?.project_name || "Sezon").slice(0, 100)
        : title.trim();
      const characterMeta = Object.fromEntries(
        (project?.speakers || []).map((sp) => [
          sp.name,
          { name: sp.display_name || sp.name, gender: sp.gender || "male", accent: sp.accent || "tr_native" },
        ])
      );
      const response = await fetch("/api/stickman-folder/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_dir: project.project_dir,
          channel_id: channelId,
          voice_map: voiceMap,
          title: effectiveTitle,
          description: isSeason ? "" : description.trim().slice(0, 5000),
          tags: isSeason ? [] : tags.split(",").map((tag) => tag.trim()).filter(Boolean).slice(0, 30),
          language,
          render_target: renderTarget,
          series_slug: selectedSeriesSlug || project?.series?.series_slug || "",
          series_title: seriesTitle.trim() || effectiveTitle,
          save_series_cast: saveSeriesCast,
          character_meta: characterMeta,
          is_season: isSeason,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(formatApiError(data.detail, "Video üretimi başlatılamadı."));
      if (saveSeriesCast) loadSeriesList(channelId);
      setExecution({ exec_id: data.exec_id, status: "pending", progress: 0, message: "Kuyruğa alındı..." });
    } catch (err) {
      setError(err.message || "Video üretimi başlatılamadı.");
      setRendering(false);
    }
  };

  useEffect(() => {
    if (!execution?.exec_id || ["success", "failed"].includes(execution.status)) return undefined;
    let cancelled = false;
    let timer;
    const poll = async () => {
      try {
        const response = await fetch(`/api/code-to-video/status/${encodeURIComponent(execution.exec_id)}`);
        const data = await response.json();
        if (!response.ok) throw new Error(formatApiError(data.detail, "Üretim durumu alınamadı."));
        if (cancelled) return;
        setExecution({ ...data, exec_id: execution.exec_id });
        if (["success", "failed"].includes(data.status)) {
          setRendering(false);
          if (data.status === "success" && (data.result?.source_deleted || data.result?.season_dir_deleted)) {
            setProject(null);
          }
          if (data.status === "success" && data.result?.mode === "season") {
            const firstOk = (data.result.episodes || []).find((ep) => ep.status === "success" && ep.video_path);
            if (firstOk) setSelectedEpisodeVideo(firstOk.video_path);
          }
          if (data.status === "failed") {
            setError(formatApiError(data.error || data.message, "Render başarısız oldu."));
          }
          return;
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Üretim durumu alınamadı.");
          setRendering(false);
        }
        return;
      }
      timer = setTimeout(poll, 2000);
    };
    timer = setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [execution?.exec_id, execution?.status]);

  const activePreviewPath = selectedEpisodeVideo || execution?.video_path || "";
  const videoUrl = activePreviewPath
    ? `/api/video-file?path=${encodeURIComponent(activePreviewPath)}`
    : "";

  return (
    <div style={{ maxWidth: 1050, margin: "0 auto", paddingBottom: 36 }}>
      <section className="card" style={{ padding: 24, marginBottom: 18 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div style={{ width: 42, height: 42, borderRadius: 12, display: "grid", placeItems: "center", color: "var(--accent-primary)", background: "rgba(139,92,246,0.12)" }}>
              <Video size={21} />
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: 19 }}>Klasörden Stickman &amp; 3D Video</h2>
              <div style={{ color: "var(--text-secondary)", fontSize: 13, marginTop: 4 }}>
                2D/3D Remotion klasörü veya Gemini .zip paketini tara, cinsiyete göre klon ses ata ve üret.
              </div>
            </div>
          </div>
          <button type="button" className="btn btn-secondary" onClick={copyUniversalSkill} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12 }}>
            {skillCopied ? <Check size={15} color="var(--success)" /> : <ClipboardCopy size={15} />}
            {skillCopied ? "2D/3D Gemini Skill Kopyalandı" : "2D/3D Gemini Skill'i Kopyala"}
          </button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 14, marginTop: 18 }}>
          <div>
            <label className="form-label" htmlFor="stickman-channel-id" style={{ display: "block" }}>
              Yayınlanacağı kanal
            </label>
            <select
              id="stickman-channel-id"
              className="form-input"
              value={channelId}
              onChange={(event) => setChannelId(event.target.value)}
              disabled={rendering}
              required
            >
              <option value="">Kanal seçin…</option>
              {channels.map((channel) => (
                <option key={channel.channel_id} value={channel.channel_id}>
                  {channel.name || channel.channel_id}
                </option>
              ))}
            </select>
            {channelsError && <div style={{ color: "var(--danger)", fontSize: 12, marginTop: 6 }}>{channelsError}</div>}
          </div>

          <div>
            <label className="form-label" htmlFor="stickman-series-select" style={{ display: "block" }}>
              Devam eden seri (kilitli ses kadrosu)
            </label>
            <select
              id="stickman-series-select"
              className="form-input"
              value={selectedSeriesSlug}
              onChange={(event) => setSelectedSeriesSlug(event.target.value)}
              disabled={rendering}
            >
              <option value="">Yeni Tekil Video / Yeni Seri</option>
              {seriesList.map((s) => (
                <option key={`${s.channel_id}-${s.series_slug}`} value={s.series_slug}>
                  {s.series_title} ({Object.keys(s.voice_map || {}).length} karakter kilitli)
                </option>
              ))}
            </select>
          </div>
        </div>

        <label className="form-label" htmlFor="stickman-project-dir" style={{ display: "block", marginTop: 18 }}>
          Proje klasörü yolu veya Gemini .ZIP paketi
        </label>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <input
            id="stickman-project-dir"
            className="form-input"
            value={projectDir}
            onChange={(event) => setProjectDir(event.target.value)}
            placeholder="/Users/.../stickman-project"
            style={{ flex: "1 1 420px" }}
          />
          <button className="btn btn-primary" onClick={inspectFolder} disabled={inspecting || rendering || !projectDir.trim()}>
            {inspecting ? <Loader2 size={16} className="spin" /> : <FolderOpen size={16} />}
            Klasörü İncele
          </button>
          <button type="button" className="btn btn-secondary" onClick={ingestLatestDownloadZip} disabled={inspecting || rendering}>
            <Download size={15} /> Son Gemini .ZIP
          </button>
          <label className="btn btn-ghost" style={{ cursor: inspecting || rendering ? "not-allowed" : "pointer", display: "inline-flex", alignItems: "center", gap: 6 }}>
            <Upload size={15} /> .ZIP Yükle
            <input
              type="file"
              accept=".zip"
              style={{ display: "none" }}
              disabled={inspecting || rendering}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) ingestZipFile(f);
                e.target.value = "";
              }}
            />
          </label>
        </div>
        <div style={{ color: "var(--text-muted)", fontSize: 12, marginTop: 8 }}>
        Tek bölüm klasörü veya içinde bölüm alt klasörleri barındıran sezon klasörü (ör. …/yarindan-gelen-sezon-1) seçilebilir.
        </div>
        <div style={{ color: "var(--text-muted)", fontSize: 12, marginTop: 5 }}>
        Remotion (2D/3D) veya Blender 3D ZIP/klasörleri desteklenir (`package.json` + `src/timeline.json` ya da `blender_manifest.json` / `blender/*.py`).
        </div>
      </section>

      {error && (
        <div className="card" style={{ padding: 14, marginBottom: 18, color: "var(--danger)", display: "flex", gap: 9, alignItems: "flex-start" }}>
          <AlertCircle size={17} style={{ flexShrink: 0, marginTop: 2 }} /> <span style={{ whiteSpace: "pre-wrap", userSelect: "text" }}>{error}</span>
        </div>
      )}

      {project && (
        <>
          {project.asset_warnings?.length > 0 && (
            <div className="card" style={{ padding: 14, marginBottom: 18, color: "var(--warning, #b45309)", display: "flex", gap: 9, alignItems: "flex-start" }}>
              <TriangleAlert size={17} style={{ flex: "0 0 auto", marginTop: 1 }} />
              <div>
                <strong>Eksik isteğe bağlı ses efektleri</strong>
                <div style={{ fontSize: 12, marginTop: 5 }}>
                  Bu efektler render sırasında sessizce kaybolmasın diye atlanacak. İstersen proje içindeki public/ dizinine ekleyip yeniden tara:
                </div>
                <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 12 }}>
                  {project.asset_warnings.map((warning) => (
                    <li key={`${warning.episode_name || ""}-${warning.scene_id}-${warning.path}`}>
                      {warning.episode_name ? `[${warning.episode_name}] ` : ""}{warning.scene_id}: public/{warning.path}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <section className="card" style={{ padding: 22, marginBottom: 18 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 16, flexWrap: "wrap", alignItems: "flex-start" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 5 }}>
                  <h3 style={{ margin: 0 }}>{project.project_name}</h3>
                  <span
                    style={{
                      fontSize: 11,
                      fontWeight: 700,
                      padding: "2px 8px",
                      borderRadius: 999,
                      background:
                        project.render_engine === "blender"
                          ? "rgba(249,115,22,0.16)"
                          : project.render_engine === "blender_remotion"
                          ? "rgba(234,179,8,0.18)"
                          : project.render_engine === "3d"
                          ? "rgba(56,189,248,0.16)"
                          : "rgba(16,185,129,0.16)",
                      color:
                        project.render_engine === "blender"
                          ? "#ea580c"
                          : project.render_engine === "blender_remotion"
                          ? "#d97706"
                          : project.render_engine === "3d"
                          ? "#0284c7"
                          : "#059669",
                    }}
                  >
                    {project.render_engine === "blender"
                      ? "Blender 3D"
                      : project.render_engine === "blender_remotion"
                      ? "Blender 3D + Remotion"
                      : project.render_engine === "3d"
                      ? "3D Three.js WebGL"
                      : "2D Vektör"}
                  </span>
                  {isSeason && (
                    <span style={{ fontSize: 11, fontWeight: 650, padding: "2px 8px", borderRadius: 999, background: "rgba(139,92,246,0.16)", color: "var(--accent-primary)" }}>
                      Sezon Modu · {project.episode_count} bölüm
                    </span>
                  )}
                </div>
                <div style={{ color: "var(--text-secondary)", fontSize: 12, wordBreak: "break-all" }}>{project.project_dir}</div>
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                {isSeason
                  ? `${project.episode_count} bölüm · toplam ${project.scene_count} sahne · ${project.fps} FPS`
                  : `${project.scene_count} sahne · ${project.fps} FPS · ${project.composition_id}`}
              </div>
            </div>

            {isSeason ? (
              <div style={{ marginTop: 18, padding: 12, borderRadius: 10, background: "var(--bg-secondary, rgba(127,127,127,0.06))", fontSize: 12, color: "var(--text-secondary)" }}>
                Tüm bölümler sırayla üretilir; her bölüm kendi <code>metadata.json</code> başlık, açıklama ve etiketlerini kullanır. Başarıyla tamamlanan her bölümün kaynak klasörü (hepsi bitince boş kalan sezon ana klasörü dahil) otomatik silinir.
              </div>
            ) : (
              <div style={{ display: "grid", gap: 12, marginTop: 20 }}>
                <label>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="form-label">Video başlığı</span>
                    <span style={{ fontSize: 11, color: title.length > 100 ? "var(--danger)" : "var(--text-muted)", fontWeight: title.length > 100 ? 700 : 500 }}>
                      {title.length}/100
                    </span>
                  </div>
                  <input className="form-input" value={title} onChange={(event) => setTitle(event.target.value)} maxLength={100} />
                </label>
                <label>
                  <span className="form-label">Açıklama</span>
                  <textarea className="form-input" value={description} onChange={(event) => setDescription(event.target.value)} rows={4} />
                </label>
                <label>
                  <span className="form-label">Etiketler (virgülle ayırın)</span>
                  <input className="form-input" value={tags} onChange={(event) => setTags(event.target.value)} placeholder="stickman, komedi, hikaye" />
                </label>
                <div style={{ color: "var(--text-muted)", fontSize: 12 }}>
                  Video, kanalın output/&lt;kanal&gt;/yuklenecek klasörüne final.mp4 ve eklentinin okuyacağı metadata.json ile kaydedilecek; üretim başarıyla bittikten sonra kaynak proje klasörü otomatik silinir.
                </div>
              </div>
            )}

            {project.blender_info && (
              <div
                style={{
                  marginTop: 14,
                  padding: 12,
                  borderRadius: 10,
                  background: "rgba(249,115,22,0.08)",
                  border: "1px solid rgba(249,115,22,0.28)",
                  fontSize: 12.5,
                  display: "grid",
                  gap: 4,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                  <strong>
                    Blender Yönlendirmesi Algılandı ({project.blender_info.mode === "hybrid" ? "Blender + Remotion Hibrit" : "Saf Blender Headless"})
                  </strong>
                  <span style={{ color: project.blender_info.blender_available ? "#059669" : "var(--danger)", fontWeight: 600 }}>
                    {project.blender_info.blender_available
                      ? `${project.blender_info.blender_version || "Blender"} hazır`
                      : "Yerel Blender kurulu değil"}
                  </span>
                </div>
                {project.blender_info.scripts?.length > 0 && (
                  <div style={{ color: "var(--text-secondary)", wordBreak: "break-all" }}>
                    Betikler: <code>{project.blender_info.scripts.join(", ")}</code>
                  </div>
                )}
                {project.blender_info.blend_file && (
                  <div style={{ color: "var(--text-secondary)" }}>
                    Sahne dosyası: <code>{project.blender_info.blend_file}</code>
                  </div>
                )}
              </div>
            )}

            <div style={{ display: "flex", alignItems: "center", gap: 8, margin: "22px 0 12px", fontWeight: 650 }}>
              <Mic size={17} /> {isSeason ? "Sezon geneli konuşmacı başına klon sesi (cinsiyet filtreli)" : "Konuşmacı başına klon sesi (cinsiyet filtreli)"}
            </div>
            {project.speakers.length === 0 ? (
              <div style={{ padding: 12, borderRadius: 9, background: "var(--bg-secondary, rgba(127,127,127,0.06))", fontSize: 12.5, color: "var(--text-secondary)" }}>
                Bu Blender projesinde konuşmacı yok — ses efektleri / kendi sesiyle doğrudan üretilecek.
              </div>
            ) : project.speakers.map((speaker) => {
              const showAll = Boolean(showAllVoicesMap[speaker.name]);
              const targetGender = speaker.gender === "female" ? "female" : "male";
              const genderFiltered = availableClones.filter((c) => c.gender === targetGender);
              const optionsList = showAll || !genderFiltered.length ? availableClones : genderFiltered;
              return (
                <div
                  key={speaker.name}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "minmax(160px, 0.85fr) minmax(240px, 1.5fr)",
                    gap: 12,
                    alignItems: "center",
                    padding: "12px 0",
                    borderTop: "1px solid var(--border-subtle)",
                  }}
                >
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                      <span style={{ fontWeight: 600 }}>{speaker.display_name || speaker.name}</span>
                      <span style={{ fontSize: 10, fontWeight: 700, padding: "1px 7px", borderRadius: 999, background: targetGender === "female" ? "rgba(244,114,182,0.15)" : "rgba(56,189,248,0.15)", color: targetGender === "female" ? "#f472b6" : "#38bdf8" }}>
                        {targetGender === "female" ? "♀ Kadın" : "♂ Erkek"}
                      </span>
                      {speaker.locked_from_series && (
                        <span style={{ fontSize: 10, fontWeight: 700, padding: "1px 7px", borderRadius: 999, background: "rgba(16,185,129,0.15)", color: "#34d399", display: "inline-flex", alignItems: "center", gap: 3 }}>
                          <Lock size={10} /> Seri Sesi
                        </span>
                      )}
                    </div>
                    <div style={{ color: "var(--text-muted)", fontSize: 11, marginTop: 2 }}>
                      {speaker.scene_count} sahne{isSeason && speaker.episode_count ? ` · ${speaker.episode_count} bölüm` : ""}
                    </div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <select
                      className="form-input"
                      style={{ flex: 1 }}
                      value={voiceMap[speaker.name] || ""}
                      onChange={(event) => setVoiceMap((current) => ({ ...current, [speaker.name]: event.target.value }))}
                    >
                      <option value="">Klon sesi seçin</option>
                      {optionsList.map((clone) => (
                        <option key={clone.id} value={clone.id}>
                          {clone.name}
                          {clone.accent === "foreign_tr_en" ? " · Yabancı Aksan/EN" : ""}
                          {clone.id === speaker.suggested_clone_id ? " · önerilen" : ""}
                        </option>
                      ))}
                    </select>
                    <label style={{ fontSize: 11, color: "var(--text-secondary)", display: "inline-flex", alignItems: "center", gap: 4, whiteSpace: "nowrap", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={showAll}
                        onChange={(e) => setShowAllVoicesMap((prev) => ({ ...prev, [speaker.name]: e.target.checked }))}
                      />
                      Tümü
                    </label>
                  </div>
                </div>
              );
            })}

            {project.speakers.length > 0 && (
            <div style={{ marginTop: 14, padding: 12, borderRadius: 10, background: "rgba(245,158,11,0.08)", border: "1px solid rgba(245,158,11,0.28)" }}>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={saveSeriesCast}
                  onChange={(e) => setSaveSeriesCast(e.target.checked)}
                />
                Bu videonun ilerleyen bölümleri olacak mı? (Karakter seslerini seri kadrosuna kilitle)
              </label>
              {saveSeriesCast && (
                <div style={{ marginTop: 10 }}>
                  <input
                    className="form-input"
                    value={seriesTitle}
                    onChange={(e) => setSeriesTitle(e.target.value)}
                    placeholder="Seri adı (ör. Karakol Dosyası)"
                  />
                  <div style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 4 }}>
                    Sonraki bölümlerde bu karakterler otomatik eşleştirilir; sadece yeni karakter eklenirse sorulur.
                  </div>
                </div>
              )}
            </div>
            )}

            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 18 }}>
              <label htmlFor="stickman-language" style={{ fontSize: 13, color: "var(--text-secondary)" }}>Seslendirme dili</label>
              <select id="stickman-language" className="form-input" value={language} onChange={(event) => setLanguage(event.target.value)} style={{ width: 150 }}>
                <option value="tr">Türkçe</option>
                <option value="en">English</option>
                <option value="de">Deutsch</option>
                <option value="es">Español</option>
                <option value="fr">Français</option>
              </select>
              <label htmlFor="stickman-render-target" style={{ fontSize: 13, color: "var(--text-secondary)" }}>Üretim ortamı</label>
              <select id="stickman-render-target" className="form-input" value={renderTarget} onChange={(event) => setRenderTarget(event.target.value)} disabled={rendering} style={{ width: 255 }}>
                <option value="local">Lokal (Mac)</option>
                <option value="colab_gpu" disabled={!isBlender || !gpuBrokerStatus?.configured}>
                  {!isBlender
                    ? "Colab Pro GPU (Yalnızca Blender)"
                    : !gpuBrokerStatus?.configured
                    ? "Colab Pro GPU (Ayar Gerekli)"
                    : gpuBrokerStatus?.health?.worker_online
                    ? `⚡ Colab Pro GPU (${gpuBrokerStatus.health.online_workers?.[0]?.gpu_name || "Aktif"})`
                    : "⚡ Colab Pro GPU (Oracle Kuyruk)"}
                </option>
                <option value="vps" disabled={isBlender}>
                  {isBlender ? "VPS CPU (Blender desteklemez)" : "VPS Sunucusu (Oracle Cloud)"}
                </option>
              </select>
              <button
                className="btn btn-primary"
                onClick={startRender}
                disabled={
                  rendering ||
                  !channelId ||
                  (!isSeason && !title.trim()) ||
                  (project.speakers.length > 0 && (!availableClones.length || project.speakers.some((speaker) => !voiceMap[speaker.name]))) ||
                  (isBlender && renderTarget === "local" && project.blender_info && !project.blender_info.blender_available)
                }
              >
                {rendering ? <Loader2 size={16} className="spin" /> : <Play size={16} />}
                {isSeason
                  ? `Tüm Sezonu Sırayla Üret (${project.episode_count} Bölüm)`
                  : isBlender && project.speakers.length === 0
                  ? "Blender ile 3D Video Üret"
                  : isBlender
                  ? "Blender + Klon Seslerle Üret"
                  : "Klon Seslerle Video Üret"}
              </button>
              <button className="btn btn-ghost" onClick={inspectFolder} disabled={inspecting || rendering}>
                <RefreshCw size={15} /> Yeniden Tara
              </button>
            </div>
            {renderTarget === "vps" && (
              <div style={{ color: "var(--accent-primary)", fontSize: 12, marginTop: 10 }}>
                Klon sesler Mac&apos;te sentezlenir; Remotion video derlemesi Oracle Cloud VPS&apos;te (<code>nice 19</code>) yapılıp <code>final.mp4</code> otomatik olarak Mac&apos;e indirilir.
              </div>
            )}
            {renderTarget === "colab_gpu" && (
              <div style={{ color: "#38bdf8", fontSize: 12, marginTop: 10 }}>
                {gpuBrokerStatus?.health?.worker_online
                  ? `🟢 Colab Pro aktif (${gpuBrokerStatus.health.online_workers?.[0]?.gpu_name || "GPU"}). Sesler Mac'te hazırlanır, Blender 5.0 render Colab GPU'da yapılıp Mac'e indirilir.`
                  : "🟡 Kuyruk Oracle'a bırakılır; Colab Pro notebook açıldığında iş çekilir ve kuyruk bitince GPU kendini otomatik kapatır."}
              </div>
            )}
            {project.speakers.length > 0 && !availableClones.length && (
              <div style={{ color: "var(--danger)", fontSize: 12, marginTop: 12 }}>
                Kullanılabilir klon sesi bulunamadı. Önce Klon Ses Stüdyosu’ndan ses modeli oluşturun.
              </div>
            )}
          </section>

          {isSeason ? (
            <section className="card" style={{ padding: 22, marginBottom: 18 }}>
              <h3 style={{ margin: "0 0 12px" }}>Bölümler ({project.episode_count})</h3>
              <div style={{ display: "grid", gap: 8 }}>
                {(project.episodes || []).map((ep) => (
                  <div key={ep.name} style={{ padding: 12, borderRadius: 9, background: "var(--bg-secondary, rgba(127,127,127,0.06))" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", marginBottom: 4 }}>
                      <strong style={{ fontSize: 13 }}>{ep.index}. {ep.metadata?.title || ep.name}</strong>
                      <span style={{ fontSize: 11, color: "var(--accent-primary)" }}>{ep.scene_count} sahne · {ep.name}</span>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                      Konuşmacılar: {(ep.speakers || []).join(", ")}
                    </div>
                  </div>
                ))}
              </div>
              {project.skipped_folders?.length > 0 && (
                <div style={{ marginTop: 12, fontSize: 12, color: "var(--text-muted)" }}>
                  Atlanan klasörler: {project.skipped_folders.map((s) => `${s.folder} (${s.reason})`).join("; ")}
                </div>
              )}
            </section>
          ) : (
            <section className="card" style={{ padding: 22, marginBottom: 18 }}>
              <h3 style={{ margin: "0 0 12px" }}>Sahneler</h3>
              {project.scenes.length === 0 ? (
                <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                  Konuşma sahnesi tanımlı değil; Blender betikleri tüm videoyu doğrudan oluşturacak.
                </div>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {project.scenes.map((scene, index) => (
                    <div key={`${scene.id}-${index}`} style={{ padding: 12, borderRadius: 9, background: "var(--bg-secondary, rgba(127,127,127,0.06))" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, marginBottom: 4 }}>
                        <strong style={{ fontSize: 13 }}>{index + 1}. {scene.title}</strong>
                        <span style={{ fontSize: 11, color: "var(--accent-primary)" }}>{scene.speaker}</span>
                      </div>
                      <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{scene.text}</div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </>
      )}

      {execution && (
        <section className="card" style={{ padding: 18 }}>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontWeight: 650 }}>
            {execution.status === "success" ? <CheckCircle2 size={18} color="var(--success)" /> : execution.status === "failed" ? <AlertCircle size={18} color="var(--danger)" /> : <Loader2 size={18} className="spin" />}
            <span>{execution.message}</span>
            {(execution.result?.render_target || execution.render_target) && (
              <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 999, background: (execution.result?.render_target || execution.render_target) === "vps" ? "rgba(56,189,248,0.16)" : "rgba(148,163,184,0.14)", color: (execution.result?.render_target || execution.render_target) === "vps" ? "#38bdf8" : "var(--text-secondary)" }}>
                {(execution.result?.render_target || execution.render_target) === "vps" ? "VPS Render" : "Lokal Render"}
              </span>
            )}
          </div>
          {!["success", "failed"].includes(execution.status) && (
            <div style={{ height: 6, background: "var(--border-subtle)", borderRadius: 99, marginTop: 14, overflow: "hidden" }}>
              <div style={{ height: "100%", width: `${Math.max(4, execution.progress || 0)}%`, background: "var(--accent-primary)", transition: "width 250ms ease" }} />
            </div>
          )}
          {execution.status === "success" && execution.result?.mode === "season" && (
            <div style={{ marginTop: 12, display: "grid", gap: 8 }}>
              <div style={{ fontSize: 13, fontWeight: 600 }}>
                {execution.result.episodes_completed}/{execution.result.episodes_total} bölüm tamamlandı (Toplam {execution.result.size_mb} MB)
              </div>
              {(execution.result.episodes || []).map((ep) => {
                const isSelected = ep.video_path && activePreviewPath === ep.video_path;
                return (
                  <div
                    key={`${ep.index}-${ep.episode_name}`}
                    onClick={() => ep.video_path && setSelectedEpisodeVideo(ep.video_path)}
                    style={{
                      padding: 10,
                      borderRadius: 8,
                      cursor: ep.video_path ? "pointer" : "default",
                      border: isSelected ? "1px solid var(--accent-primary)" : "1px solid var(--border-subtle)",
                      background: "var(--bg-secondary, rgba(127,127,127,0.06))",
                      display: "flex",
                      justifyContent: "space-between",
                      gap: 10,
                      flexWrap: "wrap",
                      fontSize: 12,
                    }}
                  >
                    <span>
                      <strong>{ep.index}. {ep.title || ep.episode_name}</strong>
                    </span>
                    <span style={{ color: ep.status === "success" ? "var(--success)" : "var(--danger)" }}>
                      {ep.status === "success"
                        ? `${ep.size_mb} MB${ep.source_deleted ? " · Kaynak silindi" : ""}`
                        : `Hata: ${ep.error}`}
                    </span>
                  </div>
                );
              })}
              {execution.result.season_dir_deleted && (
                <div style={{ fontSize: 12, color: "var(--success)", wordBreak: "break-all" }}>
                  Boş kalan sezon ana klasörü de silindi: {execution.result.deleted_project_dir}
                </div>
              )}
            </div>
          )}
          {execution.status === "success" && execution.output_dir && (
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 10, wordBreak: "break-all" }}>
              Eklentiye hazır klasör: {execution.output_dir}
            </div>
          )}
          {execution.status === "success" && execution.result?.mode !== "season" && execution.result?.source_deleted && (
            <div style={{ fontSize: 12, color: "var(--success)", marginTop: 6, wordBreak: "break-all" }}>
              Kaynak üretim klasörü otomatik silindi: {execution.result.deleted_project_dir}
            </div>
          )}
          {execution.status === "success" && execution.result?.source_delete_error && (
            <div style={{ fontSize: 12, color: "var(--warning, #b45309)", marginTop: 6, wordBreak: "break-all" }}>
              Kaynak klasör silinemedi: {execution.result.source_delete_error}
            </div>
          )}
          {videoUrl && (
            <div style={{ marginTop: 16 }}>
              <video controls playsInline src={videoUrl} style={{ width: "min(100%, 360px)", maxHeight: 620, background: "#000", borderRadius: 10 }} />
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 8, wordBreak: "break-all" }}>
                {activePreviewPath}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
