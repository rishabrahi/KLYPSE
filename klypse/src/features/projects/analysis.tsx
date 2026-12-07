"use client"
import { editorHref, projectClipsHref } from "@/lib/studio-routes"
import { ArrowRight, Check, Circle, ScanLine, Sparkles } from "lucide-react"
import Image from "next/image"
import Link from "next/link"
import { useEffect, useState } from "react"
import { useMediaUrl } from "@/hooks/use-media-url"
import { api } from "@/services/api"
import { useAuth } from "@/stores/auth"
import { useStudio } from "@/stores/studio"
import type { Clip, Project } from "@/types/studio"
import { Empty, Heading, Meter, NewProject, Section, Thumb, time } from "./ui"

const stages = [
  "Preparing video",
  "Extracting audio",
  "Transcribing speech",
  "Analyzing scenes",
  "Detecting interesting moments",
  "Scoring clip candidates",
  "Preparing clip previews",
]
const details = [
  "Setting up the source timeline.",
  "Isolating mono audio track.",
  "Transcribing speech with Faster-Whisper.",
  "Detecting shot boundaries with PySceneDetect.",
  "Ranking dialogue and visual moments via Ollama.",
  "Scoring candidate highlight ranges.",
  "Generating clip thumbnails and previews.",
]
const waveform = Array.from({ length: 57 }, (_, i) => 14 + Math.abs(Math.sin(i * 1.43) * Math.cos(i * 0.2)) * 77)
const examples = [
  {
    title: "The first turn",
    hook: "Start with a moment that invites a question.",
    transcript:
      "Every story has a moment that tells you how to watch it. Sometimes it happens before anyone says a word.",
    category: "Story",
    score: 95,
    start: 0.08,
    end: 0.34,
  },
  {
    title: "A second look",
    hook: "Let the detail change how the viewer sees the scene.",
    transcript: "Look once for the big picture. Look twice and the details begin to tell a different story.",
    category: "Insight",
    score: 91,
    start: 0.37,
    end: 0.67,
  },
  {
    title: "The closing frame",
    hook: "A strong image can make the whole sequence linger.",
    transcript: "We let this frame hold a little longer. The last image is usually the first thing you remember.",
    category: "Visual",
    score: 87,
    start: 0.7,
    end: 0.97,
  },
]

function candidatesFor(project: Project): Clip[] {
  const duration = project.duration || 48
  return examples.map((item, index) => ({
    ...item,
    id: `${project.id}-candidate-${index + 1}`,
    projectId: project.id,
    thumbnail: project.thumbnail,
    selected: false,
    start: Number((item.start * duration).toFixed(3)),
    end: Number((item.end * duration).toFixed(3)),
  }))
}

export function Analysis({ projectId }: { projectId?: string }) {
  const project = useStudio((state) => state.projects.find((item) => item.id === projectId))
  return project ? (
    <ProjectAnalysis key={project.id} project={project} />
  ) : (
    <div className="pj-screen">
      <Heading
        title="Project unavailable"
        description="This project isn’t available in this workspace."
        back={{ href: "/projects", label: "Projects" }}
      />
      <Empty title="Open another source" text="Choose a project or begin a new one." action={<NewProject />} />
    </div>
  )
}

function ProjectAnalysis({ project }: { project: Project }) {
  const clips = useStudio((state) => state.clips)
  const updateProject = useStudio((state) => state.updateProject)
  const syncFromBackend = useStudio((state) => state.syncFromBackend)
  const accessToken = useAuth((state) => state.accessToken)

  const [progress, setProgress] = useState(project.latestJob?.progress ?? 0)
  const [stageLabel, setStageLabel] = useState(project.latestJob?.stage ?? "")
  const [transcriptText, setTranscriptText] = useState("")
  const [peaks, setPeaks] = useState<number[] | null>(null)
  const [triggerError, setTriggerError] = useState("")
  const source = useMediaUrl(project)
  const [failed, setFailed] = useState<string>()
  const { id, status, analysisStartedAt, createdAt, errorMessage } = project
  const running = status === "analyzing"
  const ready = status === "ready"
  const hasFailed = status === "failed"
  const stage = Math.min(stages.length - 1, Math.floor(((progress || 0) / 100) * stages.length))
  const candidates = clips.filter((item) => item.projectId === id)
  const view = projectClipsHref(id)

  // Load real transcript & waveform when authenticated
  useEffect(() => {
    if (!accessToken) return
    let active = true
    api.transcription
      .get(id)
      .then((res) => {
        if (active && res.transcript?.full_text) {
          setTranscriptText(res.transcript.full_text)
        }
      })
      .catch(() => {})
    if (project.mediaId) {
      api.media
        .waveform(project.mediaId)
        .then((res) => {
          if (active && res.peaks?.length) setPeaks(res.peaks)
        })
        .catch(() => {})
    }
    return () => {
      active = false
    }
  }, [accessToken, id, project.mediaId, ready])

  // Real backend polling when analyzing (in addition to WebSocket updates)
  useEffect(() => {
    if (!accessToken || status !== "analyzing") return
    const poll = window.setInterval(() => {
      api.projects
        .status(id)
        .then((res) => {
          if (res.job) {
            setProgress(res.job.progress)
            setStageLabel(res.job.stage)
          }
          if (res.project_status === "ready" || res.project_status === "failed") {
            void syncFromBackend()
          }
        })
        .catch(() => {})
    }, 2000)
    return () => window.clearInterval(poll)
  }, [accessToken, id, status, syncFromBackend])

  // Offline / unauthenticated simulation fallback (preserves demo E2E tests)
  useEffect(() => {
    if (accessToken || status !== "analyzing") return
    const started = analysisStartedAt ?? (Date.parse(createdAt) || Date.now())
    const timer = window.setInterval(() => {
      const percent = Math.max(0, Math.min(100, ((Date.now() - started) / 6200) * 100))
      setProgress(percent)
      if (percent < 100) return
      window.clearInterval(timer)
      const store = useStudio.getState()
      const latest = store.projects.find((item) => item.id === id)
      if (!latest || latest.status !== "analyzing") return
      if (!store.clips.some((item) => item.projectId === id)) store.addClips(candidatesFor(latest))
      store.updateProject(id, { status: "ready" })
    }, 140)
    return () => window.clearInterval(timer)
  }, [accessToken, id, status, analysisStartedAt, createdAt])

  async function startAnalysis() {
    setTriggerError("")
    setProgress(0)
    if (accessToken) {
      try {
        await api.projects.analyze(id)
        updateProject(id, { status: "analyzing", errorMessage: null })
      } catch (err) {
        setTriggerError(err instanceof Error ? err.message : "Failed to start AI analysis.")
      }
      return
    }
    updateProject(id, { status: "analyzing", analysisStartedAt: Date.now() })
  }

  const action = ready ? (
    <Link href={view} className="pj-btn pj-primary">
      View clip candidates
      <ArrowRight size={16} />
    </Link>
  ) : !running ? (
    <button className="pj-btn pj-primary" type="button" onClick={() => void startAnalysis()}>
      <Sparkles size={16} />
      {accessToken ? (hasFailed ? "Retry AI analysis" : "Start AI analysis") : "Start demo analysis"}
    </button>
  ) : undefined

  const bars = peaks ?? waveform

  return (
    <div className="pj-screen">
      <Heading
        title={project.title}
        description={
          accessToken
            ? "AI analysis pipeline powered by Faster-Whisper, PySceneDetect, and Ollama."
            : "Analysis preview simulation. Candidate scores and transcripts use example data."
        }
        action={action}
        back={{ href: "/projects", label: "Projects" }}
      />
      {(triggerError || (hasFailed && errorMessage)) && (
        <p className="pj-error" role="alert">
          {triggerError || errorMessage}
        </p>
      )}
      <div className="pj-two">
        <div className="pj-hero pj-analysis-hero">
          {project.thumbnail && (
            <Image src={project.thumbnail} fill unoptimized alt="" sizes="(max-width: 800px) 100vw, 60vw" />
          )}
          <span className="pj-corners" aria-hidden="true" />
          <span className="pj-hero-label">
            <ScanLine size={14} />
            {accessToken ? "AI PIPELINE" : "ANALYSIS SIMULATION"}
          </span>
          <div className="pj-hero-copy">
            <h2 aria-live="polite">
              {ready
                ? "Analysis ready."
                : hasFailed
                  ? "Processing stopped."
                  : running
                    ? stageLabel || stages[stage]
                    : "Ready when you are."}
            </h2>
            <Meter value={ready ? 100 : progress} label="Analysis progress" />
            <p>
              {ready
                ? `100% · ${candidates.length} candidates discovered`
                : hasFailed
                  ? errorMessage || "Processing failed."
                  : running
                    ? `${Math.round(progress)}% · ${details[stage]}`
                    : accessToken
                      ? "Run AI analysis to transcribe and discover highlight clips."
                      : "Run the demo to explore the workflow."}
            </p>
          </div>
        </div>
        <section className="pj-panel pj-pad">
          <h2>Analysis stages</h2>
          <ol className="pj-stages">
            {stages.map((title, index) => {
              const done = ready || (running && index < stage)
              const current = running && index === stage
              const Icon = done ? Check : current ? ScanLine : Circle
              return (
                <li key={title} data-current={current}>
                  <Icon size={15} />
                  {title}
                  <small>{done ? "Done" : current ? "Running" : "Waiting"}</small>
                </li>
              )
            })}
          </ol>
        </section>
      </div>
      <div className="pj-two">
        <Section title="Source preview">
          {source && failed !== source ? (
            <video
              className="pj-video"
              src={source}
              poster={project.thumbnail || undefined}
              controls
              playsInline
              preload="metadata"
              onError={() => setFailed(source)}
              onLoadedMetadata={(event) => {
                const duration = event.currentTarget.duration
                if (status === "draft" && !project.duration && Number.isFinite(duration) && duration > 0)
                  updateProject(id, { duration })
              }}
            />
          ) : (
            <Empty
              title="Source video unavailable"
              text={
                project.source === "url"
                  ? "This link is saved as a reference. Upload the original video file or connect an authorized media source."
                  : "The original media is unavailable."
              }
            />
          )}
        </Section>
        <Section title="Transcript preview">
          <div className="pj-panel pj-pad pj-stack">
            <div className="pj-wave" role="img" aria-label="Audio waveform">
              {bars.slice(0, 57).map((value, index) => (
                <i
                  key={index}
                  style={{ height: `${value}%`, opacity: ready || index / 57 < progress / 100 ? 1 : 0.36 }}
                />
              ))}
            </div>
            <p>
              {transcriptText ||
                candidates[0]?.transcript ||
                (!accessToken && running && stage >= 2
                  ? examples[0].transcript
                  : "Transcript appears once Faster-Whisper finishes processing.")}
            </p>
            <small>{accessToken ? "Faster-Whisper local transcription" : "Illustrative timeline and sample text"}</small>
          </div>
        </Section>
      </div>
      <Section title="Detected moments" href={ready ? view : undefined} label="See all candidates">
        {candidates.length ? (
          <div className="pj-cards">
            {candidates.map((item) => (
              <Link href={editorHref(item.id)} key={item.id} className="pj-panel pj-mini">
                <Thumb src={item.thumbnail} />
                <span>
                  <strong>{item.title}</strong>
                  <small>
                    {time(item.start)}–{time(item.end)} · score {item.score}
                  </small>
                </span>
              </Link>
            ))}
          </div>
        ) : (
          <Empty title="No candidates yet" text="Discovered moments appear once analysis completes." />
        )}
      </Section>
    </div>
  )
}
