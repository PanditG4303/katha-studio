from __future__ import annotations

import json
import uuid
import wave
from datetime import timedelta
from pathlib import Path

import pytest

from app.database import SessionLocal, utcnow
from app.models import (
    ChannelConnection,
    DialogueLine,
    Episode,
    MusicTrack,
    Project,
    Scene,
    Video,
)

PLAYBOOK_FILES = {
    "CHANNEL_PROFILE.json",
    "CONTENT_STYLE_GUIDE.md",
    "VISUAL_STYLE_GUIDE.md",
    "AUDIO_STYLE_GUIDE.md",
    "CONTENT_FORMATS.json",
    "REFERENCE_ANALYSIS.md",
    "BRAND_GUIDELINES.md",
    "PROMPT_TEMPLATES.md",
    "PUBLISHING_DEFAULTS.json",
}


def _channel(client, name: str | None = None, **overrides) -> dict:
    payload = {
        "name": name or f"Music onboarding {uuid.uuid4().hex[:8]}",
        "description": "An original storytelling channel used by the automated test suite.",
        "category": "Storytelling",
        "language": "Hindi",
        "niche": "Folk tales",
        "target_audience": "Families",
        "brand_voice": "Warm, cinematic and intimate",
        "animation_style": "Painterly 2D animation with a muted earth palette.",
        "music_preferences": "Warm acoustic strings and tabla under narration.",
        "timezone": "Asia/Kolkata",
        **overrides,
    }
    response = client.post("/api/channels", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _video(db, channel_id: int, path: str, title: str = "Test video", **extra) -> Video:
    video = Video(
        channel_id=channel_id,
        title=title,
        final_video_path=path,
        production_status="AWAITING_REVIEW",
        approval_status="pending",
        output_state="READY",
        **extra,
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


def _connection(db, channel_id: int, platform: str = "instagram", name: str = "Test destination") -> ChannelConnection:
    connection = ChannelConnection(
        channel_id=channel_id,
        platform=platform,
        connection_key=f"{platform}:test:{uuid.uuid4().hex}",
        display_name=name,
        identity_verified=True,
        verified_at=utcnow(),
        enabled=True,
        status="ready",
        schedule_preferences={
            "minimum_lead_minutes": 0,
            "minimum_interval_hours": 0,
            "days": [0, 1, 2, 3, 4, 5, 6],
            "windows": [{"start": "00:00", "end": "23:59"}],
        },
    )
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return connection


def _project(db, channel_id: int, style_id: int | None = None, title: str = "Test production") -> Project:
    project = Project(
        channel_id=channel_id,
        style_id=style_id,
        title=title,
        slug=f"music-onboarding-{uuid.uuid4().hex[:10]}",
        category="Storytelling",
        language="Hindi",
        audience="Families",
        format="long-form",
        aspect_ratio="16:9",
        status="SCRIPT_READY",
        opening_hook="The original hook must never be rewritten by a playbook edit.",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _wav(path: Path, seconds: float = 1.0) -> Path:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        frames = int(16000 * seconds)
        handle.writeframes(b"\x00\x00" * frames)
    return path


# --------------------------------------------------------------------------- music discovery


def test_music_provider_catalog_and_native_tabs_are_honest(client):
    response = client.get("/api/music/providers")
    assert response.status_code == 200, response.text
    payload = response.json()
    providers = {item["provider"]: item for item in payload["providers"]}
    assert {"openverse", "jamendo", "youtube_audio_library", "instagram_audio", "meta_sound_collection"} <= set(providers)
    assert providers["openverse"]["search_available"] is True
    assert providers["openverse"]["configured"] is True
    for key in ("youtube_audio_library", "instagram_audio", "meta_sound_collection"):
        assert providers[key]["native_only"] is True
        assert providers[key]["search"] is False
        assert providers[key]["search_available"] is False
    tabs = {item["key"]: item for item in payload["tabs"]}
    assert set(tabs) == {
        "for_you",
        "trending",
        "instagram",
        "youtube",
        "sound_collection",
        "original",
        "library",
        "favorites",
    }
    assert tabs["instagram"]["available"] is True
    assert tabs["instagram"]["native"] is True
    assert tabs["trending"]["available"] == any(item["trending_available"] for item in providers.values())

    instagram = client.get("/api/music/discover", params={"tab": "instagram", "destination": "instagram"})
    assert instagram.status_code == 200, instagram.text
    body = instagram.json()
    assert body["items"] == []
    assert body["guidance"]["title"] == "Finish music selection inside Instagram"
    assert body["guidance"]["never_substitute"] is True
    assert "never downloads" in body["guidance"]["body"].lower()

    youtube = client.get("/api/music/discover", params={"tab": "youtube", "destination": "youtube"})
    assert youtube.status_code == 200, youtube.text
    assert youtube.json()["items"] == []
    assert "Data API upload cannot attach" in youtube.json()["guidance"]["body"]


def test_native_handoff_destination_isolation_and_replacement_guard(client, sample_video):
    channel = _channel(client, "Destination isolation")
    with SessionLocal() as db:
        video = _video(db, channel["id"], str(sample_video), "Destination video")

    native = client.post(
        "/api/music/selections",
        json={
            "destination": "instagram",
            "provider": "instagram_audio",
            "provider_track_id": "instagram-native-track",
            "title": "A track chosen inside Instagram",
            "video_id": video.id,
            "channel_id": channel["id"],
            "method": "native",
        },
    )
    assert native.status_code == 201, native.text
    native_body = native.json()
    assert native_body["method"] == "native"
    assert native_body["status"] == "native_selection_required"
    assert native_body["metadata"]["state"] == "native_app_selection"
    assert native_body["handoff"]["required"] is True
    assert native_body["handoff"]["title"] == "Finish music selection inside Instagram"
    assert native_body["handoff"]["track_title"] == "A track chosen inside Instagram"

    confirmed = client.post(
        f"/api/music/selections/{native_body['id']}/native",
        json={"native_audio_id": "ig-audio-123", "confirmed": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["native_audio_id"] == "ig-audio-123"

    local = client.post(
        "/api/music/selections",
        json={
            "destination": "local",
            "provider": "instagram_audio",
            "provider_track_id": "instagram-native-track",
            "title": "Must not be silently reused locally",
            "video_id": video.id,
            "channel_id": channel["id"],
        },
    )
    assert local.status_code == 201, local.text
    assert local.json()["destination"] == "local"

    duplicate = client.post(
        "/api/music/selections",
        json={
            "destination": "local",
            "provider": "instagram_audio",
            "provider_track_id": "another-track",
            "title": "A second local pick",
            "video_id": video.id,
            "channel_id": channel["id"],
        },
    )
    assert duplicate.status_code == 400, duplicate.text
    assert "Confirm replacement" in duplicate.json()["detail"]

    replaced = client.post(
        "/api/music/selections",
        json={
            "destination": "local",
            "provider": "instagram_audio",
            "provider_track_id": "another-track",
            "title": "A second local pick",
            "video_id": video.id,
            "channel_id": channel["id"],
            "replace": True,
        },
    )
    assert replaced.status_code == 201, replaced.text

    selections = client.get("/api/music/selections", params={"video_id": video.id})
    assert selections.status_code == 200, selections.text
    rows = selections.json()["selections"]
    assert {row["destination"] for row in rows} == {"instagram", "local"}
    instagram_row = next(row for row in rows if row["destination"] == "instagram")
    assert instagram_row["track_title"] == "A track chosen inside Instagram"
    assert instagram_row["handoff"]["required"] is True
    assert all(row["track_title"] != "A track chosen inside Instagram" for row in rows if row["destination"] == "local")


def test_favourites_and_recent_are_real_local_records(client):
    suffix = uuid.uuid4().hex[:8]
    favorite = client.post(
        "/api/music/favorites",
        json={
            "provider": "openverse",
            "provider_track_id": f"favorite-{suffix}",
            "title": "Openly licensed favourite",
            "artist": "Test composer",
            "duration": 90,
            "license": "cc0",
        },
    )
    assert favorite.status_code == 200, favorite.text
    assert favorite.json()["favorite"] is True

    listed = client.get("/api/music/favorites")
    assert listed.status_code == 200, listed.text
    assert any(item["provider_track_id"] == f"favorite-{suffix}" for item in listed.json()["favorites"])

    discover = client.get("/api/music/discover", params={"tab": "favorites"})
    assert discover.status_code == 200, discover.text
    assert any(item["provider_track_id"] == f"favorite-{suffix}" for item in discover.json()["items"])

    removed = client.post(
        "/api/music/favorites",
        json={"provider": "openverse", "provider_track_id": f"favorite-{suffix}", "remove": True},
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["favorite"] is False
    remaining = client.get("/api/music/favorites").json()["favorites"]
    assert all(item["provider_track_id"] != f"favorite-{suffix}" for item in remaining)

    recent = client.get("/api/music/recent", params={"destination": "local"})
    assert recent.status_code == 200, recent.text
    assert isinstance(recent.json()["items"], list)


def test_original_audio_from_narration_and_existing_video(client, sample_video, tmp_path):
    channel = _channel(client, "Original audio channel")
    style = client.get(f"/api/channels/{channel['id']}").json()["styles"][0]
    narration_path = _wav(tmp_path / "narration.wav", 1.0)

    with SessionLocal() as db:
        project = _project(db, channel["id"], style["id"], "Narration production")
        episode = Episode(project_id=project.id, episode_number=1, title="Part one", status="SCRIPT_READY")
        db.add(episode)
        db.flush()
        scene = Scene(
            episode_id=episode.id,
            scene_number=1,
            heading="A quiet room",
            narration="The lamp flickers once.",
            start_time=0,
            end_time=1,
        )
        db.add(scene)
        db.flush()
        line = DialogueLine(
            scene_id=scene.id,
            line_order=1,
            speaker="Narrator",
            text="The lamp flickers once.",
            audio_path=str(narration_path),
            audio_duration=1.0,
            audio_status="ready",
        )
        db.add(line)
        db.commit()
        db.refresh(line)
        video = _video(db, channel["id"], str(sample_video), "Existing video audio")

    narration = client.post(
        "/api/music/selections",
        json={
            "destination": "local",
            "provider": "original_audio",
            "provider_track_id": f"line:{line.id}",
            "project_id": project.id,
            "channel_id": channel["id"],
            "volume": 0.35,
            "fade_in": 0.2,
            "fade_out": 0.2,
            "ducking": True,
        },
    )
    assert narration.status_code == 201, narration.text
    narration_body = narration.json()
    assert narration_body["provider"] == "original_audio"
    assert narration_body["dialogue_line_id"] == line.id
    assert narration_body["method"] == "embed"
    assert narration_body["status"] == "ready"
    assert narration_body["metadata"]["state"] == "original_audio"
    assert narration_body["metadata"]["original_audio_kind"] == "voice"

    updated = client.patch(
        f"/api/music/selections/{narration_body['id']}",
        json={"volume": 0.4, "fade_out": 0.3, "ducking": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["volume"] == 0.4
    assert updated.json()["ducking"] is False

    narration_render = client.post(
        f"/api/music/selections/{narration_body['id']}/render",
        json={"seconds": 5},
    )
    assert narration_render.status_code == 200, narration_render.text
    assert Path(narration_render.json()["path"]).is_file()

    video_audio = client.post(
        "/api/music/selections",
        json={
            "destination": "local",
            "provider": "original_audio",
            "provider_track_id": f"video:{video.id}",
            "video_id": video.id,
            "channel_id": channel["id"],
            "volume": 0.25,
        },
    )
    assert video_audio.status_code == 201, video_audio.text
    video_body = video_audio.json()
    assert video_body["metadata"]["original_audio_kind"] == "video_audio"
    assert video_body["metadata"]["source_video_id"] == video.id
    assert video_body["duration"] > 0

    preview = client.post(
        f"/api/music/selections/{video_body['id']}/preview",
        json={"video_id": video.id, "seconds": 5},
    )
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    assert preview_body["mode"] == "video"
    assert Path(preview_body["path"]).is_file()
    media = client.get(f"/api/media/music-preview/{video_body['id']}")
    assert media.status_code == 200
    assert len(media.content) > 0


# --------------------------------------------------------------------------- onboarding and playbook


def test_onboarding_extract_playbook_files_scopes_templates_and_defaults(client):
    extracted = client.post(
        "/api/channels/onboarding/extract",
        json={
            "text": (
                "I want a Hindi storytelling channel called The Lantern Library. "
                "It retells Indian folk tales for families with painterly animation, "
                "16:9 episodes and 9:16 reels."
            ),
            "use_ai": False,
        },
    )
    assert extracted.status_code == 200, extracted.text
    identity = extracted.json()
    assert identity["source"] == "heuristic"
    assert identity["name"].startswith("The Lantern Library")
    assert "long_form_16x9" in identity["content_formats"]
    assert "reels_9x16" in identity["content_formats"]

    channel = _channel(
        client,
        "The Lantern Library Test",
        description="Original Indian folk tales for families.",
        content_formats=["long_form_16x9", "reels_9x16"],
        preferred_formats=["16:9 long-form", "9:16 reel"],
    )
    references = client.post(
        f"/api/channels/{channel['id']}/references",
        json={"notes": "Painterly texture, slow camera, warm narrator, restrained sound design."},
    )
    assert references.status_code == 201, references.text
    assert len(references.json()["references"]) == 1
    reference_id = references.json()["references"][0]["id"]
    listed = client.get(f"/api/channels/{channel['id']}/references")
    assert listed.status_code == 200, listed.text
    assert listed.json()["references"][0]["status"] == "ready"

    generated = client.post(
        f"/api/channels/{channel['id']}/playbook/generate",
        json={"use_ai": False},
    )
    assert generated.status_code == 201, generated.text
    playbook = generated.json()["playbook"]
    files = generated.json()["files"]
    assert set(files) == PLAYBOOK_FILES
    assert playbook["version"] == 1
    assert playbook["source"] == "local"
    files_path = Path(playbook["files_path"])
    assert files_path.is_dir()
    for name in PLAYBOOK_FILES:
        assert files[name].strip()
        assert (files_path / name).is_file()
    profile = json.loads(files["CHANNEL_PROFILE.json"])
    assert profile["name"] == "The Lantern Library Test"
    assert profile["content_formats"] == ["long_form_16x9", "reels_9x16"]
    formats = json.loads(files["CONTENT_FORMATS.json"])
    assert formats["long_form_16x9"]["target_duration_seconds"] == 480
    assert "Instagram" in files["PUBLISHING_DEFAULTS.json"]

    state = client.get(f"/api/channels/{channel['id']}/onboarding")
    assert state.status_code == 200, state.text
    steps = {step["key"]: step for step in state.json()["steps"]}
    assert steps["playbook"]["done"] is True
    assert steps["templates"]["done"] is False
    assert state.json()["status"] == "playbook_ready"

    unconfirmed = client.patch(
        f"/api/channels/{channel['id']}/playbook",
        json={"files": {"CONTENT_STYLE_GUIDE.md": "# Edited guide\n"}, "scope": "new_only"},
    )
    assert unconfirmed.status_code == 400, unconfirmed.text
    assert "Confirm" in unconfirmed.json()["detail"]

    with SessionLocal() as db:
        style = client.get(f"/api/channels/{channel['id']}").json()["styles"][0]
        project = _project(db, channel["id"], style["id"], "Existing production")
        project_id = project.id

    missing_projects = client.patch(
        f"/api/channels/{channel['id']}/playbook",
        json={
            "files": {"CONTENT_STYLE_GUIDE.md": "# Edited guide\n"},
            "scope": "selected",
            "confirm": True,
        },
    )
    assert missing_projects.status_code == 400, missing_projects.text
    assert "at least one existing production" in missing_projects.json()["detail"]

    edited_guide = "# Content Style Guide\n\nEdited by the channel owner.\n"
    scoped = client.patch(
        f"/api/channels/{channel['id']}/playbook",
        json={
            "files": {"CONTENT_STYLE_GUIDE.md": edited_guide},
            "scope": "selected",
            "project_ids": [project_id],
            "confirm": True,
        },
    )
    assert scoped.status_code == 200, scoped.text
    assert scoped.json()["files"]["CONTENT_STYLE_GUIDE.md"] == edited_guide
    assert (files_path / "CONTENT_STYLE_GUIDE.md").read_text(encoding="utf-8") == edited_guide

    with SessionLocal() as db:
        stored_project = db.get(Project, project_id)
        assert stored_project.playbook_id == playbook["id"]
        assert stored_project.production_overrides["playbook_update"]["version"] == 1
        assert stored_project.opening_hook == "The original hook must never be rewritten by a playbook edit."

    templates = client.post(
        f"/api/channels/{channel['id']}/templates/generate",
        json={"formats": ["long_form_16x9", "reels_9x16"], "regenerate": True},
    )
    assert templates.status_code == 201, templates.text
    template_rows = templates.json()["templates"]
    assert {row["format_key"] for row in template_rows} == {"long_form_16x9", "reels_9x16"}
    for row in template_rows:
        data = row["data"]
        assert data["target_duration_seconds"] > 0
        assert data["scene_count"] > 0
        assert data["pipeline"]
        assert data["script"]["beats"]
        assert data["audio"]["ducking"] is True
        assert data["music"]["policy"].startswith("Destination-specific")
        assert data["checklist"]
        assert row["active"] is True
        assert row["version"] == 1
    long_form = next(row for row in template_rows if row["format_key"] == "long_form_16x9")

    renamed = client.patch(
        f"/api/channels/{channel['id']}/templates/{long_form['id']}",
        json={"name": "Lantern long-form template", "data": {**long_form["data"], "scene_count": 9}},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "Lantern long-form template"
    assert renamed.json()["data"]["scene_count"] == 9

    regenerated = client.post(
        f"/api/channels/{channel['id']}/templates/generate",
        json={"formats": ["long_form_16x9"], "regenerate": True},
    )
    assert regenerated.status_code == 201, regenerated.text
    regenerated_long = regenerated.json()["templates"][0]
    assert regenerated_long["version"] == 2
    assert regenerated_long["active"] is True
    old = client.get(f"/api/channels/{channel['id']}/templates").json()["templates"]
    old_long = next(row for row in old if row["id"] == long_form["id"])
    assert old_long["active"] is False

    defaults = client.get(
        f"/api/channels/{channel['id']}/production-defaults",
        params={"format": "reels_9x16"},
    )
    assert defaults.status_code == 200, defaults.text
    default_body = defaults.json()
    assert default_body["format_key"] == "reels_9x16"
    assert default_body["playbook_version"] == 1
    assert default_body["template_version"] == 1
    assert isinstance(default_body["voice"]["narrator_voice"], str)
    assert default_body["music"]["policy"].startswith("Music choices are destination-specific")
    assert any("Per-production overrides do not mutate" in note for note in default_body["notes"])

    with SessionLocal() as db:
        stored_project = db.get(Project, project_id)
        stored_project.content_format = "reels_9x16"
        stored_project.production_overrides = {
            **(stored_project.production_overrides or {}),
            "music": {"volume": 0.41},
        }
        db.commit()
    project_defaults = client.get(
        f"/api/channels/{channel['id']}/production-defaults",
        params={"project_id": project_id},
    )
    assert project_defaults.status_code == 200, project_defaults.text
    assert project_defaults.json()["format_key"] == "reels_9x16"
    assert project_defaults.json()["overrides"]["music"]["volume"] == 0.41
    unchanged = client.get(f"/api/channels/{channel['id']}/playbook")
    assert unchanged.json()["files"]["CONTENT_STYLE_GUIDE.md"] == edited_guide

    deleted = client.delete(f"/api/channels/{channel['id']}/references/{reference_id}")
    assert deleted.status_code == 400
    removed = client.delete(f"/api/channels/{channel['id']}/references/{reference_id}?confirm=true")
    assert removed.status_code == 200, removed.text

    finalized = client.post(f"/api/channels/{channel['id']}/onboarding/finalize")
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["status"] == "ready"
    assert finalized.json()["playbook"]["version"] == 1
    assert finalized.json()["templates"]
    assert finalized.json()["defaults"]["format_key"] in {"long_form_16x9", "reels_9x16"}

    preview = client.get(f"/api/channels/{channel['id']}/onboarding/preview")
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    assert preview_body["channel"]["onboarding_status"] == "ready"
    assert set(preview_body["files"]) == PLAYBOOK_FILES
    assert preview_body["templates"]
    assert preview_body["defaults"]["playbook_version"] == 1
    assert isinstance(preview_body["warnings"], list)


# --------------------------------------------------------------------------- publishing music


def test_review_approval_records_destination_music_and_licence_gate(client, sample_video):
    channel = _channel(client, "Publishing music channel")
    with SessionLocal() as db:
        video = _video(db, channel["id"], str(sample_video), "Instagram music video")
        connection = _connection(db, channel["id"], "instagram", "Instagram destination")

    native = client.post(
        "/api/music/selections",
        json={
            "destination": "instagram",
            "provider": "instagram_audio",
            "provider_track_id": "instagram-native-publishing",
            "title": "Native Instagram choice",
            "video_id": video.id,
            "channel_id": channel["id"],
            "method": "native",
        },
    )
    assert native.status_code == 201, native.text

    queue = client.get("/api/production/review/queue", params={"channel_id": channel["id"]})
    assert queue.status_code == 200, queue.text
    queue_item = next(item for item in queue.json()["items"] if item["id"] == video.id)
    destination = next(item for item in queue_item["validation"]["destinations"] if item["id"] == connection.id)
    assert destination["music"]["method"] == "native"
    assert destination["music"]["status"] == "native_selection_required"
    assert destination["music"]["handoff"]["required"] is True

    approved = client.post(
        f"/api/production/review/{video.id}/decide",
        json={
            "decision": "approve",
            "confirm": True,
            "destinations": [connection.id],
            "reviewer": "Automated test",
        },
    )
    assert approved.status_code == 200, approved.text
    publications = approved.json()["publications"]
    assert len(publications) == 1
    publication = publications[0]
    assert publication["platform"] == "instagram"
    assert publication["music_method"] == "native"
    assert publication["music_status"] == "native_selection_required"
    assert "Instagram" in publication["music_note"]
    assert publication["music_selection_id"] == native.json()["id"]

    licence_channel = _channel(client, "Licence gate channel")
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        licence_video = _video(db, licence_channel["id"], str(sample_video), "Licence gate video")
        licence_connection = _connection(db, licence_channel["id"], "instagram", "Licence destination")
        track = MusicTrack(
            provider="openverse",
            provider_track_id=f"licence-track-{suffix}",
            title="Unverified licence track",
            artist="Test composer",
            duration=90,
            license="cc-by-nc",
            commercial_use=False,
            embed_allowed=True,
            download_allowed=False,
            native_only=False,
        )
        db.add(track)
        db.commit()
        db.refresh(track)
        track_id = track.id

    licence_selection = client.post(
        "/api/music/selections",
        json={
            "destination": "instagram",
            "track_db_id": track_id,
            "video_id": licence_video.id,
            "channel_id": licence_channel["id"],
            "method": "embed",
        },
    )
    assert licence_selection.status_code == 201, licence_selection.text
    assert licence_selection.json()["status"] == "needs_review"
    assert licence_selection.json()["metadata"]["state"] == "licence_check"

    blocked = client.post(
        f"/api/production/review/{licence_video.id}/decide",
        json={
            "decision": "approve",
            "confirm": True,
            "destinations": [licence_connection.id],
            "reviewer": "Automated test",
        },
    )
    assert blocked.status_code == 400, blocked.text
    assert "licence" in blocked.json()["detail"].lower()
    with SessionLocal() as db:
        from app.models import Publication

        assert db.query(Publication).filter(Publication.video_id == licence_video.id).count() == 0

    cleared = client.post(
        f"/api/production/review/{licence_video.id}/decide",
        json={
            "decision": "approve",
            "confirm": True,
            "confirm_music_rights": True,
            "destinations": [licence_connection.id],
            "reviewer": "Automated test",
        },
    )
    assert cleared.status_code == 200, cleared.text
    cleared_publication = cleared.json()["publications"][0]
    assert cleared_publication["music_method"] == "embed"
    assert cleared_publication["music_status"] == "needs_review"
