# Migration Report: Schema 2 to 3

- Date: 2026-11-28
- Branch: `workflow-upgrade`
- Baseline commit: `11b155d`
- Last pre-upgrade commit: `295d47d`
- Rollback tag: `checkpoint-before-workflow-upgrade-20261128-004548`
- App version: 1.0.0

## Backups and safety

| Item | Path / result |
| --- | --- |
| Pre-upgrade workspace and data ZIP | `C:\Users\LENOVO\AppData\Local\Temp\opencode\katha-pre-workflow-20261128-004548.zip` |
| Earlier database backup | `C:\Users\LENOVO\AppData\Local\Temp\opencode\katha-db-before-migration-20261122-172547.db` |
| Real database | `C:\Users\LENOVO\AppData\Local\Katha Studio\katha.db` |
| Migration test copy | `C:\Users\LENOVO\AppData\Local\Temp\opencode\katha-migration-test.db` |
| Integrity before work | `PRAGMA integrity_check = ok` |
| Schema before work | `PRAGMA user_version = 2` |

The migration was tested on a copy of the real database before the application was allowed to open the real one. The original database remains at version 2 until the updated app runs `init_db()`.

## Preserved data

The migration test copy retained:

| Record | Count before | Count after |
| --- | --- | --- |
| Channels | 1 | 1 |
| Projects | 0 | 0 |
| Videos | 7 | 7 |
| Episodes | 0 | 0 |
| Scenes | 0 | 0 |
| Social accounts | 0 | 0 |
| Browser accounts | 6 | 6 |
| Agent handoffs | 0 | 0 |
| Publications | 0 | 0 |
| Channel styles | 0 | 1 (default style) |

The existing channel `ANIMATION_PROJECT` path was preserved. The default style points at it; no files were moved.

## Additive schema changes

### New tables

- `channel_styles`
- `channel_connections`
- `reference_analyses`
- `production_stages`
- `short_clips`
- `review_decisions`

### New columns

| Table | Columns |
| --- | --- |
| `channels` | niche, target_audience, brand_voice, timezone, production defaults, publishing defaults |
| `projects` | style_id, brief, plan_format, video_type |
| `videos` | style_id, video_type, approval_status, review_notes, approved_at, approved_by, connection_id, output_state additions |
| `publications` | connection_id, remote_id, confirmed_at, review_decision_id |
| `assets` | style_id, analysis metadata |
| `voice_profiles` | style_id |
| `reference_styles` | analysis metadata |
| `agent_handoffs` | style_id |

All foreign keys use `ON DELETE SET NULL` or `ON DELETE CASCADE` according to ownership. Unique constraints protect channel/style slugs and connection keys. Indexes cover channel/default style, channel/platform connections, project/stage status and review queue lookups.

### Data mapping

1. `init_db()` runs the migration ladder, then `ensure_all_styles()`.
2. For each existing channel, a default `ChannelStyle` is created with:
   - `workspace_path = channel.animation_project_path`
   - `legacy_output_path = channel.output_folder`
   - `output_path = Outputs/<channel-slug>/default`
   - render defaults of 16:9, 1920x1080, 24 fps and the FFmpeg storyboard engine.
3. Existing projects, videos and voice profiles with no style are assigned to that default style by update.
4. Style workspace scaffolding and output folders are created if missing.
5. Existing guide files are not overwritten. `refresh_guides=True` is only used for an explicit style edit.

## Verification

| Check | Result |
| --- | --- |
| `PRAGMA user_version` on the copy | 3 |
| `PRAGMA integrity_check` | ok |
| Channels preserved | 1 |
| Videos preserved | 7 |
| Browser accounts preserved | 6 |
| Default style created | 1 |
| Original animation path preserved | yes |
| Backend tests | 33 passed |
| E2E tests | 6 passed |
| TypeScript renderer | passed |
| Electron TypeScript | passed |
| Vite production build | passed |

## Rollback

If the migration must be reversed:

1. Close Katha Studio completely.
2. Restore `%LOCALAPPDATA%\Katha Studio\katha.db` from the pre-upgrade backup or the ZIP above.
3. Restore `Documents\Katha Studio` only if workspace files were changed and you need the earlier copies.
4. Check out the rollback tag:

```powershell
git checkout checkpoint-before-workflow-upgrade-20261128-004548
```

5. Rebuild and start the app.

Restoring the database is the important step: the schema-3 tables and columns are additive, but an older backend does not know them. No historical video or publication is deleted by this migration.

## Notes and limits

- The real database is migrated on the next normal app launch. The app creates a shutdown backup, but take a manual backup first if you want a second copy.
- The default style slug is `default`, even though its display name is `Default style`.
- New styles are independent; their output folders are `Outputs/<channel-slug>/<style-slug>`.
- The test copy created real folders under `Documents\Katha Studio\Outputs\channel-1\default` because channel paths are absolute in the database. This is expected and does not affect the real channel's files.
- `tzdata==2026.6` is required on Windows so `zoneinfo` can resolve channel timezones in the packaged app.
- The installer remains unsigned.
