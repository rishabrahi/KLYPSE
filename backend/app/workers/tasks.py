"""Celery tasks wrapping async pipelines + scheduled social publishing."""

from __future__ import annotations

import asyncio
import uuid

from app.workers.celery_app import celery_app


@celery_app.task(name="spliceform.analyze_project", bind=True)
def analyze_project_task(
    self,
    project_id: str,
    job_id: str,
    user_id: str | None = None,
    ollama_model: str | None = None,
    ollama_url: str | None = None,
    whisper_model: str | None = None,
    whisper_language: str | None = None,
) -> dict[str, str]:
    from app.services.pipeline_service import run_project_analysis_pipeline

    asyncio.run(
        run_project_analysis_pipeline(
            uuid.UUID(project_id),
            uuid.UUID(job_id),
            uuid.UUID(user_id) if user_id else None,
            ollama_model=ollama_model,
            ollama_url=ollama_url,
            whisper_model=whisper_model,
            whisper_language=whisper_language,
        )
    )
    return {"status": "done", "project_id": project_id, "job_id": job_id}


@celery_app.task(name="spliceform.render_export", bind=True)
def render_export_task(self, export_job_id: str) -> dict[str, str]:
    from app.services.pipeline_service import run_export_render_pipeline

    asyncio.run(run_export_render_pipeline(uuid.UUID(export_job_id)))
    return {"status": "done", "export_job_id": export_job_id}
