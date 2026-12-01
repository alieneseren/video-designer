import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Audio,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
  staticFile,
} from "remotion";
import {
  SatireStickmanShortsProps,
  SatireSceneItem,
  SatirePuppetConfig,
  SatireDocumentHighlight,
  SetpieceType,
  PuppetPose,
} from "../types";

// =========================================================================
// 1. CARICATURE PUPPET COMPONENT (2.5D ARDY Kinematics)
// =========================================================================

interface PuppetProps {
  config: SatirePuppetConfig;
  frame: number;
  fps: number;
}

const CaricaturePuppet: React.FC<PuppetProps> = ({ config, frame, fps }) => {
  const { archetype, name, pose, headImagePath, outfit, scale = 1.0, positionX = 50, positionY = 60, isFlipped = false, holdingProp } = config;

  // ARDY Kinematic Cycle Simulators (3D bone translation & rotation)
  const bounce = Math.sin((frame / fps) * Math.PI * 4) * 8;
  const armSwing = Math.sin((frame / fps) * Math.PI * 3) * 15;
  const mouthOpen = Math.abs(Math.sin((frame / fps) * Math.PI * 6)) > 0.45;
  const eyeBlink = frame % 90 > 85;

  // Pose-specific transforms
  let headTilt = 0;
  let bodyBend = 0;
  let leftArmAngle = -20 + armSwing;
  let rightArmAngle = 20 - armSwing;
  let fallRotate = 0;
  let fallTranslateY = 0;

  if (pose === "keynote_preach") {
    leftArmAngle = -45 + Math.sin(frame / 8) * 10;
    rightArmAngle = 55 + Math.cos(frame / 8) * 15;
    headTilt = Math.sin(frame / 12) * 5;
  } else if (pose === "boardroom_sweat") {
    headTilt = Math.sin(frame / 4) * 8;
    leftArmAngle = -60 + Math.sin(frame / 3) * 15;
    rightArmAngle = -50 + Math.cos(frame / 3) * 15;
    bodyBend = 10;
  } else if (pose === "chess_collapse") {
    const fallProgress = spring({ frame: Math.max(0, frame - 10), fps, config: { damping: 12, stiffness: 80 } });
    fallRotate = interpolate(fallProgress, [0, 1], [0, 75]);
    fallTranslateY = interpolate(fallProgress, [0, 1], [0, 140]);
  } else if (pose === "accusing") {
    rightArmAngle = 75;
    headTilt = -6;
  }

  // Outfit styling
  const jacketColor = outfit === "leather_jacket" ? "#1a1a1a" : outfit === "suit_tie" ? "#1e293b" : "#475569";
  const collarColor = outfit === "leather_jacket" ? "#333333" : "#ffffff";
  const skinTone = "#ffd1a4";

  return (
    <div
      style={{
        position: "absolute",
        left: `${positionX}%`,
        top: `${positionY}%`,
        transform: `translate(-50%, -50%) scale(${scale}) scaleX(${isFlipped ? -1 : 1}) rotate(${fallRotate}deg) translateY(${fallTranslateY + bounce}px)`,
        transformOrigin: "bottom center",
        width: 320,
        height: 520,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        zIndex: 20,
        filter: "drop-shadow(0 20px 25px rgba(0,0,0,0.6))",
      }}
    >
      {/* 1. CARICATURE HEAD */}
      <div
        style={{
          position: "relative",
          width: 170,
          height: 190,
          transform: `rotate(${headTilt}deg)`,
          transformOrigin: "bottom center",
          zIndex: 5,
        }}
      >
        {headImagePath ? (
          <img
            src={staticFile(headImagePath)}
            alt={name}
            style={{ width: "100%", height: "100%", objectFit: "contain" }}
          />
        ) : (
          /* Bespoke Stylized Vector Caricature Head */
          <svg viewBox="0 0 160 180" style={{ width: "100%", height: "100%" }}>
            {/* Hair / Style Archetype */}
            {archetype === "tech_ceo" ? (
              // Silver layered tech CEO hair
              <path
                d="M 25 70 C 20 20, 60 5, 135 15 C 145 40, 140 70, 135 75 C 115 45, 60 40, 25 70 Z"
                fill="#94a3b8"
                stroke="#64748b"
                strokeWidth="4"
              />
            ) : (
              // Slicked Wall St hair
              <path
                d="M 30 65 C 25 15, 80 5, 130 20 C 135 45, 130 65, 125 70 C 100 45, 55 45, 30 65 Z"
                fill="#1e293b"
                stroke="#0f172a"
                strokeWidth="4"
              />
            )}

            {/* Face base */}
            <ellipse cx="80" cy="95" rx="55" ry="65" fill={skinTone} stroke="#c28854" strokeWidth="3" />

            {/* Glasses for Tech CEO */}
            {archetype === "tech_ceo" && (
              <g stroke="#0f172a" strokeWidth="4" fill="none">
                <rect x="42" y="78" width="30" height="24" rx="4" fill="rgba(255,255,255,0.3)" />
                <rect x="88" y="78" width="30" height="24" rx="4" fill="rgba(255,255,255,0.3)" />
                <line x1="72" y1="88" x2="88" y2="88" />
                <line x1="28" y1="85" x2="42" y2="88" />
                <line x1="118" y1="88" x2="132" y2="85" />
              </g>
            )}

            {/* Eyes */}
            {!eyeBlink ? (
              <>
                <ellipse cx="57" cy="90" rx="5" ry="6" fill="#0f172a" />
                <ellipse cx="103" cy="90" rx="5" ry="6" fill="#0f172a" />
                <circle cx="55" cy="88" r="1.5" fill="#ffffff" />
                <circle cx="101" cy="88" r="1.5" fill="#ffffff" />
              </>
            ) : (
              <>
                <line x1="52" y1="90" x2="62" y2="90" stroke="#0f172a" strokeWidth="3" />
                <line x1="98" y1="90" x2="108" y2="90" stroke="#0f172a" strokeWidth="3" />
              </>
            )}

            {/* Eyebrows */}
            <path
              d={pose === "boardroom_sweat" ? "M 48 78 Q 57 84 66 80" : "M 48 76 Q 57 72 66 75"}
              stroke="#0f172a"
              strokeWidth="4"
              strokeLinecap="round"
              fill="none"
            />
            <path
              d={pose === "boardroom_sweat" ? "M 94 80 Q 103 84 112 78" : "M 94 75 Q 103 72 112 76"}
              stroke="#0f172a"
              strokeWidth="4"
              strokeLinecap="round"
              fill="none"
            />

            {/* Mouth (Lip-synced flap) */}
            {mouthOpen ? (
              <ellipse cx="80" cy="128" rx="10" ry="9" fill="#881337" stroke="#4c0519" strokeWidth="2" />
            ) : (
              <path d="M 68 126 Q 80 134 92 126" stroke="#4c0519" strokeWidth="3.5" strokeLinecap="round" fill="none" />
            )}

            {/* Sweat drops for nervous pose */}
            {pose === "boardroom_sweat" && (
              <path
                d="M 125 75 Q 132 85 125 90 Q 118 85 125 75 Z"
                fill="#38bdf8"
                opacity="0.85"
                transform={`translate(0, ${(frame * 2) % 25})`}
              />
            )}
          </svg>
        )}
      </div>

      {/* 2. BODY & OUTFIT (2.5D Stylized Torso) */}
      <div
        style={{
          position: "relative",
          width: 130,
          height: 160,
          marginTop: -20,
          transform: `rotate(${bodyBend}deg)`,
          zIndex: 4,
        }}
      >
        <svg viewBox="0 0 130 160" style={{ width: "100%", height: "100%" }}>
          {/* Torso Jacket/Suit */}
          <path
            d="M 30 15 L 100 15 L 115 130 L 15 130 Z"
            fill={jacketColor}
            stroke="#0f172a"
            strokeWidth="4"
          />

          {/* Collar & Zipper/Tie */}
          {outfit === "suit_tie" ? (
            <>
              {/* White Shirt Collar */}
              <polygon points="65,15 45,50 65,65 85,50" fill="#ffffff" />
              {/* Red Power Tie */}
              <polygon points="61,50 69,50 72,110 65,125 58,110" fill="#dc2626" />
            </>
          ) : (
            <>
              {/* Leather Jacket Zippers & Flaps */}
              <line x1="65" y1="15" x2="65" y2="130" stroke="#94a3b8" strokeWidth="3" strokeDasharray="4,2" />
              <polygon points="45,15 65,45 55,50 35,20" fill={collarColor} stroke="#0f172a" strokeWidth="2" />
              <polygon points="85,15 65,45 75,50 95,20" fill={collarColor} stroke="#0f172a" strokeWidth="2" />
            </>
          )}

          {/* Arms */}
          {/* Left Arm */}
          <g transform={`rotate(${leftArmAngle}, 28, 25)`}>
            <rect x="15" y="20" width="16" height="85" rx="8" fill={jacketColor} stroke="#0f172a" strokeWidth="3" />
            <circle cx="23" cy="110" r="10" fill={skinTone} stroke="#c28854" strokeWidth="2.5" />
          </g>

          {/* Right Arm */}
          <g transform={`rotate(${rightArmAngle}, 102, 25)`}>
            <rect x="99" y="20" width="16" height="85" rx="8" fill={jacketColor} stroke="#0f172a" strokeWidth="3" />
            <circle cx="107" cy="110" r="10" fill={skinTone} stroke="#c28854" strokeWidth="2.5" />

            {/* Holding Prop attached to Right Hand */}
            {holdingProp === "gpu_chip" && (
              <g transform="translate(95, 95)">
                <rect x="0" y="0" width="34" height="34" rx="4" fill="#15803d" stroke="#22c55e" strokeWidth="3" />
                <rect x="8" y="8" width="18" height="18" fill="#eab308" />
                {/* Glow ring */}
                <circle cx="17" cy="17" r="22" stroke="#22c55e" strokeWidth="2" fill="none" opacity="0.6" />
              </g>
            )}

            {holdingProp === "money_bag" && (
              <g transform="translate(90, 95)">
                <ellipse cx="18" cy="22" rx="18" ry="16" fill="#854d0e" stroke="#ca8a04" strokeWidth="3" />
                <text x="12" y="27" fill="#fef08a" fontSize="16" fontWeight="bold">$</text>
              </g>
            )}

            {holdingProp === "gavel" && (
              <g transform="translate(90, 85) rotate(-35)">
                <line x1="10" y1="10" x2="10" y2="45" stroke="#78350f" strokeWidth="6" />
                <rect x="-2" y="0" width="24" height="14" rx="3" fill="#92400e" stroke="#451a03" strokeWidth="2" />
              </g>
            )}
          </g>
        </svg>
      </div>

      {/* 3. LEGS & SHOES */}
      <div style={{ display: "flex", gap: 18, marginTop: -8, zIndex: 3 }}>
        <div style={{ width: 18, height: 110, background: "#0f172a", borderRadius: 8 }}>
          <div style={{ width: 28, height: 16, background: "#ffffff", borderRadius: "8px 12px 4px 4px", marginTop: 98, marginLeft: -5, border: "2px solid #cbd5e1" }} />
        </div>
        <div style={{ width: 18, height: 110, background: "#0f172a", borderRadius: 8 }}>
          <div style={{ width: 28, height: 16, background: "#ffffff", borderRadius: "8px 12px 4px 4px", marginTop: 98, marginLeft: -2, border: "2px solid #cbd5e1" }} />
        </div>
      </div>

      {/* Name Badge */}
      <div
        style={{
          marginTop: 15,
          padding: "4px 14px",
          background: "rgba(15, 23, 42, 0.85)",
          border: "2px solid #38bdf8",
          borderRadius: 16,
          color: "#f8fafc",
          fontSize: 14,
          fontWeight: 800,
          textTransform: "uppercase",
          letterSpacing: 1.5,
        }}
      >
        {name}
      </div>
    </div>
  );
};

// =========================================================================
// 2. PROCEDURAL SETPIECES (Crayon Capital Metaphors)
// =========================================================================

const MetaphorChessboard: React.FC<{ frame: number }> = ({ frame }) => {
  const tiltProgress = Math.sin(frame / 40) * 4;
  return (
    <AbsoluteFill style={{ perspective: 1200, overflow: "hidden" }}>
      {/* Volumetric Spotlight Cone */}
      <div
        style={{
          position: "absolute",
          top: -200,
          left: "50%",
          transform: "translateX(-50%)",
          width: 800,
          height: 1200,
          background: "radial-gradient(circle at 50% 0%, rgba(204, 255, 0, 0.18), transparent 70%)",
          pointerEvents: "none",
          zIndex: 2,
        }}
      />

      {/* 3D Checkered Floor */}
      <div
        style={{
          position: "absolute",
          bottom: -150,
          left: "-50%",
          width: "200%",
          height: 900,
          transform: `rotateX(68deg) rotateZ(${tiltProgress}deg)`,
          backgroundImage: `
            linear-gradient(45deg, #090d16 25%, transparent 25%),
            linear-gradient(-45deg, #090d16 25%, transparent 25%),
            linear-gradient(45deg, transparent 75%, #090d16 75%),
            linear-gradient(-45deg, transparent 75%, #090d16 75%)
          `,
          backgroundColor: "#161e2e",
          backgroundSize: "140px 140px",
          borderTop: "3px solid #38bdf8",
          boxShadow: "inset 0 100px 150px #020617",
        }}
      />
    </AbsoluteFill>
  );
};

const CorporateBoardroom: React.FC<{ frame: number }> = ({ frame }) => {
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {/* Giant Background Wall Screen with Stock Ticker / Email */}
      <div
        style={{
          position: "absolute",
          top: 80,
          left: "50%",
          transform: "translateX(-50%)",
          width: "88%",
          height: 520,
          background: "linear-gradient(180deg, #0f172a 0%, #020617 100%)",
          border: "3px solid #1e293b",
          borderRadius: 24,
          boxShadow: "0 25px 50px -12px rgba(0, 0, 0, 0.7)",
          padding: 30,
          display: "flex",
          flexDirection: "column",
          gap: 16,
          zIndex: 1,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "2px solid #334155", paddingBottom: 12 }}>
          <span style={{ color: "#ef4444", fontWeight: 900, letterSpacing: 2 }}>CONFIDENTIAL BOARD MEMO</span>
          <span style={{ color: "#94a3b8", fontSize: 14 }}>CLASSIFIED // EYES ONLY</span>
        </div>
        {/* Animated Stock / Panic Bars */}
        <div style={{ display: "flex", alignItems: "flex-end", height: 180, gap: 16, padding: "20px 0" }}>
          {[90, 75, 82, 60, 45, 30, 15].map((h, i) => (
            <div
              key={i}
              style={{
                flex: 1,
                height: `${h}%`,
                background: i > 3 ? "linear-gradient(180deg, #ef4444, #7f1d1d)" : "linear-gradient(180deg, #22c55e, #14532d)",
                borderRadius: "6px 6px 0 0",
                transform: `scaleY(${Math.min(1, frame / 15 + i * 0.1)})`,
                transformOrigin: "bottom",
              }}
            />
          ))}
        </div>
      </div>

      {/* Boardroom Mahogany Table */}
      <div
        style={{
          position: "absolute",
          bottom: 120,
          left: "-10%",
          width: "120%",
          height: 280,
          background: "linear-gradient(180deg, #3f1d0b 0%, #1c0a00 100%)",
          borderRadius: "180px 180px 0 0",
          boxShadow: "inset 0 10px 25px rgba(255,255,255,0.1), 0 -20px 40px rgba(0,0,0,0.8)",
          borderTop: "3px solid #78350f",
          zIndex: 5,
        }}
      >
        {/* Laptops on table */}
        <div style={{ display: "flex", justifyContent: "space-around", marginTop: 40, padding: "0 60px" }}>
          {[0, 1, 2, 3].map((idx) => (
            <div key={idx} style={{ width: 65, height: 45, background: "#475569", borderRadius: "6px 6px 0 0", border: "2px solid #94a3b8" }}>
              <div style={{ width: "100%", height: "80%", background: "#0284c7", opacity: 0.85 }} />
            </div>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const KeynoteStage: React.FC<{ frame: number }> = ({ frame }) => {
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {/* Dark Auditorium with Stage Lighting */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: "100%",
          height: "100%",
          background: "radial-gradient(ellipse at 50% 30%, #0c192c 0%, #020617 80%)",
        }}
      />
      {/* Beaming Stage Lights */}
      <div
        style={{
          position: "absolute",
          top: -100,
          left: "20%",
          width: 250,
          height: 1100,
          background: "linear-gradient(135deg, rgba(56, 189, 248, 0.25) 0%, transparent 80%)",
          transform: "rotate(-15deg)",
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          top: -100,
          right: "20%",
          width: 250,
          height: 1100,
          background: "linear-gradient(-135deg, rgba(204, 255, 0, 0.2) 0%, transparent 80%)",
          transform: "rotate(15deg)",
          pointerEvents: "none",
        }}
      />

      {/* Stage Floor */}
      <div
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          width: "100%",
          height: 380,
          background: "linear-gradient(180deg, #1e293b 0%, #0f172a 100%)",
          borderTop: "4px solid #38bdf8",
        }}
      />

      {/* Audience Smartphone Silhouettes filming */}
      <div
        style={{
          position: "absolute",
          bottom: -20,
          left: 0,
          width: "100%",
          height: 180,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-end",
          padding: "0 20px",
          zIndex: 30,
        }}
      >
        {[0, 1, 2, 3, 4, 5, 6].map((k) => (
          <div key={k} style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
            <div style={{ width: 36, height: 60, background: "#020617", border: "2px solid #38bdf8", borderRadius: 6, display: "flex", justifyContent: "center", alignItems: "center" }}>
              <div style={{ width: 14, height: 14, borderRadius: "50%", background: "#ef4444", boxShadow: "0 0 10px #ef4444" }} />
            </div>
            <div style={{ width: 75, height: 80, background: "#020617", borderRadius: "50% 50% 0 0" }} />
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};

// =========================================================================
// 3. KINETIC DOCUMENT & HIGHLIGHTER ENGINE (Evidence Zoom)
// =========================================================================

interface DocumentProps {
  document: SatireDocumentHighlight;
  frame: number;
  fps: number;
}

const KineticDocumentHighlight: React.FC<DocumentProps> = ({ document, frame, fps }) => {
  const { documentTitle, documentSnippet, highlightWords, highlighterColor = "lime", stampText = "SUBPOENA", stampColor = "red" } = document;

  // Animated highlighter sweep
  const sweepProgress = interpolate(frame, [5, 25], [0, 100], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const stampProgress = spring({ frame: Math.max(0, frame - 18), fps, config: { damping: 9, stiffness: 120 } });

  const hlColors = {
    lime: "rgba(204, 255, 0, 0.65)",
    cyan: "rgba(0, 240, 255, 0.65)",
    magenta: "rgba(255, 0, 85, 0.65)",
    yellow: "rgba(253, 224, 71, 0.7)",
  };

  const stampColorStyles = {
    red: { border: "#dc2626", text: "#ef4444", bg: "rgba(239, 68, 68, 0.15)" },
    orange: { border: "#ea580c", text: "#f97316", bg: "rgba(249, 115, 22, 0.15)" },
    purple: { border: "#9333ea", text: "#a855f7", bg: "rgba(168, 85, 247, 0.15)" },
  };

  return (
    <div
      style={{
        position: "absolute",
        top: 220,
        left: "50%",
        transform: "translateX(-50%)",
        width: 900,
        background: "#ffffff",
        borderRadius: 20,
        padding: "40px 48px",
        boxShadow: "0 30px 60px rgba(0,0,0,0.8), 0 0 0 1px rgba(255,255,255,0.2)",
        zIndex: 25,
        color: "#0f172a",
        fontFamily: "'Courier New', Courier, monospace",
      }}
    >
      {/* Header Bar */}
      <div style={{ display: "flex", justifyContent: "space-between", borderBottom: "3px solid #0f172a", paddingBottom: 16, marginBottom: 24 }}>
        <span style={{ fontWeight: 900, fontSize: 22, letterSpacing: 1.5 }}>EXHIBIT 14-B // {documentTitle}</span>
        <span style={{ fontSize: 16, fontWeight: 700, color: "#64748b" }}>SEC ENFORCEMENT DIVISION</span>
      </div>

      {/* Snippet with kinetic highlighter */}
      <div style={{ fontSize: 28, lineHeight: 1.6, fontWeight: 700, position: "relative" }}>
        <span>{documentSnippet} </span>

        {/* Highlighted text container */}
        <span style={{ position: "relative", display: "inline", padding: "0 6px" }}>
          <span
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              bottom: 0,
              width: `${sweepProgress}%`,
              backgroundColor: hlColors[highlighterColor],
              borderRadius: 6,
              zIndex: 0,
              transition: "width 0.1s linear",
            }}
          />
          <span style={{ position: "relative", zIndex: 1, color: "#000000", fontWeight: 900 }}>
            {highlightWords.join(" ")}
          </span>
        </span>
      </div>

      {/* Heavy Slamming Rubber Stamp */}
      {stampProgress > 0 && (
        <div
          style={{
            position: "absolute",
            bottom: 30,
            right: 50,
            transform: `scale(${interpolate(stampProgress, [0, 1], [3.2, 1])}) rotate(-14deg)`,
            border: `6px solid ${stampColorStyles[stampColor].border}`,
            backgroundColor: stampColorStyles[stampColor].bg,
            color: stampColorStyles[stampColor].text,
            padding: "10px 28px",
            borderRadius: 12,
            fontSize: 42,
            fontWeight: 900,
            letterSpacing: 4,
            textTransform: "uppercase",
            fontFamily: "Impact, sans-serif",
            opacity: stampProgress,
            boxShadow: "0 10px 25px rgba(0,0,0,0.3)",
          }}
        >
          {stampText}
        </div>
      )}
    </div>
  );
};

// =========================================================================
// 4. MAIN SATIRE COMPOSITION ROOT
// =========================================================================

export const SatireStickmanShorts: React.FC<SatireStickmanShortsProps> = ({
  title,
  channelBadge = "SATIRE CAPITAL",
  audioPath,
  bgmPath,
  bgmVolume = 0.15,
  scenes,
  subtitles,
  fps = 30,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();

  // Find active scene
  const activeScene = useMemo(() => {
    return scenes.find(
      (s) => frame >= s.startFrame && frame < s.startFrame + s.durationInFrames
    ) || scenes[0];
  }, [scenes, frame]);

  const sceneLocalFrame = activeScene ? frame - activeScene.startFrame : 0;

  // Active Subtitle
  const activeSubtitle = useMemo(() => {
    return subtitles.find(
      (s) => frame >= s.startFrame && frame < s.startFrame + s.durationInFrames
    );
  }, [subtitles, frame]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#020617", fontFamily: "Montserrat, sans-serif" }}>
      {/* 1. Procedural Setpiece Background */}
      {activeScene.setpiece === "chessboard" && <MetaphorChessboard frame={sceneLocalFrame} />}
      {activeScene.setpiece === "boardroom" && <CorporateBoardroom frame={sceneLocalFrame} />}
      {activeScene.setpiece === "keynote_stage" && <KeynoteStage frame={sceneLocalFrame} />}

      {/* 2. Kinetic Document Inspector */}
      {activeScene.document && (
        <KineticDocumentHighlight
          document={activeScene.document}
          frame={sceneLocalFrame}
          fps={fps}
        />
      )}

      {/* 3. Primary Puppet (Jensen / CEO / Stickman) */}
      {activeScene.puppet && (
        <CaricaturePuppet
          config={activeScene.puppet}
          frame={sceneLocalFrame}
          fps={fps}
        />
      )}

      {/* Secondary Puppet if present (e.g. opposing regulator / board member) */}
      {activeScene.secondaryPuppet && (
        <CaricaturePuppet
          config={activeScene.secondaryPuppet}
          frame={sceneLocalFrame}
          fps={fps}
        />
      )}

      {/* 4. Top Channel Badge */}
      <div
        style={{
          position: "absolute",
          top: 60,
          left: 48,
          display: "flex",
          alignItems: "center",
          gap: 12,
          padding: "10px 20px",
          backgroundColor: "rgba(15, 23, 42, 0.85)",
          backdropFilter: "blur(12px)",
          border: "2px solid #ccff00",
          borderRadius: 30,
          zIndex: 40,
        }}
      >
        <div style={{ width: 12, height: 12, borderRadius: "50%", backgroundColor: "#ccff00", boxShadow: "0 0 10px #ccff00" }} />
        <span style={{ color: "#ffffff", fontWeight: 900, fontSize: 18, letterSpacing: 1.5 }}>
          {channelBadge}
        </span>
      </div>

      {/* 5. Kinetic Grotesque Subtitles */}
      {activeSubtitle && (
        <div
          style={{
            position: "absolute",
            bottom: 180,
            left: 48,
            right: 48,
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "center",
            alignItems: "center",
            gap: 12,
            zIndex: 45,
            padding: "18px 28px",
            backgroundColor: "rgba(2, 6, 23, 0.88)",
            backdropFilter: "blur(14px)",
            borderRadius: 24,
            border: "2px solid rgba(255, 255, 255, 0.12)",
            boxShadow: "0 20px 40px rgba(0,0,0,0.8)",
          }}
        >
          {activeSubtitle.words && activeSubtitle.words.length > 0 ? (
            activeSubtitle.words.map((wItem, idx) => {
              const isWordActive = frame >= wItem.startFrame && frame <= wItem.endFrame;
              return (
                <span
                  key={idx}
                  style={{
                    fontSize: 42,
                    fontWeight: 900,
                    textTransform: "uppercase",
                    letterSpacing: 1,
                    color: isWordActive ? "#ccff00" : "#ffffff",
                    transform: isWordActive ? "scale(1.18)" : "scale(1.0)",
                    display: "inline-block",
                    transition: "all 0.08s ease-out",
                    textShadow: isWordActive ? "0 0 20px rgba(204, 255, 0, 0.8)" : "none",
                  }}
                >
                  {wItem.word}
                </span>
              );
            })
          ) : (
            <span style={{ fontSize: 38, fontWeight: 900, color: "#ffffff", textTransform: "uppercase" }}>
              {activeSubtitle.text}
            </span>
          )}
        </div>
      )}

      {/* 6. Audio Tracks */}
      {audioPath && <Audio src={staticFile(audioPath)} />}
      {bgmPath && <Audio src={staticFile(bgmPath)} volume={bgmVolume} />}
    </AbsoluteFill>
  );
};
