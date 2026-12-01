# Schema 4 migration

Schema 4 adds online music discovery, destination-specific music selections and the channel onboarding/playbook system. It is **additive**: no existing table is dropped, no existing column is renamed and no row is rewritten.

- From: schema 3
- To: schema 4
- Date: 2026-11-29
- Branch: `music-onboarding`
- Pre-feature backup: `C:\Users\LENOVO\AppData\Local\Temp\opencode\katha-pre-music-20261128-210103.zip`
- Rollback tag: `checkpoint-before-music-onboarding-20261128-210103`

## New tables

| Table | Purpose |
| --- | --- |
| `channel_playbooks` | Versioned channel playbook data, nine-file workspace path, source, limitations and applied scope |
| `content_templates` | Per-format editable template, version, active flag and structured data |
| `channel_references` | URLs, files, text and notes with analysis status and errors |
| `music_provider_settings` | Provider configuration state; credentials remain in Windows Credential Manager |
| `music_tracks` | Cached provider metadata and licence flags only; catalogue audio is never stored unless the provider permits download |
| `music_selections` | Destination-scoped track/segment/volume/fade/ducking/rights/handoff record |
| `music_favorites` | Local favourite marker across providers |

## Extended tables

| Table | New columns |
| --- | --- |
| `channels` | `main_topic`, `region`, `content_purpose`, `content_formats`, `image_preferences`, `publishing_defaults`, `onboarding_status`, `active_playbook_id`, `playbook_version` |
| `projects` | `playbook_id`, `template_id`, `content_format`, `production_overrides` |
| `videos` | `music_mix_path`, `music_mix_status`, `music_mix_error` |
| `publications` | `music_selection_id`, `music_method`, `music_status`, `music_note` |

New indexes cover channel playbooks, active templates, references, cached tracks and destination-scoped selections.

## Verification

1. The pre-feature database was copied and checked at schema 3: `PRAGMA integrity_check` returned `ok`; one channel and seven videos were present.
2. A fresh database was created from the current SQLAlchemy metadata and reached `user_version=4`.
3. A copy of the real backup was migrated through the same ladder and reached `user_version=4` with existing rows intact.
4. The real database at `%LOCALAPPDATA%\Katha Studio\katha.db` is upgraded only when the updated app next runs `init_db()`.
5. Backend tests create fresh databases and exercise the new tables through the real API.

## Behaviour after migration

- Existing channels receive an empty `content_formats` list and `onboarding_status='basic'`. Opening the channel wizard or Playbook tab lets you generate a playbook without changing existing projects.
- Existing projects keep their scripts, scenes, audio and renders. A playbook edit records a link and override metadata only; it never rewrites existing work.
- Existing videos keep their files and approval state. Music mix fields start empty.
- Existing publications keep their platform status; music fields start empty and are filled only for new approvals.
- Existing music assets, favourites, categories, rights notes, waveforms, BPM, durations and project assignments remain in the `audio_assets` table.

## Rollback

A schema rollback is not performed in place. To return to the previous build:

1. Close Katha Studio.
2. Restore the pre-feature backup zip or the database copy taken before the upgrade.
3. Check out the rollback tag or the previous commit.
4. Rebuild/install that build and open the app.

The migration does not delete files from the workspace. Playbook files written under `Channels/<channel-slug>/PLAYBOOK` are ordinary files and can be kept or removed separately.
