from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FFMPEG = ROOT / "node_modules" / "ffmpeg-static" / "ffmpeg.exe"


def _channel(client, name: str = "Workflow channel") -> dict:
    response = client.post(
        "/api/channels",
        json={
            "name": name,
            "description": "A test channel for the workflow upgrade.",
            "category": "Storytelling",
            "language": "Hindi",
            "niche": "Folk tales",
            "target_audience": "Families",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_default_style_maps_existing_channel_and_second_style_is_separate(client):
    channel = _channel(client, "Style channel")
    detail = client.get(f"/api/channels/{channel['id']}")
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert len(data["styles"]) >= 1
    default = next(style for style in data["styles"] if style["is_default"])
    assert Path(default["workspace_path"]).exists()
    assert Path(default["output_path"]).exists()
    for folder in ["Shorts", "Long_Form", "READY", "REVIEWED", "SCHEDULED", "PUBLISHED", "FAILED"]:
        assert (Path(default["output_path"]) / folder).exists(), folder

    created = client.post(
        f"/api/channels/{channel['id']}/styles",
        json={
            "name": "Night tales",
            "description": "A second independent style.",
            "aspect_ratio": "9:16",
            "resolution": "1080x1920",
            "fps": 24,
            "visual_guide": "Moonlit indigo and warm lantern light.",
        },
    )
    assert created.status_code == 201, created.text
    second = created.json()
    assert second["id"] != default["id"]
    assert second["workspace_path"] != default["workspace_path"]
    assert second["output_path"] != default["output_path"]
    assert Path(second["workspace_path"]).exists()
    assert (Path(second["workspace_path"]) / "CHARACTER_BIBLE.md").exists()
    assert (Path(second["workspace_path"]) / "STYLE_PROFILE.json").exists()

    styles = client.get(f"/api/channels/{channel['id']}/styles")
    assert styles.status_code == 200
    assert len(styles.json()["styles"]) >= 2


def test_reference_text_analysis_creates_editable_brief(client):
    channel = _channel(client, "Reference channel")
    response = client.post(
        "/api/references/analyze",
        json={
            "channel_id": channel["id"],
            "name": "Monsoon reference",
            "objective": "A short original story about a child waiting for the monsoon.",
            "notes": "Warm lamplight, wet streets, quiet pacing, no dialogue in the reference.",
            "demo": False,
        },
    )
    assert response.status_code == 202, response.text
    payload = response.json()
    analysis = payload["analysis"]
    assert analysis["project_id"]
    assert analysis["status"] in {"completed", "partial"}, analysis
    assert analysis["brief"]
    assert analysis["brief"].get("must_avoid")
    assert "copy" in json.dumps(analysis["brief"]).lower()

    detail = client.get(f"/api/references/{analysis['id']}")
    assert detail.status_code == 200
    assert detail.json()["project"]["id"] == analysis["project_id"]

    edited = client.patch(
        f"/api/references/{analysis['id']}/brief",
        json={"title": "The First Rain", "tone": "Gentle and hopeful"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["brief"]["title"] == "The First Rain"


def test_channel_connection_safeguards(client):
    channel = _channel(client, "Connection channel")
    missing_youtube = client.post(
        f"/api/channels/{channel['id']}/connections",
        json={"platform": "youtube"},
    )
    assert missing_youtube.status_code == 400
    missing_instagram = client.post(
        f"/api/channels/{channel['id']}/connections",
        json={"platform": "instagram"},
    )
    assert missing_instagram.status_code == 400
    destinations = client.get(f"/api/channels/{channel['id']}/destinations")
    assert destinations.status_code == 200
    assert "security_note" in destinations.json()


def test_unapproved_video_cannot_be_uploaded(client, state):
    from app.database import SessionLocal
    from app.models import SocialAccount

    if not state.get("video_id"):
        pytest.skip("Import flow did not produce a video.")
    with SessionLocal() as db:
        account = SocialAccount(
            provider="youtube",
            account_id="test-account",
            account_name="Test channel",
            status="connected",
            token_ref="missing",
        )
        db.add(account)
        db.commit()
        account_id = account.id
    response = client.post(
        "/api/publishing/uploads",
        json={
            "video_id": state["video_id"],
            "account_id": account_id,
            "title": "Should not upload",
            "confirm": True,
        },
    )
    assert response.status_code == 400
    assert "approved" in response.json()["detail"].lower()


def test_real_ffmpeg_storyboard_render_and_review(client, tmp_path):
    if not FFMPEG.exists():
        pytest.skip("ffmpeg-static is not installed.")
    channel = _channel(client, "Render channel")
    style = client.get(f"/api/channels/{channel['id']}").json()["styles"][0]
    client.patch(
        f"/api/channels/{channel['id']}/styles/{style['id']}",
        json={"resolution": "320x180", "fps": 12, "aspect_ratio": "16:9"},
    )
    from app.database import SessionLocal
    from app.models import DialogueLine, Episode, Project, Scene

    audio = tmp_path / "render-line.wav"
    if not audio.exists():
        result = subprocess.run(
            [
                str(FFMPEG),
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=330:duration=2",
                "-c:a",
                "pcm_s16le",
                str(audio),
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            pytest.skip(f"Could not create test audio: {result.stderr[-300:]}")
    with SessionLocal() as db:
        project = Project(
            channel_id=channel["id"],
            style_id=style["id"],
            title="Render test",
            slug="render-test",
            category="Storytelling",
            language="Hindi",
            audience="Families",
            format="long-form",
            aspect_ratio="16:9",
            status="SCRIPT_READY",
        )
        db.add(project)
        db.flush()
        episode = Episode(project_id=project.id, episode_number=1, title="Part one", status="SCRIPT_READY")
        db.add(episode)
        db.flush()
        scene = Scene(
            episode_id=episode.id,
            scene_number=1,
            heading="A quiet room",
            narration="The lamp flickers once.",
            start_time=0,
            end_time=2,
        )
        db.add(scene)
        db.flush()
        db.add(
            DialogueLine(
                scene_id=scene.id,
                line_order=1,
                speaker="Narrator",
                text="The lamp flickers once.",
                audio_path=str(audio),
                audio_duration=2,
                audio_status="ready",
            )
        )
        db.commit()
        project_id = project.id

    approved = client.post(f"/api/projects/{project_id}/approve", json={"approved": True})
    assert approved.status_code == 200, approved.text

    rendered = client.post(
        "/api/production/render",
        json={"project_id": project_id, "engine": "ffmpeg_storyboard", "confirm": True},
    )
    assert rendered.status_code == 202, rendered.text
    job = rendered.json()["job"]
    assert job["status"] == "completed", job
    videos = client.get(f"/api/videos?project_id={project_id}").json()["videos"]
    assert videos, "The render was not imported."
    video = next(item for item in videos if item["final_video_path"])
    assert Path(video["final_video_path"]).exists()
    assert video["duration"] > 0
    assert video["approval_status"] == "pending"
    queue = client.get(f"/api/production/review/queue?channel_id={channel['id']}")
    assert queue.status_code == 200
    assert any(item["id"] == video["id"] for item in queue.json()["items"])
    stages = client.get(f"/api/production/projects/{project_id}/stages").json()["stages"]
    assert any(stage["stage"] == "VIDEO_VALIDATION" and stage["status"] == "completed" for stage in stages)
