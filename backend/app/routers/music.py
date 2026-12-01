from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db, utcnow
from ..models import (
    AudioAsset,
    Channel,
    MusicFavorite,
    MusicProviderSetting,
    MusicSelection,
    MusicTrack,
    Project,
    Video,
)
from ..schemas import (
    MusicFavoriteRequest,
    MusicMaterializeRequest,
    MusicPreviewRequest,
    MusicProviderUpdate,
    MusicSelectionCreate,
    MusicSelectionUpdate,
)
from ..serializers import (
    audio_asset_dict,
    music_favorite_dict,
    music_provider_dict,
    music_selection_dict,
    music_track_dict,
)
from ..services import credentials
from ..services import music_providers as providers
from ..services.workspace import get_storage_roots

router = APIRouter(prefix="/music", tags=["music"])
logger = logging.getLogger(__name__)


def _provider_or_404(db: Session, provider: str) -> MusicProviderSetting:
    row = db.query(MusicProviderSetting).filter(MusicProviderSetting.provider == provider).first()
    if not row:
        raise HTTPException(404, "Music provider not found.")
    return row


@router.get("/providers")
def list_music_providers(db: Session = Depends(get_db)):
    return {
        "providers": providers.provider_catalog(db),
        "tabs": providers.picker_tabs(db),
        "storage": get_storage_roots(db),
    }


@router.patch("/providers/{provider}")
def update_music_provider(provider: str, payload: MusicProviderUpdate, db: Session = Depends(get_db)):
    row = _provider_or_404(db, provider)
    definition = providers.PROVIDER_DEFINITIONS.get(provider, {})
    if payload.clear_credential:
        name = row.credential_ref or definition.get("credential_name") or f"{provider}_api_key"
        try:
            credentials.delete_secret(name)
        except Exception as exc:
            raise HTTPException(400, f"The stored credential could not be removed: {exc}")
        row.credential_ref = ""
        row.status = "needs_config" if definition.get("requires_credentials") else row.status
    if payload.credential_value is not None:
        value = payload.credential_value.strip()
        if not value:
            raise HTTPException(400, "Enter the provider credential or clear it explicitly.")
        name = row.credential_ref or definition.get("credential_name") or f"{provider}_api_key"
        try:
            credentials.set_secret(name, value)
        except Exception as exc:
            raise HTTPException(400, f"The credential could not be stored securely: {exc}")
        row.credential_ref = name
        row.status = "available"
        row.last_error = ""
    if payload.enabled is not None:
        row.enabled = payload.enabled
    if payload.config is not None:
        row.config = {**(row.config or {}), **payload.config}
    db.commit()
    return music_provider_dict(row)


@router.get("/tabs")
def music_tabs(db: Session = Depends(get_db)):
    return {"tabs": providers.picker_tabs(db), "providers": providers.provider_catalog(db)}


@router.get("/discover")
def discover_music(
    q: str = "",
    tab: str = "for_you",
    provider: str = "",
    genre: str = "",
    mood: str = "",
    limit: int = Query(24, ge=1, le=60),
    channel_id: int | None = None,
    project_id: int | None = None,
    destination: str = "local",
    db: Session = Depends(get_db),
):
    try:
        return providers.search_music(
            db,
            query=q,
            tab=tab,
            provider=provider,
            genre=genre,
            mood=mood,
            limit=limit,
            channel_id=channel_id,
            project_id=project_id,
            destination=destination,
        )
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.get("/favorites")
def list_favorites(db: Session = Depends(get_db)):
    rows = db.query(MusicFavorite).order_by(MusicFavorite.created_at.desc()).all()
    return {"favorites": [music_favorite_dict(row) for row in rows]}


@router.post("/favorites")
def toggle_favorite(payload: MusicFavoriteRequest, db: Session = Depends(get_db)):
    try:
        return providers.toggle_favorite(db, payload.model_dump())
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.get("/recent")
def recent_music(
    destination: str = "local",
    limit: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    return {"items": providers._recent_items(db, destination, limit)}


@router.get("/selections")
def list_selections(
    project_id: int | None = None,
    video_id: int | None = None,
    channel_id: int | None = None,
    db: Session = Depends(get_db),
):
    rows = providers.destination_selections(
        db, project_id=project_id, video_id=video_id, channel_id=channel_id
    )
    return {
        "selections": [
            {**music_selection_dict(row), "handoff": providers.handoff_for(row)}
            for row in rows
        ]
    }


@router.post("/selections", status_code=201)
def create_music_selection(payload: MusicSelectionCreate, db: Session = Depends(get_db)):
    try:
        selection = providers.create_selection(db, payload.model_dump())
        return {**music_selection_dict(selection), "handoff": providers.handoff_for(selection)}
    except providers.MusicRightsError as exc:
        raise HTTPException(400, str(exc))
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.patch("/selections/{selection_id}")
def update_music_selection(
    selection_id: int, payload: MusicSelectionUpdate, db: Session = Depends(get_db)
):
    selection = db.get(MusicSelection, selection_id)
    if not selection:
        raise HTTPException(404, "Music selection not found.")
    try:
        updated = providers.update_selection(db, selection, payload.model_dump(exclude_unset=True))
        return {**music_selection_dict(updated), "handoff": providers.handoff_for(updated)}
    except providers.MusicRightsError as exc:
        raise HTTPException(400, str(exc))
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.delete("/selections/{selection_id}")
def remove_music_selection(
    selection_id: int, confirm: bool = Query(False), db: Session = Depends(get_db)
):
    if not confirm:
        raise HTTPException(400, "Confirm removal of this destination music choice.")
    selection = db.get(MusicSelection, selection_id)
    if not selection:
        raise HTTPException(404, "Music selection not found.")
    providers.delete_selection(db, selection)
    return {"ok": True}


@router.post("/selections/{selection_id}/preview")
def preview_music_selection(
    selection_id: int, payload: MusicPreviewRequest, db: Session = Depends(get_db)
):
    selection = db.get(MusicSelection, selection_id)
    if not selection:
        raise HTTPException(404, "Music selection not found.")
    try:
        result = providers.render_selection_preview(
            db, selection, video_id=payload.video_id, seconds=payload.seconds
        )
        return {
            **result,
            "selection": music_selection_dict(selection),
            "handoff": providers.handoff_for(selection),
        }
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.post("/selections/{selection_id}/render")
def render_music_selection(
    selection_id: int, payload: MusicPreviewRequest, db: Session = Depends(get_db)
):
    selection = db.get(MusicSelection, selection_id)
    if not selection:
        raise HTTPException(404, "Music selection not found.")
    try:
        result = providers.render_selection_audio(db, selection, seconds=payload.seconds)
        return {**result, "selection": music_selection_dict(selection)}
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.post("/selections/{selection_id}/native")
def confirm_native_selection(
    selection_id: int, payload: dict, db: Session = Depends(get_db)
):
    selection = db.get(MusicSelection, selection_id)
    if not selection:
        raise HTTPException(404, "Music selection not found.")
    if selection.method != "native":
        raise HTTPException(400, "This selection does not use native app selection.")
    selection.native_audio_id = str(payload.get("native_audio_id") or "")[:300]
    selection.status = "confirmed" if payload.get("confirmed") else "native_selection_required"
    if payload.get("confirmed"):
        selection.confirmed_at = utcnow()
    db.commit()
    return {**music_selection_dict(selection), "handoff": providers.handoff_for(selection)}


@router.get("/selections/{selection_id}/handoff")
def selection_handoff(selection_id: int, db: Session = Depends(get_db)):
    selection = db.get(MusicSelection, selection_id)
    if not selection:
        raise HTTPException(404, "Music selection not found.")
    return providers.handoff_for(selection)


@router.get("/tracks")
def list_cached_tracks(
    provider: str = "",
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(MusicTrack)
    if provider:
        query = query.filter(MusicTrack.provider == provider)
    rows = query.order_by(MusicTrack.last_fetched_at.desc()).limit(limit).all()
    return {"tracks": [music_track_dict(row) for row in rows]}


@router.post("/tracks/{track_id}/materialize")
def materialize_music_track(
    track_id: int, payload: MusicMaterializeRequest, db: Session = Depends(get_db)
):
    track = db.get(MusicTrack, track_id)
    if not track:
        raise HTTPException(404, "Cached track not found.")
    if payload.channel_id and not db.get(Channel, payload.channel_id):
        raise HTTPException(404, "Channel not found.")
    if payload.project_id and not db.get(Project, payload.project_id):
        raise HTTPException(404, "Project not found.")
    try:
        asset = providers.materialize_track(
            db, track, channel_id=payload.channel_id, project_id=payload.project_id
        )
        return {"asset": audio_asset_dict(asset, db)}
    except providers.MusicRightsError as exc:
        raise HTTPException(400, str(exc))
    except providers.MusicProviderError as exc:
        raise HTTPException(400, str(exc))


@router.get("/local")
def local_music_options(
    channel_id: int | None = None,
    project_id: int | None = None,
    kind: str = "",
    db: Session = Depends(get_db),
):
    query = db.query(AudioAsset).order_by(AudioAsset.created_at.desc())
    if kind:
        query = query.filter(AudioAsset.kind == kind)
    if channel_id:
        query = query.filter(AudioAsset.channel_id == channel_id)
    if project_id:
        query = query.filter(AudioAsset.project_id == project_id)
    return {"assets": [audio_asset_dict(asset, db) for asset in query.limit(200).all()]}
