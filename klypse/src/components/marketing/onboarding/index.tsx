"use client"

import { ArrowDownRight, ArrowLeft, ArrowUpRight, X } from "lucide-react"
import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import Link from "next/link"
import { Dialog } from "radix-ui"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { completionIndex, introFrames, stepCount } from "./copy"
import { IntroVisual } from "./intro-visuals"
import styles from "./onboarding.module.css"
import { useHomeReady } from "../use-home-ready"

const preferenceKey = "spliceform_intro_completed"
const replayEvent = "klypse:open-intro"
let dismissedForThisPage = false

function canSkipAutoOpening() {
  if (dismissedForThisPage) return true
  try {
    if (window.localStorage.getItem(preferenceKey) === "true") return true
  } catch {
    // Session storage can still be available when persistent storage is blocked.
  }
  try {
    return window.sessionStorage.getItem(preferenceKey) === "true"
  } catch {
    return false
  }
}

function rememberDismissal() {
  dismissedForThisPage = true
  try {
    window.localStorage.setItem(preferenceKey, "true")
    return
  } catch {
    // Fall back to the current tab when the browser blocks persistent storage.
  }
  try {
    window.sessionStorage.setItem(preferenceKey, "true")
  } catch {
    // The in-memory flag covers subsequent navigations in this document.
  }
}

function activeElement() {
  const element = document.activeElement
  return element instanceof HTMLElement && element !== document.body ? element : null
}

function visibleTrigger() {
  return Array.from(document.querySelectorAll<HTMLButtonElement>("[data-klypse-intro-trigger]"))
    .find((button) => button.getClientRects().length > 0 && !button.closest("[inert]"))
}

export function IntroTrigger({ children = "Take a tour", className }: { children?: ReactNode; className?: string }) {
  const ready = useHomeReady()
  return (
    <button
      type="button"
      disabled={!ready}
      className={className}
      aria-haspopup="dialog"
      data-klypse-intro-trigger
      onClick={(event) => {
        window.dispatchEvent(new CustomEvent(replayEvent, { detail: event.currentTarget }))
      }}
    >
      {children}
    </button>
  )
}

function IntroProgress({ step }: { step: number }) {
  const label = `Step ${String(step).padStart(2, "0")} / ${String(stepCount).padStart(2, "0")}`
  return (
    <div className={styles.progress} role="progressbar" aria-label="Introduction progress" aria-valuemin={0} aria-valuemax={stepCount} aria-valuenow={step} aria-valuetext={label}>
      <span className={styles.technical} aria-hidden="true">{label}</span>
      <div className={styles.progressTrack} aria-hidden="true">
        {introFrames.slice(1, completionIndex).map(({ visual }, index) => (
          <span key={visual} data-current={index + 1 === step || undefined} data-passed={index + 1 < step || undefined}><i /></span>
        ))}
      </div>
    </div>
  )
}

const slide = {
  initial: (direction: number) => ({ opacity: 0, x: direction * 19, scale: 0.991 }),
  visible: { opacity: 1, x: 0, scale: 1 },
  exit: (direction: number) => ({ opacity: 0, x: direction * -15, scale: 0.994 }),
}

export function IntroController() {
  const [open, setOpen] = useState(false)
  const [index, setIndex] = useState(0)
  const [direction, setDirection] = useState(1)
  const heading = useRef<HTMLHeadingElement>(null)
  const opener = useRef<HTMLElement | null>(null)
  const leavingForStudio = useRef(false)
  const reducedMotion = useReducedMotion()
  const frame = introFrames[index] ?? introFrames[0]
  const currentStep = index > 0 && index < completionIndex

  useEffect(() => {
    const timer = canSkipAutoOpening() ? undefined : window.setTimeout(() => {
      if (canSkipAutoOpening()) return
      opener.current = activeElement()
      setOpen(true)
    }, 900)

    function replay(event: Event) {
      if (timer !== undefined) window.clearTimeout(timer)
      const button = (event as CustomEvent<unknown>).detail
      opener.current = button instanceof HTMLElement ? button : activeElement()
      leavingForStudio.current = false
      setIndex(0)
      setDirection(1)
      setOpen(true)
    }

    window.addEventListener(replayEvent, replay)
    return () => {
      if (timer !== undefined) window.clearTimeout(timer)
      window.removeEventListener(replayEvent, replay)
    }
  }, [])

  useEffect(() => {
    if (open) heading.current?.focus({ preventScroll: true })
  }, [index, open])

  function dismiss() {
    rememberDismissal()
    setOpen(false)
  }

  function move(next: number) {
    setDirection(next >= index ? 1 : -1)
    setIndex(next)
    if (next === completionIndex) rememberDismissal()
  }

  return (
    <Dialog.Root open={open} onOpenChange={(next) => { if (!next) dismiss() }}>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content
          className={styles.dialog}
          onOpenAutoFocus={(event) => {
            event.preventDefault()
            heading.current?.focus({ preventScroll: true })
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault()
            if (leavingForStudio.current) return
            const target = opener.current
            if (target?.isConnected && target.getClientRects().length) target.focus({ preventScroll: true })
            else visibleTrigger()?.focus({ preventScroll: true })
          }}
        >
          <header className={styles.topline}>
            <div className={styles.tourBrand}><span className={styles.mark} aria-hidden="true" /><span>Studio tour</span></div>
            {currentStep && <IntroProgress step={index} />}
            <Dialog.Close className={styles.close} type="button" aria-label="Close introduction"><X size={19} aria-hidden="true" /></Dialog.Close>
          </header>

          <div className={styles.body}>
            <div className={styles.demo}>
              <AnimatePresence initial={false} mode="wait" custom={direction}>
                <motion.div
                  className={styles.motionFrame}
                  key={frame.visual}
                  custom={direction}
                  variants={slide}
                  initial={reducedMotion ? false : "initial"}
                  animate="visible"
                  exit={reducedMotion ? undefined : "exit"}
                  transition={reducedMotion ? { duration: 0 } : { type: "spring", stiffness: 460, damping: 43, mass: 0.7 }}
                >
                  <IntroVisual kind={frame.visual} />
                </motion.div>
              </AnimatePresence>
            </div>
            <div className={styles.copy}>
              <Dialog.Title ref={heading} tabIndex={-1} className={styles.title}>{frame.title}</Dialog.Title>
              <Dialog.Description className={styles.description}>{frame.description}</Dialog.Description>
            </div>
          </div>

          <footer className={styles.actions}>
            <Dialog.Close className={styles.skip} type="button">Skip intro</Dialog.Close>
            <div className={styles.navigation}>
              {currentStep && <button type="button" className={styles.back} onClick={() => move(index - 1)}><ArrowLeft size={16} aria-hidden="true" /> Back</button>}
              {index === completionIndex ? (
                <Link className={styles.primary} href="/dashboard" onClick={() => {
                  leavingForStudio.current = true
                  dismiss()
                }}>{frame.action}<ArrowUpRight size={17} aria-hidden="true" /></Link>
              ) : (
                <button className={styles.primary} type="button" onClick={() => move(index + 1)}>
                  {frame.action}{index === 0 ? <ArrowDownRight size={17} aria-hidden="true" /> : <ArrowUpRight size={17} aria-hidden="true" />}
                </button>
              )}
            </div>
          </footer>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
