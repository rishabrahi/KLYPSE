"use client"

import { Captions, Crop, SlidersHorizontal, Volume2 } from "lucide-react"
import { useState, type CSSProperties, type ReactNode } from "react"
import { aspectRatios, captionPresets, type AspectRatio, type CaptionPreset, type CaptionStyle, type EditorSettings } from "./model"
import styles from "./editor.module.css"

type Details = { title: string; hook: string }

const presets = [
  ["minimal", "Minimal", "The little things"],
  ["creator", "Bold creator", "MAKE IT COUNT"],
  ["dynamic", "Dynamic", "Find your moment"],
] as const
const sections = [
  ["frame", "Frame", Crop],
  ["captions", "Captions", Captions],
  ["audio", "Audio", Volume2],
] as const

function Field({ name, children }: { name: string; children: ReactNode }) {
  return <label className={styles.field}>{name}{children}</label>
}

function Toggle({ name, value, change }: { name: string; value: boolean; change: (value: boolean) => void }) {
  return <label className={styles.toggle}>{name}
    <input type="checkbox" checked={value} onChange={(event) => change(event.currentTarget.checked)} />
  </label>
}

function Range({ name, value, change, min = 0, max = 100, unit = "%" }: {
  name: string; value: number; change: (value: number) => void; min?: number; max?: number; unit?: string
}) {
  return <label className={styles.field}><span>{name} <output>{value}{unit}</output></span>
    <input aria-label={name} type="range" min={min} max={max} value={value} onChange={(event) => change(event.currentTarget.valueAsNumber)} />
  </label>
}

export function Inspector({
  details,
  settings,
  updateDetails,
  update,
  versions,
  onRestoreVersion,
  onDownloadCaptions,
}: {
  details: Details
  settings: EditorSettings
  updateDetails: (value: Partial<Details>) => void
  update: (value: Partial<EditorSettings>) => void
  versions?: { id: string; version_number: number; aspect_ratio: string; crop_mode: string; created_at: string }[]
  onRestoreVersion?: (versionId: string) => void
  onDownloadCaptions?: (format: "srt" | "vtt") => void
}) {
  const [tab, setTab] = useState<(typeof sections)[number][0]>("frame")
  const caption = settings.captionStyle
  const captionUpdate = (value: Partial<CaptionStyle>) => update({ captionStyle: { ...caption, ...value } })
  const selectPreset = (id: CaptionPreset) => captionUpdate({ ...captionPresets[id], enabled: caption.enabled })

  return <aside className={styles.inspector} aria-label="Clip inspector">
    <header className={styles.panelHeader}><SlidersHorizontal size={15} aria-hidden="true" /><h2>Inspector</h2></header>
    <div className={styles.tabs} role="tablist" aria-label="Inspector sections"
      onKeyDown={(event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return
        event.preventDefault()
        const current = sections.findIndex(([id]) => id === tab)
        const next = event.key === "Home" ? 0 : event.key === "End" ? sections.length - 1 : (current + (event.key === "ArrowRight" ? 1 : -1) + sections.length) % sections.length
        setTab(sections[next][0])
        event.currentTarget.querySelectorAll("button")[next]?.focus()
      }}>
      {sections.map(([id, name, Icon]) => <button key={id} type="button" id={`inspector-tab-${id}`} role="tab"
        aria-controls={`inspector-panel-${id}`} aria-selected={id === tab} tabIndex={id === tab ? 0 : -1} onClick={() => setTab(id)}>
        <Icon size={14} aria-hidden="true" />{name}
      </button>)}
    </div>
    <div className={styles.inspectorBody} key={tab} role="tabpanel" id={`inspector-panel-${tab}`} aria-labelledby={`inspector-tab-${tab}`}>
      {tab === "frame" && <>
        <section className={styles.controls}>
          <h3>Canvas</h3>
          <div className={styles.aspectGrid}>
            {(Object.keys(aspectRatios) as AspectRatio[]).map((aspect) => <button key={aspect} type="button" aria-pressed={aspect === settings.aspect} onClick={() => update({ aspect })}>
              <span aria-hidden="true" style={{ "--ratio": aspectRatios[aspect] } as CSSProperties} />{aspect}
            </button>)}
          </div>
          <Field name="Crop mode"><select value={settings.crop} onChange={(event) => update({ crop: event.currentTarget.value as EditorSettings["crop"] })}>
            <option value="center">Center crop</option><option value="fit">Fit to frame</option><option value="blur">Blurred backdrop</option><option value="smart">Smart crop preview</option>
          </select></Field>
          {settings.crop === "smart" && <p>Subject guides preview the frame. Automatic tracking requires a rendering integration.</p>}
          <Range name="Horizontal position" value={settings.positionX} change={(positionX) => update({ positionX })} />
          <Range name="Vertical position" value={settings.positionY} change={(positionY) => update({ positionY })} />
          <Toggle name="Safe-zone guides" value={settings.safeZone} change={(safeZone) => update({ safeZone })} />
        </section>
        <section className={styles.controls}>
          <h3>Clip details</h3>
          <Field name="Title"><input value={details.title} maxLength={120} onChange={(event) => updateDetails({ title: event.currentTarget.value })} /></Field>
          <Field name="Hook"><textarea value={details.hook} maxLength={320} rows={3} onChange={(event) => updateDetails({ hook: event.currentTarget.value })} /></Field>
          <div className={styles.fieldRow}>
            <Field name="Export resolution"><select value={settings.exportResolution ?? "1080p"} onChange={(event) => update({ exportResolution: event.currentTarget.value as EditorSettings["exportResolution"] })}>
              <option value="720p">720p</option><option value="1080p">1080p</option><option value="4k">4K</option>
            </select></Field>
            <Field name="Export quality"><select value={settings.exportQuality ?? "high"} onChange={(event) => update({ exportQuality: event.currentTarget.value as EditorSettings["exportQuality"] })}>
              <option value="medium">Medium</option><option value="high">High</option><option value="low">Draft</option>
            </select></Field>
          </div>
          {versions && versions.length > 0 && onRestoreVersion && (
            <Field name="Edit history">
              <select
                defaultValue=""
                onChange={(event) => {
                  if (event.currentTarget.value) {
                    onRestoreVersion(event.currentTarget.value)
                    event.currentTarget.value = ""
                  }
                }}
              >
                <option value="">Restore a saved version ({versions.length})…</option>
                {versions.map((v) => (
                  <option key={v.id} value={v.id}>
                    v{v.version_number} · {v.aspect_ratio} ({v.crop_mode})
                  </option>
                ))}
              </select>
            </Field>
          )}
        </section>
      </>}
      {tab === "captions" && <>
        <section className={styles.controls}>
          <h3>Caption presets</h3>
          <div className={styles.presets}>{presets.map(([id, label, words]) => <button type="button" key={id}
            aria-pressed={caption.preset === id} onClick={() => selectPreset(id)}><span data-preset={id} aria-hidden="true">{words}</span>{label}</button>)}</div>
          <Toggle name="Show captions" value={caption.enabled} change={(enabled) => captionUpdate({ enabled })} />
          <Field name="Caption text"><textarea rows={3} maxLength={600} value={settings.caption} onChange={(event) => update({ caption: event.currentTarget.value })} /></Field>
        </section>
        <section className={styles.controls}>
          <h3>Typography</h3>
          <div className={styles.fieldRow}>
            <Field name="Font"><select value={caption.font} onChange={(event) => captionUpdate({ font: event.currentTarget.value as CaptionStyle["font"] })}>
              <option>Geist</option><option>Georgia</option><option>Monospace</option>
            </select></Field>
            <Field name="Weight"><select value={caption.weight} onChange={(event) => captionUpdate({ weight: +event.currentTarget.value })}>
              <option value="400">Regular</option><option value="500">Medium</option><option value="700">Bold</option><option value="800">Heavy</option>
            </select></Field>
          </div>
          <Range name="Font size" value={caption.size} min={14} max={60} unit="px" change={(size) => captionUpdate({ size })} />
          <div className={styles.fieldRow}>
            <Field name="Text color"><input type="color" value={caption.color} onChange={(event) => captionUpdate({ color: event.currentTarget.value })} /></Field>
            <Field name="Highlight color"><input type="color" value={caption.highlight} onChange={(event) => captionUpdate({ highlight: event.currentTarget.value })} /></Field>
          </div>
        </section>
        <section className={styles.controls}>
          <h3>Placement and effects</h3>
          <div className={styles.fieldRow}>
            <Field name="Position"><select value={caption.position} onChange={(event) => captionUpdate({ position: event.currentTarget.value as CaptionStyle["position"] })}>
              <option value="top">Top</option><option value="middle">Middle</option><option value="bottom">Bottom</option>
            </select></Field>
            <Field name="Alignment"><select value={caption.alignment} onChange={(event) => captionUpdate({ alignment: event.currentTarget.value as CaptionStyle["alignment"] })}>
              <option value="left">Left</option><option value="center">Center</option><option value="right">Right</option>
            </select></Field>
          </div>
          <Toggle name="Background" value={caption.background} change={(background) => captionUpdate({ background })} />
          <Toggle name="Outline" value={caption.outline} change={(outline) => captionUpdate({ outline })} />
          <Toggle name="Shadow" value={caption.shadow} change={(shadow) => captionUpdate({ shadow })} />
          {onDownloadCaptions && (
            <div className={styles.fieldRow}>
              <button type="button" className={styles.presets} onClick={() => onDownloadCaptions("srt")}>
                Export SRT
              </button>
              <button type="button" className={styles.presets} onClick={() => onDownloadCaptions("vtt")}>
                Export VTT
              </button>
            </div>
          )}
        </section>
      </>}
      {tab === "audio" && <section className={styles.controls}>
        <h3>Source audio</h3>
        <Range name="Volume" value={settings.volume} change={(volume) => update({ volume })} />
        <Toggle name="Mute preview" value={settings.muted} change={(muted) => update({ muted })} />
        <p>These controls affect preview playback.</p>
      </section>}
    </div>
  </aside>
}
