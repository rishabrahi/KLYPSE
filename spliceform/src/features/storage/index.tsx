"use client";

import { projectHref } from "@/lib/studio-routes"
import { Database, Film, HardDrive, Link2, Search, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { api } from "@/services/api";
import { deleteMedia } from "@/services/media";
import { useAuth } from "@/stores/auth";
import { useStudio } from "@/stores/studio";
import type { Project } from "@/types/studio";
import { Meter, ToolHeader, ToolPanel } from "../settings/shared";
import css from "../settings/tools.module.css";
import { formatMediaSize } from "./format";
import styles from "./storage.module.css";

const sources = {
  upload: { title: "Uploads", singular: "Uploaded video", icon: Upload },
  url: { title: "Linked sources", singular: "Linked source", icon: Link2 },
  sample: { title: "Sample footage", singular: "Sample footage", icon: Film },
} as const;

type SourceFilter = "all" | Project["source"];
type Quota = { available: false } | { available: true; usage: number; quota: number };

export function Storage() {
  const projects = useStudio((state) => state.projects);
  const removeProject = useStudio((state) => state.removeProject);
  const workspaceId = useStudio((state) => state.activeCreatorId);
  const accessToken = useAuth((state) => state.accessToken);
  const [filter, setFilter] = useState<SourceFilter>("all");
  const [search, setSearch] = useState("");
  const [quota, setQuota] = useState<Quota>();
  const [serverUsage, setServerUsage] = useState<number | null>(null);
  const [selected, setSelected] = useState<Project>();
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const pendingRemoval = useRef(false);
  const searchInput = useRef<HTMLInputElement>(null);
  const removalTrigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    let current = true;
    async function readQuota() {
      if (accessToken && workspaceId) {
        try {
          const summary = await api.storage.summary(workspaceId);
          if (!current) return;
          setServerUsage(summary.used_bytes);
          setQuota({ available: true, usage: summary.used_bytes, quota: summary.quota_bytes });
          return;
        } catch {
          // fall back to browser quota check
        }
      }
      try {
        const estimate = await navigator.storage?.estimate();
        const { usage, quota } = estimate ?? {};
        if (!current) return;
        if (typeof usage === "number" && typeof quota === "number" && quota > 0) {
          setQuota({ available: true, usage, quota });
        } else {
          setQuota({ available: false });
        }
      } catch {
        if (current) setQuota({ available: false });
      }
    }
    void readQuota();
    return () => { current = false; };
  }, [projects, accessToken, workspaceId]);

  const uploadBytes = serverUsage ?? projects.reduce((bytes, project) => project.source === "upload" ? bytes + project.size : bytes, 0);
  const counts = { upload: 0, url: 0, sample: 0 };
  for (const { source } of projects) counts[source]++;
  const searchTerm = search.trim().toLowerCase();
  const displayed = projects.filter((project) =>
    (filter === "all" || filter === project.source)
      && (!searchTerm || project.title.toLowerCase().includes(searchTerm)),
  );

  async function confirmRemoval() {
    if (!selected || pendingRemoval.current) return;
    pendingRemoval.current = true;
    setRemoving(true);
    setError("");
    try {
      if (selected.mediaId && !accessToken) await deleteMedia(selected.mediaId);
      removeProject(selected.id);
      setSelected(undefined);
      setStatus(`${selected.title} was removed.`);
    } catch {
      setError("The stored media could not be removed. Try again.");
    } finally {
      pendingRemoval.current = false;
      setRemoving(false);
    }
  }

  return <div className={css.page}>
    <ToolHeader label="Studio files" title="Storage" description={accessToken ? "Review workspace media, rendered exports, and storage quota." : "Review the media and source references saved in this browser."} actions={
      <Link href="/projects/new" className={css.primary}><Upload size={15} aria-hidden="true" /> Import video</Link>
    } />
    <div className={styles.summary}>
      <ToolPanel title="Studio uploads" description={accessToken ? "Files stored in workspace storage" : "Video files saved to IndexedDB"} action={<Database size={18} aria-hidden="true" />}>
        <div className={styles.metric}>
          <strong>{formatMediaSize(uploadBytes)}</strong>
          <span>{counts.upload} {counts.upload === 1 ? "media file" : "media files"} across your workspaces</span>
        </div>
      </ToolPanel>
      <ToolPanel title={accessToken ? "Workspace quota" : "Browser quota"} description={accessToken ? "Allocated workspace limit" : "Estimated usage for this site"} action={<HardDrive size={18} aria-hidden="true" />}>
        {quota?.available ? <div className={styles.quota}>
          <div><strong>{formatMediaSize(quota.usage)}</strong><span>of {formatMediaSize(quota.quota)}</span></div>
          <Meter label="Site storage usage" value={100 * quota.usage / quota.quota} />
        </div> : <p className={css.muted}>{quota ? "Browser estimate unavailable." : "Checking the storage quota…"}</p>}
      </ToolPanel>
    </div>
    <ToolPanel title="Project sources" description="Filter your sources or remove a project and its associated clips." action={
      <span className={css.micro}>{displayed.length} of {projects.length} shown</span>
    }>
      <div className={styles.controls}>
        <div className={styles.filters} role="group" aria-label="Filter project sources">
          <button type="button" className={css.button} aria-pressed={filter === "all"} onClick={() => setFilter("all")}>All <span>{projects.length}</span></button>
          {(Object.keys(sources) as Project["source"][]).map((source) =>
            <button type="button" className={css.button} key={source} aria-pressed={filter === source} onClick={() => setFilter(source)}>
              {sources[source].title} <span>{counts[source]}</span>
            </button>,
          )}
        </div>
        <label className={styles.search}>
          <Search size={16} aria-hidden="true" />
          <span className="sr-only">Search project sources</span>
          <input ref={searchInput} type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search sources…" />
        </label>
      </div>
      {displayed.length ? <ul className={css.rows}>
        {displayed.map((project) => {
          const { icon: Icon, singular } = sources[project.source];
          return <li key={project.id} className={css.row}>
            <div className={styles.source}>
              <span className={styles.sourceIcon}><Icon size={16} aria-hidden="true" /></span>
              <div>
                <Link className={styles.sourceLink} href={projectHref(project.id)}><strong>{project.title}</strong></Link>
                <small>{singular} · {project.status}</small>
              </div>
            </div>
            <div className={styles.sourceActions}>
              {project.source === "upload" && <span>{formatMediaSize(project.size)}</span>}
              <button type="button" className={css.icon} aria-label={`Remove ${project.title}`} onClick={(event) => {
                removalTrigger.current = event.currentTarget;
                setError("");
                setStatus("");
                setSelected(project);
              }}><Trash2 size={16} aria-hidden="true" /></button>
            </div>
          </li>;
        })}
      </ul> : <p className={css.empty}>{projects.length ? "No sources match these filters." : "No project sources saved."}</p>}
      {status && <p className={styles.status} role="status">{status}</p>}
    </ToolPanel>
    <Dialog open={Boolean(selected)} onOpenChange={(open) => {
      if (!open && !pendingRemoval.current) setSelected(undefined);
    }}>
      <DialogContent className={styles.confirm} showCloseButton={!removing} onCloseAutoFocus={(event) => {
        event.preventDefault();
        if (removalTrigger.current?.isConnected) removalTrigger.current.focus();
        else searchInput.current?.focus();
      }}>
        <DialogHeader>
          <DialogTitle>Remove project?</DialogTitle>
          <DialogDescription>
            This removes <strong>{selected?.title}</strong>, its clips, and related queue entries.
            {selected?.mediaId ? " The saved video file will also be deleted." : ""}
          </DialogDescription>
        </DialogHeader>
        {error && <p className={styles.error} role="alert">{error}</p>}
        <div className={styles.confirmActions}>
          <DialogClose asChild><button type="button" disabled={removing}>Cancel</button></DialogClose>
          <button type="button" disabled={removing} onClick={() => void confirmRemoval()}>
            <Trash2 size={16} aria-hidden="true" /> {removing ? "Removing…" : "Remove project"}
          </button>
        </div>
      </DialogContent>
    </Dialog>
  </div>;
}
