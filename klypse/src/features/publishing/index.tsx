"use client";

import { editorHref } from "@/lib/studio-routes"
import { CalendarDays, CalendarPlus, Camera, ChevronLeft, ChevronRight, Clapperboard, Clock3, Music2, Pencil, Play, Send, Trash2 } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "@/services/api";
import { useAuth } from "@/stores/auth";
import { useStudio } from "@/stores/studio";
import type { Post } from "@/types/studio";
import { WorkflowDialog } from "../workflow/dialog";
import common from "../workflow/workspace.module.css";
import { dateKey, firstOfMonth, fullDate, monthDates, monthLabel, parseDate, shortDate, timeLabel, weekdays } from "./calendar";
import { platforms, PostForm } from "./post-form";
import styles from "./publishing.module.css";

const icons = { YouTube: Play, Instagram: Camera, TikTok: Music2 };
const slots = { YouTube: "Shorts", Instagram: "Reels", TikTok: "Video" };
const statusLabels = {
  scheduled: "Scheduled",
  publishing: "Publishing",
  published: "Published",
  failed: "Failed",
  cancelled: "Cancelled",
};
type Modal = { kind: "compose"; post?: Post; key: string } | { kind: "details"; post: Post };

function status(status: Post["status"]) {
  return <span data-status={status} className={styles.status}><i />{statusLabels[status] || status}</span>;
}

function subscribeToday(notify: () => void) {
  const timer = window.setInterval(notify, 30_000);
  return () => window.clearInterval(timer);
}

const getToday = () => dateKey(new Date());
const getServerDay = () => "2026-12-01";

export function Publishing() {
  const allClips = useStudio((state) => state.clips);
  const allPosts = useStudio((state) => state.posts);
  const projects = useStudio((state) => state.projects);
  const creatorId = useStudio((state) => state.activeCreatorId);
  const accessToken = useAuth((state) => state.accessToken);
  const today = useSyncExternalStore(subscribeToday, getToday, getServerDay);
  const [month, setMonth] = useState<Date | null>(null);
  const [selectedDay, selectDay] = useState("");
  const [tab, setTab] = useState<"queue" | "history">("queue");
  const [modal, setModal] = useState<Modal | null>(null);
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [accountStates, setAccountStates] = useState<
    Record<string, { connected: boolean; status: string; credentials_configured: boolean; requirement_note?: string | null }>
  >({});
  const reduceMotion = useReducedMotion();
  const activeMonth = month ?? firstOfMonth(parseDate(today));
  const projectIds = new Set(projects.filter((project) => project.creatorId === creatorId).map((project) => project.id));
  const clips = allClips.filter((clip) => projectIds.has(clip.projectId));
  const clipIds = new Set(clips.map((clip) => clip.id));
  const posts = allPosts.filter((post) => clipIds.has(post.clipId));
  const postsByDay = new Map<string, Post[]>();
  for (const post of posts) {
    const day = dateKey(new Date(post.scheduledAt));
    const group = postsByDay.get(day);
    if (group) group.push(post);
    else postsByDay.set(day, [post]);
  }
  const queueCount = posts.filter((post) => post.status === "scheduled").length;
  const visible = (selectedDay ? postsByDay.get(selectedDay) ?? [] : posts)
    .filter((post) => tab === "queue" ? post.status === "scheduled" : post.status !== "scheduled")
    .sort((first, second) => {
      const order = new Date(first.scheduledAt).getTime() - new Date(second.scheduledAt).getTime();
      return tab === "queue" ? order : -order;
    });

  useEffect(() => {
    if (!accessToken || !creatorId) return;
    let active = true;
    api.integrations
      .accounts(creatorId)
      .then((res) => {
        if (!active) return;
        const next: Record<string, { connected: boolean; status: string; credentials_configured: boolean; requirement_note?: string | null }> = {};
        for (const p of res.platforms) next[p.platform] = p;
        setAccountStates(next);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [accessToken, creatorId]);

  async function connectPlatform(platform: string) {
    if (!accessToken) {
      setNotice("Sign in to connect social publishing accounts.");
      return;
    }
    try {
      const res = await api.integrations.connect(platform, creatorId);
      window.open(res.auth_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : `Cannot connect ${platform}.`);
    }
  }

  async function disconnectPlatform(platform: string) {
    if (!accessToken) return;
    await api.integrations.disconnect(platform, creatorId).catch(() => {});
    setAccountStates((cur) => ({
      ...cur,
      [platform]: { ...cur[platform], connected: false, status: "not_connected" },
    }));
    setNotice(`Disconnected ${platform}.`);
  }

  function show(next: Modal) {
    setModal(next);
    setOpen(true);
  }

  function save(post: Post) {
    const store = useStudio.getState();
    if (modal?.kind === "compose" && modal.post) store.updatePost(post.id, post);
    else store.addPost(post);
    const date = new Date(post.scheduledAt);
    setMonth(firstOfMonth(date));
    selectDay("");
    setTab("queue");
    setOpen(false);
    setNotice(`Saved to the publishing queue for ${fullDate.format(date)} at ${timeLabel.format(date)}.`);
  }

  function remove(post: Post) {
    useStudio.getState().removePost(post.id);
    setOpen(false);
    setNotice("Removed from the publishing queue.");
  }

  async function publishNow(post: Post) {
    if (!accessToken) return;
    try {
      await api.publishing.publishNow(post.id);
      setNotice(`Published "${post.title}" to ${post.platform}.`);
      setOpen(false);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Publishing failed.");
      await useStudio.getState().syncFromBackend();
      setOpen(false);
    }
  }

  const detail = modal?.kind === "details" ? modal.post : null;
  const title = detail?.title ?? (modal?.post ? "Edit scheduled post" : "Schedule post");
  const description = detail
    ? `${detail.platform} · ${fullDate.format(new Date(detail.scheduledAt))} at ${timeLabel.format(new Date(detail.scheduledAt))}`
    : "Schedule a release time. Times use your device’s timezone.";

  return (
    <section className={common.root}>
      <header className={common.heading}>
        <div><div className={common.eyebrow}><CalendarDays size={14} /> Publishing planner</div><h1>Publishing</h1><p>Plan where each cut goes, and when it goes out.</p></div>
        <button type="button" className={common.primary} onClick={() => show({ kind: "compose", key: crypto.randomUUID() })}><CalendarPlus size={16} /> Schedule post</button>
      </header>
      <div className={styles.accounts} aria-label="Publishing accounts">
        {platforms.map((platform) => {
          const Icon = icons[platform];
          const state = accountStates[platform];
          const label = state?.connected
            ? "Connected"
            : state?.status === "credentials_required"
              ? "Setup required"
              : "Not connected";
          return <article key={platform} className={`${common.panel} ${styles.account}`}>
            <div className={styles.channel} data-platform={platform}><Icon size={17} /></div>
            <div><h2>{platform}</h2><p>{slots[platform]}</p></div>
            {accessToken ? (
              state?.connected ? (
                <button type="button" className={common.tag} onClick={() => void disconnectPlatform(platform)}>Connected · Disconnect</button>
              ) : (
                <button type="button" className={common.tag} onClick={() => void connectPlatform(platform)} title={state?.requirement_note || undefined}>{label}</button>
              )
            ) : (
              <span className={common.tag}>Not connected</span>
            )}
          </article>;
        })}
      </div>
      <div className={styles.grid}>
        <section className={`${common.panel} ${styles.calendar}`} aria-label="Publishing calendar">
          <div className={styles.sectionHead}>
            <div><div className={styles.label}>Schedule</div><h2>{monthLabel.format(activeMonth)}</h2></div>
            <div className={styles.monthButtons}>
              <button className={common.secondary} type="button" onClick={() => { setMonth(null); selectDay(""); }}>Today</button>
              <button className={common.icon} type="button" onClick={() => setMonth(firstOfMonth(activeMonth, -1))} aria-label="Previous month"><ChevronLeft size={16} /></button>
              <button className={common.icon} type="button" onClick={() => setMonth(firstOfMonth(activeMonth, 1))} aria-label="Next month"><ChevronRight size={16} /></button>
            </div>
          </div>
          <div className={styles.calendarGrid}>
            {weekdays.map((day) => <span className={styles.weekday} key={day}>{day}</span>)}
            {monthDates(activeMonth).map((day) => {
              const key = dateKey(day);
              const items = postsByDay.get(key) ?? [];
              return <button type="button" key={key} className={styles.day} data-outside={day.getMonth() !== activeMonth.getMonth()} data-today={key === today} aria-pressed={key === selectedDay} aria-label={`${fullDate.format(day)}${items.length ? `, ${items.length} ${items.length === 1 ? "post" : "posts"}` : ""}`} onClick={() => selectDay(key === selectedDay ? "" : key)}>
                <span>{day.getDate()}</span>
                {items.length > 0 && <span className={styles.dots} aria-hidden="true">{items.slice(0, 3).map((post) => <i key={post.id} data-status={post.status} />)}</span>}
              </button>;
            })}
          </div>
          <footer className={styles.legend}><span><i /> Queue</span><span><i data-status="published" /> History</span></footer>
        </section>
        <section className={`${common.panel} ${styles.posts}`} aria-label="Post activity">
          <div className={styles.sectionHead}><div><div className={styles.label}>{accessToken ? "Workspace" : "Local demo"}</div><h2>Post activity</h2></div><Clapperboard size={19} /></div>
          <div className={styles.tabs} role="group" aria-label="Filter post activity">
            <button aria-pressed={tab === "queue"} type="button" onClick={() => setTab("queue")}>Queue <span>{queueCount}</span></button>
            <button aria-pressed={tab === "history"} type="button" onClick={() => setTab("history")}>History <span>{posts.length - queueCount}</span></button>
          </div>
          {selectedDay && <div className={styles.filter}><span>{shortDate.format(parseDate(selectedDay))}</span><button type="button" onClick={() => selectDay("")}>Clear day filter</button></div>}
          <motion.div key={tab} initial={reduceMotion ? false : { opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduceMotion ? 0 : .18 }}>
            {visible.length ? <ul>{visible.map((post) => {
              const Icon = icons[post.platform];
              const date = new Date(post.scheduledAt);
              return <li key={post.id}><button className={styles.postRow} type="button" onClick={() => show({ kind: "details", post })}>
                <span className={styles.channel} data-platform={post.platform}><Icon size={15} /></span>
                <span className={styles.postMeta}><strong>{post.title}</strong><span>{shortDate.format(date)} · {timeLabel.format(date)}</span></span>
                {status(post.status)}
              </button></li>;
            })}</ul> : <div className={styles.empty}><Clock3 size={21} /><strong>{selectedDay ? "Nothing on this date" : tab === "queue" ? "Your queue is clear" : "No posts yet"}</strong><p>{tab === "queue" ? "Schedule a clip to start planning." : "Publishing results appear here."}</p></div>}
          </motion.div>
        </section>
      </div>
      <p className={common.notice} role="status">{notice || "Scheduling persists to your workspace. Social publishing requires connected OAuth accounts."}</p>
      <WorkflowDialog open={open} onClose={() => setOpen(false)} title={title} description={description}>
        {modal?.kind === "compose" && <PostForm key={modal.key} clips={clips} day={selectedDay || today} post={modal.post} onSave={save} />}
        {detail && <div className={common.form}>
          {status(detail.status)}
          {detail.description && <p className={styles.description}>{detail.description}</p>}
          {detail.status === "failed" && <p className={common.error}>{detail.errorMessage || "Publishing failed · Check account connection."}</p>}
          <div className={styles.actions}>
            {clipIds.has(detail.clipId) && <Link className={common.secondary} href={editorHref(detail.clipId)}>Open clip</Link>}
            {detail.status === "scheduled" && <>
              {accessToken && <button className={common.primary} type="button" onClick={() => void publishNow(detail)}><Send size={14} /> Publish now</button>}
              <button className={common.secondary} type="button" onClick={() => show({ kind: "compose", post: detail, key: crypto.randomUUID() })}><Pencil size={14} /> Edit scheduled post</button>
              <button className={common.danger} type="button" onClick={() => remove(detail)}><Trash2 size={15} /> Remove scheduled post</button>
            </>}
          </div>
        </div>}
      </WorkflowDialog>
    </section>
  );
}
