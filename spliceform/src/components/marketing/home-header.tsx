"use client"

import Link from "next/link"
import { ArrowUpRight, Menu, X } from "lucide-react"
import { useId, useRef, useState } from "react"
import { IntroTrigger } from "./onboarding"
import styles from "./marketing.module.css"
import { useHomeReady } from "./use-home-ready"

const links = [
  ["#workflow", "Workflow"],
  ["#editing", "Editing"],
  ["#publishing", "Publishing"],
] as const

export function Wordmark() {
  return <span className={styles.wordmark}><span className={styles.mark} aria-hidden="true" />KLYPSE<span>.</span></span>
}

export function HomeHeader() {
  const [expanded, setExpanded] = useState(false)
  const navigationId = useId()
  const toggle = useRef<HTMLButtonElement>(null)
  const ready = useHomeReady()

  return (
    <header className={styles.header} onKeyDown={(event) => {
      if (event.key !== "Escape" || !expanded) return
      setExpanded(false)
      toggle.current?.focus()
    }}>
      <div className={styles.headerInner}>
        <Link href="/" aria-label="KLYPSE home"><Wordmark /></Link>
        <nav id={navigationId} className={styles.nav} data-expanded={expanded} aria-label="Landing page">
          {links.map(([href, label]) => <a href={href} key={href} onClick={() => setExpanded(false)}>{label}</a>)}
        </nav>
        <div className={styles.headerActions}>
          <IntroTrigger className={styles.headerTour}>Take a tour</IntroTrigger>
          <Link className={styles.outline} href="/dashboard">Open studio <ArrowUpRight size={14} aria-hidden="true" /></Link>
          <button
            ref={toggle}
            type="button"
            disabled={!ready}
            className={styles.menuToggle}
            aria-label={expanded ? "Close menu" : "Open menu"}
            aria-controls={navigationId}
            aria-expanded={expanded}
            onClick={() => setExpanded((open) => !open)}
          >
            {expanded ? <X size={19} aria-hidden="true" /> : <Menu size={19} aria-hidden="true" />}
          </button>
        </div>
      </div>
    </header>
  )
}
