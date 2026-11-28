from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Channel, ChannelStyle, Project, ReferenceAnalysis
from ..schemas import CreativeBriefUpdate, ReferenceAnalysisRequest
from ..serializers import reference_analysis_dict
from ..services import reference_analysis, styles
from ..services.jobs import job_to_dict, submit_job

router = APIRouter(prefix="/references", tags=["references"])
logger = logging.getLogger(__name__)


@router.post("/analyze", status_code=202)
def analyze(payload: ReferenceAnalysisRequest, db: Session = Depends(get_db)):
    channel = db.get(Channel, payload.channel_id)
    if not channel:
        raise HTTPException(404, "Channel not found.")
    style = db.get(ChannelStyle, payload.style_id) if payload.style_id else styles.ensure_default_style(db, channel)
    if not style or style.channel_id != channel.id:
        raise HTTPException(400, "Choose a style that belongs to this channel.")
    if not (payload.asset_ids or payload.paths or payload.urls or payload.notes.strip() or payload.objective.strip()):
        raise HTTPException(400, "Add a reference file, link, note or objective before analysing.")
    for raw_path in payload.paths:
        if not Path(raw_path).exists():
            raise HTTPException(400, f"{raw_path} does not exist. Upload the file instead.")
    project = db.get(Project, payload.project_id) if payload.project_id else None
    if project and project.channel_id != channel.id:
        raise HTTPException(400, "This project belongs to a different channel.")
    if not project:
        project = reference_analysis.create_reference_project(
            db,
            channel,
            style,
            name=payload.name,
            objective=payload.objective,
            notes=payload.notes,
            plan_format="long_form_plus_shorts",
        )
    else:
        project.style_id = style.id
        project.status = "REFERENCE_ANALYSIS"
        db.commit()
    analysis = ReferenceAnalysis(
        channel_id=channel.id,
        style_id=style.id,
        project_id=project.id,
        source_type="upload" if payload.asset_ids or payload.paths else "url" if payload.urls else "text",
        source_path=payload.paths[0] if payload.paths else "",
        source_url=payload.urls[0] if payload.urls else "",
        name=payload.name,
        status="queued",
        progress=0,
        provider=payload.provider or "",
        model=payload.model or "",
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    job_payload = {
        "analysis_id": analysis.id,
        "asset_ids": payload.asset_ids,
        "paths": payload.paths,
        "urls": payload.urls,
        "notes": payload.notes,
        "objective": payload.objective,
        "provider": payload.provider,
        "model": payload.model,
        "demo": payload.demo,
    }
    job = submit_job(db, "reference_analysis", job_payload, reference_analysis.run_reference_analysis_job)
    analysis.job_id = job.id
    db.commit()
    db.refresh(analysis)
    return {"analysis": reference_analysis_dict(analysis), "job": job_to_dict(job), "project_id": project.id}


@router.get("/analyses")
def list_analyses(
    channel_id: int | None = None,
    project_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(ReferenceAnalysis).order_by(ReferenceAnalysis.created_at.desc())
    if channel_id:
        query = query.filter(ReferenceAnalysis.channel_id == channel_id)
    if project_id:
        query = query.filter(ReferenceAnalysis.project_id == project_id)
    rows = query.limit(limit).all()
    return {"analyses": [reference_analysis_dict(row) for row in rows]}


@router.get("/{analysis_id}")
def get_analysis(analysis_id: int, db: Session = Depends(get_db)):
    analysis = db.get(ReferenceAnalysis, analysis_id)
    if not analysis:
        raise HTTPException(404, "Reference analysis not found.")
    project = db.get(Project, analysis.project_id) if analysis.project_id else None
    data = reference_analysis_dict(analysis)
    data["project"] = {
        "id": project.id,
        "title": project.title,
        "status": project.status,
        "brief": project.brief or {},
        "plan_format": project.plan_format,
    } if project else None
    return data


@router.patch("/{analysis_id}/brief")
def update_brief(analysis_id: int, payload: CreativeBriefUpdate, db: Session = Depends(get_db)):
    analysis = db.get(ReferenceAnalysis, analysis_id)
    if not analysis:
        raise HTTPException(404, "Reference analysis not found.")
    updates = payload.model_dump(exclude_unset=True)
    brief = {**(analysis.brief or {}), **{key: value for key, value in updates.items() if value is not None}}
    analysis.brief = brief
    project = db.get(Project, analysis.project_id) if analysis.project_id else None
    if project:
        project.brief = {**(project.brief or {}), **brief, "reference_analysis_id": analysis.id}
        project.status = "BRIEF_READY"
    db.commit()
    db.refresh(analysis)
    return reference_analysis_dict(analysis)


@router.post("/{analysis_id}/retry", status_code=202)
def retry_analysis(analysis_id: int, db: Session = Depends(get_db)):
    analysis = db.get(ReferenceAnalysis, analysis_id)
    if not analysis:
        raise HTTPException(404, "Reference analysis not found.")
    if analysis.status in {"queued", "running"}:
        raise HTTPException(409, "This analysis is already running.")
    payload = {
        "analysis_id": analysis.id,
        "asset_ids": [analysis.asset_id] if analysis.asset_id else [],
        "paths": [analysis.source_path] if analysis.source_path and Path(analysis.source_path).exists() else [],
        "urls": [analysis.source_url] if analysis.source_url else [],
        "notes": (analysis.metadata_json or {}).get("notes") or "",
        "objective": (analysis.metadata_json or {}).get("objective") or "",
        "provider": analysis.provider or None,
        "model": analysis.model or None,
        "demo": False,
    }
    if not (payload["asset_ids"] or payload["paths"] or payload["urls"] or payload["notes"] or payload["objective"]):
        raise HTTPException(400, "This analysis has no stored reference inputs to retry. Start a new analysis.")
    analysis.status = "queued"
    analysis.error = ""
    analysis.progress = 0
    db.commit()
    job = submit_job(db, "reference_analysis", payload, reference_analysis.run_reference_analysis_job)
    analysis.job_id = job.id
    db.commit()
    db.refresh(analysis)
    return {"analysis": reference_analysis_dict(analysis), "job": job_to_dict(job)}


@router.get("/{analysis_id}/source")
def get_source_info(analysis_id: int, db: Session = Depends(get_db)):
    analysis = db.get(ReferenceAnalysis, analysis_id)
    if not analysis:
        raise HTTPException(404, "Reference analysis not found.")
    return {
        "id": analysis.id,
        "source_type": analysis.source_type,
        "source_path": analysis.source_path,
        "source_url": analysis.source_url,
        "completeness": analysis.completeness or {},
        "failed_items": analysis.failed_items or [],
        "metadata": analysis.metadata_json or {},
    }
