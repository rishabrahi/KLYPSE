"use client";

import { editorHref } from "@/lib/studio-routes";
import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight, Captions, Crop, Play, ScanLine, Scissors, Upload } from "lucide-react";
import { MotionConfig, motion, useReducedMotion } from "motion/react";
import { useState, useSyncExternalStore, type CSSProperties } from "react";
import { Tabs } from "radix-ui";
import styles from "./workflow-demo.module.css";
import { useHomeReady } from "./use-home-ready";

const stages = [
  {
    value: "import",
    label: "Bring your footage",
    summary: "Drop in a video or start from a source link. Preview local files in the browser.",
    action: "Import a video",
    href: "/projects/new",
    icon: Upload,
    status: "Source",
  },
  {
    value: "discover",
    label: "Find the moments",
    summary: "Explore example clip candidates and see how the discovery view organizes a source.",
    action: "Explore clip discovery",
    href: "/clips",
    icon: ScanLine,
    status: "Example analysis",
  },
  {
    value: "edit",
    label: "Shape the cut",
    summary: "Set your in and out points, reframe the shot, and make the captions your own.",
    action: "Open the example editor",
    href: editorHref("sample-clip"),
    icon: Scissors,
    status: "Vertical preview",
  },
] as const;

type Stage = (typeof stages)[number]["value"];

const clips = [
  { title: "The quiet miles", image: "/media/hero.webp", score: 94, range: "00:00–00:16" },
  { title: "Where the wind turns", image: "/media/dunes.webp", score: 87, range: "00:12–00:24" },
  { title: "At the edge", image: "/media/coast.webp", score: 79, range: "00:36–00:48" },
];

const waveform = [6, 10, 14, 8, 20, 15, 23, 11, 8, 12, 19, 25, 16, 8, 13, 20, 29, 20, 12, 17, 8, 13, 18, 24, 11, 9, 8, 12, 18, 23, 16, 12, 21, 15, 10, 7, 10, 17, 24, 12, 15, 8, 13, 20, 14, 9, 12, 8];

const mobileQuery = "(width < 768px)";

function listen(listener: () => void) {
  const media = window.matchMedia(mobileQuery);
  media.addEventListener("change", listener);
  return () => media.removeEventListener("change", listener);
}

function isMobile() { return window.matchMedia(mobileQuery).matches; }
function isServerMobile() { return false; }

function focusSample(node: HTMLVideoElement | null) {
  node?.focus({ preventScroll: true });
}

function Timeline({ stage, position }: { stage: Stage; position?: number }) {
  return (
    <div className={styles.timeline} aria-hidden="true" data-mode={stage}>
      <div className={styles.tickLabels}><span>00:00</span><span>00:12</span><span>00:24</span><span>00:36</span><span>00:48</span></div>
      <div className={styles.track} style={position === undefined ? undefined : { "--playhead": `${position}%` } as CSSProperties}>
        {stage !== "import" && <div className={styles.range} />}
        <div className={styles.wave}>{waveform.map((height, index) => <i key={index} style={{ height }} />)}</div>
        <div className={styles.playhead} />
      </div>
    </div>
  );
}

function ImportView() {
  const ready = useHomeReady();
  const [isPlayingSample, setPlayingSample] = useState(false);
  const [position, setPosition] = useState(0);
  const [failed, setFailed] = useState(false);
  return (
    <>
      <div className={styles.source}>
        {isPlayingSample ? (
          <video
            ref={focusSample}
            className={styles.sample}
            src="/media/sample.mp4"
            poster="/media/hero.webp"
            aria-label="Field Notes sample footage"
            controls
            autoPlay
            muted
            playsInline
            onTimeUpdate={({ currentTarget: { currentTime, duration } }) => {
              if (duration > 0) setPosition(Math.min(100, Math.round(currentTime / duration * 100)));
            }}
            onError={() => { setPlayingSample(false); setFailed(true); }}
          />
        ) : (
          <>
            <Image src="/media/hero.webp" alt="Late sunlight over a hiker in the mountains" fill sizes="(max-width: 800px) 90vw, 62vw" />
            <div className={styles.sourceGuides} aria-hidden="true"><i /><i /><i /><i /></div>
            <div className={styles.sourceMeta}>
              <div><strong>Field Notes</strong><span>Sample footage · 16:9</span></div>
              <button type="button" disabled={!ready} className={styles.play} onClick={() => { setFailed(false); setPosition(0); setPlayingSample(true); }} aria-label="Play sample footage"><Play size={17} fill="currentColor" aria-hidden="true" /></button>
            </div>
            {failed && <p className={styles.error} role="status">The sample could not play. Try again.</p>}
          </>
        )}
      </div>
      <Timeline stage="import" position={position} />
    </>
  );
}

function DiscoverView() {
  return (
    <>
      <ul className={styles.storyboard} aria-label="Example clip candidates">
        {clips.map((clip) => (
          <li className={styles.clip} key={clip.title}>
            <div className={styles.clipImage}>
              <Image src={clip.image} alt="" fill sizes="(max-width: 590px) 28vw, (max-width: 800px) 28vw, 19vw" />
              <span className={styles.score}><span className="sr-only">Example score </span>{clip.score}</span>
            </div>
            <div className={styles.clipCaption}><strong>{clip.title}</strong><span>{clip.range}</span></div>
          </li>
        ))}
      </ul>
      <Timeline stage="discover" />
    </>
  );
}

function EditView() {
  return (
    <>
      <div className={styles.editor}>
        <div className={styles.canvas} role="img" aria-label="Example vertical crop captioned The quiet miles">
          <Image src="/media/hero.webp" alt="" fill sizes="(max-width: 590px) 96px, 140px" />
          <div className={styles.cropGuides} aria-hidden="true"><i /><i /><i /><i /></div>
          <span className={styles.canvasCaption}>The quiet <em>miles.</em></span>
        </div>
        <dl className={styles.parameters}>
          <div><dt><Crop size={16} aria-hidden="true" /> Format</dt><dd>9:16</dd></div>
          <div><dt><Captions size={16} aria-hidden="true" /> Captions</dt><dd>Minimal</dd></div>
          <div><dt><ScanLine size={16} aria-hidden="true" /> Safe zones</dt><dd>Visible</dd></div>
        </dl>
      </div>
      <Timeline stage="edit" />
    </>
  );
}

const views = { import: ImportView, discover: DiscoverView, edit: EditView };

export function WorkflowDemo() {
  const ready = useHomeReady();
  const mobile = useSyncExternalStore(listen, isMobile, isServerMobile);
  const reduced = useReducedMotion();
  const [active, setActive] = useState<Stage>("import");
  return (
    <MotionConfig reducedMotion="user">
      <Tabs.Root className={styles.demo} value={active} onValueChange={(value) => setActive(value as Stage)} orientation={mobile ? "horizontal" : "vertical"}>
        <Tabs.List className={styles.tabs} aria-label="Explore the editing workflow">
          {stages.map(({ value, label, summary, icon: Icon }) => (
            <Tabs.Trigger key={value} className={styles.tab} value={value} disabled={!ready}>
              <span className={styles.icon}><Icon size={19} aria-hidden="true" /></span>
              <span className={styles.tabCopy}><strong>{label}</strong><span>{summary}</span></span>
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        {stages.map(({ value, summary, action, href, status }) => {
          const View = views[value];
          return (
            <Tabs.Content key={value} value={value} className={styles.content}>
              <div className={styles.monitor}>
                <header className={styles.monitorHeader}><span><i /> Example workspace</span><span>{status}</span></header>
                <motion.div key={value} initial={reduced ? false : { opacity: 0.7, y: 5 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduced ? 0 : 0.32, ease: [0.22, 1, 0.36, 1] }}>
                  <View />
                </motion.div>
              </div>
              <div className={styles.footer}>
                <p className={styles.summary}>{summary}</p>
                <Link href={href} className={styles.link}>{action}<ArrowUpRight size={15} aria-hidden="true" /></Link>
              </div>
            </Tabs.Content>
          );
        })}
      </Tabs.Root>
    </MotionConfig>
  );
}
