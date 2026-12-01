from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import (
    Channel,
    ChannelPlaybook,
    ChannelReference,
    ChannelStyle,
    ContentTemplate,
    MusicSelection,
    Project,
    ReferenceAnalysis,
    VoiceProfile,
)
from ..utils import safe_filename, slugify, write_json
from . import ai, styles
from .workspace import get_storage_roots

logger = logging.getLogger(__name__)

FORMAT_LIBRARY: dict[str, dict[str, Any]] = {
    "long_form_16x9": {
        "key": "long_form_16x9",
        "label": "16:9 long-form",
        "aliases": ["16:9 long-form", "long-form", "long form", "long_form", "16:9"],
        "description": "A complete widescreen story episode, usually published on YouTube.",
        "aspect_ratio": "16:9",
        "resolution": "1920x1080",
        "fps": 24,
        "target_duration_seconds": 480,
        "scene_count": 8,
        "platforms": ["youtube"],
        "pipeline": ["research", "script", "voice", "images", "animation", "review", "publish"],
        "hook_window_seconds": 15,
        "script_beats": [
            "Cold open with the central question or image",
            "Establish the world, time and stakes",
            "First turn: a discovery or decision",
            "Complication and rising pressure",
            "Midpoint revelation",
            "Cost of the choice",
            "Climax built from the opening image",
            "Resolution and a quiet closing thought",
        ],
    },
    "shorts_9x16": {
        "key": "shorts_9x16",
        "label": "9:16 short",
        "aliases": ["9:16 short", "short", "shorts", "youtube short", "9:16"],
        "description": "A vertical short with a fast hook and one clear payoff.",
        "aspect_ratio": "9:16",
        "resolution": "1080x1920",
        "fps": 30,
        "target_duration_seconds": 45,
        "scene_count": 5,
        "platforms": ["youtube", "instagram"],
        "pipeline": ["hook", "script", "voice", "images", "animation", "review", "publish"],
        "hook_window_seconds": 2,
        "script_beats": [
            "Instant hook: the most surprising image or line",
            "Context in one sentence",
            "Escalation with a visual turn",
            "Payoff that resolves the hook",
            "Loop or invitation to watch the full story",
        ],
    },
    "reels_9x16": {
        "key": "reels_9x16",
        "label": "9:16 reel",
        "aliases": ["9:16 reel", "reel", "reels", "instagram reel"],
        "description": "A vertical Instagram reel built for retention and native music selection.",
        "aspect_ratio": "9:16",
        "resolution": "1080x1920",
        "fps": 30,
        "target_duration_seconds": 30,
        "scene_count": 4,
        "platforms": ["instagram"],
        "pipeline": ["hook", "script", "voice", "images", "animation", "review", "instagram_handoff"],
        "hook_window_seconds": 2,
        "script_beats": [
            "Hook in the first frame",
            "One escalating idea",
            "Visual or emotional turn",
            "Payoff and save/share prompt",
        ],
    },
    "square_1x1": {
        "key": "square_1x1",
        "label": "1:1 square",
        "aliases": ["1:1 square", "square", "1:1"],
        "description": "A square cut for feed posts and cross-posting.",
        "aspect_ratio": "1:1",
        "resolution": "1080x1080",
        "fps": 30,
        "target_duration_seconds": 60,
        "scene_count": 5,
        "platforms": ["instagram", "youtube"],
        "pipeline": ["script", "voice", "images", "animation", "review", "publish"],
        "hook_window_seconds": 3,
        "script_beats": [
            "Immediate visual hook",
            "Single clear premise",
            "Two supporting beats",
            "Payoff and call to action",
        ],
    },
    "portrait_4x5": {
        "key": "portrait_4x5",
        "label": "4:5 portrait",
        "aliases": ["4:5 portrait", "portrait", "4:5"],
        "description": "A tall feed format with more room for faces and captions.",
        "aspect_ratio": "4:5",
        "resolution": "1080x1350",
        "fps": 30,
        "target_duration_seconds": 60,
        "scene_count": 5,
        "platforms": ["instagram", "youtube"],
        "pipeline": ["script", "voice", "images", "animation", "review", "publish"],
        "hook_window_seconds": 3,
        "script_beats": [
            "Visual hook",
            "Premise",
            "Escalation",
            "Payoff",
        ],
    },
}

LANGUAGE_WORDS = [
    "Hindi",
    "English",
    "Hinglish",
    "Tamil",
    "Telugu",
    "Bengali",
    "Marathi",
    "Gujarati",
    "Kannada",
    "Malayalam",
    "Punjabi",
    "Urdu",
    "Odia",
    "Assamese",
]

CATEGORY_WORDS = {
    "Storytelling": ["story", "kahani", "folk", "tale", "narrative"],
    "Mythology": ["myth", "mythology", "purana", "epic", "ramayana", "mahabharata"],
    "History": ["history", "historical", "heritage"],
    "Education": ["education", "explainer", "learn", "science", "facts"],
    "Kids": ["kids", "children", "family friendly"],
    "Motivation": ["motivation", "inspiration", "self improvement"],
    "Comedy": ["comedy", "funny", "humour", "humor"],
    "Horror": ["horror", "scary", "ghost"],
    "Devotional": ["devotional", "bhakti", "spiritual"],
}

TONE_WORDS = [
    "cinematic",
    "warm",
    "calm",
    "dramatic",
    "playful",
    "mysterious",
    "hopeful",
    "epic",
    "intimate",
    "documentary",
    "conversational",
]


class PlaybookError(RuntimeError):
    pass


def normalize_formats(values: list[str] | None) -> list[str]:
    keys: list[str] = []
    raw = [str(value) for value in (values or [])]
    for value in raw:
        lowered = value.strip().lower()
        if lowered in FORMAT_LIBRARY:
            if lowered not in keys:
                keys.append(lowered)
            continue
        for key, definition in FORMAT_LIBRARY.items():
            if any(alias.lower() == lowered for alias in definition["aliases"]):
                if key not in keys:
                    keys.append(key)
                break
    if not keys:
        keys = ["long_form_16x9", "shorts_9x16"]
    return keys


def format_labels(keys: list[str]) -> list[str]:
    return [FORMAT_LIBRARY[key]["label"] for key in keys if key in FORMAT_LIBRARY]


def _first_sentence(text: str, limit: int = 300) -> str:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return ""
    return cleaned[:limit]


def heuristic_identity(text: str) -> dict:
    cleaned = " ".join((text or "").split())
    lowered = cleaned.lower()
    name = ""
    for pattern in ("called ", "named ", "channel "):
        if pattern in lowered:
            tail = cleaned[lowered.index(pattern) + len(pattern):]
            candidate = tail.split("\n")[0]
            for separator in (",", ".", " that ", " which ", " where ", " focused ", " about "):
                if separator in candidate:
                    candidate = candidate.split(separator)[0]
            name = candidate.strip().strip('"').strip("'")[:160]
            break
    if not name:
        name = cleaned[:80].strip().rstrip(".") or "New channel"
    language = next((item for item in LANGUAGE_WORDS if item.lower() in lowered), "Hindi")
    category = "Storytelling"
    for label, words in CATEGORY_WORDS.items():
        if any(word in lowered for word in words):
            category = label
            break
    formats = []
    if any(word in lowered for word in ("short", "reel", "9:16", "vertical")):
        formats.append("shorts_9x16")
    if "reel" in lowered or "instagram" in lowered:
        formats.append("reels_9x16")
    if any(word in lowered for word in ("long-form", "long form", "16:9", "youtube video", "episode")):
        formats.append("long_form_16x9")
    if "square" in lowered or "1:1" in lowered:
        formats.append("square_1x1")
    if "4:5" in lowered or "portrait" in lowered:
        formats.append("portrait_4x5")
    if not formats:
        formats = ["long_form_16x9", "shorts_9x16"]
    tone = next((word for word in TONE_WORDS if word in lowered), "cinematic")
    audience = ""
    for marker in ("for families", "for kids", "for children", "for adults", "for young", "for indian"):
        if marker in lowered:
            audience = cleaned[lowered.index(marker) + 4:].split(".")[0].strip()[:200]
            break
    region = "India" if "india" in lowered or "indian" in lowered else ""
    purpose = ""
    if "purpose" in lowered:
        purpose = cleaned[lowered.index("purpose"):][:300]
    return {
        "name": name,
        "description": _first_sentence(cleaned, 400),
        "category": category,
        "language": language,
        "preferred_formats": format_labels(formats),
        "content_formats": formats,
        "niche": category,
        "main_topic": category,
        "target_audience": audience or "General audience",
        "brand_voice": tone,
        "content_purpose": purpose or "Tell original stories that hold attention and respect the audience.",
        "region": region,
        "animation_style": f"{tone.capitalize()} illustrated storytelling with consistent characters and restrained motion.",
        "music_preferences": "Score under narration; duck music under dialogue; avoid unlicensed catalogue tracks.",
        "accent_color": "#c88f78",
        "timezone": "local",
        "source": "heuristic",
        "limitations": [
            "The local extractor reads patterns, not meaning. Review every field before creating the channel.",
        ],
    }


def extract_identity(db: Session, payload: dict) -> dict:
    text = str(payload.get("text") or "").strip()
    if not text:
        raise PlaybookError("Describe the channel in a sentence or two.")
    baseline = heuristic_identity(text)
    if payload.get("use_ai") is False:
        return baseline
    system = (
        "You are the channel architect inside Katha Studio. Extract editable channel settings from "
        "the user's natural-language description. Return only JSON with keys: name, description, "
        "category, language, niche, main_topic, target_audience, brand_voice, content_purpose, "
        "region, animation_style, music_preferences, accent_color, preferred_formats (array of "
        "human labels), content_formats (array using these keys only: long_form_16x9, shorts_9x16, "
        "reels_9x16, square_1x1, portrait_4x5), publishing_defaults (object). Do not invent "
        "credentials, analytics, trends or account access. Keep the description factual to the "
        "user's words and mark uncertainty in limitations."
    )
    try:
        data = ai.generate_json(
            db,
            payload.get("provider"),
            payload.get("model"),
            system,
            text,
            temperature=0.35,
            max_tokens=2200,
        )
        meta = data.pop("_meta", {})
        merged = {**baseline, **{key: value for key, value in data.items() if value not in (None, "", [])}}
        merged["content_formats"] = normalize_formats(merged.get("content_formats") or merged.get("preferred_formats"))
        merged["preferred_formats"] = format_labels(merged["content_formats"])
        merged["source"] = "provider"
        merged["provider"] = meta.get("provider", "")
        merged["model"] = meta.get("model", "")
        merged["limitations"] = [
            "AI extraction is editable. Confirm the name, language, audience and formats before creating the channel.",
        ]
        return merged
    except Exception as exc:
        baseline["provider_error"] = str(exc)[:500]
        return baseline


def _analysis_rows(db: Session, channel_id: int) -> list[ReferenceAnalysis]:
    return (
        db.query(ReferenceAnalysis)
        .filter(ReferenceAnalysis.channel_id == channel_id)
        .order_by(ReferenceAnalysis.created_at.desc())
        .limit(12)
        .all()
    )


def reference_context(db: Session, channel: Channel) -> list[dict]:
    rows = _analysis_rows(db, channel.id)
    context = []
    for row in rows:
        analysis = row.analysis or {}
        brief = row.brief or {}
        context.append(
            {
                "id": row.id,
                "name": row.name,
                "status": row.status,
                "summary": analysis.get("summary") or brief.get("logline") or "",
                "visual": analysis.get("visual_style") or analysis.get("visual_direction") or "",
                "audio": analysis.get("audio_style") or analysis.get("audio_direction") or "",
                "editing": analysis.get("editing_style") or analysis.get("pacing") or "",
                "palette": analysis.get("palette") or [],
                "limitations": analysis.get("limitations") or [],
                "brief": brief,
            }
        )
    return context


def _reference_signals(context: list[dict]) -> dict:
    palette: list[str] = []
    visual: list[str] = []
    audio: list[str] = []
    editing: list[str] = []
    for item in context:
        palette.extend(str(value) for value in (item.get("palette") or [])[:6] if value)
        if item.get("visual"):
            visual.append(str(item["visual"])[:500])
        if item.get("audio"):
            audio.append(str(item["audio"])[:500])
        if item.get("editing"):
            editing.append(str(item["editing"])[:500])
    return {
        "palette": list(dict.fromkeys(palette))[:8],
        "visual": visual[:4],
        "audio": audio[:4],
        "editing": editing[:4],
    }


def _baseline_playbook(db: Session, channel: Channel, context: list[dict]) -> dict:
    formats = normalize_formats(channel.content_formats or channel.preferred_formats)
    signals = _reference_signals(context)
    style = styles.ensure_default_style(db, channel)
    publishing = channel.publishing_defaults or {}
    return {
        "profile": {
            "name": channel.name,
            "slug": channel.slug,
            "description": channel.description,
            "category": channel.category,
            "language": channel.language,
            "region": channel.region,
            "niche": channel.niche,
            "main_topic": channel.main_topic or channel.niche or channel.category,
            "target_audience": channel.target_audience,
            "brand_voice": channel.brand_voice,
            "content_purpose": channel.content_purpose,
            "accent_color": channel.accent_color,
            "timezone": channel.timezone,
            "logo_path": channel.logo_path,
            "preferred_formats": format_labels(formats),
            "content_formats": formats,
        },
        "content_style": {
            "narrative_voice": channel.brand_voice or "Warm, clear and cinematic.",
            "pacing": "Open with a strong image, build in clear turns, and land the payoff without filler.",
            "hook_style": "A concrete question, image or consequence in the first two to fifteen seconds, depending on format.",
            "structure": "Hook, world, turn, complication, revelation, cost, climax, quiet resolution.",
            "episode_arc": "Every episode changes something for the central character or question.",
            "dos": [
                "Write original scripts and dialogue.",
                "Keep one clear idea per scene.",
                "Use specific, sensory detail instead of generic narration.",
                "Respect the audience's time and intelligence.",
            ],
            "donts": [
                "Do not copy reference scripts, footage, logos or protected characters.",
                "Do not imitate a living creator's voice or persona.",
                "Do not pad runtime with repeated information.",
                "Do not promise facts the production has not verified.",
            ],
            "reference_signals": signals,
        },
        "visual_style": {
            "direction": channel.animation_style or "A restrained, premium illustrated storytelling aesthetic.",
            "palette": signals["palette"] or ["warm earth", "deep ink", "muted gold"],
            "composition": "Silhouette-first characters, readable staging, generous safe areas for subtitles.",
            "typography": channel.typography or {
                "heading": "Fraunces",
                "body": "Manrope",
                "subtitle": "Manrope SemiBold",
            },
            "motion": "Purposeful camera moves and restrained character animation; no constant drift.",
            "image_prompt_rules": [
                "Describe subject, action, setting, light and lens in that order.",
                "Keep recurring character design consistent with the character bible.",
                "Use references for abstract palette, texture and pacing only.",
            ],
            "reference_signals": signals["visual"],
        },
        "audio_style": {
            "narration": channel.narrator_voice or "A calm, intimate narrator with clear diction.",
            "voice_settings": channel.voice_settings or {},
            "music": channel.music_preferences or "Score under narration, duck under dialogue, keep speech intelligible on phone speakers.",
            "sfx": "Use effects to support actions, never to cover a line.",
            "mixing": "Dialogue is the anchor. Music sits under speech and resolves naturally at scene ends.",
            "reference_signals": signals["audio"],
        },
        "formats": {
            key: {
                "label": FORMAT_LIBRARY[key]["label"],
                "aspect_ratio": FORMAT_LIBRARY[key]["aspect_ratio"],
                "resolution": FORMAT_LIBRARY[key]["resolution"],
                "fps": FORMAT_LIBRARY[key]["fps"],
                "target_duration_seconds": FORMAT_LIBRARY[key]["target_duration_seconds"],
                "scene_count": FORMAT_LIBRARY[key]["scene_count"],
                "platforms": FORMAT_LIBRARY[key]["platforms"],
                "pipeline": FORMAT_LIBRARY[key]["pipeline"],
                "script_beats": FORMAT_LIBRARY[key]["script_beats"],
            }
            for key in formats
        },
        "publishing_defaults": {
            "youtube": {
                "privacy": publishing.get("youtube", {}).get("privacy", "private"),
                "category": publishing.get("youtube", {}).get("category", "24"),
                "made_for_kids": publishing.get("youtube", {}).get("made_for_kids", False),
                "music_policy": "Use licensed or original audio. Select Audio Library or Shorts music inside YouTube Studio when native selection is required.",
            },
            "instagram": {
                "privacy": publishing.get("instagram", {}).get("privacy", "manual"),
                "music_policy": "Finish music selection inside Instagram. Never download Instagram catalogue audio.",
                "share_to_feed": publishing.get("instagram", {}).get("share_to_feed", True),
            },
            "schedule": publishing.get("schedule", {"timezone": channel.timezone, "lead_minutes": 30}),
            "captions": publishing.get(
                "captions",
                {
                    "include_attribution": True,
                    "hashtags": [],
                    "language": channel.language,
                },
            ),
        },
        "brand_guidelines": {
            "name": channel.name,
            "accent_color": channel.accent_color,
            "logo_path": channel.logo_path,
            "tone": channel.brand_voice or "Warm and cinematic.",
            "disclosure": "Label synthetic narration and AI-assisted visuals where the platform requires it.",
            "copyright": "Original work only. References inform abstract qualities, never copied expression.",
        },
        "prompt_templates": _default_prompt_templates(channel, formats),
        "reference_analysis_ids": [item["id"] for item in context],
        "default_style_id": style.id if style else None,
    }


def _default_prompt_templates(channel: Channel, formats: list[str]) -> dict:
    language = channel.language or "Hindi"
    return {
        "story_blueprint": (
            f"Act as a story editor for {channel.name}. Audience: {channel.target_audience or 'general audience'}. "
            f"Language: {language}. Build an original {format_labels(formats)[0]} story with a concrete hook, "
            "three escalating turns and a resolution that pays off the opening image. Return a character bible, "
            "part outline and scene list. Do not reproduce any reference script, character, logo or footage."
        ),
        "scene_script": (
            "Write one scene at a time. For each line include speaker, emotion, delivery and a visual action. "
            "Keep sentences speakable. Never include stage directions in spoken text."
        ),
        "image_prompt": (
            "Create an original image prompt for this scene. Describe subject, action, setting, time of day, "
            "lighting, lens, palette and composition. Preserve character continuity. Do not name or imitate "
            "a protected character, artist, studio or living creator."
        ),
        "animation_prompt": (
            "Animate the supplied storyboard with restrained, purposeful motion. Preserve character design, "
            "screen direction and subtitle safe areas. Never replace or alter supplied narration audio."
        ),
        "shorts_hook": (
            "Turn the strongest moment into a vertical short. The first two seconds must show the most "
            "surprising image or consequence. Keep one idea, one turn and one payoff."
        ),
        "metadata": (
            f"Write a title, description and hashtags in {language}. Be accurate to the finished story, "
            "avoid clickbait that the video does not pay off, and include music attribution when required."
        ),
    }


def _merge(base: dict, update: dict) -> dict:
    merged = dict(base)
    for key, value in (update or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        elif value not in (None, ""):
            merged[key] = value
    return merged


def build_playbook(
    db: Session,
    channel: Channel,
    *,
    provider: str | None = None,
    model: str | None = None,
    use_ai: bool = True,
) -> tuple[dict, list[str], str, str]:
    context = reference_context(db, channel)
    data = _baseline_playbook(db, channel, context)
    limitations = [
        "References inform high-level narrative, visual, audio and editing characteristics only. No script, footage, logo or protected character is copied.",
    ]
    if context:
        limitations.append(
            f"{len(context)} reference analysis record(s) informed this playbook. Review their completeness and limitations."
        )
    if not use_ai:
        return data, limitations, "local", ""
    system = (
        "You are the channel playbook architect inside Katha Studio. Produce an editable, original "
        "creative playbook from the channel identity and reference analysis summaries. Return only JSON "
        "with keys: content_style, visual_style, audio_style, publishing_defaults, brand_guidelines, "
        "prompt_templates, limitations. Never reproduce reference scripts, dialogue, footage descriptions, "
        "logos or protected characters. Never invent analytics, trends, account access or licences. "
        "Keep every recommendation specific enough to guide production."
    )
    user = json.dumps(
        {
            "channel": data["profile"],
            "formats": data["formats"],
            "references": context,
            "existing": {
                "content_style": data["content_style"],
                "visual_style": data["visual_style"],
                "audio_style": data["audio_style"],
                "publishing_defaults": data["publishing_defaults"],
            },
        },
        ensure_ascii=False,
    )[:50000]
    try:
        generated = ai.generate_json(
            db, provider, model, system, user, temperature=0.5, max_tokens=5000
        )
        meta = generated.pop("_meta", {})
        for key in ("content_style", "visual_style", "audio_style", "publishing_defaults", "brand_guidelines", "prompt_templates"):
            if isinstance(generated.get(key), dict):
                data[key] = _merge(data.get(key, {}), generated[key])
        if isinstance(generated.get("limitations"), list):
            limitations.extend(str(item) for item in generated["limitations"] if item)
        return data, limitations, meta.get("provider", ""), meta.get("model", "")
    except Exception as exc:
        limitations.append(f"Provider playbook generation was unavailable: {str(exc)[:400]}")
        return data, limitations, "local", ""


def playbook_files(data: dict) -> dict[str, str]:
    profile = data.get("profile") or {}
    content = data.get("content_style") or {}
    visual = data.get("visual_style") or {}
    audio = data.get("audio_style") or {}
    formats = data.get("formats") or {}
    publishing = data.get("publishing_defaults") or {}
    brand = data.get("brand_guidelines") or {}
    prompts = data.get("prompt_templates") or {}
    references = data.get("reference_analysis") or {}

    def bullets(values: Any) -> str:
        if isinstance(values, str):
            values = [values]
        return "\n".join(f"- {item}" for item in (values or []) if item)

    files = {
        "CHANNEL_PROFILE.json": json.dumps(
            {
                "name": profile.get("name"),
                "slug": profile.get("slug"),
                "description": profile.get("description"),
                "category": profile.get("category"),
                "language": profile.get("language"),
                "region": profile.get("region"),
                "niche": profile.get("niche"),
                "main_topic": profile.get("main_topic"),
                "target_audience": profile.get("target_audience"),
                "brand_voice": profile.get("brand_voice"),
                "content_purpose": profile.get("content_purpose"),
                "accent_color": profile.get("accent_color"),
                "timezone": profile.get("timezone"),
                "logo_path": profile.get("logo_path"),
                "content_formats": profile.get("content_formats") or [],
            },
            ensure_ascii=False,
            indent=2,
        ),
        "CONTENT_STYLE_GUIDE.md": f"""# Content Style Guide — {profile.get('name', '')}

## Voice
{content.get('narrative_voice', '')}

## Pacing and structure
{content.get('pacing', '')}

{content.get('structure', '')}

## Hook
{content.get('hook_style', '')}

## Episode arc
{content.get('episode_arc', '')}

## Do
{bullets(content.get('dos'))}

## Do not
{bullets(content.get('donts'))}

## Reference signals
{bullets(content.get('reference_signals'))}
""",
        "VISUAL_STYLE_GUIDE.md": f"""# Visual Style Guide — {profile.get('name', '')}

## Direction
{visual.get('direction', '')}

## Palette
{bullets(visual.get('palette'))}

## Composition
{visual.get('composition', '')}

## Typography
```json
{json.dumps(visual.get('typography') or {}, ensure_ascii=False, indent=2)}
```

## Motion
{visual.get('motion', '')}

## Image prompt rules
{bullets(visual.get('image_prompt_rules'))}

## Reference signals
{bullets(visual.get('reference_signals'))}
""",
        "AUDIO_STYLE_GUIDE.md": f"""# Audio Style Guide — {profile.get('name', '')}

## Narration
{audio.get('narration', '')}

## Voice settings
```json
{json.dumps(audio.get('voice_settings') or {}, ensure_ascii=False, indent=2)}
```

## Music
{audio.get('music', '')}

## Sound effects
{audio.get('sfx', '')}

## Mixing
{audio.get('mixing', '')}

## Reference signals
{bullets(audio.get('reference_signals'))}
""",
        "CONTENT_FORMATS.json": json.dumps(formats, ensure_ascii=False, indent=2),
        "REFERENCE_ANALYSIS.md": f"""# Reference Analysis — {profile.get('name', '')}

{references.get('summary', 'No reference analysis has been linked yet.')}

## High-level signals
{bullets(references.get('signals'))}

## Limitations
{bullets(references.get('limitations') or data.get('limitations'))}
""",
        "BRAND_GUIDELINES.md": f"""# Brand Guidelines — {profile.get('name', '')}

- Accent colour: {brand.get('accent_color', '')}
- Logo: {brand.get('logo_path') or 'Not set'}
- Tone: {brand.get('tone', '')}
- Disclosure: {brand.get('disclosure', '')}
- Copyright: {brand.get('copyright', '')}
""",
        "PROMPT_TEMPLATES.md": "# Prompt Templates\n\n" + "\n\n".join(
            f"## {key.replace('_', ' ').title()}\n{value}" for key, value in prompts.items()
        ),
        "PUBLISHING_DEFAULTS.json": json.dumps(publishing, ensure_ascii=False, indent=2),
    }
    return files


def _playbook_dir(db: Session, channel: Channel) -> Path:
    roots = get_storage_roots(db)
    base = Path(channel.channels_root or roots["channels_root"]) / channel.slug
    return base / "PLAYBOOK"


def _archive_playbook(files_path: Path, version: int) -> None:
    if not files_path.exists():
        return
    archive = files_path / "versions" / f"v{version}"
    if archive.exists():
        archive = files_path / "versions" / f"v{version}-{utcnow().strftime('%Y%m%d-%H%M%S')}"
    try:
        archive.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(files_path, archive, ignore=shutil.ignore_patterns("versions"))
    except Exception:
        logger.exception("Could not archive the previous playbook")


def _write_playbook_files(files_path: Path, files: dict[str, str], *, archive_version: int | None = None) -> None:
    if archive_version:
        _archive_playbook(files_path, archive_version)
    files_path.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        target = files_path / safe_filename(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content).strip() + "\n", encoding="utf-8")
    write_json(
        files_path / "PLAYBOOK_MANIFEST.json",
        {
            "files": sorted(files),
            "updated_at": utcnow().isoformat(),
            "policy": "Editable source of truth. Applying an edit never rewrites existing scripts, assets or renders.",
        },
    )


def generate_playbook(db: Session, channel: Channel, payload: dict) -> ChannelPlaybook:
    previous = (
        db.query(ChannelPlaybook)
        .filter(ChannelPlaybook.channel_id == channel.id)
        .order_by(ChannelPlaybook.version.desc())
        .first()
    )
    version = (previous.version + 1) if previous else 1
    data, limitations, provider, model = build_playbook(
        db,
        channel,
        provider=payload.get("provider"),
        model=payload.get("model"),
        use_ai=payload.get("use_ai", True),
    )
    context = reference_context(db, channel)
    data["reference_analysis"] = {
        "summary": f"{len(context)} reference analysis record(s) are linked to this channel.",
        "signals": [
            item["summary"] or item["visual"] or item["audio"] or item["editing"]
            for item in context
            if item["summary"] or item["visual"] or item["audio"] or item["editing"]
        ],
        "limitations": [item for record in context for item in record.get("limitations", [])],
    }
    data["limitations"] = limitations
    files_path = _playbook_dir(db, channel)
    files = playbook_files(data)
    _write_playbook_files(files_path, files, archive_version=previous.version if previous else None)
    playbook = ChannelPlaybook(
        channel_id=channel.id,
        version=version,
        status="active",
        source="provider" if provider and provider != "local" else "local",
        provider=provider,
        model=model,
        data=data,
        files_path=str(files_path),
        reference_analysis_ids=[item["id"] for item in context],
        limitations=limitations,
        applied_scope="new_only",
        applied_project_ids=[],
    )
    db.query(ChannelPlaybook).filter(
        ChannelPlaybook.channel_id == channel.id, ChannelPlaybook.status == "active"
    ).update({ChannelPlaybook.status: "superseded"}, synchronize_session=False)
    db.add(playbook)
    db.flush()
    channel.active_playbook_id = playbook.id
    channel.playbook_version = version
    channel.content_formats = normalize_formats(list(data.get("formats", {}).keys()))
    channel.preferred_formats = format_labels(channel.content_formats)
    channel.onboarding_status = "playbook_ready"
    db.commit()
    db.refresh(playbook)
    return playbook


def active_playbook(db: Session, channel: Channel) -> ChannelPlaybook | None:
    if channel.active_playbook_id:
        row = db.get(ChannelPlaybook, channel.active_playbook_id)
        if row and row.channel_id == channel.id:
            return row
    return (
        db.query(ChannelPlaybook)
        .filter(ChannelPlaybook.channel_id == channel.id)
        .order_by(ChannelPlaybook.version.desc())
        .first()
    )


def playbook_file_contents(playbook: ChannelPlaybook) -> dict[str, str]:
    path = Path(playbook.files_path) if playbook.files_path else None
    if not path or not path.exists():
        return playbook_files(playbook.data or {})
    contents = {}
    for file in sorted(path.iterdir()):
        if file.is_file() and file.name != "PLAYBOOK_MANIFEST.json":
            try:
                contents[file.name] = file.read_text(encoding="utf-8")
            except OSError:
                continue
    return contents


def update_playbook(db: Session, channel: Channel, playbook: ChannelPlaybook, payload: dict) -> ChannelPlaybook:
    scope = str(payload.get("scope") or "new_only")
    if scope not in {"new_only", "selected", "all_future"}:
        raise PlaybookError("Choose new productions only, selected productions, or all future productions.")
    if not payload.get("confirm"):
        raise PlaybookError("Confirm the scope of this playbook edit before applying it.")
    if payload.get("data"):
        playbook.data = _merge(playbook.data or {}, payload["data"])
    files = playbook_file_contents(playbook)
    if payload.get("files"):
        files.update({str(name): str(content) for name, content in payload["files"].items()})
    files_path = Path(playbook.files_path or _playbook_dir(db, channel))
    _write_playbook_files(files_path, files)
    playbook.files_path = str(files_path)
    playbook.status = "active"
    playbook.applied_scope = scope
    project_ids = [int(value) for value in payload.get("project_ids") or []]
    if scope == "selected":
        if not project_ids:
            raise PlaybookError("Choose at least one existing production for this scope.")
        projects = (
            db.query(Project)
            .filter(Project.channel_id == channel.id, Project.id.in_(project_ids))
            .all()
        )
        if len(projects) != len(project_ids):
            raise PlaybookError("One or more selected productions do not belong to this channel.")
        for project in projects:
            project.playbook_id = playbook.id
            project.production_overrides = {
                **(project.production_overrides or {}),
                "playbook_update": {
                    "playbook_id": playbook.id,
                    "version": playbook.version,
                    "applied_at": utcnow().isoformat(),
                    "policy": "Defaults updated for future work. Existing scripts, assets and renders were not rewritten.",
                },
            }
        playbook.applied_project_ids = project_ids
    elif scope == "all_future":
        playbook.applied_project_ids = []
    else:
        playbook.applied_project_ids = []
    channel.active_playbook_id = playbook.id
    channel.playbook_version = playbook.version
    db.commit()
    db.refresh(playbook)
    return playbook


def template_data(db: Session, channel: Channel, playbook: ChannelPlaybook | None, format_key: str) -> dict:
    definition = FORMAT_LIBRARY[format_key]
    data = playbook.data if playbook else {}
    content = data.get("content_style") or {}
    visual = data.get("visual_style") or {}
    audio = data.get("audio_style") or {}
    publishing = data.get("publishing_defaults") or {}
    voice = channel.narrator_voice or audio.get("narration") or ""
    return {
        "format_key": format_key,
        "label": definition["label"],
        "description": definition["description"],
        "aspect_ratio": definition["aspect_ratio"],
        "resolution": definition["resolution"],
        "fps": definition["fps"],
        "target_duration_seconds": definition["target_duration_seconds"],
        "scene_count": definition["scene_count"],
        "platforms": definition["platforms"],
        "pipeline": definition["pipeline"],
        "hook_window_seconds": definition["hook_window_seconds"],
        "script": {
            "beats": definition["script_beats"],
            "voice": voice,
            "language": channel.language,
            "tone": channel.brand_voice,
            "structure": content.get("structure", ""),
            "hook_style": content.get("hook_style", ""),
            "prompt": (data.get("prompt_templates") or {}).get("scene_script", ""),
        },
        "visual": {
            "direction": visual.get("direction", ""),
            "palette": visual.get("palette", []),
            "composition": visual.get("composition", ""),
            "motion": visual.get("motion", ""),
            "image_prompt": (data.get("prompt_templates") or {}).get("image_prompt", ""),
        },
        "audio": {
            "narration": voice,
            "music": channel.music_preferences or audio.get("music", ""),
            "sfx": audio.get("sfx", ""),
            "mixing": audio.get("mixing", ""),
            "ducking": True,
            "default_volume": 0.22,
        },
        "music": {
            "policy": "Destination-specific. Never silently reuse a track across platforms.",
            "youtube": publishing.get("youtube", {}).get("music_policy", ""),
            "instagram": publishing.get("instagram", {}).get("music_policy", ""),
            "local": "Use licensed or original audio and keep attribution in the production notes.",
        },
        "publishing": {
            "platforms": definition["platforms"],
            "defaults": publishing,
        },
        "checklist": [
            "Hook is visible in the first frame or first sentence.",
            "Every spoken line is covered by approved audio.",
            "Subtitles match the spoken audio and stay inside safe areas.",
            "Music is cleared for this destination and attribution is present.",
            "Thumbnail, title and description match the finished story.",
        ],
    }


def generate_templates(db: Session, channel: Channel, playbook: ChannelPlaybook | None, payload: dict) -> list[ContentTemplate]:
    keys = normalize_formats(payload.get("formats") or channel.content_formats or channel.preferred_formats)
    templates = []
    for key in keys:
        latest = (
            db.query(ContentTemplate)
            .filter(ContentTemplate.channel_id == channel.id, ContentTemplate.format_key == key)
            .order_by(ContentTemplate.version.desc())
            .first()
        )
        version = (latest.version + 1) if latest and payload.get("regenerate", True) else (latest.version if latest else 1)
        if latest and not payload.get("regenerate", True):
            templates.append(latest)
            continue
        if latest:
            latest.active = False
        template = ContentTemplate(
            channel_id=channel.id,
            playbook_id=playbook.id if playbook else None,
            format_key=key,
            name=f"{FORMAT_LIBRARY[key]['label']} template",
            version=version,
            active=True,
            source="provider" if playbook and playbook.source == "provider" else "local",
            data=template_data(db, channel, playbook, key),
        )
        db.add(template)
        templates.append(template)
    db.flush()
    channel.onboarding_status = "templates_ready"
    db.commit()
    for template in templates:
        db.refresh(template)
    return templates


def production_defaults(
    db: Session,
    channel: Channel,
    format_key: str | None = None,
    project: Project | None = None,
) -> dict:
    playbook = active_playbook(db, channel)
    keys = normalize_formats(channel.content_formats or channel.preferred_formats)
    selected = format_key if format_key in FORMAT_LIBRARY else (project.content_format if project and project.content_format in FORMAT_LIBRARY else keys[0])
    template = (
        db.query(ContentTemplate)
        .filter(
            ContentTemplate.channel_id == channel.id,
            ContentTemplate.format_key == selected,
            ContentTemplate.active.is_(True),
        )
        .order_by(ContentTemplate.version.desc())
        .first()
    )
    voice_profiles = (
        db.query(VoiceProfile)
        .filter(VoiceProfile.channel_id == channel.id)
        .order_by(VoiceProfile.created_at)
        .all()
    )
    music_preferences = (
        db.query(MusicSelection)
        .filter(MusicSelection.channel_id == channel.id)
        .order_by(MusicSelection.created_at.desc())
        .limit(8)
        .all()
    )
    overrides = project.production_overrides if project else {}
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
            "main_topic": channel.main_topic,
            "target_audience": channel.target_audience,
            "brand_voice": channel.brand_voice,
            "content_purpose": channel.content_purpose,
            "accent_color": channel.accent_color,
            "timezone": channel.timezone,
            "content_formats": keys,
            "preferred_formats": format_labels(keys),
            "onboarding_status": channel.onboarding_status,
        },
        "format_key": selected,
        "format": template.data if template else (playbook.data.get("formats", {}).get(selected) if playbook else FORMAT_LIBRARY[selected]),
        "playbook": playbook.data if playbook else {},
        "playbook_id": playbook.id if playbook else None,
        "playbook_version": playbook.version if playbook else 0,
        "template_id": template.id if template else None,
        "template_version": template.version if template else 0,
        "voice": {
            "narrator_voice": channel.narrator_voice,
            "settings": channel.voice_settings or {},
            "profiles": [
                {
                    "id": profile.id,
                    "name": profile.name,
                    "provider": profile.provider,
                    "language": profile.language,
                    "role": profile.role,
                }
                for profile in voice_profiles
            ],
        },
        "music": {
            "preferences": channel.music_preferences,
            "recent_selections": [
                {
                    "id": selection.id,
                    "destination": selection.destination,
                    "provider": selection.provider,
                    "title": selection.track_title,
                    "artist": selection.artist,
                    "method": selection.method,
                    "status": selection.status,
                }
                for selection in music_preferences
            ],
            "policy": "Music choices are destination-specific and are never silently reused across platforms.",
        },
        "image": channel.image_preferences or {},
        "typography": channel.typography or {},
        "subtitle_preferences": channel.subtitle_preferences or {},
        "publishing": channel.publishing_defaults or (playbook.data.get("publishing_defaults") if playbook else {}),
        "overrides": overrides,
        "notes": [
            "Channel defaults load into new productions. Per-production overrides do not mutate the channel playbook.",
            "Existing scripts, assets and renders are never rewritten by a playbook edit.",
        ],
    }


def create_references(db: Session, channel: Channel, payload: dict) -> list[ChannelReference]:
    from ..models import Asset

    rows: list[ChannelReference] = []
    for asset_id in payload.get("asset_ids") or []:
        asset = db.get(Asset, int(asset_id))
        if not asset:
            continue
        rows.append(
            ChannelReference(
                channel_id=channel.id,
                name=asset.name or Path(asset.path).name,
                source_type=asset.kind or "upload",
                path=asset.path,
                notes=str(payload.get("notes") or ""),
                status="ready",
            )
        )
    for raw_path in payload.get("paths") or []:
        path = Path(str(raw_path))
        if not path.exists() or not path.is_file():
            raise PlaybookError(f"{path} could not be found.")
        rows.append(
            ChannelReference(
                channel_id=channel.id,
                name=path.name,
                source_type="upload",
                path=str(path),
                notes=str(payload.get("notes") or ""),
                status="ready",
            )
        )
    for url in payload.get("urls") or []:
        value = str(url).strip()
        if not value:
            continue
        rows.append(
            ChannelReference(
                channel_id=channel.id,
                name=value[:300],
                source_type="url",
                source_url=value,
                notes=str(payload.get("notes") or ""),
                status="ready",
            )
        )
    notes = str(payload.get("notes") or "").strip()
    if notes and not rows:
        rows.append(
            ChannelReference(
                channel_id=channel.id,
                name=str(payload.get("name") or "Text reference")[:300],
                source_type="text",
                notes=notes,
                status="ready",
            )
        )
    if not rows:
        raise PlaybookError("Add at least one reference link, file or note.")
    db.add_all(rows)
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


def sync_reference_status(db: Session, channel: Channel) -> list[ChannelReference]:
    rows = (
        db.query(ChannelReference)
        .filter(ChannelReference.channel_id == channel.id)
        .order_by(ChannelReference.created_at)
        .all()
    )
    for row in rows:
        if not row.analysis_id:
            continue
        analysis = db.get(ReferenceAnalysis, row.analysis_id)
        if not analysis:
            row.status = "failed"
            row.error = "The analysis record no longer exists."
            continue
        if analysis.status in {"queued", "running"}:
            row.status = "analysing"
        elif analysis.status in {"completed", "partial"}:
            row.status = "analysed"
        elif analysis.status == "failed":
            row.status = "failed"
            row.error = analysis.error or "Analysis failed."
    db.commit()
    return rows


def reference_payload(db: Session, channel: Channel) -> dict:
    rows = sync_reference_status(db, channel)
    analyses = _analysis_rows(db, channel.id)
    return {
        "references": [
            {
                "id": row.id,
                "channel_id": row.channel_id,
                "name": row.name,
                "source_type": row.source_type,
                "source_url": row.source_url,
                "path": row.path,
                "notes": row.notes,
                "status": row.status,
                "analysis_id": row.analysis_id,
                "error": row.error,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "analyses": [
            {
                "id": row.id,
                "name": row.name,
                "status": row.status,
                "progress": row.progress,
                "error": row.error,
                "analysis": row.analysis or {},
                "brief": row.brief or {},
                "completeness": row.completeness or {},
                "failed_items": row.failed_items or [],
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in analyses
        ],
        "context": reference_context(db, channel),
    }
