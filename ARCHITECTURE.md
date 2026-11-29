# Architecture

Katha Studio is a local Windows desktop application made of three cooperating processes:

1. **Electron main process** (`electron/main.ts`) - owns the window, security policy, file dialogs, agent detection/launch, and the lifecycle of the Python backend.
2. **React renderer** (`src/`) - the interface. It talks to the backend over HTTP on loopback and never touches SQLite or credentials directly.
3. **Python backend** (`backend/app/`) - FastAPI + SQLAlchemy + SQLite. It owns data, files, provider calls, media processing, the job queue and the folder watcher.

There is no cloud service and no hosted database. Nothing is exposed beyond `127.0.0.1`.

---

## Process and startup flow

```text
Katha Studio.exe
  └─ Electron main
       ├─ finds a free loopback port
       ├─ generates a random 32-byte hex API token
       ├─ spawns the backend (packaged exe or python -m uvicorn)
       ├─ waits for GET /api/health
       ├─ shows the main window
       └─ loads dist/index.html (or the Vite dev server)
            └─ React renderer ──HTTP──> 127.0.0.1:<port> ──> FastAPI
                                                              ├─ SQLite
                                                              ├─ workspace files
                                                              └─ external APIs
```

Key details:

- The backend binds `127.0.0.1` only. The port is chosen at launch and is never fixed in production.
- `KATHA_API_TOKEN` is generated per launch. The renderer sends it as `X-Katha-Token`.
- Media elements (`<video>`, `<audio>`, thumbnails) cannot set headers, so media GETs accept `?token=` as well. Token comparison uses `hmac.compare_digest`.
- The OAuth callback path is public because Google redirects the browser without the app header. It is restricted to the callback handler.
- The Electron window uses a preload bridge (`electron/preload.ts`) with a narrow `contextBridge` surface. `nodeIntegration` is off and `contextIsolation` is on.
- Navigation is locked down: external `http(s)` links open in the system browser, and in-app navigation is limited to the dev server or `file://`.
- A Content Security Policy is applied to responses. The renderer loads no remote scripts. Google Fonts styles are allowed; local fallbacks are Georgia and Segoe UI.
- A single-instance lock prevents two copies of the studio from competing for the same database.
- On shutdown, Electron terminates the backend, and the backend's lifespan hook stops the watcher and writes a backup.

### Renderer routing

The renderer uses `HashRouter` because production loads `file://.../dist/index.html`. Routes look like `#/scripts?project=12`. This keeps deep links working without a web server rewrite rule.

Primary navigation is limited to **Overview, My Channels, Create, Production, Video Library, Publishing, Calendar and Settings**. Agent, browser and technical handoff routes remain available as contextual pages and deep links, but they are not primary destinations. The Story & Script, Voice & Music and Animation editors stay reachable from the Production workspace.

### Backend development vs packaged mode

| Mode | Backend command |
| --- | --- |
| Development | `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port <free>` |
| Packaged | `resources\backend\katha-backend\katha-backend.exe` |

In both cases Electron sets `KATHA_DATA_DIR`, `KATHA_WORKSPACE_DIR`, `KATHA_API_TOKEN`, `KATHA_PORT` and the FFmpeg/FFprobe paths. The packaged backend is a PyInstaller **onedir** build, not onefile, so startup stays fast and resources resolve predictably.

---

## Backend layout

```text
backend/app/
  main.py            FastAPI app, lifespan, middleware, error handlers
  config.py          paths, env vars, media tool discovery, defaults
  database.py        engine, sessions, init, migrations, backups
  models.py          SQLAlchemy models
  migrations.py      PRAGMA user_version migration ladder
  schemas.py         Pydantic request models
  serializers.py     consistent JSON shapes for the renderer
  security.py        token dependency and public paths
  logging_config.py  rotating file logs and secret redaction
  routers/           channels, content, projects, voice, videos,
                     publishing, media, system, agents, skills, mcp, browser,
                     production, references, music, onboarding
  services/          AI, ideation, scripts, TTS, music, music providers,
                     channel playbook, packages, video import, YouTube,
                     Claude/agents, skills, MCP, browser manager,
                     browser publishing, jobs, demo, credentials, ffmpeg,
                     references, workspace, styles, connections, reference
                     analysis, production, review, scheduling
  resources/         sapi_tts.ps1
```

### Routers and responsibilities

| Router | Prefix | Responsibility |
| --- | --- | --- |
| `channels` | `/api/channels` | CRUD, archive, workspace refresh, channel assets and logo upload, content styles, publishing destinations |
| `content` | `/api` | Ideation sessions, ideas, references, asset uploads |
| `projects` | `/api/projects` | Projects, episodes, scenes, dialogue, characters, approval, packages, handoff |
| `production` | `/api/production` | Channel overview, stage state, project workspace, planning, script generation, engines, render, shorts, schedule preview, review queue and approval |
| `references` | `/api/references` | Real reference analysis, source inspection, brief editing, retry and save |
| `voice` | `/api` | Voice providers, profiles, ElevenLabs catalogues, generation, music |
| `music` | `/api/music` | Provider catalogue and tabs, discover, favourites, recents, destination selections, native handoffs, local/original audio, FFmpeg preview and mix |
| `onboarding` | `/api/channels` | Identity extraction, onboarding state, references, playbook files, templates, production defaults, preview and finalize |
| `videos` | `/api` | Video list/detail, import, rescan, metadata, archive, dashboard, imports history |
| `publishing` | `/api` | YouTube status/client/OAuth/accounts/uploads, publications, Instagram, calendar |
| `media` | `/api/media` | Video, thumbnail, voice, music, logo, subtitle and reference streaming |
| `agents` | `/api/agents` | Agent detection, settings, handoffs, locks, launch and completion |
| `skills` | `/api/skills` | Shared skill library, inspection, approval, install/uninstall |
| `mcp` | `/api/mcp` | MCP discovery, safe add/remove, environment-name-only storage |
| `browser` | `/api/browser` | Browser profiles, runtime, identity tests, guided publish jobs and confirmation |
| `system` | `/api` | Info, providers, credentials, models, settings, jobs, backups, logs, Claude, diagnostics |

### Data model

| Model | Purpose |
| --- | --- |
| `Channel` | Channel identity, accent, language, workspace paths, style direction, niche, audience, timezone, archive state, main topic, region, purpose, formats, image preferences, publishing defaults and onboarding state |
| `ChannelStyle` | Permanent content style: guides, character bible, conventions, audio guide, references, render settings, workspace/output/watch paths, default flag |
| `ChannelPlaybook` | Versioned playbook data, nine-file workspace path, source, limitations and applied scope |
| `ContentTemplate` | Per-format editable template, version, active flag and structured data |
| `ChannelReference` | Onboarding URL/file/text/note with analysis status and error |
| `MusicProviderSetting` | Music provider availability and non-secret configuration state |
| `MusicTrack` | Cached provider metadata and licence flags only; catalogue audio is never stored unless the provider permits download |
| `MusicSelection` | Destination-scoped track, segment, volume, fades, ducking, rights, method and native handoff |
| `MusicFavorite` | Local favourite marker across providers |
| `ChannelConnection` | Explicit YouTube or Instagram destination assigned to one Katha channel, verified identity, default, visibility, category, caption template, schedule preferences |
| `ReferenceAnalysis` | Real source inspection, FFprobe metadata, extracted frames/audio, transcript, vision/text analysis, completeness, failed items, editable brief, project link |
| `ProductionStage` | One persistent stage for a project/episode/video: status, progress, message, error, attempts, result, start/finish timestamps |
| `ShortClip` | Planned or rendered short: title, hook, real start/end time, narration, subtitles, scene ids, animation directions, thumbnail, social metadata, file and continuity |
| `ReviewDecision` | Approver, decision, notes, selected destinations, requested time and timestamp; the approval gate for publishing |
| `VoiceProfile` | Provider, provider voice ID, model, language, stability/similarity/style/speed/rate, channel and style ownership |
| `Project` | One story, linked to a channel, with story fields, status, package state, episode count |
| `Episode` | Ordered part of a project |
| `Scene` | Ordered scene within an episode, with visual direction, location, time of day |
| `DialogueLine` | Speaker, spoken text, emotion, delivery, audio status/path/error, voice profile |
| `Character` | Character bible entry and default voice profile |
| `IdeationSession` | Prompt, references, provider/model, status, demo flag, error |
| `ContentIdea` | Idea belonging to a session, with title, hook, angle, selected flag |
| `ReferenceStyle` | Analysed link/file/note used for ideation |
| `Asset` | Uploaded channel or reference asset |
| `AudioAsset` | Music library item with waveform, BPM, duration, rights note |
| `Video` | Film metadata, path, fingerprint, thumbnail, selected agent, browser account, output state, approval status, style ownership, production and publication status |
| `SocialAccount` | Connected YouTube channel (tokens live in Credential Manager) |
| `UploadJob` | Upload attempt state, progress, YouTube response, error |
| `Publication` | Local plan, YouTube schedule, Instagram manual item, connection and remote confirmation |
| `AgentHandoff` | Agent, mode, working folder, prompt, command, status, captured output, timestamps |
| `ProjectLock` | Project or episode lock, owner token, handoff, status and timestamps |
| `Skill` | Shared skill metadata, source, approval, inspection notes and installed agents |
| `McpServer` | MCP definition, command, arguments, environment variable names, status and target agent |
| `BrowserAccount` | Isolated Chromium profile metadata, platform, path, status and verified identity |
| `BrowserPublish` | Guided publish job, account, video, confirmation state, result URL, error and screenshots |
| `ImportHistory` | Every import attempt, including duplicates and failures |
| `JobRecord` | Background job state, progress, message, result, error, cancellation |
| `Provider` | Provider configuration, status, default model, credential reference |
| `AppSetting` | Studio name, week start, storage roots, watcher flag |

SQLite uses WAL mode, foreign keys, a 30-second busy timeout and `synchronous=NORMAL`. Sessions are short-lived. The schema is created by SQLAlchemy metadata and upgraded through `MIGRATIONS` keyed by `PRAGMA user_version`. Migration 1 is the baseline; migration 2 adds the animation-agent, skill, MCP, browser and output-state tables/columns; migration 3 adds styles, connections, reference analyses, production stages, shorts and review decisions plus additive ownership/approval columns; migration 4 adds channel playbooks, content templates, channel references, music provider settings, cached provider tracks, destination-scoped music selections and favourites, plus channel/project/video/publication music fields. Future changes append entries rather than editing old ones.

On startup `init_db()` calls `ensure_all_styles()`. Every existing channel is mapped to a default `ChannelStyle` before any page requests it. The default style points at the channel's existing `ANIMATION_PROJECT`; historical projects, videos and voice profiles are assigned to it by update, never recreated. New styles get their own workspace under `Channels/<channel-slug>/styles/<style-slug>` and output under `Outputs/<channel-slug>/<style-slug>`.

Backups are consistent SQLite copies written to `BACKUP_DIR` on shutdown and on demand. The backup endpoint and diagnostics read the same database path the app uses.

---

## Job queue

Long operations never block an HTTP request. They are recorded as `JobRecord` rows and executed on a small thread pool (`ThreadPoolExecutor`, 3 workers).

Current job types include:

- `ideation`
- `script_generation`
- `reference_analysis`
- `production_plan`
- `script_from_brief`
- `tts`
- `music_import`
- `package_generation`
- `youtube_upload`
- `metadata_prepare`
- `video_import`
- `production_render`
- `shorts_plan`
- `short_render`

Each job receives a progress callback and a cancellation check. The UI polls recent jobs and shows progress in the top bar, Overview and Settings. Cancellation is cooperative: the worker checks between lines, scenes or upload chunks. A cancelled job keeps its cancelled state. A failed job keeps the real error string.

`mark_interrupted_jobs()` runs at startup: any job left `queued` or `running` from a previous crash is marked failed with a clear message instead of hanging forever.

Tests set `KATHA_SYNC_JOBS=1` to run jobs inline and make assertions deterministic. Production never sets this.

---

## File and folder model

```text
%LOCALAPPDATA%\Katha Studio\
  katha.db
  backups\
  logs\
    backend.log
    desktop.log
    backend-process.log
  thumbnails\
  uploads\
  packages\
  browser\
    profiles\<profile-id>\
    screenshots\
  skills\
    <skill-slug>\
      SKILL.md

Documents\Katha Studio\
  Channels\<channel-slug>\
    ANIMATION_PROJECT\
      AGENTS.md
      CLAUDE.md
      VISUAL_STYLE_GUIDE.md
      CHARACTER_BIBLE.md
      ANIMATION_CONVENTIONS.md
      AUDIO_GUIDE.md
      STYLE_PROFILE.json
      ASSET_MANIFEST.json
      .agent\
      .claude\skills\
      .katha\LOCK.json
      characters\
      character_rigs\
      backgrounds\
      props\
      expressions\
      effects\
      animation_templates\
      visual_assets\
      music\
      fonts\
      storyboards\
      manifests\
      episodes\<story-slug>\
      renders\
      references\
    styles\<style-slug>\
      (the same permanent style workspace)
    AUDIO\PART_01\...
  Production Packages\<project-slug>\
  Outputs\<channel-slug>\<style-slug>\
    Shorts\
    Long_Form\
    READY\
    REVIEWED\
    SCHEDULED\
    PUBLISHED\
    FAILED\
  Assets\
  Music Library\
  Incoming Videos\
```

- A channel's `ANIMATION_PROJECT` remains permanent and becomes the default style workspace. New styles get an independent `styles/<style-slug>` workspace.
- Generated files are written with `_write_if_missing` semantics. Refreshing a workspace recreates missing scaffolding but does not overwrite edited guides.
- Package generation writes to `Production Packages` and links the episode folder into the style workspace. Partial failures are reported rather than hidden.
- Agent handoffs write `PRODUCTION_TASK.md`, `HANDOFF.md` and `AGENT_HANDOFF.json` inside the episode folder. Existing files are not replaced.
- The output watcher scans style folders before channel folders, so `Outputs/<channel>/<style>/READY` imports with the correct `style_id` and `output_state`. It also scans `Shorts`, `Long_Form` and the state folders.
- Legacy channel output folders remain recorded as `ChannelStyle.legacy_output_path`; existing files are not moved.
- Storage roots are configurable in Settings. Changing a root does not move existing files; the app uses the new root for new work.
- Browser profiles live outside the database. Katha stores only metadata; Chromium owns passwords, cookies and sessions.

---

## Video import and watching

The watcher is a daemon thread started in the FastAPI lifespan unless `KATHA_DISABLE_WATCHER=1`.

A watched file is imported only when:

1. it has a supported extension (`.mp4`, `.mov`, `.m4v`, `.webm`, `.mkv`),
2. it is larger than 1 KB,
3. its mtime is at least 5 seconds old,
4. it has been seen in two scans at least 8 seconds apart.

The scanner walks each style output folder (`Shorts`, `Long_Form`, `READY`, `REVIEWED`, `SCHEDULED`, `PUBLISHED`, `FAILED`) before the legacy channel output root, to a depth of two. The first scan registers the file; the second imports it. This avoids importing a file that is still being written by an agent, FFmpeg or another editor.

Import then:

1. normalises the path and checks for an existing `Video.final_video_path` case-insensitively,
2. runs FFprobe and rejects unreadable or non-video files,
3. reads duration, width, height, codec, frame rate and audio presence,
4. generates a thumbnail with FFmpeg,
5. computes a fingerprint and stores an `ImportHistory` row,
6. creates or updates the `Video` row and links it to a project/episode when the path or filename matches,
7. records the style and output state from the containing folders, maps it to a production status, and marks new films `approval_status="pending"`.

Duplicates do not create a second video; they add a `duplicate` history entry. The manual **Scan folders** action runs the same scanner once and is safe to repeat. Original files are never deleted or moved.

Placeholder videos are created when a script is completed. They represent the expected film, show **File not on disk**, and become real when a matching file is imported.

---

## Content styles and workspaces

A channel is the identity and audience. A **content style** is a permanent visual and production world inside that channel. One channel can have several styles, and every style owns:

- `VISUAL_STYLE_GUIDE.md`, `CHARACTER_BIBLE.md`, `ANIMATION_CONVENTIONS.md`, `AUDIO_GUIDE.md`, `STYLE_PROFILE.json` and `ASSET_MANIFEST.json`;
- character, rig, background, prop, expression, effect, template, visual-asset, music, font, storyboard, manifest, episode, render and reference folders;
- an output tree with `Shorts` and `Long_Form` masters plus review state folders.

`services/styles.py` creates and refreshes this scaffolding. The first style is created from the existing channel `ANIMATION_PROJECT`; it keeps the old folder and records the old output path as legacy. Later styles are independent. Deleting a style is refused while projects or videos still reference it, and the default style cannot be removed until another default is chosen.

Production prompts read the style profile, character bible and asset manifest. The agent is told to reuse shared assets, version anything new, keep narration audio intact and analyse references only for abstract qualities.

---

## Reference analysis

`services/reference_analysis.py` is provider-independent and runs as a background job. It:

1. inspects uploaded files or a public URL and records real metadata;
2. extracts frames with FFmpeg and audio with FFprobe/FFmpeg where the file supports it;
3. transcribes audio with ElevenLabs Scribe when configured;
4. sends frames to a vision-capable provider, or the notes/transcript to a text provider, when one is configured;
5. records completeness and every failed frame, audio track or provider call;
6. produces a brief with theme, audience, tone, pacing, visual language, audio direction, originality guardrails and open questions.

Local colour and frame statistics are labelled **local analysis**, not AI. A private, login-protected, blocked or unsupported URL is never treated as analysed; the API records the failure and the UI asks for an upload. The brief is editable and saved to the project before planning or script generation.

---

## Production stages and rendering

`services/production.py` keeps one persistent `ProductionStage` row per stage:

```text
REFERENCE_ANALYSIS -> CONTENT_PLANNING -> SCRIPT_GENERATION -> SCRIPT_REVIEW
-> VOICE_GENERATION -> AUDIO_ASSEMBLY -> SUBTITLE_GENERATION
-> ANIMATION_PLANNING -> ANIMATION_EXECUTION -> VIDEO_RENDERING
-> VIDEO_VALIDATION -> VIDEO_IMPORT -> METADATA_GENERATION
-> AWAITING_APPROVAL -> PUBLISHING -> SCHEDULED -> PUBLISHED
```

Stages have status, measurable progress, message, error, attempts, result and timestamps. A failed upstream stage blocks downstream completion, but successful work is preserved. In particular, a failed render does not invalidate generated voice files.

Rendering supports:

- **FFmpeg storyboard** - the guaranteed engine. It builds scene cards from the style palette and optional style images, assembles real narration audio and writes a validated MP4.
- **Remotion** - used only when a valid Remotion project is detected in the style workspace. Otherwise the engine reports unavailable and falls back honestly.

A render is complete only after FFprobe validates the output. The file is then imported into the Video Library with its real duration, resolution, codec and thumbnail.

Shorts are planned from real narration timing and scene boundaries, not blind 30-second cuts. Each `ShortClip` records title, hook, start/end, narration, subtitles, scene ids, animation directions, thumbnail and social metadata. Local scene-boundary planning is the fallback when no AI planner is configured.

---

## Review, approval and scheduling

`services/review.py` builds the review queue and validates each film:

- the file exists and passes FFprobe;
- title, description, caption and tags meet the channel's rules;
- the selected destination belongs to this channel and has a verified identity;
- the proposed time is in the future, does not duplicate a slot and respects the minimum interval;
- the video is not already uploaded or in an active upload.

A decision writes a `ReviewDecision` with reviewer, notes, destinations and requested time. Approval creates the publication job and marks the video approved. Rejection, changes requested, defer and manual decisions never create a publishable state. The legacy upload endpoint also refuses unapproved videos.

`services/scheduling.py` resolves the channel timezone with `zoneinfo`, preferred days and time windows, minimum interval between uploads, duplicate slots and shorts-vs-long-form spacing. Reviewer-chosen times override preferred windows but still pass future, duplicate and interval checks. All datetimes are stored in UTC; the calendar renders them in local time.

---

## Channel connections

`services/connections.py` maps an explicit destination to a Katha channel. A connection stores:

- platform (`youtube` or `instagram`);
- the social account or isolated browser profile;
- verified display identity and verification time;
- default flag, enabled flag, visibility, category, playlist, caption template and hashtags;
- schedule preferences: timezone, preferred days/windows, minimum interval and shorts spacing.

The same social account can map to more than one Katha channel only through an explicit confirmation. The API refuses a silent cross-post. A channel may have multiple destinations. Publishing always names the destination; nothing is sent to every connected account by default.

---

## Animation agents

`services/agents.py` owns detection, settings, locks and handoffs.

- Detection is read-only and checks standard install locations plus PATH. Custom paths can be saved in settings.
- A handoff requires a production package. It writes `PRODUCTION_TASK.md`, `HANDOFF.md` and `AGENT_HANDOFF.json` into the episode folder, then acquires a project or episode lock in SQLite and `.katha/LOCK.json`.
- A conflicting lock returns HTTP 409 with the owner and handoff. It never overwrites active files.
- Claude Code uses the official CLI only. The visible mode opens a terminal; the captured mode runs headless with the prompt on stdin and records stdout/stderr and the exit code.
- Antigravity is opened with the project folder. Manual mode opens the folder. There is no unsupported UI automation or fake chat.
- Skills are copied into the directories each agent reads. MCP configuration is merged safely with backups; only environment variable names are stored.

---

## Browser profiles and guided publishing

`services/browser_manager.py` runs one worker thread per open profile. Each profile is a Playwright persistent Chromium context using the installed Chrome channel and its own user-data directory.

- The runtime is optional. If Playwright or Chrome is unavailable, the API reports `automation_available: false` and the UI falls back to manual publishing.
- Profile CRUD stores metadata only. Sign-in happens in the real browser. Passwords, cookies and tokens never enter SQLite.
- A profile test verifies the context opens and reads the signed-in identity where the site exposes it.
- `services/browser_publish.py` opens the official upload page, checks the identity, fills supported fields, and stops at `awaiting_confirmation`.
- The confirm endpoint is the only path to the final action. Success requires a real website confirmation; CAPTCHA, 2FA and unsupported pages become `manual_required` or `failed` with screenshots and the real error.

---

## External integrations

All provider calls happen in the backend, never in the renderer, so API keys never enter the browser context.

- **OpenCode Zen / OpenRouter** - OpenAI-compatible chat completions plus a live model catalogue. Base URLs and headers live in `services/ai.py`. Model IDs are never assumed: the catalogue is fetched after a key is connected, and the saved default is used only as a fallback.
- **Anthropic** - official Messages API when an Anthropic key is configured. Used for planning, scripts and reference analysis. No Claude web account is read or automated.
- **ElevenLabs** - voices, models and per-line text-to-speech over HTTPS, plus Scribe transcription when configured. The exact spoken line is the only text sent for narration.
- **Windows SAPI** - `resources/sapi_tts.ps1` is invoked through PowerShell with a text file, avoiding command-line quoting issues. This is a real local synthesis path.
- **YouTube** - Google OAuth 2.0 loopback flow, token refresh, resumable upload, thumbnail and caption upload. Local and remote states are stored separately. A channel connection names the exact account and visibility; a schedule is confirmed only after YouTube accepts it.
- **Claude Code / Antigravity** - detection and local launch only. The backend checks standard install locations and PATH; Claude Code runs through its official CLI and Antigravity opens the style project. No credentials are requested, read or stored. The Claude web handoff opens the official site with the user's own session and prepares prompts/files; it does not inject prompts or extract responses.
- **Browser publishing** - Playwright drives an isolated installed-Chrome profile. Katha never sees the site password. The website's own confirmation is the source of truth; Instagram remains guided/manual unless an official eligible API is configured.

See [INTEGRATIONS.md](INTEGRATIONS.md) for endpoints, scopes and setup steps.

---

## Security model

| Concern | Control |
| --- | --- |
| Network exposure | Bind `127.0.0.1`; no LAN access |
| API access | Random per-launch token, constant-time comparison |
| Renderer isolation | `contextIsolation`, no Node integration, narrow preload API |
| Navigation | External links via system browser only; file/dev navigation restricted |
| CSP | Applied by Electron; no remote scripts |
| Credentials | Windows Credential Manager via `keyring`; no plaintext fallback |
| Logs | Secret patterns redacted by the logging filter |
| OAuth | Official Google flow; tokens in Credential Manager; state checked |
| Destructive actions | Explicit confirmation for disconnect, archive and deletion of local records |
| Review gate | Every publish path checks `approval_status` and a `ReviewDecision`; unapproved videos are refused server-side |
| Reference analysis | Only real, readable sources are analysed; private or blocked URLs fail honestly and never claim success |
| Agent handoffs | No credential access, no UI automation; official CLI or folder open only; project/episode locks |
| Browser profiles | Isolated Chromium user-data dirs; no passwords, cookies or tokens in SQLite; profile directory ACL hardening |
| Browser publishing | Identity verification before upload; explicit confirmation gate; real website confirmation required |
| Skills / MCP | Review before install; environment variable names only; no secret values stored |

`KATHA_API_TOKEN=""` disables token checks for local development and tests only. Electron always sets a token.

---

## Packaging

```text
npm run build         typecheck + Vite renderer + Electron tsc
npm run build:backend PyInstaller onedir backend
npm run dist          both, then electron-builder NSIS installer
```

`electron-builder` copies:

- `dist/` into `app.asar`,
- `backend-dist/katha-backend/` into `resources/backend/`,
- `ffmpeg-static` and `ffprobe-static` binaries into `resources/tools/`,
- `build/icon.ico` as the application icon.

The PyInstaller build collects the `playwright` package (Python client and driver) and `tzdata` so guided browser publishing and channel timezones work in the packaged app. It does **not** bundle a Chromium download; the Playwright runtime uses the installed Google Chrome channel. If Chrome is missing, the app reports automation unavailable and manual publishing remains.

The packaged app was launched and verified: the window loads, the bundled backend becomes healthy, and diagnostics report the bundled FFmpeg/FFprobe paths. Browser automation requires Chrome on the machine.

Unsigned builds trigger Windows SmartScreen. No certificate is configured in this repository.

---

## Testing strategy

| Layer | Command | What it proves |
| --- | --- | --- |
| Backend integration | `backend\.venv\Scripts\python.exe -m pytest backend\tests -q` | Real SQLite, files, FFprobe, SAPI, API contracts, scheduling, approval gating, stage preservation and shorts planning |
| Type safety | `npx tsc --noEmit` and `npx tsc -p electron/tsconfig.json --noEmit` | Renderer and Electron compile under strict TypeScript |
| Production renderer | `npm run build` | Vite build succeeds and assets resolve |
| End-to-end | `npm run test:e2e` | Electron launch, seven-step channel onboarding with nine playbook files and templates, second style, honest music sources and Instagram handoff, original-audio mix controls, reference-first Create with demo mode, Production tabs, Settings tabs, style-scoped `READY` import, review queue, Instagram manual preparation, calendar and clean console |
| Packaged launch | manual/Playwright against `release\win-unpacked` | Bundled backend, media tools, `tzdata` and asar paths work |

The E2E suite uses `.testdata\e2e` and never touches the real library. It builds the renderer first because Electron loads `dist/index.html`. The last run passed 8/8 tests; the backend suite passed 39 tests.

---

## Deliberate architectural limits

- **No fake reference analysis.** A URL that cannot be read is not analysed. Local statistics are labelled as local. Vision analysis requires a configured vision provider.
- **No fake agent automation.** Claude Code uses the official CLI; Antigravity opens the real style project; the Claude web handoff is manual. There is no UI clicking, prompt injection or invented API.
- **No silent browser success.** Instagram and YouTube browser publishing stop at an explicit confirmation gate and require the website's own confirmation. CAPTCHA, 2FA and unsupported pages fail visibly.
- **No automatic Instagram API.** Instagram is prepared as `manual_ready` unless an eligible official API is configured; the UI never claims a manual item is a confirmed post.
- **No social secrets in the database.** Browser profiles are owned by Chromium; Katha stores metadata and verified identity only.
- **No hidden remote state.** A YouTube schedule is only marked confirmed after YouTube accepts it. Local plans are labelled as local.
- **No blind shorts cutting.** Shorts use real narration timing and scene boundaries; the local planner is the honest fallback when no AI model is configured.
- **No silent repair of media.** Corrupt or unreadable files are rejected with the real FFprobe error.
- **No multi-user mode.** One Windows user, one database, one workspace.
- **No cloud sync.** Backups are local SQLite copies.
