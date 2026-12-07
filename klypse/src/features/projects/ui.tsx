import { ArrowLeft, ArrowUpRight, Clapperboard, Film, Plus } from "lucide-react"
import Image from "next/image"
import Link from "next/link"
import type { ReactNode } from "react"

export function time(seconds: number) {
  const n = Math.max(0, Math.floor(seconds))
  return `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`
}

export function bytes(n: number) {
  if (n < 1024) return `${n} B`
  return n < 1024 ** 2 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1024 ** 2).toFixed(1)} MB`
}

export function NewProject() {
  return <Link href="/projects/new" className="pj-btn pj-primary"><Plus size={16} /> New project</Link>
}

export function Heading({ title, description, action, back }: {title: string; description: string; action?: ReactNode; back?: { href: string; label: string }}) {
  return <header className="pj-heading"><div>{back && <Link className="pj-quiet pj-back" href={back.href}><ArrowLeft size={14} />{back.label}</Link>}<h1>{title}</h1><p>{description}</p></div>{action}</header>
}

export function Section({ title, href, label, children }: { title: string; href?: string; label?: string; children?: ReactNode }) {
  return <section className="pj-section"><header><h2>{title}</h2>{href && <Link href={href} className="pj-quiet">{label}<ArrowUpRight size={14} /></Link>}</header>{children}</section>
}

export function Thumb({ src, label, children }: { src?: string; label?: string; children?: ReactNode }) {
  return <div className="pj-thumb">{src ? <Image fill unoptimized src={src} alt="" sizes="(max-width: 600px) 90vw, 26vw" /> : <div className="pj-noimage"><Film size={22} /></div>}{label && <span className="pj-time">{label}</span>}{children}</div>
}

export function Empty({ title, text, action }: {title: string; text: string; action?: ReactNode}) {
  return <div className="pj-empty pj-panel"><Clapperboard size={23} /><h2>{title}</h2><p>{text}</p>{action}</div>
}

export function Meter({ value, label }: { value: number; label: string }) {
  return <div className="pj-meter" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value)} aria-label={label}><i style={{ width: `${value}%` }} /></div>
}
