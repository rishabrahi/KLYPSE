"use client"

import Image from "next/image"
import { Crosshair, Pause, Play, Radio, ScanLine } from "lucide-react"
import { useInView } from "motion/react"
import { useRef, useState, type CSSProperties } from "react"
import styles from "./marketing.module.css"
import { useHomeReady } from "./use-home-ready"

const waveform = [10, 17, 14, 23, 19, 31, 15, 25, 11, 20, 27, 12, 19, 11, 24, 26, 10, 19, 27, 15, 22, 14, 19, 10, 17, 13, 20, 11, 15]

export function EditingPreview() {
  const [aspect, setAspect] = useState<"source" | "portrait">("portrait")
  const ready = useHomeReady()
  return (
    <div className={styles.featureVisual} data-aspect={aspect}>
      <Image src="/media/coast.webp" alt="Waves breaking along a rocky coast" fill sizes="(max-width: 620px) 90vw, 50vw" />
      <div className={styles.editorCrop} aria-hidden="true">
        <i /><i /><i /><i />
        <span className={styles.editorSafe} />
      </div>
      <span className={styles.featureStatus}><ScanLine size={13} aria-hidden="true" /> {aspect === "portrait" ? "9:16" : "16:9"}</span>
      <span className={styles.featureCaption}>Follow the coastline.</span>
      <div className={styles.frameControls} role="group" aria-label="Frame preview">
        <Crosshair size={15} aria-hidden="true" />
        <button type="button" disabled={!ready} aria-pressed={aspect === "source"} onClick={() => setAspect("source")}>Source</button>
        <button type="button" disabled={!ready} aria-pressed={aspect === "portrait"} onClick={() => setAspect("portrait")}>Portrait</button>
      </div>
    </div>
  )
}

export function SignalPreview() {
  const ref = useRef<HTMLDivElement>(null)
  const inView = useInView(ref, { amount: 0.2 })
  const [playing, setPlaying] = useState(true)
  const ready = useHomeReady()
  return (
    <div className={`${styles.featureVisual} ${styles.signalVisual}`} ref={ref} data-playing={inView && playing}>
      <Image src="/media/portrait.webp" alt="" fill sizes="(max-width: 620px) 90vw, 50vw" />
      <span className={styles.featureStatus}><i /> Sample signal</span>
      <span className={styles.recordStatus}>Recording off</span>
      <div className={styles.liveMoment}>
        <div className={styles.signalHead}>
          <p><Radio size={15} aria-hidden="true" /> Example moment <time>12:48</time></p>
          <button type="button" disabled={!ready} className={styles.signalControl} aria-label={playing ? "Pause signal" : "Play signal"} onClick={() => setPlaying(!playing)}>
            {playing ? <Pause size={13} aria-hidden="true" /> : <Play size={13} aria-hidden="true" />}
          </button>
        </div>
        <div className={styles.bars} aria-hidden="true">
          {waveform.map((height, index) => <i key={index} style={{ "--bar-height": `${height}px`, "--bar-delay": `${index * -0.073}s` } as CSSProperties} />)}
          <span />
        </div>
      </div>
    </div>
  )
}
