"""OpenCV face & subject detection with temporal smoothing for smart video reframing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np


@dataclass
class ReframeResult:
    aspect_ratio: str
    avg_center_x: float
    avg_center_y: float
    faces_detected: int
    keyframes: list[dict[str, Any]]
    crop_box: dict[str, int]


def _aspect_tuple(aspect_ratio: str) -> tuple[int, int]:
    return {
        "9:16": (9, 16),
        "1:1": (1, 1),
        "16:9": (16, 9),
        "4:5": (4, 5),
    }.get(aspect_ratio, (9, 16))


def analyze_smart_reframe(
    video_path: Path,
    *,
    start_time: float,
    end_time: float,
    aspect_ratio: str = "9:16",
    sample_interval: float = 0.5,
) -> ReframeResult:
    """Detect faces/salient subjects across [start_time, end_time] and return smoothed crop coordinates."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError("Could not open video file for smart reframing.")

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080)
        total_frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        max_time = total_frames / fps if fps > 0 and total_frames > 0 else end_time
        s = max(0.0, min(start_time, max_time))
        e = max(s + 0.2, min(end_time, max_time if max_time > 0 else end_time))

        cascade_cls = getattr(cv2, "CascadeClassifier", None) or getattr(
            getattr(cv2, "objdetect", None), "CascadeClassifier", None
        )
        face_detector = None
        if cascade_cls is not None and hasattr(cv2, "data"):
            cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if cascade_path.exists():
                face_detector = cascade_cls(str(cascade_path))

        num_samples = max(2, min(30, int((e - s) / max(0.2, sample_interval)) + 1))
        timestamps = np.linspace(s, e, num=num_samples)

        raw_points: list[tuple[float, float, float, bool]] = []
        faces_count = 0
        prev_gray: np.ndarray | None = None

        for t in timestamps:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = (
                face_detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(36, 36))
                if face_detector is not None
                else ()
            )

            if len(faces) > 0:
                # Pick largest face
                fx, fy, fw, fh = max(faces, key=lambda b: int(b[2]) * int(b[3]))
                cx_pct = ((fx + fw / 2.0) / width) * 100.0
                cy_pct = ((fy + fh / 2.0) / height) * 100.0
                faces_count += 1
                raw_points.append((float(t), cx_pct, cy_pct, True))
            elif prev_gray is not None:
                # Motion centroid fallback when no frontal face is visible
                diff = cv2.absdiff(gray, prev_gray)
                _, thresh = cv2.threshold(diff, 18, 255, cv2.THRESH_BINARY)
                moments = cv2.moments(thresh)
                if moments["m00"] > 1000:
                    mx = (moments["m10"] / moments["m00"]) / width * 100.0
                    my = (moments["m01"] / moments["m00"]) / height * 100.0
                    raw_points.append((float(t), mx, my, False))
                else:
                    raw_points.append((float(t), 50.0, 45.0, False))
            else:
                # Edge saliency centroid fallback on first frame
                edges = cv2.Canny(gray, 80, 180)
                moments = cv2.moments(edges)
                if moments["m00"] > 0:
                    sx_pct = (moments["m10"] / moments["m00"]) / width * 100.0
                    sy_pct = (moments["m01"] / moments["m00"]) / height * 100.0
                    raw_points.append((float(t), sx_pct, sy_pct, False))
                else:
                    raw_points.append((float(t), 50.0, 45.0, False))

            prev_gray = gray

        if not raw_points:
            raw_points = [(s, 50.0, 50.0, False)]

        # Exponential moving average smoothing to prevent camera jitter
        alpha = 0.35
        sx, sy = raw_points[0][1], raw_points[0][2]
        keyframes: list[dict[str, Any]] = []
        for t, cx, cy, is_face in raw_points:
            sx = alpha * cx + (1.0 - alpha) * sx
            sy = alpha * cy + (1.0 - alpha) * sy
            keyframes.append(
                {
                    "time": round(t, 3),
                    "center_x": round(max(0.0, min(100.0, sx)), 2),
                    "center_y": round(max(0.0, min(100.0, sy)), 2),
                    "face_detected": is_face,
                }
            )

        avg_x = round(sum(k["center_x"] for k in keyframes) / len(keyframes), 2)
        avg_y = round(sum(k["center_y"] for k in keyframes) / len(keyframes), 2)

        rw, rh = _aspect_tuple(aspect_ratio)
        target_ratio = rw / rh
        src_ratio = width / max(1, height)
        if src_ratio > target_ratio:
            crop_h = height
            crop_w = int(round(height * target_ratio))
        else:
            crop_w = width
            crop_h = int(round(width / target_ratio))
        crop_x = int(max(0, min(width - crop_w, (width - crop_w) * (avg_x / 100.0))))
        crop_y = int(max(0, min(height - crop_h, (height - crop_h) * (avg_y / 100.0))))

        return ReframeResult(
            aspect_ratio=aspect_ratio,
            avg_center_x=avg_x,
            avg_center_y=avg_y,
            faces_detected=faces_count,
            keyframes=keyframes,
            crop_box={"x": crop_x, "y": crop_y, "width": crop_w, "height": crop_h},
        )
    finally:
        cap.release()
