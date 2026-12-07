"use client"

import type { Clip, Creator, ExportJob, Post, Project, StudioNotification } from "@/types/studio"

const DEFAULT_API_BASE = "http://localhost:8000"

export function getApiBase(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim()
  if (configured) return configured.replace(/\/$/, "")
  return DEFAULT_API_BASE
}

export function resolveApiAssetUrl(path?: string | null): string | undefined {
  if (!path) return undefined
  if (path.startsWith("http://") || path.startsWith("https://") || path.startsWith("blob:") || path.startsWith("/media/")) {
    return path
  }
  return `${getApiBase()}${path.startsWith("/") ? "" : "/"}${path}`
}

export function getWsUrl(token: string, workspaceId: string): string {
  const base = getApiBase().replace(/^http/, "ws")
  return `${base}/api/v1/ws?token=${encodeURIComponent(token)}&workspace_id=${encodeURIComponent(workspaceId)}`
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

type TokenProvider = {
  getAccessToken: () => string | null
  refreshAccessToken: () => Promise<string | null>
}

let tokenProvider: TokenProvider = {
  getAccessToken: () => null,
  refreshAccessToken: async () => null,
}

export function registerTokenProvider(provider: TokenProvider) {
  tokenProvider = provider
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {},
): Promise<T> {
  const { skipAuth, headers: rawHeaders, ...rest } = options
  const headers = new Headers(rawHeaders)
  if (!headers.has("Content-Type") && !(rest.body instanceof FormData)) {
    headers.set("Content-Type", "application/json")
  }
  const token = skipAuth ? null : tokenProvider.getAccessToken()
  if (token) {
    headers.set("Authorization", `Bearer ${token}`)
  }

  let response = await fetch(`${getApiBase()}/api/v1${path}`, { ...rest, headers })

  if (response.status === 401 && !skipAuth && token) {
    const refreshed = await tokenProvider.refreshAccessToken()
    if (refreshed) {
      headers.set("Authorization", `Bearer ${refreshed}`)
      response = await fetch(`${getApiBase()}/api/v1${path}`, { ...rest, headers })
    }
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const data = await response.json()
      message = data?.detail || data?.error?.message || message
    } catch {
      // ignore json parse failure
    }
    throw new ApiError(message, response.status)
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function apiUploadWithProgress<T>(
  path: string,
  formData: FormData,
  onProgress?: (percent: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open("POST", `${getApiBase()}/api/v1${path}`)
    const token = tokenProvider.getAccessToken()
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`)
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as T)
        } catch {
          reject(new ApiError("Invalid JSON response from upload", xhr.status))
        }
      } else {
        let msg = `Upload failed (${xhr.status})`
        try {
          const err = JSON.parse(xhr.responseText)
          msg = err?.detail || err?.error?.message || msg
        } catch {
          // ignore
        }
        reject(new ApiError(msg, xhr.status))
      }
    }
    xhr.onerror = () => reject(new ApiError("Network error while uploading video.", 0))
    xhr.send(formData)
  })
}

export const api = {
  auth: {
    register: (body: { email: string; password: string; display_name: string }) =>
      apiFetch<{ access_token: string; refresh_token: string; user: AuthUserBundle }>("/auth/register", {
        method: "POST",
        body: JSON.stringify(body),
        skipAuth: true,
      }),
    login: (body: { email: string; password: string }) =>
      apiFetch<{ access_token: string; refresh_token: string; user: AuthUserBundle }>("/auth/login", {
        method: "POST",
        body: JSON.stringify(body),
        skipAuth: true,
      }),
    refresh: (refresh_token: string) =>
      apiFetch<{ access_token: string; refresh_token: string; user: AuthUserBundle }>("/auth/refresh", {
        method: "POST",
        body: JSON.stringify({ refresh_token }),
        skipAuth: true,
      }),
    logout: () => apiFetch<{ ok: boolean }>("/auth/logout", { method: "POST" }),
    forgotPassword: (email: string) =>
      apiFetch<{ ok: boolean; message: string; dev_recovery_token?: string }>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
        skipAuth: true,
      }),
    resetPassword: (token: string, new_password: string) =>
      apiFetch<{ ok: boolean; message: string }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password }),
        skipAuth: true,
      }),
    me: () => apiFetch<AuthUserBundle>("/auth/me"),
  },
  users: {
    updateProfile: (body: { display_name?: string; email?: string; active_workspace_id?: string }) =>
      apiFetch<Record<string, unknown>>("/users/me", { method: "PATCH", body: JSON.stringify(body) }),
    updatePreferences: (body: Record<string, unknown>) =>
      apiFetch<{ preferences: Record<string, unknown> }>("/users/me/preferences", {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    deleteAccount: () => apiFetch<{ deleted: boolean }>("/users/me", { method: "DELETE" }),
  },
  workspaces: {
    list: () => apiFetch<{ workspaces: Creator[] }>("/workspaces"),
    create: (body: Record<string, unknown>) =>
      apiFetch<Creator>("/workspaces", { method: "POST", body: JSON.stringify(body) }),
    update: (id: string, body: Record<string, unknown>) =>
      apiFetch<Creator>(`/workspaces/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    delete: (id: string) =>
      apiFetch<{ deleted: boolean; active_workspace_id: string }>(`/workspaces/${id}`, { method: "DELETE" }),
    inviteMember: (id: string, email: string, role: string) =>
      apiFetch<Record<string, unknown>>(`/workspaces/${id}/members`, {
        method: "POST",
        body: JSON.stringify({ email, role }),
      }),
  },
  projects: {
    list: (workspaceId: string) => apiFetch<{ projects: Project[]; total: number }>(`/projects?workspace_id=${workspaceId}`),
    create: (body: Record<string, unknown>) =>
      apiFetch<Project>("/projects", { method: "POST", body: JSON.stringify(body) }),
    get: (id: string) => apiFetch<Project>(`/projects/${id}`),
    update: (id: string, body: Record<string, unknown>) =>
      apiFetch<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    duplicate: (id: string) => apiFetch<Project>(`/projects/${id}/duplicate`, { method: "POST" }),
    delete: (id: string) => apiFetch<{ deleted: boolean }>(`/projects/${id}`, { method: "DELETE" }),
    analyze: (id: string, body: Record<string, unknown> = {}) =>
      apiFetch<{ project_id: string; job_id: string; status: string }>(`/projects/${id}/analyze`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    status: (id: string) =>
      apiFetch<{
        project_id: string
        project_status: Project["status"]
        error_message?: string | null
        job: { id: string; status: string; stage: string; progress: number; error_message?: string | null } | null
      }>(`/projects/${id}/status`),
  },
  media: {
    upload: (projectId: string, file: File, onProgress?: (pct: number) => void) => {
      const form = new FormData()
      form.append("project_id", projectId)
      form.append("file", file)
      return apiUploadWithProgress<{
        id: string
        duration: number
        width: number
        height: number
        size_bytes: number
        stream_url: string
        thumbnail_url: string
      }>("/media/upload", form, onProgress)
    },
    waveform: (mediaId: string) => apiFetch<{ media_id: string; peaks: number[] }>(`/media/${mediaId}/waveform`),
  },
  imports: {
    validate: (url: string) =>
      apiFetch<{
        url: string
        platform: string
        title: string
        author_name?: string | null
        thumbnail_url?: string | null
        is_direct_media: boolean
        is_accessible: boolean
        access_status: string
        access_note: string
      }>("/imports/validate", { method: "POST", body: JSON.stringify({ url }) }),
  },
  transcription: {
    get: (projectId: string) =>
      apiFetch<{
        project_id: string
        transcript: { id: string; status: string; detected_language?: string; full_text: string } | null
        segments: { id: string; index: number; start_time: number; end_time: number; text: string }[]
      }>(`/transcription/${projectId}`),
  },
  ai: {
    providers: () =>
      apiFetch<{
        ollama: { available: boolean; models: string[]; message: string; base_url: string }
        providers: { name: string; available: boolean; models: string[]; base_url: string }[]
      }>("/ai/providers"),
    test: (body: { provider: string; model: string; base_url: string; api_key: string }) =>
      apiFetch<{ available: boolean; message: string; models: string[] }>("/ai/providers/test", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    saveSettings: (body: { provider: string; model: string; base_url: string }) =>
      apiFetch<{ saved: boolean }>("/ai/settings", { method: "PUT", body: JSON.stringify(body) }),
  },
  clips: {
    list: (workspaceId: string, projectId?: string) =>
      apiFetch<{ clips: Clip[] }>(`/clips?workspace_id=${workspaceId}${projectId ? `&project_id=${projectId}` : ""}`),
    create: (body: Record<string, unknown>) => apiFetch<Clip>("/clips", { method: "POST", body: JSON.stringify(body) }),
    update: (id: string, body: Record<string, unknown>) =>
      apiFetch<Clip>(`/clips/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    delete: (id: string) => apiFetch<{ deleted: boolean }>(`/clips/${id}`, { method: "DELETE" }),
  },
  captions: {
    get: (clipId: string) =>
      apiFetch<{
        track: { id: string; enabled: boolean; preset: string; style: Record<string, unknown> }
        segments: { id: string; index: number; start_time: number; end_time: number; text: string }[]
      }>(`/captions/${clipId}`),
    update: (clipId: string, body: Record<string, unknown>) =>
      apiFetch<Record<string, unknown>>(`/captions/${clipId}`, { method: "PUT", body: JSON.stringify(body) }),
  },
  reframing: {
    analyze: (clipId: string, aspectRatio: string) =>
      apiFetch<{ clip_id: string; reframing: { avg_center_x: number; avg_center_y: number; faces_detected: number } }>(
        `/reframing/${clipId}/analyze`,
        { method: "POST", body: JSON.stringify({ aspect_ratio: aspectRatio }) },
      ),
  },
  editor: {
    load: (clipId: string) =>
      apiFetch<{ clip: Clip; active_version: Record<string, unknown> | null }>(`/editor/${clipId}`),
    save: (clipId: string, body: Record<string, unknown>) =>
      apiFetch<{ saved: boolean; version: Record<string, unknown> }>(`/editor/${clipId}`, {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    versions: (clipId: string) =>
      apiFetch<{ active_version_id: string | null; versions: { id: string; version_number: number; aspect_ratio: string; crop_mode: string; created_at: string }[] }>(
        `/editor/${clipId}/versions`,
      ),
    restoreVersion: (clipId: string, versionId: string) =>
      apiFetch<{ restored: boolean; version: Record<string, unknown> }>(
        `/editor/${clipId}/versions/${versionId}/restore`,
        { method: "POST" },
      ),
  },
  exports: {
    list: (workspaceId: string) => apiFetch<{ exports: ExportJob[] }>(`/exports?workspace_id=${workspaceId}`),
    create: (body: { clip_id: string; resolution?: string; quality?: string; format?: string }) =>
      apiFetch<ExportJob>("/exports", { method: "POST", body: JSON.stringify(body) }),
    get: (id: string) => apiFetch<ExportJob>(`/exports/${id}`),
    cancel: (id: string) => apiFetch<{ status: string }>(`/exports/${id}/cancel`, { method: "POST" }),
    retry: (id: string) => apiFetch<ExportJob>(`/exports/${id}/retry`, { method: "POST" }),
    delete: (id: string) => apiFetch<{ deleted: boolean }>(`/exports/${id}`, { method: "DELETE" }),
  },
  live: {
    createSession: (body: { workspace_id: string; stream_url: string; buffer_seconds: number; show_transcript: boolean }) =>
      apiFetch<{
        id: string
        status: string
        platform: string
        error_message?: string | null
        buffer_filled_seconds: number
        transcript: { at: number; text: string }[]
        moments: { at: number; start: number; title: string; kind: string }[]
      }>("/live/sessions", { method: "POST", body: JSON.stringify(body) }),
    getSession: (id: string) =>
      apiFetch<{
        id: string
        status: string
        error_message?: string | null
        buffer_filled_seconds: number
        transcript: { at: number; text: string }[]
        moments: { at: number; start: number; title: string; kind: string }[]
      }>(`/live/sessions/${id}`),
    updateSession: (id: string, body: { buffer_seconds?: number; show_transcript?: boolean }) =>
      apiFetch<Record<string, unknown>>(`/live/sessions/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    stopSession: (id: string) => apiFetch<Record<string, unknown>>(`/live/sessions/${id}/stop`, { method: "POST" }),
    capture: (id: string, body: { title?: string; duration_seconds?: number }) =>
      apiFetch<{ clip_id: string; title: string; duration: number }>(`/live/sessions/${id}/capture`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
  },
  integrations: {
    accounts: (workspaceId: string) =>
      apiFetch<{
        platforms: {
          platform: "YouTube" | "Instagram" | "TikTok"
          credentials_configured: boolean
          connected: boolean
          account_name?: string | null
          status: string
          requirement_note?: string | null
        }[]
      }>(`/integrations/accounts?workspace_id=${workspaceId}`),
    connect: (platform: string, workspaceId: string) =>
      apiFetch<{ auth_url: string }>(`/integrations/${platform}/connect?workspace_id=${workspaceId}`, {
        method: "POST",
      }),
    disconnect: (platform: string, workspaceId: string) =>
      apiFetch<{ disconnected: boolean }>(`/integrations/${platform}?workspace_id=${workspaceId}`, {
        method: "DELETE",
      }),
  },
  publishing: {
    posts: (workspaceId: string) =>
      apiFetch<{ posts: Post[]; history: Record<string, unknown>[] }>(`/publishing/posts?workspace_id=${workspaceId}`),
    createPost: (body: { clip_id: string; platform: string; title: string; description: string; scheduled_at: string }) =>
      apiFetch<Post>("/publishing/posts", { method: "POST", body: JSON.stringify(body) }),
    updatePost: (id: string, body: Record<string, unknown>) =>
      apiFetch<Post>(`/publishing/posts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    deletePost: (id: string) => apiFetch<{ deleted: boolean }>(`/publishing/posts/${id}`, { method: "DELETE" }),
    publishNow: (id: string) => apiFetch<Record<string, unknown>>(`/publishing/posts/${id}/publish`, { method: "POST" }),
  },
  analytics: {
    overview: (workspaceId: string, range: "7d" | "30d" | "90d") =>
      apiFetch<{
        totals: {
          total_projects: number
          videos_processed: number
          total_clips: number
          total_exports: number
          successful_exports: number
          failed_exports: number
        }
        pipeline: {
          draft_sources: number
          analyzing: number
          export_queued: number
          ai_requests: number
          avg_processing_ms: number
        }
        storage: { used_bytes: number; uploaded_count: number }
        publishing: { scheduled: number; published: number; failed: number }
        series: { label: string; videos: number; clips: number }[]
      }>(`/analytics/overview?workspace_id=${workspaceId}&range=${range}`),
  },
  storage: {
    summary: (workspaceId: string) =>
      apiFetch<{
        used_bytes: number
        quota_bytes: number
        provider: string
        breakdown: Record<string, number>
        projects: { id: string; title: string; source: string; status: string; size: number; mediaId?: string | null }[]
      }>(`/storage/summary?workspace_id=${workspaceId}`),
    cleanup: (workspaceId: string) =>
      apiFetch<{ cleaned_records: number; reclaimed_bytes: number }>(`/storage/cleanup?workspace_id=${workspaceId}`, {
        method: "POST",
      }),
  },
  notifications: {
    list: () => apiFetch<{ unread_count: number; notifications: StudioNotification[] }>("/notifications"),
    markRead: () => apiFetch<{ marked_read: number }>("/notifications/read", { method: "POST", body: JSON.stringify({}) }),
  },
}

export interface AuthUserBundle {
  id: string
  email: string
  display_name: string
  active_workspace_id: string | null
  preferences: Record<string, unknown>
  workspaces: Creator[]
}
