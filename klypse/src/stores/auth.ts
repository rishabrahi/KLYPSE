"use client"

import { create } from "zustand"
import { persist } from "zustand/middleware"
import { getSupabaseClient, isSupabaseConfigured } from "@/lib/supabase"
import { api, registerTokenProvider, type AuthUserBundle } from "@/services/api"

interface AuthState {
  accessToken: string | null
  refreshToken: string | null
  user: AuthUserBundle | null
  mode: "demo" | "local" | "supabase"
  hydrated: boolean
  loading: boolean
  setSession: (accessToken: string, refreshToken: string, user: AuthUserBundle, mode: "local" | "supabase") => void
  clearSession: () => void
  hydrate: () => Promise<void>
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, displayName: string) => Promise<void>
  logout: () => Promise<void>
  refresh: () => Promise<string | null>
  deleteAccount: () => Promise<void>
}

export const useAuth = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      mode: "demo",
      hydrated: false,
      loading: false,

      setSession: (accessToken, refreshToken, user, mode) =>
        set({ accessToken, refreshToken, user, mode, hydrated: true }),

      clearSession: () =>
        set({ accessToken: null, refreshToken: null, user: null, mode: "demo", hydrated: true }),

      hydrate: async () => {
        if (get().loading) return
        set({ loading: true })
        try {
          const sb = getSupabaseClient()
          if (sb) {
            const { data } = await sb.auth.getSession()
            if (data.session) {
              set({
                accessToken: data.session.access_token,
                refreshToken: data.session.refresh_token,
                mode: "supabase",
              })
              const me = await api.auth.me()
              set({ user: me, hydrated: true, loading: false })
              return
            }
          }

          const token = get().accessToken
          if (token) {
            try {
              const me = await api.auth.me()
              set({ user: me, hydrated: true, loading: false })
              return
            } catch {
              const refreshed = await get().refresh()
              if (refreshed) {
                const me = await api.auth.me()
                set({ user: me, hydrated: true, loading: false })
                return
              }
              get().clearSession()
            }
          }
        } catch {
          // Backend unreachable or unauthenticated: stay cleanly in demo mode
        } finally {
          set({ hydrated: true, loading: false })
        }
      },

      login: async (email, password) => {
        const sb = getSupabaseClient()
        if (sb && isSupabaseConfigured()) {
          const { data, error } = await sb.auth.signInWithPassword({ email, password })
          if (error || !data.session) throw new Error(error?.message || "Sign in failed.")
          set({
            accessToken: data.session.access_token,
            refreshToken: data.session.refresh_token,
            mode: "supabase",
          })
          const me = await api.auth.me()
          set({ user: me, hydrated: true })
          return
        }
        const res = await api.auth.login({ email, password })
        set({
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          user: res.user,
          mode: "local",
          hydrated: true,
        })
      },

      register: async (email, password, displayName) => {
        const sb = getSupabaseClient()
        if (sb && isSupabaseConfigured()) {
          const { data, error } = await sb.auth.signUp({
            email,
            password,
            options: { data: { display_name: displayName } },
          })
          if (error) throw new Error(error.message)
          if (data.session) {
            set({
              accessToken: data.session.access_token,
              refreshToken: data.session.refresh_token,
              mode: "supabase",
            })
            const me = await api.auth.me()
            set({ user: me, hydrated: true })
          }
          return
        }
        const res = await api.auth.register({ email, password, display_name: displayName })
        set({
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          user: res.user,
          mode: "local",
          hydrated: true,
        })
      },

      logout: async () => {
        try {
          const sb = getSupabaseClient()
          if (sb) await sb.auth.signOut()
          if (get().accessToken) await api.auth.logout().catch(() => {})
        } finally {
          get().clearSession()
        }
      },

      refresh: async () => {
        const sb = getSupabaseClient()
        if (sb && get().mode === "supabase") {
          const { data } = await sb.auth.refreshSession()
          if (data.session) {
            set({ accessToken: data.session.access_token, refreshToken: data.session.refresh_token })
            return data.session.access_token
          }
          return null
        }
        const rt = get().refreshToken
        if (!rt) return null
        try {
          const res = await api.auth.refresh(rt)
          set({ accessToken: res.access_token, refreshToken: res.refresh_token, user: res.user })
          return res.access_token
        } catch {
          return null
        }
      },

      deleteAccount: async () => {
        await api.users.deleteAccount()
        const sb = getSupabaseClient()
        if (sb) await sb.auth.signOut().catch(() => {})
        get().clearSession()
      },
    }),
    {
      name: "spliceform-auth-v1",
      partialize: ({ accessToken, refreshToken, user, mode }) => ({
        accessToken,
        refreshToken,
        user,
        mode,
      }),
    },
  ),
)

registerTokenProvider({
  getAccessToken: () => useAuth.getState().accessToken,
  refreshAccessToken: () => useAuth.getState().refresh(),
})
