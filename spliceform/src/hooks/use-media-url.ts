"use client"

import { useEffect, useState } from "react"
import { resolveApiAssetUrl } from "@/services/api"
import { browserVideoSource, getMedia } from "@/services/media"
import type { Project } from "@/types/studio"

export function useMediaUrl(project?: Project): string | undefined {
  const mediaId = project?.mediaId
  const remoteStreamUrl = project?.mediaStreamUrl
  const [local, setLocal] = useState<{ id: string; url: string }>()

  useEffect(() => {
    if (!mediaId || remoteStreamUrl) return
    let active = true
    let objectUrl: string | undefined
    getMedia(mediaId)
      .then((media) => {
        if (!active || !media) return
        objectUrl = URL.createObjectURL(media)
        setLocal({ id: mediaId, url: objectUrl })
      })
      .catch(() => {
        // The project can still be opened using its poster when media is unavailable.
      })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [mediaId, remoteStreamUrl])

  if (remoteStreamUrl) return resolveApiAssetUrl(remoteStreamUrl)
  if (project?.source === "sample") return "/media/sample.mp4"
  if (project?.source === "url") return browserVideoSource(project.sourceUrl)
  return local?.id === mediaId ? local?.url : undefined
}
