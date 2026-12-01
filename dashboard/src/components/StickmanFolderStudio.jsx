import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FolderOpen,
  Loader2,
  Mic,
  Play,
  RefreshCw,
  TriangleAlert,
  Video,
} from "lucide-react";

const EXAMPLE_PROJECT = "/Users/alienes/yt-oto-video/files/oguzhan-askeriye-kantin-vrak-v2";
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

  const inspectFolder = async () => {
    setInspecting(true);
    setError("");
    setExecution(null);
    try {
      const response = await fetch("/api/stickman-folder/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_dir: projectDir.trim() }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(formatApiError(data.detail, "Klasör okunamadı."));
      setProject(data);
      setTitle(data.metadata?.title || data.project_name);
      setDescription(data.metadata?.description || "");
      setTags((data.metadata?.tags || []).join(", "));
      setLanguage(SUPPORTED_UI_LANGUAGES.includes(data.metadata?.language) ? data.metadata.language : "tr");
      setVoiceMap(Object.fromEntries(
        data.speakers.map((speaker) => [speaker.name, speaker.suggested_clone_id || ""])
      ));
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

  const startRender = async () => {
    setRendering(true);
    setError("");
    setExecution(null);
    try {
      const response = await fetch("/api/stickman-folder/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_dir: project.project_dir,
          channel_id: channelId,
          voice_map: voiceMap,
          title: title.trim(),
          description: description.trim(),
          tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean),
          language,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(formatApiError(data.detail, "Video üretimi başlatılamadı."));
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

  const videoUrl = execution?.video_path
    ? `/api/video-file?path=${encodeURIComponent(execution.video_path)}`
    : "";

  return (
    <div style={{ maxWidth: 1050, margin: "0 auto", paddingBottom: 36 }}>
      <section className="card" style={{ padding: 24, marginBottom: 18 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
          <div style={{ width: 42, height: 42, borderRadius: 12, display: "grid", placeItems: "center", color: "var(--accent-primary)", background: "rgba(139,92,246,0.12)" }}>
            <Video size={21} />
          </div>
          <div>
            <h2 style={{ margin: 0, fontSize: 19 }}>Klasörden Stickman Video</h2>
            <div style={{ color: "var(--text-secondary)", fontSize: 13, marginTop: 4 }}>
              Remotion klasörünü tara, sahne konuşmacılarına klon ses ata ve videoyu derle.
            </div>
          </div>
        </div>

        <label className="form-label" htmlFor="stickman-channel-id" style={{ display: "block", marginTop: 22 }}>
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

        <label className="form-label" htmlFor="stickman-project-dir" style={{ display: "block", marginTop: 22 }}>
          Proje klasörünün tam yolu
        </label>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <input
            id="stickman-project-dir"
            className="form-input"
            value={projectDir}
            onChange={(event) => setProjectDir(event.target.value)}
            placeholder="/Users/.../stickman-project"
            style={{ flex: "1 1 540px" }}
          />
          <button className="btn btn-primary" onClick={inspectFolder} disabled={inspecting || rendering || !projectDir.trim()}>
            {inspecting ? <Loader2 size={16} className="spin" /> : <FolderOpen size={16} />}
            Klasörü İncele
          </button>
        </div>
        <div style={{ color: "var(--text-muted)", fontSize: 12, marginTop: 8 }}>
        Gerekli: package.json, src/timeline.json, src/Root.tsx, src/index.ts ve public/. Konuşma metinleri timeline içindeki text/speaker alanlarından gelir.
        </div>
        <div style={{ color: "var(--text-muted)", fontSize: 12, marginTop: 5 }}>
        Görsel ve efekt dosyalarını public/ altında tutup göreli yol kullanın. audioFile klon sesle değiştirilir; eksik sfxFile efektleri uyarıyla atlanır.
        </div>
      </section>

      {error && (
        <div className="card" style={{ padding: 14, marginBottom: 18, color: "var(--danger)", display: "flex", gap: 9, alignItems: "center" }}>
          <AlertCircle size={17} /> {error}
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
                    <li key={`${warning.scene_id}-${warning.path}`}>{warning.scene_id}: public/{warning.path}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <section className="card" style={{ padding: 22, marginBottom: 18 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 16, flexWrap: "wrap", alignItems: "flex-start" }}>
              <div>
                <h3 style={{ margin: "0 0 5px" }}>{project.project_name}</h3>
                <div style={{ color: "var(--text-secondary)", fontSize: 12, wordBreak: "break-all" }}>{project.project_dir}</div>
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                {project.scene_count} sahne · {project.fps} FPS · {project.composition_id}
              </div>
            </div>

            <div style={{ display: "grid", gap: 12, marginTop: 20 }}>
              <label>
                <span className="form-label">Video başlığı</span>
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
                Video, kanalın output/&lt;kanal&gt;/yuklenecek klasörüne final.mp4 ve eklentinin okuyacağı metadata.json ile kaydedilecek.
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 8, margin: "22px 0 12px", fontWeight: 650 }}>
              <Mic size={17} /> Konuşmacı başına klon sesi
            </div>
            {project.speakers.map((speaker) => (
              <div
                key={speaker.name}
                style={{
                  display: "grid",
                  gridTemplateColumns: "minmax(120px, 0.7fr) minmax(240px, 1.5fr)",
                  gap: 12,
                  alignItems: "center",
                  padding: "12px 0",
                  borderTop: "1px solid var(--border-subtle)",
                }}
              >
                <div>
                  <div style={{ fontWeight: 600 }}>{speaker.name}</div>
                  <div style={{ color: "var(--text-muted)", fontSize: 11 }}>{speaker.scene_count} sahne</div>
                </div>
                <select
                  className="form-input"
                  value={voiceMap[speaker.name] || ""}
                  onChange={(event) => setVoiceMap((current) => ({ ...current, [speaker.name]: event.target.value }))}
                >
                  <option value="">Klon sesi seçin</option>
                  {availableClones.map((clone) => (
                    <option key={clone.id} value={clone.id}>
                      {clone.name}{clone.id === speaker.suggested_clone_id ? " · önerilen" : ""}
                    </option>
                  ))}
                </select>
              </div>
            ))}

            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 18 }}>
              <label htmlFor="stickman-language" style={{ fontSize: 13, color: "var(--text-secondary)" }}>Seslendirme dili</label>
              <select id="stickman-language" className="form-input" value={language} onChange={(event) => setLanguage(event.target.value)} style={{ width: 170 }}>
                <option value="tr">Türkçe</option>
                <option value="en">English</option>
                <option value="de">Deutsch</option>
                <option value="es">Español</option>
                <option value="fr">Français</option>
              </select>
              <button
                className="btn btn-primary"
                onClick={startRender}
                disabled={rendering || !channelId || !title.trim() || !availableClones.length || project.speakers.some((speaker) => !voiceMap[speaker.name])}
              >
                {rendering ? <Loader2 size={16} className="spin" /> : <Play size={16} />}
                Klon Seslerle Video Üret
              </button>
              <button className="btn btn-ghost" onClick={inspectFolder} disabled={inspecting || rendering}>
                <RefreshCw size={15} /> Yeniden Tara
              </button>
            </div>
            {!availableClones.length && (
              <div style={{ color: "var(--danger)", fontSize: 12, marginTop: 12 }}>
                Kullanılabilir klon sesi bulunamadı. Önce Klon Ses Stüdyosu’ndan ses modeli oluşturun.
              </div>
            )}
          </section>

          <section className="card" style={{ padding: 22, marginBottom: 18 }}>
            <h3 style={{ margin: "0 0 12px" }}>Sahneler</h3>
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
          </section>
        </>
      )}

      {execution && (
        <section className="card" style={{ padding: 18 }}>
          <div style={{ display: "flex", gap: 10, alignItems: "center", fontWeight: 650 }}>
            {execution.status === "success" ? <CheckCircle2 size={18} color="var(--success)" /> : execution.status === "failed" ? <AlertCircle size={18} color="var(--danger)" /> : <Loader2 size={18} className="spin" />}
            {execution.message}
          </div>
          {!["success", "failed"].includes(execution.status) && (
            <div style={{ height: 6, background: "var(--border-subtle)", borderRadius: 99, marginTop: 14, overflow: "hidden" }}>
              <div style={{ height: "100%", width: `${Math.max(4, execution.progress || 0)}%`, background: "var(--accent-primary)", transition: "width 250ms ease" }} />
            </div>
          )}
          {execution.status === "success" && execution.output_dir && (
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 10, wordBreak: "break-all" }}>
              Eklentiye hazır klasör: {execution.output_dir}
            </div>
          )}
          {videoUrl && (
            <div style={{ marginTop: 16 }}>
              <video controls playsInline src={videoUrl} style={{ width: "min(100%, 360px)", maxHeight: 620, background: "#000", borderRadius: 10 }} />
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 8, wordBreak: "break-all" }}>
                {execution.video_path}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
