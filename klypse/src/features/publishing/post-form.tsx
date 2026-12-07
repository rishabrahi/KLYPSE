"use client";

import { CalendarPlus } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import type { Clip, Post } from "@/types/studio";
import common from "../workflow/workspace.module.css";
import { dateKey } from "./calendar";
import styles from "./publishing.module.css";

export const platforms = ["YouTube", "Instagram", "TikTok"] as const;

export function PostForm({ clips, day, post, onSave }: { clips: Clip[]; day: string; post?: Post; onSave: (post: Post) => void }) {
  const [today] = useState(() => new Date());
  const [title, setTitle] = useState(post?.title ?? "");
  const [invalid, setInvalid] = useState("");
  const tomorrowish = new Date(today.getTime() + 65 * 60_000);
  const current = dateKey(today);
  const futureDay = day > current ? day : dateKey(tomorrowish);
  const previous = post ? new Date(post.scheduledAt) : null;

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const clip = clips.find((item) => item.id === form.get("clip"));
    const platform = platforms.find((item) => item === form.get("platform"));
    const postTitle = title.trim();
    if (!clip || !platform || !postTitle) {
      setInvalid("Choose a clip, provide a post title and select a platform.");
      return;
    }
    const date = String(form.get("date") ?? "");
    const time = String(form.get("time") ?? "");
    const scheduled = new Date(`${date}T${time}`);
    if (Number.isNaN(scheduled.getTime()) || scheduled.getTime() <= Date.now() || scheduled.toTimeString().slice(0, 5) !== time) {
      setInvalid("Choose an available date and time in the future.");
      return;
    }
    setInvalid("");
    onSave({
      id: post?.id ?? crypto.randomUUID(), clipId: clip.id, title: postTitle,
      description: String(form.get("description") ?? "").trim(), platform,
      scheduledAt: scheduled.toISOString(), status: "scheduled",
    });
  }

  return (
    <form className={common.form} onSubmit={save} noValidate>
      <div className={common.field}>
        <label htmlFor="post-clip">Clip</label>
        <select id="post-clip" name="clip" required defaultValue={post?.clipId ?? ""} onChange={(event) => {
          if (!title) setTitle(clips.find((clip) => clip.id === event.target.value)?.title.slice(0, 100) ?? "");
        }}>
          <option value="">Choose a clip</option>
          {clips.map((clip) => <option key={clip.id} value={clip.id}>{clip.title}</option>)}
        </select>
      </div>
      <div className={common.field}><label htmlFor="post-title">Post title</label><input id="post-title" name="title" value={title} onChange={(event) => setTitle(event.target.value)} required maxLength={100} placeholder="Give the post a title" /></div>
      <div className={common.field}><label htmlFor="post-description">Description</label><textarea id="post-description" name="description" rows={3} defaultValue={post?.description} maxLength={1000} placeholder="Add context for your audience" /></div>
      <div className={common.field}><label htmlFor="post-platform">Platform</label><select id="post-platform" name="platform" defaultValue={post?.platform ?? "YouTube"}>{platforms.map((platform) => <option key={platform}>{platform}</option>)}</select></div>
      <div className={styles.formDates}>
        <div className={common.field}><label htmlFor="post-date">Date</label><input id="post-date" name="date" type="date" required min={current} defaultValue={previous ? dateKey(previous) : futureDay} /></div>
        <div className={common.field}><label htmlFor="post-time">Time</label><input id="post-time" name="time" type="time" required defaultValue={previous ? previous.toTimeString().slice(0, 5) : day > current ? "12:00" : tomorrowish.toTimeString().slice(0, 5)} /></div>
      </div>
      {invalid && <p role="alert" className={common.error}>{invalid}</p>}
      {clips.length === 0 && <p className={common.muted}>Create a clip before scheduling a post.</p>}
      <button type="submit" className={common.primary} disabled={clips.length === 0}><CalendarPlus size={16} /> {post ? "Save changes" : "Add to demo queue"}</button>
    </form>
  );
}
