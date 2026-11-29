# Troubleshooting

Katha Studio is designed to fail visibly. When something goes wrong, the real error is usually in one of three places:

1. the message in the interface or on the affected record,
2. **Settings > Backups & Diagnostics**,
3. the log files.

Start there before changing anything.

---

## First checks

### Run Diagnostics

Open **Settings > Backups & Diagnostics**. It checks:

- FFmpeg and FFprobe availability and paths,
- Windows Credential Manager availability,
- SQLite connectivity and database path,
- free disk space,
- timezone data availability,
- Claude Desktop and Claude Code detection,
- OpenCode Zen, OpenRouter, Anthropic and ElevenLabs configuration.

The same panel shows the app version, Windows version, Python version, database path, workspace path and log path. Use **Open logs** to open the log folder.

### Find the logs

| File | What it contains |
| --- | --- |
| `%LOCALAPPDATA%\Katha Studio\logs\backend.log` | API requests, job progress, provider errors, watcher activity |
| `%LOCALAPPDATA%\Katha Studio\logs\backend-process.log` | Raw stdout/stderr of the Python process |
| `%LOCALAPPDATA%\Katha Studio\logs\desktop.log` | Electron startup, backend spawn, window and IPC events |

If you changed the data directory, the logs are under the new data directory.

Secrets are redacted by the logging filter. Still, review logs before sharing them.

### Check jobs

The top bar shows active jobs. **Settings > Backups & Diagnostics > Jobs** shows recent jobs with status, progress and error text. A failed job keeps its error; retrying creates a new attempt. If a job was interrupted by a crash, it is marked failed at the next startup. It is not re-run automatically, so an interrupted upload cannot be sent twice without your action.

---

## The app does not start

### The splash stays on screen

Electron is waiting for the backend health check. Look at `desktop.log` and `backend-process.log`.

Common causes:

- **Python environment missing (source install).** Run `scripts\setup.ps1`.
- **Backend crashed on import.** Run it manually to see the traceback:

  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8765
  ```

- **Port conflict.** Electron chooses a free port, so a fixed conflict is unlikely. A firewall or security product blocking loopback is possible; allow the app on private networks.
- **Database locked by another copy.** Close other Katha Studio windows. A single-instance lock prevents most cases, but a crashed process can linger. End stray `Katha Studio.exe` or `katha-backend.exe` processes and relaunch.
- **Antivirus quarantine.** Unsigned executables are sometimes quarantined. Check the antivirus log and restore the file only if you trust the build.

### The window opens but every request fails

The renderer does not have the backend token or the backend restarted.

1. Close the app completely.
2. Check for stray `katha-backend.exe` processes.
3. Relaunch.

In development, if you start the backend yourself, set `KATHA_API_TOKEN` to an empty string or to the same value Electron uses. Mismatched tokens produce `401` responses and "Katha Studio backend authorization failed."

### The installer warns about an unknown publisher

The build is not code-signed. Windows SmartScreen shows this for unsigned installers. Use **More info > Run anyway** only when you built the installer yourself or trust its source. For distribution, add a code-signing certificate.

---

## FFmpeg and FFprobe

### Diagnostics says "Not found"

Source install:

```powershell
npm install
Test-Path node_modules\ffmpeg-static\ffmpeg.exe
Test-Path node_modules\ffprobe-static\bin\win32\x64\ffprobe.exe
```

If either is missing, reinstall dependencies:

```powershell
Remove-Item -Recurse -Force node_modules
npm install
```

Packaged install: the tools should be at:

```text
resources\tools\ffmpeg.exe
resources\tools\ffprobe.exe
```

If they are missing, rebuild with `npm run dist`. Do not copy random binaries into the install directory.

You can point the backend at explicit binaries:

```powershell
$env:KATHA_FFMPEG_PATH = "C:\tools\ffmpeg.exe"
$env:KATHA_FFPROBE_PATH = "C:\tools\ffprobe.exe"
```

### Import fails with an FFprobe error

The file is not a readable video, is truncated, uses an unsupported codec, or is still being written. The message includes FFprobe's own text. Try playing the file in a normal player. If it plays, remux it:

```powershell
ffmpeg -i input.mkv -c copy output.mp4
```

### Thumbnail generation fails

The video may have an unusual pixel format or a corrupt frame at time zero. The import can still succeed without a thumbnail; the card shows a placeholder. Re-import after remuxing if you need a thumbnail.

---

## Credentials and keys

### "Windows Credential Manager unavailable"

Katha Studio uses Python `keyring` with the Windows backend. If the credential store cannot be reached, keys cannot be saved and the app says so; it does not fall back to plaintext.

Try:

1. Confirm you are running as the same Windows user who installed the app.
2. Check that the **Credential Manager** service is running (`services.msc`).
3. In a source install, verify `keyring` is installed in the venv:

   ```powershell
   backend\.venv\Scripts\python.exe -c "import keyring; print(keyring.get_keyring())"
   ```

4. Some locked-down enterprise machines disable the Credential Manager. In that case, use the Windows local voice and demo mode, or ask your administrator.

### A key was saved but the provider says "not connected"

- Re-open **Settings**. The status comes from the credential store, not from a cached value.
- Confirm the key was saved under the correct provider. Zen, OpenRouter, Anthropic and ElevenLabs use separate entries.
- If you changed Windows users, credentials from the other user are not visible.

### Replacing or removing a key

Use **Replace key** or **Remove** in **Settings > AI Providers** or **Settings > Voice Providers**. Removing a key also clears the provider's tested status. It does not delete projects or generated audio.

---

## OpenCode Zen, OpenRouter and Anthropic

### "Choose a model ... before generating content"

No model is selected. Open **Settings > AI Providers**, connect the provider, wait for the live catalogue, and select a model. The app does not guess a model ID.

### The model list does not load

- The key must be present and valid.
- Check the network and any proxy. The backend calls the provider directly over HTTPS.
- A 401 means the key is wrong. A 403 means the account lacks access. A 429 means rate limiting.
- If the catalogue endpoint is temporarily unavailable, the saved default model is used for generation. If no default is saved, choose one when the catalogue returns.
- Anthropic's catalogue requires the `anthropic-version` header. Katha sends it; an outdated backend build may not. Rebuild if the Anthropic test fails with a version error.

### "The saved model is not in the catalogue"

Providers retire models. Select a current model. A stale model produces the provider's own error, usually a 400 or 404, which is shown in the job.

### Anthropic rejects the request

- Confirm the key is an Anthropic API key, not a Claude web session token.
- Confirm the selected model supports the request. Vision analysis needs a vision-capable Claude model.
- The official Messages API is called at `https://api.anthropic.com/v1/messages`. Katha never reads a Claude website session.
- If the key is missing, generation stops with a clear message instead of silently using another provider.

### Generation times out

The backend allows 300 seconds per chat completion. Long multi-part scripts can exceed provider limits or your connection speed. Reduce the episode count or length, or retry. A timeout is reported on the job; it is not silently retried forever.

### Output is malformed or incomplete

AI output can be wrong or truncated. The script generator validates structure and reports partial failures. If one episode fails, the others are kept. Open the project and edit or regenerate the missing part. Do not publish unverified research summaries as fact.

---

## ElevenLabs

### "ElevenLabs is not connected"

Add the API key in **Settings > Voice Providers**. The voice lab does not fall back to a fake voice.

### 401 rejected API key

Regenerate the key in ElevenLabs and replace it in Katha Studio.

### 402 plan or character limit

The account's plan or character quota does not allow the request. Options:

- use **Windows local voice** for drafts,
- shorten the lines,
- upgrade the ElevenLabs plan,
- wait for the quota to reset.

### 429 rate limit

Wait and retry. Large batches are sent line by line; the app keeps going after a failed line, so retry only the failed lines.

### No voices or models appear

The key is valid but the account has no voices, or the catalogue call failed. Create a voice in ElevenLabs or check the network. The app loads both lists live and does not ship a hard-coded voice ID.

### Audio is silent or truncated

Check the generated file in the project's `AUDIO\PART_XX` folder and play it in the app. If the provider returned an empty response, the line is marked failed with that message. Regenerate the line. Verify the spoken text is not empty and does not contain only stage directions.

### Windows voice says nothing

1. Confirm voices exist in **Windows Settings > Time & language > Speech**.
2. Test the Windows voice in **Settings > Voice Providers**.
3. Run the SAPI script manually:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File backend\app\resources\sapi_tts.ps1 -ListVoices
   ```

4. If the list is empty, install a language voice pack.
5. Some Windows Server or stripped Windows installs have no SAPI voices. Use ElevenLabs in that case.

PowerShell execution policy is bypassed for this single script invocation; no system policy is changed.

---

## Music discovery and mixing

### Openverse returns no results

Openverse is an online public API. Check the network and try a broader query. An error message is shown as returned; Katha does not fall back to invented results. Openverse works without a key.

### Jamendo says it is not configured

1. Create a developer application at [developer.jamendo.com](https://developer.jamendo.com/v3.0).
2. Copy the **Client ID**.
3. Open **Music sources** in the picker, paste it under Jamendo and save.
4. The value is stored in Windows Credential Manager as `jamendo_client_id`, not in SQLite.
5. If saving fails, check **Credentials and keys** above.

### Jamendo rejects the search

An invalid, revoked or rate-limited client ID returns Jamendo's real error. Confirm the ID in the Jamendo dashboard and try again. Trending also needs a working client ID.

### A track is preview-only

Katha downloads a track only when the provider explicitly permits it (`download_allowed`). Otherwise the track stays a preview or native handoff. This is a licence decision, not a bug.

### "Finish music selection inside Instagram"

Instagram has no official Audio API. Katha prepares the handoff and does not substitute another track. Choose the track in the Instagram composer, then record the result. The same applies to YouTube Audio Library/Shorts music and Meta Sound Collection.

### "Licence needs verification" blocks approval

The track's licence is non-commercial, no-derivatives or otherwise unclear for this use. Review the licence, then confirm the rights checkbox in the review queue. If the use is not permitted, choose another track.

### A music preview or mix fails

- Confirm FFmpeg/FFprobe are available in **Settings > Diagnostics**.
- Confirm the source still exists. Original audio from a deleted video or regenerated narration line cannot be mixed.
- A selection belongs to one destination. If you changed the destination, create a new selection.
- The real FFmpeg error is shown in the selection/mix state; it is not replaced with a generic success.

### The wrong track plays after changing destination

Music is destination-specific. A local render selection is not reused for YouTube or Instagram. Open the picker for that destination and choose again. Replacing an existing destination selection requires confirmation.

---

## Video import

### A file in the output folder is not imported

The watcher requires:

- a supported extension (`.mp4`, `.mov`, `.m4v`, `.webm`, `.mkv`),
- more than 1 KB,
- an mtime at least 5 seconds old,
- the file seen in two scans at least 8 seconds apart.

It scans the style output folders first, then legacy channel folders, to a depth of two. It looks in `Outputs/<channel-slug>/<style-slug>/Shorts` and `Long_Form` masters plus the `READY`, `REVIEWED`, `SCHEDULED`, `PUBLISHED` and `FAILED` state folders. Wait at least 15 seconds after the file stops changing, or use **Video Library > Scan folders**. If it still does not import, read the import history and the backend log for the FFprobe error.

### The output state is blank

A blank state means the file was found directly in the output root or outside a recognised state folder. Move it into `READY`, `REVIEWED`, `SCHEDULED`, `PUBLISHED` or `FAILED`, then scan again, or select the video in the library and set the output state in bulk.

### A state folder does not exist

Open **My Channels**, choose the channel, open **Styles** and refresh the style workspace. The refresh creates the master and state folders without deleting anything. A new style creates its output tree automatically.

### "This video is already in the library"

The path is already recorded, case-insensitively. This is intentional duplicate prevention. If you replaced the file at the same path and want new metadata, open the existing video and use **Refresh metadata**. If you want a separate record, move or rename the file.

### "The video is still being written"

The file's mtime is too recent. Wait for the render or copy to finish, then scan again.

### The wrong title, channel or style is linked

Katha Studio links by path and filename. Files under `Outputs/<channel>/<style>/...` are linked to that channel and style. Rename the file to match the project or episode, or edit the video's channel/style in the detail drawer. Linking is best-effort; it never invents a match. Files that cannot be assigned confidently go to **Unassigned Outputs**.

### A placeholder video says "File not on disk"

A placeholder is created when a script completes. It represents the expected film. Import the real file or scan the output folder. The placeholder becomes a real video when a matching file is found.

### A video imports but cannot be approved

New imports start with `approval_status = pending` even when they came from `READY`. Open **Publishing > Review queue** and approve the film. An unapproved video is refused by the upload endpoint.

---

## Content styles and workspaces

### An existing channel has no style

On startup the app maps every existing channel to a default style automatically. If the style is still missing, open **My Channels**, select the channel and open **Styles**. Refresh the channel; the default style is created from the channel's `ANIMATION_PROJECT` without moving files.

### Where is the style workspace?

The default style uses the channel's original `ANIMATION_PROJECT`. Later styles use `Channels/<channel-slug>/styles/<style-slug>` under the workspace. Each style has its own guides, character bible, assets and output folder.

### Files look duplicated after adding a style

They should not be. A new style gets a new workspace and `Outputs/<channel>/<style-slug>`. If files were copied manually, keep the originals. Deleting a style is refused while projects or videos reference it, and the default style cannot be removed until another style becomes default.

### A render uses the wrong characters or backgrounds

Production reads the style profile, character bible and asset manifest for the selected style. Confirm the project's style in **Production > Overview**, then refresh the style workspace. Do not point two unrelated worlds at the same style folder.

---

## Channel onboarding and playbook

### The wizard closed before I finished

The draft channel is saved after the identity step. Reopen **My Channels**, select the channel and use **Playbook > Edit identity** to continue. Nothing from an earlier step is discarded.

### Identity extraction produced the wrong fields

Natural language extraction is a first draft. Every field is editable before you continue. With no AI provider configured, local extraction is used and labelled as local. Correct the fields directly; the playbook is generated from what you confirm.

### A reference was not analysed

Private, blocked or unsupported URLs cannot be read. Katha records the failure and continues. Upload the file instead, or use a public link. Onboarding does not require every reference to succeed.

### Where are the nine playbook files?

In the channel workspace under `PLAYBOOK`: `CHANNEL_PROFILE.json`, `CONTENT_STYLE_GUIDE.md`, `VISUAL_STYLE_GUIDE.md`, `AUDIO_STYLE_GUIDE.md`, `CONTENT_FORMATS.json`, `REFERENCE_ANALYSIS.md`, `BRAND_GUIDELINES.md`, `PROMPT_TEMPLATES.md` and `PUBLISHING_DEFAULTS.json`. The Playbook drawer tab shows and edits them.

### A playbook edit did not change an existing production

That is intentional. Every edit asks for a scope. **New productions only** and **All future productions** do not rewrite existing scripts, assets or renders. To link selected existing projects, choose **Selected existing productions** and tick them.

### A template is empty or missing

Templates are generated per selected format. If a format was added after onboarding, open **Playbook > Edit identity**, select the format and regenerate templates. Regeneration creates a new active version; the previous version is kept.

### Production defaults do not match the channel

Open **My Channels > Playbook** and check the profile, formats, voice, music and publishing defaults. A project can have per-production overrides; those intentionally win over the channel default and do not change the playbook.

---

## Reference analysis

### "Creative text analysis unavailable"

No text or vision provider is configured. Katha still extracts real frames and audio and produces a local brief from your notes and media metadata, but it labels the missing AI analysis. Connect a provider in **Settings > AI Providers** and retry the analysis if you want creative interpretation.

### A URL was not analysed

Private, login-protected, blocked, region-locked or unsupported URLs cannot be read. Katha records the failure instead of pretending it succeeded. Download the file and upload it, or paste a public link that works without signing in.

### Some frames or audio failed

The completeness panel lists each failed item. A damaged frame, an unsupported audio codec or a timeout does not invalidate the rest of the analysis. Retry the analysis, or upload a cleaner copy. Real FFprobe/FFmpeg errors are preserved.

### Vision analysis did not run

Frames need a configured vision-capable model. A text-only model can analyse notes and transcripts but not images. Select a vision model in **Settings > AI Providers**, or accept the local analysis and edit the brief manually.

### Transcription failed

ElevenLabs Scribe requires a configured ElevenLabs key and a supported audio track. The analysis continues without a transcript and records the error. You can add a transcript or notes manually before planning.

---

## Production stages and rendering

### A stage is failed or stuck

Open **Production > Overview**. The stage shows its real error and the last successful stage. Fix the cause, then retry that stage. Downstream stages do not complete after an upstream failure. A failed render does not delete successful voice files; retry the render without regenerating audio.

### A job was interrupted by a crash

At the next startup, queued and running jobs are marked failed with "Katha Studio closed before this job finished." Nothing is re-uploaded or re-rendered automatically. Open the project or **Settings > Backups & Diagnostics > Jobs**, review the error and retry. This prevents duplicate uploads and renders after a restart.

### FFmpeg storyboard render is slow

The guaranteed renderer draws frames in Python and encodes with FFmpeg. High resolution and long films take time. Use a smaller preview resolution or a shorter section to test, then render the final at full size. Progress is reported on the stage and job.

### Remotion is not detected

Remotion is used only when a valid Remotion project exists in the selected style workspace. Otherwise the engine reports unavailable and FFmpeg storyboard remains the honest fallback. Katha does not invent a Remotion project or claim a render it did not perform.

### A render finished but the video is not in the library

Only an FFprobe-validated output counts. Check the stage error and the output path. Put the file in `Outputs/<channel>/<style>/READY` and scan, or import it manually. The original file is never deleted.

### A short cuts mid-sentence

Shorts are planned from narration timing, scene and sentence boundaries and natural pauses. If a boundary is wrong, edit the short's start/end or narration in **Production**, or regenerate the short plan after fixing the script/audio. The local planner is the fallback when no AI planner is configured.

---

## Review, approval and scheduling

### "Approval requires at least one verified destination"

Open **My Channels > Connections** and map a YouTube or Instagram destination to this channel. Verify the identity and test it. A destination from another channel cannot be used silently.

### Approval is blocked by validation

The review queue lists each issue: missing file, FFprobe failure, short or missing metadata, unverified account, past or duplicate time, or too little spacing. Fix the issue and refresh. Approval will not create publication jobs while validation fails.

### "This time is already used"

The scheduling engine refuses duplicate slots and times closer than the channel's minimum interval. Choose the suggested next slot or a different time. Reviewer-chosen times override preferred days/windows but still pass future, duplicate and interval checks.

### "Unknown timezone"

Windows Python needs the `tzdata` package. Reinstall backend requirements:

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Then restart the app. The packaged build collects `tzdata`; if the error appears only in a packaged build, rebuild with `npm run dist`.

### A video was approved but not uploaded

Approval creates the publication job; the upload still needs a working connection and quota. Check **Publishing > Activity** for the real YouTube error. A local `scheduled` record with no `confirmed_at` is not a confirmed YouTube schedule.

---

## YouTube

### "Add your Google OAuth client first"

You need a Google Cloud project with the YouTube Data API v3 enabled and an OAuth client of type **Desktop app**. Follow [INTEGRATIONS.md](INTEGRATIONS.md#google-cloud-setup) exactly. Katha Studio does not ship a client ID or secret.

### "Access blocked" or `access_denied`

While the OAuth consent screen is in **Testing**, only listed **Test users** can authorize. Add the Google account that owns the channel. Alternatively publish the consent screen (Google may require verification for sensitive scopes).

### `redirect_uri_mismatch`

The OAuth client is not a **Desktop app** client, or it was created as a Web application. Create a new Desktop app client and use its ID and secret. The app uses a loopback redirect on a random port; Desktop clients allow this.

### The callback page says the connection failed

Read the message on the page. Common causes:

- the authorization code expired (the flow must finish within about 15 minutes),
- the state value did not match because the app restarted,
- the client secret was replaced between starting and finishing the flow.

Start the connection again from **Settings > Social Accounts** or **My Channels > Connections**.

### A channel does not appear after consent

Choose **Refresh** in **Settings > Social Accounts**. The account is created only after the token exchange and the channel lookup succeed. If the channel has no upload permission, Google may return an empty channel list.

### The account is connected but the channel cannot use it

A YouTube account is not automatically assigned to a Katha channel. Open **My Channels > Connections**, add a destination, choose the account, verify the identity and set it as default if needed. A connection from another Katha channel is refused without an explicit confirmation.

### Upload fails immediately

Check, in order:

1. the video is approved in **Publishing > Review queue**,
2. the video file still exists and is readable,
3. FFprobe validated it,
4. the selected destination belongs to this channel, is enabled and has a verified identity,
5. the title/description/tags are within YouTube's limits,
6. the daily quota is not exhausted.

The job stores Google's error text. Do not retry blindly; fix the cause.

### `quotaExceeded`

The YouTube Data API daily quota is shared by uploads, thumbnails and captions. Wait for Google's reset. A default project quota is small; request an increase in Google Cloud if you upload regularly.

### The schedule is not confirmed

A local plan is not a YouTube schedule. The app only marks a schedule confirmed after YouTube accepts the `publishAt` time. Scheduled uploads are sent as private, as YouTube requires. Check the publication detail for the remote state and any error.

### "Manage this schedule in YouTube Studio"

Katha Studio refuses to cancel a YouTube-scheduled publication locally because that would not cancel the remote schedule. Open YouTube Studio and change or delete the scheduled video there. Then update or cancel the local record.

### Thumbnail or captions failed

The video may have uploaded while the thumbnail or captions failed. The error is recorded separately. Thumbnail requirements depend on the channel (size, verification, format). Captions must be a supported subtitle format. Fix the file and retry the auxiliary upload where available.

---

## Animation agents

### An agent is "not detected"

Detection checks standard install locations and `PATH`. If an agent is installed elsewhere:

- set the Claude Code CLI path or Antigravity path in **Settings > Automation** or **Animation Agents > Agents**,
- for Claude Code, ensure the official `claude` executable is on `PATH` or point Katha at it,
- for Antigravity, point Katha at `Antigravity.exe`.

Detection is a convenience, not a requirement. Manual handoff is always available.

### "Another agent already holds this project"

A project or episode lock is active. Open **Animation Agents > Activity** (or the Agents tab) and finish, cancel or release the existing handoff. Locks also live in `.katha/LOCK.json`; do not delete that file while an agent is working.

### Claude Code opens but the task is missing

Open the style's `episodes/<story-slug>/` folder and read `PRODUCTION_TASK.md`. If the terminal opened without it, prepare a new handoff and choose **Open Claude Code terminal** again. Katha never injects a prompt into a running chat.

### The captured Claude Code run failed

Read the recorded exit code, stdout and stderr in the handoff. Common causes are a missing `claude` sign-in, a bad custom path, or a permission mode that blocks edits. Sign in with the official CLI and retry. Katha does not read or store Claude credentials.

### Antigravity did not open the project

Make sure the app path is correct and Antigravity is installed. If the app opens without a folder, use **Open project folder** and choose the style workspace. Katha does not automate Antigravity's UI.

### The package is missing files

Generate the package again from an approved script. Audio and subtitles are included only if they exist. Partial failures are reported; read the message. The script must be approved before packaging.

### An agent did not produce a video

Katha Studio does not control the agent's work. Check the handoff note, the package path and the agent's output. When a video exists, put it in `Outputs/<channel-slug>/<style-slug>/READY/` or import it manually.

### A render is not imported

See [Video import](#video-import). The watcher only imports stable, valid files.

---

## Skills and MCP

### An imported skill is not approved

This is intentional. Open **Settings > Automation > Advanced** or **Animation Agents > Skills**, choose **Inspect**, read `SKILL.md`, the file list, scripts, dependencies and permission hints, then approve it. Nothing is copied into an agent project before approval.

### A skill is installed but the agent does not see it

Check the skill's installed locations. Katha copies into `.claude/skills/`, `.agent/skills/` and `.katha/skills/` and updates `SKILLS.md`. Some Antigravity versions do not load a skill directory; the shared summary and production prompt still contain the skill.

### An MCP server shows "manual required"

Katha only merges formats it understands. If the agent's config format differs, configure the server in that agent directly, then press **Rescan**. Katha never guesses at a config shape.

### MCP secrets are missing

By design, Katha stores environment variable **names** only. Add the values in the agent's own configuration or environment. Katha does not read or display secret values.

---

## Browser profiles and guided publishing

### "Automation unavailable"

Guided publishing needs Google Chrome and the bundled Playwright runtime. Install Chrome, then press **Refresh** in **Settings > Browser Profiles**. The manual Instagram workflow still works without Chrome.

### A profile will not open

Close any other Katha browser window for that profile, then try again. Check the profile path under `%LOCALAPPDATA%\Katha Studio\browser\profiles`. Do not delete the folder while the profile is open.

### The profile is not signed in

Open the profile and sign in manually on the official website. Katha never asks for the password. After signing in, choose **Test** to verify the identity.

### Identity verification failed

The site may show a different account, a consent screen or a security check. Sign in to the correct account in the profile, complete any 2FA manually, and test again. Katha refuses to publish to an unverified identity.

### The job stops at "awaiting confirmation"

This is the safety gate. Review the real website page, then choose **Confirm publish** in Katha. Nothing has been posted yet.

### CAPTCHA, 2FA or a security check

Complete it manually in the open browser window if the site allows, then retry. If the page cannot continue, the job records `manual_required` and keeps a screenshot. Katha does not bypass these checks.

### The website changed and the upload form was not filled

The guided flow is site-dependent. Use the manual workflow or finish the upload in the open browser, then record the real result. Katha never marks a publish successful without the website's confirmation.

### Removing a profile

Removing a profile deletes its local Chromium user-data directory after confirmation. It does not delete anything from YouTube or Instagram. You will need to sign in again if you recreate it.

---

## Database, backups and recovery

### Where is the database?

`%LOCALAPPDATA%\Katha Studio\katha.db` by default. Diagnostics shows the exact path.

### Create a backup

**Settings > Backups & Diagnostics > Create backup**. Backups are consistent SQLite copies in `%LOCALAPPDATA%\Katha Studio\backups`. The app also writes one on clean shutdown.

### Restore a backup

1. Close Katha Studio completely.
2. Copy the current database somewhere safe.
3. Copy the chosen backup over `katha.db`.
4. Delete `katha.db-wal` and `katha.db-shm` if present.
5. Relaunch. Migrations run automatically.

Files in the workspace (scripts are in the database, but audio, videos and packages are on disk) are not part of the database backup. Back up the workspace separately if you need a full restore.

### "Database is locked"

Close other instances and wait a few seconds. SQLite uses WAL and a 30-second busy timeout. A stuck backend process can hold the lock; end it and relaunch.

### A migration failed

Do not delete the database. Restore the pre-update backup, update the app again, and check `backend.log` for the failing statement. Migrations are versioned and transactional.

---

## Build and packaging

### `npm run build` fails on TypeScript

Read the first error, not the last. Run `npm run typecheck` alone for a clean list. Do not suppress errors with `any`; the project is strict.

### `npm run build:backend` fails

- Confirm `backend\.venv` exists and `scripts\setup.ps1` completed.
- PyInstaller is installed by the script. If installation fails, check the network and pip.
- The script uses absolute paths for `--distpath`, `--workpath` and `--specpath`; do not run it from another directory expecting relative paths to work.
- If the packaged backend starts but exits immediately, run it from a terminal and read stderr. A common cause is a missing hidden import; add it to `scripts/build-backend.ps1` and rebuild.

### The packaged app shows a blank window

- Check `desktop.log` for the backend health check.
- Confirm `resources\app.asar\dist\index.html` exists.
- Rebuild with `npm run dist`. The Electron build must run after Vite; the scripts do this in order.

### `npm run test:e2e` fails to launch

- Run `npm run build` first, or use `npm run test:e2e`, which builds automatically.
- Make sure no previous Electron instance is running.
- Delete `test-results\` and `.testdata\e2e\` for a clean run.
- E2E needs a desktop session; it cannot run in a headless service without a virtual display.

### A video import E2E test times out

The test respects the real watcher rules: a file must be stable and seen in two scans. If the machine is slow, the test waits longer. Do not lower the stability threshold in production code to make a test pass.

---

## Performance

- Large video files are not copied on import; only metadata and a thumbnail are stored. Keep the originals where the app can reach them.
- The library loads metadata, not video data. Playback streams from disk.
- AI generation is the slowest operation. The job queue keeps the interface responsive.
- If the database grows very large, back it up and archive old projects. SQLite handles many thousands of rows comfortably.
- Thumbnails and waveforms live under the data directory. Deleting them is safe; they are regenerated on demand.

---

## Resetting the studio

Only do this when you intend to remove local data.

### Reset settings but keep work

Use the app's settings screens to restore defaults. Removing and re-adding a provider key does not touch projects.

### Start completely fresh

1. Back up anything you need.
2. Close the app.
3. Rename `%LOCALAPPDATA%\Katha Studio` to `Katha Studio.old`.
4. Rename `Documents\Katha Studio` to `Katha Studio.old`.
5. Relaunch. A new database and workspace are created.

To remove credentials, delete the `KathaStudio` entries in Windows Credential Manager.

---

## Reporting a problem

Include:

- what you were doing and what you expected,
- the exact error message from the interface or job,
- the relevant lines from `backend.log` and `desktop.log`,
- Diagnostics output (paths, FFmpeg/FFprobe status, versions),
- whether the build is source or packaged.

Remove API keys, OAuth tokens, personal file paths and private content before sharing logs.
