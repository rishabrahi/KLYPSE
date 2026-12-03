"""Scene boundary detection (PySceneDetect) and OpenCV/audio signal analysis."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class SceneBoundary:
    start_time: float
    end_time: float
    duration: float
    motion_score: float


def detect_scenes(video_path: Path, threshold: float = 27.0) -> list[SceneBoundary]:
    """Detect real visual scene boundaries using PySceneDetect + OpenCV motion estimate."""
    from scenedetect import ContentDetector, SceneManager, open_video

    video = open_video(str(video_path))
    scene_manager = SceneManager()
    scene_manager.add_detector(ContentDetector(threshold=threshold))
    scene_manager.detect_scenes(video=video)
    scene_list = scene_manager.get_scene_list()

    boundaries: list[SceneBoundary] = []
    if not scene_list:
        cap = cv2.VideoCapture(str(video_path))
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
            total_frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            dur = round(total_frames / fps, 3) if fps > 0 and total_frames > 0 else 0.0
        finally:
            cap.release()
        if dur > 0:
            boundaries.append(SceneBoundary(start_time=0.0, end_time=dur, duration=dur, motion_score=0.5))
        return boundaries

    for start_tc, end_tc in scene_list:
        s = round(float(getattr(start_tc, "seconds", None) or start_tc.get_seconds()), 3)
        e = round(float(getattr(end_tc, "seconds", None) or end_tc.get_seconds()), 3)
        if e > s:
            motion = estimate_motion_intensity(video_path, s, e)
            boundaries.append(SceneBoundary(start_time=s, end_time=e, duration=round(e - s, 3), motion_score=motion))
    return boundaries


def estimate_motion_intensity(video_path: Path, start_time: float, end_time: float, samples: int = 5) -> float:
    """Measure frame-to-frame pixel delta inside [start_time, end_time] normalized to 0..1."""
    cap = cv2.VideoCapture(str(video_path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if fps <= 0:
            return 0.5
        times = np.linspace(start_time, max(start_time + 0.1, end_time - 0.05), num=max(2, samples))
        prev_gray = None
        diffs: list[float] = []
        for t in times:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (160, 90))
            if prev_gray is not None:
                delta = float(np.mean(np.abs(small.astype(np.float32) - prev_gray.astype(np.float32)))) / 255.0
                diffs.append(delta)
            prev_gray = small
        if not diffs:
            return 0.4
        return round(min(1.0, float(np.mean(diffs)) * 5.0), 3)
    finally:
        cap.release()
