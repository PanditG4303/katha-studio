from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import (
    Channel,
    ChannelConnection,
    ChannelStyle,
    MusicSelection,
    Project,
    Publication,
    ReviewDecision,
    UploadJob,
    Video,
)
from ..utils import iso, parse_datetime
from . import music_providers, scheduling, youtube
from .ffmpeg import MediaToolError, probe
from .production import set_stage

logger = logging.getLogger(__name__)


class ReviewError(RuntimeError):
    pass


def validation(db: Session, video: Video) -> dict:
    issues: list[str] = []
    warnings: list[str] = []
    info: dict = {}
    path = Path(video.final_video_path) if video.final_video_path else None
    if not path or not path.exists():
        issues.append("The final video file is missing or has not been imported.")
    else:
        try:
            info = probe(path)
            if not info.get("has_video"):
                issues.append("The file has no video stream.")
            if float(info.get("duration") or 0) <= 0:
                issues.append("The video duration could not be validated.")
            if not info.get("has_audio"):
                warnings.append("The video has no audio track.")
        except MediaToolError as exc:
            issues.append(str(exc))
    title = (video.title or "").strip()
    if not title:
        issues.append("A title is required.")
    elif len(title) > 100:
        issues.append("The title is longer than YouTube's 100-character limit.")
    if not (video.description or "").strip():
        warnings.append("The description is empty.")
    if not video.channel_id:
        issues.append("The video is not assigned to a channel.")
    if not video.style_id:
        warnings.append("The video is not linked to a content style.")
    destinations = []
    selections = {
        row.destination: row
        for row in db.query(MusicSelection).filter(MusicSelection.video_id == video.id).all()
    }
    if video.channel_id:
        connections = (
            db.query(ChannelConnection)
            .filter(ChannelConnection.channel_id == video.channel_id)
            .order_by(ChannelConnection.is_default.desc(), ChannelConnection.created_at)
            .all()
        )
        for connection in connections:
            destination_issues = []
            if not connection.enabled:
                destination_issues.append("Disabled for publishing.")
            if not connection.identity_verified:
                destination_issues.append("Identity has not been verified.")
            if connection.platform == "youtube" and not connection.account_id:
                destination_issues.append("The YouTube account is missing.")
            if connection.platform == "instagram" and not connection.browser_account_id:
                destination_issues.append("The Instagram browser profile is missing.")
            selection = selections.get(connection.platform)
            if selection and selection.status == "needs_review":
                warnings.append(
                    f"{connection.display_name or connection.platform}: music licence needs verification before publishing."
                )
            if selection and selection.method == "native":
                warnings.append(
                    f"{connection.display_name or connection.platform}: finish music selection inside the official app."
                )
            if not selection and selections:
                warnings.append(
                    f"{connection.display_name or connection.platform}: music was chosen for another destination. Choose a destination-specific track or publish without catalogue music."
                )
            destinations.append(
                {
                    "id": connection.id,
                    "platform": connection.platform,
                    "display_name": connection.display_name,
                    "is_default": connection.is_default,
                    "enabled": connection.enabled,
                    "identity_verified": connection.identity_verified,
                    "visibility": connection.visibility,
                    "status": connection.status,
                    "issues": destination_issues,
                    "music": {
                        "selection_id": selection.id,
                        "provider": selection.provider,
                        "title": selection.track_title,
                        "artist": selection.artist,
                        "method": selection.method,
                        "status": selection.status,
                        "license": selection.license,
                        "handoff": music_providers.handoff_for(selection),
                    }
                    if selection
                    else None,
                }
            )
    if not destinations:
        issues.append("No publishing destinations are connected to this channel.")
    project = db.get(Project, video.project_id) if video.project_id else None
    style = db.get(ChannelStyle, video.style_id) if video.style_id else None
    channel = db.get(Channel, video.channel_id) if video.channel_id else None
    return {
        "ready": not issues,
        "issues": issues,
        "warnings": warnings,
        "media": info,
        "destinations": destinations,
        "channel_name": channel.name if channel else "",
        "style_name": style.name if style else "",
        "project_title": project.title if project else "",
    }


def review_queue(
    db: Session,
    *,
    channel_id: int | None = None,
    style_id: int | None = None,
    include_approved: bool = False,
    limit: int = 200,
) -> list[dict]:
    query = db.query(Video).filter(Video.final_video_path != "", Video.archived.is_(False))
    if channel_id:
        query = query.filter(Video.channel_id == channel_id)
    if style_id:
        query = query.filter(Video.style_id == style_id)
    if not include_approved:
        query = query.filter(Video.approval_status.in_(["pending", "draft", "changes", "rejected", "deferred", "manual"]))
    videos = query.order_by(Video.created_at.desc()).limit(limit).all()
    return [review_item(db, video) for video in videos]


def review_item(db: Session, video: Video) -> dict:
    project = db.get(Project, video.project_id) if video.project_id else None
    style = db.get(ChannelStyle, video.style_id) if video.style_id else None
    channel = db.get(Channel, video.channel_id) if video.channel_id else None
    check = validation(db, video)
    publications = (
        db.query(Publication)
        .filter(Publication.video_id == video.id)
        .order_by(Publication.created_at.desc())
        .all()
    )
    return {
        "id": video.id,
        "title": video.title,
        "description": video.description,
        "hashtags": video.hashtags or [],
        "tags": video.tags or [],
        "channel_id": video.channel_id,
        "channel_name": channel.name if channel else "",
        "style_id": video.style_id,
        "style_name": style.name if style else "",
        "project_id": video.project_id,
        "project_title": project.title if project else "",
        "episode_id": video.episode_id,
        "video_type": video.video_type,
        "duration": video.duration,
        "width": video.width,
        "height": video.height,
        "aspect_ratio": video.aspect_ratio,
        "thumbnail_path": video.thumbnail_path,
        "final_video_path": video.final_video_path,
        "subtitle_path": video.subtitle_path,
        "approval_status": video.approval_status,
        "approved_by": video.approved_by,
        "approved_at": iso(video.approved_at),
        "review_notes": video.review_notes,
        "production_status": video.production_status,
        "validation": check,
        "publications": [
            {
                "id": item.id,
                "platform": item.platform,
                "status": item.status,
                "connection_id": item.connection_id,
                "scheduled_at": iso(item.scheduled_at),
                "remote_url": item.remote_url,
                "error": item.error,
            }
            for item in publications
        ],
    }


def decide(db: Session, video: Video, payload: dict) -> dict:
    decision = payload.get("decision")
    if not payload.get("confirm"):
        raise ReviewError("Confirm this review decision.")
    if decision not in {"approve", "reject", "changes", "defer", "manual"}:
        raise ReviewError("Choose a valid review decision.")
    reviewer = str(payload.get("reviewer") or "Local user")[:160]
    notes = str(payload.get("notes") or "")
    if decision == "approve":
        return _approve(db, video, payload, reviewer, notes)
    video.approval_status = {"reject": "rejected", "changes": "changes", "defer": "deferred", "manual": "manual"}[decision]
    video.review_notes = notes
    video.approved_by = reviewer
    video.approved_at = utcnow() if decision in {"reject", "changes"} else video.approved_at
    if decision == "defer" and payload.get("scheduled_at"):
        video.scheduled_at = parse_datetime(payload.get("scheduled_at"))
    db.add(
        ReviewDecision(
            video_id=video.id,
            decision=decision,
            reviewer=reviewer,
            notes=notes,
            destinations=payload.get("destinations") or [],
            scheduled_at=parse_datetime(payload.get("scheduled_at")),
        )
    )
    if video.project_id:
        if decision == "changes":
            set_stage(db, video.project_id, "SCRIPT_REVIEW", "pending", progress=0, message="Changes requested. Review the script or render again.")
        if decision == "approve":
            set_stage(db, video.project_id, "AWAITING_APPROVAL", "completed", progress=100, message="Approved by reviewer.")
    db.commit()
    return {"video": review_item(db, video), "publications": [], "jobs": [], "message": _decision_message(decision)}


def _approve(db: Session, video: Video, payload: dict, reviewer: str, notes: str) -> dict:
    if not video.final_video_path or not Path(video.final_video_path).exists():
        raise ReviewError("The final video file is missing. Import or re-render it before approval.")
    try:
        info = probe(video.final_video_path)
    except MediaToolError as exc:
        raise ReviewError(str(exc)) from exc
    if not info.get("has_video") or float(info.get("duration") or 0) <= 0:
        raise ReviewError("The video did not pass FFprobe validation.")
    if not (video.title or "").strip():
        raise ReviewError("Add a title before approving this video.")
    connection_ids = [int(value) for value in payload.get("destinations") or []]
    if not connection_ids:
        raise ReviewError("Choose at least one verified destination.")
    connections = (
        db.query(ChannelConnection)
        .filter(ChannelConnection.id.in_(connection_ids), ChannelConnection.channel_id == video.channel_id)
        .all()
    )
    if len(connections) != len(set(connection_ids)):
        raise ReviewError("One or more destinations do not belong to this video's channel.")
    for connection in connections:
        if not connection.enabled:
            raise ReviewError(f"{connection.display_name or connection.platform} is disabled for publishing.")
        if not connection.identity_verified:
            raise ReviewError(f"Verify the identity of {connection.display_name or connection.platform} before publishing.")
    requested_time = parse_datetime(payload.get("scheduled_at"))
    if requested_time and requested_time <= utcnow():
        raise ReviewError("Choose a future publication time.")
    channel = db.get(Channel, video.channel_id) if video.channel_id else None
    existing = (
        db.query(Publication)
        .filter(
            Publication.video_id == video.id,
            Publication.connection_id.in_(connection_ids),
            Publication.status.in_(["scheduled", "published", "uploaded", "confirmed", "manual_ready"]),
        )
        .all()
    )
    if existing:
        raise ReviewError("This video already has a scheduled or published item for one of these destinations.")

    plan = []
    for connection in connections:
        slot = requested_time
        if slot:
            try:
                slot = scheduling.validate_requested_slot(db, video, connection, slot)
            except scheduling.ScheduleError as exc:
                raise ReviewError(str(exc)) from exc
        else:
            slot = scheduling.next_slot(db, video, connection, channel)
        plan.append({"connection": connection, "slot": slot})
    earliest = min(item["slot"] for item in plan)
    publications = []
    uploads = []
    for item in plan:
        connection = item["connection"]
        slot = item["slot"]
        caption = _caption_for(video, connection)
        selection = music_providers.selection_for_publication(db, video.id, connection.platform)
        music_method = selection.method if selection else "none"
        music_status = selection.status if selection else "not_selected"
        music_note = ""
        if selection:
            if selection.status == "needs_review" and not payload.get("confirm_music_rights"):
                raise ReviewError(
                    f"The music licence for {connection.display_name or connection.platform} needs verification. "
                    "Confirm the rights or choose a cleared track before approval."
                )
            handoff = music_providers.handoff_for(selection)
            music_note = handoff.get("body") or ""
            if selection.method == "embed" and selection.status == "needs_local_audio":
                music_note = "This destination music choice has no local audio file yet. The render may not contain it."
        else:
            other = (
                db.query(MusicSelection)
                .filter(MusicSelection.video_id == video.id)
                .order_by(MusicSelection.created_at.desc())
                .first()
            )
            if other:
                music_note = (
                    "Music was selected for another destination. Katha did not reuse that choice silently. "
                    "Publish the existing render or choose a destination-specific track."
                )
                music_status = "destination_required"
        publication = Publication(
            video_id=video.id,
            channel_id=video.channel_id,
            account_id=connection.account_id,
            platform=connection.platform,
            status="scheduled" if connection.platform == "youtube" else "manual_ready",
            scheduled_at=slot.replace(tzinfo=None) if slot.tzinfo else slot,
            caption=caption,
            connection_id=connection.id,
            approved_by=reviewer,
            notes=notes,
            music_selection_id=selection.id if selection else None,
            music_method=music_method,
            music_status=music_status,
            music_note=music_note,
        )
        db.add(publication)
        db.flush()
        publications.append(publication)
        if connection.platform == "youtube":
            metadata = {
                "title": video.title[:100],
                "description": (video.description or caption or "")[:5000],
                "tags": video.tags or connection.hashtags or [],
                "category_id": connection.category or "24",
                "privacy": "private",
                "publish_at": iso(slot),
                "thumbnail_path": video.thumbnail_path if video.thumbnail_path and Path(video.thumbnail_path).exists() else None,
                "subtitle_path": video.subtitle_path if video.subtitle_path and Path(video.subtitle_path).exists() else None,
                "language": channel.language if channel else "hi",
                "made_for_kids": False,
                "connection_id": connection.id,
            }
            upload = UploadJob(
                video_id=video.id,
                account_id=connection.account_id,
                platform="youtube",
                status="queued",
                metadata_json=metadata,
            )
            db.add(upload)
            db.flush()
            uploads.append(upload)
    video.approval_status = "approved"
    video.approved_by = reviewer
    video.approved_at = utcnow()
    video.review_notes = notes
    video.scheduled_at = earliest.replace(tzinfo=None) if earliest.tzinfo else earliest
    video.production_status = "PUBLISHING"
    video.output_state = "REVIEWED"
    db.add(
        ReviewDecision(
            video_id=video.id,
            decision="approve",
            reviewer=reviewer,
            notes=notes,
            destinations=connection_ids,
            scheduled_at=earliest.replace(tzinfo=None) if earliest.tzinfo else earliest,
        )
    )
    if video.project_id:
        set_stage(db, video.project_id, "AWAITING_APPROVAL", "completed", progress=100, message="Approved. Publishing is starting.", result={"reviewer": reviewer})
        set_stage(db, video.project_id, "PUBLISHING", "running", progress=5, message="Uploading to the selected destinations.", commit=False)
    db.commit()
    jobs = []
    for upload in uploads:
        from .jobs import submit_job

        job = submit_job(
            db,
            "youtube_upload",
            {"upload_job_id": upload.id},
            youtube.run_youtube_upload_job,
        )
        jobs.append({"job_id": job.id, "upload_id": upload.id})
    return {
        "video": review_item(db, video),
        "publications": [publication_dict(item) for item in publications],
        "jobs": jobs,
        "message": (
            "Approved. YouTube uploads are queued for the scheduled slots. "
            "Instagram items are prepared for guided manual publishing and are not claimed as automatic."
            if any(item.platform == "instagram" for item in publications)
            else "Approved. YouTube uploads are queued for the scheduled slots."
        ),
    }


def publication_dict(publication: Publication) -> dict:
    return {
        "id": publication.id,
        "video_id": publication.video_id,
        "channel_id": publication.channel_id,
        "account_id": publication.account_id,
        "connection_id": publication.connection_id,
        "platform": publication.platform,
        "status": publication.status,
        "scheduled_at": iso(publication.scheduled_at),
        "published_at": iso(publication.published_at),
        "remote_url": publication.remote_url,
        "remote_id": publication.remote_id,
        "confirmed_at": iso(publication.confirmed_at),
        "caption": publication.caption,
        "error": publication.error,
        "approved_by": publication.approved_by,
        "music_selection_id": publication.music_selection_id,
        "music_method": publication.music_method,
        "music_status": publication.music_status,
        "music_note": publication.music_note,
    }


def _caption_for(video: Video, connection: ChannelConnection) -> str:
    caption = connection.caption_template or ""
    if caption:
        caption = (
            caption.replace("{title}", video.title)
            .replace("{channel}", connection.display_name or "")
            .replace("{hashtags}", " ".join(connection.hashtags or []))
        )
    else:
        caption = (video.description or video.title or "")[:1000]
        if connection.hashtags:
            caption = f"{caption}\n\n{' '.join(connection.hashtags)}"[:2200]
    return caption


def _decision_message(decision: str) -> str:
    return {
        "reject": "Rejected. Nothing will be published.",
        "changes": "Changes requested. Nothing will be published until a new version is approved.",
        "defer": "Deferred. The video stays out of the publishing queue.",
        "manual": "Marked for manual publishing. Katha Studio will not upload it automatically.",
    }.get(decision, "Review saved.")
