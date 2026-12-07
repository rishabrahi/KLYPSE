"use client";

import { Canvas, useFrame, useLoader, useThree } from "@react-three/fiber";
import { type RefObject, Suspense, useEffect, useMemo, useRef, useState } from "react";
import {
  type CanvasTexture, type Group, MathUtils, SRGBColorSpace, type Texture, TextureLoader, VideoTexture,
} from "three";
import { cropCenterX, cropCenterY, frameSegments, makePortraitType, portraitFrame, portraitUvs, sourceFrame } from "./aperture-art";

type SceneProps = {
  active: boolean;
  host: RefObject<HTMLDivElement | null>;
  onReady: () => void;
  onFailure: () => void;
};

class PosterLoader extends TextureLoader {
  override load(...args: Parameters<TextureLoader["load"]>) {
    const poster = super.load(...args);
    poster.colorSpace = SRGBColorSpace;
    return poster;
  }
}

const portraitEndX = 2.26;
const backdropPlanes = [
  { x: -0.82, y: 0.23, z: -0.52, roll: -0.014, color: "#b7b59e", opacity: 0.32 },
  { x: -0.94, y: 0.38, z: -0.94, roll: -0.039, color: "#beb69b", opacity: 0.22 },
  { x: -1.04, y: 0.49, z: -1.24, roll: -0.054, color: "#bed37e", opacity: 0.16 },
];

function Border({ width, height, color, opacity, bracket = 0 }: {
  width: number;
  height: number;
  color: string;
  opacity: number;
  bracket?: number;
}) {
  const points = useMemo(() => frameSegments(width, height, bracket), [width, height, bracket]);

  return (
    <lineSegments>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[points, 3]} />
      </bufferGeometry>
      <lineBasicMaterial color={color} transparent opacity={opacity} depthWrite={false} />
    </lineSegments>
  );
}

function useMovingFootage(active: boolean) {
  const player = useRef<HTMLVideoElement | null>(null);
  const [footage, setFootage] = useState<VideoTexture | null>(null);

  useEffect(() => {
    const video = document.createElement("video");
    video.loop = true;
    video.muted = true;
    video.playsInline = true;

    let texture: VideoTexture | undefined;
    const onFrame = () => {
      texture = new VideoTexture(video);
      texture.colorSpace = SRGBColorSpace;
      setFootage(texture);
    };

    video.addEventListener("loadeddata", onFrame, { once: true });
    video.preload = "auto";
    video.src = "/media/home-hero-loop.mp4";
    player.current = video;

    return () => {
      video.removeEventListener("loadeddata", onFrame);
      video.pause();
      texture?.dispose();
      video.removeAttribute("src");
      video.load();
      player.current = null;
    };
  }, []);

  useEffect(() => {
    const playerElement = player.current;
    if (!playerElement) return;
    if (active) {
      void playerElement.play().catch(() => {
        // The still remains available when autoplay or the video codec is unavailable.
      });
    } else {
      playerElement.pause();
    }
  }, [active]);

  return footage;
}

function usePortraitType() {
  const [texture, setTexture] = useState<CanvasTexture | null>(null);

  useEffect(() => {
    let mounted = true;
    let artwork: CanvasTexture | null = null;
    void document.fonts.ready.then(() => {
      if (!mounted) return;
      artwork = makePortraitType();
      setTexture(artwork);
    });

    return () => {
      mounted = false;
      artwork?.dispose();
    };
  }, []);

  return texture;
}

function Source({ texture }: { texture: Texture }) {
  return (
    <group position={[sourceFrame.x, sourceFrame.y, 0]}>
      <mesh position={[0, -0.015, -0.034]}>
        <boxGeometry args={[sourceFrame.width + 0.082, sourceFrame.height + 0.084, 0.046]} />
        <meshStandardMaterial color="#25291d" roughness={0.68} metalness={0.12} />
      </mesh>
      <mesh>
        <planeGeometry args={[sourceFrame.width, sourceFrame.height]} />
        <meshBasicMaterial map={texture} color="#dedfd0" toneMapped={false} />
      </mesh>
      <group position={[0, 0, 0.014]}>
        <Border width={sourceFrame.width + 0.012} height={sourceFrame.height + 0.012} color="#ece6cb" opacity={0.59} />
        <Border width={sourceFrame.width - 0.08} height={sourceFrame.height - 0.08} color="#faf4db" opacity={0.85} bracket={0.16} />
      </group>
    </group>
  );
}

function Portrait({ texture, type, panel }: { texture: Texture; type: Texture | null; panel: RefObject<Group | null> }) {
  return (
    <group ref={panel} visible={false}>
      <mesh position={[0, -0.04, -0.068]}>
        <planeGeometry args={[portraitFrame.width + 0.31, portraitFrame.height + 0.33]} />
        <meshBasicMaterial color="#171a0f" transparent opacity={0.34} depthWrite={false} />
      </mesh>
      <mesh position={[0, 0, -0.037]}>
        <boxGeometry args={[portraitFrame.width + 0.071, portraitFrame.height + 0.07, 0.047]} />
        <meshStandardMaterial color="#424c28" roughness={0.42} metalness={0.2} />
      </mesh>
      <mesh>
        <planeGeometry args={[portraitFrame.width, portraitFrame.height]}>
          <bufferAttribute attach="attributes-uv" args={[portraitUvs, 2]} />
        </planeGeometry>
        <meshBasicMaterial map={texture} toneMapped={false} />
      </mesh>
      {type && (
        <mesh position={[0, 0, 0.012]}>
          <planeGeometry args={[portraitFrame.width, portraitFrame.height]} />
          <meshBasicMaterial map={type} transparent depthWrite={false} toneMapped={false} />
        </mesh>
      )}
      <group position={[0, 0, 0.022]}>
        <Border width={portraitFrame.width + 0.04} height={portraitFrame.height + 0.043} color="#dcec91" opacity={0.9} />
        <Border width={portraitFrame.width - 0.045} height={portraitFrame.height - 0.043} color="#f1f9c4" opacity={0.86} bracket={0.114} />
      </group>
    </group>
  );
}

function SceneComposition({ active, host, onReady, onFailure }: SceneProps) {
  const poster = useLoader(PosterLoader, "/media/hero.webp");
  const footage = useMovingFootage(active);
  const portraitType = usePortraitType();
  const assembly = useRef<Group>(null);
  const crop = useRef<Group>(null);
  const portrait = useRef<Group>(null);
  const elapsed = useRef(0);
  const firstFrame = useRef(true);
  const input = useRef({ x: 0, y: 0, scroll: 0 });
  const gl = useThree(state => state.gl);
  const viewport = useThree(state => state.viewport);
  const sceneScale = Math.min(viewport.width / 7.55, viewport.height / 4.48);
  const texture = footage ?? poster;

  useEffect(() => {
    const canvas = gl.domElement;
    canvas.addEventListener("webglcontextlost", onFailure);
    return () => canvas.removeEventListener("webglcontextlost", onFailure);
  }, [gl, onFailure]);

  useEffect(() => {
    const frame = host.current;
    const container = frame?.parentElement;
    if (!active || !frame || !container) return;

    function onPointer(event: PointerEvent) {
      if (!frame || event.pointerType === "touch") return;
      const bounds = frame.getBoundingClientRect();
      input.current.x = MathUtils.clamp((event.clientX - bounds.left) / bounds.width * 2 - 1, -1, 1);
      input.current.y = MathUtils.clamp((event.clientY - bounds.top) / bounds.height * 2 - 1, -1, 1);
    }

    function onPointerLeave() {
      input.current.x = 0;
      input.current.y = 0;
    }

    function onScroll() {
      if (!frame) return;
      const bounds = frame.getBoundingClientRect();
      const start = Math.min(window.innerHeight * 0.32, bounds.top + window.scrollY);
      input.current.scroll = MathUtils.clamp((start - bounds.top) / Math.max(bounds.height, 1), 0, 1);
    }

    onScroll();
    container.addEventListener("pointermove", onPointer, { passive: true });
    container.addEventListener("pointerleave", onPointerLeave);
    window.addEventListener("scroll", onScroll, { passive: true });

    return () => {
      onPointerLeave();
      container.removeEventListener("pointermove", onPointer);
      container.removeEventListener("pointerleave", onPointerLeave);
      window.removeEventListener("scroll", onScroll);
    };
  }, [active, host]);

  useFrame((_, delta) => {
    const group = assembly.current;
    const aperture = crop.current;
    const output = portrait.current;
    if (!group || !aperture || !output) return;

    const dt = Math.min(delta, 0.04);
    elapsed.current += dt;
    const time = elapsed.current;
    const { x, y, scroll } = input.current;
    const entry = MathUtils.smootherstep(time, 0.12, 1.34);
    const cut = MathUtils.smootherstep(time, 1.04, 2.43);

    group.rotation.x = MathUtils.damp(group.rotation.x, 0.024 + y * 0.06 - scroll * 0.055, 4.8, dt);
    group.rotation.y = MathUtils.damp(group.rotation.y, -0.105 + x * 0.105 + scroll * 0.14, 4.8, dt);
    group.rotation.z = MathUtils.damp(group.rotation.z, 0.01 - scroll * 0.02, 4.8, dt);
    group.position.y = MathUtils.damp(group.position.y, 0.02 + Math.sin(time * 0.86) * 0.038 + scroll * 0.075, 4.8, dt);
    group.position.z = MathUtils.damp(group.position.z, -scroll * 0.18, 4.8, dt);

    aperture.position.set(
      MathUtils.lerp(-1.77, cropCenterX, entry),
      MathUtils.lerp(0.12, cropCenterY, entry),
      MathUtils.lerp(0.68, 0.068, entry),
    );
    aperture.rotation.y = MathUtils.lerp(-0.31, 0, entry);
    aperture.rotation.z = MathUtils.lerp(-0.1, 0, entry);

    output.visible = cut > 0.005;
    output.position.x = MathUtils.damp(output.position.x, MathUtils.lerp(cropCenterX, portraitEndX, cut) + scroll * 0.17, 9, dt);
    output.position.y = MathUtils.damp(output.position.y, cropCenterY - cut * 0.024 + scroll * 0.11, 9, dt);
    output.position.z = MathUtils.damp(output.position.z, 0.097 + cut * 0.65 + scroll * 0.21, 9, dt);
    output.rotation.y = MathUtils.damp(output.rotation.y, cut * -0.19 + scroll * 0.072, 8, dt);
    output.rotation.z = MathUtils.damp(output.rotation.z, cut * -0.032, 8, dt);
    output.scale.setScalar(MathUtils.lerp(0.98, 1.03, cut) + scroll * 0.048);

    if (firstFrame.current) {
      firstFrame.current = false;
      onReady();
    }
  });

  return (
    <group scale={sceneScale}>
      <group ref={assembly} rotation={[0.024, -0.105, 0.01]}>
        {backdropPlanes.map(({ x, y, z, roll, color, opacity }) => (
          <group key={z} position={[x, y, z]} rotation={[0, -0.065, roll]}>
            <mesh>
              <planeGeometry args={[sourceFrame.width + 0.03, sourceFrame.height + 0.03]} />
              <meshBasicMaterial color="#a9b186" transparent opacity={0.052} depthWrite={false} />
            </mesh>
            <Border width={sourceFrame.width + 0.03} height={sourceFrame.height + 0.03} color={color} opacity={opacity} />
          </group>
        ))}
        <Source texture={texture} />
        <group ref={crop} position={[-1.77, 0.12, 0.68]}>
          <mesh>
            <boxGeometry args={[portraitFrame.width, portraitFrame.height, 0.021]} />
            <meshPhysicalMaterial
              color="#c5de7d"
              clearcoat={0.7}
              roughness={0.36}
              metalness={0.13}
              transparent
              opacity={0.14}
              depthWrite={false}
            />
          </mesh>
          <group position={[0, 0, 0.024]}>
            <Border width={portraitFrame.width} height={portraitFrame.height} color="#e1edac" opacity={0.72} />
            <Border width={portraitFrame.width + 0.01} height={portraitFrame.height + 0.01} color="#ebffa9" opacity={1} bracket={0.21} />
          </group>
        </group>
        <Portrait texture={texture} type={portraitType} panel={portrait} />
      </group>
    </group>
  );
}

export default function ApertureScene(props: SceneProps) {
  return (
    <Canvas
      camera={{ position: [0, 0, 8.8], fov: 30 }}
      dpr={[1, 1.25]}
      frameloop={props.active ? "always" : "never"}
      gl={{ alpha: true, antialias: true, powerPreference: "low-power" }}
      fallback={null}
    >
      <ambientLight intensity={1.55} />
      <directionalLight position={[2, 3, 6]} color="#f5eecf" intensity={1.3} />
      <Suspense fallback={null}>
        <SceneComposition {...props} />
      </Suspense>
    </Canvas>
  );
}
