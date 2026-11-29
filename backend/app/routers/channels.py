from __future__ import annotations

import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Channel,
    ChannelConnection,
    ChannelPlaybook,
    ChannelStyle,
    ContentTemplate,
    Project,
    ReferenceStyle,
    VoiceProfile,
)
from ..schemas import ChannelCreate, ChannelUpdate, ConnectionCreate, ConnectionUpdate, StyleCreate, StyleUpdate
from ..serializers import (
    channel_dict,
    channel_playbook_dict,
    channel_style_dict,
    content_template_dict,
    project_summary,
    reference_style_dict,
    voice_profile_dict,
)
from ..services import channel_playbook, connections, styles
from ..services.tts import windows_voices
from ..services.workspace import get_storage_roots, initialize_channel_workspace, unique_channel_slug
from ..utils import safe_filename

router = APIRouter(prefix="/channels", tags=["channels"])
logger = logging.getLogger(__name__)


@router.get("")
def list_channels(include_archived: bool = Query(False), db: Session = Depends(get_db)):
    query = db.query(Channel).order_by(Channel.created_at.asc())
    if not include_archived:
        query = query.filter(Channel.archived.is_(False))
    channels = query.all()
    return {"channels": [channel_dict(db, channel) for channel in channels]}


@router.post("", status_code=201)
def create_channel(payload: ChannelCreate, db: Session = Depends(get_db)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(400, "Give the channel a name.")
    slug = unique_channel_slug(db, name)
    roots = get_storage_roots(db)
    channel = Channel(
        name=name,
        slug=slug,
        description=payload.description,
        category=payload.category,
        language=payload.language,
        preferred_formats=payload.preferred_formats,
        animation_style=payload.animation_style,
        narrator_voice=payload.narrator_voice,
        voice_settings=payload.voice_settings,
        subtitle_preferences=payload.subtitle_preferences,
        typography=payload.typography,
        music_preferences=payload.music_preferences,
        accent_color=payload.accent_color,
        niche=payload.niche,
        target_audience=payload.target_audience,
        brand_voice=payload.brand_voice,
        timezone=payload.timezone,
        main_topic=payload.main_topic,
        region=payload.region,
        content_purpose=payload.content_purpose,
        content_formats=payload.content_formats,
        image_preferences=payload.image_preferences,
        publishing_defaults=payload.publishing_defaults,
        onboarding_status=payload.onboarding_status,
        is_demo=payload.is_demo,
        output_folder=payload.output_folder,
        watch_folder=payload.watch_folder,
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    try:
        initialize_channel_workspace(db, channel)
        if payload.logo_path:
            _copy_logo(channel, payload.logo_path, db)
        voices = windows_voices()
        if voices:
            voice = VoiceProfile(
                channel_id=channel.id,
                name="Local narrator",
                role="Main narrator",
                provider="windows_sapi",
                provider_voice_id=voices[0].get("name", ""),
                model_id="windows-sapi",
                language=channel.language,
                settings={"rate": 0},
                description="Offline Windows voice. You can replace it with an ElevenLabs voice at any time.",
            )
            db.add(voice)
            db.commit()
            channel.narrator_voice = "Local narrator"
            db.commit()
        styles.ensure_default_style(db, channel)
    except Exception as exc:
        logger.exception("Channel workspace setup failed")
        db.delete(channel)
        db.commit()
        raise HTTPException(500, f"The channel could not be created: {exc}")
    return channel_dict(db, channel)


@router.get("/{channel_id}")
def get_channel(channel_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    styles.ensure_default_style(db, channel)
    data = channel_dict(db, channel)
    projects = (
        db.query(Project)
        .filter(Project.channel_id == channel.id)
        .order_by(Project.created_at.desc())
        .limit(30)
        .all()
    )
    data["projects"] = [project_summary(db, project) for project in projects]
    profiles = (
        db.query(VoiceProfile)
        .filter(VoiceProfile.channel_id == channel.id)
        .order_by(VoiceProfile.created_at)
        .all()
    )
    data["voice_profiles"] = [voice_profile_dict(db, profile) for profile in profiles]
    reference_styles = (
        db.query(ReferenceStyle)
        .filter(ReferenceStyle.channel_id == channel.id)
        .order_by(ReferenceStyle.created_at.desc())
        .all()
    )
    data["reference_styles"] = [reference_style_dict(style) for style in reference_styles]
    data["styles"] = [
        channel_style_dict(style)
        for style in db.query(ChannelStyle)
        .filter(ChannelStyle.channel_id == channel.id, ChannelStyle.archived.is_(False))
        .order_by(ChannelStyle.is_default.desc(), ChannelStyle.created_at)
        .all()
    ]
    data["connections"] = [
        connections.connection_dict(db, connection)
        for connection in connections.list_connections(db, channel.id)
    ]
    data["workspace_exists"] = bool(
        channel.animation_project_path and Path(channel.animation_project_path).exists()
    )
    playbook = channel_playbook.active_playbook(db, channel)
    data["playbook"] = channel_playbook_dict(playbook) if playbook else None
    data["templates"] = [
        content_template_dict(template)
        for template in db.query(ContentTemplate)
        .filter(ContentTemplate.channel_id == channel.id, ContentTemplate.active.is_(True))
        .order_by(ContentTemplate.format_key)
        .all()
    ]
    data["onboarding"] = {
        "status": channel.onboarding_status,
        "playbook_version": channel.playbook_version,
        "has_playbook": bool(playbook),
        "template_count": len(data["templates"]),
    }
    return data


@router.patch("/{channel_id}")
def update_channel(channel_id: int, payload: ChannelUpdate, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    update = payload.model_dump(exclude_unset=True)
    logo_path = update.pop("logo_path", None)
    for field, value in update.items():
        if value is not None:
            setattr(channel, field, value)
    db.commit()
    if logo_path:
        _copy_logo(channel, logo_path, db)
    if update.get("channels_root") or update.get("animation_project_path") or update.get("output_folder") or update.get("watch_folder"):
        initialize_channel_workspace(db, channel)
    return channel_dict(db, channel)


@router.post("/{channel_id}/archive")
def archive_channel(channel_id: int, archived: bool = Query(True), db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    channel.archived = archived
    db.commit()
    return channel_dict(db, channel)


@router.post("/{channel_id}/workspace/refresh")
def refresh_workspace(channel_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    try:
        result = initialize_channel_workspace(db, channel)
        style = styles.ensure_default_style(db, channel)
        style_result = styles.initialize_style_workspace(db, channel, style, refresh_guides=False)
        return {"ok": True, **result, "default_style": channel_style_dict(style), "style_workspace": style_result}
    except Exception as exc:
        raise HTTPException(500, str(exc))


# --------------------------------------------------------------------------- content styles
@router.get("/{channel_id}/styles")
def list_styles(channel_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    styles.ensure_default_style(db, channel)
    rows = (
        db.query(ChannelStyle)
        .filter(ChannelStyle.channel_id == channel.id, ChannelStyle.archived.is_(False))
        .order_by(ChannelStyle.is_default.desc(), ChannelStyle.created_at)
        .all()
    )
    return {"styles": [channel_style_dict(style) for style in rows]}


@router.post("/{channel_id}/styles", status_code=201)
def create_style(channel_id: int, payload: StyleCreate, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    try:
        style = styles.create_style(db, channel, payload.model_dump())
        return channel_style_dict(style)
    except styles.StyleError as exc:
        raise HTTPException(400, str(exc))


@router.patch("/{channel_id}/styles/{style_id}")
def update_style(channel_id: int, style_id: int, payload: StyleUpdate, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    style = db.get(ChannelStyle, style_id)
    if not channel or not style:
        raise HTTPException(404, "Channel or style not found.")
    try:
        updated = styles.update_style(db, channel, style, payload.model_dump(exclude_unset=True))
        return channel_style_dict(updated)
    except styles.StyleError as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/styles/{style_id}/default")
def make_default_style(channel_id: int, style_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    style = db.get(ChannelStyle, style_id)
    if not channel or not style:
        raise HTTPException(404, "Channel or style not found.")
    try:
        return channel_style_dict(styles.set_default_style(db, channel, style))
    except styles.StyleError as exc:
        raise HTTPException(400, str(exc))


@router.delete("/{channel_id}/styles/{style_id}")
def remove_style(
    channel_id: int,
    style_id: int,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
):
    channel = db.get(Channel, channel_id)
    style = db.get(ChannelStyle, style_id)
    if not channel or not style:
        raise HTTPException(404, "Channel or style not found.")
    try:
        styles.delete_style(db, channel, style, confirm)
        return {"ok": True}
    except styles.StyleError as exc:
        raise HTTPException(400, str(exc))


# --------------------------------------------------------------------------- channel connections
@router.get("/{channel_id}/destinations")
def available_destinations(channel_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    return connections.available_destinations(db, channel.id)


@router.get("/{channel_id}/connections")
def list_connections(channel_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    return {
        "connections": [
            connections.connection_dict(db, connection)
            for connection in connections.list_connections(db, channel.id)
        ]
    }


@router.post("/{channel_id}/connections", status_code=201)
def create_connection(channel_id: int, payload: ConnectionCreate, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    try:
        connection = connections.create_connection(db, channel, payload.model_dump())
        return connections.connection_dict(db, connection)
    except connections.ConnectionError as exc:
        raise HTTPException(400, str(exc))


@router.patch("/{channel_id}/connections/{connection_id}")
def update_connection(
    channel_id: int,
    connection_id: int,
    payload: ConnectionUpdate,
    db: Session = Depends(get_db),
):
    connection = db.get(ChannelConnection, connection_id)
    if not connection or connection.channel_id != channel_id:
        raise HTTPException(404, "Channel destination not found.")
    try:
        updated = connections.update_connection(db, connection, payload.model_dump(exclude_unset=True))
        return connections.connection_dict(db, updated)
    except connections.ConnectionError as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/connections/{connection_id}/test")
def test_connection(channel_id: int, connection_id: int, db: Session = Depends(get_db)):
    connection = db.get(ChannelConnection, connection_id)
    if not connection or connection.channel_id != channel_id:
        raise HTTPException(404, "Channel destination not found.")
    try:
        return connections.test_connection(db, connection)
    except connections.ConnectionError as exc:
        raise HTTPException(400, str(exc))


@router.delete("/{channel_id}/connections/{connection_id}")
def remove_connection(
    channel_id: int,
    connection_id: int,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
):
    connection = db.get(ChannelConnection, connection_id)
    if not connection or connection.channel_id != channel_id:
        raise HTTPException(404, "Channel destination not found.")
    try:
        connections.delete_connection(db, connection, confirm)
        return {"ok": True}
    except connections.ConnectionError as exc:
        raise HTTPException(400, str(exc))


@router.get("/{channel_id}/assets")
def list_assets(channel_id: int, db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    project_path = Path(channel.animation_project_path) if channel.animation_project_path else None
    if not project_path or not project_path.exists():
        return {"folders": [], "files": []}
    files = []
    folders = []
    for path in project_path.rglob("*"):
        if ".git" in path.parts:
            continue
        if path.is_dir():
            folders.append(str(path.relative_to(project_path)).replace("\\", "/"))
        elif path.is_file() and path.name != ".keep":
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            files.append(
                {
                    "name": path.name,
                    "relative_path": str(path.relative_to(project_path)).replace("\\", "/"),
                    "path": str(path),
                    "size": size,
                    "kind": path.suffix.lower().lstrip(".") or "file",
                }
            )
    return {"folders": folders[:200], "files": files[:500]}


def _copy_logo(channel: Channel, logo_path: str, db: Session) -> None:
    source = Path(logo_path)
    if not source.exists():
        raise HTTPException(400, "The selected logo file could not be found.")
    if source.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".svg"}:
        raise HTTPException(400, "Choose a PNG, JPG, WEBP or SVG logo.")
    target_dir = Path(channel.channels_root) / channel.slug / "branding" if channel.channels_root else Path(channel.animation_project_path or "") / "visual_assets"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"channel_logo{source.suffix.lower()}"
    shutil.copy2(source, target)
    channel.logo_path = str(target)
    db.commit()
