from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..config import config
from ..database import utcnow
from ..models import (
    AudioAsset,
    Channel,
    DialogueLine,
    Episode,
    MusicFavorite,
    MusicProviderSetting,
    MusicSelection,
    MusicTrack,
    Project,
    Scene,
    Video,
)
from ..utils import iso, safe_filename, slugify, unique_path
from . import credentials
from .ffmpeg import MediaToolError, probe, run_ffmpeg
from .workspace import get_storage_roots

logger = logging.getLogger(__name__)

DESTINATIONS = {
    "local": "Local render",
    "youtube": "YouTube",
    "instagram": "Instagram",
}

STATE_LABELS = {
    "ready_to_embed": "Ready to embed",
    "available_in_instagram": "Available in Instagram",
    "available_in_youtube": "Available in YouTube Shorts",
    "native_app_selection": "Native app selection required",
    "preview_only": "Preview only",
    "licence_check": "Licence needs verification",
    "unavailable_account": "Unavailable for this account",
    "original_audio": "Original audio",
}

MOOD_WORDS = {
    "calm",
    "happy",
    "sad",
    "epic",
    "dark",
    "hopeful",
    "romantic",
    "tense",
    "mysterious",
    "uplifting",
    "melancholic",
    "peaceful",
    "energetic",
    "dramatic",
    "playful",
    "inspirational",
    "cinematic",
    "ambient",
    "emotional",
}

PROVIDER_DEFINITIONS: dict[str, dict[str, Any]] = {
    "openverse": {
        "label": "Openverse",
        "description": "Openly licensed audio from the Openverse public API. Every result carries its licence and attribution.",
        "search": True,
        "trending": False,
        "preview": True,
        "download": True,
        "native_only": False,
        "requires_credentials": False,
        "docs_url": "https://api.openverse.org/v1/audio/",
        "note": "Openverse returns open licences only. Non-commercial and no-derivatives tracks are flagged for verification.",
    },
    "jamendo": {
        "label": "Jamendo",
        "description": "Licensed independent music catalogue through the official Jamendo API.",
        "search": True,
        "trending": True,
        "preview": True,
        "download": True,
        "native_only": False,
        "requires_credentials": True,
        "credential_name": "jamendo_client_id",
        "docs_url": "https://developer.jamendo.com/v3.0",
        "note": "Add a Jamendo client ID in Settings to search the catalogue. Trending uses Jamendo's popularity order.",
    },
    "youtube_audio_library": {
        "label": "YouTube Audio Library",
        "description": "YouTube's official Audio Library. It has no public search API.",
        "search": False,
        "trending": False,
        "preview": False,
        "download": False,
        "native_only": True,
        "requires_credentials": False,
        "docs_url": "https://www.youtube.com/audiolibrary",
        "note": "Download eligible tracks from the official Audio Library and import them into My Library, or choose music inside YouTube Studio.",
    },
    "instagram_audio": {
        "label": "Instagram audio",
        "description": "Instagram's native music catalogue. It is not exposed to third-party apps.",
        "search": False,
        "trending": False,
        "preview": False,
        "download": False,
        "native_only": True,
        "requires_credentials": False,
        "docs_url": "https://help.instagram.com/",
        "note": "Finish music selection inside Instagram. Katha stores the reminder and never downloads the track.",
    },
    "meta_sound_collection": {
        "label": "Meta Sound Collection",
        "description": "Meta's own production music collection. It has no public search API.",
        "search": False,
        "trending": False,
        "preview": False,
        "download": False,
        "native_only": True,
        "requires_credentials": False,
        "docs_url": "https://www.facebook.com/sound/collection/",
        "note": "Download tracks from the official Meta Sound Collection where its licence allows, then import them into My Library.",
    },
    "my_library": {
        "label": "My Library",
        "description": "Audio you imported into Katha Studio, with local waveform, BPM, rights notes and project assignments.",
        "search": True,
        "trending": False,
        "preview": True,
        "download": False,
        "native_only": False,
        "requires_credentials": False,
        "docs_url": "",
        "note": "User-provided audio. Katha keeps the rights note you enter.",
    },
    "original_audio": {
        "label": "Original audio",
        "description": "Narration, generated voice, sound effects, another project's audio and the audio already inside your videos.",
        "search": True,
        "trending": False,
        "preview": True,
        "download": False,
        "native_only": False,
        "requires_credentials": False,
        "docs_url": "",
        "note": "Original audio belongs to your production. It can be mixed and previewed against the generated video.",
    },
}


class MusicProviderError(RuntimeError):
    pass


class MusicRightsError(MusicProviderError):
    pass


def _setting(db: Session, provider: str) -> MusicProviderSetting | None:
    return db.query(MusicProviderSetting).filter(MusicProviderSetting.provider == provider).first()


def _credential_name(definition: dict[str, Any]) -> str:
    return str(definition.get("credential_name") or f"{definition.get('label', 'music')}_api_key")


def _credential(db: Session, provider: str) -> str | None:
    definition = PROVIDER_DEFINITIONS.get(provider, {})
    if not definition.get("requires_credentials"):
        return ""
    row = _setting(db, provider)
    name = (row.credential_ref if row and row.credential_ref else "") or _credential_name(definition)
    try:
        return credentials.get_secret(name)
    except Exception:
        return None


def provider_catalog(db: Session) -> list[dict]:
    catalog = []
    for key, definition in PROVIDER_DEFINITIONS.items():
        row = _setting(db, key)
        configured = True
        if definition.get("requires_credentials"):
            configured = bool(_credential(db, key))
        status = "available"
        if row and not row.enabled:
            status = "disabled"
        elif definition.get("native_only"):
            status = "native_only"
        elif definition.get("requires_credentials") and not configured:
            status = "needs_config"
        elif row and row.status in {"error", "unavailable"}:
            status = row.status
        catalog.append(
            {
                "provider": key,
                "label": (row.label if row and row.label else definition["label"]),
                "description": definition["description"],
                "search": bool(definition.get("search")),
                "trending": bool(definition.get("trending")),
                "preview": bool(definition.get("preview")),
                "download": bool(definition.get("download")),
                "native_only": bool(definition.get("native_only")),
                "requires_credentials": bool(definition.get("requires_credentials")),
                "configured": configured,
                "enabled": bool(row.enabled) if row else True,
                "status": status,
                "search_available": bool(definition.get("search")) and configured and (row.enabled if row else True),
                "trending_available": bool(definition.get("trending")) and configured and (row.enabled if row else True),
                "docs_url": definition.get("docs_url", ""),
                "note": definition.get("note", ""),
                "last_error": row.last_error if row else "",
            }
        )
    return catalog


def _online_providers(db: Session, *, trending: bool = False) -> list[str]:
    return [
        item["provider"]
        for item in provider_catalog(db)
        if (item["trending_available"] if trending else item["search_available"])
        and not item["native_only"]
    ]


def _headers() -> dict[str, str]:
    return {
        "User-Agent": "KathaStudio/1.0 (local desktop app; music discovery)",
        "Accept": "application/json",
    }


def _http_json(url: str, params: dict, timeout: float = 20.0) -> dict:
    try:
        response = httpx.get(url, params=params, headers=_headers(), timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise MusicProviderError(f"Could not reach the music provider: {exc}") from exc
    if response.status_code >= 400:
        detail = ""
        try:
            payload = response.json()
            detail = str(payload.get("detail") or payload.get("error") or "")[:300]
        except Exception:
            detail = response.text[:300]
        raise MusicProviderError(f"Music provider returned {response.status_code}. {detail}".strip())
    try:
        return response.json()
    except ValueError as exc:
        raise MusicProviderError("Music provider returned an unreadable response.") from exc


def _license_commercial(license_slug: str) -> bool:
    slug = (license_slug or "").lower()
    return not any(part in slug for part in ("nc", "nd", "noncommercial", "no-deriv"))


def _license_label(slug: str, version: str = "") -> str:
    slug = (slug or "").strip()
    if not slug:
        return "Licence needs verification"
    if slug.lower() == "cc0":
        return "CC0 public domain"
    return f"CC {slug.upper()} {version}".strip()


def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned = []
    for value in values:
        if isinstance(value, dict):
            value = value.get("name") or value.get("title") or ""
        text = str(value).strip()
        if text and text not in cleaned:
            cleaned.append(text[:80])
    return cleaned[:12]


def _moods_from_tags(tags: list[str]) -> list[str]:
    return [tag for tag in tags if tag.lower() in MOOD_WORDS][:8]


def _openverse_search(db: Session, query: str, genre: str, mood: str, limit: int) -> list[dict]:
    params: dict[str, Any] = {"page_size": min(max(limit, 1), 50), "mature": "false"}
    terms = " ".join(part for part in [query, mood] if part).strip()
    if terms:
        params["q"] = terms
    if genre:
        params["genres"] = genre
    payload = _http_json("https://api.openverse.org/v1/audio/", params)
    results = payload.get("results") or []
    tracks = []
    for item in results:
        tags = _clean_list(item.get("tags"))
        genres = _clean_list(item.get("genres"))
        license_slug = str(item.get("license") or "").lower()
        duration_ms = item.get("duration") or 0
        try:
            duration = float(duration_ms) / 1000 if float(duration_ms) > 1000 else float(duration_ms)
        except (TypeError, ValueError):
            duration = 0
        tracks.append(
            {
                "provider": "openverse",
                "provider_track_id": str(item.get("id") or ""),
                "title": str(item.get("title") or "Untitled")[:300],
                "artist": str(item.get("creator") or item.get("source") or "Unknown artist")[:300],
                "artwork_url": str(item.get("thumbnail") or "")[:2000],
                "preview_url": str(item.get("url") or "")[:2000],
                "source_url": str(item.get("foreign_landing_url") or item.get("detail_url") or "")[:2000],
                "duration": round(duration, 2),
                "license": _license_label(license_slug, str(item.get("license_version") or "")),
                "license_url": str(item.get("license_url") or "")[:1000],
                "attribution": f"\"{item.get('title') or 'Untitled'}\" by {item.get('creator') or 'Unknown'} — {_license_label(license_slug, str(item.get('license_version') or ''))}",
                "genres": genres,
                "moods": _moods_from_tags(tags),
                "tags": tags,
                "is_free": license_slug in {"cc0", "pdm"},
                "commercial_use": _license_commercial(license_slug),
                "embed_allowed": True,
                "download_allowed": True,
                "native_only": False,
                "popularity": None,
                "metadata": {
                    "source": "openverse",
                    "provider_source": item.get("source"),
                    "category": item.get("category"),
                    "filetype": item.get("filetype"),
                    "license_slug": license_slug,
                    "foreign_landing_url": item.get("foreign_landing_url"),
                },
            }
        )
    return [track for track in tracks if track["provider_track_id"] and track["preview_url"]]


def _jamendo_search(
    db: Session,
    query: str,
    genre: str,
    mood: str,
    limit: int,
    *,
    trending: bool = False,
) -> list[dict]:
    client_id = _credential(db, "jamendo")
    if not client_id:
        raise MusicProviderError("Jamendo is not configured. Add a Jamendo client ID in the music source settings.")
    params: dict[str, Any] = {
        "client_id": client_id,
        "format": "json",
        "limit": min(max(limit, 1), 50),
        "include": "musicinfo licenses stats",
        "audioformat": "mp32",
        "order": "popularity_month" if trending else ("relevance" if query else "popularity_total"),
    }
    if query:
        params["search"] = query
    tags = ",".join(part for part in [genre, mood] if part)
    if tags:
        params["fuzzytags"] = tags
    payload = _http_json("https://api.jamendo.com/v3.0/tracks/", params)
    if str((payload.get("headers") or {}).get("status", "success")).lower() != "success":
        raise MusicProviderError(
            str((payload.get("headers") or {}).get("error_message") or "Jamendo rejected the search.")
        )
    tracks = []
    for item in payload.get("results") or []:
        license_url = str(item.get("license_ccurl") or "")
        match = re.search(r"/licenses/([^/]+)/([^/]+)/?", license_url)
        license_slug = match.group(1) if match else ""
        license_version = match.group(2) if match else ""
        musicinfo = item.get("musicinfo") or {}
        tags = musicinfo.get("tags") or {}
        genres = _clean_list(tags.get("genres"))
        moods = _clean_list(tags.get("vartags"))
        stats = item.get("stats") or {}
        popularity = None
        for key in ("popularity", "rate_downloads_total", "rate_listened_total"):
            try:
                value = float(stats.get(key))
            except (TypeError, ValueError):
                continue
            popularity = value
            break
        commercial = _license_commercial(license_slug) if license_slug else False
        download_allowed = bool(item.get("audiodownload_allowed")) and bool(item.get("audiodownload"))
        tracks.append(
            {
                "provider": "jamendo",
                "provider_track_id": str(item.get("id") or ""),
                "title": str(item.get("name") or "Untitled")[:300],
                "artist": str(item.get("artist_name") or "Unknown artist")[:300],
                "artwork_url": str(item.get("image") or item.get("album_image") or "")[:2000],
                "preview_url": str(item.get("audio") or "")[:2000],
                "source_url": str(item.get("shareurl") or item.get("shorturl") or "")[:2000],
                "duration": float(item.get("duration") or 0),
                "license": _license_label(license_slug, license_version) if license_slug else "Jamendo licence needs verification",
                "license_url": license_url[:1000],
                "attribution": f"\"{item.get('name') or 'Untitled'}\" by {item.get('artist_name') or 'Unknown'} — {_license_label(license_slug, license_version) if license_slug else 'Jamendo licence'}",
                "genres": genres,
                "moods": moods,
                "tags": _clean_list(tags.get("instruments")) + moods,
                "is_free": commercial and download_allowed,
                "commercial_use": commercial,
                "embed_allowed": True,
                "download_allowed": download_allowed,
                "native_only": False,
                "popularity": popularity,
                "metadata": {
                    "source": "jamendo",
                    "license_slug": license_slug,
                    "license_version": license_version,
                    "audiodownload_allowed": download_allowed,
                    "jamendo_shareurl": item.get("shareurl"),
                },
            }
        )
    return [track for track in tracks if track["provider_track_id"] and track["preview_url"]]


def _upsert_track(db: Session, data: dict) -> MusicTrack:
    track = (
        db.query(MusicTrack)
        .filter(
            MusicTrack.provider == data["provider"],
            MusicTrack.provider_track_id == data["provider_track_id"],
        )
        .first()
    )
    if not track:
        track = MusicTrack(provider=data["provider"], provider_track_id=data["provider_track_id"])
        db.add(track)
    for field in (
        "title",
        "artist",
        "artwork_url",
        "preview_url",
        "source_url",
        "duration",
        "license",
        "license_url",
        "attribution",
        "genres",
        "moods",
        "tags",
        "is_free",
        "commercial_use",
        "embed_allowed",
        "download_allowed",
        "native_only",
        "popularity",
    ):
        if field in data:
            setattr(track, field, data[field])
    track.metadata_json = {**(track.metadata_json or {}), **(data.get("metadata") or {})}
    track.last_fetched_at = utcnow()
    return track


def _cache_tracks(db: Session, tracks: list[dict]) -> list[MusicTrack]:
    rows = [_upsert_track(db, track) for track in tracks]
    if rows:
        db.commit()
        for row in rows:
            db.refresh(row)
    return rows


def _track_dict(track: MusicTrack, *, destination: str, favorite_keys: set[str]) -> dict:
    data = {
        "key": f"{track.provider}:{track.provider_track_id}",
        "track_db_id": track.id,
        "provider": track.provider,
        "provider_track_id": track.provider_track_id,
        "title": track.title,
        "artist": track.artist,
        "artwork_url": track.artwork_url,
        "preview_url": track.preview_url,
        "source_url": track.source_url,
        "duration": track.duration,
        "license": track.license,
        "license_url": track.license_url,
        "attribution": track.attribution,
        "genres": track.genres or [],
        "moods": track.moods or [],
        "tags": track.tags or [],
        "is_free": track.is_free,
        "commercial_use": track.commercial_use,
        "embed_allowed": track.embed_allowed,
        "download_allowed": track.download_allowed,
        "native_only": track.native_only,
        "popularity": track.popularity,
        "metadata": track.metadata_json or {},
        "source_label": PROVIDER_DEFINITIONS.get(track.provider, {}).get("label", track.provider),
        "is_favorite": f"{track.provider}:{track.provider_track_id}" in favorite_keys,
        "local_asset_id": None,
    }
    data.update(_state_for(data, destination))
    return data


def _state_for(track: dict, destination: str) -> dict:
    provider = track.get("provider", "")
    destination = destination if destination in DESTINATIONS else "local"
    if provider == "original_audio":
        return {
            "state": "original_audio",
            "state_label": STATE_LABELS["original_audio"],
            "state_detail": "Your own narration, effect or project audio. It can be mixed freely.",
            "publishable": True,
        }
    if provider == "instagram_audio":
        return {
            "state": "available_in_instagram",
            "state_label": STATE_LABELS["available_in_instagram"],
            "state_detail": "This track exists in Instagram. Finish music selection inside Instagram; Katha does not download it.",
            "publishable": False,
        }
    if provider == "youtube_audio_library":
        return {
            "state": "available_in_youtube",
            "state_label": STATE_LABELS["available_in_youtube"],
            "state_detail": "Choose this track inside YouTube Studio or import an eligible Audio Library download into My Library.",
            "publishable": False,
        }
    if provider == "meta_sound_collection":
        return {
            "state": "native_app_selection",
            "state_label": STATE_LABELS["native_app_selection"],
            "state_detail": "Download the track from the official Meta Sound Collection where its licence allows, then import it into My Library.",
            "publishable": False,
        }
    if track.get("native_only"):
        return {
            "state": "native_app_selection",
            "state_label": STATE_LABELS["native_app_selection"],
            "state_detail": "This provider only allows selection in its own app.",
            "publishable": False,
        }
    if provider in {"openverse", "jamendo"}:
        if not track.get("commercial_use"):
            return {
                "state": "licence_check",
                "state_label": STATE_LABELS["licence_check"],
                "state_detail": "The provider licence is non-commercial, no-derivatives or unverified. Check it before publishing.",
                "publishable": False,
            }
        if not track.get("download_allowed") and destination == "local":
            return {
                "state": "preview_only",
                "state_label": STATE_LABELS["preview_only"],
                "state_detail": "The provider permits preview but not download. Pick a downloadable track to render locally.",
                "publishable": False,
            }
        return {
            "state": "ready_to_embed",
            "state_label": STATE_LABELS["ready_to_embed"],
            "state_detail": "The provider licence permits embedding in your video. Keep the attribution with the production.",
            "publishable": True,
        }
    if provider in {"my_library", "local"}:
        rights = str(track.get("rights_note") or track.get("metadata", {}).get("rights_note") or "").strip()
        if rights and "responsible" not in rights.lower():
            return {
                "state": "ready_to_embed",
                "state_label": STATE_LABELS["ready_to_embed"],
                "state_detail": rights[:300],
                "publishable": True,
            }
        return {
            "state": "licence_check",
            "state_label": STATE_LABELS["licence_check"],
            "state_detail": "Add a rights note for this file before publishing. Katha will not assume it is cleared.",
            "publishable": False,
        }
    return {
        "state": "licence_check",
        "state_label": STATE_LABELS["licence_check"],
        "state_detail": "Rights for this source have not been verified.",
        "publishable": False,
    }


def _favorite_keys(db: Session) -> set[str]:
    return {
        f"{row.provider}:{row.provider_track_id}"
        for row in db.query(MusicFavorite).all()
    }


def _local_asset_item(asset: AudioAsset, *, channel_name: str = "", destination: str) -> dict:
    provider = "my_library" if asset.kind == "music" else "original_audio"
    rights = asset.rights_note or ""
    item = {
        "key": f"{provider}:{asset.id}",
        "track_db_id": None,
        "provider": provider,
        "provider_track_id": str(asset.id),
        "title": asset.title or Path(asset.path).stem,
        "artist": channel_name or "Local project",
        "artwork_url": "",
        "preview_url": "",
        "preview_media": {"kind": "music", "id": asset.id},
        "source_url": "",
        "duration": asset.duration,
        "license": "User-provided" if provider == "my_library" else "Original production audio",
        "license_url": "",
        "attribution": "",
        "genres": [],
        "moods": [],
        "tags": asset.tags or [],
        "is_free": True,
        "commercial_use": True,
        "embed_allowed": True,
        "download_allowed": False,
        "native_only": False,
        "popularity": None,
        "metadata": {
            "kind": asset.kind,
            "path": asset.path,
            "bpm": asset.bpm,
            "energy": asset.energy,
            "waveform": asset.waveform or [],
            "rights_note": rights,
            "project_id": asset.project_id,
            "channel_id": asset.channel_id,
            "source": "local",
        },
        "source_label": "My Library" if provider == "my_library" else "Original audio",
        "is_favorite": False,
        "local_asset_id": asset.id,
        "rights_note": rights,
    }
    if provider == "original_audio":
        item.update(
            {
                "state": "original_audio",
                "state_label": STATE_LABELS["original_audio"],
                "state_detail": "Original production audio. It can be mixed and previewed.",
                "publishable": True,
            }
        )
    else:
        item.update(_state_for(item, destination))
    return item


def _local_tracks(
    db: Session,
    *,
    query: str,
    channel_id: int | None,
    project_id: int | None,
    destination: str,
    original: bool,
    limit: int,
) -> list[dict]:
    if original:
        assets_query = db.query(AudioAsset).filter(AudioAsset.kind.in_(["voice", "sfx", "music"]))
    else:
        assets_query = db.query(AudioAsset).filter(AudioAsset.kind == "music")
    if channel_id:
        assets_query = assets_query.filter(
            or_(AudioAsset.channel_id == channel_id, AudioAsset.channel_id.is_(None))
        )
    if project_id:
        assets_query = assets_query.filter(
            or_(AudioAsset.project_id == project_id, AudioAsset.project_id.is_(None))
        )
    if query:
        assets_query = assets_query.filter(AudioAsset.title.ilike(f"%{query.strip()}%"))
    assets = assets_query.order_by(AudioAsset.created_at.desc()).limit(limit).all()
    channel_names = {
        channel.id: channel.name for channel in db.query(Channel).filter(Channel.id.in_([a.channel_id for a in assets if a.channel_id])).all()
    } if assets else {}
    items = [
        _local_asset_item(
            asset,
            channel_name=channel_names.get(asset.channel_id or 0, ""),
            destination=destination,
        )
        for asset in assets
    ]
    if not original:
        return items

    # Narration that is attached to a dialogue line but not yet mirrored as an asset.
    line_query = (
        db.query(DialogueLine)
        .join(Scene, DialogueLine.scene_id == Scene.id)
        .join(Episode, Scene.episode_id == Episode.id)
        .join(Project, Episode.project_id == Project.id)
        .filter(DialogueLine.audio_path.is_not(None), DialogueLine.audio_status == "ready")
    )
    if channel_id:
        line_query = line_query.filter(Project.channel_id == channel_id)
    if project_id:
        line_query = line_query.filter(Project.id == project_id)
    if query:
        line_query = line_query.filter(DialogueLine.text.ilike(f"%{query.strip()}%"))
    for line in line_query.order_by(DialogueLine.updated_at.desc()).limit(max(4, limit // 3)).all():
        items.append(
            {
                "key": f"original_audio:line:{line.id}",
                "track_db_id": None,
                "provider": "original_audio",
                "provider_track_id": f"line:{line.id}",
                "title": f"{line.speaker}: {line.text[:70]}",
                "artist": "Narration",
                "artwork_url": "",
                "preview_url": "",
                "preview_media": {"kind": "voice", "id": line.id},
                "source_url": "",
                "duration": line.audio_duration,
                "license": "Original production audio",
                "license_url": "",
                "attribution": "",
                "genres": [],
                "moods": [],
                "tags": ["narration"],
                "is_free": True,
                "commercial_use": True,
                "embed_allowed": True,
                "download_allowed": False,
                "native_only": False,
                "popularity": None,
                "metadata": {"kind": "voice", "path": line.audio_path, "source": "dialogue"},
                "source_label": "Original audio",
                "is_favorite": False,
                "local_asset_id": None,
                "state": "original_audio",
                "state_label": STATE_LABELS["original_audio"],
                "state_detail": "Generated narration for this production.",
                "publishable": True,
            }
        )

    video_query = db.query(Video).filter(Video.final_video_path.is_not(None))
    if channel_id:
        video_query = video_query.filter(Video.channel_id == channel_id)
    if project_id:
        video_query = video_query.filter(Video.project_id == project_id)
    if query:
        video_query = video_query.filter(Video.title.ilike(f"%{query.strip()}%"))
    for video in video_query.order_by(Video.created_at.desc()).limit(max(3, limit // 4)).all():
        items.append(
            {
                "key": f"original_audio:video:{video.id}",
                "track_db_id": None,
                "provider": "original_audio",
                "provider_track_id": f"video:{video.id}",
                "title": f"Audio from {video.title}",
                "artist": "Existing video",
                "artwork_url": "",
                "preview_url": "",
                "preview_media": {"kind": "video", "id": video.id},
                "source_url": "",
                "duration": 0,
                "license": "Original production audio",
                "license_url": "",
                "attribution": "",
                "genres": [],
                "moods": [],
                "tags": ["video audio"],
                "is_free": True,
                "commercial_use": True,
                "embed_allowed": True,
                "download_allowed": False,
                "native_only": False,
                "popularity": None,
                "metadata": {"kind": "video_audio", "path": video.final_video_path, "source": "video"},
                "source_label": "Original audio",
                "is_favorite": False,
                "local_asset_id": None,
                "state": "original_audio",
                "state_label": STATE_LABELS["original_audio"],
                "state_detail": "The audio already inside this rendered video.",
                "publishable": True,
            }
        )
    return items[:limit]


def _recent_items(db: Session, destination: str, limit: int) -> list[dict]:
    rows = (
        db.query(MusicSelection)
        .filter(MusicSelection.provider != "", MusicSelection.provider_track_id != "")
        .order_by(MusicSelection.created_at.desc())
        .limit(limit * 4)
        .all()
    )
    items = []
    seen = set()
    favorite_keys = _favorite_keys(db)
    for row in rows:
        key = f"{row.provider}:{row.provider_track_id}"
        if key in seen:
            continue
        seen.add(key)
        track = db.get(MusicTrack, row.track_id) if row.track_id else None
        if track:
            items.append(_track_dict(track, destination=destination, favorite_keys=favorite_keys))
        else:
            item = {
                "key": key,
                "track_db_id": row.track_id,
                "provider": row.provider,
                "provider_track_id": row.provider_track_id,
                "title": row.track_title,
                "artist": row.artist,
                "artwork_url": row.artwork_url,
                "preview_url": row.preview_url,
                "source_url": row.source_url,
                "duration": row.duration,
                "license": row.license,
                "license_url": row.license_url,
                "attribution": row.attribution,
                "genres": [],
                "moods": [],
                "tags": [],
                "is_free": False,
                "commercial_use": False,
                "embed_allowed": True,
                "download_allowed": False,
                "native_only": row.method == "native",
                "popularity": None,
                "metadata": {"source": "recent_selection"},
                "source_label": PROVIDER_DEFINITIONS.get(row.provider, {}).get("label", row.provider),
                "is_favorite": key in favorite_keys,
                "local_asset_id": row.audio_asset_id,
            }
            item.update(_state_for(item, destination))
            items.append(item)
        if len(items) >= limit:
            break
    return items


def picker_tabs(db: Session) -> list[dict]:
    providers = {item["provider"]: item for item in provider_catalog(db)}
    trending = any(item["trending_available"] for item in providers.values())
    search = any(item["search_available"] for item in providers.values())
    tabs = [
        {
            "key": "for_you",
            "label": "For You",
            "available": True,
            "note": "Your favourites and recent picks, plus real provider results when a source is connected.",
        },
        {
            "key": "trending",
            "label": "Trending",
            "available": trending,
            "note": "Only shown when a provider exposes a real popularity order."
            if trending
            else "No connected provider exposes a real trending chart. Connect Jamendo to enable it.",
        },
        {
            "key": "instagram",
            "label": "Instagram",
            "available": True,
            "native": True,
            "note": "Finish music selection inside Instagram.",
        },
        {
            "key": "youtube",
            "label": "YouTube",
            "available": True,
            "native": True,
            "note": "YouTube Audio Library and Shorts music are selected in YouTube Studio.",
        },
        {
            "key": "sound_collection",
            "label": "Sound Collection",
            "available": True,
            "native": True,
            "note": "Meta Sound Collection is downloaded from Meta and imported into My Library.",
        },
        {
            "key": "original",
            "label": "Original Audio",
            "available": True,
            "note": "Narration, sound effects, other projects and existing video audio.",
        },
        {
            "key": "library",
            "label": "My Library",
            "available": True,
            "note": "Your imported MP3/WAV files with waveform, BPM and rights notes.",
        },
        {
            "key": "favorites",
            "label": "Favourites",
            "available": True,
            "note": "Tracks you saved across every source.",
        },
    ]
    if not search:
        tabs[0]["note"] = "No online music source is connected yet. Your library and original audio are still available."
    return tabs


def guidance_for(tab: str) -> dict | None:
    if tab == "instagram":
        return {
            "title": "Finish music selection inside Instagram",
            "body": "Instagram does not expose its native music catalogue to Katha. Render the video without platform music, then choose the exact track in the Instagram composer. Katha never downloads Instagram audio and never substitutes another track.",
            "steps": [
                "Render and export the video without Instagram catalogue music.",
                "Open the Instagram composer and select the track there.",
                "Keep this reminder attached to the Instagram destination.",
            ],
            "url": "https://www.instagram.com/",
            "action": "Open Instagram",
            "never_substitute": True,
        }
    if tab == "youtube":
        return {
            "title": "Choose music inside YouTube",
            "body": "YouTube Audio Library downloads can be imported into My Library. Popular Shorts music and the Audio Library picker are only available inside YouTube Studio; the Data API upload cannot attach them.",
            "steps": [
                "Use My Library for tracks you downloaded from the official Audio Library.",
                "Render the video without Shorts catalogue music when native selection is required.",
                "Finish the music choice in YouTube Studio and record it in the YouTube destination.",
            ],
            "url": "https://studio.youtube.com/",
            "action": "Open YouTube Studio",
            "never_substitute": True,
        }
    if tab == "sound_collection":
        return {
            "title": "Meta Sound Collection",
            "body": "Meta Sound Collection is Meta's own production library, not Instagram's full licensed catalogue. It has no public search API for this app. Download a track from the official collection where its licence allows and import it into My Library.",
            "steps": [
                "Open the official Meta Sound Collection and review the licence.",
                "Download the track if the licence permits it.",
                "Import it into My Library and add the rights note.",
            ],
            "url": "https://www.facebook.com/sound/collection/",
            "action": "Open Meta Sound Collection",
            "never_substitute": False,
        }
    return None


def search_music(
    db: Session,
    *,
    query: str = "",
    tab: str = "for_you",
    provider: str = "",
    genre: str = "",
    mood: str = "",
    limit: int = 24,
    channel_id: int | None = None,
    project_id: int | None = None,
    destination: str = "local",
) -> dict:
    destination = destination if destination in DESTINATIONS else "local"
    tab = tab if tab in {item["key"] for item in picker_tabs(db)} else "for_you"
    limit = min(max(int(limit or 24), 1), 60)
    query = (query or "").strip()
    favorite_keys = _favorite_keys(db)
    errors: list[str] = []
    items: list[dict] = []

    if tab == "favorites":
        for favorite in db.query(MusicFavorite).order_by(MusicFavorite.created_at.desc()).limit(limit).all():
            track = db.get(MusicTrack, favorite.track_id) if favorite.track_id else None
            if track:
                items.append(_track_dict(track, destination=destination, favorite_keys=favorite_keys))
            else:
                item = {
                    "key": f"{favorite.provider}:{favorite.provider_track_id}",
                    "track_db_id": favorite.track_id,
                    "provider": favorite.provider,
                    "provider_track_id": favorite.provider_track_id,
                    "title": favorite.title,
                    "artist": favorite.artist,
                    "artwork_url": favorite.artwork_url,
                    "preview_url": favorite.preview_url,
                    "source_url": "",
                    "duration": favorite.duration,
                    "license": favorite.license,
                    "license_url": favorite.license_url,
                    "attribution": "",
                    "genres": [],
                    "moods": [],
                    "tags": [],
                    "is_free": False,
                    "commercial_use": False,
                    "embed_allowed": True,
                    "download_allowed": False,
                    "native_only": False,
                    "popularity": None,
                    "metadata": {"source": "favorite"},
                    "source_label": PROVIDER_DEFINITIONS.get(favorite.provider, {}).get("label", favorite.provider),
                    "is_favorite": True,
                    "local_asset_id": None,
                }
                item.update(_state_for(item, destination))
                items.append(item)
    elif tab in {"instagram", "youtube", "sound_collection"}:
        items = []
    elif tab == "library":
        items = _local_tracks(
            db,
            query=query,
            channel_id=channel_id,
            project_id=project_id,
            destination=destination,
            original=False,
            limit=limit,
        )
    elif tab == "original":
        items = _local_tracks(
            db,
            query=query,
            channel_id=channel_id,
            project_id=project_id,
            destination=destination,
            original=True,
            limit=limit,
        )
    elif tab == "trending":
        providers = _online_providers(db, trending=True)
        if not providers:
            errors.append("No connected provider exposes real trending data.")
        for name in providers[:2]:
            try:
                if name == "jamendo":
                    tracks = _jamendo_search(db, query, genre, mood, limit, trending=True)
                else:
                    continue
                rows = _cache_tracks(db, tracks)
                items.extend(_track_dict(row, destination=destination, favorite_keys=favorite_keys) for row in rows)
            except MusicProviderError as exc:
                errors.append(str(exc))
    else:
        # For You and free search combine local favourites/recents with every real source.
        if tab == "for_you" and not query:
            items.extend(_recent_items(db, destination, max(4, limit // 3)))
            for favorite in db.query(MusicFavorite).order_by(MusicFavorite.created_at.desc()).limit(max(4, limit // 3)).all():
                track = db.get(MusicTrack, favorite.track_id) if favorite.track_id else None
                if track:
                    item = _track_dict(track, destination=destination, favorite_keys=favorite_keys)
                    if item["key"] not in {existing["key"] for existing in items}:
                        items.append(item)
            items.extend(
                _local_tracks(
                    db,
                    query="",
                    channel_id=channel_id,
                    project_id=project_id,
                    destination=destination,
                    original=False,
                    limit=max(3, limit // 4),
                )
            )
        local_items = _local_tracks(
            db,
            query=query,
            channel_id=channel_id,
            project_id=project_id,
            destination=destination,
            original=False,
            limit=limit,
        )
        existing = {item["key"] for item in items}
        items.extend(item for item in local_items if item["key"] not in existing)
        names = [provider] if provider else _online_providers(db)
        for name in names:
            if name not in {"openverse", "jamendo"}:
                continue
            try:
                if name == "openverse":
                    tracks = _openverse_search(db, query, genre, mood, limit)
                else:
                    tracks = _jamendo_search(db, query, genre, mood, limit)
                rows = _cache_tracks(db, tracks)
                for row in rows:
                    item = _track_dict(row, destination=destination, favorite_keys=favorite_keys)
                    if item["key"] not in {existing_item["key"] for existing_item in items}:
                        items.append(item)
            except MusicProviderError as exc:
                errors.append(str(exc))

    # Stable de-duplication and truncation.
    unique: list[dict] = []
    seen = set()
    for item in items:
        if item["key"] in seen:
            continue
        seen.add(item["key"])
        unique.append(item)
    return {
        "items": unique[:limit],
        "tabs": picker_tabs(db),
        "providers": provider_catalog(db),
        "guidance": guidance_for(tab),
        "errors": errors,
        "query": query,
        "tab": tab,
        "destination": destination,
        "destination_label": DESTINATIONS[destination],
    }


def toggle_favorite(db: Session, payload: dict) -> dict:
    provider = str(payload.get("provider") or "").strip()
    provider_track_id = str(payload.get("provider_track_id") or "").strip()
    if not provider or not provider_track_id:
        raise MusicProviderError("Choose a track before saving a favourite.")
    favorite = (
        db.query(MusicFavorite)
        .filter(
            MusicFavorite.provider == provider,
            MusicFavorite.provider_track_id == provider_track_id,
        )
        .first()
    )
    if favorite and payload.get("remove"):
        db.delete(favorite)
        db.commit()
        return {"ok": True, "favorite": False}
    track = None
    if payload.get("track_db_id"):
        track = db.get(MusicTrack, int(payload["track_db_id"]))
    if not track and provider not in {"my_library", "original_audio"}:
        track = (
            db.query(MusicTrack)
            .filter(MusicTrack.provider == provider, MusicTrack.provider_track_id == provider_track_id)
            .first()
        )
    if not favorite:
        favorite = MusicFavorite(provider=provider, provider_track_id=provider_track_id)
        db.add(favorite)
    favorite.track_id = track.id if track else None
    favorite.title = str(payload.get("title") or (track.title if track else ""))[:300]
    favorite.artist = str(payload.get("artist") or (track.artist if track else ""))[:300]
    favorite.artwork_url = str(payload.get("artwork_url") or (track.artwork_url if track else ""))[:2000]
    favorite.preview_url = str(payload.get("preview_url") or (track.preview_url if track else ""))[:2000]
    favorite.duration = float(payload.get("duration") or (track.duration if track else 0) or 0)
    favorite.license = str(payload.get("license") or (track.license if track else ""))[:160]
    favorite.license_url = str(payload.get("license_url") or (track.license_url if track else ""))[:1000]
    favorite.metadata_json = {
        **(favorite.metadata_json or {}),
        **(payload.get("metadata") or {}),
        "provider": provider,
        "provider_track_id": provider_track_id,
    }
    db.commit()
    db.refresh(favorite)
    return {
        "ok": True,
        "favorite": True,
        "id": favorite.id,
        "provider": favorite.provider,
        "provider_track_id": favorite.provider_track_id,
    }


def _resolve_track(db: Session, payload: dict) -> MusicTrack | None:
    if payload.get("track_db_id"):
        track = db.get(MusicTrack, int(payload["track_db_id"]))
        if not track:
            raise MusicProviderError("This cached track no longer exists. Search for it again.")
        return track
    provider = str(payload.get("provider") or "")
    provider_track_id = str(payload.get("provider_track_id") or "")
    if provider and provider_track_id:
        return (
            db.query(MusicTrack)
            .filter(MusicTrack.provider == provider, MusicTrack.provider_track_id == provider_track_id)
            .first()
        )
    return None


def _resolve_asset(db: Session, payload: dict) -> AudioAsset | None:
    asset_id = payload.get("audio_asset_id") or payload.get("local_asset_id")
    if asset_id:
        asset = db.get(AudioAsset, int(asset_id))
        if not asset:
            raise MusicProviderError("The selected local audio file no longer exists.")
        return asset
    if payload.get("provider") == "my_library" and payload.get("provider_track_id"):
        try:
            asset = db.get(AudioAsset, int(payload["provider_track_id"]))
        except (TypeError, ValueError):
            asset = None
        if asset:
            return asset
    return None


def _resolve_original(db: Session, payload: dict) -> dict | None:
    """Resolve narration lines and existing video audio into selectable source paths."""
    if payload.get("provider") != "original_audio":
        return None
    provider_track_id = str(payload.get("provider_track_id") or "")
    if provider_track_id.startswith("line:"):
        try:
            line_id = int(provider_track_id.split(":", 1)[1])
        except ValueError as exc:
            raise MusicProviderError("This narration reference is not valid.") from exc
        line = db.get(DialogueLine, line_id)
        if not line or not line.audio_path or not Path(line.audio_path).exists():
            raise MusicProviderError("The narration audio for this line is missing. Generate it again first.")
        return {
            "dialogue_line_id": line.id,
            "title": f"{line.speaker}: {line.text[:80]}",
            "artist": "Narration",
            "duration": float(line.audio_duration or 0),
            "path": line.audio_path,
            "kind": "voice",
        }
    if provider_track_id.startswith("video:"):
        try:
            source_video_id = int(provider_track_id.split(":", 1)[1])
        except ValueError as exc:
            raise MusicProviderError("This video audio reference is not valid.") from exc
        source_video = db.get(Video, source_video_id)
        if not source_video or not source_video.final_video_path or not Path(source_video.final_video_path).exists():
            raise MusicProviderError("The rendered video for this audio reference is missing.")
        try:
            info = probe(source_video.final_video_path)
        except MediaToolError as exc:
            raise MusicProviderError(f"The video audio could not be read: {exc}") from exc
        if not info.get("has_audio"):
            raise MusicProviderError("This video has no audio track to reuse.")
        return {
            "dialogue_line_id": None,
            "title": f"Audio from {source_video.title}",
            "artist": "Existing video",
            "duration": float(info.get("duration") or 0),
            "path": source_video.final_video_path,
            "kind": "video_audio",
            "source_video_id": source_video.id,
        }
    return None


def _selection_state(
    *,
    provider: str,
    track: MusicTrack | None,
    asset: AudioAsset | None,
    destination: str,
    commercial_use: bool,
    native_only: bool,
) -> tuple[str, str, str]:
    if provider == "original_audio" or (asset and asset.kind in {"voice", "sfx"}):
        return "original_audio", "embed", "ready"
    if provider == "instagram_audio" or (track and track.provider == "instagram_audio"):
        return "native_app_selection", "native", "native_selection_required"
    if provider == "youtube_audio_library":
        return "native_app_selection", "native", "native_selection_required"
    if provider == "meta_sound_collection":
        return "native_app_selection", "native", "native_selection_required"
    if native_only:
        return "native_app_selection", "native", "native_selection_required"
    if not commercial_use:
        return "licence_check", "embed", "needs_review"
    if asset:
        return "ready_to_embed", "embed", "ready"
    return "ready_to_embed", "embed", "needs_local_audio"


def create_selection(db: Session, payload: dict) -> MusicSelection:
    destination = str(payload.get("destination") or "local")
    if destination not in DESTINATIONS:
        raise MusicProviderError("Choose Local, YouTube or Instagram as the destination.")
    project = db.get(Project, int(payload["project_id"])) if payload.get("project_id") else None
    video = db.get(Video, int(payload["video_id"])) if payload.get("video_id") else None
    channel_id = payload.get("channel_id") or (project.channel_id if project else None) or (video.channel_id if video else None)
    channel = db.get(Channel, int(channel_id)) if channel_id else None
    if project and channel and project.channel_id != channel.id:
        raise MusicProviderError("The project belongs to a different channel.")
    if video and project and video.project_id and video.project_id != project.id:
        raise MusicProviderError("The video belongs to a different project.")

    track = _resolve_track(db, payload)
    asset = _resolve_asset(db, payload)
    original = _resolve_original(db, payload)
    provider = str(
        payload.get("provider")
        or (track.provider if track else "my_library" if asset else "original_audio" if original else "")
    )
    if provider in {"", "local"}:
        provider = "my_library" if asset else ""
    native_provider = provider in {"instagram_audio", "youtube_audio_library", "meta_sound_collection"}
    requested_method = payload.get("method")
    native_handoff = native_provider and (requested_method == "native" or not track)
    if not track and not asset and not original and not native_handoff:
        raise MusicProviderError("Choose a track from the music picker first.")

    commercial_use = bool(track.commercial_use) if track else bool(payload.get("commercial_use", True))
    native_only = bool(track.native_only) if track else (native_provider or bool(payload.get("native_only", False)))
    state, method, status = _selection_state(
        provider=provider,
        track=track,
        asset=asset,
        destination=destination,
        commercial_use=commercial_use,
        native_only=native_only,
    )
    if requested_method in {"embed", "native", "preview"}:
        method = str(requested_method)
        if method == "native":
            status = "native_selection_required"
        elif method == "preview":
            status = "preview_only"
    if payload.get("materialize") and method == "embed" and not asset and track and track.download_allowed:
        asset = materialize_track(db, track, channel_id=channel_id, project_id=project.id if project else None)
        status = "ready"

    existing = (
        db.query(MusicSelection)
        .filter(
            MusicSelection.destination == destination,
            MusicSelection.video_id == (video.id if video else None),
            MusicSelection.project_id == (project.id if project else None),
        )
        .order_by(MusicSelection.created_at.desc())
        .first()
    )
    if existing and payload.get("replace") is not True:
        raise MusicProviderError(
            "This destination already has a music choice. Confirm replacement instead of silently reusing or swapping a track."
        )
    if existing:
        db.delete(existing)
        db.flush()

    start = max(0.0, float(payload.get("start_time") or 0))
    end = max(0.0, float(payload.get("end_time") or 0))
    duration = float(
        track.duration if track else asset.duration if asset else original.get("duration", 0) if original else 0
    )
    if duration and (end <= start or end > duration + 1):
        end = duration
    if end <= start and duration:
        end = duration
    provider_label = PROVIDER_DEFINITIONS.get(provider, {}).get("label", provider)
    track_title = (
        track.title
        if track
        else asset.title
        if asset
        else original.get("title")
        if original
        else str(payload.get("title") or provider_label)
    )[:300]
    artist = (
        track.artist
        if track
        else "Local project"
        if asset
        else original.get("artist")
        if original
        else str(payload.get("artist") or "Official app")
    )[:300]
    metadata = {
        "state": state,
        "state_label": STATE_LABELS.get(state, state),
        "provider_label": provider_label,
        "track_metadata": (track.metadata_json if track else asset.metadata_json if asset else {}),
        "destination_label": DESTINATIONS[destination],
        "created_from": payload.get("created_from") or "music_picker",
    }
    if original:
        metadata["original_audio_path"] = original["path"]
        metadata["original_audio_kind"] = original["kind"]
        if original.get("source_video_id"):
            metadata["source_video_id"] = original["source_video_id"]
    selection = MusicSelection(
        channel_id=channel.id if channel else None,
        style_id=payload.get("style_id"),
        project_id=project.id if project else None,
        video_id=video.id if video else None,
        destination=destination,
        provider=provider,
        track_id=track.id if track else None,
        provider_track_id=(track.provider_track_id if track else str(asset.id) if asset else str(payload.get("provider_track_id") or "")),
        track_title=track_title,
        artist=artist,
        artwork_url=(track.artwork_url if track else "")[:2000],
        preview_url=(track.preview_url if track else "")[:2000],
        duration=duration,
        license=(track.license if track else asset.rights_note if asset else "Original production audio" if original else "")[:160],
        license_url=(track.license_url if track else "")[:1000],
        attribution=(track.attribution if track else "")[:2000],
        source_url=(track.source_url if track else "")[:2000],
        start_time=start,
        end_time=end,
        volume=min(max(float(payload.get("volume") or 0.22), 0), 1),
        fade_in=max(0.0, float(payload.get("fade_in") if payload.get("fade_in") is not None else 0.8)),
        fade_out=max(0.0, float(payload.get("fade_out") if payload.get("fade_out") is not None else 1.2)),
        ducking=bool(payload.get("ducking", True)),
        method=method,
        status=status,
        audio_asset_id=asset.id if asset else None,
        dialogue_line_id=original.get("dialogue_line_id") if original else None,
        native_audio_id=str(payload.get("native_audio_id") or "")[:300],
        rights_note=(
            str(payload.get("rights_note") or "")
            or (track.license if track else "")
            or (asset.rights_note if asset else "")
            or ("Original production audio" if original else "")
        )[:2000],
        metadata_json=metadata,
    )
    db.add(selection)
    db.commit()
    db.refresh(selection)
    return selection


def update_selection(db: Session, selection: MusicSelection, payload: dict) -> MusicSelection:
    allowed = {
        "start_time",
        "end_time",
        "volume",
        "fade_in",
        "fade_out",
        "ducking",
        "rights_note",
        "native_audio_id",
        "status",
        "method",
        "destination",
        "metadata",
    }
    if "destination" in payload and payload["destination"] not in DESTINATIONS:
        raise MusicProviderError("Choose Local, YouTube or Instagram as the destination.")
    if selection.method == "native" and payload.get("method") == "embed":
        raise MusicRightsError("This provider only permits native selection in its own app.")
    changed = False
    for field, value in payload.items():
        if field not in allowed or value is None:
            continue
        if field == "metadata":
            selection.metadata_json = {**(selection.metadata_json or {}), **value}
        elif field == "destination":
            selection.destination = value
        else:
            setattr(selection, field, value)
        changed = True
    if changed:
        selection.render_status = ""
        selection.render_error = ""
    db.commit()
    db.refresh(selection)
    return selection


def delete_selection(db: Session, selection: MusicSelection) -> None:
    db.delete(selection)
    db.commit()


def materialize_track(
    db: Session,
    track: MusicTrack,
    *,
    channel_id: int | None = None,
    project_id: int | None = None,
) -> AudioAsset:
    if track.native_only or track.provider in {
        "instagram_audio",
        "youtube_audio_library",
        "meta_sound_collection",
    }:
        raise MusicRightsError("This provider only permits selection in its own app. Katha will not download it.")
    if not track.download_allowed:
        raise MusicRightsError("The provider does not permit downloading this track.")
    if not track.preview_url:
        raise MusicProviderError("This track has no downloadable audio URL.")
    roots = get_storage_roots(db)
    target_dir = Path(roots["music_root"]) / "Online" / slugify(track.provider, "source")
    target_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(track.preview_url.split("?")[0]).suffix.lower()
    if suffix not in {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}:
        suffix = ".mp3"
    target = unique_path(target_dir, safe_filename(f"{track.artist} - {track.title}{suffix}"))
    try:
        with httpx.stream(
            "GET",
            track.preview_url,
            headers=_headers(),
            timeout=60,
            follow_redirects=True,
        ) as response:
            if response.status_code >= 400:
                raise MusicProviderError(f"The provider refused the download ({response.status_code}).")
            size = 0
            with target.open("wb") as handle:
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > 80 * 1024 * 1024:
                        raise MusicProviderError("The provider file is too large to import.")
                    handle.write(chunk)
    except httpx.HTTPError as exc:
        if target.exists():
            target.unlink(missing_ok=True)
        raise MusicProviderError(f"Could not download this track: {exc}") from exc
    try:
        info = probe(target)
    except MediaToolError as exc:
        target.unlink(missing_ok=True)
        raise MusicProviderError(f"The downloaded file is not readable audio: {exc}") from exc
    if not info.get("has_audio"):
        target.unlink(missing_ok=True)
        raise MusicProviderError("The downloaded file has no audio stream.")
    asset = AudioAsset(
        channel_id=channel_id,
        project_id=project_id,
        kind="music",
        title=track.title[:300],
        path=str(target),
        duration=float(info.get("duration") or track.duration or 0),
        tags=track.tags or [],
        rights_note=(track.attribution or track.license or "Provider licence requires verification.")[:2000],
        metadata_json={
            "source": "online_provider",
            "provider": track.provider,
            "provider_track_id": track.provider_track_id,
            "license": track.license,
            "license_url": track.license_url,
            "attribution": track.attribution,
            "source_url": track.source_url,
            "commercial_use": track.commercial_use,
            "downloaded_at": iso(utcnow()),
        },
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


def _selection_music_path(db: Session, selection: MusicSelection) -> Path:
    if selection.audio_asset_id:
        asset = db.get(AudioAsset, selection.audio_asset_id)
        if asset and Path(asset.path).exists():
            return Path(asset.path)
    if selection.dialogue_line_id:
        line = db.get(DialogueLine, selection.dialogue_line_id)
        if line and line.audio_path and Path(line.audio_path).exists():
            return Path(line.audio_path)
    original_path = (selection.metadata_json or {}).get("original_audio_path")
    if original_path:
        source = Path(str(original_path))
        if source.exists():
            if source.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
                target_dir = config.upload_dir / "music_mixes"
                target_dir.mkdir(parents=True, exist_ok=True)
                target = target_dir / f"original-video-{selection.id}.m4a"
                if not target.exists():
                    try:
                        run_ffmpeg(
                            ["-i", str(source), "-vn", "-c:a", "aac", "-b:a", "192k", str(target)],
                            timeout=1800,
                        )
                    except MediaToolError as exc:
                        raise MusicProviderError(f"The video audio could not be extracted: {exc}") from exc
                return target
            return source
    materialized = (selection.metadata_json or {}).get("materialized_asset_id")
    if materialized:
        asset = db.get(AudioAsset, int(materialized))
        if asset and Path(asset.path).exists():
            return Path(asset.path)
    raise MusicProviderError(
        "This selection has no local audio file. Choose a downloadable track or import the track into My Library first."
    )


def _preview_source_video(db: Session, selection: MusicSelection, video_id: int | None) -> Video | None:
    if video_id:
        video = db.get(Video, video_id)
        if video:
            return video
    if selection.video_id:
        video = db.get(Video, selection.video_id)
        if video:
            return video
    if selection.project_id:
        return (
            db.query(Video)
            .filter(Video.project_id == selection.project_id, Video.final_video_path.is_not(None))
            .order_by(Video.created_at.desc())
            .first()
        )
    return None


def _music_filter(selection: MusicSelection, seconds: float, *, with_fades: bool = True) -> str:
    start = max(0.0, float(selection.start_time or 0))
    end = float(selection.end_time or 0)
    segment = seconds
    if end > start:
        segment = min(seconds, end - start)
    filters = [f"atrim=start={start:.3f}:end={start + segment:.3f}", "asetpts=PTS-STARTPTS"]
    fade_in = min(float(selection.fade_in or 0), segment / 2)
    fade_out = min(float(selection.fade_out or 0), segment / 2)
    if with_fades and fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
    if with_fades and fade_out > 0:
        filters.append(f"afade=t=out:st={max(0.0, segment - fade_out):.3f}:d={fade_out:.3f}")
    filters.append(f"volume={max(0.0, min(float(selection.volume or 0.22), 1.0)):.3f}")
    filters.append(f"apad=whole_dur={segment:.3f}")
    return ",".join(filters)


def render_selection_preview(
    db: Session,
    selection: MusicSelection,
    *,
    video_id: int | None = None,
    seconds: float = 45,
) -> dict:
    music_path = _selection_music_path(db, selection)
    video = _preview_source_video(db, selection, video_id)
    seconds = min(max(float(seconds or 45), 5), 120)
    preview_dir = config.upload_dir / "music_previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    output = preview_dir / f"selection-{selection.id}-{utcnow().strftime('%Y%m%d-%H%M%S')}.mp4"
    music_filter = _music_filter(selection, seconds)
    try:
        if video and video.final_video_path and Path(video.final_video_path).exists():
            info = probe(video.final_video_path)
            has_audio = bool(info.get("has_audio"))
            if has_audio and selection.ducking:
                filter_complex = (
                    f"[1:a]{music_filter}[music];"
                    "[0:a]asplit=2[voice][side];"
                    "[music][side]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];"
                    "[voice][ducked]amix=inputs=2:duration=first:normalize=0,"
                    f"apad=whole_dur={seconds:.3f}[aout]"
                )
            elif has_audio:
                filter_complex = (
                    f"[1:a]{music_filter}[music];"
                    "[0:a][music]amix=inputs=2:duration=first:normalize=0,"
                    f"apad=whole_dur={seconds:.3f}[aout]"
                )
            else:
                filter_complex = f"[1:a]{music_filter}[aout]"
            args = [
                "-i",
                video.final_video_path,
                "-i",
                str(music_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-t",
                f"{seconds:.3f}",
                "-movflags",
                "+faststart",
                str(output),
            ]
            run_ffmpeg(args, timeout=900)
            mode = "video"
        else:
            output = output.with_suffix(".m4a")
            args = [
                "-i",
                str(music_path),
                "-af",
                music_filter,
                "-t",
                f"{seconds:.3f}",
                "-vn",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output),
            ]
            run_ffmpeg(args, timeout=600)
            mode = "audio"
    except (MediaToolError, MusicProviderError) as exc:
        selection.render_status = "failed"
        selection.render_error = str(exc)[:2000]
        db.commit()
        raise MusicProviderError(f"The music preview could not be rendered: {exc}") from exc
    metadata = {**(selection.metadata_json or {})}
    metadata["preview_path"] = str(output)
    metadata["preview_mode"] = mode
    metadata["preview_rendered_at"] = iso(utcnow())
    selection.metadata_json = metadata
    selection.render_status = "preview_ready"
    selection.render_error = ""
    db.commit()
    return {
        "ok": True,
        "selection_id": selection.id,
        "mode": mode,
        "path": str(output),
        "seconds": seconds,
        "video_id": video.id if video else None,
        "ducking": bool(selection.ducking),
    }


def apply_selection_to_video(
    db: Session,
    selection: MusicSelection,
    video_path: str | Path,
    output_path: str | Path | None = None,
) -> dict:
    """Embed a destination-scoped music selection into an existing render.

    The original file is replaced atomically only after FFmpeg succeeds. If the
    mix fails, the caller keeps the original render and records the error.
    """
    source = Path(video_path)
    if not source.exists():
        raise MusicProviderError("The rendered video file could not be found.")
    music_path = _selection_music_path(db, selection)
    info = probe(source)
    duration = float(info.get("duration") or 0)
    if duration <= 0:
        raise MusicProviderError("The rendered video duration could not be read.")
    target = Path(output_path) if output_path else source
    temp = target.with_name(f"{target.stem}.music{target.suffix or '.mp4'}")
    music_filter = _music_filter(selection, duration)
    has_audio = bool(info.get("has_audio"))
    if has_audio and selection.ducking:
        filter_complex = (
            f"[1:a]{music_filter}[music];"
            "[0:a]asplit=2[voice][side];"
            "[music][side]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];"
            "[voice][ducked]amix=inputs=2:duration=first:normalize=0,"
            f"apad=whole_dur={duration:.3f}[aout]"
        )
    elif has_audio:
        filter_complex = (
            f"[1:a]{music_filter}[music];"
            "[0:a][music]amix=inputs=2:duration=first:normalize=0,"
            f"apad=whole_dur={duration:.3f}[aout]"
        )
    else:
        filter_complex = f"[1:a]{music_filter}[aout]"
    try:
        run_ffmpeg(
            [
                "-i",
                str(source),
                "-i",
                str(music_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-t",
                f"{duration:.3f}",
                "-movflags",
                "+faststart",
                str(temp),
            ],
            timeout=3600,
        )
        os.replace(temp, target)
    except MediaToolError as exc:
        temp.unlink(missing_ok=True)
        selection.render_status = "failed"
        selection.render_error = str(exc)[:2000]
        db.commit()
        raise MusicProviderError(f"Music could not be embedded in the render: {exc}") from exc
    selection.rendered_path = str(target)
    selection.render_status = "ready"
    selection.render_error = ""
    metadata = {**(selection.metadata_json or {})}
    metadata["embedded_at"] = iso(utcnow())
    metadata["embedded_in"] = str(target)
    selection.metadata_json = metadata
    db.commit()
    return {"ok": True, "selection_id": selection.id, "path": str(target), "duration": duration}


def render_selection_audio(db: Session, selection: MusicSelection, *, seconds: float | None = None) -> dict:
    music_path = _selection_music_path(db, selection)
    video = _preview_source_video(db, selection, None)
    duration = float(seconds or 0)
    if duration <= 0 and video and video.final_video_path and Path(video.final_video_path).exists():
        try:
            duration = float(probe(video.final_video_path).get("duration") or 0)
        except MediaToolError:
            duration = 0
    if duration <= 0:
        duration = float(selection.end_time or 0) - float(selection.start_time or 0)
    if duration <= 0:
        duration = 60
    duration = min(max(duration, 1), 1800)
    mix_dir = config.upload_dir / "music_mixes"
    mix_dir.mkdir(parents=True, exist_ok=True)
    output = mix_dir / f"selection-{selection.id}.m4a"
    music_filter = _music_filter(selection, duration)
    try:
        if video and video.final_video_path and Path(video.final_video_path).exists():
            info = probe(video.final_video_path)
            if info.get("has_audio") and selection.ducking:
                filter_complex = (
                    f"[1:a]{music_filter}[music];"
                    "[0:a]asplit=2[voice][side];"
                    "[music][side]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];"
                    "[voice][ducked]amix=inputs=2:duration=first:normalize=0,"
                    f"apad=whole_dur={duration:.3f}[aout]"
                )
            elif info.get("has_audio"):
                filter_complex = (
                    f"[1:a]{music_filter}[music];"
                    "[0:a][music]amix=inputs=2:duration=first:normalize=0,"
                    f"apad=whole_dur={duration:.3f}[aout]"
                )
            else:
                filter_complex = f"[1:a]{music_filter}[aout]"
            args = [
                "-i",
                video.final_video_path,
                "-i",
                str(music_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "[aout]",
                "-t",
                f"{duration:.3f}",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output),
            ]
        else:
            args = [
                "-i",
                str(music_path),
                "-af",
                music_filter,
                "-t",
                f"{duration:.3f}",
                "-vn",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output),
            ]
        run_ffmpeg(args, timeout=1800)
    except MediaToolError as exc:
        selection.render_status = "failed"
        selection.render_error = str(exc)[:2000]
        db.commit()
        raise MusicProviderError(f"The music mix could not be rendered: {exc}") from exc
    selection.rendered_path = str(output)
    selection.render_status = "ready"
    selection.render_error = ""
    db.commit()
    return {"ok": True, "selection_id": selection.id, "path": str(output), "duration": duration}


def destination_selections(
    db: Session,
    *,
    project_id: int | None = None,
    video_id: int | None = None,
    channel_id: int | None = None,
) -> list[MusicSelection]:
    query = db.query(MusicSelection)
    if project_id:
        query = query.filter(MusicSelection.project_id == project_id)
    if video_id:
        query = query.filter(MusicSelection.video_id == video_id)
    if channel_id:
        query = query.filter(MusicSelection.channel_id == channel_id)
    return query.order_by(MusicSelection.created_at.desc()).all()


def selection_for_publication(db: Session, video_id: int, platform: str) -> MusicSelection | None:
    return (
        db.query(MusicSelection)
        .filter(MusicSelection.video_id == video_id, MusicSelection.destination == platform)
        .order_by(MusicSelection.created_at.desc())
        .first()
    )


def handoff_for(selection: MusicSelection) -> dict:
    provider = selection.provider
    if selection.method == "native" or provider in {
        "instagram_audio",
        "youtube_audio_library",
        "meta_sound_collection",
    }:
        if selection.destination == "instagram":
            return {
                "required": True,
                "platform": "instagram",
                "title": "Finish music selection inside Instagram",
                "body": "Upload the video without catalogue music, then select the exact track in the Instagram composer. Katha keeps this reminder and will not substitute another track.",
                "url": "https://www.instagram.com/",
                "native_audio_id": selection.native_audio_id,
                "track_title": selection.track_title,
            }
        if selection.destination == "youtube":
            return {
                "required": True,
                "platform": "youtube",
                "title": "Finish music selection in YouTube Studio",
                "body": "The YouTube Data API upload cannot attach Audio Library or Shorts catalogue music. Add the exact track in YouTube Studio after upload.",
                "url": "https://studio.youtube.com/",
                "native_audio_id": selection.native_audio_id,
                "track_title": selection.track_title,
            }
        return {
            "required": True,
            "platform": selection.destination,
            "title": "Native app selection required",
            "body": "Select the track in the official app before publishing.",
            "url": "",
            "native_audio_id": selection.native_audio_id,
            "track_title": selection.track_title,
        }
    return {
        "required": False,
        "platform": selection.destination,
        "title": "Music is embedded in the render",
        "body": "This selection uses a local or licensed file that can be embedded in the video.",
        "url": "",
        "native_audio_id": "",
        "track_title": selection.track_title,
    }
