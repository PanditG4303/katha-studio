# Katha Studio

Katha Studio is a local-first Windows desktop studio for turning an idea into a finished story film. It keeps each channel's creative world separate, gives every content style a permanent production workspace, builds an editable channel playbook from references, discovers music through official provider APIs, analyses real reference material, writes and voices scripts, renders a real video, and takes approved films through official YouTube publishing or a prepared Instagram workflow.

It is a personal production tool, not a SaaS dashboard. Everything is stored on your computer. External services are only used when you connect them with your own accounts and keys.

![Katha Studio overview](docs/screenshots/overview.png)

> Screenshots in this repository use the built-in demo mode and sample data. Demo ideas, scripts and videos are fictional examples, clearly labelled **Demo** in the app.

---

## What it does

- **Overview** - a channel-scoped studio dashboard: active jobs, films awaiting approval, upcoming publications, failures and recent channel videos. It never mixes in another channel's work.
- **My Channels** - a seven-step onboarding wizard records identity, formats, references, playbook, templates, optional connections and a final preview. Each channel has an identity, audience, brand, timezone, social destinations and one or more independent **content styles**. The existing `ANIMATION_PROJECT` becomes the default style; nothing is moved or rebuilt.
- **Channel playbook** - nine real editable files (`CHANNEL_PROFILE.json`, content/visual/audio style guides, formats, reference analysis, brand guidelines, prompt templates and publishing defaults) plus a meaningful editable template per selected format. Edits ask whether they apply to new productions only, selected existing productions, or all future productions.
- **Create** - choose a channel and style, add reference material (video, audio, images, PDF, public URLs, notes or an objective), and run a real reference analysis. You get an editable creative brief and choose the format: one film, a long story in parts, independent shorts, or a long master plus shorts. New productions load the channel playbook, formats, voice, music and publishing defaults without changing the playbook.
- **Production** - one workspace per story with Overview, Script, Voice & Music, Animation, Videos and Publishing tabs. Edit a scene or line without regenerating the whole story. Voice files survive a failed render.
- **Music discovery** - official Openverse and Jamendo APIs, a local MP3/WAV library, original narration/video audio and honest native handoffs for Instagram, YouTube and Meta Sound Collection. Music is stored per destination with segment, volume, fades, voiceover ducking and licence notes.
- **Video Library** - finished films imported by hand or from the style output tree. Every file is validated with FFprobe, thumbnailed, fingerprinted and deduplicated. Originals are never moved or deleted.
- **Publishing** - a real review queue with preview, metadata, destinations, schedule validation and an explicit decision. Only approved videos can publish. YouTube uses official OAuth; Instagram is prepared manually or through a guided, isolated browser profile.
- **Calendar** - local plans, YouTube-confirmed schedules and prepared Instagram items in one month view.
- **Settings** - AI providers, voice providers, animation engines, social accounts, browser profiles, storage, automation, backups and diagnostics. Keys live in Windows Credential Manager.

Each content style owns a permanent workspace with a visual guide, character bible, rigs, backgrounds, props, expressions, effects, templates, fonts, music guidance, references, render settings, agent instructions and its own `Outputs/<channel-slug>/<style-slug>` tree.

## What it deliberately does not do

- It does not claim a URL was analysed when the page is private, login-protected, blocked or unsupported. It asks for an upload instead.
- It does not copy protected work. Reference analysis records high-level creative characteristics; generated stories, characters and scenes must be original.
- It does not treat LLM text as a finished film. Only a real FFprobe-valid video counts as a render.
- It does not publish an unapproved video, or mark a YouTube schedule confirmed before YouTube accepts it.
- It does not scrape private music catalogues, invent search/trending results or download copyrighted platform audio. Instagram, YouTube Audio Library/Shorts music and Meta Sound Collection are native handoffs; Openverse and Jamendo use their official APIs.
- It does not silently reuse a track across destinations. Music is stored separately for local render, YouTube and Instagram, with the provider, licence, segment and method.
- It does not automate Claude's web UI, inject prompts or read Claude credentials. Claude API calls use the official API when configured; the web handoff prepares files for you to open yourself.
- It does not bypass CAPTCHA, OTP, 2FA or security checks. Instagram stops with a real error or `manual_required`.
- It does not store social passwords, cookies or browser sessions in SQLite. Chromium owns each profile; Katha stores metadata and verified identity only.
- It does not hide failures. Errors are stored on the job or record and shown in the interface.

## Requirements

| Component | Requirement |
| --- | --- |
| Operating system | Windows 10 or 11, x64 |
| Node.js | 20 or newer (source installs and development) |
| Python | 3.11 or newer (source installs; tested with 3.13) |
| Media tools | FFmpeg and FFprobe. Bundled through npm for source installs and in the installer. |
| Google Chrome or Microsoft Edge | Optional. Required only for guided browser publishing. |
| Animation agents | Optional. Claude Code, Google Antigravity, a configured Claude API key, or manual production. |
| Optional accounts | OpenCode Zen, OpenRouter, Anthropic, ElevenLabs, Google/YouTube, Instagram |

## Install

### Option A - Windows installer

Build the installer once with `npm run dist`, then run:

```text
release\Katha Studio Setup 1.0.0.exe
```

The installer is not code-signed. Windows SmartScreen may show an "Unknown publisher" warning. Choose **More info > Run anyway** only if you built the installer yourself or trust the source.

### Option B - run from source

```powershell
git clone <your-repository-url> social-media
cd social-media
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
.\start-katha.bat
```

`setup.ps1` installs npm and Python dependencies, creates `backend\.venv`, writes a local `backend\.env`, verifies the bundled FFmpeg tools and creates the workspace. `start-katha.bat` runs setup automatically if it has not been done.

For development with hot reload:

```powershell
.\scripts\start.ps1
```

See [INSTALLATION.md](INSTALLATION.md) for full details, build instructions and uninstall notes.

## First run

1. Create a channel in **My Channels**. The app maps its existing animation project to a **Default style** and prepares a style-scoped output tree.
2. Add a second style if the channel needs another visual world. Each style has its own workspace, guides, character bible and outputs.
3. Open **Create**, choose the channel and style, and add references. Connect an AI provider in **Settings > AI Providers**, or switch on **Demo mode** for clearly labelled fictional material.
4. Analyse the references, edit the brief, choose a format, and write the script.
5. Open **Production** and work through Script, Voice & Music, Animation and Videos. Voice generation uses the saved voice profile; a failed render does not discard successful audio.
6. Render with the FFmpeg storyboard engine (always available) or a detected Remotion project. Validate the real output with FFprobe.
7. Approve the film in **Publishing > Review queue**. Approval validates the file, metadata, destination mapping and schedule before creating a publication job.
8. Connect YouTube in **My Channels > Connections** or **Settings > Social Accounts** for official uploads. Prepare Instagram manually or through a verified browser profile.
9. Use **Calendar** to see what is planned, scheduled and confirmed.

A complete walkthrough is in [USER_GUIDE.md](USER_GUIDE.md).

## Where your work lives

| Data | Default location |
| --- | --- |
| Database, backups, logs, thumbnails | `%LOCALAPPDATA%\Katha Studio` |
| Channels, style workspaces, packages, music, outputs | `Documents\Katha Studio` |
| API keys and OAuth tokens | Windows Credential Manager, service `KathaStudio` |

Style output folders follow:

```text
Documents\Katha Studio\Outputs\<channel-slug>\<style-slug>\
  Shorts\
  Long_Form\
  READY\
  REVIEWED\
  SCHEDULED\
  PUBLISHED\
  FAILED\
```

The database is SQLite with versioned migrations. Schema version 4 adds channel playbooks, content templates, onboarding references, music provider settings, cached provider metadata, destination-scoped music selections and favourites, plus channel/project/video/publication music fields. All migrations are additive; no earlier data is deleted or rewritten.

## Accounts and keys

| Integration | What you need | Where it is used |
| --- | --- | --- |
| OpenCode Zen | Zen API key | Planning, scripts, metadata, reference text analysis |
| OpenRouter | OpenRouter API key | Planning, scripts, metadata, vision/text reference analysis |
| Anthropic | Anthropic API key (optional) | Claude API planning, scripts and reference analysis |
| ElevenLabs | API key and a voice | Narration and transcription (Scribe) |
| Openverse | Nothing | Open-licence music search and preview |
| Jamendo | Jamendo client ID | Licensed independent music search, preview and permitted download |
| YouTube | Google Cloud OAuth client (Desktop app) and a YouTube channel | Official uploads, schedules, thumbnails, captions |
| Windows SAPI | Nothing | Offline narration fallback |
| Claude Code / Claude web | Your own Claude installation and account | Local handoff or manual web handoff, outside automatic extraction |
| Google Antigravity | Your own Antigravity installation and account | Opens the permanent style project |
| Instagram | Nothing stored in Katha Studio | Prepared manual post, or guided publishing through a verified browser profile |
| Browser profiles | Google Chrome or Microsoft Edge and a manual sign-in on each site | Guided Instagram publishing; Chromium owns the session |

Model IDs are not hard-coded as the only choice. Katha Studio loads the live catalogue from the provider after a key is connected and lets you pick a model. A saved default is used when the catalogue cannot be loaded.

## Build and test

```powershell
npm run typecheck        # TypeScript renderer check
npx tsc -p electron/tsconfig.json --noEmit
npm run build            # typecheck + renderer + Electron production build
npm run build:backend    # PyInstaller backend executable
npm run dist             # build everything and create the NSIS installer
npm test                 # pytest, typecheck and production renderer build
npm run test:e2e         # Playwright Electron tests (builds first)
```

The suite covers the real local flows: seven-step channel onboarding with playbook and templates, multi-style creation, honest music sources and Instagram handoff, original-audio mixing, reference-first Create with demo mode, production tabs, style-scoped `READY` import, review queue, Instagram manual preparation, calendar, settings diagnostics and a clean renderer console. Backend guard tests cover scheduling, requested-slot validation, approval gating, destination music rights, render failure preserving voice, and shorts planning from real narration timing.

What cannot be tested here without your accounts: live Zen/OpenRouter/Anthropic generation, live ElevenLabs synthesis and transcription, live Openverse/Jamendo searches, real YouTube OAuth/upload/schedule confirmation, real Instagram posting, native Instagram/YouTube/Meta music attachment, and a real Claude/Antigravity production run. The app reports those states honestly instead of pretending they succeeded. The credential-dependent acceptance tests and exact manual steps are listed in [docs/ACCEPTANCE_TESTS.md](docs/ACCEPTANCE_TESTS.md).

## Documentation

- [INSTALLATION.md](INSTALLATION.md) - setup, build, installer, first run, uninstall
- [USER_GUIDE.md](USER_GUIDE.md) - every screen and workflow
- [ARCHITECTURE.md](ARCHITECTURE.md) - processes, data model, jobs, staging, security, packaging
- [INTEGRATIONS.md](INTEGRATIONS.md) - AI providers, ElevenLabs, music sources, YouTube, Claude/Antigravity, Instagram
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - logs, diagnostics, common failures and fixes
- [docs/MIGRATION_V3.md](docs/MIGRATION_V3.md) - schema 2 to 3 migration report and rollback
- [docs/MIGRATION_V4.md](docs/MIGRATION_V4.md) - schema 3 to 4 migration report and rollback
- [docs/ACCEPTANCE_TESTS.md](docs/ACCEPTANCE_TESTS.md) - what is verified automatically and what awaits authentication

## Project structure

```text
backend/
  app/                 FastAPI app, routers, services, models, migrations
  tests/               pytest suite
  run_backend.py       packaged backend entrypoint
electron/              Electron main process and preload bridge
src/                   React renderer (pages, components, store, lib)
e2e/                   Playwright Electron tests
scripts/               setup, start, test and packaging scripts
build/                 app icon and PyInstaller work files
docs/                  screenshots, acceptance tests, migration report
```

## License

MIT. See the project metadata. Third-party services and assets keep their own terms.
