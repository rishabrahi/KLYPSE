"use client"

import Link from "next/link"
import { ArrowLeft, Check, Clapperboard, Download, Film, Focus, Maximize, Pause, Play, Plus, Save, Volume2, VolumeX } from "lucide-react"
import { motion, MotionConfig } from "motion/react"
import { useEffect, useEffectEvent, useRef, useState, type CSSProperties } from "react"
import { useBrowserReady } from "@/hooks/use-browser-ready"
import { useMediaUrl } from "@/hooks/use-media-url"
import { api, resolveApiAssetUrl } from "@/services/api"
import { useAuth } from "@/stores/auth"
import { useStudio } from "@/stores/studio"
import type { Clip, Project } from "@/types/studio"
import { useStudioPreferences } from "@/features/settings/preferences"
import { Inspector } from "./inspector"
import { Timeline } from "./timeline"
import { aspectRatios, clamp, defaultEditorSettings, timecode, type EditorSettings } from "./model"
import styles from "./editor.module.css"

type Draft = { title: string; hook: string; start: number; end: number; settings: EditorSettings }

function Caption({ settings, time, start, end }: { settings: EditorSettings; time: number; start: number; end: number }) {
  const style = settings.captionStyle
  const words = settings.caption.trim().split(/\s+/).filter(Boolean)
  if (!style.enabled || !words.length || time < start || time > end) return null
  const index = Math.floor(clamp((time - start) / Math.max(end - start, 0.1), 0, 0.99999) * words.length)
  const group = Math.floor(index / 6) * 6
  return (
    <div
      className={styles.caption}
      data-position={style.position}
      aria-hidden="true"
      style={{
        color: style.color,
        fontFamily:
          style.font === "Geist"
            ? "var(--font-geist-sans), Arial, sans-serif"
            : style.font === "Georgia"
              ? "Georgia, serif"
              : "monospace",
        fontWeight: style.weight,
        fontSize: `clamp(11px, ${style.size / 3}cqw, 46px)`,
        textAlign: style.alignment,
        textShadow: style.shadow ? "0 2px 7px #000d, 0 1px 1px #000" : undefined,
        WebkitTextStroke: style.outline ? ".066em #111" : undefined,
        paintOrder: "stroke fill",
      }}
    >
      <span data-background={style.background}>
        {words.slice(group, group + 6).map((word, i) => (
          <span
            key={group + i}
            style={{ color: style.preset === "dynamic" && i + group === index ? style.highlight : undefined }}
          >
            {i > 0 ? " " : ""}
            {word}
          </span>
        ))}
      </span>
    </div>
  )
}

function Workspace({ clip, project }: { clip: Clip; project?: Project }) {
  const updateClip = useStudio((state) => state.updateClip)
  const toggleQueue = useStudio((state) => state.toggleExport)
  const startExportRender = useStudio((state) => state.startExportRender)
  const queued = useStudio((state) => state.exportQueue.includes(clip.id))
  const latestExport = useStudio((state) => state.exports.find((e) => e.clip_id === clip.id))
  const accessToken = useAuth((state) => state.accessToken)
  const reduceMotion = useStudioPreferences((state) => state.reducedMotion)
  const source = useMediaUrl(project)
  const poster = clip.thumbnail || project?.thumbnail
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLDivElement>(null)
  const [duration, setDuration] = useState(project?.duration || Math.max(clip.end, 0.1))
  const [time, setTime] = useState(clip.start)
  const [playing, setPlaying] = useState(false)
  const [failedSource, setFailedSource] = useState<string>()
  const [notice, setNotice] = useState("")
  const [changed, setChanged] = useState(false)
  const [versions, setVersions] = useState<{ id: string; version_number: number; aspect_ratio: string; crop_mode: string; created_at: string }[]>([])
  const [draft, setDraft] = useState<Draft>(() => ({
    title: clip.title,
    hook: clip.hook,
    start: clip.start,
    end: clip.end,
    settings: clip.settings ?? defaultEditorSettings(clip.transcript),
  }))
  const { settings } = draft
  const minLength = Math.min(0.1, duration)
  const start = clamp(draft.start, 0, duration - minLength)
  const end = clamp(draft.end, start + minLength, duration)
  const canPlay = Boolean(source && source !== failedSource)
  const track = `data:text/vtt;charset=utf-8,${encodeURIComponent(`WEBVTT\n\n00:00:00.000 --> 23:59:59.999\n${settings.caption.replace(/\n{2,}/g, "\n")}`)}`

  // Load persisted editor version from backend when authenticated
  useEffect(() => {
    if (!accessToken) return
    let active = true
    api.editor
      .load(clip.id)
      .then((res) => {
        if (!active || !res.active_version) return
        const ev = res.active_version
        setDraft({
          title: res.clip.title,
          hook: res.clip.hook,
          start: Number(ev.start_time ?? res.clip.start),
          end: Number(ev.end_time ?? res.clip.end),
          settings: {
            aspect: (ev.aspect_ratio as EditorSettings["aspect"]) || "9:16",
            crop: (ev.crop_mode as EditorSettings["crop"]) || "center",
            positionX: Number(ev.position_x ?? 50),
            positionY: Number(ev.position_y ?? 50),
            safeZone: Boolean(ev.safe_zone ?? true),
            volume: Number(ev.volume ?? 100),
            muted: Boolean(ev.muted ?? false),
            caption: String(ev.caption_text ?? res.clip.transcript),
            captionStyle: {
              ...defaultEditorSettings(res.clip.transcript).captionStyle,
              ...((ev.caption_style as Record<string, unknown>) || {}),
            },
            exportResolution: (ev.export_resolution as EditorSettings["exportResolution"]) || "1080p",
            exportQuality: (ev.export_quality as EditorSettings["exportQuality"]) || "high",
          },
        })
        setChanged(false)
      })
      .catch(() => {})
    api.editor
      .versions(clip.id)
      .then((res) => {
        if (active) setVersions(res.versions)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [accessToken, clip.id])

  useEffect(() => {
    if (videoRef.current) videoRef.current.volume = settings.volume / 100
  }, [settings.volume, source])

  function seek(value: number) {
    const nextTime = clamp(value, 0, duration)
    const video = videoRef.current
    if (video && video.readyState >= 1) video.currentTime = nextTime
    setTime(nextTime)
  }

  function update(changes: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...changes }))
    setChanged(true)
    setNotice("")
  }

  function updateSettings(changes: Partial<EditorSettings>) {
    setDraft((current) => ({ ...current, settings: { ...current.settings, ...changes } }))
    setChanged(true)
    setNotice("")

    if (accessToken && changes.crop === "smart") {
      void api.reframing
        .analyze(clip.id, changes.aspect ?? settings.aspect)
        .then((res) => {
          setDraft((cur) => ({
            ...cur,
            settings: {
              ...cur.settings,
              positionX: res.reframing.avg_center_x,
              positionY: res.reframing.avg_center_y,
            },
          }))
          setNotice(
            `Smart reframe tracked subject (${res.reframing.faces_detected} face frame(s)) to ${Math.round(res.reframing.avg_center_x)}%, ${Math.round(res.reframing.avg_center_y)}%.`,
          )
        })
        .catch(() => {})
    }
  }

  async function saveToBackend(nextTitle: string, nextHook: string, nextStart: number, nextEnd: number) {
    if (!accessToken) return
    try {
      await api.editor.save(clip.id, {
        title: nextTitle,
        hook: nextHook,
        start_time: nextStart,
        end_time: nextEnd,
        aspect_ratio: settings.aspect,
        crop_mode: settings.crop,
        position_x: settings.positionX,
        position_y: settings.positionY,
        safe_zone: settings.safeZone,
        volume: settings.volume,
        muted: settings.muted,
        caption_text: settings.caption,
        caption_style: settings.captionStyle,
        export_resolution: settings.exportResolution ?? "1080p",
        export_quality: settings.exportQuality ?? "high",
      })
      await api.captions.update(clip.id, {
        enabled: settings.captionStyle.enabled,
        preset: settings.captionStyle.preset,
        style: settings.captionStyle,
        text: settings.caption,
      })
      const verRes = await api.editor.versions(clip.id).catch(() => null)
      if (verRes) setVersions(verRes.versions)
      setNotice("Edits saved to your workspace.")
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not save edits to backend.")
    }
  }

  function save() {
    const title = draft.title.trim()
    if (!title) {
      setNotice("Add a title in the Frame inspector to save this clip.")
      return false
    }
    const hook = draft.hook.trim()
    updateClip(clip.id, { title, hook, start, end, settings })
    setDraft((current) => ({ ...current, title, start, end }))
    setChanged(false)
    if (accessToken) {
      setNotice("Saving edits…")
      void saveToBackend(title, hook, start, end)
    } else {
      setNotice("Edits saved in this browser.")
    }
    return true
  }

  async function playback() {
    const video = videoRef.current
    if (!video || !canPlay) return
    if (!video.paused) {
      video.pause()
      return
    }
    if (video.currentTime < start || video.currentTime >= end) seek(start)
    try {
      await video.play()
    } catch {
      setNotice("Playback is unavailable for this source.")
    }
  }

  const onShortcut = useEffectEvent((event: KeyboardEvent) => {
    const target = event.target
    if (target instanceof HTMLElement && target.closest("[role='dialog'], dialog")) return
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault()
      save()
    }
    if (event.code !== "Space" || event.repeat || event.defaultPrevented) return
    if (target instanceof HTMLElement && target.closest("button, a, input, select, textarea, [contenteditable]")) return
    event.preventDefault()
    void playback()
  })

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      onShortcut(event)
    }
    window.addEventListener("keydown", shortcut)
    return () => window.removeEventListener("keydown", shortcut)
  }, [])

  return (
    <MotionConfig reducedMotion={reduceMotion ? "always" : "user"}>
      <motion.div
        className={styles.editor}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 420, damping: 38 }}
      >
        <header className={styles.header}>
          <div className={styles.title}>
            <Link href="/clips" className={styles.icon} aria-label="Back to clips">
              <ArrowLeft size={19} />
            </Link>
            <div>
              <p>
                <Film size={13} aria-hidden="true" />
                {project?.title || "Clip library"} <span>/</span> Editor
              </p>
              <h1>{draft.title || "Untitled clip"}</h1>
            </div>
          </div>
          <div className={styles.actions}>
            <span className={styles.saveState} data-dirty={changed}>
              <i />
              {changed ? "Unsaved changes" : accessToken ? "Synced" : "Local preview"}
            </span>
            {accessToken && latestExport?.status === "completed" && latestExport.download_url && (
              <a href={resolveApiAssetUrl(latestExport.download_url)} className={styles.secondary} download>
                <Download size={15} /> Download MP4
              </a>
            )}
            <button type="button" className={styles.secondary} onClick={save}>
              <Save size={15} /> Save edits
            </button>
            <button
              type="button"
              className={styles.primary}
              onClick={() => {
                if (queued) {
                  toggleQueue(clip.id)
                  setNotice("Removed from the export queue.")
                } else if (save()) {
                  toggleQueue(clip.id)
                  if (accessToken) {
                    setNotice("Queued and starting FFmpeg render…")
                    void startExportRender(clip.id, {
                      resolution: settings.exportResolution ?? "1080p",
                      quality: settings.exportQuality ?? "high",
                    })
                  } else {
                    setNotice("Added to the local export queue. Sign in to render MP4 video.")
                  }
                }
              }}
            >
              {queued ? <Check size={16} /> : <Plus size={16} />}
              {queued ? "Remove from export queue" : "Queue export"}
            </button>
          </div>
        </header>
        <div className={styles.workspace}>
          <section className={styles.stage} aria-label="Video preview">
            <header className={styles.panelHeader}>
              <i className={styles.lamp} aria-hidden="true" />
              <h2>Preview</h2>
              <button
                type="button"
                className={styles.icon}
                aria-label="Safe-zone guides in preview"
                aria-pressed={settings.safeZone}
                onClick={() => updateSettings({ safeZone: !settings.safeZone })}
              >
                <Focus size={16} />
              </button>
            </header>
            <div className={styles.stageFloor}>
              <div
                ref={canvasRef}
                className={styles.canvas}
                data-aspect={settings.aspect}
                data-crop={settings.crop}
                style={
                  {
                    "--ratio": aspectRatios[settings.aspect],
                    "--position": `${settings.positionX}% ${settings.positionY}%`,
                  } as CSSProperties
                }
              >
                {poster && (settings.crop === "blur" || !canPlay) && (
                  <div
                    className={styles.poster}
                    data-blur={settings.crop === "blur"}
                    style={{ backgroundImage: `url("${poster}")` }}
                    aria-hidden="true"
                  />
                )}
                {source && (
                  <video
                    key={source}
                    ref={videoRef}
                    aria-label="Source video"
                    src={source}
                    poster={poster}
                    muted={settings.muted}
                    preload="metadata"
                    playsInline
                    onLoadedMetadata={(event) => {
                      const video = event.currentTarget
                      if (!Number.isFinite(video.duration) || video.duration <= 0) return
                      const firstFrame = draft.start < video.duration ? draft.start : 0
                      setDuration(video.duration)
                      if (firstFrame !== draft.start) setDraft((current) => ({ ...current, start: firstFrame }))
                      video.currentTime = firstFrame
                      setTime(firstFrame)
                    }}
                    onTimeUpdate={(event) => {
                      const video = event.currentTarget
                      if (!video.paused && video.currentTime >= end) {
                        video.currentTime = end
                        video.pause()
                      }
                      setTime(video.currentTime)
                    }}
                    onPlay={() => setPlaying(true)}
                    onPause={() => setPlaying(false)}
                    onEnded={() => setPlaying(false)}
                    onError={() => {
                      setFailedSource(source)
                      setPlaying(false)
                    }}
                  >
                    <track kind="captions" label="Clip caption" srcLang="en" src={track} />
                  </video>
                )}
                {settings.safeZone && (
                  <div className={styles.guide} aria-hidden="true">
                    <i />
                    <i />
                    <i />
                    <i />
                  </div>
                )}
                {settings.crop === "smart" && <div className={styles.subject} aria-hidden="true" />}
                <Caption settings={settings} time={time} start={start} end={end} />
                {canPlay && !playing && (
                  <button
                    className={styles.canvasPlay}
                    type="button"
                    aria-label="Play preview on canvas"
                    onClick={() => void playback()}
                  >
                    <Play size={19} fill="currentColor" />
                  </button>
                )}
                {!canPlay && (
                  <div className={styles.noMedia} role="status">
                    {source ? "Couldn’t load this video" : "No playable source"}
                  </div>
                )}
              </div>
            </div>
            <footer className={styles.transport}>
              <button
                type="button"
                className={styles.icon}
                aria-label={playing ? "Pause preview" : "Play preview"}
                onClick={() => void playback()}
                disabled={!canPlay}
              >
                {playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
              </button>
              <span className={styles.timecode}>
                {timecode(time, true)} <span>/ {timecode(duration, true)}</span>
              </span>
              <span className={styles.aspectPill}>{settings.aspect}</span>
              <button
                type="button"
                className={styles.icon}
                aria-label={settings.muted ? "Unmute preview" : "Mute preview"}
                onClick={() => updateSettings({ muted: !settings.muted })}
              >
                {settings.muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
              </button>
              <button
                type="button"
                className={styles.icon}
                aria-label="Expand preview"
                disabled={!canPlay}
                onClick={() => {
                  void canvasRef.current?.requestFullscreen?.().catch(() => setNotice("Fullscreen is unavailable in this browser."))
                }}
              >
                <Maximize size={16} />
              </button>
            </footer>
          </section>
          <Timeline
            source={source}
            mediaId={project?.mediaId}
            bytes={project?.size ?? 0}
            duration={duration}
            time={time}
            start={start}
            end={end}
            poster={poster}
            caption={settings.captionStyle.enabled ? settings.caption : ""}
            seek={seek}
            trimStart={(value) => {
              const next = clamp(Math.round(value * 100) / 100, 0, end - minLength)
              update({ start: next, end })
              seek(next)
            }}
            trimEnd={(value) => {
              const next = clamp(Math.round(value * 100) / 100, start + minLength, duration)
              update({ start, end: next })
              seek(next)
            }}
          />
          <Inspector
            details={draft}
            settings={settings}
            updateDetails={update}
            update={updateSettings}
            versions={accessToken ? versions : undefined}
            onRestoreVersion={
              accessToken
                ? (versionId) => {
                    void api.editor
                      .restoreVersion(clip.id, versionId)
                      .then((res) => {
                        const ev = res.version
                        setDraft((cur) => ({
                          ...cur,
                          start: Number(ev.start_time ?? cur.start),
                          end: Number(ev.end_time ?? cur.end),
                          settings: {
                            ...cur.settings,
                            aspect: (ev.aspect_ratio as EditorSettings["aspect"]) || cur.settings.aspect,
                            crop: (ev.crop_mode as EditorSettings["crop"]) || cur.settings.crop,
                            positionX: Number(ev.position_x ?? cur.settings.positionX),
                            positionY: Number(ev.position_y ?? cur.settings.positionY),
                            caption: String(ev.caption_text ?? cur.settings.caption),
                            exportResolution: (ev.export_resolution as EditorSettings["exportResolution"]) || "1080p",
                            exportQuality: (ev.export_quality as EditorSettings["exportQuality"]) || "high",
                          },
                        }))
                        setChanged(false)
                        setNotice(`Restored version v${String(ev.version_number ?? "")}.`)
                      })
                      .catch(() => setNotice("Could not restore edit version."))
                  }
                : undefined
            }
            onDownloadCaptions={(format) => {
              const durationSec = Math.max(0.5, end - start)
              const fmt = (sec: number, comma: boolean) => {
                const ms = Math.round(sec * 1000)
                const h = String(Math.floor(ms / 3600000)).padStart(2, "0")
                const m = String(Math.floor((ms % 3600000) / 60000)).padStart(2, "0")
                const s = String(Math.floor((ms % 60000) / 1000)).padStart(2, "0")
                const r = String(ms % 1000).padStart(3, "0")
                return `${h}:${m}:${s}${comma ? "," : "."}${r}`
              }
              const body =
                format === "vtt"
                  ? `WEBVTT\n\n00:00:00.000 --> ${fmt(durationSec, false)}\n${settings.caption}\n`
                  : `1\n00:00:00,000 --> ${fmt(durationSec, true)}\n${settings.caption}\n`
              const url = URL.createObjectURL(new Blob([body], { type: "text/plain;charset=utf-8" }))
              const a = document.createElement("a")
              a.href = url
              a.download = `${draft.title || "captions"}.${format}`
              a.click()
              window.setTimeout(() => URL.revokeObjectURL(url), 1000)
            }}
          />
        </div>
        <footer className={styles.editorFooter}>
          <span>
            {latestExport
              ? `Export ${latestExport.status}${latestExport.status === "processing" ? ` (${latestExport.progress}%)` : ""}`
              : accessToken
                ? "Edits persist to PostgreSQL and apply to FFmpeg exports."
                : "Settings affect the local preview."}
          </span>
          <output role="status">{notice}</output>
        </footer>
      </motion.div>
    </MotionConfig>
  )
}

export function Editor({ clipId }: { clipId?: string }) {
  const ready = useBrowserReady()
  const clip = useStudio((state) =>
    clipId
      ? state.clips.find((item) => item.id === clipId)
      : state.clips.find((item) =>
          state.projects.some((project) => project.id === item.projectId && project.creatorId === state.activeCreatorId),
        ),
  )
  const project = useStudio((state) => state.projects.find((item) => item.id === clip?.projectId))
  if (!ready) return <section className={styles.empty} aria-busy="true">Loading editor…</section>
  if (!clip)
    return (
      <section className={styles.empty}>
        <Clapperboard size={31} aria-hidden="true" />
        <h1>Open a clip to edit</h1>
        <p>Choose a clip from your library to edit the frame, timing, and captions.</p>
        <Link href="/clips" className={styles.primary}>
          Browse clips
        </Link>
      </section>
    )
  return <Workspace key={clip.id} clip={clip} project={project} />
}
