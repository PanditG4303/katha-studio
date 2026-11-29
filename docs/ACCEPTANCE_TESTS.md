# Acceptance Tests

This document records what was verified automatically, what was verified locally without external credentials, and what still requires your authentication. A test is never marked passed on faith.

- Date: 2026-11-29
- App version: 1.0.0
- Database schema: version 4 (additive)
- Branch: `music-onboarding`
- Baseline commit: `7918417`
- Rollback tag: `checkpoint-before-music-onboarding-20261128-210103`
- Pre-feature backup: `C:\Users\LENOVO\AppData\Local\Temp\opencode\katha-pre-music-20261128-210103.zip`
- Earlier migration report: [MIGRATION_V3.md](MIGRATION_V3.md)
- Schema 4 report: [MIGRATION_V4.md](MIGRATION_V4.md)

---

## 1. Automated verification - passed

| Area | Command | Result |
| --- | --- | --- |
| Backend integration | `backend\.venv\Scripts\python.exe -m pytest backend\tests -q` | **39 passed**, 3 warnings |
| Renderer types | `npx tsc --noEmit` | Passed |
| Electron types | `npx tsc -p electron/tsconfig.json --noEmit` | Passed |
| Production build | `npm run build` | Passed; Vite built 2019 modules (chunk-size warning only) |
| End-to-end | `npm run test:e2e` | **8 passed** |
| Packaged backend | `release\win-unpacked\resources\backend\katha-backend\katha-backend.exe` on temporary data folders | Started on `127.0.0.1:8877`; `/api/health` returned ok; database reached `user_version=4`, `integrity_check=ok`, 7 new music/playbook tables and 5 seeded music providers |
| Installer | `npm run dist` | `release\Katha Studio Setup 1.0.0.exe` rebuilt (unsigned, 196.9 MB) |

The E2E suite uses `.testdata\e2e` and never touches the real library. It builds the renderer first because Electron loads `dist/index.html`.

### E2E coverage

1. Creates a channel through the seven-step onboarding wizard, writes nine playbook files, generates format templates, finishes onboarding and adds a second independent style.
2. Shows the honest online music sources and saves an Instagram native handoff without substituting a track.
3. Analyses a reference note and writes a demo script from the brief.
4. Opens every primary studio section and the advanced controls in Settings.
5. Imports a validated film from the style output folder.
6. Reuses audio from a rendered video and opens the real segment/volume/fade/ducking controls.
7. Shows the imported film in the review queue and prepares an Instagram reminder.
8. Renders Settings diagnostics and keeps the console clean.

---

## 2. The fourteen acceptance tests

| # | Acceptance test | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Two styles per channel with separate workspaces | **Passed** | `test_default_style_maps_existing_channel_and_second_style_is_separate`; E2E style creation |
| 2 | Pre-migration channels and data preserved | **Passed** | Migration copy: schema 3, 1 channel, 7 videos, 6 browser accounts, 1 default style; original `ANIMATION_PROJECT` path unchanged |
| 3 | Real reference analysis | **Partially verified** | Text/notes analysis and brief generation tested; FFmpeg frame/audio extraction code runs locally; vision analysis awaits a provider key |
| 4 | Long-form plus coherent shorts | **Passed** | Demo long-form script in E2E; `test_shorts_plan_uses_real_narration_timing_and_scene_boundaries` |
| 5 | Full narration without spoken production notes | **Passed locally / awaiting ElevenLabs** | Windows SAPI synthesis test passed on this machine; ElevenLabs needs a key |
| 6 | Correct style project, character bible and manifest | **Passed** | Style creation and workspace scaffolding test; guides and `ASSET_MANIFEST.json` written |
| 7 | Real FFprobe-valid render | **Passed** | `test_real_ffmpeg_storyboard_render_and_review` |
| 8 | Channel/style-scoped import | **Passed** | E2E imports from `Outputs/<channel>/<style>/READY`; watcher style-first scan |
| 9 | Review queue and approval gate | **Passed** | Approval/rejection tests; unapproved upload refused; E2E review queue |
| 10 | Two channels mapped to two YouTube accounts | **Awaiting authentication** | Cross-channel and default safeguards tested; real accounts need OAuth |
| 11 | Real YouTube schedule confirmation | **Awaiting authentication** | Scheduling engine and approval gate tested; remote confirmation needs a real upload |
| 12 | Verified Instagram genuine result | **Awaiting authentication** | Manual preparation tested in E2E; guided browser needs a signed-in profile |
| 13 | Restart recovery without duplicates | **Passed** | `test_restart_marks_interrupted_upload_failed_without_creating_another` |
| 14 | Full regression suite | **Passed** | 39 backend, 8 E2E, both typechecks and production build |

### Music and channel-onboarding acceptance tests

| # | Acceptance test | Status | Evidence |
| --- | --- | --- | --- |
| M1 | Official music APIs only; no scraping or fake trends | **Passed** | `test_music_provider_catalog_and_native_tabs_are_honest`; Openverse and Jamendo adapters; native-only providers expose guidance |
| M2 | Music tabs reflect genuine availability | **Passed** | Provider/tab test and E2E tab check; Trending appears only when a provider exposes real popularity |
| M3 | Instagram never silently substitutes another track | **Passed** | Native handoff test and E2E `Finish music selection inside Instagram` |
| M4 | Destination-specific music and replacement guard | **Passed** | `test_native_handoff_destination_isolation_and_replacement_guard`; publication records `music_selection_id`, method, status and note |
| M5 | Favourites and recent selections | **Passed** | `test_favourites_and_recent_are_real_local_records` |
| M6 | Original audio from narration and existing video | **Passed** | `test_original_audio_from_narration_and_existing_video`; E2E `Audio from e2e finished film` |
| M7 | Segment, volume, fades and voiceover ducking | **Passed locally** | FFmpeg mix/preview test with real audio; E2E opens the real controls |
| M8 | Seven-step channel onboarding | **Passed** | E2E wizard: identity extraction, formats, references, playbook, templates, connections, preview and finish |
| M9 | Nine real editable playbook files | **Passed** | Onboarding test verifies all nine files and their content |
| M10 | Scoped playbook edits do not rewrite existing work | **Passed** | Scoped PATCH test; existing project hook and overrides remain unchanged |
| M11 | Templates, production defaults and finalize | **Passed** | Template generation/versioning, defaults, finalize and preview tests |
| M12 | Review blocks unverified music rights | **Passed** | Licence gate test; approval records native and embedded destination music |
| M13 | Instagram/YouTube native catalogue attachment | **Awaiting platform API** | No official Instagram Audio API or YouTube Data API music attachment; Katha prepares handoffs instead |

---

## 3. Detailed evidence

### 3.1 Styles and workspaces

- A channel's existing `ANIMATION_PROJECT` becomes the default style workspace. No files are moved.
- A second style receives an independent workspace and `Outputs/<channel-slug>/<style-slug>`.
- Style guides, character bible, conventions, audio guide, `STYLE_PROFILE.json` and `ASSET_MANIFEST.json` are created when missing.
- Deleting a style is refused while projects or videos reference it, and the default style cannot be removed until another default is chosen.
- Verified by `backend\tests\test_workflow_upgrade.py::test_default_style_maps_existing_channel_and_second_style_is_separate` and the first E2E test.

### 3.2 Database migration

Migration was tested on a copy of the real database before the app was allowed to open the real one.

| Record | Before | After |
| --- | --- | --- |
| Schema version | 2 | 3 |
| Channels | 1 | 1 |
| Projects | 0 | 0 |
| Videos | 7 | 7 |
| Episodes | 0 | 0 |
| Scenes | 0 | 0 |
| Social accounts | 0 | 0 |
| Browser accounts | 6 | 6 |
| Agent handoffs | 0 | 0 |
| Publications | 0 | 0 |
| Channel styles | 0 | 1 (default) |

`PRAGMA integrity_check` returned `ok`. The real database remains at version 2 until the updated app runs `init_db()`. See [MIGRATION_V3.md](MIGRATION_V3.md) for mapping, rollback and no-data-loss details.

### 3.3 Reference analysis

- Notes and objective analysis produces an editable brief through the real API.
- With no provider, the result is `partial` and clearly labels the missing creative text analysis. The brief and format choices still work.
- FFmpeg frame extraction, FFprobe metadata and audio extraction are implemented and used when a real file is uploaded.
- A private, blocked or unsupported URL is recorded as a failure and never reported as analysed.
- Vision interpretation requires a configured vision-capable model. This is listed under awaiting authentication because no provider key is stored in the test environment.

### 3.4 Script, voice and shorts

- The demo script is clearly labelled fictional material and creates real episode/scene/dialogue records.
- Windows SAPI generated a real audio file for a dialogue line and marked the line ready. The test is skipped only when SAPI is unavailable on the machine.
- Narration generation uses only spoken text. Scene headings, labels and technical notes are excluded.
- Shorts are planned from real narration timing and scene/sentence boundaries. The test confirms start/end times align with the real scene timeline, every short has a hook, scenes and standalone metadata.
- A failed render does not clear a successful voice stage; `test_render_failure_preserves_voice_stage_and_never_completes_validation` verifies this.

### 3.5 Rendering and import

- `test_real_ffmpeg_storyboard_render_and_review` creates a real MP4 with the FFmpeg storyboard engine and validates it with FFprobe.
- The E2E suite writes a real file into `Outputs/<channel>/<style>/READY`, scans, and confirms it appears in the library with the style and `READY` state.
- New imports start as `pending` approval.
- Duplicate paths are refused; originals are never deleted.

### 3.6 Review and approval

- Approval requires a verified destination belonging to the same channel.
- Approval writes a `ReviewDecision` with reviewer and timestamp and creates the publication job.
- Rejection records the decision without creating publications.
- The legacy upload endpoint refuses an unapproved video.
- Validation checks the real file with FFprobe, metadata, destination mapping and the proposed time.

### 3.7 Scheduling and restart

- The next-slot engine honours channel timezone, preferred days, time windows and minimum interval.
- Explicit reviewer times override preferred windows but still reject past times, duplicates and too-tight spacing.
- Interrupted queued/running jobs are marked failed at the next startup. They are not automatically re-run, so an interrupted upload cannot be duplicated. Verified by the restart test.
- YouTube confirmation is only recorded after the real API response; this remote step needs your account.

### 3.8 Music discovery, rights and mixing

- **Openverse** is a real, credential-free source with open licences. **Jamendo** uses its official API and a client ID stored in Windows Credential Manager. Neither is scraped.
- Instagram, YouTube Audio Library, YouTube Shorts music and Meta Sound Collection are exposed as **native/manual** integrations. Katha stores a reminder and handoff; it never downloads or invents those catalogue tracks.
- Only providers that explicitly allow download are materialised into the local library, with licence and attribution metadata. A provider that does not allow download remains a preview or native handoff.
- Music selections are keyed by destination (`local`, `youtube`, `instagram`). Creating a second selection for the same video requires an explicit replacement confirmation, and no destination inherits another destination's track.
- Original audio resolves real narration (`line:<id>`) and the audio already inside a rendered video (`video:<id>`). The latter is probed with FFprobe and mixed with real FFmpeg, including segment, volume, fades and voiceover ducking.
- Review validation shows destination music state. A `needs_review` licence blocks approval until the reviewer explicitly confirms music rights; a native handoff is recorded as `native_selection_required`.
- E2E verifies the Instagram handoff and the original-audio mix controls. Live provider searches and real platform attachment remain account/network dependent.

### 3.9 Channel onboarding and playbook

- The seven-step wizard is: identity, formats, references, playbook, templates, optional connections and preview/create. Natural language is extracted into editable settings; local extraction is used when no AI provider is configured.
- Nine real files are written to the channel workspace: `CHANNEL_PROFILE.json`, `CONTENT_STYLE_GUIDE.md`, `VISUAL_STYLE_GUIDE.md`, `AUDIO_STYLE_GUIDE.md`, `CONTENT_FORMATS.json`, `REFERENCE_ANALYSIS.md`, `BRAND_GUIDELINES.md`, `PROMPT_TEMPLATES.md` and `PUBLISHING_DEFAULTS.json`.
- Each selected format receives a meaningful editable template with its pipeline, duration, scene count, beats, voice/music defaults and checklist. Regeneration creates a new active version and supersedes the old one without deleting it.
- Playbook edits require an explicit scope (`new_only`, `selected` or `all_future`) and confirmation. Existing scripts, assets and renders are never silently rewritten; selected projects only record the playbook link and override metadata.
- Production defaults load the channel profile, formats, style, references, voice, music, image and publishing settings. Per-production overrides are stored on the project and do not mutate the channel playbook.
- E2E completes the full wizard, checks the nine files, templates and preview, then opens the Playbook drawer with Edit identity available.

### 3.10 Schema 4 migration

- The pre-feature database was copied and verified at schema 3 with `integrity_check=ok`, one channel and seven videos before structural work.
- Migration 4 is additive: playbooks, templates, channel references, music provider settings, cached provider tracks, destination-scoped selections, favourites, and channel/project/video/publication music fields.
- Fresh databases and a copy of the real backup both reached version 4 with existing rows intact. The real database is upgraded only when the updated app next runs `init_db()`.
- See [MIGRATION_V4.md](MIGRATION_V4.md) for the table and rollback notes.

---

## 4. Awaiting user authentication

These tests cannot be completed without your own accounts. The app reports the state honestly and never fakes a pass.

### 4.1 YouTube OAuth upload and schedule

Status: **awaiting user authentication**

1. Create a Google Cloud project and enable **YouTube Data API v3**.
2. Configure an OAuth consent screen and create an OAuth client of type **Desktop app**.
3. In Katha Studio open **Settings > Social Accounts**, paste the client ID and secret, and choose **Connect YouTube**.
4. Sign in and approve the scopes in the browser.
5. Open **My Channels > Connections**, add a YouTube destination, verify the identity, set default/visibility/category and schedule preferences, then **Test** it.
6. Import a real film, open **Publishing > Review queue**, edit the metadata, choose the destination and a future time, and approve.
7. Verify that Katha records the real YouTube video ID/URL and only marks the schedule confirmed after YouTube accepts it.
8. Negative test: use a file or account that YouTube rejects and verify the real error is preserved.

Pass criteria: the upload happens on YouTube, the returned URL resolves, and no success is shown before YouTube confirms.

### 4.2 Two channels, two YouTube accounts

Status: **awaiting user authentication**

1. Connect two Google accounts through **Settings > Social Accounts**.
2. Create or open two Katha channels.
3. Map one YouTube destination to each channel in **My Channels > Connections**.
4. Approve one film per channel and confirm each uploads to the intended account.
5. Try mapping the same social account to a second Katha channel; confirm the explicit confirmation step and that nothing is cross-posted silently.

Pass criteria: each channel publishes only to its own verified destination, and the same account is never reused without confirmation.

### 4.3 Instagram guided publishing

Status: **awaiting user authentication**

1. Open **Settings > Browser Profiles** and choose an Instagram profile.
2. Choose **Open** and sign in manually on the official Instagram website. Complete 2FA yourself.
3. Choose **Test** and verify the signed-in identity.
4. Start a guided Instagram publish for a real vertical video.
5. Review the caption and file on the real Instagram page.
6. Wait for **awaiting confirmation**, then choose **Confirm publish**.
7. Verify that Katha records the real post URL only after Instagram confirms it.
8. Negative test: trigger a security check or use a non-vertical video and verify the real failure/manual-required state.

Pass criteria: no password or cookie is stored by Katha, the final publish is explicitly confirmed, and the real website result is recorded. A `manual_ready` item is not a confirmed post.

### 4.4 Claude API generation

Status: **awaiting user authentication**

1. Create an Anthropic API key in the Claude Console.
2. Open **Settings > AI Providers > Anthropic (Claude API)**, save the key and choose **Test**.
3. Select a vision-capable model for reference analysis and a text model for planning.
4. Run reference analysis, planning and script generation with demo mode off.
5. Verify real usage and errors are shown and no Claude web session is read.

The Messages API request conversion, headers and JSON handling are unit-tested without a live call.

### 4.5 Claude Code production run

Status: **awaiting user authentication**

1. Install the official Claude Code CLI and run `claude` once to sign in.
2. In Katha open **Settings > Automation** and confirm the Claude Code path, or set it manually.
3. Create a channel and a project with an approved script and a generated production package.
4. Prepare a Claude Code handoff from **Animation Agents** or the production workspace.
5. Choose **Open Claude Code terminal**. Confirm the terminal opens in the selected style workspace and the task refers to the real `PRODUCTION_TASK.md`.
6. Alternatively, use the captured mode and verify stdout, stderr and exit code are recorded.
7. Let Claude produce a real render, then place it in `Outputs/<channel>/<style>/READY/`.
8. Verify that the watcher imports the film and the handoff can be completed, releasing the lock.

Pass criteria: the official CLI is used, no credential is read by Katha, the real style and package paths are used, and only a real validated render is imported.

### 4.6 Google Antigravity production run

Status: **awaiting user authentication**

1. Install Google Antigravity and sign in.
2. Confirm the Antigravity path in **Settings > Automation**.
3. Prepare an Antigravity handoff for a project with a production package.
4. Choose **Open Antigravity**. Confirm the app opens with the style workspace.
5. In Antigravity, read `AGENTS.md`, `.agent/rules/katha-animation.md` and the episode `PRODUCTION_TASK.md`.
6. Produce a render and place it in `Outputs/<channel>/<style>/READY/`.
7. Verify the watcher imports it and the lock can be released.

Pass criteria: Katha opens the real app and folder, does not automate an unsupported UI, and only imports a real validated file. If your Antigravity version uses a different rules/skills format, the shared `AGENTS.md` and prepared prompt remain the fallback.

### 4.7 ElevenLabs synthesis and transcription

Status: **awaiting user authentication**

1. Add an ElevenLabs API key in **Settings > Voice Providers**.
2. Test the connection and choose a voice and model.
3. Generate one dialogue line in **Production > Voice & Music**.
4. Verify the audio is real, stored locally and playable.
5. Upload a reference video/audio and confirm Scribe transcription when configured; confirm the transcript is stored on the analysis.

### 4.8 OpenCode Zen / OpenRouter generation

Status: **awaiting user authentication**

1. Add a Zen or OpenRouter API key in **Settings > AI Providers**.
2. Load the live model catalogue and choose a default model.
3. Generate ideas and a script with demo mode off.
4. Verify the real provider response is stored and errors are shown without being hidden.

### 4.9 Live music provider search

Status: **awaiting network and a Jamendo client ID**

1. Open **Voice & Music > Discover Music**.
2. With no credentials, search **For You** or **My Library** and confirm Openverse results or an honest empty/error state. No key is required for Openverse.
3. Create a Jamendo developer application, copy its client ID, and save it in the picker's **Music sources** panel.
4. Search Jamendo and **Trending**. Confirm only real API results appear and popularity is shown only when Jamendo supplies it.
5. Preview a track that allows download, save it with its licence/attribution, and confirm it appears in **My Library**.
6. Negative test: use an invalid client ID and confirm the real error is shown without fake results.

Pass criteria: no catalogue scraping, no invented trending data, and downloads only where the provider licence permits them.

### 4.10 Instagram, YouTube Shorts and Meta Sound Collection music

Status: **awaiting the official platform apps/accounts**

1. Render a video for an Instagram destination and open the music picker.
2. Choose **Instagram** and confirm Katha shows **Finish music selection inside Instagram**, not a fake track list.
3. Save the handoff, publish or prepare the post, then choose the exact track in the Instagram composer.
4. For YouTube, choose **YouTube** and confirm the guidance explains that the Data API upload cannot attach Audio Library or Shorts music.
5. Finish the music choice in YouTube Studio, then record the native audio ID/result in Katha if the platform exposes one.
6. For Meta Sound Collection, download an eligible track from Meta's official collection, import it into **My Library**, and add the licence note. Katha does not claim it is Instagram's full catalogue.

Pass criteria: Katha never substitutes another track, never downloads platform catalogue audio, and never reports a native selection as confirmed before the platform provides a real result.

---

## 5. Regression checks

| Check | Expected | Result |
| --- | --- | --- |
| Existing database | Channels, projects, videos, settings and credentials remain intact after migration 4 | Passed on the copy |
| Existing screens | Previous routes and contextual agent/browser pages still work | Passed |
| Existing visual identity | Pastel palette, rounded cards, typography and restrained motion preserved | Passed |
| Primary navigation | Exactly Overview, My Channels, Create, Production, Video Library, Publishing, Calendar, Settings | Passed in E2E |
| No duplicate settings | Agent, skill, MCP and browser controls live under Settings or contextual pages | Passed |
| No destructive overwrite | Workspace refresh, handoffs, imports and playbook edits never overwrite edited user files, existing scripts or renders | Passed |
| Music library preserved | Existing MP3/WAV imports, favourites, categories, rights notes, waveform, BPM and project assignments remain available | Passed |
| No secret leakage | API keys, OAuth tokens, social passwords, cookies, Jamendo client IDs and MCP secret values are absent from SQLite and logs | Passed by design and tests |

---

## 6. Known limits

- The installer is unsigned. Windows SmartScreen may warn.
- Vision reference analysis requires a configured vision-capable model. Without one, local statistics and your notes are used and labelled accordingly.
- Guided browser publishing depends on the current YouTube Studio and Instagram page layouts. If a page changes, the job stops with a real error instead of guessing.
- Guided publishing needs Google Chrome; without it, manual publishing remains.
- Instagram is `manual_ready` unless an eligible official API is configured. It is never presented as a confirmed automatic post.
- Instagram does not expose its music catalogue through an official Audio API. YouTube Data API uploads cannot attach Audio Library or Shorts catalogue music. Meta Sound Collection has no public search API. Katha shows the real native handoff instead of a substitute track.
- Jamendo requires a legitimate client ID. Live Openverse/Jamendo results depend on network access; offline searches show an honest empty/error state.
- Original-audio mixing requires FFmpeg/FFprobe and a readable source. A missing narration line or video audio is reported, not silently replaced.
- Antigravity's documented rules/skills format may vary by version. The shared `AGENTS.md`, `.agent/rules` and prepared task are the stable fallback.
- A real agent production run, a real social publish, live provider calls and ElevenLabs synthesis require your accounts and are listed above as awaiting authentication.
- The FFmpeg storyboard is a real, validated renderer, not a claim of finished character animation.
