"""Automatic and editable caption tracks, segments, styling, and SRT/VTT export."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.editing import CaptionSegment, CaptionTrack, Clip
from app.models.projects import Transcript, TranscriptSegment

router = APIRouter(prefix="/captions", tags=["Captions"])


class CaptionSegmentInput(BaseModel):
    start_time: float = Field(ge=0.0)
    end_time: float = Field(gt=0.0)
    text: str
    words: list[dict[str, Any]] = Field(default_factory=list)


class CaptionsUpdateRequest(BaseModel):
    enabled: bool = True
    language: str = "en"
    preset: str = "dynamic"
    style: dict[str, Any] = Field(default_factory=dict)
    text: str | None = None
    segments: list[CaptionSegmentInput] | None = None


def _fmt_ts(seconds: float, comma: bool = True) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    sep = "," if comma else "."
    return f"{hrs:02d}:{mins:02d}:{secs:02d}{sep}{millis:03d}"


async def _ensure_track(db: AsyncSession, clip: Clip) -> CaptionTrack:
    track = (await db.execute(select(CaptionTrack).where(CaptionTrack.clip_id == clip.id))).scalar_one_or_none()
    if track is None:
        track = CaptionTrack(
            clip_id=clip.id,
            workspace_id=clip.workspace_id,
            language="en",
            preset="dynamic",
            style_json={
                "preset": "dynamic",
                "enabled": True,
                "font": "Geist",
                "size": 28,
                "weight": 700,
                "color": "#ffffff",
                "highlight": "#dcf66b",
                "position": "bottom",
                "alignment": "center",
                "background": False,
                "outline": False,
                "shadow": True,
            },
            enabled=True,
        )
        db.add(track)
        await db.flush()
        if clip.transcript.strip():
            db.add(
                CaptionSegment(
                    caption_track_id=track.id,
                    segment_index=0,
                    start_time=0.0,
                    end_time=max(1.0, round(clip.end_time - clip.start_time, 3)),
                    text=clip.transcript.strip(),
                    words_json=[],
                )
            )
        await db.commit()
    return track


@router.get("/{clip_id}")
async def get_captions(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id)

    track = await _ensure_track(db, clip)
    segs = (
        await db.execute(
            select(CaptionSegment)
            .where(CaptionSegment.caption_track_id == track.id)
            .order_by(CaptionSegment.segment_index.asc())
        )
    ).scalars().all()

    return {
        "track": {
            "id": str(track.id),
            "clip_id": str(track.clip_id),
            "language": track.language,
            "preset": track.preset,
            "enabled": track.enabled,
            "style": track.style_json,
        },
        "segments": [
            {
                "id": str(s.id),
                "index": s.segment_index,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "text": s.text,
                "words": s.words_json,
            }
            for s in segs
        ],
    }


@router.put("/{clip_id}")
async def update_captions(
    clip_id: uuid.UUID,
    body: CaptionsUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    track = await _ensure_track(db, clip)
    track.enabled = body.enabled
    track.language = body.language
    track.preset = body.preset
    if body.style:
        track.style_json = body.style

    if body.segments is not None:
        existing = (
            await db.execute(select(CaptionSegment).where(CaptionSegment.caption_track_id == track.id))
        ).scalars().all()
        for old in existing:
            await db.delete(old)
        await db.flush()
        for idx, seg in enumerate(body.segments):
            if seg.end_time <= seg.start_time:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Segment end_time must exceed start_time.")
            db.add(
                CaptionSegment(
                    caption_track_id=track.id,
                    segment_index=idx,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    text=seg.text.strip(),
                    words_json=seg.words,
                )
            )
        clip.transcript = " ".join(s.text.strip() for s in body.segments if s.text.strip())
    elif body.text is not None:
        existing = (
            await db.execute(select(CaptionSegment).where(CaptionSegment.caption_track_id == track.id))
        ).scalars().all()
        for old in existing:
            await db.delete(old)
        await db.flush()
        if body.text.strip():
            db.add(
                CaptionSegment(
                    caption_track_id=track.id,
                    segment_index=0,
                    start_time=0.0,
                    end_time=max(1.0, round(clip.end_time - clip.start_time, 3)),
                    text=body.text.strip(),
                    words_json=[],
                )
            )
        clip.transcript = body.text.strip()

    await db.commit()
    return await get_captions(clip_id, user, db)


@router.post("/{clip_id}/generate")
async def generate_captions_from_transcript(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    tr = (
        await db.execute(
            select(Transcript)
            .where(Transcript.project_id == clip.project_id, Transcript.status == "completed")
            .order_by(desc(Transcript.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if tr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No completed transcript exists for this project. Run transcription first.",
        )

    segs = (
        await db.execute(
            select(TranscriptSegment)
            .where(
                TranscriptSegment.transcript_id == tr.id,
                TranscriptSegment.end_time >= clip.start_time,
                TranscriptSegment.start_time <= clip.end_time,
            )
            .order_by(TranscriptSegment.segment_index.asc())
        )
    ).scalars().all()

    track = await _ensure_track(db, clip)
    old_segs = (
        await db.execute(select(CaptionSegment).where(CaptionSegment.caption_track_id == track.id))
    ).scalars().all()
    for o in old_segs:
        await db.delete(o)
    await db.flush()

    for idx, s in enumerate(segs):
        rel_start = max(0.0, s.start_time - clip.start_time)
        rel_end = max(rel_start + 0.1, min(clip.end_time - clip.start_time, s.end_time - clip.start_time))
        db.add(
            CaptionSegment(
                caption_track_id=track.id,
                segment_index=idx,
                start_time=round(rel_start, 3),
                end_time=round(rel_end, 3),
                text=s.text,
                words_json=s.words_json,
            )
        )
    clip.transcript = " ".join(s.text for s in segs).strip()
    await db.commit()
    return await get_captions(clip_id, user, db)


@router.delete("/{clip_id}/segments/{segment_id}")
async def delete_caption_segment(
    clip_id: uuid.UUID,
    segment_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    seg = await db.get(CaptionSegment, segment_id)
    if seg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caption segment not found.")
    await db.delete(seg)
    await db.commit()
    return {"deleted": True}


@router.get("/{clip_id}/export")
async def export_captions(
    clip_id: uuid.UUID,
    format: str = Query(default="srt", pattern="^(srt|vtt)$"),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    data = await get_captions(clip_id, user, db)
    segs = data["segments"]
    if format == "vtt":
        lines = ["WEBVTT\n\n"]
        for s in segs:
            lines.append(f"{_fmt_ts(s['start_time'], False)} --> {_fmt_ts(s['end_time'], False)}\n{s['text']}\n\n")
        return Response(content="".join(lines), media_type="text/vtt; charset=utf-8")

    lines = []
    for i, s in enumerate(segs, start=1):
        lines.append(f"{i}\n{_fmt_ts(s['start_time'], True)} --> {_fmt_ts(s['end_time'], True)}\n{s['text']}\n\n")
    return Response(content="".join(lines), media_type="application/x-subrip; charset=utf-8")
