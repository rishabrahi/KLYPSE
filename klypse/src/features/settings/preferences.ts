"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type StudioTheme = "dark" | "light" | "system";

type Preferences = {
  name: string;
  email: string;
  theme: StudioTheme;
  reducedMotion: boolean;
  notifyProjects: boolean;
  notifyPublishing: boolean;
  language: string;
  ratio: string;
  remember: boolean;
  speechModel: string;
  speechLanguage: string;
  provider: { provider: string; model: string; baseUrl: string };
};

export const useStudioPreferences = create<Preferences & { update: (values: Partial<Preferences>) => void }>()(persist(
  (set) => ({
    name: "Alex Morgan", email: "", theme: "dark", reducedMotion: false, notifyProjects: true, notifyPublishing: false,
    language: "English", ratio: "9:16", remember: true, speechModel: "Whisper base", speechLanguage: "Auto-detect",
    provider: { provider: "OpenAI", model: "GPT-4.1 mini", baseUrl: "" },
    update: (preferences) => set(preferences),
  }),
  {
    name: "spliceform-preferences",
    version: 1,
    partialize: ({ update, ...preferences }) => {
      void update;
      return preferences.remember ? preferences : { remember: false };
    },
  },
));
