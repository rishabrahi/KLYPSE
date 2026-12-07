"use client";

import { useEffect, useState, type CSSProperties } from "react";
import { ArrowUpRight, Film, FolderOpen, HardDrive, Scissors, Send } from "lucide-react";
import Link from "next/link";
import { api } from "@/services/api";
import { useAuth } from "@/stores/auth";
import { useStudio } from "@/stores/studio";
import { Demo, ToolHeader, ToolPanel } from "../settings/shared";
import css from "../settings/tools.module.css";
import { formatMediaSize } from "../storage/format";
import { activity } from "./activity-data";
import styles from "./analytics.module.css";

const rangeMap = {
  "7 days": "7d",
  "30 days": "30d",
  "90 days": "90d",
} as const;

function ActivityChart({
  range,
  setRange,
  liveSeries,
  isLive,
}: {
  range: keyof typeof activity;
  setRange: (r: keyof typeof activity) => void;
  liveSeries: { label: string; videos: number; clips: number }[] | null;
  isLive: boolean;
}) {
  const points: readonly (readonly [string, number, number])[] = liveSeries
    ? liveSeries.map((p) => [p.label, p.videos, p.clips] as const)
    : activity[range];
  const rawMax = Math.max(4, ...points.map(([, videos, clips]) => Math.max(videos, clips)));
  const max = Math.ceil(rawMax / 4) * 4;

  return (
    <ToolPanel
      title="Processing activity"
      description="Sources and candidate clips over time"
      action={
        <select
          className={styles.range}
          aria-label="Activity date range"
          value={range}
          onChange={(event) => setRange(event.target.value as keyof typeof activity)}
        >
          {Object.keys(activity).map((option) => (
            <option key={option}>{option}</option>
          ))}
        </select>
      }
    >
      <div className={styles.chartMeta}>
        {!isLive ? <Demo /> : <span className={css.micro}>Live workspace records</span>}
        <div className={styles.legend}>
          <span>
            <i /> Videos processed
          </span>
          <span>
            <i /> Clips created
          </span>
        </div>
      </div>
      <div className={styles.chart} aria-label={`Processing activity over ${range}`} role="group">
        <div className={styles.axis} aria-hidden="true">
          {[max, max * 0.75, max * 0.5, max * 0.25, 0].map((tick) => (
            <span key={tick}>{tick}</span>
          ))}
        </div>
        <div className={styles.columns} style={{ "--chart-count": points.length } as CSSProperties}>
          {points.map(([label, videos, clips]) => (
            <div
              className={styles.point}
              key={label}
              tabIndex={0}
              role="img"
              aria-label={`${label}: ${videos} videos and ${clips} clips`}
            >
              <div className={styles.bars} aria-hidden="true">
                <i style={{ "--bar": `${(100 * videos) / max}%` } as CSSProperties} />
                <i style={{ "--bar": `${(100 * clips) / max}%` } as CSSProperties} />
              </div>
              <span aria-hidden="true">{label}</span>
              <small aria-hidden="true">
                {videos} videos · {clips} clips
              </small>
            </div>
          ))}
        </div>
      </div>
    </ToolPanel>
  );
}

export function Analytics() {
  const projects = useStudio((state) => state.projects);
  const clipCount = useStudio((state) => state.clips.length);
  const queue = useStudio((state) => state.exportQueue.length);
  const posts = useStudio((state) => state.posts);
  const workspaceId = useStudio((state) => state.activeCreatorId);
  const accessToken = useAuth((state) => state.accessToken);
  const [range, setRange] = useState<keyof typeof activity>("7 days");
  const [remote, setRemote] = useState<Awaited<ReturnType<typeof api.analytics.overview>> | null>(null);

  useEffect(() => {
    if (!accessToken || !workspaceId) return;
    let active = true;
    api.analytics
      .overview(workspaceId, rangeMap[range])
      .then((res) => {
        if (active) setRemote(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [accessToken, workspaceId, range]);

  const ready = projects.filter(({ status }) => status === "ready").length;
  const analyzing = projects.filter(({ status }) => status === "analyzing").length;
  const uploads = projects.filter(({ source }) => source === "upload");
  const uploadedBytes = uploads.reduce((total, item) => total + item.size, 0);
  const scheduled = posts.filter(({ status }) => status === "scheduled").length;

  const metrics = [
    { label: "Total projects", value: remote?.totals.total_projects ?? projects.length, icon: FolderOpen },
    { label: "Videos processed", value: remote?.totals.videos_processed ?? ready, icon: Film },
    { label: "Clips created", value: remote?.totals.total_clips ?? clipCount, icon: Scissors },
  ];

  return (
    <div className={css.page}>
      <ToolHeader
        label="Studio activity"
        title="Analytics"
        description="See how work flows from source footage to your publishing queue."
        actions={
          !accessToken && projects.some(({ source }) => source === "sample") ? (
            <Demo>Totals include samples</Demo>
          ) : undefined
        }
      />
      <div className={styles.metrics}>
        {metrics.map(({ icon: Icon, label, value }) => (
          <article className={styles.metric} key={label}>
            <span>
              <Icon size={17} />
              {label}
            </span>
            <strong>{value}</strong>
          </article>
        ))}
      </div>
      <div className={styles.overview}>
        <ActivityChart
          range={range}
          setRange={setRange}
          liveSeries={remote?.series ?? null}
          isLive={Boolean(accessToken && remote)}
        />
        <ToolPanel title="Studio pipeline" description="Totals across your active workspace">
          <ul className={css.rows}>
            <li className={css.row}>
              <div>
                <strong>Draft sources</strong>
                <small>Waiting for analysis</small>
              </div>
              <span>{remote?.pipeline.draft_sources ?? projects.length - ready - analyzing}</span>
            </li>
            <li className={css.row}>
              <div>
                <strong>Analyzing</strong>
                <small>Active AI processing</small>
              </div>
              <span>{remote?.pipeline.analyzing ?? analyzing}</span>
            </li>
            <li className={css.row}>
              <div>
                <strong>Export queue</strong>
                <small>Clips marked or rendering</small>
              </div>
              <span>{remote?.pipeline.export_queued ?? queue}</span>
            </li>
            <li className={css.row}>
              <div>
                <strong>AI usage</strong>
                <small>{remote ? `Avg ${remote.pipeline.avg_processing_ms} ms` : "Sign in to track"}</small>
              </div>
              <span>{remote?.pipeline.ai_requests ?? 0} requests</span>
            </li>
          </ul>
        </ToolPanel>
      </div>
      <div className={css.grid}>
        <ToolPanel
          title="Storage usage"
          description={accessToken ? "Workspace storage consumption" : "Upload data in this browser"}
          action={<HardDrive size={18} />}
          footer={
            <Link className={css.button} href="/storage">
              View storage <ArrowUpRight size={15} />
            </Link>
          }
        >
          <div className={styles.amount}>
            <strong>{formatMediaSize(remote?.storage.used_bytes ?? uploadedBytes)}</strong>
            <span>
              {remote?.storage.uploaded_count ?? uploads.length}{" "}
              {(remote?.storage.uploaded_count ?? uploads.length) === 1 ? "uploaded source" : "uploaded sources"}
            </span>
          </div>
        </ToolPanel>
        <ToolPanel
          title="Publishing history"
          description={accessToken ? "Workspace scheduling records" : "Local scheduling activity"}
          action={<Send size={18} />}
          footer={
            <>
              {!accessToken && <Demo>Local demo</Demo>}
              <Link className={css.button} href="/publishing">
                View schedule <ArrowUpRight size={15} />
              </Link>
            </>
          }
        >
          <ul className={css.rows}>
            <li className={css.row}>
              <div>
                <strong>Scheduled</strong>
                <small>Queued posts</small>
              </div>
              <span>{remote?.publishing.scheduled ?? scheduled}</span>
            </li>
            <li className={css.row}>
              <div>
                <strong>Published &amp; failed</strong>
                <small>Completed attempts</small>
              </div>
              <span>
                {remote ? remote.publishing.published + remote.publishing.failed : posts.length - scheduled}
              </span>
            </li>
          </ul>
        </ToolPanel>
      </div>
    </div>
  );
}
