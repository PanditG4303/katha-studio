# User Guide

Katha Studio is organised around a simple idea: a **channel** is who the work is for, a **content style** is the world it lives in, and a **production** is one story moving from reference to published film.

The primary sidebar has eight destinations:

1. **Overview** - the channel-scoped studio dashboard
2. **My Channels** - channel identity, styles and publishing destinations
3. **Create** - reference-first story creation
4. **Production** - the single workspace for a story
5. **Video Library** - validated finished films
6. **Publishing** - review, approval, YouTube and Instagram
7. **Calendar** - local plans and confirmed schedules
8. **Settings** - providers, engines, accounts, storage, automation and diagnostics

Advanced agent, browser and handoff screens still exist as contextual pages, but they are not part of the primary navigation.

---

## First ten minutes

### 1. Create a channel

Open **My Channels > New channel** and follow the seven-step wizard: identity in your own words, formats, references, playbook, templates, optional connections and preview. Katha creates:

- a permanent `ANIMATION_PROJECT` folder;
- a **Default style** that points at that project;
- an output tree under `Outputs/<channel-slug>/default`;
- style guides, a character bible, an audio guide and an asset manifest;
- a `PLAYBOOK` folder with nine editable channel files and a template per selected format.

Your existing channels are preserved. On first launch after the upgrade, every existing channel is mapped to a default style automatically. Projects, videos and voice profiles keep their IDs and paths.

### 2. Add a second style if you need one

Open the channel drawer and choose **Styles > New style**. Each style is independent: its own visual guide, characters, rigs, backgrounds, props, templates, music guidance, references, render settings and output folder.

Use one style for a painterly folk-tale world and another for a paper-cut comedy, for example. Do not duplicate a channel just to get a different look.

### 3. Connect providers, or use demo mode

Open **Settings > AI Providers** to connect OpenCode Zen, OpenRouter or Anthropic. **Settings > Voice Providers** connects ElevenLabs; Windows SAPI always works offline.

If you want to explore without an account, switch on **Demo mode** in **Create**. Demo material is clearly labelled fictional sample content.

### 4. Create from references

Open **Create**:

1. Choose the channel and content style.
2. Upload video, audio, images, a PDF, several images, or paste public YouTube/Instagram/other URLs.
3. Add an objective and optional notes or a rough script.
4. Choose **Analyse & build brief**.

Katha extracts real frames and audio with FFmpeg/FFprobe, transcribes when ElevenLabs Scribe is configured, and uses a configured vision/text provider for creative analysis. Choose the provider and model in the Create card; a vision-capable model is required for frame analysis. The result shows the provider, what completed, and any failed frames, audio or links.

A private, login-protected, blocked or unsupported URL is not analysed. Katha says so and asks for an upload instead.

### 5. Edit the brief and choose a format

The brief records theme, audience, tone, pacing, visual language, audio direction and originality guardrails. Edit anything that is wrong.

Choose what this becomes:

- **One standalone video**
- **One long video**
- **Long story in parts**
- **Independent shorts**
- **Long video + shorts**

Then choose **Save brief & write script**.

### 6. Work in Production

Open **Production** and select the story. The tabs are:

- **Overview** - stage progress, readiness, next action
- **Script** - parts, scenes, dialogue, narration, visual directions
- **Voice & Music** - voice profile, narration, dialogue, subtitles and timing
- **Animation** - style, engine, readiness, required files and render
- **Videos** - the project's real films and shorts
- **Publishing** - approval state and publication links

Edit a scene or line without regenerating the whole story. Approve the script when it is ready.

### 7. Generate voice, then render

Voice generation uses the saved channel/style voice profile. The narration never speaks scene headings, labels or technical notes. Existing audio is preserved unless you explicitly regenerate it.

Render with **FFmpeg storyboard** (always available) or a detected Remotion project. A render is complete only when FFprobe validates the output.

### 8. Review and publish

Open **Publishing > Review queue**. Select the film to see its preview, metadata, destinations, proposed time and validation result. Choose:

- **Approve & schedule** - validates and creates publication jobs
- **Request changes**
- **Defer**
- **Manual publishing**
- **Reject**

Approval requires at least one verified destination. Unapproved videos are refused by the publishing API.

For YouTube, Katha uploads through official OAuth and only marks a schedule confirmed after YouTube accepts it. For Instagram, Katha prepares a manual post or a guided browser workflow; it never claims an automatic post without a real confirmation.

---

## My Channels

The channel drawer has Overview, Workspace, Styles, Playbook, Connections, Voice and References tabs.

### Create a channel

**New channel** opens the seven-step onboarding wizard:

1. **Identity** - describe the channel in your own words. Katha extracts the name, main topic, audience, region, language, purpose and visual/music direction into editable fields. Nothing is saved from a guess you cannot edit.
2. **Formats** - multi-select the formats this channel makes. Each selection activates the matching pipeline and receives a real template.
3. **References** - add YouTube/Instagram URLs, videos, images, PDFs, audio, scripts or notes. Katha analyses what it can and labels local analysis separately from AI analysis. References inform style; protected material is never copied.
4. **Playbook** - generate the nine editable channel files and review the extracted summary.
5. **Templates** - review and edit the generated template for each selected format.
6. **Connections** - optionally map a YouTube or Instagram destination. You can skip this and connect later.
7. **Preview and create** - check the identity, formats, defaults and limitations, then finish. The channel, default style and workspace are created together.

A channel can be marked **Demo** when it is only for testing. Demo status is visible and does not pretend to be real audience data.

### Channel playbook

The **Playbook** drawer tab holds the channel's working brief:

- `CHANNEL_PROFILE.json` - identity, audience, topic, region and purpose
- `CONTENT_STYLE_GUIDE.md` - tone, structure, pacing and originality rules
- `VISUAL_STYLE_GUIDE.md` - palette, composition, typography and motion
- `AUDIO_STYLE_GUIDE.md` - narration, music, ambience and mixing
- `CONTENT_FORMATS.json` - active formats and their pipelines
- `REFERENCE_ANALYSIS.md` - what was learned from references and what was not
- `BRAND_GUIDELINES.md` - naming, voice, claims and disclosure rules
- `PROMPT_TEMPLATES.md` - reusable prompts for scripts, visuals and audio
- `PUBLISHING_DEFAULTS.json` - destination, visibility, caption and schedule defaults

The nine files live in the channel workspace under `PLAYBOOK` and can be opened or edited directly. The panel also offers structured editing for the common fields.

**Edit identity** reopens identity, formats, references, visual/audio direction and defaults. References can be re-analysed. You can regenerate templates.

Any playbook edit asks for a scope before it is saved:

- **New productions only** - existing projects keep their current brief.
- **Selected existing productions** - only the projects you tick are linked to the new playbook version.
- **All future productions** - the channel default changes; existing scripts, assets and renders are not rewritten.

Existing scripts, voice files and renders are never silently regenerated by a playbook edit.

### Edit a channel

Change the name, description, category, language, visual direction or music direction. Existing files and styles are not moved.

### Archive a channel

Archiving hides the channel from normal work but preserves its projects, videos, styles and history. It does not delete files.

### Styles

Each style card shows its workspace and output paths. Actions:

- **New style** - create an independent style workspace
- **Edit** - change guides, character bible, conventions, audio guide, agent instructions, aspect ratio, resolution and FPS
- **Make default** - use this style for new work
- **Open folder** - open the real workspace
- **Remove** - only when no projects or videos reference it, and never for the current default

The default style is special only because it adopts the channel's original `ANIMATION_PROJECT`. All styles otherwise behave the same.

### Connections

**Connections** maps an explicit YouTube or Instagram destination to this channel:

1. Choose the platform.
2. Choose a connected YouTube account or an isolated Instagram browser profile.
3. Confirm the display identity.
4. Set default, enabled, visibility, category, caption template, hashtags and schedule preferences.
5. Save and **Test** the destination.

Multiple destinations are allowed. The same social account can be mapped to multiple Katha channels only through an explicit confirmation. Nothing is cross-posted silently.

If no account is available, connect YouTube in **Settings > Social Accounts** or create/sign in to a browser profile in **Settings > Browser Profiles** first.

---

## Create

Create is reference-first. It is not a prompt box that pretends to know a link it never opened.

### Reference material

Supported inputs:

- video files
- audio files
- images and multiple images
- PDFs
- public video URLs, including YouTube and Instagram links
- text notes, an objective or an optional rough script

For each item Katha records the real source, metadata, extracted frames/audio, transcript and analysis state. The completeness panel lists what worked and what did not.

### The brief

The editable brief is the source of truth for planning and script generation. It includes:

- working title and logline
- theme and audience
- tone and pacing
- visual language
- audio and music direction
- originality guardrails
- open questions

Local colour and frame statistics are labelled as local analysis, not AI. With no provider configured, the brief is still produced from your notes and the real media metadata, and the limitations are shown.

### Formats

| Format | What it means |
| --- | --- |
| One standalone video | A single complete piece with its own beginning, middle and end |
| One long video | One continuous story and narration for a longer watch |
| Long story in parts | A complete long story across episodes with clean part boundaries |
| Independent shorts | Several standalone short stories, each with a hook and payoff |
| Long video + shorts | One long master plus coherent shorts from real scene and narration boundaries |

Shorts are not blind 30-second cuts. Katha uses narration timing, scene and sentence boundaries, natural pauses and visual continuity. Each short has a title, hook, start/end, narration, subtitles, required scenes, animation directions, thumbnail frame and social metadata.

### Demo mode

Demo mode writes clearly labelled fictional material. It exercises the real project, stage and rendering pipeline without claiming a provider generated it. Turn it off when you connect a real provider.

---

## Production

Production is the single workspace for a story. It replaces page-hopping between script, voice and animation screens.

### Overview

Shows the selected channel/style, stage progress, active job, readiness and the next useful action. A failed stage shows its real error and retry path. Downstream stages do not complete after an upstream failure.

### Script

Shows every part, scene, heading, narration, dialogue and visual instruction. You can:

- edit a scene heading, narration or visual direction;
- edit a dialogue line, speaker, emotion or delivery;
- regenerate a section without regenerating the whole story;
- approve the script when it is ready.

Editing a line marks its audio stale. It does not delete the previous audio file.

### Voice & Music

Voice generation uses the saved channel/style voice profile. Supported providers are ElevenLabs and Windows SAPI, plus any implemented alternative shown in Settings.

Katha generates narration, dialogue and scene audio, subtitles and timing. It never speaks scene headings, labels or technical notes. Successful audio is preserved when a later render fails.

The local music library keeps your MP3/WAV imports, favourites, categories, rights notes, waveform, BPM, duration, preview and project assignments.

### Music discovery

**Discover Music** opens the picker. Tabs appear only when the source is genuinely available:

- **For You** - recent and favourite sources across configured providers
- **Trending** - only when a provider returns real popularity data
- **Instagram** - native handoff; Instagram has no official audio catalogue API
- **YouTube** - Audio Library, Shorts music, original audio and owned music, each with the correct method
- **Sound Collection** - Meta Sound Collection guidance; it is not Instagram's full catalogue
- **Original Audio** - ElevenLabs narration, sound-effect files in your library, local audio, another project's audio, existing video audio and your own music
- **My Library** - imported local tracks
- **Favourites** - tracks you starred

Search and filters use the provider's own search and metadata. Openverse works without a key. Jamendo needs a client ID saved in Windows Credential Manager. A provider that does not allow download stays a preview or native handoff; Katha does not download platform catalogue audio.

Each track shows artwork, title, artist, duration, source, licence and an honest state: **Ready to embed**, **Available in Instagram**, **Available in YouTube Shorts**, **Native app selection required**, **Preview only**, **Licence needs verification**, **Unavailable for this account** or **Original audio**.

Selecting a track opens the mix editor: segment start/end, volume, fade in/out, voiceover ducking and preview against the generated video. A selection belongs to one destination (`local`, `youtube` or `instagram`). Katha never reuses a track across destinations without an explicit new selection.

For Instagram, Katha prepares a handoff and shows **Finish music selection inside Instagram**. For YouTube, it explains that the Data API upload cannot attach Audio Library or Shorts music and prepares the native handoff. The review queue shows the destination music state; a licence that needs verification blocks approval until you confirm the rights.

### Animation

Shows:

- the selected style and engine;
- readiness and required files;
- real render progress;
- errors and output location;
- the FFmpeg storyboard option and, when detected, Remotion.

Technical handoff detail is hidden behind an advanced disclosure. The style workspace is the same for Claude Code, Google Antigravity and manual production. Changing the agent never creates a duplicate project.

### Videos

Lists the project's real films and shorts with duration, resolution, output state and links to the library. A placeholder is clearly marked when the file is not on disk.

### Publishing

Shows approval state and the publications created for this project. Detailed review and destination selection happen in **Publishing > Review queue**.

---

## Video Library

The library lists validated films. Each card shows thumbnail, duration, resolution, channel, style, output state and production status.

### Import a video

Choose **Import video**, select a supported file, and Katha:

1. waits for a stable file;
2. runs FFprobe and rejects unreadable files;
3. generates a thumbnail;
4. reads duration, resolution, codec and audio presence;
5. computes a fingerprint and deduplicates;
6. links the video to a project/style when possible;
7. keeps the original file untouched.

### Scan folders

**Scan folders** runs the same watcher once. It scans style output folders before legacy channel folders, so `Outputs/<channel>/<style>/READY` imports with the correct style and output state.

Files that cannot be assigned confidently go to the Unassigned Outputs queue rather than being guessed into a project.

### Output states

`READY`, `REVIEWED`, `SCHEDULED`, `PUBLISHED` and `FAILED` are real folder states. A new import starts as **pending** approval regardless of its folder.

### Metadata and archive

Edit title, description, tags and other metadata. Archiving hides a video without deleting its file or publication history.

---

## Publishing

Publishing has four tabs: **Review queue**, **YouTube**, **Instagram** and **Activity**.

### Review queue

The queue shows every film awaiting a decision with:

- real thumbnail and preview;
- channel, style, type, duration and resolution;
- title, description, caption and hashtags;
- selected destinations;
- proposed time;
- validation status and issues.

Approval validates the file, metadata, destination mapping and schedule. It writes a `ReviewDecision` with the approver and timestamp, creates the publication job, and marks the video approved.

No approval means no publish. The upload endpoint checks approval server-side as well as in the UI.

### YouTube

Connect a Google account through official OAuth in **Settings > Social Accounts** or **My Channels > Connections**. For each channel destination, save:

- account and verified identity;
- default flag;
- privacy/visibility;
- category and playlist;
- caption template and hashtags;
- preferred days, time windows, timezone and minimum interval.

A YouTube upload:

1. verifies the destination and file;
2. prepares title, description, tags and category;
3. uploads the thumbnail and subtitles where supported;
4. uploads the video;
5. schedules at the next valid slot, or the reviewer's explicit time;
6. verifies YouTube's real response;
7. saves the video ID/URL and updates the calendar;
8. marks the schedule confirmed only after YouTube confirms it.

Scheduled uploads use `privacy=private` with `publishAt`. If YouTube rejects the request, the real error is preserved and the local record is not presented as confirmed.

### Instagram

Katha has no assumed official Instagram publishing API. It offers:

- **Prepare manual post** - creates a `manual_ready` item with the file path and caption to copy;
- **Guided browser** - opens an isolated, signed-in profile, verifies the identity, fills what the real page supports, and stops before the final action for your confirmation.

CAPTCHA, OTP, 2FA and security checks stop the workflow. Katha never bypasses them. A manual item is not a confirmed post; **Mark posted** records your own confirmation and optional URL.

### Activity

Shows upload jobs and all publications with their real status, errors and remote links.

---

## Calendar

The calendar combines:

- local publication plans;
- YouTube-confirmed schedules;
- prepared Instagram items.

Use the month view to see what is coming. A local plan is not a remote schedule. YouTube times are shown in your local timezone; the channel timezone controls slot calculation.

Rescheduling a confirmed YouTube schedule updates YouTube first. If YouTube rejects the change, the local time is not silently changed.

---

## Settings

Settings has eight tabs:

### AI Providers

Connect OpenCode Zen, OpenRouter or Anthropic. Each provider shows status, configure/test actions, live model selection and a default. Disconnecting requires confirmation.

### Voice Providers

Connect ElevenLabs and choose a default model. Windows SAPI is always listed as the local fallback. A saved voice profile belongs to a channel/style.

### Animation Engines

Shows local engine detection: FFmpeg, FFprobe, Remotion and any supported alternative. Detection only; the engine is chosen per style in **My Channels > Styles**.

### Social Accounts

Official YouTube OAuth accounts, token status, identity and disconnect. OAuth tokens live in Windows Credential Manager, never in SQLite or the renderer.

### Browser Profiles

Isolated Chromium profiles for Instagram (and optional YouTube browser workflows). You sign in on the real site; Katha stores metadata and verified identity only. Open, test, close and remove with confirmation.

### Storage

Workspace, channels, outputs, music, packages and backup roots. Changing a root affects new work; existing files are not moved.

### Automation

Per-channel defaults for content, production and publishing, plus links to the advanced agent, skill, MCP and handoff pages. Automation never bypasses approval or identity checks.

### Backups & Diagnostics

Database backups, integrity checks, job history, logs, media-tool detection and health checks. Logs redact secrets. Backups are consistent SQLite copies.

---

## Keyboard and window behaviour

- **Ctrl+N** - new story (ignored while typing in a field)
- External links open in your system browser.
- The app is single-instance; a second launch focuses the existing window.
- Closing the window stops the backend cleanly and writes a shutdown backup.

---

## Honest limits

- The installer is unsigned. Windows SmartScreen may warn.
- Reference analysis of a private, blocked or unsupported URL is not possible; upload the file instead.
- Vision analysis requires a configured vision-capable provider. Without one, local statistics and your notes are used and labelled accordingly.
- A real Claude Code, Antigravity, YouTube, Instagram, ElevenLabs or AI-provider run requires your own account and authentication.
- Claude web accounts have no supported automation API. Katha prepares the task and files; you open the official site and save the returned files yourself.
- Instagram page layouts change. Guided publishing stops with a real error instead of guessing.
- A manual Instagram item is not an API-confirmed post.
- YouTube quota and API errors are shown as returned. Katha does not retry forever or invent a success.
- Rendering quality depends on the selected engine. The FFmpeg storyboard is a real, validated renderer, not a claim of finished character animation.
