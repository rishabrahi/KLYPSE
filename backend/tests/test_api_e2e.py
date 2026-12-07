"""Comprehensive Pytest + HTTPX suite covering auth, RBAC, media, AI, editor, rendering, live, publishing, analytics."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

SAMPLE_MP4 = Path(__file__).resolve().parents[2] / "klypse" / "public" / "media" / "sample.mp4"


async def _register(client, email: str, password: str = "StrongPass123!", name: str = "Creator One"):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": name},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_health_and_auth_isolation(client):
    h = await client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Unauthenticated access rejected
    unauth = await client.get("/api/v1/workspaces")
    assert unauth.status_code == 401

    # Register two separate users
    u1 = await _register(client, "alice@example.com", name="Alice")
    u2 = await _register(client, "bob@example.com", name="Bob")

    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    ws1_id = u1["user"]["workspaces"][0]["id"]
    ws2_id = u2["user"]["workspaces"][0]["id"]
    assert ws1_id != ws2_id

    # Bob cannot read or mutate Alice's workspace
    forbid = await client.get(f"/api/v1/workspaces/{ws1_id}", headers=h2)
    assert forbid.status_code == 403

    # Alice creates a project; Bob cannot see it
    proj_resp = await client.post(
        "/api/v1/projects",
        headers=h1,
        json={"workspace_id": ws1_id, "title": "Alice Secret Film", "source": "sample"},
    )
    assert proj_resp.status_code == 201
    proj_id = proj_resp.json()["id"]

    bob_proj = await client.get(f"/api/v1/projects/{proj_id}", headers=h2)
    assert bob_proj.status_code == 403

    # Password recovery + reset flow
    forgot = await client.post("/api/v1/auth/forgot-password", json={"email": "alice@example.com"})
    assert forgot.status_code == 200
    tok = forgot.json()["dev_recovery_token"]

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": tok, "new_password": "NewPassword999!"},
    )
    assert reset.status_code == 200

    login_new = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "NewPassword999!"},
    )
    assert login_new.status_code == 200


@pytest.mark.asyncio
async def test_workspace_roles_and_project_duplication(client):
    u1 = await _register(client, "owner@example.com", name="Owner")
    u2 = await _register(client, "viewer@example.com", name="Viewer")
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}
    ws_id = u1["user"]["workspaces"][0]["id"]

    # Invite u2 as viewer
    inv = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=h1,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert inv.status_code == 201

    # Viewer can read workspace, cannot create projects
    assert (await client.get(f"/api/v1/workspaces/{ws_id}", headers=h2)).status_code == 200
    assert (
        await client.post(
            "/api/v1/projects",
            headers=h2,
            json={"workspace_id": ws_id, "title": "Unauthorized", "source": "sample"},
        )
    ).status_code == 403

    # Owner creates & duplicates project
    p = (
        await client.post(
            "/api/v1/projects",
            headers=h1,
            json={"workspace_id": ws_id, "title": "Original", "source": "sample"},
        )
    ).json()
    dup = await client.post(f"/api/v1/projects/{p['id']}/duplicate", headers=h1)
    assert dup.status_code == 201
    assert dup.json()["title"] == "Original (Copy)"


@pytest.mark.asyncio
async def test_media_upload_metadata_reframing_captions_editor_and_real_export(client):
    assert SAMPLE_MP4.exists(), f"Missing sample video at {SAMPLE_MP4}"
    u1 = await _register(client, "editor@example.com", name="Video Editor")
    headers = {"Authorization": f"Bearer {u1['access_token']}"}
    ws_id = u1["user"]["workspaces"][0]["id"]

    # Create project
    p_resp = await client.post(
        "/api/v1/projects",
        headers=headers,
        json={"workspace_id": ws_id, "title": "Sample Upload Test", "source": "upload"},
    )
    assert p_resp.status_code == 201
    project_id = p_resp.json()["id"]

    # Upload real MP4
    with SAMPLE_MP4.open("rb") as f:
        up = await client.post(
            "/api/v1/media/upload",
            headers=headers,
            data={"project_id": project_id},
            files={"file": ("sample.mp4", f, "video/mp4")},
        )
    assert up.status_code == 201, up.text
    asset = up.json()
    assert asset["duration"] > 0
    assert asset["width"] > 0 and asset["height"] > 0

    # Range stream & waveform & storage summary
    stream_resp = await client.get(asset["stream_url"], headers={"Range": "bytes=0-1023"})
    assert stream_resp.status_code == 206
    assert len(stream_resp.content) == 1024

    wf = await client.get(f"/api/v1/media/{asset['id']}/waveform", headers=headers)
    assert wf.status_code == 200
    assert len(wf.json()["peaks"]) == 92

    storage = await client.get(f"/api/v1/storage/summary?workspace_id={ws_id}", headers=headers)
    assert storage.status_code == 200
    assert storage.json()["used_bytes"] > 0

    # Create a clip and persist edits + captions + smart reframe
    clip_resp = await client.post(
        "/api/v1/clips",
        headers=headers,
        json={
            "project_id": project_id,
            "title": "Opening Cut",
            "hook": "Watch this transition.",
            "start": 0.0,
            "end": 1.5,
            "transcript": "Real opening caption text.",
        },
    )
    assert clip_resp.status_code == 201
    clip_id = clip_resp.json()["id"]

    # Save version 1 & version 2, then restore version 1
    ed1 = await client.put(
        f"/api/v1/editor/{clip_id}",
        headers=headers,
        json={
            "title": "Opening Cut V1",
            "start_time": 0.0,
            "end_time": 1.2,
            "aspect_ratio": "9:16",
            "crop_mode": "center",
            "caption_text": "Version one caption",
            "caption_style": {"preset": "dynamic", "enabled": True, "font": "Geist", "size": 28, "weight": 700},
        },
    )
    assert ed1.status_code == 200
    v1_id = ed1.json()["version"]["id"]

    ed2 = await client.put(
        f"/api/v1/editor/{clip_id}",
        headers=headers,
        json={
            "title": "Opening Cut V2",
            "start_time": 0.2,
            "end_time": 1.5,
            "aspect_ratio": "1:1",
            "crop_mode": "fit",
            "caption_text": "Version two caption",
            "caption_style": {"preset": "minimal", "enabled": True, "font": "Georgia", "size": 24, "weight": 500},
        },
    )
    assert ed2.status_code == 200
    assert ed2.json()["version"]["version_number"] == 2

    vers = await client.get(f"/api/v1/editor/{clip_id}/versions", headers=headers)
    assert len(vers.json()["versions"]) == 2

    rest = await client.post(f"/api/v1/editor/{clip_id}/versions/{v1_id}/restore", headers=headers)
    assert rest.status_code == 200
    assert rest.json()["version"]["aspect_ratio"] == "9:16"

    # Smart reframing via OpenCV
    ref = await client.post(
        f"/api/v1/reframing/{clip_id}/analyze",
        headers=headers,
        json={"aspect_ratio": "9:16"},
    )
    assert ref.status_code == 200, ref.text
    assert len(ref.json()["reframing"]["keyframes"]) >= 2

    # Captions CRUD + SRT/VTT export
    cap_put = await client.put(
        f"/api/v1/captions/{clip_id}",
        headers=headers,
        json={
            "enabled": True,
            "segments": [
                {"start_time": 0.0, "end_time": 0.8, "text": "Hello Spliceform"},
                {"start_time": 0.8, "end_time": 1.4, "text": "Real captions work"},
            ],
        },
    )
    assert cap_put.status_code == 200
    srt = await client.get(f"/api/v1/captions/{clip_id}/export?format=srt", headers=headers)
    assert srt.status_code == 200
    assert "Hello Spliceform" in srt.text
    vtt = await client.get(f"/api/v1/captions/{clip_id}/export?format=vtt", headers=headers)
    assert vtt.status_code == 200
    assert "WEBVTT" in vtt.text

    # Trigger real video export & download verified MP4
    exp = await client.post(
        "/api/v1/exports",
        headers=headers,
        json={"clip_id": clip_id, "resolution": "720p", "quality": "medium", "format": "mp4"},
    )
    assert exp.status_code == 201, exp.text
    export_id = exp.json()["id"]

    job_res = await client.get(f"/api/v1/exports/{export_id}", headers=headers)
    assert job_res.status_code == 200
    job_data = job_res.json()
    assert job_data["status"] == "completed", job_data
    assert job_data["output_size_bytes"] > 1000
    assert job_data["download_url"]

    dl = await client.get(job_data["download_url"])
    assert dl.status_code == 200
    assert len(dl.content) == job_data["output_size_bytes"]


@pytest.mark.asyncio
async def test_url_imports_ssrf_live_ai_error_publishing_analytics(client):
    u1 = await _register(client, "pro@example.com", name="Producer")
    headers = {"Authorization": f"Bearer {u1['access_token']}"}
    ws_id = u1["user"]["workspaces"][0]["id"]

    # SSRF blocked
    ssrf = await client.post("/api/v1/imports/validate", headers=headers, json={"url": "http://127.0.0.1:8000/secret"})
    assert ssrf.status_code == 400

    # YouTube URL validation
    yt = await client.post(
        "/api/v1/imports/validate",
        headers=headers,
        json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
    )
    assert yt.status_code == 200
    assert yt.json()["platform"] == "YouTube"
    assert yt.json()["is_direct_media"] is False

    # Live session on watch URL explicitly returns connection_required instead of faking live stream
    live = await client.post(
        "/api/v1/live/sessions",
        headers=headers,
        json={"workspace_id": ws_id, "stream_url": "https://www.twitch.tv/somechannel"},
    )
    assert live.status_code == 201
    assert live.json()["status"] == "connection_required"

    # AI analysis without Ollama running explicitly fails instead of fabricating fake clips
    proj = (
        await client.post(
            "/api/v1/projects",
            headers=headers,
            json={"workspace_id": ws_id, "title": "Sample Analysis", "source": "sample"},
        )
    ).json()

    # Mock transcription so we verify the Ollama-unavailable explicit failure path fast
    from app.services.transcription_service import TranscriptionResult, TranscriptSegmentResult

    fake_tr = TranscriptionResult(
        detected_language="en",
        duration=12.0,
        model_name="tiny",
        full_text="Testing real pipeline error handling when Ollama is down.",
        segments=[
            TranscriptSegmentResult(
                index=0,
                start_time=0.0,
                end_time=5.0,
                text="Testing real pipeline error handling when Ollama is down.",
                words=[],
                confidence=-0.2,
            )
        ],
    )
    with patch("app.services.pipeline_service.transcribe_video", return_value=fake_tr):
        an = await client.post(f"/api/v1/projects/{proj['id']}/analyze", headers=headers)
        assert an.status_code == 200

    st = (await client.get(f"/api/v1/projects/{proj['id']}/status", headers=headers)).json()
    assert st["project_status"] == "failed"
    assert "Ollama" in (st["error_message"] or "")

    # Integrations show credentials_required cleanly when OAuth env keys aren't set
    integ = (await client.get(f"/api/v1/integrations/accounts?workspace_id={ws_id}", headers=headers)).json()
    assert len(integ["platforms"]) == 3
    assert all(p["status"] == "credentials_required" for p in integ["platforms"])

    # Analytics returns real DB totals
    analytics = (await client.get(f"/api/v1/analytics/overview?workspace_id={ws_id}&range=7d", headers=headers)).json()
    assert analytics["totals"]["total_projects"] >= 2
    assert len(analytics["series"]) == 7

    # Notifications endpoint works
    notif = await client.get("/api/v1/notifications", headers=headers)
    assert notif.status_code == 200


@pytest.mark.asyncio
async def test_ai_clip_discovery_pipeline_and_migrations(client, test_app):
    from starlette.testclient import TestClient
    from app.services.llm_service import CandidateProposal, LLMCallResult
    from app.services.transcription_service import TranscriptionResult, TranscriptSegmentResult

    u1 = await _register(client, "aiuser@example.com", name="AI Producer")
    u2 = await _register(client, "intruder@example.com", name="Intruder")
    headers = {"Authorization": f"Bearer {u1['access_token']}"}
    ws_id = u1["user"]["workspaces"][0]["id"]

    proj = (
        await client.post(
            "/api/v1/projects",
            headers=headers,
            json={"workspace_id": ws_id, "title": "Full AI Pipeline", "source": "sample"},
        )
    ).json()

    fake_tr = TranscriptionResult(
        detected_language="en",
        duration=48.0,
        model_name="base",
        full_text="Opening hook sentence about leaving the road behind. Second insight about noticing details.",
        segments=[
            TranscriptSegmentResult(
                index=0,
                start_time=0.5,
                end_time=10.5,
                text="Opening hook sentence about leaving the road behind.",
                words=[{"word": "Opening", "start": 0.5, "end": 1.0, "probability": 0.99}],
                confidence=-0.1,
            ),
            TranscriptSegmentResult(
                index=1,
                start_time=12.0,
                end_time=24.0,
                text="Second insight about noticing details.",
                words=[{"word": "Second", "start": 12.0, "end": 12.5, "probability": 0.98}],
                confidence=-0.1,
            ),
        ],
    )
    fake_llm = LLMCallResult(
        candidates=[
            CandidateProposal(
                title="Leaving the road behind",
                hook="What happens when everything goes quiet?",
                description="Strong opening story beat.",
                category="Story",
                start_time=0.5,
                end_time=10.5,
                highlight_score=94.0,
                selection_reason="Strong narrative opening aligned to scene transition.",
                transcript_text="Opening hook sentence about leaving the road behind.",
            )
        ],
        provider="Ollama",
        model="llama3.2",
        prompt_tokens=120,
        completion_tokens=45,
        duration_ms=420,
    )

    with (
        patch("app.services.pipeline_service.transcribe_video", return_value=fake_tr),
        patch("app.services.pipeline_service.discover_clips_with_ollama", new=AsyncMock(return_value=fake_llm)),
    ):
        res = await client.post(f"/api/v1/projects/{proj['id']}/analyze", headers=headers)
        assert res.status_code == 200

    st = (await client.get(f"/api/v1/projects/{proj['id']}/status", headers=headers)).json()
    assert st["project_status"] == "ready"

    tr = (await client.get(f"/api/v1/transcription/{proj['id']}", headers=headers)).json()
    assert tr["transcript"]["detected_language"] == "en"
    assert len(tr["segments"]) == 2

    clips = (await client.get(f"/api/v1/clips?workspace_id={ws_id}&project_id={proj['id']}", headers=headers)).json()
    assert len(clips["clips"]) == 1
    assert clips["clips"][0]["title"] == "Leaving the road behind"

    usage = (await client.get(f"/api/v1/ai/usage?workspace_id={ws_id}", headers=headers)).json()
    assert usage["total_requests"] >= 1

    # Verify WebSocket authentication rejects unauthorized user and accepts workspace member
    with TestClient(test_app) as sync_client:
        with sync_client.websocket_connect(f"/api/v1/ws?token={u1['access_token']}&workspace_id={ws_id}") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "connected"
            ws.send_text("ping")
            assert ws.receive_json()["type"] == "pong"

        with pytest.raises(Exception):
            with sync_client.websocket_connect(f"/api/v1/ws?token={u2['access_token']}&workspace_id={ws_id}"):
                pass

    # Verify SQL migrations include RLS policies
    migrations_dir = Path(__file__).resolve().parents[1] / "migrations"
    sql_001 = (migrations_dir / "001_initial_schema.sql").read_text(encoding="utf-8")
    sql_002 = (migrations_dir / "002_rls_policies.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS public.workspaces" in sql_001
    assert "ENABLE ROW LEVEL SECURITY" in sql_002
    assert "public.is_workspace_member" in sql_002
