"use client";

import dynamic from "next/dynamic";
import { Component, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import styles from "./aperture.module.css";

const ApertureScene = dynamic(() => import("./aperture-scene"), { ssr: false });
const sceneQuery = "(min-width: 960px) and (prefers-reduced-motion: no-preference) and (pointer: fine)";

class SceneBoundary extends Component<{ children: ReactNode; onFailure: () => void }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch() {
    this.props.onFailure();
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}

export function ApertureMount({ className }: { className: string }) {
  const host = useRef<HTMLDivElement>(null);
  const [enabled, setEnabled] = useState(false);
  const [visible, setVisible] = useState(false);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const showScene = enabled && !failed;

  const onReady = useCallback(() => setReady(true), []);
  const onFailure = useCallback(() => setFailed(true), []);

  useEffect(() => {
    const element = host.current;
    if (!element || !("IntersectionObserver" in window) || navigator.hardwareConcurrency < 4) return;

    const media = window.matchMedia(sceneQuery);
    let inView = false;
    let capable: boolean | undefined;

    function update() {
      if (!media.matches) {
        setVisible(false);
        setEnabled(false);
        setReady(false);
        return;
      }

      if (!inView || document.hidden) {
        setVisible(false);
        return;
      }

      if (capable === undefined) {
        try {
          const probe = document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
          capable = Boolean(probe);
          probe?.getExtension("WEBGL_lose_context")?.loseContext();
        } catch {
          capable = false;
        }
      }

      if (capable) {
        setEnabled(true);
        setVisible(true);
      }
    }

    const observer = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      update();
    });

    observer.observe(element);
    media.addEventListener("change", update);
    document.addEventListener("visibilitychange", update);

    return () => {
      observer.disconnect();
      media.removeEventListener("change", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, []);

  return (
    <div
      aria-hidden="true"
      className={`${className} ${styles.surface}`}
      data-scene-active={showScene && visible}
      data-scene-ready={showScene && ready}
      ref={host}
    >
      {showScene && (
        <SceneBoundary onFailure={onFailure}>
          <ApertureScene active={visible} host={host} onReady={onReady} onFailure={onFailure} />
        </SceneBoundary>
      )}
    </div>
  );
}
