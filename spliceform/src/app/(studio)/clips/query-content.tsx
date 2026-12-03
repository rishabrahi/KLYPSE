"use client"

import { useSearchParams } from "next/navigation"
import { Clips } from "@/features/projects"

export function QueryContent() {
  const projectId = useSearchParams().get("project") ?? undefined
  return <Clips projectId={projectId} />
}
