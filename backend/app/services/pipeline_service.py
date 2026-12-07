"""End-to-end async processing pipelines for AI analysis, transcription, and FFmpeg video rendering."""

from __future__ import annotations

import asyncio
import logging
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.connection import get_session_factory
from app.models.editing import (
    CaptionSegment,
    CaptionTrack,
    Clip,
    ClipCandidate,
    EditVersion,
    ExportJob,
    ProcessingJob,
)
from app.models.projects import MediaAsset, Project, SourceReference, Transcript, TranscriptSegment
from app.models.system import AIUsageRecord, Notification, StorageRecord
from app.models.users import Profile, Workspace
from app.services.ffmpeg_service import (
    build_ass_subtitles,
    extract_thumbnail,
    probe_media,
    render_video_clip,
    target_dimensions,
)
from app.services.llm_service import AIProviderUnavailableError, discover_clips_with_ollama
from app.services.reframing_service import analyze_smart_reframe
from app.services.scene_service import detect_scenes
from app.services.storage_provider import get_storage_provider
from app.services.transcription_service import transcribe_video
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


def resolve_project_video_path(project: Project, asset: MediaAsset | None) -> Path | None:
    settings = get_settings()
    if asset and asset.storage_key:
        storage = get_storage_provider()
        path = storage.resolve_local_path(asset.storage_key)
        if path.exists():
            return path
    if project.source == "sample":
        sample_path = Path(settings.SAMPLE_MEDIA_PATH) / "sample.mp4"
        if sample_path.exists():
            return sample_path
    return None


async def _update_job(
    db: AsyncSession,
    job: ProcessingJob,
    *,
    status: str,
    stage: str,
    progress: int,
    error_message: str | None = None,
    result_json: dict[str, Any] | None = None,
) -> None:
    job.status = status
    job.stage = stage
    job.progress = progress
    if error_message is not None:
        job.error_message = error_message
    if result_json is not None:
        job.result_json = result_json
    if status == "processing" and job.started_at is None:
        job.started_at = datetime.now(timezone.utc)
    if status in {"completed", "failed", "cancelled"}:
        job.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await ws_manager.publish(
        job.workspace_id,
        "analysis_progress",
        {
            "job_id": str(job.id),
            "project_id": str(job.project_id) if job.project_id else None,
            "status": status,
            "stage": stage,
            "progress": progress,
            "error_message": error_message,
        },
    )


async def run_project_analysis_pipeline(
    project_id: uuid.UUID,
    job_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
    ollama_model: str | None = None,
    ollama_url: str | None = None,
    whisper_model: str | None = None,
    whisper_language: str | None = None,
) -> None:
    factory = get_session_factory()
    async with factory() as db:
        project = await db.get(Project, project_id)
        job = await db.get(ProcessingJob, job_id)
        if project is None or job is None:
            return

        workspace = await db.get(Workspace, project.workspace_id)
        asset = (
            await db.execute(select(MediaAsset).where(MediaAsset.project_id == project.id).limit(1))
        ).scalar_one_or_none()

        try:
            await _update_job(db, job, status="processing", stage="Preparing video", progress=10)

            video_path = resolve_project_video_path(project, asset)
            if video_path is None:
                ref = (
                    await db.execute(select(SourceReference).where(SourceReference.project_id == project.id).limit(1))
                ).scalar_one_or_none()
                msg = (
                    ref.access_note
                    if ref and ref.access_note
                    else "Source video file is unavailable. Upload the original video file or use an authorized direct media source."
                )
                project.status = "failed"
                project.error_message = msg
                await db.commit()
                await _update_job(db, job, status="failed", stage="Source unavailable", progress=0, error_message=msg)
                return

            meta = await asyncio.to_thread(probe_media, video_path)
            if meta.duration > 0 and project.duration <= 0:
                project.duration = meta.duration
                await db.commit()

            # Stage 2: Faster-Whisper transcription
            await _update_job(db, job, status="processing", stage="Transcribing speech", progress=30)
            tr_result = await asyncio.to_thread(
                transcribe_video,
                video_path,
                model_name=whisper_model,
                language=whisper_language,
            )

            transcript = Transcript(
                project_id=project.id,
                media_asset_id=asset.id if asset else None,
                workspace_id=project.workspace_id,
                language=whisper_language,
                detected_language=tr_result.detected_language,
                model_name=tr_result.model_name,
                status="completed",
                full_text=tr_result.full_text,
                duration=tr_result.duration or project.duration,
            )
            db.add(transcript)
            await db.flush()
            for seg in tr_result.segments:
                db.add(
                    TranscriptSegment(
                        transcript_id=transcript.id,
                        segment_index=seg.index,
                        start_time=seg.start_time,
                        end_time=seg.end_time,
                        text=seg.text,
                        words_json=seg.words,
                        confidence=seg.confidence,
                    )
                )
            await db.commit()

            # Stage 3: Scene boundary detection
            await _update_job(db, job, status="processing", stage="Analyzing scenes", progress=55)
            scenes = await asyncio.to_thread(detect_scenes, video_path)
            scene_dicts = [
                {
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "duration": s.duration,
                    "motion_score": s.motion_score,
                }
                for s in scenes
            ]

            # Stage 4: Ollama AI clip discovery
            await _update_job(db, job, status="processing", stage="Detecting interesting moments", progress=75)
            seg_dicts = [
                {
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "text": s.text,
                }
                for s in tr_result.segments
            ]

            # Check user/workspace Ollama preferences if not explicitly passed
            if user_id and (not ollama_model or not ollama_url):
                prof = await db.get(Profile, user_id)
                if prof and isinstance(prof.preferences, dict):
                    prov = prof.preferences.get("provider") or {}
                    if prov.get("provider") == "Ollama":
                        ollama_model = ollama_model or prov.get("model")
                        ollama_url = ollama_url or prov.get("baseUrl")

            try:
                llm_res = await discover_clips_with_ollama(
                    segments=seg_dicts,
                    scenes=scene_dicts,
                    video_duration=project.duration or meta.duration or 48.0,
                    target_clip_duration=workspace.clip_duration if workspace else 30,
                    ai_preference=workspace.ai_preference if workspace else "Balanced",
                    model=ollama_model,
                    base_url=ollama_url,
                )
            except AIProviderUnavailableError as ai_err:
                db.add(
                    AIUsageRecord(
                        workspace_id=project.workspace_id,
                        user_id=user_id,
                        project_id=project.id,
                        provider="Ollama",
                        model=ollama_model or get_settings().OLLAMA_MODEL,
                        operation="clip_discovery",
                        status="failed",
                        error_message=str(ai_err),
                    )
                )
                project.status = "failed"
                project.error_message = str(ai_err)
                await db.commit()
                await _update_job(
                    db, job, status="failed", stage="AI provider error", progress=75, error_message=str(ai_err)
                )
                return

            db.add(
                AIUsageRecord(
                    workspace_id=project.workspace_id,
                    user_id=user_id,
                    project_id=project.id,
                    provider=llm_res.provider,
                    model=llm_res.model,
                    operation="clip_discovery",
                    prompt_tokens=llm_res.prompt_tokens,
                    completion_tokens=llm_res.completion_tokens,
                    duration_ms=llm_res.duration_ms,
                    status="success",
                )
            )

            # Stage 5: Save candidates + promote editable clips
            await _update_job(db, job, status="processing", stage="Preparing clip previews", progress=90)
            storage = get_storage_provider()
            created_clip_ids: list[str] = []

            for idx, cand in enumerate(llm_res.candidates):
                thumb_url = project.thumbnail_url
                with tempfile.TemporaryDirectory(prefix="sf_thumb_") as tmpdir:
                    thumb_path = Path(tmpdir) / f"cand_{idx}.jpg"
                    if await asyncio.to_thread(extract_thumbnail, video_path, thumb_path, cand.start_time + 0.5):
                        key = f"thumbnails/{project.workspace_id}/{project.id}_cand_{uuid.uuid4().hex[:8]}.jpg"
                        storage.save_file(key, thumb_path, "image/jpeg")
                        thumb_url = f"/api/v1/storage/object?key={key}"

                candidate = ClipCandidate(
                    project_id=project.id,
                    workspace_id=project.workspace_id,
                    title=cand.title,
                    hook=cand.hook,
                    description=cand.description,
                    category=cand.category,
                    transcript_text=cand.transcript_text,
                    start_time=cand.start_time,
                    end_time=cand.end_time,
                    duration=round(cand.end_time - cand.start_time, 3),
                    highlight_score=cand.highlight_score,
                    selection_reason=cand.selection_reason,
                    thumbnail_url=thumb_url,
                    metadata_json={"scenes": len(scene_dicts), "model": llm_res.model},
                )
                db.add(candidate)
                await db.flush()

                clip = Clip(
                    project_id=project.id,
                    workspace_id=project.workspace_id,
                    candidate_id=candidate.id,
                    created_by=user_id,
                    title=cand.title,
                    hook=cand.hook,
                    category=cand.category,
                    transcript=cand.transcript_text,
                    start_time=cand.start_time,
                    end_time=cand.end_time,
                    score=cand.highlight_score,
                    thumbnail_url=thumb_url,
                )
                db.add(clip)
                await db.flush()
                candidate.promoted_clip_id = clip.id
                created_clip_ids.append(str(clip.id))

                # Seed initial EditVersion & CaptionTrack from real transcript segments
                default_style = {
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
                }
                ev = EditVersion(
                    clip_id=clip.id,
                    workspace_id=project.workspace_id,
                    created_by=user_id,
                    version_number=1,
                    start_time=clip.start_time,
                    end_time=clip.end_time,
                    aspect_ratio=workspace.aspect_ratio if workspace else "9:16",
                    crop_mode="center",
                    caption_text=clip.transcript,
                    caption_style_json=default_style,
                )
                db.add(ev)
                await db.flush()
                clip.active_edit_version_id = ev.id

                track = CaptionTrack(
                    clip_id=clip.id,
                    workspace_id=project.workspace_id,
                    language=tr_result.detected_language,
                    preset="dynamic",
                    style_json=default_style,
                    enabled=True,
                )
                db.add(track)
                await db.flush()

                clip_segs = [
                    seg
                    for seg in tr_result.segments
                    if seg.end_time >= clip.start_time and seg.start_time <= clip.end_time
                ]
                for s_idx, seg in enumerate(clip_segs):
                    rel_start = max(0.0, seg.start_time - clip.start_time)
                    rel_end = max(rel_start + 0.1, min(clip.end_time - clip.start_time, seg.end_time - clip.start_time))
                    db.add(
                        CaptionSegment(
                            caption_track_id=track.id,
                            segment_index=s_idx,
                            start_time=round(rel_start, 3),
                            end_time=round(rel_end, 3),
                            text=seg.text,
                            words_json=seg.words,
                        )
                    )

            project.status = "ready"
            project.error_message = None
            if user_id:
                db.add(
                    Notification(
                        user_id=user_id,
                        workspace_id=project.workspace_id,
                        kind="analysis_completed",
                        title=f"Analysis ready: {project.title}",
                        body=f"Discovered {len(created_clip_ids)} clip candidate(s).",
                        link=f"/clips/?project={project.id}",
                    )
                )
            await db.commit()
            await _update_job(
                db,
                job,
                status="completed",
                stage="Completed",
                progress=100,
                result_json={"clips_created": len(created_clip_ids), "clip_ids": created_clip_ids},
            )
        except Exception as exc:
            logger.exception("Analysis pipeline failed for project %s", project_id)
            project.status = "failed"
            project.error_message = str(exc)
            await db.commit()
            await _update_job(db, job, status="failed", stage="Failed", progress=job.progress, error_message=str(exc))


async def run_export_render_pipeline(export_job_id: uuid.UUID) -> None:
    factory = get_session_factory()
    async with factory() as db:
        job = await db.get(ExportJob, export_job_id)
        if job is None or job.status == "cancelled":
            return

        clip = await db.get(Clip, job.clip_id)
        if clip is None:
            job.status = "failed"
            job.error_message = "Associated clip not found."
            await db.commit()
            return

        project = await db.get(Project, clip.project_id)
        if project is None:
            job.status = "failed"
            job.error_message = "Associated project not found."
            await db.commit()
            return

        asset = (
            await db.execute(select(MediaAsset).where(MediaAsset.project_id == project.id).limit(1))
        ).scalar_one_or_none()
        video_path = resolve_project_video_path(project, asset)
        if video_path is None:
            job.status = "failed"
            job.error_message = "Source video file is unavailable on storage for rendering."
            await db.commit()
            return

        edit = None
        if job.edit_version_id:
            edit = await db.get(EditVersion, job.edit_version_id)
        if edit is None and clip.active_edit_version_id:
            edit = await db.get(EditVersion, clip.active_edit_version_id)
        if edit is None:
            edit = (
                await db.execute(
                    select(EditVersion).where(EditVersion.clip_id == clip.id).order_by(EditVersion.version_number.desc()).limit(1)
                )
            ).scalar_one_or_none()

        start_t = edit.start_time if edit else clip.start_time
        end_t = edit.end_time if edit else clip.end_time
        aspect = edit.aspect_ratio if edit else "9:16"
        crop_mode = edit.crop_mode if edit else "center"
        pos_x = edit.position_x if edit else 50.0
        pos_y = edit.position_y if edit else 50.0
        volume = edit.volume if edit else 100
        muted = edit.muted if edit else False
        caption_style = dict(edit.caption_style_json) if edit and edit.caption_style_json else {"enabled": True}
        caption_text = edit.caption_text if edit else clip.transcript
        reframing_data = dict(edit.reframing_json) if edit and edit.reframing_json else None

        job.status = "processing"
        job.progress = 5
        job.started_at = datetime.now(timezone.utc)
        await db.commit()
        await ws_manager.publish(
            job.workspace_id,
            "export_progress",
            {"export_id": str(job.id), "clip_id": str(clip.id), "status": "processing", "progress": 5},
        )

        try:
            # Compute smart reframing automatically if crop_mode == smart and not yet computed
            if crop_mode == "smart" and not reframing_data:
                ref_res = await asyncio.to_thread(
                    analyze_smart_reframe,
                    video_path,
                    start_time=start_t,
                    end_time=end_t,
                    aspect_ratio=aspect,
                )
                reframing_data = {
                    "avg_center_x": ref_res.avg_center_x,
                    "avg_center_y": ref_res.avg_center_y,
                    "faces_detected": ref_res.faces_detected,
                    "keyframes": ref_res.keyframes,
                }

            # Prepare caption segments for burning
            track = (
                await db.execute(select(CaptionTrack).where(CaptionTrack.clip_id == clip.id))
            ).scalar_one_or_none()
            segments_for_ass: list[dict[str, Any]] = []
            if caption_style.get("enabled", True):
                if track:
                    cap_segs = (
                        await db.execute(
                            select(CaptionSegment)
                            .where(CaptionSegment.caption_track_id == track.id)
                            .order_by(CaptionSegment.segment_index)
                        )
                    ).scalars().all()
                    segments_for_ass = [
                        {"start_time": s.start_time, "end_time": s.end_time, "text": s.text}
                        for s in cap_segs
                        if s.text.strip()
                    ]
                if not segments_for_ass and caption_text.strip():
                    segments_for_ass = [
                        {"start_time": 0.0, "end_time": max(0.5, end_t - start_t), "text": caption_text.strip()}
                    ]

            out_w, out_h = target_dimensions(aspect, job.resolution)
            storage = get_storage_provider()
            output_key = f"exports/{job.workspace_id}/{job.id}.{job.format}"

            with tempfile.TemporaryDirectory(prefix="sf_render_") as tmpdir:
                tmp = Path(tmpdir)
                ass_path = None
                if segments_for_ass:
                    ass_path = build_ass_subtitles(
                        tmp / "captions.ass", segments_for_ass, caption_style, out_w, out_h
                    )

                out_file = tmp / f"export.{job.format}"
                loop = asyncio.get_running_loop()

                def _on_prog(pct: int) -> None:
                    asyncio.run_coroutine_threadsafe(
                        ws_manager.publish(
                            job.workspace_id,
                            "export_progress",
                            {"export_id": str(job.id), "clip_id": str(clip.id), "status": "processing", "progress": pct},
                        ),
                        loop,
                    )

                await asyncio.to_thread(
                    render_video_clip,
                    video_path,
                    out_file,
                    start_time=start_t,
                    end_time=end_t,
                    aspect_ratio=aspect,
                    crop_mode=crop_mode,
                    position_x=pos_x,
                    position_y=pos_y,
                    volume=volume,
                    muted=muted,
                    resolution=job.resolution,
                    quality=job.quality,
                    reframing_data=reframing_data,
                    ass_path=ass_path,
                    progress_cb=_on_prog,
                )

                out_meta = await asyncio.to_thread(probe_media, out_file)
                if out_meta.size_bytes <= 0:
                    raise RuntimeError("Rendered output file failed verification (0 bytes).")

                storage.save_file(output_key, out_file, "video/mp4")

            job.status = "completed"
            job.progress = 100
            job.output_storage_provider = storage.name
            job.output_storage_key = output_key
            job.output_size_bytes = out_meta.size_bytes
            job.output_duration = out_meta.duration or round(end_t - start_t, 3)
            job.completed_at = datetime.now(timezone.utc)

            db.add(
                StorageRecord(
                    workspace_id=job.workspace_id,
                    user_id=job.requested_by,
                    project_id=project.id,
                    export_job_id=job.id,
                    record_type="export",
                    storage_provider=storage.name,
                    storage_key=output_key,
                    size_bytes=out_meta.size_bytes,
                )
            )
            if job.requested_by:
                db.add(
                    Notification(
                        user_id=job.requested_by,
                        workspace_id=job.workspace_id,
                        kind="export_completed",
                        title=f"Export ready: {clip.title}",
                        body=f"Rendered {job.resolution} {job.format.upper()} ({out_meta.size_bytes // 1024} KB).",
                        link=f"/editor/?id={clip.id}",
                    )
                )
            await db.commit()
            await ws_manager.publish(
                job.workspace_id,
                "export_progress",
                {
                    "export_id": str(job.id),
                    "clip_id": str(clip.id),
                    "status": "completed",
                    "progress": 100,
                    "output_size_bytes": out_meta.size_bytes,
                },
            )
        except Exception as exc:
            logger.exception("Export render failed for job %s", export_job_id)
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            await db.commit()
            await ws_manager.publish(
                job.workspace_id,
                "export_progress",
                {
                    "export_id": str(job.id),
                    "clip_id": str(clip.id),
                    "status": "failed",
                    "progress": job.progress,
                    "error_message": str(exc),
                },
            )
