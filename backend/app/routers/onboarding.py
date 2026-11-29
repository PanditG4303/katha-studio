from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Channel, ChannelPlaybook, ChannelReference, ContentTemplate, ReferenceAnalysis
from ..schemas import (
    ChannelOnboardExtract,
    ChannelReferenceAnalyze,
    ChannelReferenceCreate,
    PlaybookGenerate,
    PlaybookUpdate,
    TemplateGenerate,
    TemplateUpdate,
)
from ..serializers import (
    channel_playbook_dict,
    channel_reference_dict,
    content_template_dict,
)
from ..services import channel_playbook, connections, styles
from ..services import reference_analysis as reference_service
from ..services.jobs import job_to_dict, submit_job
from ..services.workspace import initialize_channel_workspace

router = APIRouter(prefix="/channels", tags=["channel-onboarding"])
logger = logging.getLogger(__name__)


def _channel_or_404(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    return channel


def _playbook_or_404(db: Session, channel: Channel) -> ChannelPlaybook:
    playbook = channel_playbook.active_playbook(db, channel)
    if not playbook:
        raise HTTPException(404, "Generate the channel playbook first.")
    return playbook


@router.post("/onboarding/extract")
def extract_channel_identity(payload: ChannelOnboardExtract, db: Session = Depends(get_db)):
    try:
        return channel_playbook.extract_identity(db, payload.model_dump())
    except channel_playbook.PlaybookError as exc:
        raise HTTPException(400, str(exc))


@router.get("/{channel_id}/onboarding")
def onboarding_state(channel_id: int, db: Session = Depends(get_db)):
    channel = _channel_or_404(db, channel_id)
    playbook = channel_playbook.active_playbook(db, channel)
    references = channel_playbook.sync_reference_status(db, channel)
    templates = (
        db.query(ContentTemplate)
        .filter(ContentTemplate.channel_id == channel.id, ContentTemplate.active.is_(True))
        .all()
    )
    formats = channel_playbook.normalize_formats(channel.content_formats or channel.preferred_formats)
    steps = [
        {
            "key": "identity",
            "label": "Identity",
            "done": bool(channel.name and (channel.description or channel.content_purpose)),
        },
        {
            "key": "formats",
            "label": "Formats",
            "done": bool(channel.content_formats or channel.preferred_formats),
        },
        {
            "key": "references",
            "label": "References",
            "done": bool(references) and any(item.status == "analysed" for item in references),
            "detail": f"{len(references)} reference(s)",
        },
        {
            "key": "playbook",
            "label": "Playbook",
            "done": bool(playbook),
            "detail": f"Version {playbook.version}" if playbook else "Not generated",
        },
        {
            "key": "templates",
            "label": "Templates",
            "done": bool(templates) and {item.format_key for item in templates} >= set(formats),
            "detail": f"{len(templates)} active template(s)",
        },
        {
            "key": "connections",
            "label": "Connections (optional)",
            "done": True,
            "optional": True,
            "detail": f"{len(connections.list_connections(db, channel.id))} destination(s)",
        },
        {
            "key": "preview",
            "label": "Preview and create",
            "done": channel.onboarding_status == "ready",
        },
    ]
    next_step = next((step["key"] for step in steps if not step["done"]), "preview")
    return {
        "channel_id": channel.id,
        "status": channel.onboarding_status,
        "steps": steps,
        "next_step": next_step,
        "playbook": channel_playbook_dict(playbook) if playbook else None,
        "templates": [content_template_dict(row) for row in templates],
        "reference_count": len(references),
    }


@router.get("/{channel_id}/references")
def list_channel_references(channel_id: int, db: Session = Depends(get_db)):
    channel = _channel_or_404(db, channel_id)
    return channel_playbook.reference_payload(db, channel)


@router.post("/{channel_id}/references", status_code=201)
def add_channel_references(
    channel_id: int, payload: ChannelReferenceCreate, db: Session = Depends(get_db)
):
    channel = _channel_or_404(db, channel_id)
    try:
        rows = channel_playbook.create_references(db, channel, payload.model_dump())
        return {"references": [channel_reference_dict(row) for row in rows]}
    except channel_playbook.PlaybookError as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/references/analyze", status_code=202)
def analyze_channel_references(
    channel_id: int, payload: ChannelReferenceAnalyze, db: Session = Depends(get_db)
):
    channel = _channel_or_404(db, channel_id)
    rows = channel_playbook.sync_reference_status(db, channel)
    if not rows:
        raise HTTPException(400, "Add at least one reference before analysing.")
    style = styles.ensure_default_style(db, channel)
    paths = [row.path for row in rows if row.path and Path(row.path).exists()]
    urls = [row.source_url for row in rows if row.source_url]
    notes = "\n\n".join(
        part
        for part in [
            payload.notes,
            *[row.notes for row in rows if row.notes],
            f"Channel: {channel.name}. Category: {channel.category}. Language: {channel.language}. Audience: {channel.target_audience}.",
        ]
        if part
    )[:60000]
    if not (paths or urls or notes.strip()):
        raise HTTPException(400, "The references contain no readable path, link or note.")
    analysis = ReferenceAnalysis(
        channel_id=channel.id,
        style_id=style.id if style else None,
        project_id=None,
        source_type="upload" if paths else "url" if urls else "text",
        source_path=paths[0] if paths else "",
        source_url=urls[0] if urls else "",
        name=payload.name or f"{channel.name} references",
        status="queued",
        progress=0,
        provider=payload.provider or "",
        model=payload.model or "",
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    for row in rows:
        row.analysis_id = analysis.id
        row.status = "analysing"
    db.commit()
    job = submit_job(
        db,
        "reference_analysis",
        {
            "analysis_id": analysis.id,
            "paths": paths,
            "urls": urls,
            "notes": notes,
            "objective": payload.objective
            or channel.content_purpose
            or channel.description
            or f"Define the original creative direction for {channel.name}.",
            "provider": payload.provider,
            "model": payload.model,
            "save_reference": True,
        },
        reference_service.run_reference_analysis_job,
    )
    analysis.job_id = job.id
    db.commit()
    return {
        "analysis_id": analysis.id,
        "job": job_to_dict(job),
        "references": [channel_reference_dict(row) for row in rows],
    }


@router.delete("/{channel_id}/references/{reference_id}")
def delete_channel_reference(
    channel_id: int, reference_id: int, confirm: bool = Query(False), db: Session = Depends(get_db)
):
    if not confirm:
        raise HTTPException(400, "Confirm removal of this reference.")
    row = db.get(ChannelReference, reference_id)
    if not row or row.channel_id != channel_id:
        raise HTTPException(404, "Reference not found.")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/{channel_id}/playbook")
def get_channel_playbook(channel_id: int, db: Session = Depends(get_db)):
    channel = _channel_or_404(db, channel_id)
    playbook = channel_playbook.active_playbook(db, channel)
    versions = (
        db.query(ChannelPlaybook)
        .filter(ChannelPlaybook.channel_id == channel.id)
        .order_by(ChannelPlaybook.version.desc())
        .all()
    )
    return {
        "playbook": channel_playbook_dict(playbook) if playbook else None,
        "files": channel_playbook.playbook_file_contents(playbook) if playbook else {},
        "versions": [
            {
                "id": row.id,
                "version": row.version,
                "status": row.status,
                "source": row.source,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "limitations": row.limitations or [],
            }
            for row in versions
        ],
    }


@router.post("/{channel_id}/playbook/generate", status_code=201)
def generate_channel_playbook(
    channel_id: int, payload: PlaybookGenerate, db: Session = Depends(get_db)
):
    channel = _channel_or_404(db, channel_id)
    try:
        playbook = channel_playbook.generate_playbook(db, channel, payload.model_dump())
        return {
            "playbook": channel_playbook_dict(playbook),
            "files": channel_playbook.playbook_file_contents(playbook),
        }
    except channel_playbook.PlaybookError as exc:
        raise HTTPException(400, str(exc))


@router.patch("/{channel_id}/playbook")
def update_channel_playbook(
    channel_id: int, payload: PlaybookUpdate, db: Session = Depends(get_db)
):
    channel = _channel_or_404(db, channel_id)
    playbook = _playbook_or_404(db, channel)
    try:
        updated = channel_playbook.update_playbook(db, channel, playbook, payload.model_dump())
        return {
            "playbook": channel_playbook_dict(updated),
            "files": channel_playbook.playbook_file_contents(updated),
        }
    except channel_playbook.PlaybookError as exc:
        raise HTTPException(400, str(exc))


@router.get("/{channel_id}/templates")
def list_channel_templates(channel_id: int, db: Session = Depends(get_db)):
    channel = _channel_or_404(db, channel_id)
    rows = (
        db.query(ContentTemplate)
        .filter(ContentTemplate.channel_id == channel.id)
        .order_by(ContentTemplate.format_key, ContentTemplate.version.desc())
        .all()
    )
    return {"templates": [content_template_dict(row) for row in rows]}


@router.post("/{channel_id}/templates/generate", status_code=201)
def generate_channel_templates(
    channel_id: int, payload: TemplateGenerate, db: Session = Depends(get_db)
):
    channel = _channel_or_404(db, channel_id)
    playbook = channel_playbook.active_playbook(db, channel)
    try:
        rows = channel_playbook.generate_templates(db, channel, playbook, payload.model_dump())
        return {"templates": [content_template_dict(row) for row in rows]}
    except KeyError as exc:
        raise HTTPException(400, f"Unknown format: {exc}")


@router.patch("/{channel_id}/templates/{template_id}")
def update_channel_template(
    channel_id: int, template_id: int, payload: TemplateUpdate, db: Session = Depends(get_db)
):
    row = db.get(ContentTemplate, template_id)
    if not row or row.channel_id != channel_id:
        raise HTTPException(404, "Template not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return content_template_dict(row)


@router.get("/{channel_id}/production-defaults")
def get_production_defaults(
    channel_id: int,
    format: str = "",
    project_id: int | None = None,
    db: Session = Depends(get_db),
):
    channel = _channel_or_404(db, channel_id)
    project = None
    if project_id:
        from ..models import Project

        project = db.get(Project, project_id)
        if not project or project.channel_id != channel.id:
            raise HTTPException(404, "Project not found for this channel.")
    return channel_playbook.production_defaults(db, channel, format or None, project)


@router.post("/{channel_id}/onboarding/finalize")
def finalize_channel_onboarding(channel_id: int, db: Session = Depends(get_db)):
    channel = _channel_or_404(db, channel_id)
    playbook = channel_playbook.active_playbook(db, channel)
    if not playbook:
        raise HTTPException(400, "Generate the channel playbook before finishing onboarding.")
    try:
        initialize_channel_workspace(db, channel)
        style = styles.ensure_default_style(db, channel)
        formats = channel_playbook.normalize_formats(channel.content_formats or channel.preferred_formats)
        active = (
            db.query(ContentTemplate)
            .filter(ContentTemplate.channel_id == channel.id, ContentTemplate.active.is_(True))
            .all()
        )
        if {row.format_key for row in active} < set(formats):
            channel_playbook.generate_templates(
                db, channel, playbook, {"formats": formats, "regenerate": False}
            )
        channel.onboarding_status = "ready"
        db.commit()
        db.refresh(channel)
        return {
            "ok": True,
            "channel_id": channel.id,
            "status": channel.onboarding_status,
            "playbook": channel_playbook_dict(playbook),
            "templates": [
                content_template_dict(row)
                for row in db.query(ContentTemplate)
                .filter(ContentTemplate.channel_id == channel.id, ContentTemplate.active.is_(True))
                .all()
            ],
            "default_style": {
                "id": style.id if style else None,
                "name": style.name if style else "",
                "output_path": style.output_path if style else "",
            },
            "defaults": channel_playbook.production_defaults(db, channel, formats[0]),
        }
    except channel_playbook.PlaybookError as exc:
        raise HTTPException(400, str(exc))


@router.get("/{channel_id}/onboarding/preview")
def preview_channel_onboarding(channel_id: int, db: Session = Depends(get_db)):
    channel = _channel_or_404(db, channel_id)
    playbook = channel_playbook.active_playbook(db, channel)
    formats = channel_playbook.normalize_formats(channel.content_formats or channel.preferred_formats)
    templates = (
        db.query(ContentTemplate)
        .filter(ContentTemplate.channel_id == channel.id, ContentTemplate.active.is_(True))
        .order_by(ContentTemplate.format_key)
        .all()
    )
    return {
        "channel": {
            "id": channel.id,
            "name": channel.name,
            "slug": channel.slug,
            "description": channel.description,
            "category": channel.category,
            "language": channel.language,
            "region": channel.region,
            "niche": channel.niche,
            "target_audience": channel.target_audience,
            "brand_voice": channel.brand_voice,
            "content_purpose": channel.content_purpose,
            "accent_color": channel.accent_color,
            "content_formats": formats,
            "format_labels": channel_playbook.format_labels(formats),
            "onboarding_status": channel.onboarding_status,
        },
        "playbook": channel_playbook_dict(playbook) if playbook else None,
        "files": channel_playbook.playbook_file_contents(playbook) if playbook else {},
        "templates": [content_template_dict(row) for row in templates],
        "destinations": [
            connections.connection_dict(db, connection)
            for connection in connections.list_connections(db, channel.id)
        ],
        "defaults": channel_playbook.production_defaults(db, channel, formats[0]),
        "warnings": [
            "No playbook has been generated yet." if not playbook else "",
            "Some selected formats do not have a template yet."
            if {row.format_key for row in templates} < set(formats)
            else "",
            "References have not been analysed yet."
            if not channel_playbook.reference_context(db, channel)
            else "",
        ],
    }
