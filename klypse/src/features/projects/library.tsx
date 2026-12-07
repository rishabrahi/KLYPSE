"use client"

import { projectHref, editorHref } from "@/lib/studio-routes"
import { ArrowUpRight, Check, ChevronRight, Clapperboard, HardDrive, Radio, Scissors, Search, Send, Sparkles, Upload } from "lucide-react"
import Image from "next/image"
import Link from "next/link"
import { useState } from "react"
import { useAuth } from "@/stores/auth"
import { useStudio } from "@/stores/studio"
import type { Project } from "@/types/studio"
import { bytes, Empty, Heading, Meter, NewProject, Section, Thumb, time } from "./ui"

const actions = [
  { title: "Import a video", href: "/projects/new", icon: Upload },
  { title: "Find a clip", href: "/clips", icon: Scissors },
  { title: "Open live studio", href: "/live", icon: Radio },
]

function ProjectCards({ projects }: { projects: Project[] }) {
  return <div className="pj-cards">{projects.map((project) => <Link className="pj-project-card" key={project.id} href={projectHref(project.id)}><Thumb src={project.thumbnail} label={project.duration ? time(project.duration) : undefined} /><strong>{project.title}</strong><small>{project.status} · {project.source === "sample" ? "Sample footage" : project.source === "upload" ? "Local video" : "Video link"}</small></Link>)}</div>
}

export function Dashboard() {
  const all = useStudio((state) => state.projects)
  const clips = useStudio((state) => state.clips)
  const posts = useStudio((state) => state.posts)
  const creators = useStudio((state) => state.creators)
  const active = useStudio((state) => state.activeCreatorId)
  const accessToken = useAuth((state) => state.accessToken)
  const projects = all.filter((item) => item.creatorId === active)
  const sample = projects.find((item) => item.source === "sample")
  const projectIds = new Set(projects.map((item) => item.id))
  const localClips = clips.filter((clip) => projectIds.has(clip.projectId))
  const localClipIds = new Set(localClips.map((clip) => clip.id))
  const latestPost = posts.filter((post) => localClipIds.has(post.clipId)).sort((a,b) => Date.parse(b.scheduledAt) - Date.parse(a.scheduledAt))[0]
  const creator = creators.find((item) => item.id === active)
  const localBytes = projects.reduce((sum, item) => sum + item.size, 0)
  const totalBytes = all.reduce((sum, item) => sum + item.size, 0)
  const processing = projects.filter((item) => item.status === "analyzing").length
  const ready = projects.filter((item) => item.status === "ready").length

  return <div className="pj-screen">
    <Heading title="Your cutting room." description={`${creator?.name || "Your workspace"} · Pick up an edit or bring in something new.`} action={<NewProject />} />
    <div className="pj-dashboard">
      <section className="pj-hero" aria-labelledby="pj-feature-title">
        <Image src="/media/hero.webp" alt="" fill unoptimized loading="eager" sizes="(max-width: 820px) 100vw, 60vw" />
        <span className="pj-corners" aria-hidden="true" />
        <span className="pj-hero-label"><Clapperboard size={14} /> SAMPLE FOOTAGE</span>
        <div className="pj-hero-copy"><h2 id="pj-feature-title">Find the moment.</h2><p>Follow a sample cut from raw footage to a clip you can make your own.</p><Link className="pj-btn" href={sample ? projectHref(sample.id) : "/projects/new/?sample=1"}>{sample ? "Explore sample project" : "Try sample footage"} <ArrowUpRight size={15} /></Link></div>
      </section>
      <div className="pj-side">
        <section className="pj-panel pj-pad"><header className="pj-panel-head"><h2>Quick actions</h2><Sparkles size={17} /></header>{actions.map(({ title, href, icon: Icon }) => <Link className="pj-shortcut" href={href} key={href}><span><Icon size={15} /></span>{title}<ChevronRight size={14} /></Link>)}</section>
        <section className="pj-panel pj-pad pj-storage"><header className="pj-panel-head"><h2>Local storage</h2><HardDrive size={17} /></header><Meter value={totalBytes ? localBytes / totalBytes * 100 : 0} label="Current workspace share of saved source media" /><div className="pj-meta"><span>{bytes(localBytes)} in this workspace</span><Link href="/storage" className="pj-quiet">Manage <ChevronRight size={14} /></Link></div></section>
      </div>
    </div>
    <div className="pj-dashboard">
      <Section title="Recent projects" href="/projects" label="All projects">{projects.length ? <ProjectCards projects={projects.slice(0,3)} /> : <Empty title="A clean timeline" text="Import footage or try the sample to start a project here." action={<NewProject />} />}</Section>
      <Section title="Workspace activity" href="/analytics" label="Overview"><div className="pj-panel pj-activity">
        <div><Check size={16} /><span><strong>{ready} {ready === 1 ? "project" : "projects"} ready</strong><small>{projects.length} in this workspace</small></span></div>
        <div><Sparkles size={16} /><span><strong>{processing ? `${processing} processing` : "No active processing"}</strong><small>{accessToken ? "AI analysis pipeline" : "Analysis simulation"}</small></span></div>
        <div><Send size={16} /><span><strong>{latestPost ? `${latestPost.platform} · ${latestPost.status}` : "No publishing activity"}</strong><small><Link className="pj-quiet" href="/publishing">{latestPost?.title || "Open schedule"}</Link></small></span></div>
      </div></Section>
    </div>
    <Section title="Recent clips" href="/clips" label="Browse clips">{localClips.length ? <div className="pj-cards">{localClips.slice(0,3).map((clip) => <Link className="pj-panel pj-mini" key={clip.id} href={editorHref(clip.id)}><Thumb src={clip.thumbnail} /><span><strong>{clip.title}</strong><small>{time(clip.end - clip.start)} · {clip.category}</small></span></Link>)}</div> : <Empty title="No clips yet" text="Run the demo analysis to see example clip candidates." />}</Section>
  </div>
}

export function Projects() {
  const projects = useStudio((state) => state.projects)
  const active = useStudio((state) => state.activeCreatorId)
  const [query, setQuery] = useState("")
  const [status, setStatus] = useState("all")
  const [sort, setSort] = useState("new")
  const local = projects.filter((item) => item.creatorId === active)
  const shown = local.filter((item) => item.title.toLowerCase().includes(query.trim().toLowerCase()) && (status === "all" || status === item.status)).sort((a,b) => sort === "title" ? a.title.localeCompare(b.title) : (Date.parse(b.createdAt) - Date.parse(a.createdAt)) * (sort === "new" ? 1 : -1))
  return <div className="pj-screen"><Heading title="Projects" description="Source videos and their cuts, all in your current workspace." action={<NewProject />} />
    <div className="pj-toolbar"><label className="pj-search"><Search size={15}/><input className="pj-field" type="search" aria-label="Search projects" placeholder="Search projects" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
    <select className="pj-field" aria-label="Project status" value={status} onChange={(event) => setStatus(event.target.value)}><option value="all">All statuses</option><option value="ready">Ready</option><option value="draft">Draft</option><option value="analyzing">Analyzing</option><option value="failed">Failed</option></select>
    <select className="pj-field" aria-label="Project sort order" value={sort} onChange={(event) => setSort(event.target.value)}><option value="new">Newest first</option><option value="old">Oldest first</option><option value="title">Title A–Z</option></select><small aria-live="polite">{shown.length} {shown.length === 1 ? "project" : "projects"}</small></div>
    {shown.length ? <ProjectCards projects={shown} /> : local.length ? <Empty title="No matching projects" text="Try a different search or reset your filters." action={<button type="button" className="pj-btn" onClick={() => { setQuery(""); setStatus("all") }}>Clear filters</button>} /> : <Empty title="Start with a source video" text="Add a file, save a supported video link, or open the sample footage." action={<NewProject />} />}
  </div>
}
