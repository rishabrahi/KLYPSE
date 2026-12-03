"""Speech transcription endpoints powered by Faster-Whisper."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.projects import MediaAsset, Project, Transcript, TranscriptSegment
from app.services.pipeline_service import resolve_project_video_path
from app.services.transcription_service import transcribe_video

router = APIRouter(prefix="/transcription", tags=["Transcription"])


class TranscribeRequest(BaseModel):
    model_name: str | None = None
    language: str | None = None


def _fmt_ts(seconds: float, comma: bool = True) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    sep = "," if comma else "."
    return f"{hrs:02d}:{mins:02d}:{secs:02d}{sep}{millis:03d}"


@router.post("/{project_id}")
async def run_transcription(
    project_id: uuid.UUID,
    body: TranscribeRequest | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))

    asset = (await db.execute(select(MediaAsset).where(MediaAsset.project_id == proj.id).limit(1))).scalar_one_or_none()
    video_path = resolve_project_video_path(proj, asset)
    if video_path is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No playable media file available to transcribe.")

    req = body or TranscribeRequest()
    tr = Transcript(
        project_id=proj.id,
        media_asset_id=asset.id if asset else None,
        workspace_id=proj.workspace_id,
        language=req.language,
        model_name=req.model_name or "base",
        status="processing",
    )
    db.add(tr)
    await db.commit()

    try:
        res = await asyncio.to_thread(
            transcribe_video,
            video_path,
            model_name=req.model_name,
            language=req.language,
        )
        tr.detected_language = res.detected_language
        tr.model_name = res.model_name
        tr.full_text = res.full_text
        tr.duration = res.duration
        tr.status = "completed"
        for seg in res.segments:
            db.add(
                TranscriptSegment(
                    transcript_id=tr.id,
                    segment_index=seg.index,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    text=seg.text,
                    words_json=seg.words,
                    confidence=seg.confidence,
                )
            )
        await db.commit()
    except Exception as exc:
        tr.status = "failed"
        tr.error_message = str(exc)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return await get_transcript(project_id, user, db)


@router.get("/{project_id}")
async def get_transcript(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id)

    tr = (
        await db.execute(
            select(Transcript)
            .where(Transcript.project_id == project_id)
            .order_by(desc(Transcript.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if tr is None:
        return {"project_id": str(project_id), "transcript": None, "segments": []}

    segs = (
        await db.execute(
            select(TranscriptSegment)
            .where(TranscriptSegment.transcript_id == tr.id)
            .order_by(TranscriptSegment.segment_index.asc())
        )
    ).scalars().all()

    return {
        "project_id": str(project_id),
        "transcript": {
            "id": str(tr.id),
            "status": tr.status,
            "detected_language": tr.detected_language,
            "model_name": tr.model_name,
            "full_text": tr.full_text,
            "duration": tr.duration,
            "error_message": tr.error_message,
            "created_at": tr.created_at.isoformat(),
        },
        "segments": [
            {
                "id": str(s.id),
                "index": s.segment_index,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "text": s.text,
                "words": s.words_json,
                "confidence": s.confidence,
            }
            for s in segs
        ],
    }


@router.get("/{project_id}/export")
async def export_transcript(
    project_id: uuid.UUID,
    format: str = Query(default="srt", pattern="^(srt|vtt|txt)$"),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    data = await get_transcript(project_id, user, db)
    if not data["transcript"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transcript not found.")
    segs = data["segments"]

    if format == "txt":
        content = data["transcript"]["full_text"]
        return Response(content=content, media_type="text/plain; charset=utf-8")
    if format == "vtt":
        lines = ["WEBVTT\n\n"]
        for s in segs:
            lines.append(f"{_fmt_ts(s['start_time'], False)} --> {_fmt_ts(s['end_time'], False)}\n{s['text']}\n\n")
        return Response(content="".join(lines), media_type="text/vtt; charset=utf-8")

    lines = []
    for i, s in enumerate(segs, start=1):
        lines.append(f"{i}\n{_fmt_ts(s['start_time'], True)} --> {_fmt_ts(s['end_time'], True)}\n{s['text']}\n\n")
    return Response(content="".join(lines), media_type="application/x-subrip; charset=utf-8")
