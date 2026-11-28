from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db, utcnow
from ..models import (
    Channel,
    ChannelConnection,
    ChannelStyle,
    JobRecord,
    ProductionStage,
    Project,
    Publication,
    ShortClip,
    Video,
)
from ..schemas import (
    AnimationRunRequest,
    ApprovalSettingsUpdate,
    ProductionPlanRequest,
    ReviewRequest,
    ShortPlanRequest,
)
from ..serializers import job_dict, project_summary
from ..services import production, review, scheduling, styles
from ..services.ffmpeg import tools_status
from ..services.jobs import submit_job
from ..utils import iso, parse_datetime

router = APIRouter(prefix="/production", tags=["production"])
logger = logging.getLogger(__name__)


@router.get("/overview")
def overview(channel_id: int | None = None, db: Session = Depends(get_db)):
    if channel_id and not db.get(Channel, channel_id):
        raise HTTPException(404, "Channel not found.")
    videos = db.query(Video).filter(Video.archived.is_(False))
    projects = db.query(Project).filter(Project.archived.is_(False))
    publications = db.query(Publication)
    if channel_id:
        videos = videos.filter(Video.channel_id == channel_id)
        projects = projects.filter(Project.channel_id == channel_id)
        publications = publications.filter(Publication.channel_id == channel_id)
    video_rows = videos.all()
    project_rows = projects.all()
    now = utcnow()
    pending = [video for video in video_rows if video.final_video_path and video.approval_status in {"pending", "draft", "changes"}]
    upcoming = (
        publications.filter(Publication.scheduled_at.is_not(None), Publication.scheduled_at >= now)
        .order_by(Publication.scheduled_at)
        .limit(10)
        .all()
    )
    failures = [video for video in video_rows if video.production_status in {"FAILED", "ERROR"} or video.youtube_status == "failed"]
    active_jobs = (
        db.query(JobRecord)
        .filter(JobRecord.status.in_(["queued", "running"]))
        .order_by(JobRecord.created_at.desc())
        .limit(20)
        .all()
    )
    jobs = []
    for job in active_jobs:
        payload = job.payload or {}
        job_project_id = payload.get("project_id")
        if channel_id:
            project = db.get(Project, int(job_project_id)) if job_project_id else None
            if project and project.channel_id != channel_id:
                continue
            if not project and payload.get("channel_id") and int(payload["channel_id"]) != channel_id:
                continue
        jobs.append(job_dict(job))
    stages = (
        db.query(ProductionStage)
        .filter(ProductionStage.project_id.in_([project.id for project in project_rows]))
        .order_by(ProductionStage.updated_at.desc())
        .limit(60)
        .all()
    )
    stage_failures = [production.stage_dict(row) for row in stages if row.status == "failed"]
    return {
        "channel_id": channel_id,
        "counts": {
            "projects": len(project_rows),
            "videos": len(video_rows),
            "awaiting_approval": len(pending),
            "scheduled": len([video for video in video_rows if video.production_status == "SCHEDULED"]),
            "published": len([video for video in video_rows if video.production_status == "PUBLISHED"]),
            "failed": len(failures),
            "active_jobs": len(jobs),
        },
        "awaiting_approval": [review.review_item(db, video) for video in pending[:12]],
        "upcoming_publications": [review.publication_dict(item) for item in upcoming],
        "failures": [
            {
                "video_id": video.id,
                "title": video.title,
                "error": video.review_notes or video.youtube_status,
                "status": video.production_status,
            }
            for video in failures[:12]
        ],
        "stage_failures": stage_failures[:12],
        "active_jobs": jobs,
        "projects": [project_summary(db, project) for project in project_rows[:12]],
        "stages": [production.stage_dict(row) for row in stages[:20]],
    }


@router.get("/projects/{project_id}/stages")
def project_stages(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    rows = production.ensure_project_stages(db, project)
    return {
        "project_id": project.id,
        "stages": [production.stage_dict(row) for row in rows],
        "project": project_summary(db, project),
    }


@router.get("/projects/{project_id}/workspace")
def project_workspace(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    style = db.get(ChannelStyle, project.style_id) if project.style_id else None
    channel = db.get(Channel, project.channel_id)
    shorts = db.query(ShortClip).filter(ShortClip.project_id == project.id).order_by(ShortClip.created_at).all()
    videos = db.query(Video).filter(Video.project_id == project.id, Video.archived.is_(False)).order_by(Video.created_at.desc()).all()
    return {
        "project": project_summary(db, project),
        "style": {
            "id": style.id,
            "name": style.name,
            "slug": style.slug,
            "workspace_path": style.workspace_path,
            "output_path": style.output_path,
            "visual_guide": style.visual_guide,
            "character_bible": style.character_bible,
            "animation_conventions": style.animation_conventions,
            "audio_guide": style.audio_guide,
            "aspect_ratio": style.aspect_ratio,
            "resolution": style.resolution,
            "fps": style.fps,
            "render_settings": style.render_settings or {},
        } if style else None,
        "channel": {"id": channel.id, "name": channel.name, "slug": channel.slug} if channel else None,
        "stages": [production.stage_dict(row) for row in production.ensure_project_stages(db, project)],
        "shorts": [production._short_dict(clip) for clip in shorts],
        "videos": [
            {
                "id": video.id,
                "title": video.title,
                "video_type": video.video_type,
                "approval_status": video.approval_status,
                "production_status": video.production_status,
                "final_video_path": video.final_video_path,
                "thumbnail_path": video.thumbnail_path,
                "duration": video.duration,
                "width": video.width,
                "height": video.height,
                "subtitle_path": video.subtitle_path,
            }
            for video in videos
        ],
    }


@router.post("/plan", status_code=202)
def plan(payload: ProductionPlanRequest, db: Session = Depends(get_db)):
    project = db.get(Project, payload.project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    job = submit_job(db, "production_plan", payload.model_dump(), production.plan_project_job)
    return {"job": job_dict(job)}


@router.post("/script", status_code=202)
def generate_script(payload: ProductionPlanRequest, db: Session = Depends(get_db)):
    project = db.get(Project, payload.project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    if project.episodes:
        raise HTTPException(409, "This project already has a script. Edit it in the Script tab.")
    job = submit_job(db, "script_from_brief", payload.model_dump(), production.generate_script_job)
    return {"job": job_dict(job)}


@router.get("/engines")
def engines(style_id: int | None = None, db: Session = Depends(get_db)):
    status = tools_status()
    style = db.get(ChannelStyle, style_id) if style_id else None
    remotion = production._remotion_available(style) if style else False
    return {
        "ffmpeg": status,
        "remotion_available": remotion,
        "engines": [
            {
                "id": "ffmpeg_storyboard",
                "label": "FFmpeg storyboard renderer",
                "available": status.get("ready", False),
                "note": "Renders real, FFprobe-validated video from narration, style backgrounds and scene cards.",
            },
            {
                "id": "remotion",
                "label": "Remotion",
                "available": remotion,
                "note": "Available only when this style workspace contains a valid Remotion project." if not remotion else "Detected a Remotion project in this style workspace.",
            },
        ],
        "style_id": style_id,
    }


@router.post("/render", status_code=202)
def render(payload: AnimationRunRequest, db: Session = Depends(get_db)):
    if not payload.confirm:
        raise HTTPException(400, "Confirm rendering this project.")
    project = db.get(Project, payload.project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    if payload.style_id:
        style = db.get(ChannelStyle, payload.style_id)
        if not style or style.channel_id != project.channel_id:
            raise HTTPException(400, "Choose a style that belongs to this project's channel.")
        project.style_id = style.id
        db.commit()
    job = submit_job(
        db,
        "production_render",
        {
            "project_id": project.id,
            "engine": payload.engine,
            "overwrite": payload.overwrite,
            "episode_id": payload.episode_id,
            "channel_id": project.channel_id,
        },
        production.render_project_job,
    )
    return {"job": job_dict(job)}


@router.post("/shorts/plan", status_code=202)
def plan_shorts(payload: ShortPlanRequest, db: Session = Depends(get_db)):
    project = db.get(Project, payload.project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    job = submit_job(
        db,
        "shorts_plan",
        {"project_id": project.id, "count": payload.count, "provider": payload.provider, "model": payload.model},
        production.plan_shorts_job,
    )
    return {"job": job_dict(job)}


@router.get("/projects/{project_id}/shorts")
def list_shorts(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    clips = db.query(ShortClip).filter(ShortClip.project_id == project.id).order_by(ShortClip.created_at).all()
    return {"shorts": [production._short_dict(clip) for clip in clips]}


@router.patch("/shorts/{clip_id}")
def update_short(clip_id: int, payload: dict, db: Session = Depends(get_db)):
    clip = db.get(ShortClip, clip_id)
    if not clip:
        raise HTTPException(404, "Short not found.")
    for field in ["title", "hook", "narration", "subtitles", "animation_directions", "social_metadata", "continuity"]:
        if field in payload and payload[field] is not None:
            setattr(clip, field, payload[field])
    for field in ["start_time", "end_time"]:
        if field in payload and payload[field] is not None:
            try:
                setattr(clip, field, float(payload[field]))
            except (TypeError, ValueError):
                raise HTTPException(400, f"{field} must be a number.")
    if clip.end_time <= clip.start_time:
        raise HTTPException(400, "The short end time must be after its start time.")
    db.commit()
    db.refresh(clip)
    return production._short_dict(clip)


@router.delete("/shorts/{clip_id}")
def delete_short(clip_id: int, confirm: bool = Query(False), db: Session = Depends(get_db)):
    clip = db.get(ShortClip, clip_id)
    if not clip:
        raise HTTPException(404, "Short not found.")
    if not confirm:
        raise HTTPException(400, "Confirm deleting this short plan. The source video and rendered files are kept.")
    db.delete(clip)
    db.commit()
    return {"ok": True, "note": "The plan was deleted. Rendered files and the long-form master were not touched."}


@router.post("/shorts/{clip_id}/render", status_code=202)
def render_short(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(ShortClip, clip_id)
    if not clip:
        raise HTTPException(404, "Short not found.")
    job = submit_job(db, "short_render", {"clip_id": clip.id, "project_id": clip.project_id}, production.render_short_job)
    return {"job": job_dict(job)}


@router.get("/schedule/preview")
def schedule_preview(video_id: int, connection_id: int, count: int = Query(5, ge=1, le=10), db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    connection = db.get(ChannelConnection, connection_id)
    if not video or not connection:
        raise HTTPException(404, "Video or destination not found.")
    if connection.channel_id != video.channel_id:
        raise HTTPException(400, "This destination belongs to a different channel.")
    channel = db.get(Channel, video.channel_id) if video.channel_id else None
    try:
        return {"slots": scheduling.schedule_preview(db, video, connection, channel, count)}
    except scheduling.ScheduleError as exc:
        raise HTTPException(400, str(exc))


# --------------------------------------------------------------------------- review
@router.get("/review/queue")
def review_queue(
    channel_id: int | None = None,
    style_id: int | None = None,
    include_approved: bool = False,
    db: Session = Depends(get_db),
):
    return {
        "items": review.review_queue(db, channel_id=channel_id, style_id=style_id, include_approved=include_approved),
        "approval_settings": _approval_settings(db),
    }


@router.get("/review/{video_id}")
def review_detail(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found.")
    return review.review_item(db, video)


@router.patch("/review/{video_id}/metadata")
def update_review_metadata(video_id: int, payload: dict, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found.")
    if video.approval_status == "approved":
        raise HTTPException(409, "This video is already approved. Request changes before editing its publishing metadata.")
    for field in ["title", "description", "hashtags", "tags", "thumbnail_path", "subtitle_path"]:
        if field in payload and payload[field] is not None:
            setattr(video, field, payload[field])
    if not (video.title or "").strip():
        raise HTTPException(400, "A title is required.")
    db.commit()
    db.refresh(video)
    return review.review_item(db, video)


@router.post("/review/{video_id}/decide")
def decide(video_id: int, payload: ReviewRequest, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found.")
    try:
        return review.decide(db, video, payload.model_dump())
    except review.ReviewError as exc:
        raise HTTPException(400, str(exc))


@router.get("/approval-settings")
def approval_settings(db: Session = Depends(get_db)):
    return _approval_settings(db)


@router.patch("/approval-settings")
def save_approval_settings(payload: ApprovalSettingsUpdate, db: Session = Depends(get_db)):
    from ..models import AppSetting

    values = payload.model_dump()
    for key, value in values.items():
        setting_key = f"approval_{key}"
        row = db.get(AppSetting, setting_key)
        if row:
            row.value = value
        else:
            db.add(AppSetting(key=setting_key, value=value))
    db.commit()
    return _approval_settings(db)


def _approval_settings(db: Session) -> dict:
    from ..models import AppSetting

    defaults = {
        "require_review": True,
        "minimum_lead_minutes": 15,
        "default_privacy": "private",
        "auto_schedule_after_approval": False,
    }
    result = {}
    for key, default in defaults.items():
        row = db.get(AppSetting, f"approval_{key}")
        result[key] = row.value if row else default
    return result
