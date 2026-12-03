"use client"
import { projectHref } from "@/lib/studio-routes"
import { ArrowRight, Clapperboard, Link2, Upload } from "lucide-react"
import { useRouter } from "next/navigation"
import { useEffect, useRef, useState } from "react"
import { useForm } from "react-hook-form"
import { sampleProjects } from "@/data/studio"
import { useBrowserReady } from "@/hooks/use-browser-ready"
import { api } from "@/services/api"
import { browserVideoSource, saveMedia } from "@/services/media"
import { useAuth } from "@/stores/auth"
import { useStudio } from "@/stores/studio"
import type { Project } from "@/types/studio"
import { bytes, Heading, time } from "./ui"

type Source = {
  type: Project["source"]
  title: string
  name: string
  video?: string
  sourceUrl?: string
  file?: File
  duration: number
  thumbnail: string
}

const providers = [
  { name: "YouTube", domains: ["youtube.com", "youtu.be"] },
  { name: "Twitch", domains: ["twitch.tv"] },
  { name: "Kick", domains: ["kick.com"] },
]
function parseSource(value: string) {
  try {
    const url = new URL(value.trim())
    if (!["https:", "http:"].includes(url.protocol) || url.username || url.password) return
    const provider = providers.find(({ domains }) =>
      domains.some((domain) => url.hostname === domain || url.hostname.endsWith(`.${domain}`)),
    )
    if (provider && url.pathname !== "/") return { name: provider.name, href: url.href, video: undefined }
    const video = browserVideoSource(url.href)
    if (video) return { name: "Direct link", href: url.href, video }
  } catch {
    return
  }
}
function sampleSource(): Source {
  const sample = sampleProjects[0]
  return {
    type: "sample",
    name: "KLYPSE sample",
    title: sample.title,
    video: "/media/sample.mp4",
    duration: sample.duration,
    thumbnail: sample.thumbnail,
  }
}
function captureFrame(video: HTMLVideoElement) {
  if (!video.videoWidth || !video.videoHeight) return
  const canvas = document.createElement("canvas")
  canvas.width = Math.min(360, video.videoWidth)
  canvas.height = Math.round((canvas.width / video.videoWidth) * video.videoHeight)
  const context = canvas.getContext("2d")
  if (!context) return
  context.drawImage(video, 0, 0, canvas.width, canvas.height)
  return canvas.toDataURL("image/webp", 0.67)
}

export function ImportWorkspace({ initialSample = false }: { initialSample?: boolean }) {
  const router = useRouter()
  const browserReady = useBrowserReady()
  const activeCreatorId = useStudio((state) => state.activeCreatorId)
  const addProject = useStudio((state) => state.addProject)
  const syncFromBackend = useStudio((state) => state.syncFromBackend)
  const accessToken = useAuth((state) => state.accessToken)
  const [source, setSource] = useState<Source | undefined>(() => (initialSample ? sampleSource() : undefined))
  const [error, setError] = useState("")
  const [mediaError, setMediaError] = useState("")
  const [saving, setSaving] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [dragging, setDragging] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)
  const url = source?.video
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<{ address: string }>({ defaultValues: { address: "" } })
  useEffect(() => {
    if (url?.startsWith("blob:")) return () => URL.revokeObjectURL(url)
  }, [url])

  function chooseFile(file?: File) {
    if (!file) return
    if (!file.size) {
      setError("Choose a video with recorded footage.")
      return
    }
    if (!file.type.startsWith("video/") && !/\.(mp4|webm|mov|mkv|m4v|ogv)$/i.test(file.name)) {
      setError("Choose a video file such as MP4, WebM, MOV, or MKV.")
      return
    }
    if (file.size > 350 * 1024 ** 2) {
      setError("Choose a video smaller than 350 MB.")
      return
    }
    setError("")
    setMediaError("")
    setSource({
      type: "upload",
      file,
      name: file.name,
      title: file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").slice(0, 100) || "Untitled video",
      video: URL.createObjectURL(file),
      duration: 0,
      thumbnail: "",
    })
  }
  async function chooseUrl({ address }: { address: string }) {
    const link = parseSource(address)
    if (!link) return
    setError("")
    setMediaError("")
    if (accessToken) {
      try {
        const info = await api.imports.validate(link.href)
        setSource({
          type: "url",
          title: info.title || `${link.name} video`,
          name: info.platform || link.name,
          video: info.is_direct_media ? link.href : link.video,
          sourceUrl: link.href,
          duration: 0,
          thumbnail: info.thumbnail_url || "",
        })
        return
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not validate URL.")
        return
      }
    }
    setSource({
      type: "url",
      title: `${link.name} video`,
      name: link.name,
      video: link.video,
      sourceUrl: link.href,
      duration: 0,
      thumbnail: "",
    })
  }
  async function save(status: Project["status"]) {
    if (!source || saving || (source.file && !source.duration && !accessToken)) return
    const title = source.title.trim()
    if (!title) {
      setError("Enter a project title.")
      return
    }
    setSaving(true)
    setError("")
    setUploadProgress(0)

    if (accessToken) {
      try {
        const created = await api.projects.create({
          workspace_id: activeCreatorId,
          title,
          source: source.type,
          source_url: source.sourceUrl,
          thumbnail_url: source.thumbnail.startsWith("http") ? source.thumbnail : "",
          duration: source.duration,
          size_bytes: source.file?.size ?? 0,
          status: "draft",
        })
        if (source.file) {
          await api.media.upload(created.id, source.file, setUploadProgress)
        }
        if (status === "analyzing") {
          await api.projects.analyze(created.id)
        }
        await syncFromBackend()
        router.push(projectHref(created.id))
        return
      } catch (err) {
        setSaving(false)
        setError(err instanceof Error ? err.message : "Failed to save project to backend.")
        return
      }
    }

    const id = crypto.randomUUID()
    try {
      if (source.file) await saveMedia(id, source.file)
      addProject({
        id,
        title,
        source: source.type,
        sourceUrl: source.sourceUrl,
        mediaId: source.file ? id : undefined,
        duration: source.duration,
        thumbnail: source.thumbnail,
        size: source.file?.size ?? 0,
        creatorId: activeCreatorId,
        createdAt: new Date().toISOString(),
        status,
        analysisStartedAt: status === "analyzing" ? Date.now() : undefined,
      })
      router.push(projectHref(id))
    } catch {
      setSaving(false)
      setError("The video couldn’t be saved in this browser. Try a smaller file or free some storage.")
    }
  }

  return (
    <div className="pj-screen">
      <Heading
        title={source ? "Prepare your source." : "Bring your footage."}
        description={
          source ? "Review the source and give your project a name." : "Start with a local video, a link, or the studio sample."
        }
        back={{ href: "/projects", label: "Projects" }}
      />
      <input
        ref={fileInput}
        className="sr-only"
        tabIndex={-1}
        aria-label="Video file"
        type="file"
        disabled={!browserReady || saving}
        accept="video/*,.mp4,.webm,.mov,.mkv,.m4v,.ogv"
        onChange={(e) => {
          chooseFile(e.target.files?.[0])
          e.target.value = ""
        }}
      />
      {source ? (
        <div className="pj-two">
          {source.video ? (
            <video
              key={source.video}
              className="pj-video"
              src={source.video}
              poster={source.thumbnail || undefined}
              controls
              playsInline
              preload="auto"
              onLoadedMetadata={(e) => {
                const duration = e.currentTarget.duration
                if (Number.isFinite(duration) && duration > 0) setSource((value) => value && { ...value, duration })
              }}
              onLoadedData={(e) => {
                if (!source.file || source.thumbnail) return
                const thumbnail = captureFrame(e.currentTarget)
                if (thumbnail) setSource((value) => value && { ...value, thumbnail })
              }}
              onError={() =>
                setMediaError(
                  accessToken
                    ? "Browser preview unavailable for this container, but server upload & FFprobe inspection are still supported."
                    : "This browser couldn’t play the video. Try an H.264 MP4 or WebM file.",
                )
              }
            />
          ) : (
            <section className="pj-panel pj-drop">
              <span className="pj-aperture" aria-hidden="true" />
              <Link2 size={26} />
              <h2>{source.name}</h2>
              <p>Platform links are stored with your project. Playback and media extraction require an authorized upload or direct stream.</p>
            </section>
          )}
          <section className="pj-panel pj-pad pj-stack">
            <span className="pj-badge">{source.type === "upload" ? "Direct upload" : source.name}</span>
            <h2>Source details</h2>
            <label>
              Project title
              <input
                className="pj-field"
                value={source.title}
                maxLength={100}
                disabled={saving}
                onChange={(e) => setSource({ ...source, title: e.target.value })}
              />
            </label>
            <dl>
              <div>
                <dt>Duration</dt>
                <dd>{source.duration ? time(source.duration) : "Unavailable"}</dd>
              </div>
              <div>
                <dt>File size</dt>
                <dd>{source.file ? bytes(source.file.size) : "—"}</dd>
              </div>
            </dl>
            {mediaError && (
              <p className="pj-error" role="alert">
                {mediaError}
              </p>
            )}
            {(saving || (source.file && !source.duration && !mediaError && !accessToken)) && (
              <div role="status">
                <small>
                  {saving
                    ? accessToken
                      ? `Uploading to server… ${uploadProgress}%`
                      : "Saving to this browser…"
                    : "Reading video metadata…"}
                </small>
                <progress
                  value={saving && accessToken ? uploadProgress : undefined}
                  max={100}
                  aria-label={saving ? "Uploading video" : "Reading video metadata"}
                />
              </div>
            )}
            {error && (
              <p className="pj-error" role="alert">
                {error}
              </p>
            )}
            <p>
              {accessToken
                ? "Your footage uploads to your workspace storage for Faster-Whisper transcription, AI clip discovery, and FFmpeg rendering."
                : "Demo analysis uses example ranges and transcripts. Your footage stays in this browser."}
            </p>
            <div className="pj-actions">
              <button
                type="button"
                className="pj-btn pj-primary"
                disabled={saving || Boolean(source.file && !source.duration && !accessToken)}
                onClick={() => void save("analyzing")}
              >
                {accessToken ? "Start AI analysis" : "Start demo analysis"}
                <ArrowRight size={16} />
              </button>
              <button
                type="button"
                className="pj-btn"
                disabled={saving || Boolean(source.file && !source.duration && !accessToken)}
                onClick={() => void save("draft")}
              >
                Save draft
              </button>
              <button
                type="button"
                className="pj-btn pj-ghost"
                disabled={saving}
                onClick={() => {
                  setSource(undefined)
                  setError("")
                  setMediaError("")
                }}
              >
                Change source
              </button>
            </div>
          </section>
        </div>
      ) : (
        <>
          <div className="pj-two">
            <section
              className="pj-panel pj-drop"
              data-active={dragging}
              onDragEnter={(e) => {
                e.preventDefault()
                dragDepth.current++
                setDragging(true)
              }}
              onDragOver={(e) => {
                e.preventDefault()
                e.dataTransfer.dropEffect = "copy"
              }}
              onDragLeave={(e) => {
                e.preventDefault()
                dragDepth.current = Math.max(0, dragDepth.current - 1)
                if (!dragDepth.current) setDragging(false)
              }}
              onDrop={(e) => {
                e.preventDefault()
                dragDepth.current = 0
                setDragging(false)
                chooseFile(e.dataTransfer.files[0])
              }}
            >
              <span className="pj-aperture" aria-hidden="true" />
              <Upload size={26} />
              <h2>Direct upload</h2>
              <p>Drop a video here or pick a file. MP4, WebM, MOV, and MKV up to 350 MB.</p>
              <button
                className="pj-btn pj-primary"
                type="button"
                disabled={!browserReady}
                onClick={() => fileInput.current?.click()}
              >
                Choose video
                <ArrowRight size={16} />
              </button>
            </section>
            <form className="pj-panel pj-pad pj-stack" onSubmit={handleSubmit(chooseUrl)} noValidate>
              <Link2 size={26} />
              <h2>Use a video link</h2>
              <div className="pj-actions">
                {providers.map(({ name }) => (
                  <span className="pj-badge" key={name}>
                    {name}
                  </span>
                ))}
              </div>
              <label>
                Video URL
                <input
                  type="url"
                  className="pj-field"
                  placeholder="https://…"
                  aria-invalid={Boolean(errors.address)}
                  {...register("address", {
                    validate: (value) =>
                      parseSource(value) ? true : "Enter a YouTube, Twitch, Kick, or direct video URL.",
                  })}
                />
              </label>
              <p>Platform links are saved as references. Direct video links can play if the source allows it.</p>
              {errors.address?.message && (
                <p className="pj-error" role="alert">
                  {errors.address.message}
                </p>
              )}
              <button className="pj-btn" type="submit">
                Use link
                <ArrowRight size={16} />
              </button>
            </form>
          </div>
          <div className="pj-import-footer">
            {error ? (
              <p className="pj-error" role="alert">
                {error}
              </p>
            ) : (
              <small>{accessToken ? "Connected to KLYPSE workspace storage." : "No footage is sent to a server."}</small>
            )}
            <button
              type="button"
              className="pj-btn pj-ghost"
              onClick={() => {
                setError("")
                setMediaError("")
                setSource(sampleSource())
              }}
            >
              <Clapperboard size={16} />
              Use sample video
            </button>
          </div>
        </>
      )}
    </div>
  )
}
