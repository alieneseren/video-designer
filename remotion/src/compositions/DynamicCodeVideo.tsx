import React, { useMemo } from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
  staticFile,
  Audio,
} from "remotion";
import { Activity, Sparkles, TrendingUp, Terminal, Shield, Zap, Cpu, Radio, BarChart3 } from "lucide-react";
import { DynamicCodeVideoProps } from "../types";

export const DynamicCodeVideo: React.FC<DynamicCodeVideoProps> = ({
  title = "HIGH VOLTAGE MOMENT",
  channelName = "6GTAmes",
  stylePreset = "kinetic_typography",
  isVertical = true,
  audioPath,
  primaryColor = "#8b5cf6",
  accentColor = "#06b6d4",
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();

  // Background subtle grid pulse
  const gridGlow = interpolate(
    Math.sin(frame / 20),
    [-1, 1],
    [0.15, 0.35]
  );

  // Main spring entrance
  const entranceSpring = spring({
    frame,
    fps,
    config: { damping: 12, stiffness: 100, mass: 0.8 },
  });

  const words = useMemo(() => {
    return (title || "").split(" ");
  }, [title]);

  // Audio asset reference
  const resolvedAudio = useMemo(() => {
    if (!audioPath) return null;
    if (audioPath.startsWith("http://") || audioPath.startsWith("https://")) return audioPath;
    return staticFile(audioPath);
  }, [audioPath]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "#080c14",
        color: "#f8fafc",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "space-between",
        padding: isVertical ? "60px 40px" : "40px 60px",
        boxSizing: "border-box",
        position: "relative",
        overflow: "hidden",
      }}
    >
      {resolvedAudio && <Audio src={resolvedAudio} />}

      {/* Cyberpunk Grid Background */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `
            linear-gradient(to right, rgba(139, 92, 246, ${gridGlow * 0.4}) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(6, 182, 212, ${gridGlow * 0.4}) 1px, transparent 1px)
          `,
          backgroundSize: "60px 60px",
          pointerEvents: "none",
        }}
      />

      {/* Ambient Gradient Glows */}
      <div
        style={{
          position: "absolute",
          top: "-15%",
          left: "20%",
          width: "500px",
          height: "500px",
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(139, 92, 246, 0.35) 0%, transparent 70%)",
          filter: "blur(60px)",
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: "-15%",
          right: "20%",
          width: "450px",
          height: "450px",
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(6, 182, 212, 0.3) 0%, transparent 70%)",
          filter: "blur(60px)",
          pointerEvents: "none",
        }}
      />

      {/* Top Header Badge */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          width: "100%",
          zIndex: 10,
          opacity: entranceSpring,
          transform: `translateY(${(1 - entranceSpring) * -20}px)`,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "10px",
            background: "rgba(15, 23, 42, 0.75)",
            border: "1px solid rgba(139, 92, 246, 0.4)",
            borderRadius: "30px",
            padding: "8px 18px",
            boxShadow: "0 0 20px rgba(139, 92, 246, 0.2)",
          }}
        >
          <Zap size={18} color="#06b6d4" />
          <span style={{ fontSize: "14px", fontWeight: 700, letterSpacing: "0.08em", color: "#f8fafc" }}>
            @{channelName.toUpperCase()}
          </span>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            background: "rgba(6, 182, 212, 0.15)",
            border: "1px solid rgba(6, 182, 212, 0.4)",
            borderRadius: "20px",
            padding: "6px 14px",
            fontFamily: "monospace",
            fontSize: "12px",
            color: "#38bdf8",
          }}
        >
          <span
            style={{
              width: "7px",
              height: "7px",
              borderRadius: "50%",
              background: "#10b981",
              boxShadow: "0 0 8px #10b981",
            }}
          />
          60 FPS ULTRA MOTION
        </div>
      </div>

      {/* Center Dynamic Content Area */}
      <div
        style={{
          flex: 1,
          width: "100%",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          zIndex: 10,
          position: "relative",
        }}
      >
        {stylePreset === "finance_charts" && (
          <FinanceChartComponent frame={frame} isVertical={isVertical} />
        )}

        {stylePreset === "saas_terminal" && (
          <TerminalMockupComponent frame={frame} topic={title} />
        )}

        {stylePreset === "gaming_hud" && (
          <GamingHudComponent frame={frame} topic={title} />
        )}

        {/* Default & Kinetic Typography View */}
        {(stylePreset === "kinetic_typography" || stylePreset === "bio_ai_infographic" || stylePreset === "custom_prompt") && (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "center",
              gap: "14px",
              maxWidth: isVertical ? "90%" : "80%",
              textAlign: "center",
            }}
          >
            {words.map((w, idx) => {
              const wordDelay = idx * 6;
              const wSpring = spring({
                frame: Math.max(0, frame - wordDelay),
                fps,
                config: { damping: 10, stiffness: 120 },
              });
              const isHighlight = idx % 2 === 1;

              return (
                <span
                  key={idx}
                  style={{
                    fontSize: isVertical ? "46px" : "64px",
                    fontWeight: 900,
                    textTransform: "uppercase",
                    letterSpacing: "-0.02em",
                    opacity: wSpring,
                    transform: `scale(${interpolate(wSpring, [0, 1], [0.5, 1])}) translateY(${interpolate(wSpring, [0, 1], [25, 0])}px)`,
                    color: isHighlight ? "#06b6d4" : "#ffffff",
                    textShadow: isHighlight
                      ? "0 0 30px rgba(6, 182, 212, 0.8), 0 0 10px rgba(6, 182, 212, 0.4)"
                      : "0 4px 20px rgba(0, 0, 0, 0.8)",
                  }}
                >
                  {w}
                </span>
              );
            })}
          </div>
        )}
      </div>

      {/* Bottom Footer Telemetry */}
      <div
        style={{
          width: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          zIndex: 10,
          opacity: 0.85,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "12px", color: "#94a3b8" }}>
          <Activity size={15} color="#8b5cf6" />
          <span>REMOTION SYNTHESIZER</span>
        </div>

        {/* Dynamic Frame Progress Bar */}
        <div
          style={{
            flex: 1,
            margin: "0 24px",
            height: "4px",
            background: "rgba(255, 255, 255, 0.1)",
            borderRadius: "2px",
            overflow: "hidden",
          }}
        >
          <div
            style={{
              height: "100%",
              width: `${(frame / durationInFrames) * 100}%`,
              background: "linear-gradient(90deg, #8b5cf6, #06b6d4)",
              borderRadius: "2px",
            }}
          />
        </div>

        <span style={{ fontFamily: "monospace", fontSize: "11px", color: "#64748b" }}>
          {frame}/{durationInFrames}
        </span>
      </div>
    </div>
  );
};

// ── Financial Chart Preset Sub-Component ────────────────────────
const FinanceChartComponent: React.FC<{ frame: number; isVertical: boolean }> = ({ frame, isVertical }) => {
  const bars = [45, 62, 55, 80, 95, 88, 120, 140, 132, 175, 210, 195, 240, 280];
  const animatedProgress = interpolate(frame, [0, 90], [0, bars.length], { extrapolateRight: "clamp" });

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: "24px",
        width: "100%",
      }}
    >
      <div style={{ display: "flex", alignItems: "baseline", gap: "10px" }}>
        <span style={{ fontSize: "52px", fontWeight: 900, color: "#10b981", textShadow: "0 0 25px rgba(16, 185, 129, 0.6)" }}>
          +{interpolate(frame, [0, 120], [0, 482], { extrapolateRight: "clamp" }).toFixed(0)}%
        </span>
        <TrendingUp size={36} color="#10b981" />
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "center",
          gap: isVertical ? "8px" : "16px",
          height: "220px",
          width: "90%",
          padding: "20px",
          background: "rgba(15, 23, 42, 0.6)",
          borderRadius: "16px",
          border: "1px solid rgba(16, 185, 129, 0.3)",
        }}
      >
        {bars.map((h, i) => {
          const visible = i <= animatedProgress;
          const currentHeight = visible ? (h * 0.7) : 0;
          return (
            <div
              key={i}
              style={{
                flex: 1,
                maxWidth: "24px",
                height: `${currentHeight}px`,
                background: i === bars.length - 1 ? "#10b981" : "linear-gradient(180deg, #34d399, #059669)",
                borderRadius: "4px 4px 0 0",
                boxShadow: i === bars.length - 1 ? "0 0 15px #10b981" : "none",
                transition: "height 0.2s ease",
              }}
            />
          );
        })}
      </div>
    </div>
  );
};

// ── Terminal Mockup Component ──────────────────────────────────
const TerminalMockupComponent: React.FC<{ frame: number; topic: string }> = ({ frame, topic }) => {
  const codeLines = [
    `// Initializing autonomous engine for ${topic}`,
    `import { NeuralNet, QuantumCore } from '@deepmind/engine';`,
    `const pipeline = new QuantumCore({ mode: 'ultra_fast' });`,
    `await pipeline.executeClustering(); // 100x Speedup`,
    `console.log('✅ All burst targets compiled successfully!');`,
  ];

  const visibleLines = Math.min(codeLines.length, Math.floor(frame / 20) + 1);

  return (
    <div
      style={{
        width: "90%",
        maxWidth: "540px",
        background: "#0d1117",
        borderRadius: "12px",
        border: "1px solid #30363d",
        overflow: "hidden",
        boxShadow: "0 16px 40px rgba(0, 0, 0, 0.6)",
      }}
    >
      <div
        style={{
          background: "#161b22",
          padding: "10px 14px",
          display: "flex",
          alignItems: "center",
          gap: "8px",
          borderBottom: "1px solid #30363d",
        }}
      >
        <div style={{ width: "10px", height: "10px", borderRadius: "50%", background: "#ff5f56" }} />
        <div style={{ width: "10px", height: "10px", borderRadius: "50%", background: "#ffbd2e" }} />
        <div style={{ width: "10px", height: "10px", borderRadius: "50%", background: "#27c93f" }} />
        <span style={{ fontSize: "11px", color: "#8b949e", marginLeft: "10px", fontFamily: "monospace" }}>
          terminal@6gtames:~
        </span>
      </div>

      <div style={{ padding: "18px", fontFamily: "monospace", fontSize: "13px", lineHeight: "1.7" }}>
        {codeLines.slice(0, visibleLines).map((line, idx) => (
          <div key={idx} style={{ color: line.startsWith("//") ? "#8b949e" : line.includes("import") ? "#ff7b72" : "#79c0ff" }}>
            {line}
          </div>
        ))}
      </div>
    </div>
  );
};

// ── Gaming HUD Component ────────────────────────────────────────
const GamingHudComponent: React.FC<{ frame: number; topic: string }> = ({ frame, topic }) => {
  const health = 100;
  const clutchCount = interpolate(frame, [0, 80], [0, 3], { extrapolateRight: "clamp" }).toFixed(0);

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: "20px",
        width: "90%",
      }}
    >
      <div
        style={{
          background: "rgba(236, 72, 153, 0.15)",
          border: "2px solid #ec4899",
          borderRadius: "8px",
          padding: "10px 24px",
          color: "#f472b6",
          fontWeight: 900,
          fontSize: "28px",
          letterSpacing: "0.1em",
          boxShadow: "0 0 25px rgba(236, 72, 153, 0.4)",
        }}
      >
        CLUTCH STREAK: x{clutchCount}
      </div>

      <div style={{ fontSize: "32px", fontWeight: 800, textAlign: "center", color: "#f8fafc" }}>
        {topic}
      </div>
    </div>
  );
};
