import Image from "next/image"
import {
  CalendarDays, Camera, Check, Film, MonitorPlay, Music2, ScanLine, Upload,
} from "lucide-react"
import type { CSSProperties } from "react"
import type { IntroVisualKind } from "./copy"
import styles from "./onboarding.module.css"

const amplitudes = [7, 11, 5, 13, 19, 9, 21, 26, 13, 8, 16, 28, 20, 12, 32, 21, 12, 18, 10, 14, 23, 27, 14, 8, 17, 26, 15, 7, 17, 20, 10, 7]
const releasePlan = [
  { time: "09:00", platform: "YouTube Shorts", clip: "The quiet miles", icon: MonitorPlay },
  { time: "12:30", platform: "Instagram Reels", clip: "At the edge of the frame", icon: Camera },
  { time: "18:00", platform: "TikTok", clip: "What the wind takes", icon: Music2 },
]

function CropCorners({ className = "" }: { className?: string }) {
  return <div className={[styles.corners, className].filter(Boolean).join(" ")}><i /><i /><i /><i /></div>
}

function FrameStudy({ welcome }: { welcome: boolean }) {
  return (
    <div className={styles.frameStudy}>
      <div className={styles.frameBacking} />
      <div className={styles.wideFrame}>
        <Image src="/media/hero.webp" alt="" fill sizes="(max-width: 650px) 76vw, 425px" />
        <span className={styles.frameLabel}>16:9 SOURCE</span>
        <CropCorners className={styles.sourceCrop} />
      </div>
      <div className={styles.verticalFrame}>
        <Image src="/media/hero.webp" alt="" fill sizes="(max-width: 650px) 30vw, 145px" />
        <CropCorners className={styles.portraitCrop} />
        <span className={styles.frameLabel}>9:16 CUT</span>
        <p className={styles.caption}>{welcome ? "The quiet" : "Hold the"}<br /><em>{welcome ? "miles." : "frame."}</em></p>
      </div>
      <span className={styles.visualFoot}><ScanLine size={13} /> {welcome ? "Wide frame → vertical cut" : "Safe area · caption preview"}</span>
    </div>
  )
}

function ImportVisual() {
  return (
    <div className={styles.importVisual}>
      <div className={styles.importBacking} />
      <div className={styles.uploadFrame}>
        <div className={styles.frameHeader}><Film size={14} /> <strong>Field Notes</strong><span>16:9</span></div>
        <div className={styles.uploadMedia}>
          <Image src="/media/coast.webp" alt="" fill sizes="(max-width: 650px) 64vw, 360px" />
        </div>
        <div className={styles.fileRow}><Upload size={14} /> <span>Source footage</span></div>
      </div>
      <div className={styles.sourceLabels}>
        {["Video upload", "YouTube", "Twitch", "Kick"].map((source) => <span key={source}>{source}</span>)}
      </div>
    </div>
  )
}

function MomentsVisual() {
  return (
    <div className={styles.timelineVisual}>
      <div className={styles.frameHeader}><Film size={14} /> <strong>Example timeline</strong><span>00:42</span></div>
      <div className={styles.filmstrip}>
        {[14, 34, 56, 70].map((position) => (
          <div key={position}>
            <Image src="/media/hero.webp" alt="" fill sizes="100px" style={{ objectPosition: `${position}% center` }} />
          </div>
        ))}
      </div>
      <div className={styles.timeTrack}>
        <div className={styles.waveform}>
          {amplitudes.map((height, index) => <i key={index} style={{ "--height": `${height}px` } as CSSProperties} />)}
        </div>
        <span className={styles.selectedRange} />
        <span className={styles.playhead} />
      </div>
      <div className={styles.ruler}><span>00:00</span><span>00:14</span><span>00:28</span><span>00:42</span></div>
    </div>
  )
}

function ReleaseVisual() {
  return (
    <div className={styles.releaseVisual}>
      <div className={styles.frameHeader}><CalendarDays size={15} /> <strong>Release plan</strong><span>Example day</span></div>
      {releasePlan.map(({ time, platform, clip, icon: Icon }, index) => (
        <div className={styles.releaseRow} key={platform} data-highlight={index === 1 || undefined}>
          <span>{time}</span>
          <div className={styles.platformIcon}><Icon size={15} /></div>
          <div><strong>{clip}</strong><span>{platform}</span></div>
        </div>
      ))}
    </div>
  )
}

function CompleteVisual() {
  return (
    <div className={styles.completeVisual}>
      <div className={styles.completionPhoto}>
        <Image src="/media/dunes.webp" alt="" fill sizes="(max-width: 650px) 76vw, 425px" />
      </div>
      <CropCorners className={styles.completeCrop} />
      <div className={styles.completeIcon}><Check size={31} strokeWidth={1.55} /></div>
    </div>
  )
}

export function IntroVisual({ kind }: { kind: IntroVisualKind }) {
  return (
    <div className={styles.visual} data-visual={kind} aria-hidden="true">
      {(kind === "welcome" || kind === "edit") && <FrameStudy welcome={kind === "welcome"} />}
      {kind === "import" && <ImportVisual />}
      {kind === "moments" && <MomentsVisual />}
      {kind === "release" && <ReleaseVisual />}
      {kind === "complete" && <CompleteVisual />}
    </div>
  )
}
