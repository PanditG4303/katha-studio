from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base, utcnow


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Channel(Base, TimestampMixin):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="Storytelling")
    language: Mapped[str] = mapped_column(String(40), default="Hindi")
    logo_path: Mapped[Optional[str]] = mapped_column(String(1000))
    preferred_formats: Mapped[list] = mapped_column(JSON, default=list)
    animation_style: Mapped[str] = mapped_column(Text, default="")
    narrator_voice: Mapped[str] = mapped_column(String(160), default="")
    voice_settings: Mapped[dict] = mapped_column(JSON, default=dict)
    subtitle_preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    typography: Mapped[dict] = mapped_column(JSON, default=dict)
    music_preferences: Mapped[str] = mapped_column(Text, default="")
    accent_color: Mapped[str] = mapped_column(String(20), default="#c88f78")
    niche: Mapped[str] = mapped_column(String(200), default="")
    target_audience: Mapped[str] = mapped_column(String(300), default="")
    brand_voice: Mapped[str] = mapped_column(Text, default="")
    timezone: Mapped[str] = mapped_column(String(80), default="local")
    main_topic: Mapped[str] = mapped_column(String(200), default="")
    region: Mapped[str] = mapped_column(String(120), default="")
    content_purpose: Mapped[str] = mapped_column(Text, default="")
    content_formats: Mapped[list] = mapped_column(JSON, default=list)
    image_preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    publishing_defaults: Mapped[dict] = mapped_column(JSON, default=dict)
    onboarding_status: Mapped[str] = mapped_column(String(40), default="basic")
    active_playbook_id: Mapped[Optional[int]] = mapped_column(Integer)
    playbook_version: Mapped[int] = mapped_column(Integer, default=0)
    channels_root: Mapped[Optional[str]] = mapped_column(String(1000))
    animation_project_path: Mapped[Optional[str]] = mapped_column(String(1000))
    output_folder: Mapped[Optional[str]] = mapped_column(String(1000))
    watch_folder: Mapped[Optional[str]] = mapped_column(String(1000))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)

    projects: Mapped[list["Project"]] = relationship(back_populates="channel", cascade="all, delete-orphan")
    voice_profiles: Mapped[list["VoiceProfile"]] = relationship(back_populates="channel")
    videos: Mapped[list["Video"]] = relationship(back_populates="channel")


class VoiceProfile(Base, TimestampMixin):
    __tablename__ = "voice_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(80), default="Custom")
    provider: Mapped[str] = mapped_column(String(40), default="elevenlabs")
    provider_voice_id: Mapped[str] = mapped_column(String(200), default="")
    model_id: Mapped[str] = mapped_column(String(200), default="")
    language: Mapped[str] = mapped_column(String(40), default="Hindi")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    description: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    channel: Mapped[Optional[Channel]] = relationship(back_populates="voice_profiles")


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Storytelling")
    language: Mapped[str] = mapped_column(String(40), default="Hindi")
    audience: Mapped[str] = mapped_column(String(120), default="General audience")
    format: Mapped[str] = mapped_column(String(40), default="long-form")
    aspect_ratio: Mapped[str] = mapped_column(String(20), default="16:9")
    tone: Mapped[str] = mapped_column(String(160), default="Cinematic")
    status: Mapped[str] = mapped_column(String(50), default="IDEA", index=True)
    idea: Mapped[dict] = mapped_column(JSON, default=dict)
    research_summary: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    source_status: Mapped[str] = mapped_column(String(120), default="Not researched")
    opening_hook: Mapped[str] = mapped_column(Text, default="")
    outro: Mapped[str] = mapped_column(Text, default="")
    cta: Mapped[str] = mapped_column(Text, default="")
    reference_style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("reference_styles.id"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    reference_analysis_id: Mapped[Optional[int]] = mapped_column(Integer)
    playbook_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_playbooks.id", ondelete="SET NULL"))
    template_id: Mapped[Optional[int]] = mapped_column(ForeignKey("content_templates.id", ondelete="SET NULL"))
    content_format: Mapped[str] = mapped_column(String(80), default="")
    production_overrides: Mapped[dict] = mapped_column(JSON, default=dict)
    brief: Mapped[dict] = mapped_column(JSON, default=dict)
    plan_format: Mapped[str] = mapped_column(String(60), default="long_form_plus_shorts")
    long_form_plan: Mapped[dict] = mapped_column(JSON, default=dict)
    animation_style: Mapped[str] = mapped_column(Text, default="")
    production_package_path: Mapped[Optional[str]] = mapped_column(String(1000))
    animation_episode_path: Mapped[Optional[str]] = mapped_column(String(1000))
    provider: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(200), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    last_error: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)

    channel: Mapped[Channel] = relationship(back_populates="projects")
    episodes: Mapped[list["Episode"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Episode.episode_number"
    )
    characters: Mapped[list["Character"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    videos: Mapped[list["Video"]] = relationship(back_populates="project")


class Episode(Base, TimestampMixin):
    __tablename__ = "episodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    episode_number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    narration_script: Mapped[str] = mapped_column(Text, default="")
    screenplay: Mapped[str] = mapped_column(Text, default="")
    opening_hook: Mapped[str] = mapped_column(Text, default="")
    outro: Mapped[str] = mapped_column(Text, default="")
    teaser: Mapped[str] = mapped_column(Text, default="")
    cta: Mapped[str] = mapped_column(Text, default="")
    estimated_duration: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(50), default="SCRIPT_READY")
    subtitle_path: Mapped[Optional[str]] = mapped_column(String(1000))
    audio_manifest_path: Mapped[Optional[str]] = mapped_column(String(1000))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    project: Mapped[Project] = relationship(back_populates="episodes")
    scenes: Mapped[list["Scene"]] = relationship(
        back_populates="episode", cascade="all, delete-orphan", order_by="Scene.scene_number"
    )
    videos: Mapped[list["Video"]] = relationship(back_populates="episode")


class Character(Base, TimestampMixin):
    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(160), default="Character")
    description: Mapped[str] = mapped_column(Text, default="")
    appearance: Mapped[str] = mapped_column(Text, default="")
    personality: Mapped[str] = mapped_column(Text, default="")
    continuity_notes: Mapped[str] = mapped_column(Text, default="")
    voice_profile_id: Mapped[Optional[int]] = mapped_column(ForeignKey("voice_profiles.id", ondelete="SET NULL"))

    project: Mapped[Project] = relationship(back_populates="characters")


class Scene(Base, TimestampMixin):
    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False)
    scene_number: Mapped[int] = mapped_column(Integer, default=1)
    heading: Mapped[str] = mapped_column(String(300), default="")
    start_time: Mapped[float] = mapped_column(Float, default=0)
    end_time: Mapped[float] = mapped_column(Float, default=0)
    action: Mapped[str] = mapped_column(Text, default="")
    visual_composition: Mapped[str] = mapped_column(Text, default="")
    background: Mapped[str] = mapped_column(Text, default="")
    lighting: Mapped[str] = mapped_column(Text, default="")
    camera_movement: Mapped[str] = mapped_column(Text, default="")
    expressions: Mapped[str] = mapped_column(Text, default="")
    animation_instructions: Mapped[str] = mapped_column(Text, default="")
    sound_effects: Mapped[str] = mapped_column(Text, default="")
    music_cue: Mapped[str] = mapped_column(Text, default="")
    transition: Mapped[str] = mapped_column(Text, default="Cut")
    continuity: Mapped[str] = mapped_column(Text, default="")
    narration: Mapped[str] = mapped_column(Text, default="")

    episode: Mapped[Episode] = relationship(back_populates="scenes")
    dialogue_lines: Mapped[list["DialogueLine"]] = relationship(
        back_populates="scene", cascade="all, delete-orphan", order_by="DialogueLine.line_order"
    )


class DialogueLine(Base, TimestampMixin):
    __tablename__ = "dialogue_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"), nullable=False)
    line_order: Mapped[int] = mapped_column(Integer, default=1)
    speaker: Mapped[str] = mapped_column(String(160), default="Narrator")
    speaker_type: Mapped[str] = mapped_column(String(40), default="narrator")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    emotion: Mapped[str] = mapped_column(String(160), default="Neutral")
    delivery: Mapped[str] = mapped_column(Text, default="")
    start_time: Mapped[float] = mapped_column(Float, default=0)
    end_time: Mapped[float] = mapped_column(Float, default=0)
    voice_profile_id: Mapped[Optional[int]] = mapped_column(ForeignKey("voice_profiles.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(40), default="")
    audio_path: Mapped[Optional[str]] = mapped_column(String(1000))
    audio_duration: Mapped[float] = mapped_column(Float, default=0)
    audio_status: Mapped[str] = mapped_column(String(40), default="pending")
    audio_error: Mapped[str] = mapped_column(Text, default="")

    scene: Mapped[Scene] = relationship(back_populates="dialogue_lines")


class IdeationSession(Base, TimestampMixin):
    __tablename__ = "ideation_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    request: Mapped[dict] = mapped_column(JSON, default=dict)
    analysis: Mapped[str] = mapped_column(Text, default="")
    suggested_structure: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="generating")
    provider: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(200), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    channel: Mapped[Channel] = relationship()
    ideas: Mapped[list["ContentIdea"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ContentIdea.id"
    )


class ContentIdea(Base, TimestampMixin):
    __tablename__ = "content_ideas"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("ideation_sessions.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    short_description: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    story_premise: Mapped[str] = mapped_column(Text, default="")
    why_interesting: Mapped[str] = mapped_column(Text, default="")
    estimated_duration: Mapped[int] = mapped_column(Integer, default=600)
    episode_count: Mapped[int] = mapped_column(Integer, default=1)
    visual_potential: Mapped[str] = mapped_column(Text, default="")
    source_status: Mapped[str] = mapped_column(String(160), default="")
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    raw: Mapped[dict] = mapped_column(JSON, default=dict)

    session: Mapped[IdeationSession] = relationship(back_populates="ideas")


class ReferenceStyle(Base, TimestampMixin):
    __tablename__ = "reference_styles"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="local")
    source_path: Mapped[str] = mapped_column(String(1000), default="")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    is_reusable: Mapped[bool] = mapped_column(Boolean, default=True)


class Asset(Base, TimestampMixin):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(40), default="reference")
    name: Mapped[str] = mapped_column(String(300), default="")
    path: Mapped[str] = mapped_column(String(1000), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class AudioAsset(Base, TimestampMixin):
    __tablename__ = "audio_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    episode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(40), default="music", index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    path: Mapped[str] = mapped_column(String(1000), nullable=False)
    duration: Mapped[float] = mapped_column(Float, default=0)
    bpm: Mapped[Optional[float]] = mapped_column(Float)
    energy: Mapped[Optional[float]] = mapped_column(Float)
    waveform: Mapped[list] = mapped_column(JSON, default=list)
    sections: Mapped[list] = mapped_column(JSON, default=list)
    lyrics: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    rights_note: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Video(Base, TimestampMixin):
    __tablename__ = "videos"
    __table_args__ = (Index("ix_videos_status_channel", "production_status", "channel_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    episode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="")
    episode_number: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    thumbnail_path: Mapped[Optional[str]] = mapped_column(String(1000))
    aspect_ratio: Mapped[str] = mapped_column(String(20), default="16:9")
    duration: Mapped[float] = mapped_column(Float, default=0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    fps: Mapped[float] = mapped_column(Float, default=0)
    codec: Mapped[str] = mapped_column(String(80), default="")
    project_location: Mapped[Optional[str]] = mapped_column(String(1000))
    production_package_path: Mapped[Optional[str]] = mapped_column(String(1000))
    audio_path: Mapped[Optional[str]] = mapped_column(String(1000))
    final_video_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    subtitle_path: Mapped[Optional[str]] = mapped_column(String(1000))
    thumbnail_source_path: Mapped[Optional[str]] = mapped_column(String(1000))
    production_status: Mapped[str] = mapped_column(String(50), default="ANIMATION_COMPLETED", index=True)
    youtube_status: Mapped[str] = mapped_column(String(50), default="not_uploaded")
    youtube_url: Mapped[Optional[str]] = mapped_column(String(1000))
    youtube_video_id: Mapped[Optional[str]] = mapped_column(String(80))
    youtube_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_accounts.id", ondelete="SET NULL"))
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    platform: Mapped[str] = mapped_column(String(40), default="youtube")
    source: Mapped[str] = mapped_column(String(40), default="watch_folder")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    file_mtime: Mapped[float] = mapped_column(Float, default=0)
    selected_agent: Mapped[str] = mapped_column(String(40), default="")
    browser_account_id: Mapped[Optional[int]] = mapped_column(Integer)
    platform_url: Mapped[str] = mapped_column(String(1000), default="")
    output_state: Mapped[str] = mapped_column(String(40), default="")
    music_mix_path: Mapped[Optional[str]] = mapped_column(String(1000))
    music_mix_status: Mapped[str] = mapped_column(String(40), default="")
    music_mix_error: Mapped[str] = mapped_column(Text, default="")
    video_type: Mapped[str] = mapped_column(String(40), default="long_form")
    approval_status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    approved_by: Mapped[str] = mapped_column(String(160), default="")
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    review_notes: Mapped[str] = mapped_column(Text, default="")
    source_short_id: Mapped[Optional[int]] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)

    channel: Mapped[Optional[Channel]] = relationship(back_populates="videos")
    project: Mapped[Optional[Project]] = relationship(back_populates="videos")
    episode: Mapped[Optional[Episode]] = relationship(back_populates="videos")
    publications: Mapped[list["Publication"]] = relationship(back_populates="video", cascade="all, delete-orphan")
    upload_jobs: Mapped[list["UploadJob"]] = relationship(back_populates="video", cascade="all, delete-orphan")


class SocialAccount(Base, TimestampMixin):
    __tablename__ = "social_accounts"
    __table_args__ = (UniqueConstraint("provider", "account_id", name="uq_social_provider_account"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), default="youtube")
    account_id: Mapped[str] = mapped_column(String(200), nullable=False)
    account_name: Mapped[str] = mapped_column(String(300), default="")
    handle: Mapped[str] = mapped_column(String(200), default="")
    avatar_url: Mapped[str] = mapped_column(String(1000), default="")
    token_ref: Mapped[str] = mapped_column(String(200), default="")
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="connected")
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class UploadJob(Base, TimestampMixin):
    __tablename__ = "upload_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_accounts.id", ondelete="SET NULL"))
    platform: Mapped[str] = mapped_column(String(40), default="youtube")
    status: Mapped[str] = mapped_column(String(40), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    remote_video_id: Mapped[str] = mapped_column(String(80), default="")
    remote_url: Mapped[str] = mapped_column(String(1000), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    video: Mapped[Video] = relationship(back_populates="upload_jobs")
    account: Mapped[Optional[SocialAccount]] = relationship()


class Publication(Base, TimestampMixin):
    __tablename__ = "publications"

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_accounts.id", ondelete="SET NULL"))
    platform: Mapped[str] = mapped_column(String(40), default="youtube")
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    remote_url: Mapped[str] = mapped_column(String(1000), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    connection_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_connections.id", ondelete="SET NULL"))
    remote_id: Mapped[str] = mapped_column(String(200), default="")
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    error: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[str] = mapped_column(String(160), default="")
    music_selection_id: Mapped[Optional[int]] = mapped_column(ForeignKey("music_selections.id", ondelete="SET NULL"))
    music_method: Mapped[str] = mapped_column(String(40), default="")
    music_status: Mapped[str] = mapped_column(String(40), default="")
    music_note: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    video: Mapped[Video] = relationship(back_populates="publications")
    channel: Mapped[Optional[Channel]] = relationship()


class ImportHistory(Base, TimestampMixin):
    __tablename__ = "import_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    file_mtime: Mapped[float] = mapped_column(Float, default=0)
    video_id: Mapped[Optional[int]] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(40), default="imported")
    message: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(40), default="watch_folder")


class JobRecord(Base, TimestampMixin):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class Provider(Base, TimestampMixin):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(120), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    base_url: Mapped[str] = mapped_column(String(1000), default="")
    models_url: Mapped[str] = mapped_column(String(1000), default="")
    default_model: Mapped[str] = mapped_column(String(200), default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    credential_ref: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(40), default="not_configured")
    last_tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_error: Mapped[str] = mapped_column(Text, default="")


class AppSetting(Base, TimestampMixin):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


# ---------------------------------------------------------------- animation agents
class AgentHandoff(Base, TimestampMixin):
    """A real production handoff to Claude Code, Antigravity or manual mode."""

    __tablename__ = "agent_handoffs"
    __table_args__ = (Index("ix_agent_handoffs_project", "project_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    episode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    agent: Mapped[str] = mapped_column(String(40), default="claude_code", index=True)
    mode: Mapped[str] = mapped_column(String(40), default="prepare")
    status: Mapped[str] = mapped_column(String(40), default="prepared", index=True)
    working_dir: Mapped[str] = mapped_column(String(1000), default="")
    package_path: Mapped[str] = mapped_column(String(1000), default="")
    prompt_path: Mapped[str] = mapped_column(String(1000), default="")
    prompt: Mapped[str] = mapped_column(Text, default="")
    command: Mapped[str] = mapped_column(String(2000), default="")
    pid: Mapped[Optional[int]] = mapped_column(Integer)
    exit_code: Mapped[Optional[int]] = mapped_column(Integer)
    output: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class ProjectLock(Base, TimestampMixin):
    """Cooperative project/episode lock shared by every animation agent."""

    __tablename__ = "project_locks"
    __table_args__ = (Index("ix_project_locks_active", "status", "project_id", "episode_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(40), default="project")
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    episode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"))
    agent: Mapped[str] = mapped_column(String(40), default="")
    handoff_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agent_handoffs.id", ondelete="SET NULL"))
    owner_token: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    acquired_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    released_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class Skill(Base, TimestampMixin):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    source: Mapped[str] = mapped_column(String(40), default="builtin")
    path: Mapped[str] = mapped_column(String(1000), default="")
    compatible_agents: Mapped[list] = mapped_column(JSON, default=list)
    required_tools: Mapped[list] = mapped_column(JSON, default=list)
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    installed_agents: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="available")
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class McpServer(Base, TimestampMixin):
    __tablename__ = "mcp_servers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    transport: Mapped[str] = mapped_column(String(40), default="stdio")
    command: Mapped[str] = mapped_column(String(1000), default="")
    args: Mapped[list] = mapped_column(JSON, default=list)
    url: Mapped[str] = mapped_column(String(1000), default="")
    env_keys: Mapped[list] = mapped_column(JSON, default=list)
    agents: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="configured")
    source_path: Mapped[str] = mapped_column(String(1000), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    config: Mapped[dict] = mapped_column(JSON, default=dict)


# ---------------------------------------------------------------- browser profiles
class BrowserAccount(Base, TimestampMixin):
    __tablename__ = "browser_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(40), default="youtube", index=True)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    profile_dir: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(40), default="not_opened")
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_check_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    detected_identity: Mapped[str] = mapped_column(String(300), default="")
    identity_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class BrowserPublish(Base, TimestampMixin):
    """A browser-driven publishing attempt. Status is only advanced on real confirmation."""

    __tablename__ = "browser_publishes"
    __table_args__ = (Index("ix_browser_publishes_status", "status", "platform"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    browser_account_id: Mapped[int] = mapped_column(ForeignKey("browser_accounts.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="youtube")
    action: Mapped[str] = mapped_column(String(40), default="publish")
    status: Mapped[str] = mapped_column(String(40), default="queued")
    stage: Mapped[str] = mapped_column(String(80), default="Queued")
    title: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    visibility: Mapped[str] = mapped_column(String(40), default="private")
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    remote_url: Mapped[str] = mapped_column(String(1000), default="")
    remote_id: Mapped[str] = mapped_column(String(200), default="")
    screenshot_path: Mapped[Optional[str]] = mapped_column(String(1000))
    log: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    confirmation_required: Mapped[bool] = mapped_column(Boolean, default=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------- styles and connections
class ChannelStyle(Base, TimestampMixin):
    """A permanent content style / animation profile inside a channel."""

    __tablename__ = "channel_styles"
    __table_args__ = (
        UniqueConstraint("channel_id", "slug", name="uq_channel_style_slug"),
        Index("ix_channel_styles_channel_default", "channel_id", "is_default"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="active")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    workspace_path: Mapped[str] = mapped_column(String(1000), default="")
    output_path: Mapped[str] = mapped_column(String(1000), default="")
    watch_path: Mapped[str] = mapped_column(String(1000), default="")
    legacy_output_path: Mapped[str] = mapped_column(String(1000), default="")
    visual_guide: Mapped[str] = mapped_column(Text, default="")
    character_bible: Mapped[str] = mapped_column(Text, default="")
    animation_conventions: Mapped[str] = mapped_column(Text, default="")
    audio_guide: Mapped[str] = mapped_column(Text, default="")
    agent_instructions: Mapped[str] = mapped_column(Text, default="")
    references: Mapped[list] = mapped_column(JSON, default=list)
    render_settings: Mapped[dict] = mapped_column(JSON, default=dict)
    aspect_ratio: Mapped[str] = mapped_column(String(20), default="16:9")
    resolution: Mapped[str] = mapped_column(String(40), default="1920x1080")
    fps: Mapped[int] = mapped_column(Integer, default=24)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class ChannelConnection(Base, TimestampMixin):
    """An explicit publishing destination assigned to one Katha channel."""

    __tablename__ = "channel_connections"
    __table_args__ = (
        UniqueConstraint("connection_key", name="uq_channel_connection_key"),
        Index("ix_channel_connections_channel_platform", "channel_id", "platform", "enabled"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="youtube")
    connection_key: Mapped[str] = mapped_column(String(240), nullable=False)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_accounts.id", ondelete="SET NULL"))
    browser_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("browser_accounts.id", ondelete="SET NULL"))
    display_name: Mapped[str] = mapped_column(String(300), default="")
    remote_account_id: Mapped[str] = mapped_column(String(200), default="")
    identity_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    visibility: Mapped[str] = mapped_column(String(40), default="private")
    category: Mapped[str] = mapped_column(String(80), default="24")
    playlist_id: Mapped[str] = mapped_column(String(200), default="")
    caption_template: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    schedule_preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="unverified")
    last_error: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class ReferenceAnalysis(Base, TimestampMixin):
    __tablename__ = "reference_analyses"
    __table_args__ = (Index("ix_reference_analyses_project", "project_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    asset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"))
    source_type: Mapped[str] = mapped_column(String(40), default="upload")
    source_path: Mapped[str] = mapped_column(String(1000), default="")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    name: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(40), default="queued", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0)
    provider: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(200), default="")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    transcript: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    brief: Mapped[dict] = mapped_column(JSON, default=dict)
    completeness: Mapped[dict] = mapped_column(JSON, default=dict)
    failed_items: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    job_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))


class ProductionStage(Base, TimestampMixin):
    __tablename__ = "production_stages"
    __table_args__ = (Index("ix_production_stages_project", "project_id", "stage", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    episode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    video_id: Mapped[Optional[int]] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class ShortClip(Base, TimestampMixin):
    __tablename__ = "short_clips"
    __table_args__ = (Index("ix_short_clips_project_status", "project_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    episode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"))
    video_id: Mapped[Optional[int]] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    hook: Mapped[str] = mapped_column(Text, default="")
    start_time: Mapped[float] = mapped_column(Float, default=0)
    end_time: Mapped[float] = mapped_column(Float, default=0)
    narration: Mapped[str] = mapped_column(Text, default="")
    subtitles: Mapped[str] = mapped_column(Text, default="")
    scene_ids: Mapped[list] = mapped_column(JSON, default=list)
    animation_directions: Mapped[str] = mapped_column(Text, default="")
    thumbnail_path: Mapped[Optional[str]] = mapped_column(String(1000))
    social_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    file_path: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(40), default="planned")
    error: Mapped[str] = mapped_column(Text, default="")
    continuity: Mapped[dict] = mapped_column(JSON, default=dict)


class ReviewDecision(Base, TimestampMixin):
    __tablename__ = "review_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(40), default="pending")
    reviewer: Mapped[str] = mapped_column(String(160), default="Local user")
    notes: Mapped[str] = mapped_column(Text, default="")
    destinations: Mapped[list] = mapped_column(JSON, default=list)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


# ---------------------------------------------------------------- channel playbooks
class ChannelPlaybook(Base, TimestampMixin):
    """A versioned, editable channel identity and production playbook."""

    __tablename__ = "channel_playbooks"
    __table_args__ = (
        UniqueConstraint("channel_id", "version", name="uq_channel_playbook_version"),
        Index("ix_channel_playbooks_channel", "channel_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(40), default="draft")
    source: Mapped[str] = mapped_column(String(40), default="local")
    provider: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(200), default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    files_path: Mapped[str] = mapped_column(String(1000), default="")
    reference_analysis_ids: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    applied_scope: Mapped[str] = mapped_column(String(40), default="new_only")
    applied_project_ids: Mapped[list] = mapped_column(JSON, default=list)


class ContentTemplate(Base, TimestampMixin):
    """A reusable production template for one selected content format."""

    __tablename__ = "content_templates"
    __table_args__ = (
        UniqueConstraint("channel_id", "format_key", "version", name="uq_content_template_version"),
        Index("ix_content_templates_channel_active", "channel_id", "active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    playbook_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_playbooks.id", ondelete="SET NULL"))
    format_key: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(40), default="local")
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class ChannelReference(Base, TimestampMixin):
    """A channel-level reference and its real analysis result."""

    __tablename__ = "channel_references"
    __table_args__ = (Index("ix_channel_references_channel", "channel_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(300), default="")
    source_type: Mapped[str] = mapped_column(String(40), default="upload")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    path: Mapped[str] = mapped_column(String(1000), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="ready")
    analysis_id: Mapped[Optional[int]] = mapped_column(ForeignKey("reference_analyses.id", ondelete="SET NULL"))
    error: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------- online music
class MusicProviderSetting(Base, TimestampMixin):
    """Provider configuration. Secrets are stored by reference, never in SQLite."""

    __tablename__ = "music_provider_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(160), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(40), default="unconfigured")
    credential_ref: Mapped[str] = mapped_column(String(200), default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    last_tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_error: Mapped[str] = mapped_column(Text, default="")


class MusicTrack(Base, TimestampMixin):
    """Cached provider metadata. No copyrighted audio is stored here."""

    __tablename__ = "music_tracks"
    __table_args__ = (
        UniqueConstraint("provider", "provider_track_id", name="uq_music_track_provider_id"),
        Index("ix_music_tracks_provider_title", "provider", "title"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_track_id: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="")
    artist: Mapped[str] = mapped_column(String(300), default="")
    artwork_url: Mapped[str] = mapped_column(String(2000), default="")
    preview_url: Mapped[str] = mapped_column(String(2000), default="")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    duration: Mapped[float] = mapped_column(Float, default=0)
    license: Mapped[str] = mapped_column(String(160), default="")
    license_url: Mapped[str] = mapped_column(String(1000), default="")
    attribution: Mapped[str] = mapped_column(Text, default="")
    genres: Mapped[list] = mapped_column(JSON, default=list)
    moods: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    is_free: Mapped[bool] = mapped_column(Boolean, default=False)
    commercial_use: Mapped[bool] = mapped_column(Boolean, default=False)
    embed_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    download_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    native_only: Mapped[bool] = mapped_column(Boolean, default=False)
    popularity: Mapped[Optional[float]] = mapped_column(Float)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    last_fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class MusicSelection(Base, TimestampMixin):
    """A destination-specific music decision attached to a project or video."""

    __tablename__ = "music_selections"
    __table_args__ = (
        Index("ix_music_selections_project_destination", "project_id", "destination"),
        Index("ix_music_selections_video_destination", "video_id", "destination"),
        Index("ix_music_selections_channel", "channel_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    style_id: Mapped[Optional[int]] = mapped_column(ForeignKey("channel_styles.id", ondelete="SET NULL"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    video_id: Mapped[Optional[int]] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    destination: Mapped[str] = mapped_column(String(40), default="local")
    provider: Mapped[str] = mapped_column(String(40), default="")
    track_id: Mapped[Optional[int]] = mapped_column(ForeignKey("music_tracks.id", ondelete="SET NULL"))
    provider_track_id: Mapped[str] = mapped_column(String(300), default="")
    track_title: Mapped[str] = mapped_column(String(300), default="")
    artist: Mapped[str] = mapped_column(String(300), default="")
    artwork_url: Mapped[str] = mapped_column(String(2000), default="")
    preview_url: Mapped[str] = mapped_column(String(2000), default="")
    duration: Mapped[float] = mapped_column(Float, default=0)
    license: Mapped[str] = mapped_column(String(160), default="")
    license_url: Mapped[str] = mapped_column(String(1000), default="")
    attribution: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    start_time: Mapped[float] = mapped_column(Float, default=0)
    end_time: Mapped[float] = mapped_column(Float, default=0)
    volume: Mapped[float] = mapped_column(Float, default=0.22)
    fade_in: Mapped[float] = mapped_column(Float, default=0.8)
    fade_out: Mapped[float] = mapped_column(Float, default=1.2)
    ducking: Mapped[bool] = mapped_column(Boolean, default=True)
    method: Mapped[str] = mapped_column(String(40), default="embed")
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    audio_asset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("audio_assets.id", ondelete="SET NULL"))
    dialogue_line_id: Mapped[Optional[int]] = mapped_column(ForeignKey("dialogue_lines.id", ondelete="SET NULL"))
    native_audio_id: Mapped[str] = mapped_column(String(300), default="")
    rights_note: Mapped[str] = mapped_column(Text, default="")
    rendered_path: Mapped[Optional[str]] = mapped_column(String(1000))
    render_status: Mapped[str] = mapped_column(String(40), default="")
    render_error: Mapped[str] = mapped_column(Text, default="")
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class MusicFavorite(Base, TimestampMixin):
    __tablename__ = "music_favorites"
    __table_args__ = (UniqueConstraint("provider", "provider_track_id", name="uq_music_favorite_provider_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_track_id: Mapped[str] = mapped_column(String(300), nullable=False)
    track_id: Mapped[Optional[int]] = mapped_column(ForeignKey("music_tracks.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), default="")
    artist: Mapped[str] = mapped_column(String(300), default="")
    artwork_url: Mapped[str] = mapped_column(String(2000), default="")
    preview_url: Mapped[str] = mapped_column(String(2000), default="")
    duration: Mapped[float] = mapped_column(Float, default=0)
    license: Mapped[str] = mapped_column(String(160), default="")
    license_url: Mapped[str] = mapped_column(String(1000), default="")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
