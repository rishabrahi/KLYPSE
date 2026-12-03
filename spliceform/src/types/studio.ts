import type { EditorSettings } from "@/features/editor/model"
export type { EditorSettings }

export interface Project {
  id: string
  title: string
  source: "upload" | "url" | "sample"
  sourceUrl?: string
  mediaId?: string
  mediaStreamUrl?: string | null
  thumbnail: string
  duration: number
  size: number
  createdAt: string
  creatorId: string
  status: "draft" | "analyzing" | "ready" | "failed"
  errorMessage?: string | null
  analysisStartedAt?: number | null
  latestJob?: {
    id: string
    status: string
    stage: string
    progress: number
    error_message?: string | null
  } | null
}

export interface Clip {
  id: string
  projectId: string
  title: string
  hook: string
  category: string
  transcript: string
  start: number
  end: number
  score: number
  thumbnail: string
  selected: boolean
  settings?: EditorSettings
}

export interface Creator {
  id: string
  name: string
  avatar: string
  color: string
  language: string
  captionStyle: string
  aspectRatio: string
  clipDuration: number
  aiPreference: string
  publishingPreference: string
  role?: string
}

export interface Post {
  id: string
  clipId: string
  title: string
  description: string
  platform: "YouTube" | "Instagram" | "TikTok"
  scheduledAt: string
  status: "scheduled" | "publishing" | "published" | "failed" | "cancelled"
  errorMessage?: string | null
}

export interface ExportJob {
  id: string
  clip_id: string
  clip_title: string
  workspace_id: string
  edit_version_id?: string | null
  status: "pending" | "queued" | "processing" | "completed" | "failed" | "cancelled"
  progress: number
  resolution: string
  quality: string
  format: string
  output_size_bytes: number
  output_duration: number
  error_message?: string | null
  download_url?: string | null
  created_at: string
  completed_at?: string | null
}

export interface StudioNotification {
  id: string
  kind: string
  title: string
  body: string
  link: string
  read: boolean
  created_at: string
}
