"use client"

import { CalendarDays, Camera, Music2, Play } from "lucide-react"
import { useState } from "react"
import styles from "./marketing.module.css"
import { useHomeReady } from "./use-home-ready"

const releasePlan = [
  {
    platform: "YouTube Shorts", time: "09:00", title: "The quiet miles", icon: Play,
    caption: "There’s a little clarity on the other side of the climb.",
  },
  {
    platform: "Instagram Reels", time: "12:30", title: "At the edge of the frame", icon: Camera,
    caption: "Where the rock breaks, follow the coastline.",
  },
  {
    platform: "TikTok", time: "18:00", title: "What the wind takes", icon: Music2,
    caption: "The dunes make a different map every morning.",
  },
]

export function ReleasePreview() {
  const [selected, setSelected] = useState(0)
  const ready = useHomeReady()
  return (
    <section className={styles.schedule} aria-label="Example release plan">
      <div className={styles.scheduleHead}><CalendarDays size={19} aria-hidden="true" /><strong>Release plan</strong><span>Example day</span></div>
      <div className={styles.scheduleRows} role="group" aria-label="Example release entries">
        {releasePlan.map(({ platform, time, title, icon: Icon }, index) => (
          <button type="button" disabled={!ready} className={styles.scheduleRow} aria-pressed={selected === index} onClick={() => setSelected(index)} key={platform}>
            <time dateTime={time}>{time}</time>
            <span className={styles.platformIcon}><Icon size={17} aria-hidden="true" /></span>
            <span><strong>{title}</strong><small>{platform}</small></span>
          </button>
        ))}
      </div>
      <div className={styles.releaseCaption} aria-live="polite">
        <span>Draft caption</span>
        <p>{releasePlan[selected].caption}</p>
      </div>
    </section>
  )
}
