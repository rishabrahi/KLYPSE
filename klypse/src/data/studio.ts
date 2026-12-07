import type { Clip, Creator, Post, Project } from "@/types/studio"

export const sampleCreators: Creator[] = [
  {
    id: "fieldwork", name: "Fieldwork Studio", avatar: "F", color: "#dcf66b",
    language: "English", captionStyle: "Dynamic", aspectRatio: "9:16", clipDuration: 30,
    aiPreference: "Balanced", publishingPreference: "Manual review",
  },
  {
    id: "afterhours", name: "After Hours", avatar: "A", color: "#eab191",
    language: "English", captionStyle: "Bold Creator", aspectRatio: "9:16", clipDuration: 20,
    aiPreference: "Strong hooks", publishingPreference: "Manual review",
  },
]

export const sampleProjects: Project[] = [
  { id: "sample-film", title: "The Long Way Home", source: "sample", thumbnail: "/media/hero.webp", duration: 48, size: 0, createdAt: "2026-11-29T15:00:00Z", creatorId: "fieldwork", status: "ready" },
  { id: "sample-dunes", title: "Where the dunes move", source: "sample", thumbnail: "/media/dunes.webp", duration: 48, size: 0, createdAt: "2026-11-26T12:00:00Z", creatorId: "fieldwork", status: "ready" },
  { id: "sample-coast", title: "At the waterline", source: "sample", thumbnail: "/media/coast.webp", duration: 48, size: 0, createdAt: "2026-11-21T15:00:00Z", creatorId: "fieldwork", status: "ready" },
  { id: "sample-afterhours", title: "After Hours dispatch", source: "sample", thumbnail: "/media/street.webp", duration: 48, size: 0, createdAt: "2026-11-24T15:00:00Z", creatorId: "afterhours", status: "draft" },
]

export const sampleClips: Clip[] = [
  {
    id: "sample-clip", projectId: "sample-film", title: "The quiet part of leaving",
    hook: "The best part of going away is seeing what you've been carrying.",
    category: "Story", transcript: "When you leave the road behind, there’s a moment when everything goes quiet. At first it’s strange. Then you realize it’s what you came for.",
    start: 0, end: 16, score: 96, thumbnail: "/media/hero.webp", selected: false,
  },
  {
    id: "sample-clip-dunes", projectId: "sample-dunes", title: "Where the dunes move",
    hook: "The landscape looked completely different yesterday.", category: "Visual",
    transcript: "The wind reshapes the ridgeline every evening. In the morning you wake up to an entirely new map.",
    start: 12, end: 24, score: 92, thumbnail: "/media/dunes.webp", selected: false,
  },
  {
    id: "sample-clip-portrait", projectId: "sample-film", title: "What we take with us",
    hook: "I brought everything I thought I needed.", category: "Insight",
    transcript: "I brought everything I thought I needed. Then I learned the difference between the things I needed and the things I was used to.",
    start: 24, end: 36, score: 89, thumbnail: "/media/portrait.webp", selected: false,
  },
  {
    id: "sample-clip-coast", projectId: "sample-coast", title: "Follow the tide",
    hook: "There’s no straight line to the water.", category: "Visual",
    transcript: "We followed the tide through the rocks, and found that the sound of the water got there before we did.",
    start: 36, end: 48, score: 87, thumbnail: "/media/coast.webp", selected: false,
  },
]

export const samplePosts: Post[] = [
  { id: "demo-post-one", clipId: "sample-clip", title: "The quiet part of leaving", description: "A short from The Long Way Home.", platform: "YouTube", scheduledAt: "2026-12-04T10:30:00", status: "scheduled" },
  { id: "demo-post-two", clipId: "sample-clip-dunes", title: "A different map every morning", description: "An excerpt from Where the dunes move.", platform: "Instagram", scheduledAt: "2026-11-26T12:00:00", status: "published" },
  { id: "demo-post-three", clipId: "sample-clip-coast", title: "Follow the tide", description: "Example of a post awaiting a valid connection.", platform: "TikTok", scheduledAt: "2026-11-28T12:00:00", status: "failed" },
]
