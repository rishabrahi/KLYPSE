"""Safe FFmpeg / FFprobe wrapper with PyAV/OpenCV fallback for inspection & thumbnails."""

from __future__ import annotations

import json
import logging
import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class MediaMetadata:
    duration: float
    width: int
    height: int
    fps: float
    codec: str
    has_audio: bool
    audio_codec: str
    size_bytes: int


def ffmpeg_bin() -> str | None:
    return shutil.which("ffmpeg")


def ffprobe_bin() -> str | None:
    return shutil.which("ffprobe")


def probe_media(path: Path) -> MediaMetadata:
    """Inspect video metadata using FFprobe, falling back to PyAV/OpenCV if FFprobe binary is absent."""
    size_bytes = path.stat().st_size if path.exists() else 0
    probe = ffprobe_bin()

    if probe:
        cmd = [
            probe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False)
        if result.returncode == 0 and result.stdout.strip():
            data = json.loads(result.stdout)
            streams = data.get("streams", [])
            fmt = data.get("format", {})
            v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
            a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

            duration = float(fmt.get("duration") or (v_stream or {}).get("duration") or 0.0)
            width = int((v_stream or {}).get("width") or 0)
            height = int((v_stream or {}).get("height") or 0)
            fps_raw = str((v_stream or {}).get("r_frame_rate") or "0/1")
            fps = 0.0
            if "/" in fps_raw:
                num, den = fps_raw.split("/", 1)
                if float(den) > 0:
                    fps = round(float(num) / float(den), 3)
            return MediaMetadata(
                duration=round(duration, 3),
                width=width,
                height=height,
                fps=fps,
                codec=str((v_stream or {}).get("codec_name") or ""),
                has_audio=a_stream is not None,
                audio_codec=str((a_stream or {}).get("codec_name") or ""),
                size_bytes=size_bytes,
            )

    # PyAV fallback (bundled FFmpeg libs via `av` package)
    try:
        import av

        with av.open(str(path)) as container:
            v_stream = next((s for s in container.streams if s.type == "video"), None)
            a_stream = next((s for s in container.streams if s.type == "audio"), None)
            duration = float(container.duration / av.time_base) if container.duration else 0.0
            fps = float(v_stream.average_rate) if v_stream and v_stream.average_rate else 0.0
            return MediaMetadata(
                duration=round(duration, 3),
                width=int(v_stream.width) if v_stream else 0,
                height=int(v_stream.height) if v_stream else 0,
                fps=round(fps, 3),
                codec=v_stream.codec_context.name if v_stream else "",
                has_audio=a_stream is not None,
                audio_codec=a_stream.codec_context.name if a_stream else "",
                size_bytes=size_bytes,
            )
    except Exception as exc:
        logger.warning("PyAV probe failed, trying OpenCV: %s", exc)

    # OpenCV fallback
    cap = cv2.VideoCapture(str(path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = round(frames / fps, 3) if fps > 0 and frames > 0 else 0.0
        return MediaMetadata(
            duration=duration,
            width=width,
            height=height,
            fps=round(fps, 3),
            codec="unknown",
            has_audio=False,
            audio_codec="",
            size_bytes=size_bytes,
        )
    finally:
        cap.release()


def extract_thumbnail(video_path: Path, output_path: Path, timestamp: float = 1.0) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg_bin()
    if ffmpeg:
        cmd = [
            ffmpeg,
            "-y",
            "-ss",
            f"{max(0.0, timestamp):.3f}",
            "-i",
            str(video_path),
            "-vframes",
            "1",
            "-vf",
            "scale=480:-2",
            "-q:v",
            "3",
            str(output_path),
        ]
        res = subprocess.run(cmd, capture_output=True, check=False, shell=False)
        if res.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
            return True

    # OpenCV fallback
    cap = cv2.VideoCapture(str(video_path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(max(0.0, timestamp) * fps))
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok or frame is None:
            return False
        h, w = frame.shape[:2]
        if w > 480:
            new_h = max(2, int(h * 480 / w))
            frame = cv2.resize(frame, (480, new_h))
        return bool(cv2.imwrite(str(output_path), frame))
    finally:
        cap.release()


def extract_audio_wav(video_path: Path, output_wav: Path, sample_rate: int = 16000) -> bool:
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg_bin()
    if ffmpeg:
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            str(output_wav),
        ]
        res = subprocess.run(cmd, capture_output=True, check=False, shell=False)
        if res.returncode == 0 and output_wav.exists() and output_wav.stat().st_size > 44:
            return True

    # PyAV fallback
    try:
        import wave
        import av

        with av.open(str(video_path)) as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                return False
            resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)
            pcm_chunks: list[bytes] = []
            for frame in container.decode(audio=0):
                for resampled in resampler.resample(frame):
                    pcm_chunks.append(bytes(resampled.planes[0]))
            if not pcm_chunks:
                return False
            with wave.open(str(output_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(b"".join(pcm_chunks))
            return output_wav.exists() and output_wav.stat().st_size > 44
    except Exception as exc:
        logger.warning("Audio extraction failed: %s", exc)
        return False


def extract_waveform_peaks(video_path: Path, bins: int = 92) -> list[int]:
    """Compute normalized RMS amplitude bars (4..95) from audio track."""
    try:
        import av

        samples_list: list[np.ndarray] = []
        with av.open(str(video_path)) as container:
            if not any(s.type == "audio" for s in container.streams):
                return [12] * bins
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=8000)
            for frame in container.decode(audio=0):
                for resampled in resampler.resample(frame):
                    arr = resampled.to_ndarray().reshape(-1)
                    samples_list.append(arr)
        if not samples_list:
            return [12] * bins
        samples = np.concatenate(samples_list)
        if samples.size == 0:
            return [12] * bins
        win = max(1, samples.size // bins)
        rms = []
        for idx in range(bins):
            chunk = samples[idx * win : (idx + 1) * win]
            val = float(np.sqrt(np.mean(np.square(chunk)))) if chunk.size else 0.0
            rms.append(val)
        peak = max(max(rms), 1e-4)
        return [int(round(6 + 88 * (v / peak))) for v in rms]
    except Exception as exc:
        logger.warning("Waveform extraction failed: %s", exc)
        return [14] * bins


def _hex_to_ass_color(hex_color: str, alpha: int = 0) -> str:
    clean = hex_color.lstrip("#")
    if len(clean) != 6:
        clean = "ffffff"
    r = clean[0:2]
    g = clean[2:4]
    b = clean[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    cs = int(round((seconds % 1) * 100))
    if cs >= 100:
        cs = 99
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def build_ass_subtitles(
    output_ass: Path,
    segments: list[dict[str, Any]],
    style: dict[str, Any],
    play_res_x: int,
    play_res_y: int,
) -> Path:
    """Create an ASS subtitle file matching the frontend CaptionStyle configuration."""
    font_map = {"Geist": "Arial", "Georgia": "Georgia", "Monospace": "DejaVu Sans Mono"}
    font_name = font_map.get(str(style.get("font", "Geist")), "Arial")
    base_size = int(style.get("size", 28))
    scaled_size = max(24, int(base_size * (play_res_y / 720.0)))
    bold = -1 if int(style.get("weight", 700)) >= 600 else 0
    primary_color = _hex_to_ass_color(str(style.get("color", "#ffffff")), 0)
    highlight_color = _hex_to_ass_color(str(style.get("highlight", "#dcf66b")), 0)
    back_color = _hex_to_ass_color("#000000", 110 if style.get("background") else 255)
    outline_color = _hex_to_ass_color("#111111", 0)
    border_style = 3 if style.get("background") else 1
    outline_px = 3 if style.get("outline") else (1 if not style.get("background") else 0)
    shadow_px = 2 if style.get("shadow") else 0

    pos = str(style.get("position", "bottom"))
    align = str(style.get("alignment", "center"))
    col_offset = {"left": 1, "center": 2, "right": 3}.get(align, 2)
    row_offset = {"bottom": 0, "middle": 3, "top": 6}.get(pos, 0)
    ass_alignment = col_offset + row_offset
    margin_v = int(play_res_y * 0.08)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_res_x}\n"
        f"PlayResY: {play_res_y}\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_name},{scaled_size},{primary_color},{highlight_color},{outline_color},{back_color},"
        f"{bold},0,0,0,100,100,0,0,{border_style},{outline_px},{shadow_px},{ass_alignment},40,40,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    lines = [header]
    for seg in segments:
        text = str(seg.get("text", "")).strip().replace("\n", "\\N")
        if not text:
            continue
        start_s = float(seg.get("start_time", 0.0))
        end_s = max(start_s + 0.1, float(seg.get("end_time", start_s + 1.0)))
        lines.append(f"Dialogue: 0,{_ass_time(start_s)},{_ass_time(end_s)},Default,,0,0,0,,{text}\n")

    output_ass.parent.mkdir(parents=True, exist_ok=True)
    output_ass.write_text("".join(lines), encoding="utf-8")
    return output_ass


def target_dimensions(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    short_side = {"720p": 720, "1080p": 1080, "4k": 2160}.get(resolution, 1080)
    ratios = {
        "9:16": (9, 16),
        "1:1": (1, 1),
        "16:9": (16, 9),
        "4:5": (4, 5),
    }
    rw, rh = ratios.get(aspect_ratio, (9, 16))
    if rw <= rh:
        w = short_side
        h = int(round(short_side * rh / rw))
    else:
        h = short_side
        w = int(round(short_side * rw / rh))
    # FFmpeg H.264 requires even dimensions
    w -= w % 2
    h -= h % 2
    return max(2, w), max(2, h)


def render_video_clip(
    source_path: Path,
    output_path: Path,
    *,
    start_time: float,
    end_time: float,
    aspect_ratio: str = "9:16",
    crop_mode: str = "center",
    position_x: float = 50.0,
    position_y: float = 50.0,
    volume: int = 100,
    muted: bool = False,
    resolution: str = "1080p",
    quality: str = "high",
    reframing_data: dict[str, Any] | None = None,
    ass_path: Path | None = None,
    progress_cb: Callable[[int], None] | None = None,
) -> Path:
    """Render an edited short-form MP4 clip using FFmpeg (or PyAV fallback if ffmpeg binary missing)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.2, end_time - start_time)
    out_w, out_h = target_dimensions(aspect_ratio, resolution)
    meta = probe_media(source_path)

    # Override position with smart reframing focal point if smart crop was computed
    pos_x = position_x
    pos_y = position_y
    if crop_mode == "smart" and reframing_data:
        pos_x = float(reframing_data.get("avg_center_x", pos_x))
        pos_y = float(reframing_data.get("avg_center_y", pos_y))

    ffmpeg = ffmpeg_bin()
    if ffmpeg:
        crf = {"low": "28", "medium": "23", "high": "18"}.get(quality, "20")
        px_ratio = max(0.0, min(1.0, pos_x / 100.0))
        py_ratio = max(0.0, min(1.0, pos_y / 100.0))

        filters: list[str] = []
        if crop_mode == "fit":
            filters.append(
                f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,"
                f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:black"
            )
        elif crop_mode == "blur":
            # Build complex filtergraph for blurred backdrop
            bg = f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},boxblur=20:5[bg]"
            fg = f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fg]"
            ov = "[bg][fg]overlay=(W-w)/2:(H-h)/2[vbase]"
            filters = [bg, fg, ov]
        else:
            # center or smart crop: scale to cover output, then crop around focal point
            filters.append(
                f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h}:(iw-{out_w})*{px_ratio:.4f}:(ih-{out_h})*{py_ratio:.4f}"
            )

        if crop_mode == "blur":
            if ass_path and ass_path.exists():
                escaped_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
                filters.append(f"[vbase]ass='{escaped_ass}'[vout]")
                v_map = "[vout]"
            else:
                v_map = "[vbase]"
            filter_complex = ";".join(filters)
            vf_args = ["-filter_complex", filter_complex, "-map", v_map]
        else:
            if ass_path and ass_path.exists():
                escaped_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
                filters.append(f"ass='{escaped_ass}'")
            vf_args = ["-vf", ",".join(filters)]

        cmd: list[str] = [
            ffmpeg,
            "-y",
            "-ss",
            f"{max(0.0, start_time):.3f}",
            "-i",
            str(source_path),
            "-t",
            f"{duration:.3f}",
            *vf_args,
        ]

        if meta.has_audio:
            if crop_mode == "blur":
                cmd.extend(["-map", "0:a?"])
            if muted or volume <= 0:
                cmd.extend(["-an"])
            else:
                vol_mult = max(0.0, min(2.0, volume / 100.0))
                cmd.extend(["-af", f"volume={vol_mult:.2f}", "-c:a", "aac", "-b:a", "128k"])
        else:
            cmd.extend(["-an"])

        cmd.extend([
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            crf,
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
            str(output_path),
        ])

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=False,
        )
        if proc.stdout:
            for line in proc.stdout:
                if line.startswith("out_time_ms=") and progress_cb:
                    try:
                        out_sec = int(line.split("=", 1)[1].strip()) / 1_000_000.0
                        pct = max(5, min(95, int((out_sec / duration) * 100)))
                        progress_cb(pct)
                    except ValueError:
                        pass
        stderr = proc.stderr.read() if proc.stderr else ""
        ret = proc.wait()
        if ret != 0 or not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(f"FFmpeg render failed (exit {ret}): {stderr[-500:]}")
        if progress_cb:
            progress_cb(100)
        return output_path

    # PyAV pure-library fallback when external `ffmpeg` binary is not installed on host PATH
    return _render_with_pyav(
        source_path,
        output_path,
        start_time=start_time,
        end_time=end_time,
        out_w=out_w,
        out_h=out_h,
        crop_mode=crop_mode,
        pos_x=pos_x,
        pos_y=pos_y,
        volume=volume,
        muted=muted,
        progress_cb=progress_cb,
    )


def _render_with_pyav(
    source_path: Path,
    output_path: Path,
    *,
    start_time: float,
    end_time: float,
    out_w: int,
    out_h: int,
    crop_mode: str,
    pos_x: float,
    pos_y: float,
    volume: int,
    muted: bool,
    progress_cb: Callable[[int], None] | None,
) -> Path:
    import av

    duration = max(0.2, end_time - start_time)
    with av.open(str(source_path)) as in_container:
        in_v = next((s for s in in_container.streams if s.type == "video"), None)
        if in_v is None:
            raise RuntimeError("Source file has no video stream.")
        fps = float(in_v.average_rate or 30)
        in_a = next((s for s in in_container.streams if s.type == "audio"), None)

        with av.open(str(output_path), mode="w") as out_container:
            out_v = out_container.add_stream("libx264", rate=int(round(fps)))
            out_v.width = out_w
            out_v.height = out_h
            out_v.pix_fmt = "yuv420p"

            out_a = None
            resampler = None
            if in_a and not muted and volume > 0:
                out_a = out_container.add_stream("aac", rate=44100)
                resampler = av.AudioResampler(format="fltp", layout="stereo", rate=44100)

            in_container.seek(int(start_time * av.time_base), any_frame=False, backward=True)

            stop_demux = False
            for packet in in_container.demux([s for s in (in_v, in_a) if s is not None]):
                if stop_demux:
                    break
                for frame in packet.decode():
                    if frame.time is None:
                        continue
                    if frame.time < start_time:
                        continue
                    if frame.time > end_time:
                        stop_demux = True
                        break

                    if isinstance(frame, av.VideoFrame):
                        img = frame.to_ndarray(format="bgr24")
                        ih, iw = img.shape[:2]
                        if crop_mode == "fit":
                            scale = min(out_w / iw, out_h / ih)
                            nw, nh = max(2, int(iw * scale)), max(2, int(ih * scale))
                            resized = cv2.resize(img, (nw, nh))
                            canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)
                            x0, y0 = (out_w - nw) // 2, (out_h - nh) // 2
                            canvas[y0 : y0 + nh, x0 : x0 + nw] = resized
                        else:
                            scale = max(out_w / iw, out_h / ih)
                            nw, nh = max(out_w, int(math.ceil(iw * scale))), max(out_h, int(math.ceil(ih * scale)))
                            resized = cv2.resize(img, (nw, nh))
                            x0 = int((nw - out_w) * max(0.0, min(1.0, pos_x / 100.0)))
                            y0 = int((nh - out_h) * max(0.0, min(1.0, pos_y / 100.0)))
                            canvas = resized[y0 : y0 + out_h, x0 : x0 + out_w]

                        vf = av.VideoFrame.from_ndarray(canvas, format="bgr24")
                        for out_pkt in out_v.encode(vf):
                            out_container.mux(out_pkt)
                        if progress_cb:
                            pct = max(5, min(95, int(((frame.time - start_time) / duration) * 100)))
                            progress_cb(pct)

                    elif isinstance(frame, av.AudioFrame) and out_a and resampler:
                        for af in resampler.resample(frame):
                            for out_pkt in out_a.encode(af):
                                out_container.mux(out_pkt)

            for out_pkt in out_v.encode():
                out_container.mux(out_pkt)
            if out_a:
                for out_pkt in out_a.encode():
                    out_container.mux(out_pkt)

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError("Video render produced an empty output file.")
    if progress_cb:
        progress_cb(100)
    return output_path
