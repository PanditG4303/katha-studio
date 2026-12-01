"""Lightweight, transactional SQLite schema migrations.

Version 1 is the initial schema created by SQLAlchemy metadata. Future schema
changes must be appended here so existing Katha Studio databases upgrade in
place without losing projects.
"""
from __future__ import annotations

import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

MIGRATIONS: dict[int, list[str]] = {
    1: [
        # Initial schema. SQLAlchemy create_all handles table creation.
    ],
    2: [
        # Animation agents, project locks, shared skills/MCP and browser publishing.
        "ALTER TABLE videos ADD COLUMN selected_agent VARCHAR(40) DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN browser_account_id INTEGER",
        "ALTER TABLE videos ADD COLUMN platform_url VARCHAR(1000) DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN output_state VARCHAR(40) DEFAULT ''",
        "CREATE INDEX IF NOT EXISTS ix_videos_browser_account ON videos (browser_account_id)",
        "CREATE INDEX IF NOT EXISTS ix_browser_accounts_platform ON browser_accounts (platform, archived)",
    ],
    3: [
        # Channel/style separation, reference-first production, review and
        # connection-scoped publishing. New tables are created by SQLAlchemy
        # metadata before this ladder runs; existing rows keep their values.
        "ALTER TABLE channels ADD COLUMN niche VARCHAR(200) DEFAULT ''",
        "ALTER TABLE channels ADD COLUMN target_audience VARCHAR(300) DEFAULT ''",
        "ALTER TABLE channels ADD COLUMN brand_voice TEXT DEFAULT ''",
        "ALTER TABLE channels ADD COLUMN timezone VARCHAR(80) DEFAULT 'local'",
        "ALTER TABLE voice_profiles ADD COLUMN style_id INTEGER REFERENCES channel_styles(id) ON DELETE SET NULL",
        "ALTER TABLE projects ADD COLUMN style_id INTEGER REFERENCES channel_styles(id) ON DELETE SET NULL",
        "ALTER TABLE projects ADD COLUMN reference_analysis_id INTEGER",
        "ALTER TABLE projects ADD COLUMN brief JSON DEFAULT '{}'",
        "ALTER TABLE projects ADD COLUMN plan_format VARCHAR(60) DEFAULT 'long_form_plus_shorts'",
        "ALTER TABLE projects ADD COLUMN long_form_plan JSON DEFAULT '{}'",
        "ALTER TABLE reference_styles ADD COLUMN style_id INTEGER REFERENCES channel_styles(id) ON DELETE SET NULL",
        "ALTER TABLE assets ADD COLUMN style_id INTEGER REFERENCES channel_styles(id) ON DELETE SET NULL",
        "ALTER TABLE videos ADD COLUMN style_id INTEGER REFERENCES channel_styles(id) ON DELETE SET NULL",
        "ALTER TABLE videos ADD COLUMN video_type VARCHAR(40) DEFAULT 'long_form'",
        "ALTER TABLE videos ADD COLUMN approval_status VARCHAR(40) DEFAULT 'draft'",
        "ALTER TABLE videos ADD COLUMN approved_by VARCHAR(160) DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN approved_at DATETIME",
        "ALTER TABLE videos ADD COLUMN review_notes TEXT DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN source_short_id INTEGER",
        "ALTER TABLE publications ADD COLUMN connection_id INTEGER REFERENCES channel_connections(id) ON DELETE SET NULL",
        "ALTER TABLE publications ADD COLUMN remote_id VARCHAR(200) DEFAULT ''",
        "ALTER TABLE publications ADD COLUMN confirmed_at DATETIME",
        "ALTER TABLE publications ADD COLUMN error TEXT DEFAULT ''",
        "ALTER TABLE publications ADD COLUMN approved_by VARCHAR(160) DEFAULT ''",
        "ALTER TABLE agent_handoffs ADD COLUMN style_id INTEGER REFERENCES channel_styles(id) ON DELETE SET NULL",
        "CREATE INDEX IF NOT EXISTS ix_channel_styles_channel_default ON channel_styles (channel_id, is_default)",
        "CREATE INDEX IF NOT EXISTS ix_projects_style ON projects (style_id)",
        "CREATE INDEX IF NOT EXISTS ix_videos_style_approval ON videos (style_id, approval_status)",
        "CREATE INDEX IF NOT EXISTS ix_videos_approval_status ON videos (approval_status)",
        "CREATE INDEX IF NOT EXISTS ix_reference_analyses_project ON reference_analyses (project_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_production_stages_project ON production_stages (project_id, stage, status)",
        "CREATE INDEX IF NOT EXISTS ix_short_clips_project_status ON short_clips (project_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_publications_connection ON publications (connection_id)",
        "CREATE INDEX IF NOT EXISTS ix_review_decisions_video ON review_decisions (video_id)",
    ],
    4: [
        # Online music discovery, channel playbooks/templates and music-aware
        # publishing. New tables are created from SQLAlchemy metadata; existing
        # rows keep every value and every historical video/publication.
        "ALTER TABLE channels ADD COLUMN main_topic VARCHAR(200) DEFAULT ''",
        "ALTER TABLE channels ADD COLUMN region VARCHAR(120) DEFAULT ''",
        "ALTER TABLE channels ADD COLUMN content_purpose TEXT DEFAULT ''",
        "ALTER TABLE channels ADD COLUMN content_formats JSON DEFAULT '[]'",
        "ALTER TABLE channels ADD COLUMN image_preferences JSON DEFAULT '{}'",
        "ALTER TABLE channels ADD COLUMN publishing_defaults JSON DEFAULT '{}'",
        "ALTER TABLE channels ADD COLUMN onboarding_status VARCHAR(40) DEFAULT 'basic'",
        "ALTER TABLE channels ADD COLUMN active_playbook_id INTEGER",
        "ALTER TABLE channels ADD COLUMN playbook_version INTEGER DEFAULT 0",
        "ALTER TABLE projects ADD COLUMN playbook_id INTEGER REFERENCES channel_playbooks(id) ON DELETE SET NULL",
        "ALTER TABLE projects ADD COLUMN template_id INTEGER REFERENCES content_templates(id) ON DELETE SET NULL",
        "ALTER TABLE projects ADD COLUMN content_format VARCHAR(80) DEFAULT ''",
        "ALTER TABLE projects ADD COLUMN production_overrides JSON DEFAULT '{}'",
        "ALTER TABLE videos ADD COLUMN music_mix_path VARCHAR(1000)",
        "ALTER TABLE videos ADD COLUMN music_mix_status VARCHAR(40) DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN music_mix_error TEXT DEFAULT ''",
        "ALTER TABLE publications ADD COLUMN music_selection_id INTEGER REFERENCES music_selections(id) ON DELETE SET NULL",
        "ALTER TABLE publications ADD COLUMN music_method VARCHAR(40) DEFAULT ''",
        "ALTER TABLE publications ADD COLUMN music_status VARCHAR(40) DEFAULT ''",
        "ALTER TABLE publications ADD COLUMN music_note TEXT DEFAULT ''",
        "CREATE INDEX IF NOT EXISTS ix_channel_playbooks_channel ON channel_playbooks (channel_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_content_templates_channel_active ON content_templates (channel_id, active)",
        "CREATE INDEX IF NOT EXISTS ix_channel_references_channel ON channel_references (channel_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_music_tracks_provider_title ON music_tracks (provider, title)",
        "CREATE INDEX IF NOT EXISTS ix_music_selections_project_destination ON music_selections (project_id, destination)",
        "CREATE INDEX IF NOT EXISTS ix_music_selections_video_destination ON music_selections (video_id, destination)",
        "CREATE INDEX IF NOT EXISTS ix_music_selections_channel ON music_selections (channel_id, created_at)",
    ],
}


def run_migrations(engine: Engine) -> None:
    with engine.begin() as conn:
        current = int(conn.execute(text("PRAGMA user_version")).scalar() or 0)
        target = max(MIGRATIONS)
        if current >= target:
            return
        for version in range(current + 1, target + 1):
            logger.info("Applying database migration %s", version)
            for statement in MIGRATIONS.get(version, []):
                try:
                    conn.execute(text(statement))
                except Exception as exc:
                    # Fresh databases are created from the current SQLAlchemy
                    # metadata, so a column added by a migration may already
                    # exist. That is the only safe, idempotent exception.
                    if "duplicate column name" in str(exc).lower():
                        logger.debug("Migration %s column already present: %s", version, statement[:80])
                        continue
                    raise
            conn.execute(text(f"PRAGMA user_version={version}"))
        logger.info("Database schema upgraded from %s to %s", current, target)
