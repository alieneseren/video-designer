import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  cancelRender,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  Atom,
  BarChart3,
  CheckCircle2,
  Clock,
  Sparkles,
  Terminal,
  Zap,
} from "lucide-react";
import { UserGeneratedSceneProps, UserGeneratedElement, CaptionSegment } from "../types";
import { GeneratedComponent, hasCustomComponent } from "./UserGeneratedComponent";

// ── Engine-Guaranteed Word-by-Word Synchronized Subtitle Overlay ──
const CodeVideoSubtitleOverlay: React.FC<{
  captions?: CaptionSegment[];
  showSubtitles?: boolean;
  isVertical: boolean;
  stylePreset: string;
  accentColor: string;
}> = ({ captions = [], showSubtitles = true, isVertical, stylePreset, accentColor }) => {
  const frame = useCurrentFrame();
  if (!showSubtitles || !Array.isArray(captions) || captions.length === 0) {
    return null;
  }

  const activeSeg =
    captions.find((seg) => frame >= seg.startFrame && frame < seg.startFrame + seg.durationInFrames) ||
    null;

  if (!activeSeg) {
    return null;
  }

  const isNoir = stylePreset === "storybook_noir";
  const highlightCol = activeSeg.speakerColor || (isNoir ? "#fbbf24" : (accentColor || "#fbbf24"));
  const words =
    Array.isArray(activeSeg.words) && activeSeg.words.length > 0
      ? activeSeg.words
      : (activeSeg.text || "")
          .split(/\s+/)
          .filter(Boolean)
          .map((w) => ({
            word: w,
            startFrame: activeSeg.startFrame,
            endFrame: activeSeg.startFrame + Math.max(1, activeSeg.durationInFrames),
          }));

  if (words.length === 0) return null;

  return (
    <div
      style={{
        position: "absolute",
        bottom: isVertical ? 480 : 76,
        left: 0,
        right: 0,
        padding: isVertical ? "0 118px" : "0 120px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "center",
        gap: 8,
        zIndex: 90,
        pointerEvents: "none",
      }}
    >
      {activeSeg.speakerLabel && (
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            padding: "4px 14px",
            borderRadius: 999,
            background: "rgba(7, 6, 11, 0.86)",
            border: `1.5px solid ${highlightCol}`,
            color: highlightCol,
            fontSize: isVertical ? 20 : 16,
            fontWeight: 800,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            boxShadow: `0 6px 20px ${highlightCol}33`,
          }}
        >
          {activeSeg.speakerLabel}
        </div>
      )}
      <div
        style={{
          background: isNoir ? "rgba(7, 6, 11, 0.88)" : "rgba(8, 10, 18, 0.88)",
          backdropFilter: "blur(16px)",
          WebkitBackdropFilter: "blur(16px)",
          border: activeSeg.speakerColor
            ? `1.5px solid ${highlightCol}88`
            : isNoir
            ? "1px solid rgba(245, 158, 11, 0.45)"
            : "1.5px solid rgba(255, 255, 255, 0.18)",
          borderRadius: isNoir ? 16 : 20,
          padding: isVertical ? "14px 28px" : "12px 24px",
          maxWidth: isVertical ? "100%" : "82%",
          boxShadow: "0 16px 44px rgba(0, 0, 0, 0.78)",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          alignItems: "center",
          gap: "8px 18px",
          textAlign: "center",
        }}
      >
        {words.map((w, idx) => {
          const isActive = frame >= w.startFrame && frame < w.endFrame;
          const isPast = frame >= w.endFrame;
          return (
            <span
              key={`${w.startFrame}_${idx}`}
              style={{
                fontFamily: isNoir
                  ? "Georgia, 'Times New Roman', serif"
                  : "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
                fontSize: isNoir ? (isVertical ? 42 : 36) : (isVertical ? 44 : 38),
                fontWeight: isNoir ? 700 : 900,
                lineHeight: 1.24,
                padding: "0 3px",
                textTransform: isNoir ? "none" : "uppercase",
                letterSpacing: isNoir ? "0.015em" : "0.02em",
                color: isActive
                  ? highlightCol
                  : isPast
                  ? isNoir
                    ? "#fef3c7"
                    : "#ffffff"
                  : isNoir
                  ? "rgba(254, 243, 199, 0.65)"
                  : "rgba(255, 255, 255, 0.68)",
                transform: isActive ? "scale(1.04)" : "scale(1)",
                textShadow: isActive
                  ? `0 3px 12px rgba(0,0,0,0.95), 0 0 16px ${highlightCol}99`
                  : "0 2px 8px rgba(0,0,0,0.9)",
                display: "inline-block",
              }}
            >
              {w.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};

// ── Error Boundary to abort cleanly with exact error instead of silent broken output ──
class UserGeneratedErrorBoundary extends React.Component<
  { children: React.ReactNode; fallback: React.ReactNode },
  { hasError: boolean; error: Error | null }
> {
  constructor(props: any) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: any) {
    console.error("[UserGeneratedScene] Fatal render error:", error, errorInfo);
    try {
      cancelRender(error);
    } catch {
      // cancelRender may no-op outside Remotion worker context
    }
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

export const UserGeneratedScene: React.FC<UserGeneratedSceneProps> = ({
  title = "AI Motion Video",
  channelName = "",
  language = "en",
  stylePreset = "visual_explainer",
  isVertical = true,
  audioPath,
  bgmPath,
  bgmVolume = 0.13,
  media = {},
  sceneVideos = [],
  sceneDurations = [],
  hostPipVideo = "",
  presentationMode = "",
  episodeNumber = null,
  totalEpisodes = null,
  captions = [],
  showSubtitles = true,
  primaryColor = "#8b5cf6",
  accentColor = "#06b6d4",
  elements = [],
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const isTurkish = (language || "en").toLowerCase().startsWith("tr");

  const resolvedAudio = useMemo(() => {
    if (!audioPath) return null;
    if (audioPath.startsWith("http://") || audioPath.startsWith("https://")) return audioPath;
    return staticFile(audioPath);
  }, [audioPath]);

  const resolvedBgm = useMemo(() => {
    if (!bgmPath) return null;
    if (bgmPath.startsWith("http://") || bgmPath.startsWith("https://")) return bgmPath;
    return staticFile(bgmPath);
  }, [bgmPath]);

  const mediaUrls = useMemo(() => {
    const out: Record<string, string> = {};
    if (media && typeof media === "object") {
      for (const [k, v] of Object.entries(media)) {
        if (!v) continue;
        if (v.startsWith("http://") || v.startsWith("https://") || v.startsWith("data:")) {
          out[k] = v;
        } else {
          out[k] = staticFile(v);
        }
      }
    }
    return out;
  }, [media]);

  const resolvedSceneVideos = useMemo(() => {
    if (!Array.isArray(sceneVideos)) return [];
    return sceneVideos
      .filter((v): v is string => typeof v === "string" && v.trim().length > 0)
      .map((v) =>
        v.startsWith("http://") || v.startsWith("https://") || v.startsWith("data:")
          ? v
          : staticFile(v)
      );
  }, [sceneVideos]);

  const resolvedHostPip = useMemo(() => {
    if (!hostPipVideo || typeof hostPipVideo !== "string" || !hostPipVideo.trim()) return "";
    if (
      hostPipVideo.startsWith("http://") ||
      hostPipVideo.startsWith("https://") ||
      hostPipVideo.startsWith("data:")
    ) {
      return hostPipVideo;
    }
    return staticFile(hostPipVideo);
  }, [hostPipVideo]);

  const pipSize = isVertical ? 248 : 210;
  const pipLoopFrames = Math.max(24, Math.min(durationInFrames, Math.round(3.8 * fps)));
  const renderHostPipOverlay = () => {
    if (!resolvedHostPip) return null;
    return (
      <div
        style={{
          position: "absolute",
          bottom: isVertical ? 690 : 185,
          ...(isVertical ? { left: 48 } : { right: 48 }),
          width: pipSize,
          height: pipSize,
          borderRadius: 28,
          overflow: "hidden",
          border: "2.5px solid rgba(251, 191, 36, 0.85)",
          boxShadow: "0 16px 40px rgba(0,0,0,0.8), 0 0 24px rgba(245, 158, 11, 0.35)",
          backgroundColor: "#090b10",
          zIndex: 82,
        }}
      >
        <Loop durationInFrames={pipLoopFrames}>
          <OffthreadVideo
            src={resolvedHostPip}
            muted
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
        </Loop>
      </div>
    );
  };

  const bgmVolumeFn = (f: number) => {
    const safeDur = Math.max(2, durationInFrames);
    const fadeInEnd = Math.max(1, Math.min(fps * 1.2, safeDur * 0.2));
    const fadeOutStart = Math.max(fadeInEnd + 1, safeDur - fps * 1.5);
    const fadeIn = interpolate(f, [0, fadeInEnd], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    const fadeOut = interpolate(f, [fadeOutStart, safeDur], [1, 0], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    return (typeof bgmVolume === "number" ? bgmVolume : 0.13) * Math.min(fadeIn, fadeOut);
  };

  // Authoritative Blender 3D / Hybrid 2.5D klipleri varsa opak Gemini TSX sahneyi kapatamaz
  const hasAuthoritativeBlenderStage = resolvedSceneVideos.length > 0;
  const canRenderCustom = Boolean(
    !hasAuthoritativeBlenderStage &&
    hasCustomComponent &&
    typeof GeneratedComponent === "function"
  );

  if (canRenderCustom) {
    return (
      <AbsoluteFill style={{ backgroundColor: "#05070d", overflow: "hidden" }}>
        {resolvedAudio && <Audio src={resolvedAudio} />}
        {resolvedBgm && <Audio src={resolvedBgm} loop volume={bgmVolumeFn} />}
        <UserGeneratedErrorBoundary fallback={null}>
          {React.createElement(
            GeneratedComponent as unknown as React.ComponentType<any>,
            {
              title,
              channelName,
              stylePreset,
              isVertical,
              primaryColor,
              accentColor,
              elements,
              language,
              media,
              mediaUrls,
              captions,
              showSubtitles,
              sceneVideos: resolvedSceneVideos,
              sceneDurations,
              hostPipVideo: resolvedHostPip,
              presentationMode,
            }
          )}
        </UserGeneratedErrorBoundary>
        {renderHostPipOverlay()}
        <CodeVideoSubtitleOverlay
          captions={captions}
          showSubtitles={showSubtitles}
          isVertical={isVertical}
          stylePreset={stylePreset}
          accentColor={accentColor}
        />
      </AbsoluteFill>
    );
  }

  // Fallback path (preset-only or VideoConfig.elements-only) — clean, localized, zero dev watermarks
  const gridGlow = interpolate(Math.sin(frame / 20), [-1, 1], [0.15, 0.35]);
  const entranceSpring = spring({
    frame,
    fps,
    config: { damping: 12, stiffness: 100, mass: 0.8 },
  });

  const words = useMemo(() => (title || "").split(" ").filter(Boolean), [title]);
  const progressRatio = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const mediaValues = Object.values(mediaUrls);
  const firstMediaUrl = mediaValues.length > 0 ? mediaValues[0] : null;
  const hasActiveSubtitles = Boolean(showSubtitles && captions && captions.length > 0);

  const renderElementsTimeline = (items: UserGeneratedElement[]) => {
    const count = items.length;
    const activeIdx = items.findIndex((el, i) => {
      const start =
        typeof el.frameStart === "number"
          ? el.frameStart
          : Math.floor((i / count) * durationInFrames);
      const end =
        typeof el.frameEnd === "number"
          ? el.frameEnd
          : Math.floor(((i + 1) / count) * durationInFrames);
      return frame >= start && frame <= end;
    });
    const currentIdx = activeIdx >= 0 ? activeIdx : Math.min(count - 1, Math.floor(progressRatio * count));
    const currentEl = items[currentIdx];
    const startFrame =
      typeof currentEl.frameStart === "number"
        ? currentEl.frameStart
        : Math.floor((currentIdx / count) * durationInFrames);

    const cardSpring = spring({
      frame: Math.max(0, frame - startFrame),
      fps,
      config: { damping: 13, stiffness: 115 },
    });

    const elText = currentEl.text || currentEl.title || title;
    const elSub = currentEl.description || "";
    const elType = (currentEl.type || "highlight").toUpperCase();
    const borderCol = currentEl.type === "highlight" ? accentColor : primaryColor;

    return (
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          width: "100%",
          maxWidth: isVertical ? "90%" : "72%",
          gap: "28px",
          zIndex: 10,
          textAlign: "center",
        }}
      >
        <div
          style={{
            fontSize: isVertical ? "32px" : "42px",
            fontWeight: 900,
            color: "#f8fafc",
            lineHeight: 1.15,
            opacity: 0.9,
            textShadow: "0 4px 20px rgba(0,0,0,0.7)",
          }}
        >
          {title}
        </div>

        <div
          style={{
            width: "100%",
            background: "rgba(12, 16, 30, 0.9)",
            border: `2px solid ${borderCol}`,
            borderRadius: "28px",
            padding: isVertical ? "40px 32px" : "44px 48px",
            boxShadow: `0 25px 60px rgba(0,0,0,0.75), 0 0 40px ${borderCol}40`,
            opacity: cardSpring,
            transform: `translateY(${(1 - cardSpring) * 40}px) scale(${0.92 + cardSpring * 0.08})`,
          }}
        >
          <div
            style={{
              fontSize: "16px",
              fontWeight: 800,
              letterSpacing: "0.2em",
              color: borderCol,
              marginBottom: "14px",
            }}
          >
            {elType}
          </div>
          <div
            style={{
              fontSize: isVertical ? "42px" : "48px",
              fontWeight: 900,
              lineHeight: 1.18,
              color: "#ffffff",
            }}
          >
            {elText}
          </div>
          {elSub && (
            <div style={{ marginTop: "14px", fontSize: "22px", color: "#cbd5e1", lineHeight: 1.4 }}>
              {elSub}
            </div>
          )}
        </div>

        <div style={{ display: "flex", gap: "10px", marginTop: "8px" }}>
          {items.map((_, idx) => (
            <div
              key={idx}
              style={{
                width: idx === currentIdx ? "34px" : "10px",
                height: "10px",
                borderRadius: "999px",
                background: idx === currentIdx ? accentColor : "rgba(148,163,184,0.35)",
              }}
            />
          ))}
        </div>
      </div>
    );
  };

  const renderFallbackPreset = () => {
    if (stylePreset === "storybook_noir") {
      const kbScale = 1.02 + progressRatio * 0.14;
      const flicker = 0.85 + Math.sin(frame * 0.23) * 0.12 + Math.cos(frame * 0.51) * 0.05;
      const activeScene =
        mediaValues.length > 0
          ? mediaValues[Math.min(mediaValues.length - 1, Math.floor(progressRatio * mediaValues.length))]
          : null;

      const hasBlenderVideos = resolvedSceneVideos.length > 0;
      const videoSlices: Array<{ src: string; from: number; dur: number; loopDur: number }> = [];
      if (hasBlenderVideos) {
        let cursor = 0;
        resolvedSceneVideos.forEach((vSrc, idx) => {
          const isLast = idx === resolvedSceneVideos.length - 1;
          let segDurFrames = Math.max(24, Math.floor(durationInFrames / resolvedSceneVideos.length));
          if (Array.isArray(sceneDurations) && sceneDurations[idx] > 0) {
            segDurFrames = Math.max(24, Math.round(sceneDurations[idx] * fps));
          } else if (presentationMode === "host_bookends" && resolvedSceneVideos.length === 2) {
            segDurFrames =
              idx === 0
                ? Math.max(24, Math.round(Math.min(3.2 * fps, durationInFrames * 0.28)))
                : Math.max(24, durationInFrames - cursor);
          }
          const clampedDur = isLast
            ? Math.max(24, durationInFrames - cursor)
            : Math.min(segDurFrames, Math.max(24, durationInFrames - cursor - 24));
          const safeLoop =
            Array.isArray(sceneDurations) && sceneDurations[idx] > 1.0
              ? Math.max(24, Math.floor(sceneDurations[idx] * fps) - 2)
              : clampedDur;
          if (cursor < durationInFrames && clampedDur > 0) {
            videoSlices.push({ src: vSrc, from: cursor, dur: clampedDur, loopDur: safeLoop });
            cursor += clampedDur;
          }
        });
      }

      return (
        <AbsoluteFill style={{ backgroundColor: "#060509", overflow: "hidden" }}>
          {hasBlenderVideos
            ? videoSlices.map((sl, idx) => (
                <Sequence key={`bvid_${idx}`} from={sl.from} durationInFrames={sl.dur}>
                  <Loop durationInFrames={sl.loopDur}>
                    <OffthreadVideo
                      src={sl.src}
                      muted
                      style={{
                        width: "100%",
                        height: "100%",
                        objectFit: "cover",
                      }}
                    />
                  </Loop>
                </Sequence>
              ))
            : activeScene && (
                <Img
                  src={activeScene}
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${kbScale})`,
                    filter: "contrast(112%) saturate(88%) brightness(78%)",
                  }}
                />
              )}

          {renderHostPipOverlay()}

          {/* Atmospheric dark vignette & warm candle glow */}
          <AbsoluteFill
            style={{
              background: hasBlenderVideos
                ? `radial-gradient(circle at 50% 45%, rgba(245,158,11,${0.05 * flicker}) 0%, rgba(10,8,16,0.12) 65%, rgba(4,3,7,0.58) 100%)`
                : `radial-gradient(circle at 50% 42%, rgba(245,158,11,${0.18 * flicker}) 0%, rgba(10,8,16,0.72) 55%, rgba(4,3,7,0.95) 100%)`,
              pointerEvents: "none",
            }}
          />

          {/* Drifting Amber Embers SVG Layer */}
          <svg
            width={isVertical ? 1080 : 1920}
            height={isVertical ? 1920 : 1080}
            style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
          >
            {Array.from({ length: 18 }).map((_, idx) => {
              const xBase = ((idx * 173) % (isVertical ? 980 : 1800)) + 50;
              const yPos =
                ((isVertical ? 1920 : 1080) - ((frame * (1.2 + (idx % 4) * 0.45) + idx * 110) % (isVertical ? 1920 : 1080)));
              const sway = Math.sin(frame * 0.05 + idx) * 18;
              return (
                <circle
                  key={idx}
                  cx={xBase + sway}
                  cy={yPos}
                  r={2 + (idx % 3)}
                  fill="#fbbf24"
                  opacity={0.25 + (idx % 4) * 0.12}
                />
              );
            })}
          </svg>

          {/* Editorial Hairline Chapter Header (Reels/Shorts Safe Top Zone) */}
          <div
            style={{
              position: "absolute",
              top: isVertical ? 195 : 48,
              left: 64,
              right: 64,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              borderBottom: "1px solid rgba(245, 158, 11, 0.35)",
              paddingBottom: "14px",
            }}
          >
            <span style={{ fontSize: "15px", fontWeight: 700, letterSpacing: "0.24em", color: "#fbbf24" }}>
              {episodeNumber && totalEpisodes
                ? (isTurkish ? `BÖLÜM ${episodeNumber}/${totalEpisodes} • MASAL` : `PART ${episodeNumber}/${totalEpisodes} • STORY`)
                : (isTurkish ? "BÖLÜM I • GİZEM" : "CHAPTER I • MYSTERY")}
            </span>
            <span style={{ fontSize: "14px", fontWeight: 600, letterSpacing: "0.14em", color: "#cbd5e1" }}>
              {channelName ? `@${channelName.toUpperCase()}` : ""}
            </span>
          </div>

          {/* Center Title Card (for image slides) or Brief Fade-Out Header Banner (for Blender 3D videos) */}
          {hasBlenderVideos ? (
            <div
              style={{
                position: "absolute",
                top: isVertical ? 262 : 96,
                left: isVertical ? 64 : 96,
                right: isVertical ? 64 : 96,
                display: "flex",
                justifyContent: "center",
                pointerEvents: "none",
                opacity: interpolate(
                  frame,
                  [0, 12, Math.max(24, Math.round(fps * 1.8)), Math.max(36, Math.round(fps * 2.4))],
                  [0, 1, 1, 0],
                  { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
                ),
              }}
            >
              <div
                style={{
                  background: "rgba(7, 6, 11, 0.72)",
                  backdropFilter: "blur(10px)",
                  WebkitBackdropFilter: "blur(10px)",
                  border: "1px solid rgba(245, 158, 11, 0.45)",
                  borderRadius: 16,
                  padding: isVertical ? "14px 26px" : "12px 28px",
                  fontFamily: "Georgia, 'Times New Roman', serif",
                  fontSize: isVertical ? "32px" : "36px",
                  fontWeight: 900,
                  color: "#fef3c7",
                  textAlign: "center",
                  boxShadow: "0 12px 32px rgba(0, 0, 0, 0.65)",
                }}
              >
                {title}
              </div>
            </div>
          ) : (
            <AbsoluteFill
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "flex-end",
                padding: hasActiveSubtitles
                  ? (isVertical ? "150px 54px 395px 54px" : "90px 100px 215px 100px")
                  : (isVertical ? "120px 54px 190px 54px" : "70px 100px 100px 100px"),
                textAlign: "center",
                gap: "20px",
                boxSizing: "border-box",
              }}
            >
              {(() => {
                let cardHeadline = title;
                if (!hasActiveSubtitles && elements && elements.length > 0) {
                  const count = elements.length;
                  const activeIdx = elements.findIndex((el, i) => {
                    const s = typeof el.frameStart === "number" ? el.frameStart : Math.floor((i / count) * durationInFrames);
                    const e = typeof el.frameEnd === "number" ? el.frameEnd : Math.floor(((i + 1) / count) * durationInFrames);
                    return frame >= s && frame <= e;
                  });
                  const picked = elements[activeIdx >= 0 ? activeIdx : Math.min(count - 1, Math.floor(progressRatio * count))];
                  cardHeadline = picked?.text || picked?.title || title;
                }
                return (
                  <div
                    style={{
                      width: "100%",
                      maxWidth: isVertical ? "94%" : "78%",
                      background: "rgba(9, 8, 14, 0.78)",
                      border: "1px solid rgba(245, 158, 11, 0.45)",
                      borderRadius: "24px",
                      padding: isVertical ? "28px 34px" : "30px 44px",
                      boxShadow: "0 20px 60px rgba(0,0,0,0.85)",
                      fontFamily: "Georgia, 'Times New Roman', serif",
                      opacity: entranceSpring,
                      transform: `translateY(${(1 - entranceSpring) * 28}px)`,
                    }}
                  >
                    <div
                      style={{
                        width: "96px",
                        height: "2px",
                        margin: "0 auto 16px auto",
                        background: "linear-gradient(90deg, transparent, #f59e0b, transparent)",
                      }}
                    />
                    <div
                      style={{
                        fontSize: isVertical ? "36px" : "44px",
                        fontWeight: 900,
                        lineHeight: 1.2,
                        color: "#fef3c7",
                      }}
                    >
                      {cardHeadline}
                    </div>
                    <div
                      style={{
                        width: "96px",
                        height: "2px",
                        margin: "16px auto 0 auto",
                        background: "linear-gradient(90deg, transparent, #f59e0b, transparent)",
                      }}
                    />
                  </div>
                );
              })()}
            </AbsoluteFill>
          )}
        </AbsoluteFill>
      );
    }

    if (elements && elements.length > 0) {
      return renderElementsTimeline(elements);
    }

    switch (stylePreset) {
      case "kinetic_typography": {
        return (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              width: "100%",
              maxWidth: isVertical ? "90%" : "75%",
              zIndex: 10,
              textAlign: "center",
              gap: "24px",
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "center",
                alignItems: "center",
                gap: "12px 16px",
              }}
            >
              {words.map((word, idx) => {
                const wordDelay = idx * 6;
                const wordSpring = spring({
                  frame: Math.max(0, frame - wordDelay),
                  fps,
                  config: { damping: 10, stiffness: 120 },
                });
                const isHighlight = idx % 3 === 1;

                return (
                  <span
                    key={idx}
                    style={{
                      fontSize: isVertical ? "54px" : "68px",
                      fontWeight: 900,
                      lineHeight: 1.1,
                      letterSpacing: "-0.02em",
                      display: "inline-block",
                      opacity: wordSpring,
                      transform: `scale(${wordSpring}) translateY(${(1 - wordSpring) * 30}px)`,
                      background: isHighlight
                        ? "linear-gradient(135deg, #f43f5e 0%, #fbbf24 100%)"
                        : "linear-gradient(180deg, #ffffff 30%, #cbd5e1 100%)",
                      WebkitBackgroundClip: "text",
                      WebkitTextFillColor: "transparent",
                    }}
                  >
                    {word}
                  </span>
                );
              })}
            </div>
          </div>
        );
      }

      case "data_charts":
      case "finance_charts": {
        const barHeights = [45, 68, 52, 85, 96, 74, 92];
        return (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              width: "100%",
              maxWidth: isVertical ? "92%" : "70%",
              background: "rgba(15, 23, 42, 0.85)",
              border: "1px solid rgba(16, 185, 129, 0.4)",
              borderRadius: "24px",
              padding: isVertical ? "32px 26px" : "38px 42px",
              boxShadow: "0 20px 50px rgba(16, 185, 129, 0.15)",
              zIndex: 10,
              gap: "24px",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                <BarChart3 size={24} color="#10b981" />
                <span style={{ fontSize: "22px", fontWeight: 800, color: "#f8fafc" }}>{title}</span>
              </div>
              <div style={{ background: "rgba(16, 185, 129, 0.2)", color: "#34d399", padding: "6px 12px", borderRadius: "12px", fontSize: "14px", fontWeight: 700 }}>
                {isTurkish ? "▲ +142.8% ARTIŞ" : "▲ +142.8% GROWTH"}
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", height: "220px", width: "100%", gap: "14px", padding: "10px 0" }}>
              {barHeights.map((h, i) => {
                const barSpring = spring({
                  frame: Math.max(0, frame - i * 5),
                  fps,
                  config: { damping: 12, stiffness: 90 },
                });
                return (
                  <div key={i} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: "8px", height: "100%", justifyContent: "flex-end" }}>
                    <div
                      style={{
                        width: "100%",
                        height: `${h * barSpring}%`,
                        background: i === 4 ? "linear-gradient(180deg, #10b981 0%, #059669 100%)" : "linear-gradient(180deg, #38bdf8 0%, #0284c7 100%)",
                        borderRadius: "8px 8px 0 0",
                      }}
                    />
                    <span style={{ fontSize: "12px", color: "#94a3b8" }}>T+{i + 1}</span>
                  </div>
                );
              })}
            </div>
          </div>
        );
      }

      case "math_physics": {
        const orbitAngle = (frame * 2.5) % 360;
        return (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              width: "100%",
              maxWidth: isVertical ? "90%" : "70%",
              zIndex: 10,
              gap: "28px",
            }}
          >
            <div
              style={{
                width: isVertical ? "240px" : "280px",
                height: isVertical ? "240px" : "280px",
                borderRadius: "50%",
                border: "2px dashed rgba(56, 189, 248, 0.45)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                position: "relative",
              }}
            >
              <div
                style={{
                  width: "76px",
                  height: "76px",
                  borderRadius: "50%",
                  background: "radial-gradient(circle, #38bdf8 0%, #6366f1 100%)",
                  boxShadow: "0 0 40px #38bdf8",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <Atom size={38} color="#ffffff" />
              </div>

              <div
                style={{
                  position: "absolute",
                  width: "22px",
                  height: "22px",
                  borderRadius: "50%",
                  background: "#f43f5e",
                  boxShadow: "0 0 20px #f43f5e",
                  transform: `rotate(${orbitAngle}deg) translate(${isVertical ? 120 : 140}px) rotate(-${orbitAngle}deg)`,
                }}
              />
            </div>

            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: isVertical ? "32px" : "40px", fontWeight: 900, color: "#f8fafc" }}>
                {title}
              </div>
              <div style={{ marginTop: "10px", fontSize: "18px", color: "#38bdf8", fontFamily: "monospace" }}>
                ∇ × B = μ₀J + μ₀ε₀(∂E/∂t) • E = mc²
              </div>
            </div>
          </div>
        );
      }

      case "timeline_history": {
        const milestones = isTurkish
          ? [
              { time: "Aşama 1", text: "Başlangıç & Keşif" },
              { time: "Aşama 2", text: "Kritik Kırılma Noktası" },
              { time: "Aşama 3", text: "Sonuç & Kalıcı Etki" },
            ]
          : [
              { time: "Phase 1", text: "Origins & Discovery" },
              { time: "Phase 2", text: "Critical Turning Point" },
              { time: "Phase 3", text: "Impact & Future" },
            ];
        return (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              width: "100%",
              maxWidth: isVertical ? "92%" : "70%",
              background: "rgba(15, 23, 42, 0.85)",
              border: "1px solid rgba(245, 158, 11, 0.35)",
              borderRadius: "24px",
              padding: "32px",
              zIndex: 10,
              gap: "20px",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <Clock size={24} color="#fbbf24" />
              <span style={{ fontSize: "24px", fontWeight: 800, color: "#f8fafc" }}>{title}</span>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              {milestones.map((m, idx) => {
                const mSpring = spring({
                  frame: Math.max(0, frame - idx * 12),
                  fps,
                  config: { damping: 12, stiffness: 100 },
                });
                return (
                  <div
                    key={idx}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "16px",
                      background: "rgba(30, 41, 59, 0.75)",
                      border: "1px solid rgba(255, 255, 255, 0.1)",
                      borderRadius: "14px",
                      padding: "16px 20px",
                      opacity: mSpring,
                      transform: `translateX(${(1 - mSpring) * 30}px)`,
                    }}
                  >
                    <div style={{ background: "rgba(245, 158, 11, 0.2)", color: "#fbbf24", padding: "4px 10px", borderRadius: "8px", fontSize: "13px", fontWeight: 700 }}>
                      {m.time}
                    </div>
                    <span style={{ fontSize: "17px", fontWeight: 600, color: "#f8fafc" }}>{m.text}</span>
                  </div>
                );
              })}
            </div>
          </div>
        );
      }

      case "code_terminal":
      case "saas_terminal": {
        return (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              width: "100%",
              maxWidth: isVertical ? "92%" : "70%",
              background: "#0d1117",
              border: "1px solid #30363d",
              borderRadius: "18px",
              overflow: "hidden",
              boxShadow: "0 25px 60px rgba(0,0,0,0.8)",
              zIndex: 10,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", background: "#161b22", padding: "12px 18px", borderBottom: "1px solid #30363d" }}>
              <div style={{ display: "flex", gap: "8px" }}>
                <span style={{ width: "12px", height: "12px", borderRadius: "50%", background: "#ff5f56" }} />
                <span style={{ width: "12px", height: "12px", borderRadius: "50%", background: "#ffbd2e" }} />
                <span style={{ width: "12px", height: "12px", borderRadius: "50%", background: "#27c93f" }} />
              </div>
              <span style={{ fontSize: "12px", color: "#8b949e", fontFamily: "monospace" }}>scene.tsx</span>
              <Terminal size={14} color="#8b949e" />
            </div>

            <div style={{ padding: "26px", fontFamily: "monospace", fontSize: isVertical ? "15px" : "17px", lineHeight: "1.7", color: "#e6edf3" }}>
              <div><span style={{ color: "#ff7b72" }}>export const</span> <span style={{ color: "#d2a8ff" }}>Topic</span> = <span style={{ color: "#a5d6ff" }}>"{title}"</span>;</div>
              <div style={{ marginTop: "16px", color: "#7ee787", display: "flex", alignItems: "center", gap: "8px" }}>
                <CheckCircle2 size={16} />
                <span>{isTurkish ? "Sahne Hazır" : "Scene Ready"}</span>
              </div>
            </div>
          </div>
        );
      }

      case "visual_explainer":
      default: {
        return (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              width: "100%",
              maxWidth: isVertical ? "90%" : "72%",
              zIndex: 10,
              gap: "24px",
              textAlign: "center",
            }}
          >
            {firstMediaUrl && (
              <div
                style={{
                  width: "100%",
                  height: isVertical ? "480px" : "340px",
                  borderRadius: "24px",
                  overflow: "hidden",
                  border: `1px solid ${accentColor}55`,
                  boxShadow: "0 20px 50px rgba(0,0,0,0.7)",
                }}
              >
                <Img
                  src={firstMediaUrl}
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${1.02 + progressRatio * 0.1})`,
                  }}
                />
              </div>
            )}

            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "8px",
                background: `${primaryColor}28`,
                border: `1px solid ${primaryColor}66`,
                padding: "8px 20px",
                borderRadius: "30px",
                color: "#e2e8f0",
                fontSize: "15px",
                fontWeight: 700,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
              }}
            >
              <Sparkles size={18} color={accentColor} />
              <span>{channelName || (isTurkish ? "Özel Anlatım" : "Visual Story")}</span>
            </div>

            <div
              style={{
                fontSize: isVertical ? "44px" : "56px",
                fontWeight: 900,
                lineHeight: 1.15,
                color: "#ffffff",
                textShadow: "0 6px 28px rgba(0,0,0,0.85)",
              }}
            >
              {title}
            </div>
          </div>
        );
      }
    }
  };

  return (
    <AbsoluteFill
      style={{
        background: "#070b14",
        color: "#f8fafc",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: stylePreset === "storybook_noir"
          ? 0
          : hasActiveSubtitles
            ? (isVertical ? "80px 36px 360px 36px" : "48px 60px 190px 60px")
            : (isVertical ? "60px 36px" : "40px 60px"),
        boxSizing: "border-box",
        overflow: "hidden",
      }}
    >
      {resolvedAudio && <Audio src={resolvedAudio} />}
      {resolvedBgm && <Audio src={resolvedBgm} loop volume={bgmVolumeFn} />}

      {stylePreset !== "storybook_noir" && (
        <>
          {/* Subtle Ambient Grid */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              backgroundImage: `
                linear-gradient(to right, rgba(139, 92, 246, ${gridGlow * 0.3}) 1px, transparent 1px),
                linear-gradient(to bottom, rgba(6, 182, 212, ${gridGlow * 0.3}) 1px, transparent 1px)
              `,
              backgroundSize: "60px 60px",
              pointerEvents: "none",
            }}
          />

          {/* Ambient Glows */}
          <div
            style={{
              position: "absolute",
              top: "-15%",
              left: "18%",
              width: "520px",
              height: "520px",
              borderRadius: "50%",
              background: `radial-gradient(circle, ${primaryColor}44 0%, transparent 70%)`,
              filter: "blur(60px)",
              pointerEvents: "none",
            }}
          />
          <div
            style={{
              position: "absolute",
              bottom: "-15%",
              right: "18%",
              width: "460px",
              height: "460px",
              borderRadius: "50%",
              background: `radial-gradient(circle, ${accentColor}38 0%, transparent 70%)`,
              filter: "blur(60px)",
              pointerEvents: "none",
            }}
          />

          {/* Clean Subtle Channel Pill at Top Only */}
          {channelName && (
            <div
              style={{
                position: "absolute",
                top: isVertical ? 56 : 36,
                left: isVertical ? 40 : 56,
                display: "flex",
                alignItems: "center",
                gap: "8px",
                background: "rgba(15, 23, 42, 0.72)",
                border: `1px solid ${primaryColor}55`,
                borderRadius: "999px",
                padding: "8px 18px",
                zIndex: 10,
                opacity: entranceSpring,
              }}
            >
              <Zap size={16} color={accentColor} />
              <span style={{ fontSize: "14px", fontWeight: 700, letterSpacing: "0.08em", color: "#f8fafc" }}>
                @{channelName.toUpperCase()}
              </span>
            </div>
          )}
        </>
      )}

      {renderFallbackPreset()}

      <CodeVideoSubtitleOverlay
        captions={captions}
        showSubtitles={showSubtitles}
        isVertical={isVertical}
        stylePreset={stylePreset}
        accentColor={accentColor}
      />

      {/* Minimal Bottom Progress Accent */}
      <div
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          right: 0,
          height: "5px",
          background: "rgba(255,255,255,0.08)",
          zIndex: 20,
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${progressRatio * 100}%`,
            background: stylePreset === "storybook_noir"
              ? "linear-gradient(90deg, #b45309, #fbbf24)"
              : `linear-gradient(90deg, ${primaryColor}, ${accentColor})`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
