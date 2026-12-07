"use client"

import { useSearchParams } from "next/navigation"
import { Analysis } from "@/features/projects"

export function QueryContent() {
  const projectId = useSearchParams().get("id") ?? undefined
  return <Analysis projectId={projectId} />
}
