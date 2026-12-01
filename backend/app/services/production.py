from __future__ import annotations

import json
import logging
import math
import re
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from sqlalchemy.orm import Session

from ..database import SessionLocal, utcnow
from ..models import (
    Channel,
    ChannelStyle,
    DialogueLine,
    Episode,
    MusicSelection,
    ProductionStage,
    Project,
    Scene,
    ShortClip,
    Video,
)
from ..utils import safe_filename, slugify, write_json
from . import ai, channel_playbook, music_providers
from .ffmpeg import MediaToolError, generate_thumbnail, probe, run_ffmpeg, validate_video
from .script_generation import _save_episode
from .video_import import import_video

logger = logging.getLogger(__name__)

STAGES = [
    "REFERENCE_ANALYSIS",
    "CONTENT_PLANNING",
    "SCRIPT_GENERATION",
    "SCRIPT_REVIEW",
    "VOICE_GENERATION",
    "AUDIO_ASSEMBLY",
    "SUBTITLE_GENERATION",
    "ANIMATION_PLANNING",
    "ANIMATION_EXECUTION",
    "VIDEO_RENDERING",
    "VIDEO_VALIDATION",
    "VIDEO_IMPORT",
    "METADATA_GENERATION",
    "AWAITING_APPROVAL",
    "PUBLISHING",
    "SCHEDULED",
    "PUBLISHED",
]

STAGE_LABELS = {
    "REFERENCE_ANALYSIS": "Reference analysis",
    "CONTENT_PLANNING": "Content planning",
    "SCRIPT_GENERATION": "Script generation",
    "SCRIPT_REVIEW": "Script review",
    "VOICE_GENERATION": "Voice generation",
    "AUDIO_ASSEMBLY": "Audio assembly",
    "SUBTITLE_GENERATION": "Subtitle generation",
    "ANIMATION_PLANNING": "Animation planning",
    "ANIMATION_EXECUTION": "Animation execution",
    "VIDEO_RENDERING": "Video rendering",
    "VIDEO_VALIDATION": "Video validation",
    "VIDEO_IMPORT": "Video import",
    "METADATA_GENERATION": "Metadata generation",
    "AWAITING_APPROVAL": "Awaiting approval",
    "PUBLISHING": "Publishing",
    "SCHEDULED": "Scheduled",
    "PUBLISHED": "Published",
}

TERMINAL_STAGE_STATUSES = {"completed", "skipped", "failed", "cancelled"}


class ProductionError(RuntimeError):
    pass


# --------------------------------------------------------------------------- stages
def ensure_project_stages(db: Session, project: Project) -> list[ProductionStage]:
    existing = {stage.stage: stage for stage in db.query(ProductionStage).filter(ProductionStage.project_id == project.id)}
    created = False
    for name in STAGES:
        if name not in existing:
            row = ProductionStage(project_id=project.id, stage=name, status="pending", progress=0)
            db.add(row)
            existing[name] = row
            created = True
    if created:
        db.commit()
    return [existing[name] for name in STAGES]


def set_stage(
    db: Session,
    project_id: int,
    stage: str,
    status: str,
    *,
    progress: float | None = None,
    message: str = "",
    error: str = "",
    result: dict | None = None,
    episode_id: int | None = None,
    commit: bool = True,
) -> ProductionStage:
    row = (
        db.query(ProductionStage)
        .filter(ProductionStage.project_id == project_id, ProductionStage.stage == stage)
        .first()
    )
    if not row:
        row = ProductionStage(project_id=project_id, stage=stage)
        db.add(row)
    row.status = status
    if progress is not None:
        row.progress = max(0.0, min(100.0, float(progress)))
    elif status == "completed":
        row.progress = 100
    if message:
        row.message = message[:2000]
    row.error = error[:4000] if error else ""
    if result is not None:
        row.result = result
    if episode_id:
        row.episode_id = episode_id
    if status in {"running", "completed", "failed", "cancelled"}:
        row.started_at = row.started_at or utcnow()
    if status in {"completed", "failed", "cancelled", "skipped"}:
        row.finished_at = utcnow()
    if status == "running":
        row.attempts = (row.attempts or 0) + 1
    if commit:
        db.commit()
    return row


def stage_dict(row: ProductionStage) -> dict:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "episode_id": row.episode_id,
        "stage": row.stage,
        "label": STAGE_LABELS.get(row.stage, row.stage.replace("_", " ").title()),
        "status": row.status,
        "progress": row.progress,
        "message": row.message,
        "error": row.error,
        "attempts": row.attempts,
        "result": row.result or {},
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }


# --------------------------------------------------------------------------- planning
def plan_project_job(*, job_id: int, payload: dict, progress, check_cancel) -> dict:
    project_id = int(payload["project_id"])
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            raise ProductionError("Project not found.")
        channel = db.get(Channel, project.channel_id)
        style = db.get(ChannelStyle, project.style_id) if project.style_id else None
        if not channel:
            raise ProductionError("Channel not found.")
        ensure_project_stages(db, project)
        set_stage(db, project.id, "CONTENT_PLANNING", "running", progress=5, message="Preparing the production plan.")
        progress(8, "Preparing the production plan.")
        plan_format = payload.get("format") or project.plan_format or "long_form_plus_shorts"
        shorts_count = int(payload.get("shorts_count") or 4)
        provider = payload.get("provider")
        model = payload.get("model")
        if payload.get("demo") or project.is_demo:
            plan = _demo_plan(project, style, plan_format, shorts_count)
            planner = "demo"
            meta = {}
        else:
            try:
                plan = _ai_plan(db, project, channel, style, plan_format, shorts_count, provider, model)
                planner = "provider"
                meta = plan.pop("_meta", {})
            except Exception as exc:
                logger.info("AI planning unavailable: %s", exc)
                plan = _local_plan(project, style, plan_format, shorts_count)
                planner = "local_brief"
                meta = {"provider_error": str(exc)[:600]}
        check_cancel()
        project.plan_format = plan_format
        project.long_form_plan = {**plan, "planner": planner, "planned_at": utcnow().isoformat(), **meta}
        project.status = "PLAN_READY"
        project.last_error = ""
        set_stage(
            db,
            project.id,
            "CONTENT_PLANNING",
            "completed",
            progress=100,
            message="Production plan ready for review.",
            result={"planner": planner, "format": plan_format, "shorts": shorts_count},
        )
        db.commit()
        progress(100, "Production plan ready.")
        return {"project_id": project.id, "plan": project.long_form_plan, "planner": planner}


def _ai_plan(
    db: Session,
    project: Project,
    channel: Channel,
    style: ChannelStyle | None,
    plan_format: str,
    shorts_count: int,
    provider: str | None,
    model: str | None,
) -> dict:
    system = (
        "You are a senior story producer for an original animated YouTube channel. Build a production plan "
        "from the supplied creative brief. Long-form needs one complete script and continuous narration. "
        "Shorts must be narrative-complete standalone stories with a hook, context, payoff and a clean ending. "
        "Never copy protected characters, artwork, music or exact scenes. Return JSON only."
    )
    try:
        defaults = channel_playbook.production_defaults(
            db, channel, project.content_format or None, project
        )
    except Exception as exc:
        logger.warning("Channel playbook defaults unavailable for project %s: %s", project.id, exc)
        defaults = {}
    user = (
        f"CHANNEL\n{json.dumps({'name': channel.name, 'niche': channel.niche, 'audience': channel.target_audience, 'language': channel.language, 'brand_voice': channel.brand_voice}, ensure_ascii=False)}\n\n"
        f"STYLE\n{json.dumps({'name': style.name if style else '', 'visual_guide': style.visual_guide if style else '', 'character_bible': (style.character_bible if style else '')[:4000], 'aspect_ratio': style.aspect_ratio if style else project.aspect_ratio}, ensure_ascii=False)}\n\n"
        f"CHANNEL PLAYBOOK AND DEFAULTS\n{json.dumps({'format': defaults.get('format'), 'playbook': defaults.get('playbook'), 'image': defaults.get('image'), 'music': defaults.get('music'), 'publishing': defaults.get('publishing'), 'overrides': defaults.get('overrides')}, ensure_ascii=False)[:14000]}\n\n"
        f"BRIEF\n{json.dumps(project.brief or {}, ensure_ascii=False)[:12000]}\n\n"
        f"REQUESTED FORMAT\n{plan_format}\n\nNUMBER OF SHORTS\n{shorts_count}\n\n"
        "Return JSON with keys: title, logline, format, long_form {parts, estimated_duration_seconds, narration_strategy, continuity}, "
        "shorts_strategy, shorts (array with title, hook, premise, payoff, source_moment), production_notes, "
        "asset_plan {reuse, create}, risks."
    )
    data = ai.generate_json(db, provider, model, system, user, temperature=0.55, max_tokens=5000)
    if not isinstance(data.get("long_form"), dict):
        data["long_form"] = {"parts": 1, "narration_strategy": "continuous", "continuity": "Use the style character bible."}
    data["shorts"] = data.get("shorts") if isinstance(data.get("shorts"), list) else []
    return data


def _local_plan(project: Project, style: ChannelStyle | None, plan_format: str, shorts_count: int) -> dict:
    brief = project.brief or {}
    return {
        "title": brief.get("title") or project.title,
        "logline": brief.get("logline") or project.idea.get("description", "") if project.idea else brief.get("logline", ""),
        "format": plan_format,
        "long_form": {
            "parts": 1,
            "estimated_duration_seconds": 600,
            "narration_strategy": "One continuous narration written from the approved brief.",
            "continuity": "Use the permanent character bible and asset manifest for this style.",
        },
        "shorts_strategy": (
            "Plan shorts only after narration audio exists so boundaries follow real speech timing. "
            "Each short must stand alone with a hook, context, payoff and clean ending."
        ),
        "shorts": [],
        "shorts_target": shorts_count,
        "production_notes": (
            "This plan was assembled locally from the editable brief because no AI provider completed the request. "
            "Review and edit the brief, then generate the script with a configured provider."
        ),
        "asset_plan": {"reuse": "Reuse the style's characters, rigs, backgrounds and props.", "create": "Create only missing assets."},
        "risks": ["A provider is required for a full script and creative plan."],
        "provider_required": True,
    }


def _demo_plan(project: Project, style: ChannelStyle | None, plan_format: str, shorts_count: int) -> dict:
    return {
        "title": project.title,
        "logline": "A clearly labelled demo plan for a short original folk tale.",
        "format": plan_format,
        "long_form": {"parts": 1, "estimated_duration_seconds": 180, "narration_strategy": "continuous", "continuity": "Demo continuity."},
        "shorts_strategy": "Demo shorts are illustrative only and labelled as demo.",
        "shorts": [
            {
                "title": f"Demo short {index + 1}",
                "hook": "A demo hook.",
                "premise": "Demo premise.",
                "payoff": "Demo payoff.",
                "source_moment": "Demo only.",
            }
            for index in range(min(shorts_count, 4))
        ],
        "production_notes": "Demo mode. This plan is not generated from real reference analysis.",
        "asset_plan": {"reuse": "Demo assets.", "create": "Demo assets."},
        "risks": ["Demo content is not a real production."],
        "is_demo": True,
    }


def _demo_script_blueprint(project: Project) -> dict:
    """A clearly labelled fictional sample. It never claims researched facts."""
    title = (project.title or "Demo story").strip() or "Demo story"
    return {
        "title": f"Demo · {title}"[:300],
        "logline": "A short, clearly labelled demo story used to exercise the studio without a connected AI provider.",
        "research_summary": "Demo mode: this is fictional sample material, not researched fact.",
        "source_status": "demo",
        "opening_hook": "This is a demo story, made to test the studio.",
        "outro": "The demo ends here. Connect an AI provider for a real story.",
        "cta": "",
        "episodes": [
            {
                "episode_number": 1,
                "title": "Demo part one",
                "summary": "A tiny demonstration story with three scenes.",
                "estimated_duration_seconds": 90,
            }
        ],
        "episode": {
            "title": "Demo part one",
            "summary": "A tiny demonstration story with three scenes.",
            "narration_script": "A demo story about a lantern, a quiet road and a kind stranger.",
            "opening_hook": "This is a demo story, made to test the studio.",
            "outro": "The demo ends here. Connect an AI provider for a real story.",
            "estimated_duration_seconds": 90,
            "scenes": [
                {
                    "scene_number": 1,
                    "heading": "Demo scene one",
                    "start_time": 0,
                    "end_time": 30,
                    "narration": "This is a demo story. A small lantern waits by a quiet road.",
                    "action": "The lantern glows while the road stays still.",
                    "visual_composition": "Centred lantern, soft paper texture, wide empty road.",
                    "background": "A quiet road at dusk.",
                    "lighting": "Warm lantern light against a cool evening.",
                    "camera_movement": "Slow push in.",
                    "transition": "Cut",
                    "continuity": "Demo continuity. The lantern stays in the same hand.",
                    "dialogue": [
                        {
                            "speaker": "Narrator",
                            "speaker_type": "narrator",
                            "text": "This is a demo story. A small lantern waits by a quiet road.",
                            "emotion": "Warm",
                            "delivery": "Natural narration",
                            "start_time": 0,
                            "end_time": 8,
                        }
                    ],
                },
                {
                    "scene_number": 2,
                    "heading": "Demo scene two",
                    "start_time": 30,
                    "end_time": 60,
                    "narration": "A traveller stops and asks for the way home. The lantern does not answer.",
                    "action": "A traveller steps into the light and waits.",
                    "visual_composition": "Two figures, one warm light, a dark horizon.",
                    "background": "The same quiet road, now darker.",
                    "lighting": "Lantern close-up, soft rim light on the traveller.",
                    "camera_movement": "Gentle pan.",
                    "transition": "Cut",
                    "continuity": "Demo continuity. Same lantern, same road.",
                    "dialogue": [
                        {
                            "speaker": "Traveller",
                            "speaker_type": "character",
                            "text": "Which way is home?",
                            "emotion": "Tired",
                            "delivery": "Quiet and hopeful",
                            "start_time": 30,
                            "end_time": 34,
                        },
                        {
                            "speaker": "Narrator",
                            "speaker_type": "narrator",
                            "text": "The lantern does not answer. It only glows a little warmer.",
                            "emotion": "Gentle",
                            "delivery": "Natural narration",
                            "start_time": 35,
                            "end_time": 42,
                        },
                    ],
                },
                {
                    "scene_number": 3,
                    "heading": "Demo scene three",
                    "start_time": 60,
                    "end_time": 90,
                    "narration": "The traveller follows the light and finds the road home. The demo ends here.",
                    "action": "The traveller walks on; the lantern stays behind.",
                    "visual_composition": "Small figure walking toward a warm horizon.",
                    "background": "The road opening toward a distant house.",
                    "lighting": "Dawn light, muted pastels.",
                    "camera_movement": "Slow pull back.",
                    "transition": "Fade",
                    "continuity": "Demo continuity. The lantern remains at the roadside.",
                    "dialogue": [
                        {
                            "speaker": "Narrator",
                            "speaker_type": "narrator",
                            "text": "The traveller follows the light and finds the road home. The demo ends here.",
                            "emotion": "Hopeful",
                            "delivery": "Natural narration",
                            "start_time": 60,
                            "end_time": 69,
                        }
                    ],
                },
            ],
        },
    }


def generate_script_job(*, job_id: int, payload: dict, progress, check_cancel) -> dict:
    """Write a complete script for a reference-first project using the editable brief."""
    project_id = int(payload["project_id"])
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            raise ProductionError("Project not found.")
        if project.episodes:
            return {
                "project_id": project.id,
                "skipped": True,
                "message": "This project already has a script. Edit it in the Script tab or create a new project.",
            }
        channel = db.get(Channel, project.channel_id)
        style = db.get(ChannelStyle, project.style_id) if project.style_id else None
        if not channel:
            raise ProductionError("Channel not found.")
        ensure_project_stages(db, project)
        is_demo = bool(project.is_demo or payload.get("demo"))
        set_stage(db, project.id, "SCRIPT_GENERATION", "running", progress=5, message="Writing the complete story.")
        progress(8, "Writing the complete story from the approved brief.")
        try:
            if is_demo:
                blueprint = _demo_script_blueprint(project)
                project.is_demo = True
                project.title = str(blueprint.get("title") or project.title)[:300]
                project.research_summary = str(blueprint.get("research_summary") or "")
                project.source_status = "demo"
                project.opening_hook = str(blueprint.get("opening_hook") or "")
                project.outro = str(blueprint.get("outro") or "")
                project.cta = str(blueprint.get("cta") or "")
                project.provider = "demo"
                project.model = "local-demo"
                outline = (blueprint.get("episodes") or [{}])[0]
                episode = _save_episode(db, project, blueprint["episode"], outline, 1)
                _ensure_placeholder_video(db, channel, project, episode, style)
                project.status = "SCRIPT_READY"
                project.last_error = ""
                set_stage(
                    db,
                    project.id,
                    "SCRIPT_GENERATION",
                    "completed",
                    progress=100,
                    message="Demo script written. It is clearly labelled fictional sample material.",
                    result={"episodes": 1, "provider": "demo", "model": "local-demo", "is_demo": True},
                )
                set_stage(db, project.id, "SCRIPT_REVIEW", "pending", progress=0, message="Waiting for script approval.")
                db.commit()
                progress(100, "Demo script ready for review.")
                return {
                    "project_id": project.id,
                    "episodes": 1,
                    "title": project.title,
                    "is_demo": True,
                    "message": "Demo script ready. It is fictional sample material, not researched fact.",
                }
            blueprint = _script_blueprint(db, project, channel, style, payload.get("provider"), payload.get("model"), progress, check_cancel)
            meta = blueprint.pop("_meta", {})
            project.title = str(blueprint.get("title") or project.title)[:300]
            project.slug = _unique_slug(db, channel.id, project.title, project.id)
            project.research_summary = str(blueprint.get("research_summary") or project.research_summary or "")
            project.sources = blueprint.get("sources") or project.sources or []
            project.source_status = str(blueprint.get("source_status") or project.source_status or "")
            project.opening_hook = str(blueprint.get("opening_hook") or project.opening_hook or "")
            project.outro = str(blueprint.get("outro") or project.outro or "")
            project.cta = str(blueprint.get("cta") or project.cta or "")
            project.provider = meta.get("provider") or payload.get("provider") or ""
            project.model = meta.get("model") or payload.get("model") or ""
            for char_data in blueprint.get("characters") or []:
                if not isinstance(char_data, dict) or not char_data.get("name"):
                    continue
                from ..models import Character

                db.add(
                    Character(
                        project_id=project.id,
                        name=str(char_data.get("name"))[:160],
                        role=str(char_data.get("role") or "Character")[:160],
                        description=str(char_data.get("description") or ""),
                        appearance=str(char_data.get("appearance") or ""),
                        personality=str(char_data.get("personality") or ""),
                        continuity_notes=str(char_data.get("continuity_notes") or ""),
                    )
                )
            db.commit()
            outlines = blueprint.get("episodes") or []
            if not isinstance(outlines, list) or not outlines:
                outlines = [{"episode_number": 1, "title": project.title, "summary": project.brief.get("logline", "")}]
            previous_summary = ""
            channel_data = _channel_data(channel)
            total = len(outlines)
            for index, outline in enumerate(outlines):
                check_cancel()
                progress(30 + (index / max(1, total)) * 62, f"Writing part {index + 1} of {total}.")
                project_data = {
                    "title": project.title,
                    "logline": blueprint.get("logline", ""),
                    "research_summary": project.research_summary,
                    "source_status": project.source_status,
                    "characters": blueprint.get("characters") or [],
                    "episode_outline": outline,
                    "brief": project.brief or {},
                }
                from .prompts import episode_prompt

                system, user = episode_prompt(
                    project_data,
                    blueprint,
                    outline,
                    previous_summary,
                    {"language": channel.language, "tone": project.tone, "content_form": project.format, "aspect_ratio": project.aspect_ratio},
                    channel_data,
                )
                episode_data = ai.generate_json(
                    db,
                    meta.get("provider") or payload.get("provider"),
                    meta.get("model") or payload.get("model"),
                    system,
                    user,
                    temperature=0.72,
                    max_tokens=16000,
                )
                episode = _save_episode(db, project, episode_data, outline, index + 1)
                previous_summary = f"Part {index + 1} — {episode.title}: {episode.summary}"
                _ensure_placeholder_video(db, channel, project, episode, style)
                db.commit()
            project.status = "SCRIPT_READY"
            project.last_error = ""
            set_stage(
                db,
                project.id,
                "SCRIPT_GENERATION",
                "completed",
                progress=100,
                message="Complete script written. Review it before voice generation.",
                result={"episodes": len(project.episodes), "provider": project.provider, "model": project.model},
            )
            set_stage(db, project.id, "SCRIPT_REVIEW", "pending", progress=0, message="Waiting for script approval.")
            db.commit()
            progress(100, "Script ready for review.")
            return {"project_id": project.id, "episodes": len(project.episodes), "title": project.title}
        except Exception as exc:
            project.last_error = str(exc)[:2000]
            set_stage(db, project.id, "SCRIPT_GENERATION", "failed", error=str(exc), message="Script generation failed.")
            db.commit()
            raise


def _script_blueprint(db, project, channel, style, provider, model, progress, check_cancel) -> dict:
    from .prompts import blueprint_prompt

    progress(12, "Building the character bible and part outline.")
    idea_data = {
        "title": project.brief.get("title") or project.title,
        "short_description": project.brief.get("logline") or "",
        "hook": project.brief.get("hook") or project.brief.get("logline") or "",
        "story_premise": project.brief.get("logline") or "",
        "why_interesting": project.brief.get("tone") or "",
        "estimated_duration_seconds": 600,
        "suggested_episode_count": 1,
        "visual_potential": project.brief.get("visual_direction") or "",
        "source_status": project.source_status or "Original",
    }
    request = {
        "prompt": project.brief.get("notes") or project.brief.get("objective") or "",
        "category": project.category,
        "language": project.language,
        "audience": project.audience,
        "video_count": 1,
        "desired_duration": 10,
        "content_form": project.format,
        "aspect_ratio": project.aspect_ratio,
        "series_mode": "auto",
        "animation_style": style.visual_guide if style else project.animation_style,
        "tone": project.tone,
        "research_depth": "Use only the supplied brief and verified sources.",
        "brief": project.brief or {},
    }
    channel_data = _channel_data(channel)
    try:
        defaults = channel_playbook.production_defaults(
            db, channel, project.content_format or None, project
        )
    except Exception as exc:
        logger.warning("Channel playbook defaults unavailable for project %s: %s", project.id, exc)
        defaults = {}
    channel_data = {
        **channel_data,
        "playbook": defaults.get("playbook"),
        "format": defaults.get("format"),
        "image": defaults.get("image"),
        "music": defaults.get("music"),
        "publishing": defaults.get("publishing"),
    }
    request["defaults"] = defaults
    source_text = json.dumps(project.brief or {}, ensure_ascii=False)
    system, user = blueprint_prompt(idea_data, request, channel_data, source_text)
    check_cancel()
    return ai.generate_json(db, provider, model, system, user, temperature=0.55, max_tokens=10000)


def _channel_data(channel: Channel) -> dict:
    return {
        "name": channel.name,
        "description": channel.description,
        "category": channel.category,
        "language": channel.language,
        "animation_style": channel.animation_style,
        "music_preferences": channel.music_preferences,
        "typography": channel.typography,
        "niche": channel.niche,
        "target_audience": channel.target_audience,
        "brand_voice": channel.brand_voice,
    }


def _unique_slug(db: Session, channel_id: int, title: str, current_id: int) -> str:
    base = slugify(title, "story")
    slug = base
    index = 2
    while db.query(Project).filter(Project.channel_id == channel_id, Project.slug == slug, Project.id != current_id).first():
        slug = f"{base}-{index}"
        index += 1
    return slug


def _ensure_placeholder_video(db: Session, channel: Channel, project: Project, episode: Episode, style: ChannelStyle | None) -> None:
    existing = db.query(Video).filter(Video.episode_id == episode.id).first()
    if existing:
        existing.style_id = style.id if style else existing.style_id
        return
    db.add(
        Video(
            channel_id=channel.id,
            project_id=project.id,
            episode_id=episode.id,
            style_id=style.id if style else None,
            title=episode.title or project.title,
            category=project.category,
            episode_number=episode.episode_number,
            description=episode.summary,
            aspect_ratio=project.aspect_ratio,
            project_location=channel.animation_project_path,
            final_video_path="",
            production_status="SCRIPT_READY",
            source="production",
            approval_status="draft",
        )
    )


# --------------------------------------------------------------------------- timeline and audio
def episode_timeline(db: Session, episode: Episode) -> tuple[list[dict], list[str]]:
    scenes = db.query(Scene).filter(Scene.episode_id == episode.id).order_by(Scene.scene_number).all()
    timeline: list[dict] = []
    missing: list[str] = []
    cursor = 0.0
    for scene in scenes:
        lines = sorted(scene.dialogue_lines, key=lambda line: line.line_order)
        if not lines:
            if scene.narration.strip():
                missing.append(f"Part {episode.episode_number}, scene {scene.scene_number}: narration has no voice clip.")
            continue
        entries = []
        for line in lines:
            if not line.audio_path or not Path(line.audio_path).exists():
                missing.append(f"Part {episode.episode_number}, scene {scene.scene_number}: line {line.line_order} has no voice clip.")
                continue
            duration = float(line.audio_duration or 0)
            if duration <= 0:
                try:
                    duration = float(probe(line.audio_path).get("duration") or 0)
                except MediaToolError:
                    duration = 0
            if duration <= 0:
                missing.append(f"Part {episode.episode_number}, scene {scene.scene_number}: line {line.line_order} audio is unreadable.")
                continue
            start = cursor
            end = cursor + duration
            entries.append(
                {
                    "line_id": line.id,
                    "speaker": line.speaker,
                    "text": line.text,
                    "audio_path": line.audio_path,
                    "duration": round(duration, 3),
                    "start": round(start, 3),
                    "end": round(end, 3),
                }
            )
            cursor = end + 0.25
        if not entries:
            continue
        scene_start = entries[0]["start"]
        scene_end = entries[-1]["end"]
        timeline.append(
            {
                "scene_id": scene.id,
                "scene_number": scene.scene_number,
                "heading": scene.heading,
                "narration": scene.narration,
                "background": scene.background,
                "lighting": scene.lighting,
                "camera_movement": scene.camera_movement,
                "transition": scene.transition,
                "visual_composition": scene.visual_composition,
                "start": round(scene_start, 3),
                "end": round(scene_end, 3),
                "duration": round(scene_end - scene_start + 0.35, 3),
                "lines": entries,
            }
        )
        cursor = scene_end + 0.55
    return timeline, missing


def _write_scene_audio(entries: list[dict], target: Path) -> float:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="katha-audio-") as tmp:
        normalized: list[Path] = []
        for index, entry in enumerate(entries):
            source = Path(entry["audio_path"])
            converted = Path(tmp) / f"line_{index}.wav"
            run_ffmpeg(["-i", str(source), "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(converted)], timeout=300)
            normalized.append(converted)
        with wave.open(str(target), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(48000)
            for index, path in enumerate(normalized):
                with wave.open(str(path), "rb") as handle:
                    out.writeframes(handle.readframes(handle.getnframes()))
                if index < len(normalized) - 1:
                    out.writeframes(b"\x00\x00" * int(48000 * 0.25))
            out.writeframes(b"\x00\x00" * int(48000 * 0.35))
    return float(probe(target).get("duration") or 0)


def _write_srt(timeline: list[dict], target: Path) -> Path:
    def stamp(seconds: float) -> str:
        milliseconds = int(round(max(0, seconds) * 1000))
        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        secs, millis = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    lines = []
    index = 1
    for scene in timeline:
        for line in scene["lines"]:
            text = " ".join(str(line["text"]).split())
            if not text:
                continue
            lines.append(f"{index}\n{stamp(line['start'])} --> {stamp(line['end'])}\n{text}\n")
            index += 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


# --------------------------------------------------------------------------- rendering
def render_project_job(*, job_id: int, payload: dict, progress, check_cancel) -> dict:
    project_id = int(payload["project_id"])
    engine = payload.get("engine") or "auto"
    overwrite = bool(payload.get("overwrite"))
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            raise ProductionError("Project not found.")
        channel = db.get(Channel, project.channel_id)
        style = db.get(ChannelStyle, project.style_id) if project.style_id else None
        if not channel or not style:
            raise ProductionError("This project is missing its channel or style. Choose a style before rendering.")
        episodes = db.query(Episode).filter(Episode.project_id == project.id).order_by(Episode.episode_number).all()
        if not episodes:
            raise ProductionError("Generate and approve a script before rendering.")
        if not project.approved_at:
            raise ProductionError("Approve the script before rendering video.")
        ensure_project_stages(db, project)
        set_stage(db, project.id, "ANIMATION_PLANNING", "running", progress=2, message="Checking the style workspace and required assets.")
        progress(3, "Checking the style workspace and required assets.")
        output_root = Path(style.output_path or (Path(style.workspace_path) / "renders"))
        long_form = output_root / "Long_Form"
        long_form.mkdir(parents=True, exist_ok=True)
        selected_engine = _resolve_engine(engine, style)
        results = []
        failures = []
        total = len(episodes)
        for index, episode in enumerate(episodes):
            check_cancel()
            progress(5 + (index / max(1, total)) * 90, f"Rendering part {episode.episode_number} of {total}.")
            try:
                result = _render_episode(
                    db,
                    project,
                    channel,
                    style,
                    episode,
                    long_form,
                    selected_engine,
                    overwrite,
                    progress,
                    check_cancel,
                )
                results.append(result)
            except Exception as exc:
                logger.exception("Render failed for project %s episode %s", project.id, episode.id)
                failures.append({"episode_id": episode.id, "episode_number": episode.episode_number, "error": str(exc)[:1500]})
                set_stage(db, project.id, "VIDEO_RENDERING", "failed", error=str(exc), message="Rendering failed for one part.", episode_id=episode.id)
                db.commit()
        if not results:
            raise ProductionError(failures[0]["error"] if failures else "No video was rendered.")
        project.status = "AWAITING_REVIEW"
        project.last_error = "; ".join(item["error"] for item in failures)[:2000]
        set_stage(
            db,
            project.id,
            "ANIMATION_EXECUTION",
            "completed" if not failures else "partial",
            progress=100,
            message=f"{len(results)} of {total} part(s) rendered.",
            result={"engine": selected_engine, "rendered": results, "failures": failures},
        )
        set_stage(db, project.id, "AWAITING_APPROVAL", "running", progress=0, message="Rendered videos are waiting in the review queue.")
        db.commit()
        progress(100, "Rendering complete. Review the video before publishing.")
        return {
            "project_id": project.id,
            "engine": selected_engine,
            "videos": results,
            "failures": failures,
            "partial": bool(failures and results),
            "message": "Rendering complete. Videos are awaiting review." if not failures else "Some parts failed; successful renders were kept.",
        }


def _resolve_engine(engine: str, style: ChannelStyle) -> str:
    if engine == "remotion":
        if _remotion_available(style):
            return "remotion"
        raise ProductionError(
            "Remotion is not available in this style workspace. Install a Remotion project with a valid remotion.config or choose the FFmpeg storyboard engine."
        )
    if engine == "ffmpeg_storyboard":
        return "ffmpeg_storyboard"
    return "remotion" if _remotion_available(style) else "ffmpeg_storyboard"


def _remotion_available(style: ChannelStyle) -> bool:
    workspace = Path(style.workspace_path or "")
    if not workspace.exists():
        return False
    has_config = any((workspace / name).exists() for name in ["remotion.config.ts", "remotion.config.js", "remotion.config.mjs"])
    has_package = (workspace / "package.json").exists()
    return bool(has_config and has_package and shutil.which("npx"))


def _render_episode(
    db: Session,
    project: Project,
    channel: Channel,
    style: ChannelStyle,
    episode: Episode,
    output_dir: Path,
    engine: str,
    overwrite: bool,
    progress,
    check_cancel,
) -> dict:
    set_stage(db, project.id, "VIDEO_RENDERING", "running", progress=10, message=f"Preparing part {episode.episode_number}.", episode_id=episode.id)
    db.commit()
    timeline, missing = episode_timeline(db, episode)
    if missing:
        raise ProductionError(
            "Narration audio is incomplete. Generate voice for every line first. " + " ".join(missing[:4])
        )
    if not timeline:
        raise ProductionError("This part has no timed narration to render.")
    duration = max(item["end"] for item in timeline)
    title = safe_filename(f"{project.slug}-part-{episode.episode_number:02d}", "part")
    target = output_dir / f"{title}.mp4"
    subtitle_target = output_dir / f"{title}.srt"
    _write_srt(timeline, subtitle_target)
    set_stage(db, project.id, "SUBTITLE_GENERATION", "completed", progress=100, message="Subtitles follow the spoken narration.", episode_id=episode.id)
    if target.exists() and not overwrite:
        info = validate_video(target)
        video = _attach_video(db, project, channel, style, episode, target, subtitle_target, info, "long_form")
        set_stage(db, project.id, "VIDEO_RENDERING", "completed", progress=100, message="Existing validated render reused.", episode_id=episode.id)
        db.commit()
        return {"episode_id": episode.id, "video_id": video.id, "path": str(target), "reused": True, "engine": engine}

    if engine == "remotion":
        _run_remotion(style, project, episode, target, progress, check_cancel)
    else:
        _render_storyboard(db, project, style, episode, timeline, target, progress, check_cancel)
    _apply_project_music(db, project, target)
    check_cancel()
    set_stage(db, project.id, "VIDEO_RENDERING", "completed", progress=100, message="Render finished. Validating the file.", episode_id=episode.id)
    set_stage(db, project.id, "VIDEO_VALIDATION", "running", progress=20, message="Checking the rendered file with FFprobe.", episode_id=episode.id)
    db.commit()
    info = validate_video(target)
    if info["duration"] <= 0 or not info["has_video"]:
        raise ProductionError("The rendered file is not a valid video.")
    set_stage(db, project.id, "VIDEO_VALIDATION", "completed", progress=100, message=f"Validated {info['width']}×{info['height']}, {info['duration']:.1f}s.", episode_id=episode.id, result=info)
    set_stage(db, project.id, "VIDEO_IMPORT", "running", progress=20, message="Importing the validated render.", episode_id=episode.id)
    db.commit()
    video = _attach_video(db, project, channel, style, episode, target, subtitle_target, info, "long_form")
    set_stage(db, project.id, "VIDEO_IMPORT", "completed", progress=100, message="Render imported into the library.", episode_id=episode.id, result={"video_id": video.id})
    db.commit()
    return {
        "episode_id": episode.id,
        "video_id": video.id,
        "path": str(target),
        "duration": info["duration"],
        "width": info["width"],
        "height": info["height"],
        "engine": engine,
        "subtitle_path": str(subtitle_target),
    }


def _apply_project_music(db: Session, project: Project, target: Path) -> None:
    """Embed the local-destination music choice, if one exists.

    A music failure must never discard a valid render. The selection records the
    failure and the video continues to review without music.
    """
    selection = (
        db.query(MusicSelection)
        .filter(
            MusicSelection.project_id == project.id,
            MusicSelection.destination == "local",
            MusicSelection.method == "embed",
            MusicSelection.status.in_(["ready", "needs_local_audio"]),
        )
        .order_by(MusicSelection.created_at.desc())
        .first()
    )
    if not selection or not selection.audio_asset_id:
        return
    if (selection.metadata_json or {}).get("embedded_in") == str(target):
        return
    try:
        music_providers.apply_selection_to_video(db, selection, target)
    except Exception as exc:
        logger.warning("Music embedding failed for project %s: %s", project.id, exc)


def _attach_video(db, project, channel, style, episode, target: Path, subtitle: Path, info: dict, video_type: str) -> Video:
    try:
        result = import_video(
            db,
            str(target),
            channel_id=channel.id,
            project_id=project.id,
            title=episode.title or project.title,
            source="render",
            style_id=style.id,
            video_type=video_type,
            output_state="",
        )
        video = db.get(Video, result["video_id"])
    except Exception as exc:
        logger.warning("Render import did not link automatically: %s", exc)
        video = db.query(Video).filter(Video.episode_id == episode.id).first()
        if not video:
            video = Video(channel_id=channel.id, project_id=project.id, episode_id=episode.id, style_id=style.id, title=episode.title or project.title, final_video_path=str(target))
            db.add(video)
        video.final_video_path = str(target)
        video.duration = info.get("duration", 0)
        video.width = info.get("width", 0)
        video.height = info.get("height", 0)
        video.fps = info.get("fps", 0)
        video.aspect_ratio = info.get("aspect_ratio", "16:9")
        video.video_type = video_type
        video.source = "render"
        video.production_status = "AWAITING_REVIEW"
        video.approval_status = "pending"
    video.style_id = style.id
    video.project_id = project.id
    video.episode_id = episode.id
    video.video_type = video_type
    video.subtitle_path = str(subtitle) if subtitle.exists() else video.subtitle_path
    video.thumbnail_path = video.thumbnail_path or None
    if not video.thumbnail_path:
        thumb = target.with_suffix(".jpg")
        try:
            generate_thumbnail(target, thumb, info.get("duration"))
            video.thumbnail_path = str(thumb)
            video.thumbnail_source_path = str(thumb)
        except Exception:
            logger.warning("Could not generate a render thumbnail for %s", target)
    video.approval_status = "pending"
    video.production_status = "AWAITING_REVIEW"
    video.output_state = "READY"
    db.commit()
    db.refresh(video)
    return video


def _render_storyboard(db, project, style, episode, timeline, target, progress, check_cancel) -> None:
    width, height = _resolution(style)
    fps = max(12, min(60, int(style.fps or 24)))
    backgrounds = _style_images(style)
    with tempfile.TemporaryDirectory(prefix="katha-render-") as tmp:
        tmp_path = Path(tmp)
        scene_files = []
        for index, scene in enumerate(timeline):
            check_cancel()
            progress(15 + (index / max(1, len(timeline))) * 65, f"Rendering scene {index + 1} of {len(timeline)}.")
            card = tmp_path / f"card_{index:03d}.png"
            _make_card(card, scene, backgrounds, width, height, style, project, episode)
            audio = tmp_path / f"audio_{index:03d}.wav"
            scene_duration = _write_scene_audio(scene["lines"], audio)
            scene_file = tmp_path / f"scene_{index:03d}.mp4"
            _render_scene(card, audio, scene_file, width, height, fps, scene_duration)
            scene_files.append(scene_file)
        progress(84, "Assembling the full video.")
        concat_list = tmp_path / "scenes.txt"
        concat_list.write_text(
            "\n".join(f"file '{path.as_posix()}'" for path in scene_files),
            encoding="utf-8",
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            run_ffmpeg(
                ["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", "-movflags", "+faststart", str(target)],
                timeout=3600,
            )
        except MediaToolError:
            run_ffmpeg(
                [
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "20",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
                timeout=3600,
            )


def _render_scene(card: Path, audio: Path, target: Path, width: int, height: int, fps: int, duration: float) -> None:
    base = [
        "-loop",
        "1",
        "-framerate",
        str(fps),
        "-i",
        str(card),
        "-i",
        str(audio),
        "-t",
        f"{max(0.2, duration):.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-shortest",
        str(target),
    ]
    try:
        run_ffmpeg(
            [
                "-loop",
                "1",
                "-framerate",
                str(fps),
                "-i",
                str(card),
                "-i",
                str(audio),
                "-t",
                f"{max(0.2, duration):.3f}",
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},zoompan=z='min(1.0+0.0006*in,1.08)':d=1:s={width}x{height}:fps={fps},format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-shortest",
                str(target),
            ],
            timeout=1200,
        )
    except MediaToolError:
        logger.warning("Zoompan render failed for a scene; using a static card.")
        run_ffmpeg(base, timeout=1200)


def _resolution(style: ChannelStyle) -> tuple[int, int]:
    match = re.match(r"^\s*(\d{2,5})\s*[x×]\s*(\d{2,5})\s*$", style.resolution or "")
    if match:
        return int(match.group(1)), int(match.group(2))
    return (1080, 1920) if style.aspect_ratio == "9:16" else (1920, 1080)


def _style_images(style: ChannelStyle) -> list[Path]:
    workspace = Path(style.workspace_path or "")
    images: list[Path] = []
    for folder in ["backgrounds", "visual_assets", "references"]:
        directory = workspace / folder
        if directory.exists():
            for path in directory.rglob("*"):
                if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    images.append(path)
    return images[:80]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ["Nirmala.ttf", "arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"]:
        for base in [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]:
            path = base / name
            if path.exists():
                try:
                    return ImageFont.truetype(str(path), size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _make_card(card: Path, scene: dict, backgrounds: list[Path], width: int, height: int, style: ChannelStyle, project: Project, episode: Episode) -> None:
    background = _choose_background(scene, backgrounds)
    if background:
        try:
            with Image.open(background) as source:
                image = source.convert("RGB")
                scale = max(width / image.width, height / image.height)
                image = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.LANCZOS)
                left = max(0, (image.width - width) // 2)
                top = max(0, (image.height - height) // 2)
                image = image.crop((left, top, left + width, top + height))
        except Exception:
            image = _gradient(width, height)
    else:
        image = _gradient(width, height)
    overlay = Image.new("RGBA", image.size, (20, 12, 12, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([0, int(height * 0.58), width, height], fill=(20, 12, 12, 168))
    draw.rectangle([0, 0, width, int(height * 0.18)], fill=(20, 12, 12, 90))
    image = Image.alpha_composite(image.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(image)
    title_font = _font(max(26, int(width * 0.026)))
    body_font = _font(max(20, int(width * 0.017)))
    meta_font = _font(max(16, int(width * 0.012)))
    margin = int(width * 0.06)
    draw.text((margin, int(height * 0.04)), f"{project.title} · Part {episode.episode_number}", font=meta_font, fill=(245, 226, 207, 235))
    heading = scene.get("heading") or f"Scene {scene.get('scene_number', '')}"
    draw.text((margin, int(height * 0.66)), heading[:120], font=title_font, fill=(255, 246, 233, 255))
    narration = " ".join(str(scene.get("narration") or "").split())
    if not narration:
        narration = " ".join(line["text"] for line in scene.get("lines", []))
    lines = _wrap(draw, narration, body_font, width - margin * 2)[:4]
    y = int(height * 0.74)
    for line in lines:
        draw.text((margin, y), line, font=body_font, fill=(246, 232, 218, 240))
        y += int(body_font.size * 1.35) if hasattr(body_font, "size") else 30
    draw.text((margin, int(height * 0.93)), f"{style.name} · {style.aspect_ratio}", font=meta_font, fill=(220, 190, 166, 220))
    image.convert("RGB").save(card, format="PNG")


def _choose_background(scene: dict, backgrounds: list[Path]) -> Path | None:
    if not backgrounds:
        return None
    needle = f"{scene.get('background', '')} {scene.get('heading', '')}".lower()
    for path in backgrounds:
        stem = path.stem.lower().replace("_", " ").replace("-", " ")
        if stem and stem in needle:
            return path
    index = abs(hash(str(scene.get("scene_id") or scene.get("scene_number") or 0))) % len(backgrounds)
    return backgrounds[index]


def _gradient(width: int, height: int) -> Image.Image:
    image = Image.new("RGB", (width, height))
    top = (64, 36, 42)
    bottom = (198, 154, 126)
    pixels = image.load()
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(int(top[channel] * (1 - ratio) + bottom[channel] * ratio) for channel in range(3))
        for x in range(width):
            pixels[x, y] = color
    return image


def _run_remotion(style: ChannelStyle, project: Project, episode: Episode, target: Path, progress, check_cancel) -> None:
    workspace = Path(style.workspace_path or "")
    entry = next((workspace / name for name in ["src/index.ts", "src/index.tsx", "src/index.js"] if (workspace / name).exists()), None)
    if not entry:
        raise ProductionError("The Remotion project has no src/index entry. Add a valid composition or use the FFmpeg engine.")
    progress(40, "Rendering with Remotion.")
    command = [
        "npx",
        "remotion",
        "render",
        str(entry),
        "KathaEpisode",
        str(target),
        "--props",
        json.dumps({"projectId": project.id, "episodeId": episode.id, "styleId": style.id}, ensure_ascii=False),
        "--overwrite",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=str(workspace),
            capture_output=True,
            text=True,
            timeout=3600,
            creationflags=subprocess.CREATE_NO_WINDOW if __import__("os").name == "nt" else 0,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProductionError("Remotion rendering timed out.") from exc
    check_cancel()
    if result.returncode != 0 or not target.exists():
        raise ProductionError(f"Remotion failed: {(result.stderr or result.stdout or 'no output')[-800:]}")


# --------------------------------------------------------------------------- shorts
def plan_shorts_job(*, job_id: int, payload: dict, progress, check_cancel) -> dict:
    project_id = int(payload["project_id"])
    count = max(1, min(20, int(payload.get("count") or 4)))
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            raise ProductionError("Project not found.")
        channel = db.get(Channel, project.channel_id)
        style = db.get(ChannelStyle, project.style_id) if project.style_id else None
        if not channel:
            raise ProductionError("Channel not found.")
        episodes = db.query(Episode).filter(Episode.project_id == project.id).order_by(Episode.episode_number).all()
        if not episodes:
            raise ProductionError("Generate the script before planning shorts.")
        ensure_project_stages(db, project)
        set_stage(db, project.id, "ANIMATION_PLANNING", "running", progress=5, message="Planning narrative-complete shorts.")
        progress(8, "Reading the script and real narration timing.")
        timelines = []
        for episode in episodes:
            timeline, missing = episode_timeline(db, episode)
            if missing:
                raise ProductionError(
                    "Shorts need real narration timing. Generate every voice clip first. " + " ".join(missing[:3])
                )
            if timeline:
                timelines.append({"episode": episode, "timeline": timeline})
        if not timelines:
            raise ProductionError("No timed narration was found for this project.")
        provider = payload.get("provider")
        model = payload.get("model")
        planned: list[dict] = []
        planner = "local_scene_boundaries"
        failures: list[str] = []
        try:
            planned = _ai_shorts(db, project, channel, style, timelines, count, provider, model)
            planner = "provider"
        except Exception as exc:
            logger.info("AI shorts planning unavailable: %s", exc)
            failures.append(f"AI shorts planner unavailable: {exc}")
        if not planned:
            planned = _local_shorts(project, channel, timelines, count)
            if planner == "provider":
                planner = "local_scene_boundaries"
                failures.append("The AI planner returned no usable segments; local scene boundaries were used.")
        check_cancel()
        existing = db.query(ShortClip).filter(ShortClip.project_id == project.id, ShortClip.status.in_(["planned", "rendered"])).all()
        if existing:
            for clip in existing:
                if clip.status == "planned":
                    db.delete(clip)
            db.flush()
        created = []
        for item in planned[:count]:
            episode = item["episode"]
            clip = ShortClip(
                project_id=project.id,
                episode_id=episode.id,
                title=str(item.get("title") or "Short")[:300],
                hook=str(item.get("hook") or "")[:2000],
                start_time=float(item.get("start_time") or 0),
                end_time=float(item.get("end_time") or 0),
                narration=str(item.get("narration") or ""),
                subtitles=str(item.get("subtitles") or ""),
                scene_ids=item.get("scene_ids") or [],
                animation_directions=str(item.get("animation_directions") or ""),
                social_metadata=item.get("social_metadata") or {},
                status="planned",
                continuity=item.get("continuity") or {},
            )
            db.add(clip)
            db.flush()
            created.append(clip)
        project.plan_format = project.plan_format or "long_form_plus_shorts"
        project.long_form_plan = {
            **(project.long_form_plan or {}),
            "shorts": [
                {"id": clip.id, "title": clip.title, "start": clip.start_time, "end": clip.end_time, "hook": clip.hook}
                for clip in created
            ],
            "shorts_planner": planner,
            "shorts_failures": failures,
            "shorts_planned_at": utcnow().isoformat(),
        }
        set_stage(
            db,
            project.id,
            "ANIMATION_PLANNING",
            "completed",
            progress=100,
            message=f"{len(created)} short(s) planned with narrative boundaries.",
            result={"planner": planner, "count": len(created), "failures": failures},
        )
        db.commit()
        progress(100, "Shorts planned.")
        return {
            "project_id": project.id,
            "shorts": [_short_dict(clip) for clip in created],
            "planner": planner,
            "failures": failures,
            "message": "Shorts follow scene and sentence boundaries, not blind time cuts.",
        }


def _ai_shorts(db, project, channel, style, timelines, count, provider, model) -> list[dict]:
    system = (
        "You are a short-form story editor. Choose narrative-complete moments from the supplied long-form narration. "
        "Every short must stand alone with a hook, context, payoff and a clean ending. Cut at scene and sentence "
        "boundaries, never mid-sentence. Never copy protected work. Return JSON only."
    )
    scene_payload = []
    for item in timelines:
        episode = item["episode"]
        for scene in item["timeline"]:
            scene_payload.append(
                {
                    "episode_id": episode.id,
                    "episode_number": episode.episode_number,
                    "scene_id": scene["scene_id"],
                    "scene_number": scene["scene_number"],
                    "heading": scene["heading"],
                    "start": scene["start"],
                    "end": scene["end"],
                    "narration": scene["narration"] or " ".join(line["text"] for line in scene["lines"]),
                }
            )
    user = (
        f"CHANNEL\n{json.dumps({'name': channel.name, 'niche': channel.niche, 'audience': channel.target_audience, 'language': channel.language}, ensure_ascii=False)}\n\n"
        f"STYLE\n{json.dumps({'name': style.name if style else '', 'visual_guide': (style.visual_guide if style else '')[:2500]}, ensure_ascii=False)}\n\n"
        f"TIMED SCENES\n{json.dumps(scene_payload, ensure_ascii=False)[:30000]}\n\n"
        f"Choose up to {count} shorts. Each short must start and end on a supplied scene boundary and be between 15 and 75 seconds. "
        "Return JSON with key shorts: array of {title, hook, start_scene_id, end_scene_id, start_time, end_time, narration, "
        "animation_directions, thumbnail_at, caption, hashtags, why_it_stands_alone}."
    )
    data = ai.generate_json(db, provider, model, system, user, temperature=0.6, max_tokens=4000)
    raw = data.get("shorts")
    if not isinstance(raw, list):
        return []
    scene_index = {scene["scene_id"]: (item["episode"], scene) for item in timelines for scene in item["timeline"]}
    planned = []
    for entry in raw[:count]:
        if not isinstance(entry, dict):
            continue
        try:
            start_id = int(entry.get("start_scene_id"))
            end_id = int(entry.get("end_scene_id"))
        except (TypeError, ValueError):
            continue
        start_pair = scene_index.get(start_id)
        end_pair = scene_index.get(end_id)
        if not start_pair or not end_pair or start_pair[0].id != end_pair[0].id:
            continue
        episode, start_scene = start_pair
        _, end_scene = end_pair
        if end_scene["end"] <= start_scene["start"]:
            continue
        narration = " ".join(
            str(scene.get("narration") or " ".join(line["text"] for line in scene.get("lines", [])))
            for scene in _scene_range(episode, start_scene, end_scene)
        ).strip()
        planned.append(
            {
                "episode": episode,
                "title": str(entry.get("title") or "Short")[:300],
                "hook": str(entry.get("hook") or ""),
                "start_time": float(start_scene["start"]),
                "end_time": float(end_scene["end"]),
                "narration": narration or str(entry.get("narration") or ""),
                "scene_ids": [
                    scene["scene_id"] for scene in _scene_range(episode, start_scene, end_scene)
                ],
                "animation_directions": str(entry.get("animation_directions") or ""),
                "social_metadata": {
                    "caption": str(entry.get("caption") or ""),
                    "hashtags": entry.get("hashtags") if isinstance(entry.get("hashtags"), list) else [],
                    "thumbnail_at": entry.get("thumbnail_at"),
                    "why_it_stands_alone": str(entry.get("why_it_stands_alone") or ""),
                },
                "continuity": {"source": "provider", "episode_id": episode.id},
            }
        )
    return planned


def _scene_range(episode: Episode, start_scene: dict, end_scene: dict) -> list[dict]:
    # The caller holds scene dictionaries, not ORM scenes. Build from the episode's scene list.
    result = []
    collecting = False
    for scene in episode.scenes:
        if scene.id == start_scene["scene_id"]:
            collecting = True
        if collecting:
            result.append(
                {
                    "scene_id": scene.id,
                    "heading": scene.heading,
                    "narration": scene.narration,
                    "lines": [{"text": line.text} for line in scene.dialogue_lines],
                    "start": start_scene["start"],
                    "end": end_scene["end"],
                }
            )
        if scene.id == end_scene["scene_id"]:
            break
    return result


def _local_shorts(project, channel, timelines, count) -> list[dict]:
    candidates = []
    for item in timelines:
        episode = item["episode"]
        timeline = item["timeline"]
        for start_index in range(len(timeline)):
            for end_index in range(start_index, len(timeline)):
                start = timeline[start_index]["start"]
                end = timeline[end_index]["end"]
                duration = end - start
                if duration < 18:
                    continue
                if duration > 75:
                    break
                narration = " ".join(
                    (timeline[index]["narration"] or " ".join(line["text"] for line in timeline[index]["lines"]))
                    for index in range(start_index, end_index + 1)
                ).strip()
                if not narration:
                    continue
                ends_cleanly = narration.rstrip().endswith((".", "!", "?", "।", "॥"))
                score = 0.0
                score += 30 if ends_cleanly else 0
                score += max(0, 22 - abs(duration - 40))
                score += 10 if start_index == 0 else 0
                score += min(15, len(narration) / 40)
                candidates.append(
                    {
                        "episode": episode,
                        "start_time": start,
                        "end_time": end,
                        "duration": duration,
                        "narration": narration,
                        "scene_ids": [timeline[index]["scene_id"] for index in range(start_index, end_index + 1)],
                        "heading": timeline[start_index]["heading"],
                        "ends_cleanly": ends_cleanly,
                        "score": score,
                    }
                )
    candidates.sort(key=lambda item: item["score"], reverse=True)
    selected: list[dict] = []
    for candidate in candidates:
        if len(selected) >= count:
            break
        overlaps = any(
            candidate["episode"].id == chosen["episode"].id
            and candidate["start_time"] < chosen["end_time"]
            and candidate["end_time"] > chosen["start_time"]
            for chosen in selected
        )
        if overlaps:
            continue
        first_sentence = re.split(r"(?<=[.!?।॥])\s+", candidate["narration"].strip())[0][:180]
        selected.append(
            {
                **candidate,
                "title": (candidate["heading"] or first_sentence or "Story short")[:120],
                "hook": first_sentence,
                "animation_directions": (
                    "Use the permanent characters and backgrounds from this style. Keep continuity with the source part. "
                    "Open on the hook and end on the payoff."
                ),
                "social_metadata": {
                    "caption": candidate["narration"][:220],
                    "hashtags": [],
                    "why_it_stands_alone": "Starts and ends on scene boundaries with a complete spoken thought."
                    if candidate["ends_cleanly"]
                    else "Scene-boundary excerpt; review the ending before publishing.",
                },
                "continuity": {"source": "local_scene_boundaries", "episode_id": candidate["episode"].id},
            }
        )
    return selected


def render_short_job(*, job_id: int, payload: dict, progress, check_cancel) -> dict:
    clip_id = int(payload["clip_id"])
    with SessionLocal() as db:
        clip = db.get(ShortClip, clip_id)
        if not clip:
            raise ProductionError("Short not found.")
        project = db.get(Project, clip.project_id)
        channel = db.get(Channel, project.channel_id) if project else None
        style = db.get(ChannelStyle, project.style_id) if project and project.style_id else None
        if not project or not channel or not style:
            raise ProductionError("The short is missing its project, channel or style.")
        episode = db.get(Episode, clip.episode_id) if clip.episode_id else None
        source = _source_video_for(db, project, episode)
        if not source:
            raise ProductionError("Render the long-form video first so shorts can be cut from the preserved master.")
        if clip.end_time <= clip.start_time:
            raise ProductionError("This short has invalid start and end times.")
        output_dir = Path(style.output_path or "") / "Shorts"
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / safe_filename(f"{project.slug}-short-{clip.id:03d}", "short") 
        target = target.with_suffix(".mp4")
        set_stage(db, project.id, "VIDEO_RENDERING", "running", progress=10, message=f"Rendering short: {clip.title}.", episode_id=clip.episode_id)
        db.commit()
        progress(15, "Cutting a vertical short from the preserved master.")
        duration = clip.end_time - clip.start_time
        try:
            run_ffmpeg(
                [
                    "-ss",
                    f"{clip.start_time:.3f}",
                    "-i",
                    str(source),
                    "-t",
                    f"{duration:.3f}",
                    "-filter_complex",
                    "[0:v]split=2[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2[bg];[fg]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]",
                    "-map",
                    "[v]",
                    "-map",
                    "0:a?",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "21",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
                timeout=1800,
            )
        except MediaToolError:
            # Preserve the original framing if the blur composition is unsupported.
            run_ffmpeg(
                ["-ss", f"{clip.start_time:.3f}", "-i", str(source), "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "192k", str(target)],
                timeout=1800,
            )
        check_cancel()
        info = validate_video(target)
        thumb = target.with_suffix(".jpg")
        try:
            generate_thumbnail(target, thumb, info["duration"])
            clip.thumbnail_path = str(thumb)
        except Exception:
            logger.warning("Could not generate a short thumbnail.")
        clip.file_path = str(target)
        clip.status = "rendered"
        clip.error = ""
        db.commit()
        result = import_video(
            db,
            str(target),
            channel_id=channel.id,
            project_id=project.id,
            title=clip.title,
            source="short_render",
            style_id=style.id,
            video_type="short",
        )
        video = db.get(Video, result["video_id"])
        video.source_short_id = clip.id
        video.video_type = "short"
        video.approval_status = "pending"
        video.production_status = "AWAITING_REVIEW"
        video.output_state = "READY"
        video.subtitle_path = clip.subtitles or video.subtitle_path
        video.thumbnail_path = str(thumb) if thumb.exists() else video.thumbnail_path
        clip.video_id = video.id
        set_stage(db, project.id, "VIDEO_VALIDATION", "completed", progress=100, message="Short validated with FFprobe.", episode_id=clip.episode_id)
        set_stage(db, project.id, "VIDEO_IMPORT", "completed", progress=100, message="Short imported for review.", episode_id=clip.episode_id)
        set_stage(db, project.id, "AWAITING_APPROVAL", "running", progress=0, message="Short is waiting in the review queue.")
        db.commit()
        progress(100, "Short ready for review.")
        return {"clip_id": clip.id, "video_id": video.id, "path": str(target), "duration": info["duration"]}


def _source_video_for(db: Session, project: Project, episode: Episode | None) -> Path | None:
    query = db.query(Video).filter(Video.project_id == project.id, Video.video_type == "long_form", Video.final_video_path != "")
    if episode:
        query = query.filter(Video.episode_id == episode.id)
    for video in query.order_by(Video.created_at.desc()).all():
        if video.final_video_path and Path(video.final_video_path).exists():
            return Path(video.final_video_path)
    return None


def _short_dict(clip: ShortClip) -> dict:
    return {
        "id": clip.id,
        "project_id": clip.project_id,
        "episode_id": clip.episode_id,
        "video_id": clip.video_id,
        "title": clip.title,
        "hook": clip.hook,
        "start_time": clip.start_time,
        "end_time": clip.end_time,
        "duration": round(max(0, clip.end_time - clip.start_time), 3),
        "narration": clip.narration,
        "scene_ids": clip.scene_ids or [],
        "animation_directions": clip.animation_directions,
        "thumbnail_path": clip.thumbnail_path,
        "social_metadata": clip.social_metadata or {},
        "file_path": clip.file_path,
        "status": clip.status,
        "error": clip.error,
        "continuity": clip.continuity or {},
    }
