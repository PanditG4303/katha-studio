from __future__ import annotations

import uuid
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.database import SessionLocal, utcnow
from app.models import (
    Channel,
    ChannelConnection,
    DialogueLine,
    Episode,
    JobRecord,
    Publication,
    Project,
    ReviewDecision,
    Scene,
    SocialAccount,
    UploadJob,
    Video,
)
from app.services import jobs, production, scheduling


def _channel(client, name: str) -> dict:
    response = client.post(
        "/api/channels",
        json={
            "name": name,
            "description": "A channel used to verify workflow guards.",
            "category": "Storytelling",
            "language": "Hindi",
            "niche": "Folk tales",
            "target_audience": "Families",
            "timezone": "Asia/Kolkata",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _connection(
    db,
    channel_id: int,
    *,
    verified: bool = True,
    preferences: dict | None = None,
) -> ChannelConnection:
    account = SocialAccount(
        provider="youtube",
        account_id=f"guard-{uuid.uuid4().hex[:12]}",
        account_name="Guard test account",
        status="connected",
        token_ref=f"missing-token-{uuid.uuid4().hex[:8]}",
        last_synced_at=utcnow(),
    )
    db.add(account)
    db.flush()
    connection = ChannelConnection(
        channel_id=channel_id,
        platform="youtube",
        connection_key=f"youtube:account:{account.id}",
        account_id=account.id,
        display_name="Guard test destination",
        identity_verified=verified,
        verified_at=utcnow() if verified else None,
        enabled=True,
        visibility="private",
        category="24",
        schedule_preferences=preferences or {},
        status="ready" if verified else "needs_verification",
    )
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return connection


def _video(db, channel_id: int, path: str = "", title: str = "Guard test video", video_type: str = "long_form") -> Video:
    video = Video(
        channel_id=channel_id,
        title=title,
        final_video_path=path,
        video_type=video_type,
        approval_status="pending",
        output_state="READY",
        production_status="AWAITING_REVIEW",
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


def _project(client, channel_id: int, title: str, *, approved: bool = False) -> tuple[int, int]:
    detail = client.get(f"/api/channels/{channel_id}")
    assert detail.status_code == 200, detail.text
    style = next(item for item in detail.json()["styles"] if item["is_default"])
    with SessionLocal() as db:
        project = Project(
            channel_id=channel_id,
            style_id=style["id"],
            title=title,
            slug=f"guard-{uuid.uuid4().hex[:10]}",
            category="Storytelling",
            language="Hindi",
            audience="Families",
            format="long-form",
            aspect_ratio="16:9",
            status="SCRIPT_READY",
            approved_at=utcnow() if approved else None,
        )
        db.add(project)
        db.commit()
        return project.id, style["id"]


def test_next_slot_honours_timezone_window_day_and_interval(client):
    channel = _channel(client, "Scheduling timezone channel")
    with SessionLocal() as db:
        connection = _connection(
            db,
            channel["id"],
            preferences={
                "timezone": "Asia/Kolkata",
                "days": [0],
                "windows": [{"start": "09:00", "end": "10:00"}],
                "minimum_interval_hours": 18,
            },
        )
        video = _video(db, channel["id"])
        row = db.get(Channel, channel["id"])
        after = datetime(2030, 1, 1, tzinfo=timezone.utc)  # A Tuesday.
        slot = scheduling.next_slot(db, video, connection, row, after=after)
        local = slot.astimezone(ZoneInfo("Asia/Kolkata"))
        assert local.weekday() == 0, local
        assert (local.hour, local.minute) == (9, 0), local
        assert slot > after

        db.add(
            Publication(
                video_id=video.id,
                channel_id=channel["id"],
                account_id=connection.account_id,
                platform="youtube",
                status="scheduled",
                scheduled_at=slot.replace(tzinfo=None),
                connection_id=connection.id,
            )
        )
        db.commit()

        following = scheduling.next_slot(db, video, connection, row, after=slot)
        assert following - slot == timedelta(days=7), (slot, following)
        assert following.astimezone(ZoneInfo("Asia/Kolkata")).hour == 9


def test_validate_requested_slot_blocks_past_duplicate_and_tight_spacing(client):
    channel = _channel(client, "Scheduling guard channel")
    with SessionLocal() as db:
        connection = _connection(
            db,
            channel["id"],
            preferences={
                "timezone": "UTC",
                "minimum_interval_hours": 18,
                "shorts_minimum_interval_hours": 8,
            },
        )
        long_video = _video(db, channel["id"], title="Long form")
        slot = (utcnow() + timedelta(days=3)).replace(minute=0, second=0, microsecond=0, tzinfo=timezone.utc)

        assert scheduling.validate_requested_slot(db, long_video, connection, slot) == slot
        with pytest.raises(scheduling.ScheduleError, match="future"):
            scheduling.validate_requested_slot(db, long_video, connection, slot - timedelta(days=5))

        db.add(
            Publication(
                video_id=long_video.id,
                channel_id=channel["id"],
                account_id=connection.account_id,
                platform="youtube",
                status="scheduled",
                scheduled_at=slot.replace(tzinfo=None),
                connection_id=connection.id,
            )
        )
        db.commit()

        with pytest.raises(scheduling.ScheduleError, match="already scheduled"):
            scheduling.validate_requested_slot(db, long_video, connection, slot)
        with pytest.raises(scheduling.ScheduleError, match="18 hours"):
            scheduling.validate_requested_slot(db, long_video, connection, slot + timedelta(hours=2))
        later = slot + timedelta(hours=19)
        assert scheduling.validate_requested_slot(db, long_video, connection, later) == later

        short_video = _video(db, channel["id"], title="Short form", video_type="short")
        assert scheduling.validate_requested_slot(
            db, short_video, connection, slot + timedelta(hours=9)
        ) == slot + timedelta(hours=9)
        with pytest.raises(scheduling.ScheduleError, match="8 hours"):
            scheduling.validate_requested_slot(db, short_video, connection, slot + timedelta(hours=7))


def test_approval_requires_verified_destination_and_records_decision(client, sample_video):
    channel = _channel(client, "Review guard channel")
    with SessionLocal() as db:
        connection = _connection(db, channel["id"], verified=False)
        video = _video(db, channel["id"], str(sample_video), title="Review guard film")
        connection_id = connection.id
        video_id = video.id

    future = (utcnow() + timedelta(days=4)).replace(microsecond=0, tzinfo=timezone.utc)
    payload = {
        "decision": "approve",
        "reviewer": "Test Reviewer",
        "notes": "Looks good.",
        "destinations": [connection_id],
        "scheduled_at": future.isoformat(),
        "confirm": True,
    }
    blocked = client.post(f"/api/production/review/{video_id}/decide", json=payload)
    assert blocked.status_code == 400, blocked.text
    assert "verify" in blocked.json()["detail"].lower()

    with SessionLocal() as db:
        row = db.get(ChannelConnection, connection_id)
        row.identity_verified = True
        row.verified_at = utcnow()
        row.status = "ready"
        db.commit()

    approved = client.post(f"/api/production/review/{video_id}/decide", json=payload)
    assert approved.status_code == 200, approved.text
    result = approved.json()
    assert result["video"]["approval_status"] == "approved"
    assert result["video"]["approved_by"] == "Test Reviewer"
    assert len(result["publications"]) == 1

    with SessionLocal() as db:
        decision = db.query(ReviewDecision).filter(ReviewDecision.video_id == video_id).one()
        assert decision.decision == "approve"
        assert decision.reviewer == "Test Reviewer"
        assert decision.destinations == [connection_id]
        publication = db.query(Publication).filter(Publication.video_id == video_id).one()
        assert publication.connection_id == connection_id
        assert publication.status == "scheduled"
        assert publication.confirmed_at is None
        stored = db.get(Video, video_id)
        assert stored.approval_status == "approved"
        # The upload itself cannot succeed without a real secure token. The
        # failure is preserved instead of being reported as a confirmation.
        job = db.query(UploadJob).filter(UploadJob.video_id == video_id).one()
        assert job.status == "failed"
        assert "token" in (job.error or "").lower()


def test_rejection_records_decision_without_creating_publications(client, sample_video):
    channel = _channel(client, "Rejection guard channel")
    with SessionLocal() as db:
        video = _video(db, channel["id"], str(sample_video), title="Rejected film")
        video_id = video.id

    response = client.post(
        f"/api/production/review/{video_id}/decide",
        json={
            "decision": "reject",
            "reviewer": "Test Reviewer",
            "notes": "The pacing needs work.",
            "destinations": [],
            "confirm": True,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["video"]["approval_status"] == "rejected"
    assert response.json()["publications"] == []

    with SessionLocal() as db:
        assert db.query(Publication).filter(Publication.video_id == video_id).count() == 0
        decision = db.query(ReviewDecision).filter(ReviewDecision.video_id == video_id).one()
        assert decision.decision == "reject"
        assert "pacing" in decision.notes


def test_render_failure_preserves_voice_stage_and_never_completes_validation(client):
    channel = _channel(client, "Render failure channel")
    project_id, _ = _project(client, channel["id"], "Render failure project", approved=True)
    with SessionLocal() as db:
        episode = Episode(project_id=project_id, episode_number=1, title="Part one", status="SCRIPT_READY")
        db.add(episode)
        db.flush()
        db.add(
            Scene(
                episode_id=episode.id,
                scene_number=1,
                heading="A quiet room",
                narration="The lamp flickers once.",
                start_time=0,
                end_time=2,
            )
        )
        db.commit()
        production.set_stage(db, project_id, "VOICE_GENERATION", "completed", progress=100, message="Voice ready.")

    response = client.post(
        "/api/production/render",
        json={"project_id": project_id, "engine": "ffmpeg_storyboard", "confirm": True},
    )
    assert response.status_code == 202, response.text
    job = response.json()["job"]
    assert job["status"] == "failed", job
    assert "narration" in (job.get("error") or "").lower()

    stages = {
        stage["stage"]: stage
        for stage in client.get(f"/api/production/projects/{project_id}/stages").json()["stages"]
    }
    assert stages["VOICE_GENERATION"]["status"] == "completed"
    assert stages["VIDEO_RENDERING"]["status"] == "failed"
    assert stages["VIDEO_RENDERING"]["error"]
    assert stages["VIDEO_VALIDATION"]["status"] != "completed"
    assert stages["AWAITING_APPROVAL"]["status"] != "completed"

    with SessionLocal() as db:
        project = db.get(Project, project_id)
        assert project.status != "AWAITING_REVIEW"
        assert db.query(Video).filter(Video.project_id == project_id).count() == 0


def _write_tone(path: Path, seconds: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * 8000 * seconds)
    return path


def test_shorts_plan_uses_real_narration_timing_and_scene_boundaries(client, tmp_path):
    channel = _channel(client, "Shorts planning channel")
    project_id, _ = _project(client, channel["id"], "Shorts planning project")
    audio = _write_tone(tmp_path / "narration.wav", 20)

    with SessionLocal() as db:
        episode = Episode(project_id=project_id, episode_number=1, title="Part one", status="SCRIPT_READY")
        db.add(episode)
        db.flush()
        for number, text in enumerate(
            [
                "The lantern keeper heard a knock at the door.",
                "A traveller stood in the fog, holding a broken map.",
                "She lit the lantern and walked him home.",
            ],
            start=1,
        ):
            scene = Scene(
                episode_id=episode.id,
                scene_number=number,
                heading=f"Scene {number}",
                narration=text,
                start_time=0,
                end_time=20,
            )
            db.add(scene)
            db.flush()
            db.add(
                DialogueLine(
                    scene_id=scene.id,
                    line_order=1,
                    speaker="Narrator",
                    text=text,
                    audio_path=str(audio),
                    audio_duration=20,
                    audio_status="ready",
                )
            )
        db.commit()
        timeline, missing = production.episode_timeline(db, episode)
        assert not missing
        assert len(timeline) == 3
        starts = {round(item["start"], 3) for item in timeline}
        ends = {round(item["end"], 3) for item in timeline}

    response = client.post("/api/production/shorts/plan", json={"project_id": project_id, "count": 2})
    assert response.status_code == 202, response.text
    job = response.json()["job"]
    assert job["status"] == "completed", job
    result = job.get("result") or {}
    assert result.get("planner") == "local_scene_boundaries"
    shorts = result.get("shorts") or []
    assert shorts, result
    assert all(short["narration"].rstrip().endswith(".") for short in shorts)
    assert all(short["scene_ids"] for short in shorts)
    assert all(round(short["start_time"], 3) in starts for short in shorts)
    assert all(round(short["end_time"], 3) in ends for short in shorts)
    assert all(short["hook"] for short in shorts)
    assert all(short["social_metadata"].get("why_it_stands_alone") for short in shorts)

    listed = client.get(f"/api/production/projects/{project_id}/shorts")
    assert listed.status_code == 200
    assert len(listed.json()["shorts"]) == len(shorts)

    stages = {
        stage["stage"]: stage
        for stage in client.get(f"/api/production/projects/{project_id}/stages").json()["stages"]
    }
    assert stages["ANIMATION_PLANNING"]["status"] == "completed"
    assert stages["ANIMATION_PLANNING"]["result"]["planner"] == "local_scene_boundaries"


def test_restart_marks_interrupted_upload_failed_without_creating_another(client):
    with SessionLocal() as db:
        before = db.query(JobRecord).filter(JobRecord.type == "youtube_upload").count()
        job = JobRecord(
            type="youtube_upload",
            status="running",
            payload={"video_id": 999, "connection_id": 1},
            message="Uploading",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id

    jobs.mark_interrupted_jobs()

    with SessionLocal() as db:
        row = db.get(JobRecord, job_id)
        assert row is not None
        assert row.status == "failed"
        assert "closed before" in (row.error or "")
        assert db.query(JobRecord).filter(JobRecord.type == "youtube_upload").count() == before + 1
