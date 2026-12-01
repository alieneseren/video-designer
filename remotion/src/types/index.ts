export interface WhatsAppMessage {
  id: string | number;
  sender: "contact" | "user";
  text: string;
  time?: string;
  senderName?: string;
  senderAvatar?: string;
  senderColor?: string;
  startFrame: number;
  durationInFrames: number;
}

export interface WhatsAppVideoProps {
  contactName: string;
  contactAvatar?: string;
  statusText?: string;
  audioPath: string;
  bgmPath?: string;
  bgmVolume?: number;
  bgVideoPath?: string;
  layout?: "dublaj_style" | "compact_top" | "fullscreen" | "viral_chat";
  theme?: "light" | "dark";
  watermarkText?: string;
  instagramUsername?: string;
  wallpaperPath?: string;
  isGroup?: boolean;
  groupParticipants?: string;
  language?: string;
  messages: WhatsAppMessage[];
  fps: number;
  durationInFrames: number;
}

export interface WordHighlight {
  word: string;
  startFrame: number;
  endFrame: number;
}

export interface CaptionSegment {
  text: string;
  startFrame: number;
  durationInFrames: number;
  words?: WordHighlight[];
  speakerRole?: string;
  speakerLabel?: string;
  speakerColor?: string;
}

export interface RedditVideoProps {
  question: string;
  subreddit: string;
  author: string;
  upvotes: string;
  avatarPath?: string;
  bgVideoPath?: string;
  cardDurationFrames?: number;
  audioPath: string;
  bgmPath?: string;
  bgmVolume?: number;
  captions: CaptionSegment[];
  fps: number;
  durationInFrames: number;
}

export interface StoryScene {
  id: string | number;
  imagePath: string;
  captionText: string;
  startFrame: number;
  durationInFrames: number;
  cameraEffect?: "zoom_in" | "zoom_out" | "pan_left" | "pan_right" | "ken_burns" | "shake";
  transition?: "fade" | "slide_left" | "zoom_cut" | "page_turn";
  mood?: "dramatic" | "mysterious" | "happy" | "tense" | "peaceful";
  highlightWords?: string[];
}

export interface StoryIllustratedVideoProps {
  title: string;
  author?: string;
  scenes: StoryScene[];
  audioPath: string;
  bgmPath?: string;
  bgmVolume?: number;
  theme?: "cinematic_dark" | "comic_ink" | "fairytale" | "cozy_vintage";
  watermarkText?: string;
  fps: number;
  durationInFrames: number;
}

export interface BasketballCutItem {
  id: string | number;
  mediaPath: string;
  mediaType: "video" | "image";
  startFrame: number;
  durationInFrames: number;
  locked?: boolean;
  source_video_id?: string;
  concrete_visual_query?: string;
  target_subject?: string;
}

export interface BasketballWordItem {
  word: string;
  startFrame: number;
  endFrame: number;
}

export interface BasketballSentenceItem {
  text: string;
  startFrame: number;
  durationInFrames: number;
  words?: BasketballWordItem[];
}

export interface BasketballShortsProps {
  topic: string;
  categoryBadgeText?: string;
  badgeDurationFrames?: number;
  audioPath: string;
  bgmPath?: string;
  bgmVolume?: number;
  cuts: BasketballCutItem[];
  sentences: BasketballSentenceItem[];
  fps: number;
  durationInFrames: number;
}

// =========================================================================
// ARDY 3D STICKMAN SATIRE ENGINE (Crayon Capital Style) TYPES
// =========================================================================

export type PuppetArchetype = "tech_ceo" | "wall_st_banker" | "regulator" | "crypto_bro" | "engineer";
export type PuppetPose = "keynote_preach" | "boardroom_sweat" | "chess_collapse" | "money_dance" | "talking" | "accusing" | "idle";
export type SetpieceType = "chessboard" | "boardroom" | "keynote_stage" | "courtroom" | "server_farm";

export interface SatirePuppetConfig {
  archetype: PuppetArchetype;
  name: string;
  pose: PuppetPose;
  headImagePath?: string;
  outfit?: "leather_jacket" | "suit_tie" | "hoodie" | "judge_robe";
  scale?: number;
  positionX?: number; // percentage 0-100
  positionY?: number; // percentage 0-100
  isFlipped?: boolean;
  holdingProp?: "gpu_chip" | "money_bag" | "gavel" | "red_phone" | "subpoena";
}

export interface SatireDocumentHighlight {
  documentTitle: string;
  documentSnippet: string;
  highlightWords: string[];
  highlighterColor?: "lime" | "cyan" | "magenta" | "yellow";
  stampText?: "SUBPOENA" | "TOP SECRET" | "REDACTED" | "DENIED" | "MONOPOLY" | "LEAKED";
  stampColor?: "red" | "orange" | "purple";
}

export interface SatireSceneItem {
  id: string | number;
  setpiece: SetpieceType;
  setpieceVariant?: string;
  puppet?: SatirePuppetConfig;
  secondaryPuppet?: SatirePuppetConfig;
  document?: SatireDocumentHighlight;
  startFrame: number;
  durationInFrames: number;
  cameraMotion?: "punch_in" | "slow_push" | "pan_horizontal" | "shake_impact" | "static";
  headline?: string;
}

export interface SatireWordItem {
  word: string;
  startFrame: number;
  endFrame: number;
}

export interface SatireSubtitleItem {
  text: string;
  startFrame: number;
  durationInFrames: number;
  words?: SatireWordItem[];
}

export interface SatireStickmanShortsProps {
  title: string;
  channelBadge?: string;
  audioPath: string;
  bgmPath?: string;
  bgmVolume?: number;
  scenes: SatireSceneItem[];
  subtitles: SatireSubtitleItem[];
  fps: number;
  durationInFrames: number;
}

export interface DynamicCodeVideoProps {
  title: string;
  channelName?: string;
  stylePreset?: string;
  isVertical?: boolean;
  width?: number;
  height?: number;
  fps?: number;
  durationInFrames: number;
  audioPath?: string;
  customCode?: string;
  primaryColor?: string;
  accentColor?: string;
}

export interface UserGeneratedElement {
  type: string;
  text?: string;
  title?: string;
  description?: string;
  value?: string | number;
  label?: string;
  frameStart?: number;
  frameEnd?: number;
  color?: string;
  icon?: string;
}

export interface UserGeneratedSceneProps {
  title: string;
  channelName?: string;
  language?: string;
  stylePreset?: string;
  isVertical?: boolean;
  width?: number;
  height?: number;
  fps?: number;
  durationInFrames: number;
  audioPath?: string;
  bgmPath?: string;
  bgmVolume?: number;
  media?: Record<string, string>;
  mediaUrls?: Record<string, string>;
  captions?: CaptionSegment[];
  showSubtitles?: boolean;
  sceneVideos?: string[];
  sceneDurations?: number[];
  hostPipVideo?: string;
  presentationMode?: string;
  episodeNumber?: number | null;
  totalEpisodes?: number | null;
  customCode?: string;
  primaryColor?: string;
  accentColor?: string;
  elements?: UserGeneratedElement[];
}




