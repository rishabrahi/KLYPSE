"use client"

import { projectHref, editorHref } from "@/lib/studio-routes"
import Link from "next/link"
import { ArrowRight, Search, X } from "lucide-react"
import { useState, type ReactNode, type RefObject } from "react"
import { useStudio } from "@/stores/studio"
import { routes } from "./navigation"

export type PanelRef = RefObject<HTMLDialogElement | null>

export function Panel({ label, panel, children, className = "" }: {
  label: string
  panel: PanelRef
  children: ReactNode
  className?: string
}) {
  return <dialog ref={panel} aria-label={label} className={`sf-panel ${className}`} onClick={(event) => {
    if (event.target !== event.currentTarget) return
    const bounds = event.currentTarget.getBoundingClientRect()
    if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) {
      event.currentTarget.close()
    }
  }}>
    <header className="sf-panel-heading">
      <h2>{label}</h2>
      <form method="dialog"><button className="sf-icon" aria-label={`Close ${label.toLowerCase()}`}><X size={18} aria-hidden="true" /></button></form>
    </header>
    {children}
  </dialog>
}

export function SearchPanel({ panel }: { panel: PanelRef }) {
  const [query, setQuery] = useState("")
  const current = useStudio((state) => state.activeCreatorId)
  const projects = useStudio((state) => state.projects)
  const clips = useStudio((state) => state.clips)
  const term = query.trim().toLowerCase()
  const scoped = projects.filter((project) => project.creatorId === current)
  const ids = new Set(scoped.map(({ id }) => id))
  const found = [
    ...routes.filter(({ label }) => label.toLowerCase().includes(term)).slice(0, 6),
    ...(term ? scoped.filter(({ title }) => title.toLowerCase().includes(term)).map(({ title, id }) => ({ label: title, href: projectHref(id) })) : []),
    ...(term ? clips.filter(({ projectId, title }) => ids.has(projectId) && title.toLowerCase().includes(term)).map(({ title, id }) => ({ label: title, href: editorHref(id) })) : []),
  ].slice(0, 12)

  return <Panel label="Search studio" panel={panel}>
    <label className="sf-search-field">
      <Search size={19} aria-hidden="true" />
      <input autoFocus type="search" value={query} onChange={(event) => setQuery(event.target.value)} aria-label="Find a page, project, or clip" placeholder="Find a page, project, or clip…" onKeyDown={(event) => {
        const result = panel.current?.querySelector<HTMLAnchorElement>(".sf-panel-item")
        if (event.key === "ArrowDown" && result) {
          event.preventDefault()
          result.focus()
        } else if (event.key === "Enter" && term && result) {
          event.preventDefault()
          result.click()
        }
      }} />
    </label>
    {found.length ? found.map(({ href, label }) => <Link className="sf-panel-item" key={href} href={href} onClick={() => panel.current?.close()}>
      <span>{label}</span><ArrowRight size={16} aria-hidden="true" />
    </Link>) : <p className="sf-panel-copy">No matching pages, projects, or clips.</p>}
  </Panel>
}
