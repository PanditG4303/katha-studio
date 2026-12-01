from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- channels
class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    category: str = "Storytelling"
    language: str = "Hindi"
    preferred_formats: list[str] = Field(default_factory=lambda: ["16:9 long-form", "9:16 short"])
    animation_style: str = ""
    narrator_voice: str = ""
    voice_settings: dict = Field(default_factory=dict)
    subtitle_preferences: dict = Field(default_factory=dict)
    typography: dict = Field(default_factory=dict)
    music_preferences: str = ""
    accent_color: str = "#c88f78"
    niche: str = ""
    target_audience: str = ""
    brand_voice: str = ""
    timezone: str = "local"
    logo_path: Optional[str] = None
    main_topic: str = ""
    region: str = ""
    content_purpose: str = ""
    content_formats: list[str] = Field(default_factory=list)
    image_preferences: dict = Field(default_factory=dict)
    publishing_defaults: dict = Field(default_factory=dict)
    onboarding_status: str = "basic"
    output_folder: Optional[str] = None
    watch_folder: Optional[str] = None
    is_demo: bool = False


class ChannelUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    language: Optional[str] = None
    preferred_formats: Optional[list[str]] = None
    animation_style: Optional[str] = None
    narrator_voice: Optional[str] = None
    voice_settings: Optional[dict] = None
    subtitle_preferences: Optional[dict] = None
    typography: Optional[dict] = None
    music_preferences: Optional[str] = None
    accent_color: Optional[str] = None
    niche: Optional[str] = None
    target_audience: Optional[str] = None
    brand_voice: Optional[str] = None
    timezone: Optional[str] = None
    logo_path: Optional[str] = None
    main_topic: Optional[str] = None
    region: Optional[str] = None
    content_purpose: Optional[str] = None
    content_formats: Optional[list[str]] = None
    image_preferences: Optional[dict] = None
    publishing_defaults: Optional[dict] = None
    onboarding_status: Optional[str] = None
    animation_project_path: Optional[str] = None
    output_folder: Optional[str] = None
    watch_folder: Optional[str] = None
    archived: Optional[bool] = None


# --------------------------------------------------------------------------- ideation
class IdeationRequest(BaseModel):
    channel_id: int
    prompt: str = ""
    input_text: str = ""
    reference_urls: list[str] = Field(default_factory=list)
    asset_ids: list[int] = Field(default_factory=list)
    category: str = "Storytelling"
    language: str = "Hindi"
    audience: str = "General audience"
    video_count: int = Field(default=5, ge=1, le=30)
    desired_duration: int = Field(default=10, ge=1, le=180)
    aspect_ratio: str = "16:9"
    content_form: str = "long-form"
    series_mode: str = "smart"
    animation_style: str = ""
    voice_style: str = ""
    research_depth: str = "standard"
    tone: str = "Cinematic"
    provider: Optional[str] = None
    model: Optional[str] = None
    demo: bool = False


class GenerateScriptsRequest(BaseModel):
    idea_ids: list[int]
    provider: Optional[str] = None
    model: Optional[str] = None


class ReferenceAnalyzeRequest(BaseModel):
    path: str
    channel_id: Optional[int] = None
    name: str = ""
    source_url: str = ""
    save_to_channel: bool = False
    apply_style: bool = False


class ReferenceUrlRequest(BaseModel):
    url: str
    channel_id: Optional[int] = None


# --------------------------------------------------------------------------- projects / scripts
class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    language: Optional[str] = None
    audience: Optional[str] = None
    format: Optional[str] = None
    aspect_ratio: Optional[str] = None
    tone: Optional[str] = None
    style_id: Optional[int] = None
    brief: Optional[dict] = None
    plan_format: Optional[str] = None
    research_summary: Optional[str] = None
    sources: Optional[list] = None
    opening_hook: Optional[str] = None
    outro: Optional[str] = None
    cta: Optional[str] = None
    animation_style: Optional[str] = None
    status: Optional[str] = None
    archived: Optional[bool] = None


class EpisodeUpdate(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    narration_script: Optional[str] = None
    screenplay: Optional[str] = None
    opening_hook: Optional[str] = None
    outro: Optional[str] = None
    teaser: Optional[str] = None
    cta: Optional[str] = None
    estimated_duration: Optional[int] = None
    status: Optional[str] = None


class SceneUpdate(BaseModel):
    heading: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    action: Optional[str] = None
    visual_composition: Optional[str] = None
    background: Optional[str] = None
    lighting: Optional[str] = None
    camera_movement: Optional[str] = None
    expressions: Optional[str] = None
    animation_instructions: Optional[str] = None
    sound_effects: Optional[str] = None
    music_cue: Optional[str] = None
    transition: Optional[str] = None
    continuity: Optional[str] = None
    narration: Optional[str] = None


class DialogueUpdate(BaseModel):
    speaker: Optional[str] = None
    speaker_type: Optional[str] = None
    text: Optional[str] = None
    emotion: Optional[str] = None
    delivery: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    voice_profile_id: Optional[int] = None


class ApproveScriptRequest(BaseModel):
    approved: bool = True


# --------------------------------------------------------------------------- voice / music
class VoiceProfileCreate(BaseModel):
    channel_id: Optional[int] = None
    name: str
    role: str = "Custom"
    provider: str = "elevenlabs"
    provider_voice_id: str = ""
    model_id: str = ""
    language: str = "Hindi"
    settings: dict = Field(default_factory=dict)
    description: str = ""
    is_demo: bool = False


class VoiceProfileUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    provider: Optional[str] = None
    provider_voice_id: Optional[str] = None
    model_id: Optional[str] = None
    language: Optional[str] = None
    settings: Optional[dict] = None
    description: Optional[str] = None


class VoiceGenerateRequest(BaseModel):
    project_id: int
    provider: str = "elevenlabs"
    voice_profile_id: Optional[int] = None
    model_id: Optional[str] = None
    language: str = "Hindi"
    line_ids: Optional[list[int]] = None
    episode_id: Optional[int] = None
    overwrite: bool = False


class DialogueVoiceRequest(BaseModel):
    voice_profile_id: int
    provider: Optional[str] = None


class MusicImportRequest(BaseModel):
    path: str
    channel_id: Optional[int] = None
    project_id: Optional[int] = None
    title: str = ""
    tags: list[str] = Field(default_factory=list)
    rights_note: str = ""
    copy_to_library: bool = True
    workflow: str = ""


class MusicLyricsRequest(BaseModel):
    lyrics: list[dict]


class MusicUpdateRequest(BaseModel):
    title: Optional[str] = None
    channel_id: Optional[int] = None
    project_id: Optional[int] = None
    tags: Optional[list[str]] = None
    rights_note: Optional[str] = None
    lyrics: Optional[list[dict]] = None


# --------------------------------------------------------------------------- videos
class VideoUpdate(BaseModel):
    title: Optional[str] = None
    channel_id: Optional[int] = None
    project_id: Optional[int] = None
    episode_id: Optional[int] = None
    style_id: Optional[int] = None
    video_type: Optional[str] = None
    category: Optional[str] = None
    episode_number: Optional[int] = None
    description: Optional[str] = None
    hashtags: Optional[list[str]] = None
    tags: Optional[list[str]] = None
    aspect_ratio: Optional[str] = None
    production_status: Optional[str] = None
    youtube_status: Optional[str] = None
    youtube_url: Optional[str] = None
    platform: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    published_at: Optional[datetime] = None
    subtitle_path: Optional[str] = None
    thumbnail_path: Optional[str] = None
    output_state: Optional[str] = None
    selected_agent: Optional[str] = None
    browser_account_id: Optional[int] = None
    platform_url: Optional[str] = None
    archived: Optional[bool] = None


class VideoBulkUpdate(BaseModel):
    video_ids: list[int]
    channel_id: Optional[int] = None
    production_status: Optional[str] = None
    platform: Optional[str] = None
    category: Optional[str] = None
    output_state: Optional[str] = None
    archived: Optional[bool] = None
    tags: Optional[list[str]] = None


class VideoImportRequest(BaseModel):
    path: str
    channel_id: Optional[int] = None
    project_id: Optional[int] = None
    title: Optional[str] = None
    source: str = "manual"
    output_state: str = ""
    wait_for_stable: bool = False


class MarkPublishedRequest(BaseModel):
    youtube_url: str
    published_at: Optional[datetime] = None


# --------------------------------------------------------------------------- providers / settings
class CredentialRequest(BaseModel):
    provider: str
    value: str
    client_id: Optional[str] = None
    client_secret: Optional[str] = None


class ProviderUpdate(BaseModel):
    enabled: Optional[bool] = None
    default_model: Optional[str] = None
    base_url: Optional[str] = None
    models_url: Optional[str] = None


class ProviderTestRequest(BaseModel):
    provider: str


class StorageSettings(BaseModel):
    workspace_root: Optional[str] = None
    channels_root: Optional[str] = None
    packages_root: Optional[str] = None
    outputs_root: Optional[str] = None
    assets_root: Optional[str] = None
    music_root: Optional[str] = None
    imports_root: Optional[str] = None
    watcher_enabled: Optional[bool] = None
    watcher_interval_seconds: Optional[int] = Field(default=None, ge=5, le=300)
    timezone: Optional[str] = None
    default_provider: Optional[str] = None
    default_language: Optional[str] = None


class GeneralSettings(BaseModel):
    youtube_category: Optional[str] = None
    onboarding_complete: Optional[bool] = None


# --------------------------------------------------------------------------- youtube / publishing
class YouTubeClientRequest(BaseModel):
    client_id: str
    client_secret: str


class UploadRequest(BaseModel):
    video_id: int
    account_id: int
    title: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    category_id: str = "24"
    privacy: Literal["private", "unlisted", "public"] = "private"
    publish_at: Optional[datetime] = None
    made_for_kids: bool = False
    thumbnail_path: Optional[str] = None
    subtitle_path: Optional[str] = None
    language: str = "hi"
    confirm: bool = False


class PublicationCreate(BaseModel):
    video_id: int
    channel_id: Optional[int] = None
    account_id: Optional[int] = None
    platform: str = "youtube"
    status: str = "draft"
    scheduled_at: Optional[datetime] = None
    notes: str = ""
    caption: str = ""


class PublicationUpdate(BaseModel):
    status: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    notes: Optional[str] = None
    caption: Optional[str] = None
    remote_url: Optional[str] = None
    published_at: Optional[datetime] = None


class MetadataPrepareRequest(BaseModel):
    video_id: int
    provider: Optional[str] = None
    model: Optional[str] = None
    platform: str = "youtube"


class PackageGenerateRequest(BaseModel):
    project_id: Optional[int] = None
    include_audio: bool = True
    overwrite: bool = False


# --------------------------------------------------------------------------- animation agents
class AgentSettingsUpdate(BaseModel):
    selected_agent: Optional[str] = None
    claude_path: Optional[str] = None
    antigravity_path: Optional[str] = None
    permission_mode: Optional[str] = None
    keep_terminal_open: Optional[bool] = None


class HandoffLaunchRequest(BaseModel):
    mode: Optional[Literal["terminal", "headless", "manual"]] = None
    permission_mode: Optional[str] = None


class HandoffRequest(BaseModel):
    project_id: int
    episode_id: Optional[int] = None
    agent: Optional[str] = None
    mode: Literal["prepare", "manual", "terminal", "headless"] = "prepare"
    permission_mode: Optional[str] = None
    confirm: bool = True


class SkillInstallRequest(BaseModel):
    channel_id: int
    agents: list[str] = Field(default_factory=lambda: ["claude_code", "antigravity", "manual"])


class SkillImportRequest(BaseModel):
    path: str
    name: str = ""
    description: str = ""


class SkillApproveRequest(BaseModel):
    approved: bool = True


class McpCreateRequest(BaseModel):
    name: str
    transport: Literal["stdio", "http", "sse"] = "stdio"
    command: str = ""
    args: list[str] = Field(default_factory=list)
    url: str = ""
    env_keys: list[str] = Field(default_factory=list)
    target_agent: str = "claude_code"
    channel_id: Optional[int] = None
    write_to_project: bool = True


# --------------------------------------------------------------------------- browser profiles
class BrowserAccountCreate(BaseModel):
    platform: Literal["youtube", "instagram"] = "youtube"
    label: str


class BrowserAccountUpdate(BaseModel):
    label: Optional[str] = None
    archived: Optional[bool] = None


class BrowserOpenRequest(BaseModel):
    headless: bool = False


class BrowserPublishRequest(BaseModel):
    video_id: int
    browser_account_id: int
    title: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    visibility: Literal["private", "unlisted", "public"] = "private"
    scheduled_at: Optional[datetime] = None
    confirm: bool = True


class BrowserConfirmRequest(BaseModel):
    confirm: bool = True


# --------------------------------------------------------------------------- misc
class OpenPathRequest(BaseModel):
    path: str


class PathRequest(BaseModel):
    path: str


class JobResponse(ORMModel):
    id: int
    type: str
    status: str
    progress: float
    message: str
    error: str
    result: dict
    created_at: datetime
    started_at: Optional[datetime]
    finished_at: Optional[datetime]


class BulkDeleteRequest(BaseModel):
    ids: list[int]
    confirm: bool = False

    @field_validator("confirm")
    @classmethod
    def must_confirm(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation is required.")
        return value


# --------------------------------------------------------------------------- styles / connections
class StyleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    visual_guide: str = ""
    character_bible: str = ""
    animation_conventions: str = ""
    audio_guide: str = ""
    agent_instructions: str = ""
    references: list[dict] = Field(default_factory=list)
    render_settings: dict = Field(default_factory=dict)
    aspect_ratio: str = "16:9"
    resolution: str = "1920x1080"
    fps: int = Field(default=24, ge=1, le=120)
    make_default: bool = False


class StyleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    visual_guide: Optional[str] = None
    character_bible: Optional[str] = None
    animation_conventions: Optional[str] = None
    audio_guide: Optional[str] = None
    agent_instructions: Optional[str] = None
    references: Optional[list[dict]] = None
    render_settings: Optional[dict] = None
    aspect_ratio: Optional[str] = None
    resolution: Optional[str] = None
    fps: Optional[int] = Field(default=None, ge=1, le=120)
    status: Optional[str] = None
    make_default: bool = False


class ConnectionCreate(BaseModel):
    platform: Literal["youtube", "instagram"] = "youtube"
    account_id: Optional[int] = None
    browser_account_id: Optional[int] = None
    display_name: str = ""
    visibility: Literal["private", "unlisted", "public"] = "private"
    category: str = "24"
    playlist_id: str = ""
    caption_template: str = ""
    hashtags: list[str] = Field(default_factory=list)
    schedule_preferences: dict = Field(default_factory=dict)
    is_default: bool = False
    enabled: bool = True
    confirm: bool = False


class ConnectionUpdate(BaseModel):
    display_name: Optional[str] = None
    visibility: Optional[Literal["private", "unlisted", "public"]] = None
    category: Optional[str] = None
    playlist_id: Optional[str] = None
    caption_template: Optional[str] = None
    hashtags: Optional[list[str]] = None
    schedule_preferences: Optional[dict] = None
    is_default: Optional[bool] = None
    enabled: Optional[bool] = None
    confirm: bool = False


# --------------------------------------------------------------------------- reference-first production
class ReferenceAnalysisRequest(BaseModel):
    channel_id: int
    style_id: Optional[int] = None
    project_id: Optional[int] = None
    asset_ids: list[int] = Field(default_factory=list)
    paths: list[str] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    notes: str = ""
    objective: str = ""
    name: str = "Reference analysis"
    provider: Optional[str] = None
    model: Optional[str] = None
    demo: bool = False


class CreativeBriefUpdate(BaseModel):
    title: Optional[str] = None
    logline: Optional[str] = None
    audience: Optional[str] = None
    tone: Optional[str] = None
    visual_direction: Optional[str] = None
    audio_direction: Optional[str] = None
    must_keep: list[str] = Field(default_factory=list)
    must_avoid: list[str] = Field(default_factory=list)
    formats: list[str] = Field(default_factory=list)
    notes: Optional[str] = None


class ProductionPlanRequest(BaseModel):
    project_id: int
    format: Literal[
        "standalone",
        "long_form",
        "long_story_parts",
        "independent_shorts",
        "long_form_plus_shorts",
    ] = "long_form_plus_shorts"
    shorts_count: int = Field(default=4, ge=1, le=20)
    provider: Optional[str] = None
    model: Optional[str] = None
    demo: bool = False


class ShortPlanRequest(BaseModel):
    project_id: int
    count: int = Field(default=4, ge=1, le=20)
    provider: Optional[str] = None
    model: Optional[str] = None


class AnimationRunRequest(BaseModel):
    project_id: int
    episode_id: Optional[int] = None
    engine: Literal["auto", "ffmpeg_storyboard", "remotion"] = "auto"
    style_id: Optional[int] = None
    overwrite: bool = False
    confirm: bool = False


class ReviewRequest(BaseModel):
    decision: Literal["approve", "reject", "changes", "defer", "manual"]
    reviewer: str = "Local user"
    notes: str = ""
    destinations: list[int] = Field(default_factory=list)
    scheduled_at: Optional[datetime] = None
    confirm: bool = False
    confirm_music_rights: bool = False


class ScheduleRequest(BaseModel):
    connection_id: int
    scheduled_at: Optional[datetime] = None
    publish_now: bool = False
    confirm: bool = False


class ApprovalSettingsUpdate(BaseModel):
    require_review: bool = True
    minimum_lead_minutes: int = Field(default=15, ge=1, le=10080)
    default_privacy: Literal["private", "unlisted", "public"] = "private"
    auto_schedule_after_approval: bool = False


# --------------------------------------------------------------------------- online music
class MusicSelectionCreate(BaseModel):
    destination: Literal["local", "youtube", "instagram"] = "local"
    provider: str = ""
    provider_track_id: str = ""
    track_db_id: Optional[int] = None
    audio_asset_id: Optional[int] = None
    local_asset_id: Optional[int] = None
    title: str = ""
    artist: str = ""
    channel_id: Optional[int] = None
    style_id: Optional[int] = None
    project_id: Optional[int] = None
    video_id: Optional[int] = None
    start_time: float = Field(default=0, ge=0)
    end_time: float = Field(default=0, ge=0)
    volume: float = Field(default=0.22, ge=0, le=1)
    fade_in: float = Field(default=0.8, ge=0, le=30)
    fade_out: float = Field(default=1.2, ge=0, le=30)
    ducking: bool = True
    method: Optional[Literal["embed", "native", "preview"]] = None
    rights_note: str = ""
    native_audio_id: str = ""
    materialize: bool = False
    replace: bool = False
    created_from: str = "music_picker"


class MusicSelectionUpdate(BaseModel):
    destination: Optional[Literal["local", "youtube", "instagram"]] = None
    start_time: Optional[float] = Field(default=None, ge=0)
    end_time: Optional[float] = Field(default=None, ge=0)
    volume: Optional[float] = Field(default=None, ge=0, le=1)
    fade_in: Optional[float] = Field(default=None, ge=0, le=30)
    fade_out: Optional[float] = Field(default=None, ge=0, le=30)
    ducking: Optional[bool] = None
    rights_note: Optional[str] = None
    native_audio_id: Optional[str] = None
    status: Optional[str] = None
    method: Optional[Literal["embed", "native", "preview"]] = None
    metadata: Optional[dict] = None


class MusicFavoriteRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    provider_track_id: str = Field(min_length=1, max_length=300)
    track_db_id: Optional[int] = None
    title: str = ""
    artist: str = ""
    artwork_url: str = ""
    preview_url: str = ""
    duration: float = 0
    license: str = ""
    license_url: str = ""
    metadata: dict = Field(default_factory=dict)
    remove: bool = False


class MusicProviderUpdate(BaseModel):
    enabled: Optional[bool] = None
    credential_value: Optional[str] = None
    clear_credential: bool = False
    config: Optional[dict] = None


class MusicPreviewRequest(BaseModel):
    video_id: Optional[int] = None
    seconds: float = Field(default=45, ge=5, le=120)


class MusicMaterializeRequest(BaseModel):
    channel_id: Optional[int] = None
    project_id: Optional[int] = None


# --------------------------------------------------------------------------- channel onboarding
class ChannelOnboardExtract(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    provider: Optional[str] = None
    model: Optional[str] = None
    use_ai: bool = True


class ChannelReferenceCreate(BaseModel):
    asset_ids: list[int] = Field(default_factory=list)
    paths: list[str] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    notes: str = ""
    name: str = ""


class ChannelReferenceAnalyze(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    notes: str = ""
    objective: str = ""
    name: str = "Channel reference analysis"


class PlaybookGenerate(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    use_ai: bool = True


class PlaybookUpdate(BaseModel):
    data: dict = Field(default_factory=dict)
    files: dict[str, str] = Field(default_factory=dict)
    scope: Literal["new_only", "selected", "all_future"] = "new_only"
    project_ids: list[int] = Field(default_factory=list)
    confirm: bool = False


class TemplateGenerate(BaseModel):
    formats: list[str] = Field(default_factory=list)
    provider: Optional[str] = None
    model: Optional[str] = None
    regenerate: bool = True


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    data: Optional[dict] = None
    active: Optional[bool] = None
