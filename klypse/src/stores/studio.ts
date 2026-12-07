"use client"

import { create } from "zustand"
import { persist } from "zustand/middleware"
import { sampleClips, sampleCreators, samplePosts, sampleProjects } from "@/data/studio"
import { api, resolveApiAssetUrl } from "@/services/api"
import { useAuth } from "@/stores/auth"
import type { Clip, Creator, ExportJob, Post, Project, StudioNotification } from "@/types/studio"

interface StudioData {
  projects: Project[]
  clips: Clip[]
  creators: Creator[]
  activeCreatorId: string
  exportQueue: string[]
  posts: Post[]
  exports: ExportJob[]
  notifications: StudioNotification[]
  unreadNotifications: number
  backendSynced: boolean
  syncing: boolean
}

interface StudioActions {
  addProject: (project: Project) => void
  updateProject: (id: string, change: Partial<Project>) => void
  removeProject: (id: string) => void
  addClips: (clips: Clip[]) => void
  updateClip: (id: string, change: Partial<Clip>) => void
  removeClip: (id: string) => void
  addCreator: (creator: Creator) => void
  updateCreator: (id: string, change: Partial<Creator>) => void
  removeCreator: (id: string) => void
  setActiveCreator: (id: string) => void
  toggleExport: (id: string) => void
  addPost: (post: Post) => void
  updatePost: (id: string, change: Partial<Post>) => void
  removePost: (id: string) => void
  syncFromBackend: () => Promise<void>
  startExportRender: (clipId: string, options?: { resolution?: string; quality?: string; format?: string }) => Promise<ExportJob | null>
  refreshExports: () => Promise<void>
  markNotificationsRead: () => Promise<void>
  applyWsEvent: (event: { type: string; workspace_id?: string; data?: Record<string, unknown> }) => void
}

function updateById<Item extends { id: string }>(items: Item[], id: string, change: Partial<Item>) {
  return items.map((item) => (item.id === id ? { ...item, ...change, id } : item))
}

function upsert<Item extends { id: string }>(items: Item[], item: Item) {
  return [item, ...items.filter(({ id }) => id !== item.id)]
}

function omitClips(state: StudioData, ids: Set<string>) {
  return {
    clips: state.clips.filter((clip) => !ids.has(clip.id)),
    posts: state.posts.filter((post) => !ids.has(post.clipId)),
    exportQueue: state.exportQueue.filter((id) => !ids.has(id)),
  }
}

function normalizeProject(raw: Project): Project {
  return {
    ...raw,
    thumbnail: resolveApiAssetUrl(raw.thumbnail) ?? raw.thumbnail,
    mediaStreamUrl: resolveApiAssetUrl(raw.mediaStreamUrl) ?? raw.mediaStreamUrl,
  }
}

function normalizeClip(raw: Clip): Clip {
  return {
    ...raw,
    thumbnail: resolveApiAssetUrl(raw.thumbnail) ?? raw.thumbnail,
  }
}

export const useStudio = create<StudioData & StudioActions>()(
  persist(
    (set, get) => ({
      projects: sampleProjects,
      clips: sampleClips,
      creators: sampleCreators,
      activeCreatorId: sampleCreators[0].id,
      exportQueue: [],
      posts: samplePosts,
      exports: [],
      notifications: [],
      unreadNotifications: 0,
      backendSynced: false,
      syncing: false,

      addProject: (project) => set((state) => ({ projects: upsert(state.projects, normalizeProject(project)) })),

      updateProject: (id, change) => {
        set((state) => ({ projects: updateById(state.projects, id, change) }))
        if (useAuth.getState().accessToken) {
          void api.projects
            .update(id, {
              title: change.title,
              duration: change.duration,
              status: change.status,
              thumbnail_url: change.thumbnail,
            })
            .catch(() => {})
        }
      },

      removeProject: (id) => {
        set((state) => ({
          projects: state.projects.filter((project) => project.id !== id),
          ...omitClips(state, new Set(state.clips.filter((clip) => clip.projectId === id).map((clip) => clip.id))),
        }))
        if (useAuth.getState().accessToken) {
          void api.projects.delete(id).catch(() => {})
        }
      },

      addClips: (clips) =>
        set((state) => {
          const projects = new Set(state.projects.map((project) => project.id))
          const combined = [...state.clips, ...clips.filter((clip) => projects.has(clip.projectId)).map(normalizeClip)]
          return { clips: [...new Map(combined.map((clip) => [clip.id, clip])).values()] }
        }),

      updateClip: (id, change) => {
        set((state) => ({ clips: updateById(state.clips, id, change) }))
        if (useAuth.getState().accessToken) {
          void api.clips
            .update(id, {
              title: change.title,
              hook: change.hook,
              category: change.category,
              transcript: change.transcript,
              start: change.start,
              end: change.end,
              selected: change.selected,
            })
            .catch(() => {})
        }
      },

      removeClip: (id) => {
        set((state) => omitClips(state, new Set([id])))
        if (useAuth.getState().accessToken) {
          void api.clips.delete(id).catch(() => {})
        }
      },

      addCreator: (creator) => {
        set((state) => ({
          creators: [...state.creators, creator],
          activeCreatorId: creator.id,
        }))
        if (useAuth.getState().accessToken) {
          void api.workspaces
            .create({
              name: creator.name,
              avatar: creator.avatar,
              color: creator.color,
              language: creator.language,
              caption_style: creator.captionStyle,
              aspect_ratio: creator.aspectRatio,
              clip_duration: creator.clipDuration,
              ai_preference: creator.aiPreference,
              publishing_preference: creator.publishingPreference,
            })
            .then((created) => {
              set((state) => ({
                creators: state.creators.map((c) => (c.id === creator.id ? created : c)),
                activeCreatorId: created.id,
              }))
              void get().syncFromBackend()
            })
            .catch(() => {})
        }
      },

      updateCreator: (id, change) => {
        set((state) => ({ creators: updateById(state.creators, id, change) }))
        if (useAuth.getState().accessToken) {
          void api.workspaces
            .update(id, {
              name: change.name,
              avatar: change.avatar,
              color: change.color,
              language: change.language,
              caption_style: change.captionStyle,
              aspect_ratio: change.aspectRatio,
              clip_duration: change.clipDuration,
              ai_preference: change.aiPreference,
              publishing_preference: change.publishingPreference,
            })
            .catch(() => {})
        }
      },

      removeCreator: (id) => {
        set((state) => {
          const creators = state.creators.filter((creator) => creator.id !== id)
          if (!creators.length) return state
          const activeCreatorId = state.activeCreatorId === id ? creators[0].id : state.activeCreatorId
          return {
            creators,
            activeCreatorId,
            projects: state.projects.map((project) =>
              project.creatorId === id ? { ...project, creatorId: activeCreatorId } : project,
            ),
          }
        })
        if (useAuth.getState().accessToken) {
          void api.workspaces
            .delete(id)
            .then(() => get().syncFromBackend())
            .catch(() => {})
        }
      },

      setActiveCreator: (id) => {
        set((state) => (state.creators.some((creator) => creator.id === id) ? { activeCreatorId: id } : state))
        if (useAuth.getState().accessToken) {
          void api.users
            .updateProfile({ active_workspace_id: id })
            .then(() => get().syncFromBackend())
            .catch(() => {})
        }
      },

      toggleExport: (id) =>
        set((state) => ({
          exportQueue: state.exportQueue.includes(id)
            ? state.exportQueue.filter((queuedId) => queuedId !== id)
            : state.clips.some((clip) => clip.id === id)
              ? [...state.exportQueue, id]
              : state.exportQueue,
        })),

      addPost: (post) => {
        set((state) => ({ posts: upsert(state.posts, post) }))
        if (useAuth.getState().accessToken) {
          void api.publishing
            .createPost({
              clip_id: post.clipId,
              platform: post.platform,
              title: post.title,
              description: post.description,
              scheduled_at: post.scheduledAt,
            })
            .then((created) => {
              set((state) => ({
                posts: state.posts.map((p) => (p.id === post.id ? created : p)),
              }))
            })
            .catch(() => {})
        }
      },

      updatePost: (id, change) => {
        set((state) => ({ posts: updateById(state.posts, id, change) }))
        if (useAuth.getState().accessToken) {
          void api.publishing
            .updatePost(id, {
              title: change.title,
              description: change.description,
              platform: change.platform,
              scheduled_at: change.scheduledAt,
            })
            .catch(() => {})
        }
      },

      removePost: (id) => {
        set((state) => ({ posts: state.posts.filter((post) => post.id !== id) }))
        if (useAuth.getState().accessToken) {
          void api.publishing.deletePost(id).catch(() => {})
        }
      },

      syncFromBackend: async () => {
        const auth = useAuth.getState()
        if (!auth.accessToken) return
        if (get().syncing) return
        set({ syncing: true })
        try {
          const wsRes = await api.workspaces.list()
          const workspaces = wsRes.workspaces
          if (!workspaces.length) {
            set({ backendSynced: true, syncing: false })
            return
          }
          const currentActive = get().activeCreatorId
          const userActive = auth.user?.active_workspace_id
          const activeId =
            workspaces.find((w) => w.id === currentActive)?.id ??
            workspaces.find((w) => w.id === userActive)?.id ??
            workspaces[0].id

          const [projRes, clipRes, expRes, postRes, notifRes] = await Promise.all([
            api.projects.list(activeId),
            api.clips.list(activeId),
            api.exports.list(activeId),
            api.publishing.posts(activeId),
            api.notifications.list().catch(() => ({ unread_count: 0, notifications: [] })),
          ])

          set({
            creators: workspaces,
            activeCreatorId: activeId,
            projects: projRes.projects.map(normalizeProject),
            clips: clipRes.clips.map(normalizeClip),
            exports: expRes.exports,
            posts: postRes.posts,
            notifications: notifRes.notifications,
            unreadNotifications: notifRes.unread_count,
            backendSynced: true,
            syncing: false,
          })
        } catch {
          set({ syncing: false })
        }
      },

      startExportRender: async (clipId, options) => {
        if (!useAuth.getState().accessToken) return null
        const created = await api.exports.create({
          clip_id: clipId,
          resolution: options?.resolution ?? "1080p",
          quality: options?.quality ?? "high",
          format: options?.format ?? "mp4",
        })
        set((state) => ({ exports: [created, ...state.exports.filter((e) => e.id !== created.id)] }))
        return created
      },

      refreshExports: async () => {
        if (!useAuth.getState().accessToken) return
        const activeId = get().activeCreatorId
        if (!activeId) return
        const res = await api.exports.list(activeId)
        set({ exports: res.exports })
      },

      markNotificationsRead: async () => {
        if (!useAuth.getState().accessToken) return
        await api.notifications.markRead().catch(() => {})
        set((state) => ({
          unreadNotifications: 0,
          notifications: state.notifications.map((n) => ({ ...n, read: true })),
        }))
      },

      applyWsEvent: (event) => {
        const data = event.data || {}
        if (event.type === "analysis_progress" && data.project_id) {
          const pid = String(data.project_id)
          const st = String(data.status || "")
          set((state) => ({
            projects: state.projects.map((p) =>
              p.id === pid
                ? {
                    ...p,
                    status: st === "completed" ? "ready" : st === "failed" ? "failed" : "analyzing",
                    errorMessage: data.error_message ? String(data.error_message) : p.errorMessage,
                    latestJob: {
                      id: String(data.job_id || ""),
                      status: st,
                      stage: String(data.stage || ""),
                      progress: Number(data.progress || 0),
                      error_message: data.error_message ? String(data.error_message) : null,
                    },
                  }
                : p,
            ),
          }))
          if (st === "completed") {
            void get().syncFromBackend()
          }
        } else if (event.type === "export_progress" && data.export_id) {
          const eid = String(data.export_id)
          const st = String(data.status || "")
          set((state) => ({
            exports: state.exports.map((e) =>
              e.id === eid
                ? {
                    ...e,
                    status: st as ExportJob["status"],
                    progress: Number(data.progress ?? e.progress),
                    error_message: data.error_message ? String(data.error_message) : e.error_message,
                  }
                : e,
            ),
          }))
          if (st === "completed" || st === "failed") {
            void get().refreshExports()
          }
        }
      },
    }),
    {
      name: "spliceform-studio-v1",
      partialize: ({ projects, clips, creators, activeCreatorId, exportQueue, posts }) => ({
        projects,
        clips,
        creators,
        activeCreatorId,
        exportQueue,
        posts,
      }),
    },
  ),
)
