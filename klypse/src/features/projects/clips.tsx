"use client"
import { projectHref, editorHref } from "@/lib/studio-routes"
import { ArrowUpRight, Check, ListPlus, Pencil, Play, Scissors, Search, Sparkles, Trash2, X } from "lucide-react"
import Link from "next/link"
import { useRef, useState, type FormEvent } from "react"
import { z } from "zod"
import { useMediaUrl } from "@/hooks/use-media-url"
import { useAuth } from "@/stores/auth"
import { useStudio } from "@/stores/studio"
import type { Clip, Project } from "@/types/studio"
import { Empty, Heading, NewProject, Thumb, time } from "./ui"

type Filter = "all" | "selected" | "queued"
type Panel = "preview" | "edit" | "remove"
const detailsSchema = z.object({
  title: z.string().trim().min(1, "Enter a clip title.").max(100),
  start: z.number().nonnegative("Start time must be zero or later."),
  end: z.number().positive("Enter an end time greater than zero."),
}).refine(({ start, end }) => end > start, { message: "End time must be after the start time." })

export function Clips({ projectId }: { projectId?: string }) {
  const projects = useStudio((state) => state.projects)
  const clips = useStudio((state) => state.clips)
  const active = useStudio((state) => state.activeCreatorId)
  const exportQueue = useStudio((state) => state.exportQueue)
  const updateClip = useStudio((state) => state.updateClip)
  const removeClip = useStudio((state) => state.removeClip)
  const toggleExport = useStudio((state) => state.toggleExport)
  const accessToken = useAuth((state) => state.accessToken)
  const [query, setQuery] = useState("")
  const [category, setCategory] = useState("all")
  const [sort, setSort] = useState("score")
  const [view, setView] = useState<Filter>("all")
  const [dialog, setDialog] = useState<{ clip: Clip; panel: Panel }>()
  const modal = useRef<HTMLDialogElement>(null)
  const dialogVideo = useRef<HTMLVideoElement>(null)
  const workspace = new Map(projects.filter((item) => item.creatorId === active).map((item) => [item.id, item]))
  const project = projectId ? workspace.get(projectId) : undefined
  const available = clips.filter((clip) => workspace.has(clip.projectId) && (!projectId || clip.projectId === projectId))
  const categories = [...new Set(available.map((clip) => clip.category))].sort()
  const queue = new Set(exportQueue)
  const selected = available.filter((clip) => clip.selected)
  const search = query.trim().toLowerCase()
  const visible = available.filter((clip) => {
    const matchesView = view === "all" || (view === "selected" ? clip.selected : queue.has(clip.id))
    return matchesView && (category === "all" || category === clip.category) &&
      [clip.title, clip.hook, clip.transcript, clip.category].some((text) => text.toLowerCase().includes(search))
  }).sort((a,b) => sort === "time" ? a.start - b.start : sort === "title" ? a.title.localeCompare(b.title) : b.score - a.score)

  function open(clip: Clip, panel: Panel) {
    setDialog({ clip, panel })
    modal.current?.showModal()
  }
  function resetFilters() { setQuery(""); setCategory("all"); setView("all") }
  function close() {
    dialogVideo.current?.pause()
    modal.current?.close()
  }
  function queueSelected() {
    selected.filter((clip) => !queue.has(clip.id)).forEach((clip) => toggleExport(clip.id))
    setQuery(""); setCategory("all"); setView("queued")
  }

  return <div className="pj-screen">
    <Heading title="Clip discovery" description={project ? `Candidates for ${project.title}.${accessToken ? "" : " Scores, hooks and transcripts use demo data."}` : accessToken ? "Review AI-discovered clips across your workspace." : "Review your candidates. Scores, hooks and transcripts use demo data."} back={project ? {href:projectHref(project.id),label:project.title} : undefined} action={selected.length > 0 ? <button type="button" className="pj-btn pj-primary" onClick={queueSelected}><ListPlus size={16}/>Queue selected ({selected.length})</button> : undefined}/>
    {projectId && <Link className="pj-btn pj-ghost pj-all" href="/clips">All workspace clips<ArrowUpRight size={15}/></Link>}
    {available.length ? <>
      <div className="pj-filter-tabs" aria-label="Clip views">{([["all","All clips",available.length],["selected","Selected",selected.length],["queued","Export queue",available.filter((clip) => queue.has(clip.id)).length]] as const).map(([key, title, number]) => <button type="button" aria-pressed={view === key} key={key} onClick={() => setView(key)}>{title}<span>{number}</span></button>)}</div>
      <div className="pj-toolbar">
        <label className="pj-search"><Search size={15}/><input className="pj-field" aria-label="Search clips" type="search" placeholder="Search clips" value={query} onChange={(e) => setQuery(e.target.value)}/></label>
        <select className="pj-field" aria-label="Clip category" value={category} onChange={(e) => setCategory(e.target.value)}><option value="all">All categories</option>{categories.map((value) => <option key={value}>{value}</option>)}</select>
        <select className="pj-field" aria-label="Clip sort order" value={sort} onChange={(e) => setSort(e.target.value)}><option value="score">Highest score</option><option value="time">Timeline order</option><option value="title">Title A–Z</option></select>
        <small aria-live="polite">{visible.length} {visible.length === 1 ? "clip" : "clips"}</small>
      </div>
      {view === "queued" && <p className="pj-queue-note">Queued clips are saved for review. Rendering requires a connected export service.</p>}
      {visible.length ? <div className="pj-clips">{visible.map((clip) =>
        <article key={clip.id} className="pj-panel pj-clip" data-selected={clip.selected}>
          <Thumb src={clip.thumbnail} label={time(clip.end - clip.start)}><span className="pj-score"><Sparkles size={13}/>{clip.score} {accessToken ? "score" : "demo score"}</span><button type="button" className="pj-select" aria-pressed={clip.selected} aria-label={`Select ${clip.title}`} onClick={() => updateClip(clip.id, { selected: !clip.selected })}>{clip.selected ? <Check size={16}/> : "+"}</button></Thumb>
          <div className="pj-clip-body"><div className="pj-meta"><span>{time(clip.start)}–{time(clip.end)}</span><span className="pj-badge">{clip.category}</span></div>
          <h2>{clip.title}</h2><p>{clip.hook}</p><p className="pj-transcript">{clip.transcript}</p>
          <div className="pj-actions">
            <button type="button" className="pj-btn" aria-label={`Preview clip ${clip.title}`} onClick={() => open(clip, "preview")}><Play size={14}/>Preview</button>
            <Link href={editorHref(clip.id)} className="pj-btn pj-ghost" aria-label={`Open editor for ${clip.title}`}><Scissors size={14}/>Editor</Link>
            <button type="button" className="pj-btn pj-ghost pj-icon" aria-label={`Edit details for ${clip.title}`} title="Edit details" onClick={() => open(clip, "edit")}><Pencil size={14}/></button>
            <button type="button" className="pj-btn pj-ghost pj-icon" aria-pressed={queue.has(clip.id)} aria-label={`${queue.has(clip.id) ? "Remove from" : "Add to"} export queue: ${clip.title}`} title="Toggle export queue" onClick={() => toggleExport(clip.id)}>{queue.has(clip.id) ? <Check size={14}/> : <ListPlus size={14}/>}</button>
            <button type="button" className="pj-btn pj-ghost pj-icon" aria-label={`Remove clip ${clip.title}`} title="Remove clip" onClick={() => open(clip, "remove")}><Trash2 size={14}/></button>
          </div></div>
        </article>
      )}</div> : <Empty title="No clips in this view" text="Change your search or return to all candidates." action={<button className="pj-btn" type="button" onClick={resetFilters}>Reset clip filters</button>}/>}
    </> : <Empty title="No clips to review" text="Import footage and run a demo analysis to populate your workspace." action={project ? <Link className="pj-btn" href={projectHref(project.id)}>Open project</Link> : <NewProject/>}/>}
    <dialog ref={modal} className="pj-dialog" aria-labelledby="pj-dialog-title" onClose={() => dialogVideo.current?.pause()} onCancel={() => dialogVideo.current?.pause()}>
      {dialog && <>
        <button className="pj-btn pj-icon pj-ghost pj-close" type="button" aria-label="Close" onClick={close}><X size={16}/></button>
        <h2 id="pj-dialog-title">{dialog.panel === "preview" ? dialog.clip.title : dialog.panel === "edit" ? "Edit clip details" : "Remove this clip?"}</h2>
        {dialog.panel === "preview" && <ClipPreview key={dialog.clip.id} clip={dialog.clip} project={workspace.get(dialog.clip.projectId)} videoRef={dialogVideo} close={close}/>}
        {dialog.panel === "edit" && <EditDetails key={dialog.clip.id} clip={dialog.clip} project={workspace.get(dialog.clip.projectId)} onSave={(change) => { updateClip(dialog.clip.id, change); close() }}/>}
        {dialog.panel === "remove" && <div className="pj-stack"><p>“{dialog.clip.title}” will be removed from the workspace and local queues.</p><div className="pj-actions"><button type="button" className="pj-btn pj-danger" onClick={() => { removeClip(dialog.clip.id); close() }}>Remove clip</button><button type="button" className="pj-btn" onClick={close}>Cancel</button></div></div>}
      </>}
    </dialog>
  </div>
}

function ClipPreview({ clip, project, videoRef, close }: { clip: Clip; project?: Project; videoRef: React.RefObject<HTMLVideoElement | null>; close: () => void }) {
  const video = useMediaUrl(project)
  const [error, setError] = useState<string>()
  return <div className="pj-stack"><p>Preview range {time(clip.start)}–{time(clip.end)}</p>{video && error !== video ?
    <video ref={videoRef} src={video} key={video} poster={clip.thumbnail || undefined} className="pj-video" controls playsInline preload="metadata" onLoadedMetadata={(e) => { e.currentTarget.currentTime = Math.min(clip.start, e.currentTarget.duration) }} onPlay={(e) => {
      if (e.currentTarget.currentTime < clip.start || e.currentTarget.currentTime >= clip.end) e.currentTarget.currentTime = clip.start
    }} onTimeUpdate={(e) => {
      if (e.currentTarget.currentTime >= clip.end && !e.currentTarget.paused) e.currentTarget.pause()
    }} onError={() => setError(video)}/>
    : <><Thumb src={clip.thumbnail}/><p>Video playback is unavailable for this source.</p></>}
    <p><strong>Demo transcript</strong><br/>{clip.transcript}</p>
    <Link href={editorHref(clip.id)} className="pj-btn pj-primary" onClick={close}>Open in editor<ArrowUpRight size={15}/></Link></div>
}

function EditDetails({ clip, project, onSave }: { clip: Clip; project?: Project; onSave: (change: { title: string; start: number; end: number }) => void }) {
  const [error, setError] = useState("")
  const max = project?.duration || Math.max(48,clip.end)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const seconds = (name: string) => String(fields.get(name) ?? "").trim() ? Number(fields.get(name)) : Number.NaN
    const result = detailsSchema.safeParse({ title: fields.get("title"), start: seconds("start"), end: seconds("end") })
    if (!result.success) { setError(result.error.issues[0]?.message || "Check the clip details."); return }
    if (result.data.end > max) { setError(`The clip must end by ${max.toFixed(2)} seconds.`); return }
    onSave(result.data)
  }
  return <form className="pj-stack" onSubmit={submit} noValidate><p>Update the title and source range in seconds.</p>
    <label>Clip title<input className="pj-field" name="title" maxLength={100} defaultValue={clip.title}/></label>
    <div className="pj-edit-range"><label>Start (seconds)<input className="pj-field" name="start" type="number" step="0.001" min="0" defaultValue={clip.start}/></label><label>End (seconds)<input className="pj-field" name="end" type="number" step="0.001" min="0" defaultValue={clip.end}/></label></div>
    {error && <p className="pj-error" role="alert">{error}</p>}
    <button className="pj-btn pj-primary" type="submit">Save details<Check size={16}/></button>
  </form>
}
