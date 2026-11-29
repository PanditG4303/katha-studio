from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from .config import DEFAULT_DIRS, config
from .models import AppSetting, MusicProviderSetting, Provider


def seed_defaults(db: Session) -> None:
    providers = [
        {
            "provider": "zen",
            "label": "OpenCode Zen",
            "enabled": True,
            "base_url": "https://opencode.ai/inference/openai/v1",
            "models_url": "https://opencode.ai/inference/v1/models",
            "credential_ref": "zen_api_key",
        },
        {
            "provider": "openrouter",
            "label": "OpenRouter",
            "enabled": True,
            "base_url": "https://openrouter.ai/api/v1",
            "models_url": "https://openrouter.ai/api/v1/models",
            "credential_ref": "openrouter_api_key",
        },
        {
            "provider": "anthropic",
            "label": "Anthropic (Claude API)",
            "enabled": True,
            "base_url": "https://api.anthropic.com/v1",
            "models_url": "https://api.anthropic.com/v1/models",
            "credential_ref": "anthropic_api_key",
        },
        {
            "provider": "elevenlabs",
            "label": "ElevenLabs",
            "enabled": True,
            "base_url": "https://api.elevenlabs.io/v1",
            "models_url": "https://api.elevenlabs.io/v1/models",
            "credential_ref": "elevenlabs_api_key",
        },
        {
            "provider": "windows_sapi",
            "label": "Windows Local Voice",
            "enabled": True,
            "base_url": "",
            "models_url": "",
            "credential_ref": "",
            "config": {"note": "Uses installed Windows voices. Works offline; voice quality varies."},
        },
    ]
    for item in providers:
        existing = db.query(Provider).filter(Provider.provider == item["provider"]).first()
        if not existing:
            db.add(Provider(**item))

    music_providers = [
        {
            "provider": "openverse",
            "label": "Openverse (open-licence audio)",
            "enabled": True,
            "status": "available",
            "config": {
                "note": "Public Openverse audio API. Licences and attribution are returned by the provider.",
                "docs_url": "https://api.openverse.org/v1/audio/",
            },
        },
        {
            "provider": "jamendo",
            "label": "Jamendo (licensed catalogue)",
            "enabled": True,
            "status": "needs_config",
            "credential_ref": "jamendo_client_id",
            "config": {
                "note": "Add a Jamendo client ID in the music source settings to search its licensed catalogue.",
                "docs_url": "https://developer.jamendo.com/v3.0",
            },
        },
        {
            "provider": "youtube_audio_library",
            "label": "YouTube Audio Library",
            "enabled": True,
            "status": "native_only",
            "config": {
                "note": "YouTube does not publish an Audio Library search API. Download eligible tracks from the official library and import them into My Library, or add Shorts music inside YouTube.",
                "docs_url": "https://www.youtube.com/audiolibrary",
            },
        },
        {
            "provider": "instagram_audio",
            "label": "Instagram audio",
            "enabled": True,
            "status": "native_only",
            "config": {
                "note": "Instagram does not expose its native music catalogue to this app. Finish music selection inside Instagram; Katha stores the reminder and never downloads the track.",
                "docs_url": "https://help.instagram.com/",
            },
        },
        {
            "provider": "meta_sound_collection",
            "label": "Meta Sound Collection",
            "enabled": True,
            "status": "manual_import",
            "config": {
                "note": "Meta Sound Collection has no public search API for this app. Download tracks from the official collection where its licence allows, then import them into My Library.",
                "docs_url": "https://www.facebook.com/sound/collection/",
            },
        },
    ]
    for item in music_providers:
        existing = db.query(MusicProviderSetting).filter(MusicProviderSetting.provider == item["provider"]).first()
        if not existing:
            db.add(MusicProviderSetting(**item))

    settings = {
        "storage_roots": {
            "workspace_root": str(config.workspace_dir),
            "channels_root": str(DEFAULT_DIRS["channels_root"]),
            "packages_root": str(DEFAULT_DIRS["packages_root"]),
            "outputs_root": str(DEFAULT_DIRS["outputs_root"]),
            "assets_root": str(DEFAULT_DIRS["assets_root"]),
            "music_root": str(DEFAULT_DIRS["music_root"]),
            "imports_root": str(DEFAULT_DIRS["imports_root"]),
        },
        "watcher_enabled": True,
        "watcher_interval_seconds": 20,
        "timezone": "local",
        "theme": "light",
        "default_provider": "zen",
        "default_language": "Hindi",
        "youtube_category": "24",
        "onboarding_complete": False,
    }
    for key, value in settings.items():
        if not db.query(AppSetting).filter(AppSetting.key == key).first():
            db.add(AppSetting(key=key, value=value))
    db.commit()

    for path in DEFAULT_DIRS.values():
        Path(path).mkdir(parents=True, exist_ok=True)

    # New in the animation-agent upgrade. Both are idempotent and preserve
    # existing rows, profiles and user edits.
    from .services.browser_manager import ensure_profiles
    from .services.skills import ensure_builtin_skills

    ensure_builtin_skills(db)
    ensure_profiles(db)
    from .services.styles import ensure_all_styles

    ensure_all_styles(db)
