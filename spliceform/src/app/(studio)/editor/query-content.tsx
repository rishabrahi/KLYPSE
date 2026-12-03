"use client"

import { useSearchParams } from "next/navigation"
import { Editor } from "@/features/editor"

export function QueryContent() {
  const clipId = useSearchParams().get("id") ?? undefined
  return <Editor clipId={clipId} />
}
