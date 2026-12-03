"use client"

import Link from "next/link"
import { ArrowUpRight, AudioLines, ChevronsUpDown, Plus } from "lucide-react"
import { motion } from "motion/react"
import type { Creator } from "@/types/studio"
import { groups } from "./navigation"

export function Mark() {
  return <span className="sf-mark" aria-hidden="true"><i /><i /></span>
}

export function Avatar({ creator }: { creator?: Creator }) {
  return <span className="sf-avatar" style={{ backgroundColor: creator?.color }} aria-hidden="true">{creator?.avatar || "K"}</span>
}

export function Dock({
  path, creator, chooseWorkspace, close, mobile = false,
}: {
  path: string
  creator?: Creator
  chooseWorkspace: () => void
  close?: () => void
  mobile?: boolean
}) {
  return <div className="sf-dock-inner">
    {!mobile && <Link href="/" className="sf-brand"><Mark /> <span>KLYPSE<span>.</span></span></Link>}
    <button type="button" className="sf-workspace-choice" title="Switch workspace" aria-haspopup="dialog" onClick={chooseWorkspace}>
      <Avatar creator={creator} />
      <span><strong>{creator?.name ?? "Workspace"}</strong><small>Creator workspace</small></span>
      <ChevronsUpDown size={15} aria-hidden="true" />
    </button>
    <nav aria-label={mobile ? "Mobile studio navigation" : "Studio navigation"} className="sf-nav">
      {groups.map(({ title, links }) => <section key={title}>
        <h2>{title}</h2>
        {links.map(({ href, label, icon: Icon }) => {
          const active = path === href || path.startsWith(`${href}/`)
          return <Link key={href} href={href} onClick={close} aria-current={active ? "page" : undefined} className="sf-nav-link">
            {active && <motion.span className="sf-nav-highlight" layoutId={mobile ? "mobile-nav" : "desktop-nav"} transition={{ type: "spring", stiffness: 420, damping: 36 }} />}
            <Icon size={17} strokeWidth={1.65} aria-hidden="true" />{label}
          </Link>
        })}
      </section>)}
    </nav>
    <div className="sf-dock-bottom">
      <Link href="/projects/new" className="sf-primary" onClick={close}><Plus size={16} aria-hidden="true" /> New project</Link>
      <Link href="/" className="sf-home-link" onClick={close}><AudioLines size={15} aria-hidden="true" /><span>KLYPSE home</span><ArrowUpRight size={13} aria-hidden="true" /></Link>
    </div>
  </div>
}
