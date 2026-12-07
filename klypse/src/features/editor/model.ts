export const aspectRatios = { "9:16": 9 / 16, "1:1": 1, "16:9": 16 / 9, "4:5": 4 / 5 }
export type AspectRatio = keyof typeof aspectRatios
export type CaptionPreset = "minimal" | "creator" | "dynamic"
export type CaptionStyle = {
  preset: CaptionPreset
  enabled: boolean
  font: "Geist" | "Georgia" | "Monospace"
  size: number
  weight: number
  color: string
  highlight: string
  position: "top" | "middle" | "bottom"
  alignment: "left" | "center" | "right"
  background: boolean
  outline: boolean
  shadow: boolean
}
export type EditorSettings = {
  aspect: AspectRatio
  crop: "center" | "fit" | "blur" | "smart"
  positionX: number
  positionY: number
  safeZone: boolean
  volume: number
  muted: boolean
  caption: string
  captionStyle: CaptionStyle
  exportResolution?: "720p" | "1080p" | "4k"
  exportQuality?: "low" | "medium" | "high"
}

const baseCaption: CaptionStyle = {
  preset: "minimal", enabled: true, font: "Geist", size: 24, weight: 500,
  color: "#ffffff", highlight: "#dcf66b", position: "bottom", alignment: "center",
  background: true, outline: false, shadow: false,
}

export const captionPresets: Record<CaptionPreset, CaptionStyle> = {
  minimal: baseCaption,
  creator: { ...baseCaption, preset: "creator", size: 33, weight: 800, color: "#fff1d6", background: false, outline: true, shadow: true },
  dynamic: { ...baseCaption, preset: "dynamic", size: 28, weight: 700, background: false, shadow: true },
}

export function defaultEditorSettings(caption: string): EditorSettings {
  return {
    aspect: "9:16",
    crop: "center",
    positionX: 50,
    positionY: 50,
    safeZone: true,
    volume: 100,
    muted: false,
    caption,
    captionStyle: captionPresets.dynamic,
    exportResolution: "1080p",
    exportQuality: "high",
  }
}

export function clamp(value: number, start: number, end: number) {
  return Math.max(start, Math.min(value, Math.max(start, end)))
}

export function timecode(seconds: number, frames = false) {
  const minute = Math.floor(seconds / 60).toString().padStart(2, "0")
  const second = Math.floor(seconds % 60).toString().padStart(2, "0")
  const frame = Math.floor((seconds % 1) * 30).toString().padStart(2, "0")
  return frames ? `${minute}:${second}:${frame}` : `${minute}:${second}`
}
