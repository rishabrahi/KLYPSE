"use client"

import { useSearchParams } from "next/navigation"
import { ImportWorkspace } from "@/features/projects"

export function QueryContent() {
  const initialSample = useSearchParams().get("sample") === "1"
  return <ImportWorkspace initialSample={initialSample} />
}
