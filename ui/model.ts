export type Track = {
  artist: string;
  title: string;
  album?: string;
  duration?: number;
  position?: number;
  review?: boolean;
  unavailable?: boolean;
  warning?: string;
  provider?: string;
};
export type Config = {
  root: string;
  user: string;
  share: string;
  port: number;
  upload: number;
  download: number;
};
export type Row = {
  id: string;
  batch: string;
  size?: number;
  finished?: string;
  track: Track;
  status: string;
  progress: number;
  error: string;
  speed: number;
  score?: number;
  verified?: string;
  path?: string;
  date: string;
  savedFormat?: string;
  settings: { format: string; quality: string };
  searchProgress?: {
    query: string;
    seconds: number;
    responses: number;
    files: number;
  } | null;
  searches?: {
    query: string;
    seconds: number;
    peers: number;
    files: number;
    locked: number;
    outcome: string;
    counts: Record<string, number>;
    formats?: Record<string, number>;
    best: number | null;
  }[];
  choices: {
    filename: string;
    score: number;
    user: string;
    format?: string;
    reasons?: string[];
    size: number;
    seconds: number;
    depth: number;
    rate: number;
    bitrate: number;
  }[];
};
export type State = {
  config: Config;
  rows: Row[];
  problem: string;
  paused: boolean;
  demo: boolean;
  online: boolean;
};
export const terminal = [
  "Completed",
  "Cancelled",
  "Already exists",
  "Failed",
  "Unavailable",
];
export const qualities: Record<string, string[]> = {
  FLAC: [
    "Best available",
    "Prefer 16-bit / 44.1 kHz",
    "Prefer 24-bit",
    "Minimum CD quality",
  ],
  MP3: ["320 kbps", "Minimum 256 kbps", "Best available"],
  "Best available": ["Best available"],
};
export function detect(v: string) {
  if (!v.trim()) return "";
  try {
    let host = new URL(v).hostname;
    return host.includes("youtube") || host === "youtu.be"
      ? "YouTube"
      : host === "open.spotify.com"
        ? "Spotify"
        : host.includes("tidal")
          ? "TIDAL"
          : "Unknown link";
  } catch {
    return "Track list";
  }
}
export const sample = [
  "Luna Vale - Glass Horizon",
  "Orion Lane - Still Water",
  "Nova Fields - Afterimage",
  "Atlas Blue - Night Drive",
  "Mira North - In Bloom",
].join("\n");
