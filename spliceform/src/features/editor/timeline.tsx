"use client"

import { Captions, Clapperboard, Minus, Plus, Scissors, Volume2 } from "lucide-react"
import { useEffect, useRef, useState, type CSSProperties, type PointerEvent } from "react"
import { api } from "@/services/api"
import { useAuth } from "@/stores/auth"
import { clamp, timecode } from "./model"
import styles from "./editor.module.css"

function useAudioLevels(source: string | undefined, mediaId: string | undefined, bytes: number, duration: number) {
  const [audio, setAudio] = useState<{ source: string; values: number[] }>()
  const accessToken = useAuth((state) => state.accessToken)
  const supported = Boolean(
    source?.startsWith("/media/") ||
      (source?.startsWith("blob:") && bytes > 0 && bytes <= 12 * 1024 * 1024 && duration <= 90),
  )

  useEffect(() => {
    if (mediaId && accessToken) {
      let active = true
      api.media
        .waveform(mediaId)
        .then((res) => {
          if (active && res.peaks?.length && source) {
            setAudio({ source, values: res.peaks })
          }
        })
        .catch(() => {})
      return () => {
        active = false
      }
    }

    if (!source || !supported || typeof OfflineAudioContext === "undefined") return
    const controller = new AbortController()
    async function measure(url: string) {
      try {
        const response = await fetch(url, { signal: controller.signal })
        if (!response.ok) return
        const context = new OfflineAudioContext(1, 1, 8000)
        const samples = (await context.decodeAudioData(await response.arrayBuffer())).getChannelData(0)
        const windowSize = Math.max(1, Math.floor(samples.length / 92))
        const values = Array.from({ length: 92 }, (_, index) => {
          const from = index * windowSize
          const until = Math.min(samples.length, from + windowSize)
          let power = 0
          for (let offset = from; offset < until; offset += 1) power += samples[offset] ** 2
          return Math.sqrt(power / Math.max(1, until - from))
        })
        const max = Math.max(...values, 0.003)
        if (!controller.signal.aborted)
          setAudio({ source: url, values: values.map((value) => Math.round(4 + (81 * value) / max)) })
      } catch {
        // Unsupported audio containers retain the neutral timeline track.
      }
    }
    void measure(source)
    return () => controller.abort()
  }, [source, mediaId, accessToken, supported])

  return audio?.source === source ? audio?.values : undefined
}

type TimelineProps = {
  source?: string
  mediaId?: string
  bytes: number
  duration: number
  time: number
  start: number
  end: number
  poster?: string
  caption: string
  seek: (time: number) => void
  trimStart: (time: number) => void
  trimEnd: (time: number) => void
}

export function Timeline({
  source,
  mediaId,
  bytes,
  duration,
  time,
  start,
  end,
  poster,
  caption,
  seek,
  trimStart,
  trimEnd,
}: TimelineProps) {
  const [zoom, setZoom] = useState(1)
  const trackRef = useRef<HTMLDivElement>(null)
  const levels = useAudioLevels(source, mediaId, bytes, duration)
  const selection = { left: `${(100 * start) / duration}%`, width: `${(100 * (end - start)) / duration}%` }

  function drag(event: PointerEvent<HTMLButtonElement>, update: (value: number) => void) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
    const rect = trackRef.current?.getBoundingClientRect()
    if (rect?.width) update(((event.clientX - rect.left) / rect.width) * duration)
  }

  return (
    <section className={styles.timeline} aria-label="Editing timeline">
      <header className={styles.panelHeader}>
        <Scissors size={16} aria-hidden="true" />
        <h2>Timeline</h2>
        <span className={styles.meta}>{timecode(end - start, true)} selection</span>
        <div className={styles.zoom}>
          <button
            type="button"
            className={styles.icon}
            aria-label="Zoom out"
            disabled={zoom <= 1}
            onClick={() => setZoom(zoom - 0.5)}
          >
            <Minus size={15} />
          </button>
          <output aria-live="polite">{zoom * 100}%</output>
          <button
            type="button"
            className={styles.icon}
            aria-label="Zoom in"
            disabled={zoom >= 3}
            onClick={() => setZoom(zoom + 0.5)}
          >
            <Plus size={15} />
          </button>
        </div>
      </header>
      <div className={styles.trackArea}>
        <div className={styles.trackLabels}>
          <span>Time</span>
          <span>
            <Clapperboard size={14} />
            Video
          </span>
          <span>
            <Volume2 size={14} />
            Audio
          </span>
          <span>
            <Captions size={14} />
            Captions
          </span>
        </div>
        <div className={styles.scrollTrack}>
          <div className={styles.trackGrid} ref={trackRef} style={{ width: `${zoom * 100}%` }}>
            <div className={styles.ruler} aria-hidden="true">
              {Array.from({ length: 7 }, (_, i) => (
                <span key={i}>{timecode((i * duration) / 6)}</span>
              ))}
            </div>
            <input
              className={styles.seek}
              type="range"
              aria-label="Seek timeline"
              min={0}
              max={duration}
              step={0.01}
              value={clamp(time, 0, duration)}
              onChange={(event) => seek(event.currentTarget.valueAsNumber)}
            />
            <div className={styles.videoTrack}>
              <div className={styles.strip} aria-hidden="true">
                {Array.from({ length: 9 }, (_, i) => (
                  <div
                    key={i}
                    style={poster ? { backgroundImage: `url("${poster}")`, backgroundPosition: `${30 + i * 5}% 48%` } : undefined}
                  />
                ))}
              </div>
              <div className={styles.selection} style={selection}>
                <span>Clip selection</span>
                {(
                  [
                    ["start", start, trimStart],
                    ["end", end, trimEnd],
                  ] as const
                ).map(([edge, value, update]) => (
                  <button
                    key={edge}
                    type="button"
                    className={styles.trimHandle}
                    data-edge={edge}
                    aria-label={`Drag clip ${edge}`}
                    onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
                    onPointerMove={(event) => drag(event, update)}
                    onKeyDown={(event) => {
                      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return
                      event.preventDefault()
                      update(value + (event.key === "ArrowRight" ? 1 : -1) * (event.shiftKey ? 1 : 0.1))
                    }}
                  />
                ))}
              </div>
            </div>
            <div className={styles.audioTrack} role="img" aria-label={levels ? "Source audio waveform" : "Audio track guide"}>
              {levels?.map((value, i) => (
                <i aria-hidden="true" key={i} style={{ "--level": `${value}%` } as CSSProperties} />
              ))}
            </div>
            <div className={styles.captionTrack}>
              {caption.trim() && (
                <div style={selection}>
                  <Captions size={13} aria-hidden="true" />
                  <span>{caption}</span>
                </div>
              )}
            </div>
            <div
              className={styles.playhead}
              style={{ left: `${(100 * clamp(time, 0, duration)) / duration}%` }}
              aria-hidden="true"
            />
          </div>
        </div>
      </div>
      <div className={styles.trimFields}>
        <label>
          Clip start time{" "}
          <input
            aria-label="Clip start time"
            type="number"
            min={0}
            max={Math.max(0, end - 0.1)}
            step={0.01}
            value={start}
            onChange={(event) => {
              if (Number.isFinite(event.currentTarget.valueAsNumber)) trimStart(event.currentTarget.valueAsNumber)
            }}
          />{" "}
          sec
        </label>
        <label>
          Clip end time{" "}
          <input
            aria-label="Clip end time"
            type="number"
            min={Math.min(duration, start + 0.1)}
            max={duration}
            step={0.01}
            value={end}
            onChange={(event) => {
              if (Number.isFinite(event.currentTarget.valueAsNumber)) trimEnd(event.currentTarget.valueAsNumber)
            }}
          />{" "}
          sec
        </label>
      </div>
    </section>
  )
}
