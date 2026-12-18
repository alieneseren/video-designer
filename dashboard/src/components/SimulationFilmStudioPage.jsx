import { useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  Brain,
  CheckCircle2,
  Film,
  Loader2,
  Music,
  Play,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";

export default function SimulationFilmStudioPage({ channels = [] }) {
  const [statusData, setStatusData] = useState(null);
  const [simulations, setSimulations] = useState([]);
  const [selectedSim, setSelectedSim] = useState(null);
  const [selectedDays, setSelectedDays] = useState([]);
  const [loading, setLoading] = useState(true);
  const [advancing, setAdvancing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState("");
  const [renderExec, setRenderExec] = useState(null);

  // Provider + Create form state
  const [simName, setSimName] = useState("Klon Aklın Uyanışı");
  const [personaName, setPersonaName] = useState("Ali Enes");
  const [personaBio, setPersonaBio] = useState(
    "Antalya sahilinde yaşayan bilgisayar mühendisi; Balina Optimizasyon Algoritması yazıyor, Creality CR-6 ile parça basıyor, kuzu balığı avlayıp kara düzen bağlama çalıyor."
  );
  const [townName, setTownName] = useState("Antalya");
  const [language, setLanguage] = useState("tr");
  const [llmProvider, setLlmProvider] = useState("lmstudio");
  const [modelName, setModelName] = useState("google/gemma-4-12b");
  const [voiceCloneId, setVoiceCloneId] = useState("vc_1796243800");
  const [createChannelId, setCreateChannelId] = useState("ali_enes");

  // Advance-day form state
  const [anomalyId, setAnomalyId] = useState("normal_day");
  const [customAnomaly, setCustomAnomaly] = useState("");
  const [turnsCount, setTurnsCount] = useState(3);

  // Render episode state
  const [renderChannelId, setRenderChannelId] = useState("ali_enes");
  const [subjectVoiceId, setSubjectVoiceId] = useState("vc_1796243800");
  const [narratorVoiceId, setNarratorVoiceId] = useState("vc_1796244111");
  const [elenaVoiceId, setElenaVoiceId] = useState("vc_1796157722");
  const [kaptanVoiceId, setKaptanVoiceId] = useState("vc_1796244160");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [renderMode, setRenderMode] = useState("3d");
  const [includeIntro, setIncludeIntro] = useState(true);
  const [useConnectomeBgm, setUseConnectomeBgm] = useState(true);
  const [autoShortsCount, setAutoShortsCount] = useState(4);
  const [renderTarget, setRenderTarget] = useState("local");
  const [episodeTitle, setEpisodeTitle] = useState("");

  const loadInitial = async () => {
    setLoading(true);
    setError("");
    try {
      const [stRes, listRes] = await Promise.all([
        fetch("/api/sim-film/status"),
        fetch("/api/sim-film/simulations"),
      ]);
      const stJson = await stRes.json();
      const listJson = await listRes.json();
      if (stRes.ok) {
        setStatusData(stJson);
        if (stJson.lmstudio?.running && stJson.lmstudio?.models?.length) {
          setLlmProvider("lmstudio");
          const gemma4 = stJson.lmstudio.models.find((m) => m.name.includes("gemma-4-12b"));
          setModelName(gemma4 ? gemma4.name : stJson.lmstudio.models[0].name);
        } else if (stJson.ollama?.running && stJson.ollama?.models?.length) {
          setLlmProvider("ollama");
          setModelName(stJson.ollama.models[0].name);
        }
      }
      if (listRes.ok && Array.isArray(listJson.simulations)) {
        setSimulations(listJson.simulations);
        if (listJson.simulations.length > 0 && !selectedSim) {
          await openSimulation(listJson.simulations[0].id);
        }
      }
    } catch (err) {
      setError(err.message || "Simülasyon stüdyosu yüklenemedi.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInitial();
  }, []);

  const openSimulation = async (simId) => {
    setError("");
    try {
      const res = await fetch(`/api/sim-film/simulations/${encodeURIComponent(simId)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Simülasyon alınamadı.");
      const sim = data.simulation;
      setSelectedSim(sim);
      const dayNums = (sim.days || []).map((d) => d.day_number);
      setSelectedDays(dayNums.slice(-1));
      if (sim.channel_id) setRenderChannelId(sim.channel_id);
      if (sim.voice_clone_id) setSubjectVoiceId(sim.voice_clone_id);
      setEpisodeTitle(
        dayNums.length
          ? `${sim.name} — Bölüm ${dayNums[dayNums.length - 1]}`
          : sim.name
      );
    } catch (err) {
      setError(err.message || "Simülasyon açılamadı.");
    }
  };

  const handleQuickCreateSeries = async (templateId) => {
    setCreating(true);
    setError("");
    try {
      const res = await fetch("/api/sim-film/simulations/from-series-template", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          template_id: templateId,
          channel_id: templateId.endsWith("_tr") ? "ali_enes" : "the_simulated_mind",
          llm_provider: llmProvider,
          model_name: modelName,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Dizi şablonu başlatılamadı.");
      await loadInitial();
      if (data.simulation?.id) await openSimulation(data.simulation.id);
    } catch (err) {
      setError(err.message || "Dizi şablonu başlatılamadı.");
    } finally {
      setCreating(false);
    }
  };

  const handleCreateSimulation = async (e) => {
    e.preventDefault();
    setCreating(true);
    setError("");
    try {
      const res = await fetch("/api/sim-film/simulations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: simName.trim(),
          persona_name: personaName.trim(),
          persona_bio: personaBio.trim(),
          town_name: townName.trim(),
          language,
          llm_provider: llmProvider,
          model_name: modelName,
          voice_clone_id: voiceCloneId,
          channel_id: createChannelId,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Simülasyon oluşturulamadı.");
      await loadInitial();
      if (data.simulation?.id) await openSimulation(data.simulation.id);
    } catch (err) {
      setError(err.message || "Simülasyon oluşturulamadı.");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteSimulation = async (simId) => {
    try {
      await fetch(`/api/sim-film/simulations/${encodeURIComponent(simId)}`, { method: "DELETE" });
      if (selectedSim?.id === simId) setSelectedSim(null);
      await loadInitial();
    } catch (err) {
      setError(err.message || "Simülasyon silinemedi.");
    }
  };

  const handleAdvanceSeriesEpisode = async (epNum = null) => {
    if (!selectedSim) return;
    setAdvancing(true);
    setError("");
    try {
      const res = await fetch(
        `/api/sim-film/simulations/${encodeURIComponent(selectedSim.id)}/advance-episode`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ episode_number: epNum }),
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Bölüm simüle edilemedi.");
      setSelectedSim(data.simulation);
      if (data.day?.day_number) {
        setSelectedDays([data.day.day_number]);
        setEpisodeTitle(`${data.simulation.name} — ${data.day.anomaly_title || `Bölüm ${data.day.day_number}`}`);
      }
      setSimulations((prev) => prev.map((s) => (s.id === data.simulation.id ? data.simulation : s)));
    } catch (err) {
      setError(err.message || "Bölüm simülasyonu başarısız.");
    } finally {
      setAdvancing(false);
    }
  };

  const handleAdvanceDay = async () => {
    if (!selectedSim) return;
    setAdvancing(true);
    setError("");
    try {
      const res = await fetch(
        `/api/sim-film/simulations/${encodeURIComponent(selectedSim.id)}/advance-day`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            anomaly_id: anomalyId,
            custom_anomaly: customAnomaly.trim(),
            turns_count: Number(turnsCount || 3),
          }),
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gün ilerletilemedi.");
      setSelectedSim(data.simulation);
      setCustomAnomaly("");
      if (data.day?.day_number) {
        setSelectedDays([data.day.day_number]);
        setEpisodeTitle(`${data.simulation.name} — Gün ${data.day.day_number}`);
      }
      setSimulations((prev) => prev.map((s) => (s.id === data.simulation.id ? data.simulation : s)));
    } catch (err) {
      setError(err.message || "Yerel LLM simülasyon adımı başarısız.");
    } finally {
      setAdvancing(false);
    }
  };

  const handleRenderEpisode = async () => {
    if (!selectedSim || !renderChannelId) return;
    setRendering(true);
    setError("");
    setRenderExec(null);
    try {
      const res = await fetch(
        `/api/sim-film/simulations/${encodeURIComponent(selectedSim.id)}/render-episode`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: renderChannelId,
            day_numbers: selectedDays,
            subject_voice_id: subjectVoiceId,
            narrator_voice_id: narratorVoiceId,
            elena_voice_id: elenaVoiceId,
            kaptan_voice_id: kaptanVoiceId,
            aspect_ratio: aspectRatio,
            render_mode: renderMode,
            include_intro: includeIntro,
            use_connectome_bgm: useConnectomeBgm,
            auto_shorts_count: aspectRatio === "16:9" ? Number(autoShortsCount || 0) : 0,
            render_target: renderTarget,
            title: episodeTitle.trim() || selectedSim.name,
          }),
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Film üretimi başlatılamadı.");
      setRenderExec({ exec_id: data.exec_id, status: "pending", progress: 0, message: "Kuyruğa alındı..." });
    } catch (err) {
      setError(err.message || "Film üretimi başlatılamadı.");
      setRendering(false);
    }
  };

  useEffect(() => {
    if (!renderExec?.exec_id || ["success", "failed"].includes(renderExec.status)) return undefined;
    let cancelled = false;
    let timer;
    const poll = async () => {
      try {
        const res = await fetch(`/api/sim-film/render-status/${encodeURIComponent(renderExec.exec_id)}`);
        const data = await res.json();
        if (cancelled) return;
        setRenderExec({ ...data, exec_id: renderExec.exec_id });
        if (["success", "failed"].includes(data.status)) {
          setRendering(false);
          if (data.status === "failed") setError(data.error || data.message || "Render başarısız oldu.");
          return;
        }
      } catch {
        if (!cancelled) setRendering(false);
        return;
      }
      timer = setTimeout(poll, 1800);
    };
    timer = setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [renderExec?.exec_id, renderExec?.status]);

  const cleanVoices = statusData?.voices?.all || [];
  const lmRunning = Boolean(statusData?.lmstudio?.running);
  const lmModels = statusData?.lmstudio?.models || [];
  const ollamaRunning = Boolean(statusData?.ollama?.running);
  const ollamaModels = statusData?.ollama?.models || [];
  const activeModels = llmProvider === "lmstudio" ? lmModels : ollamaModels;
  const anomalies = statusData?.anomalies || [];

  const toggleDaySelect = (dayNum) => {
    setSelectedDays((prev) =>
      prev.includes(dayNum) ? prev.filter((n) => n !== dayNum) : [...prev, dayNum].sort((a, b) => a - b)
    );
  };

  const simProvider = selectedSim?.llm_provider || llmProvider;
  const simProviderReady = simProvider === "lmstudio" ? lmRunning : ollamaRunning;
  const isSeriesSim = Boolean(selectedSim?.series_template);

  return (
    <div style={{ maxWidth: 1240, margin: "0 auto", paddingBottom: 40 }}>
      {/* Header Status Strip */}
      <section className="card" style={{ padding: 18, marginBottom: 18, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 42, height: 42, borderRadius: 12, display: "grid", placeItems: "center", background: "rgba(139,92,246,0.14)", color: "var(--accent-primary)" }}>
            <Brain size={22} />
          </div>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>Dijital İkiz &amp; 3D Simülasyon Dizi Stüdyosu</h2>
            <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 3 }}>
              LM Studio (Gemma-4-12B) / Ollama ile sıfır sızıntılı yaşam simülasyonu → 3D Three.js + 25 sn Çip İntro + Sinek Beyni Harmonik BGM + 4 Shorts.
            </div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span style={{ fontSize: 11.5, fontWeight: 700, padding: "5px 10px", borderRadius: 999, background: lmRunning ? "rgba(16,185,129,0.14)" : "rgba(239,68,68,0.14)", color: lmRunning ? "#34d399" : "#f87171" }}>
            {lmRunning ? `LM Studio Aktif · ${lmModels.length} model` : "LM Studio Kapalı"}
          </span>
          <span style={{ fontSize: 11.5, fontWeight: 700, padding: "5px 10px", borderRadius: 999, background: ollamaRunning ? "rgba(56,189,248,0.14)" : "rgba(148,163,184,0.14)", color: ollamaRunning ? "#38bdf8" : "var(--text-secondary)" }}>
            {ollamaRunning ? `Ollama · ${ollamaModels.length} model` : "Ollama Kapalı"}
          </span>
          <button className="btn btn-ghost btn-sm" onClick={loadInitial} disabled={loading}>
            <RefreshCw size={14} /> Yenile
          </button>
        </div>
      </section>

      {/* 1-Click Klon Aklın Uyanışı Presets */}
      <section className="card" style={{ padding: 14, marginBottom: 18, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", borderColor: "rgba(139,92,246,0.35)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Sparkles size={18} color="var(--accent-primary)" />
          <div style={{ fontSize: 13 }}>
            <strong>Hazır 8 Bölümlük 3D Dizi Şablonu (Seçenek C · Zero-Leak + 25 sn Çip İntro):</strong> Klon Aklın Uyanışı
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn btn-primary btn-sm" disabled={creating} onClick={() => handleQuickCreateSeries("klon_aklin_uyanisi_tr")}>
            🚀 Başlat: Klon Aklın Uyanışı (TR · @alieneseren)
          </button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={creating} onClick={() => handleQuickCreateSeries("klon_aklin_uyanisi_en")}>
            🌐 Start: Awakening of the Clone Mind (EN · @TheSimulatedMindd)
          </button>
        </div>
      </section>

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 16, color: "var(--danger)", display: "flex", alignItems: "center", gap: 8 }}>
          <AlertCircle size={16} /> {error}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(290px, 0.9fr) minmax(420px, 1.8fr)", gap: 18, alignItems: "start" }}>
        {/* Left Column */}
        <div style={{ display: "grid", gap: 16 }}>
          <section className="card" style={{ padding: 18 }}>
            <h3 style={{ margin: "0 0 12px", fontSize: 15 }}>Simülasyonlar &amp; Diziler ({simulations.length})</h3>
            {simulations.length === 0 ? (
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Henüz kayıtlı simülasyon yok. Yukarıdan hazır diziyi veya aşağıdan özel bir ikizi başlatın.</div>
            ) : (
              <div style={{ display: "grid", gap: 8 }}>
                {simulations.map((sim) => {
                  const isActive = selectedSim?.id === sim.id;
                  return (
                    <div
                      key={sim.id}
                      onClick={() => openSimulation(sim.id)}
                      style={{
                        padding: 11,
                        borderRadius: 10,
                        cursor: "pointer",
                        border: isActive ? "1px solid var(--accent-primary)" : "1px solid var(--border-subtle)",
                        background: isActive ? "rgba(139,92,246,0.12)" : "var(--bg-secondary, rgba(127,127,127,0.05))",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                        <strong style={{ fontSize: 13 }}>{sim.name}</strong>
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteSimulation(sim.id);
                          }}
                          style={{ padding: 4 }}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                      <div style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 3 }}>
                        {sim.persona_name} · {(sim.llm_provider || "ollama").toUpperCase()} · {sim.series_template ? "Bölüm" : "Gün"} {sim.current_day} · Şüphe %{sim.suspicion_score}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <section className="card" style={{ padding: 18 }}>
            <h3 style={{ margin: "0 0 12px", fontSize: 15 }}>Özel Dijital İkiz Oluştur</h3>
            <form onSubmit={handleCreateSimulation} style={{ display: "grid", gap: 10 }}>
              <input className="form-input" value={simName} onChange={(e) => setSimName(e.target.value)} placeholder="Simülasyon Adı" required />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <input className="form-input" value={personaName} onChange={(e) => setPersonaName(e.target.value)} placeholder="Karakter Adı" required />
                <input className="form-input" value={townName} onChange={(e) => setTownName(e.target.value)} placeholder="Şehir" required />
              </div>
              <textarea className="form-input" rows={3} value={personaBio} onChange={(e) => setPersonaBio(e.target.value)} placeholder="Karakter özgeçmişi..." required />
              <div style={{ display: "grid", gridTemplateColumns: "0.8fr 1.2fr", gap: 8 }}>
                <select
                  className="form-input"
                  value={llmProvider}
                  onChange={(e) => {
                    const p = e.target.value;
                    setLlmProvider(p);
                    const list = p === "lmstudio" ? lmModels : ollamaModels;
                    if (list.length) setModelName(list[0].name);
                  }}
                >
                  <option value="lmstudio">LM Studio</option>
                  <option value="ollama">Ollama</option>
                </select>
                <select className="form-input" value={modelName} onChange={(e) => setModelName(e.target.value)}>
                  {activeModels.length > 0 ? (
                    activeModels.map((m) => (
                      <option key={m.name} value={m.name}>{m.name}</option>
                    ))
                  ) : (
                    <option value={llmProvider === "lmstudio" ? "google/gemma-4-12b" : "gpt-oss:20b"}>
                      {llmProvider === "lmstudio" ? "google/gemma-4-12b" : "gpt-oss:20b"}
                    </option>
                  )}
                </select>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <select className="form-input" value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="tr">Türkçe</option>
                  <option value="en">English</option>
                </select>
                <select className="form-input" value={voiceCloneId} onChange={(e) => setVoiceCloneId(e.target.value)}>
                  {cleanVoices.map((v) => (
                    <option key={v.id} value={v.id}>{v.name}</option>
                  ))}
                </select>
              </div>
              <select className="form-input" value={createChannelId} onChange={(e) => setCreateChannelId(e.target.value)}>
                <option value="">Hedef kanal (opsiyonel)...</option>
                {channels.map((ch) => (
                  <option key={ch.channel_id} value={ch.channel_id}>{ch.name || ch.channel_id}</option>
                ))}
              </select>
              <button type="submit" className="btn btn-primary" disabled={creating}>
                {creating ? <Loader2 size={15} className="spin" /> : <Plus size={15} />}
                Simülasyonu Başlat
              </button>
            </form>
          </section>
        </div>

        {/* Right Column */}
        <div style={{ display: "grid", gap: 16 }}>
          {!selectedSim ? (
            <section className="card" style={{ padding: 28, textAlign: "center", color: "var(--text-secondary)" }}>
              Soldan bir simülasyon seçin veya yukarıdaki tek-tıkla <strong>Klon Aklın Uyanışı</strong> şablonunu başlatın.
            </section>
          ) : (
            <>
              <section className="card" style={{ padding: 20 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                  <div>
                    <h3 style={{ margin: 0, fontSize: 18 }}>{selectedSim.name}</h3>
                    <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
                      Denek: <strong>{selectedSim.persona_name}</strong> · Sağlayıcı: <code>{selectedSim.llm_provider || "ollama"}</code> · Model: <code>{selectedSim.model_name}</code>
                    </div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{isSeriesSim ? "Son Bölüm" : "Güncel Gün"}</div>
                    <div style={{ fontSize: 20, fontWeight: 800 }}>{isSeriesSim ? `Bölüm ${selectedSim.current_day}/8` : `Gün ${selectedSim.current_day}`}</div>
                  </div>
                </div>

                <div style={{ marginTop: 14 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, fontWeight: 700, marginBottom: 6 }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <Activity size={14} /> Şüphe Metresi (Zero-Leak İlerlemesi)
                    </span>
                    <span style={{ color: selectedSim.suspicion_score >= 60 ? "#fb7185" : selectedSim.suspicion_score >= 30 ? "#fbbf24" : "#34d399" }}>
                      %{selectedSim.suspicion_score} / 100
                    </span>
                  </div>
                  <div style={{ height: 10, borderRadius: 999, background: "var(--border-subtle)", overflow: "hidden" }}>
                    <div
                      style={{
                        height: "100%",
                        width: `${Math.max(3, selectedSim.suspicion_score || 0)}%`,
                        background:
                          selectedSim.suspicion_score >= 60
                            ? "linear-gradient(90deg, #f59e0b, #ef4444)"
                            : selectedSim.suspicion_score >= 30
                            ? "#f59e0b"
                            : "#10b981",
                        transition: "width 300ms ease",
                      }}
                    />
                  </div>
                </div>
              </section>

              {isSeriesSim ? (
                <section className="card" style={{ padding: 20 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                    <div>
                      <h3 style={{ margin: 0, fontSize: 15 }}>Sezon 1 Bölüm Simülasyonu (Zero-Leak · 4 Perde)</h3>
                      <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                        AI yalnızca gerçek olayları yaşar; 25 sn&apos;lik 3D Çip İntrosu render aşamasında otomatik eklenir.
                      </div>
                    </div>
                    <button
                      className="btn btn-primary"
                      onClick={() => handleAdvanceSeriesEpisode(Number(selectedSim.current_day || 0) + 1)}
                      disabled={advancing || !simProviderReady || Number(selectedSim.current_day || 0) >= 8}
                    >
                      {advancing ? <Loader2 size={15} className="spin" /> : <Play size={15} />}
                      {Number(selectedSim.current_day || 0) >= 8
                        ? "Sezon Tamamlandı (8/8)"
                        : advancing
                        ? "Gemma-4-12B Oynuyor..."
                        : `Bölüm ${Number(selectedSim.current_day || 0) + 1}/8 Simüle Et`}
                    </button>
                  </div>
                </section>
              ) : (
                <section className="card" style={{ padding: 20 }}>
                  <h3 style={{ margin: "0 0 12px", fontSize: 15 }}>
                    Gün {Number(selectedSim.current_day || 0) + 1} Simülasyonunu Çalıştır
                  </h3>
                  <div style={{ display: "grid", gridTemplateColumns: "1.6fr 0.6fr", gap: 10 }}>
                    <select className="form-input" value={anomalyId} onChange={(e) => setAnomalyId(e.target.value)} disabled={advancing}>
                      {anomalies.map((a) => (
                        <option key={a.id} value={a.id}>{a.title} (+%{a.suspicion_hint} şüphe)</option>
                      ))}
                    </select>
                    <select className="form-input" value={turnsCount} onChange={(e) => setTurnsCount(Number(e.target.value))} disabled={advancing}>
                      <option value={2}>2 Tur</option>
                      <option value={3}>3 Tur</option>
                      <option value={4}>4 Tur</option>
                    </select>
                  </div>
                  <textarea
                    className="form-input"
                    rows={2}
                    style={{ marginTop: 10 }}
                    value={customAnomaly}
                    onChange={(e) => setCustomAnomaly(e.target.value)}
                    placeholder="Opsiyonel özel anomali talimatı..."
                    disabled={advancing}
                  />
                  <div style={{ marginTop: 10, display: "flex", justifyContent: "flex-end" }}>
                    <button className="btn btn-primary" onClick={handleAdvanceDay} disabled={advancing || !simProviderReady}>
                      {advancing ? <Loader2 size={15} className="spin" /> : <Play size={15} />}
                      {advancing ? "Yerel LLM Yaşıyor..." : `Gün ${Number(selectedSim.current_day || 0) + 1}'i Başlat`}
                    </button>
                  </div>
                </section>
              )}

              {/* Verbatim Archive */}
              <section className="card" style={{ padding: 20 }}>
                <h3 style={{ margin: "0 0 12px", fontSize: 15 }}>
                  Bölüm / Gün Arşivi &amp; Kelimesi Kelimesine Kayıtlar ({selectedSim.days?.length || 0})
                </h3>
                {!(selectedSim.days || []).length ? (
                  <div style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                    Henüz bölüm oynatılmadı. Yukarıdan 1. Bölümü başlatın.
                  </div>
                ) : (
                  <div style={{ display: "grid", gap: 12 }}>
                    {selectedSim.days.map((day) => {
                      const checked = selectedDays.includes(day.day_number);
                      return (
                        <div key={day.id} style={{ padding: 12, borderRadius: 10, border: checked ? "1px solid var(--accent-primary)" : "1px solid var(--border-subtle)", background: "var(--bg-secondary, rgba(127,127,127,0.04))" }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                            <label style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, fontSize: 13.5, cursor: "pointer" }}>
                              <input type="checkbox" checked={checked} onChange={() => toggleDaySelect(day.day_number)} />
                              {day.anomaly_title}
                            </label>
                            <span style={{ fontSize: 12, fontWeight: 700, color: "#fbbf24" }}>
                              Şüphe: %{day.suspicion_before} → %{day.suspicion_after}
                            </span>
                          </div>
                          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 6 }}>
                            Hafıza Özeti: {day.memory_summary}
                          </div>
                          <details style={{ marginTop: 8 }}>
                            <summary style={{ fontSize: 11.5, color: "var(--accent-primary)", cursor: "pointer", fontWeight: 600 }}>
                              Ham Transkripti Gör ({(day.transcript || []).length} kayıt)
                            </summary>
                            <div style={{ display: "grid", gap: 6, marginTop: 8 }}>
                              {(day.transcript || []).map((t, i) => (
                                <div key={`${day.id}-${i}`} style={{ fontSize: 12, padding: 8, borderRadius: 7, background: t.role === "world" ? "rgba(56,189,248,0.08)" : "rgba(139,92,246,0.08)" }}>
                                  <strong style={{ color: t.role === "world" ? "#38bdf8" : "#c084fc" }}>
                                    {t.speakerLabel || t.speaker}:
                                  </strong>
                                  {t.thought && <div style={{ fontStyle: "italic", color: "#ddd6fe", marginTop: 3 }}>[İç Ses]: {t.thought}</div>}
                                  {t.speech && <div style={{ marginTop: 3 }}>{t.speech}</div>}
                                </div>
                              ))}
                            </div>
                          </details>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              {/* Compile & Render 3D Film + Sinek Beyni BGM + Auto 4 Shorts */}
              <section className="card" style={{ padding: 20 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <Film size={17} color="var(--accent-primary)" />
                    <h3 style={{ margin: 0, fontSize: 15 }}>3D Film + Sinek Beyni Müziği + Otomatik Shorts Üret ({selectedDays.length} seçili)</h3>
                  </div>
                  <span style={{ fontSize: 11, fontWeight: 700, color: "#34d399", display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <Music size={13} /> Harmonik Voice-Leading Aktif
                  </span>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))", gap: 10 }}>
                  <select className="form-input" value={renderChannelId} onChange={(e) => setRenderChannelId(e.target.value)} disabled={rendering}>
                    <option value="">Hedef kanal...</option>
                    {channels.map((ch) => (
                      <option key={ch.channel_id} value={ch.channel_id}>{ch.name || ch.channel_id}</option>
                    ))}
                  </select>
                  <select className="form-input" value={renderMode} onChange={(e) => setRenderMode(e.target.value)} disabled={rendering}>
                    <option value="3d">3D Three.js WebGL</option>
                    <option value="2d">2D Vektör</option>
                  </select>
                  <select className="form-input" value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)} disabled={rendering}>
                    <option value="16:9">16:9 Yatay (+ Otomatik Shorts)</option>
                    <option value="9:16">9:16 Dikey</option>
                  </select>
                  <select className="form-input" value={renderTarget} onChange={(e) => setRenderTarget(e.target.value)} disabled={rendering}>
                    <option value="local">Lokal (Mac M4)</option>
                    <option value="vps">VPS (Oracle Cloud)</option>
                  </select>
                  <select className="form-input" value={autoShortsCount} onChange={(e) => setAutoShortsCount(Number(e.target.value))} disabled={rendering || aspectRatio !== "16:9"}>
                    <option value={4}>Otomatik 4 Shorts (9:16)</option>
                    <option value={3}>Otomatik 3 Shorts (9:16)</option>
                    <option value={0}>Shorts Üretme</option>
                  </select>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))", gap: 10, marginTop: 10 }}>
                  <select className="form-input" value={subjectVoiceId} onChange={(e) => setSubjectVoiceId(e.target.value)} disabled={rendering}>
                    {cleanVoices.map((v) => <option key={v.id} value={v.id}>Ali: {v.name}</option>)}
                  </select>
                  <select className="form-input" value={narratorVoiceId} onChange={(e) => setNarratorVoiceId(e.target.value)} disabled={rendering}>
                    {cleanVoices.map((v) => <option key={v.id} value={v.id}>Gözlemci: {v.name}</option>)}
                  </select>
                  <select className="form-input" value={elenaVoiceId} onChange={(e) => setElenaVoiceId(e.target.value)} disabled={rendering}>
                    {cleanVoices.map((v) => <option key={v.id} value={v.id}>Elena: {v.name}</option>)}
                  </select>
                  <select className="form-input" value={kaptanVoiceId} onChange={(e) => setKaptanVoiceId(e.target.value)} disabled={rendering}>
                    {cleanVoices.map((v) => <option key={v.id} value={v.id}>Kaptan: {v.name}</option>)}
                  </select>
                </div>

                <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginTop: 12, fontSize: 12.5 }}>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                    <input type="checkbox" checked={includeIntro} onChange={(e) => setIncludeIntro(e.target.checked)} />
                    25 sn 3D Evren → Çip İntrosu Ekle (AI&apos;dan İzole)
                  </label>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                    <input type="checkbox" checked={useConnectomeBgm} onChange={(e) => setUseConnectomeBgm(e.target.checked)} />
                    Sinek Beyni Harmonik Arka Plan Müziği
                  </label>
                </div>

                <div style={{ display: "flex", gap: 10, marginTop: 12, flexWrap: "wrap" }}>
                  <input
                    className="form-input"
                    style={{ flex: "1 1 320px" }}
                    value={episodeTitle}
                    onChange={(e) => setEpisodeTitle(e.target.value)}
                    placeholder="Bölüm Başlığı"
                  />
                  <button
                    className="btn btn-primary"
                    onClick={handleRenderEpisode}
                    disabled={rendering || !renderChannelId || selectedDays.length === 0}
                  >
                    {rendering ? <Loader2 size={15} className="spin" /> : <Film size={15} />}
                    3D Bölüm + 4 Shorts Üret (yüklenecek)
                  </button>
                </div>

                {renderExec && (
                  <div style={{ marginTop: 14, padding: 12, borderRadius: 10, background: "rgba(15,23,42,0.5)", border: "1px solid var(--border-subtle)" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, fontWeight: 700 }}>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                        {renderExec.status === "success" ? <CheckCircle2 size={15} color="var(--success)" /> : <Loader2 size={15} className="spin" />}
                        {renderExec.message}
                      </span>
                      <span>%{renderExec.progress || 0}</span>
                    </div>
                    {renderExec.video_path && (
                      <div style={{ marginTop: 10 }}>
                        <video controls playsInline src={`/api/video-file?path=${encodeURIComponent(renderExec.video_path)}`} style={{ width: "min(100%, 480px)", borderRadius: 8, background: "#000" }} />
                      </div>
                    )}
                    {Array.isArray(renderExec.shorts) && renderExec.shorts.length > 0 && (
                      <div style={{ marginTop: 10, fontSize: 12, color: "#34d399" }}>
                        Üretilen Shorts ({renderExec.shorts.length} adet): {renderExec.shorts.map((s) => s.title).join(" · ")}
                      </div>
                    )}
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
