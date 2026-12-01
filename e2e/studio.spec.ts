import { test, expect, _electron as electron, type ElectronApplication, type Page } from "@playwright/test";
import fs from "fs";
import path from "path";

const root = path.resolve(__dirname, "..");
const baseDir = path.join(root, ".testdata", "e2e");
const dataDir = path.join(baseDir, "data");
const workspaceDir = path.join(baseDir, "workspace");
const screensDir = path.join(root, "test-results", "screens");

const ffmpeg = path.join(root, "node_modules", "ffmpeg-static", "ffmpeg.exe");
const ffprobe = path.join(root, "node_modules", "ffprobe-static", "bin", "win32", "x64", "ffprobe.exe");
const sampleVideo = path.join(root, "test-results", "fixtures", "sample.mp4");

let app: ElectronApplication;
let page: Page;
const pageErrors: string[] = [];
const consoleErrors: string[] = [];
const missingResources: string[] = [];

test.describe.configure({ mode: "serial" });

async function waitForMainWindow(application: ElectronApplication): Promise<Page> {
  for (let index = 0; index < 120; index += 1) {
    const windows = application.windows();
    const main = windows.find((window) => {
      const url = window.url();
      return url.startsWith("file:") || url.startsWith("http://localhost");
    });
    if (main) return main;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`The main window did not appear. Open windows: ${application.windows().map((w) => w.url()).join(", ")}`);
}

async function screenshot(target: Page, name: string) {
  fs.mkdirSync(screensDir, { recursive: true });
  await target.screenshot({ path: path.join(screensDir, `${name}.png`), fullPage: false });
}

async function navigate(target: Page, linkName: string, heading: string) {
  await target.getByRole("link", { name: linkName, exact: true }).click();
  await expect(target.getByRole("heading", { name: heading, exact: true })).toBeVisible();
}

async function openVoiceMusic(target: Page) {
  await target.evaluate(() => {
    window.location.hash = "#/voice";
  });
  await expect(target.getByRole("heading", { name: "Voice & Music", exact: true })).toBeVisible();
}

test.beforeAll(async () => {
  fs.rmSync(baseDir, { recursive: true, force: true });
  fs.mkdirSync(dataDir, { recursive: true });
  fs.mkdirSync(workspaceDir, { recursive: true });
  fs.mkdirSync(path.dirname(sampleVideo), { recursive: true });
  if (!fs.existsSync(sampleVideo)) {
    const { execFileSync } = require("child_process") as typeof import("child_process");
    execFileSync(ffmpeg, [
      "-y",
      "-f",
      "lavfi",
      "-i",
      "testsrc=size=640x360:rate=24:duration=2",
      "-f",
      "lavfi",
      "-i",
      "sine=frequency=440:duration=2",
      "-c:v",
      "libx264",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "aac",
      "-shortest",
      sampleVideo,
    ]);
  }

  app = await electron.launch({
    args: [root],
    cwd: root,
    env: {
      ...process.env,
      KATHA_DATA_DIR: dataDir,
      KATHA_WORKSPACE_DIR: workspaceDir,
      KATHA_TESTING: "1",
      KATHA_DISABLE_WATCHER: "1",
      KATHA_FFMPEG_PATH: ffmpeg,
      KATHA_FFPROBE_PATH: ffprobe,
    },
  });
  await app.firstWindow();
  page = await waitForMainWindow(app);
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("response", (response) => {
    if (response.status() === 404) missingResources.push(response.url());
  });
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  await expect(page.getByRole("heading", { name: "One calm studio for stories that move." })).toBeVisible({ timeout: 60_000 });
});

test.afterAll(async () => {
  if (app) await app.close();
});

test("creates a channel through the guided playbook wizard and adds a second style", async () => {
  await navigate(page, "My Channels", "My Channels");
  await page.getByRole("button", { name: "New channel", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Create a channel" })).toBeVisible();

  const wizard = page.getByRole("dialog");
  await wizard
    .getByPlaceholder(/I want a Hindi storytelling channel called/)
    .fill(
      "I want a Hindi storytelling channel called E2E Story Channel. It retells small Indian folk tales for young adults with painterly animation, a warm narrator and 16:9 episodes plus 9:16 shorts.",
    );
  await wizard.getByRole("button", { name: "Extract settings", exact: true }).click();
  await expect(wizard.getByText("Editable identity", { exact: true })).toBeVisible();
  await expect(wizard.getByPlaceholder("e.g. The Lantern Library")).toHaveValue("E2E Story Channel");
  await wizard
    .getByPlaceholder("A warm, cinematic channel retelling Indian folk tales for young adults.")
    .fill("A warm channel about small folk tales, tested end to end.");
  await wizard
    .getByPlaceholder("Painterly 2D animation, muted earth palette, soft paper texture, slow cinematic camera moves.")
    .fill("Warm gouache animation, paper texture, slow camera moves.");

  await wizard.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(wizard.getByText("Formats this channel produces", { exact: true })).toBeVisible();
  await wizard.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(wizard.getByText("References", { exact: true }).first()).toBeVisible();
  await wizard
    .getByPlaceholder("Pacing, palette, narration intimacy, transitions, sound design, what to avoid…")
    .fill("Gentle pacing, warm palette and intimate narration.");
  await wizard.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(wizard.getByText("Build the channel playbook", { exact: true })).toBeVisible();
  await wizard.getByRole("button", { name: "Save channel & build playbook", exact: true }).first().click();
  await expect(wizard.getByText(/Playbook v1/)).toBeVisible({ timeout: 180_000 });
  await expect(wizard.getByText("CHANNEL_PROFILE.json", { exact: true })).toBeVisible();
  await screenshot(page, "02a-channel-playbook");

  await wizard.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(wizard.getByText("Format templates", { exact: true })).toBeVisible();
  await expect(wizard.getByText(/long_form_16x9/).first()).toBeVisible();
  await wizard.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(wizard.getByText("Optional social connections", { exact: true })).toBeVisible();
  await wizard.getByRole("button", { name: "Skip for now", exact: true }).click();
  await expect(wizard.getByText("Ready to create", { exact: true })).toBeVisible({ timeout: 30_000 });
  await screenshot(page, "02b-onboarding-preview");
  await wizard.getByRole("button", { name: "Finish onboarding", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Create a channel" })).toBeHidden({ timeout: 30_000 });

  const drawer = page.getByRole("dialog");
  await expect(drawer.getByRole("heading", { name: "E2E Story Channel" })).toBeVisible({ timeout: 30_000 });
  await expect(drawer.getByText("CHANNEL_PROFILE.json", { exact: true }).first()).toBeVisible({ timeout: 30_000 });
  await expect(drawer.getByRole("button", { name: "Edit identity", exact: true })).toBeVisible();
  await screenshot(page, "02c-channel-playbook");

  await drawer.getByRole("button", { name: /^Styles/ }).click();
  await expect(drawer.getByText("Content styles", { exact: true })).toBeVisible();
  await expect(drawer.getByText("Default style", { exact: true })).toBeVisible();
  await expect(drawer.getByText(/default/).first()).toBeVisible();

  await drawer.getByRole("button", { name: "New style", exact: true }).click();
  await expect(page.getByRole("heading", { name: "New content style" })).toBeVisible();
  await page.getByPlaceholder("Night tales").fill("Night Palette");
  await page.getByRole("button", { name: "Create style", exact: true }).click();

  await expect(drawer.getByText("Night Palette", { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(drawer.getByText("Default style", { exact: true })).toBeVisible();
  await expect(drawer.getByText(/night-palette/).first()).toBeVisible();
  await screenshot(page, "02-channel-styles");
  await drawer.locator('button[aria-label="Close"]').click();
});

test("shows honest online music sources and saves an Instagram handoff", async () => {
  await openVoiceMusic(page);
  await page.getByRole("button", { name: "Discover Music", exact: true }).click();
  await expect(page.getByText("Online music discovery", { exact: true })).toBeVisible();
  await expect(page.getByPlaceholder("Search tracks, artists or moods…")).toBeVisible();
  for (const label of ["For You", "Instagram", "YouTube", "Sound Collection", "Original Audio", "My Library", "Favourites"]) {
    await expect(page.getByRole("button", { name: new RegExp(`^${label}`) })).toBeVisible();
  }
  await screenshot(page, "02d-music-picker");

  await page.getByRole("button", { name: /^Instagram/ }).click();
  await expect(page.getByText("Finish music selection inside Instagram", { exact: true }).first()).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByText("Katha will never substitute another track for this destination.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Save handoff reminder", exact: true }).click();
  await expect(page.getByText("Current instagram choice", { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("native selection required", { exact: true }).first()).toBeVisible();
  await screenshot(page, "02e-instagram-handoff");

  await page.getByRole("button", { name: /^YouTube/ }).click();
  await expect(page.getByText("Choose music inside YouTube", { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Data API upload cannot attach/)).toBeVisible();
  await page.getByRole("button", { name: /^Sound Collection/ }).click();
  await expect(page.getByText(/not Instagram's full licensed catalogue/)).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: /^Original Audio/ }).click();
  await page.getByRole("button", { name: /^Favourites/ }).click();
  await expect(page.getByPlaceholder("Search tracks, artists or moods…")).toBeVisible();
});

test("analyses a reference note and writes a demo script from the brief", async () => {
  await navigate(page, "Create", "Create");
  await page
    .getByPlaceholder(/Example: a warm 6-minute story/)
    .fill("A warm six-minute story about a lantern keeper who guides a lost traveller home through fog.");
  await page
    .getByPlaceholder(/Pacing, emotions, a scene you love/)
    .fill("Keep it gentle. Three scenes. End with the traveller finding the road home.");
  await page.getByPlaceholder("The First Rain").fill("The Fog Lantern");
  await page.getByRole("switch", { name: "Demo mode" }).click();
  await page.getByRole("button", { name: "Analyse & build brief", exact: true }).click();

  await expect(page.getByText("Choose what this becomes", { exact: true })).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText(/Partial analysis|Analysis complete/).first()).toBeVisible();
  await expect(page.getByText("Working title", { exact: true })).toBeVisible();
  await screenshot(page, "03-brief");

  await page.getByRole("button", { name: "Save brief & write script", exact: true }).click();
  await page.waitForURL(/\/production\?project=\d+/, { timeout: 150_000 });
  await expect(page.getByRole("heading", { name: "Production", exact: true })).toBeVisible();
  await expect(page.getByText("Demo part one", { exact: false }).first()).toBeVisible({ timeout: 90_000 });
  await page.getByRole("button", { name: /Demo part one/ }).click();
  await expect(page.getByText("Scene 1", { exact: false }).first()).toBeVisible({ timeout: 90_000 });
  await screenshot(page, "04-production-script");
});

test("opens every primary studio section and the advanced controls in Settings", async () => {
  await navigate(page, "Overview", "E2E Story Channel, taking shape.");
  await screenshot(page, "05-overview");

  await navigate(page, "Production", "Production");
  await page.getByRole("button", { name: /^Animation/ }).click();
  await expect(page.getByText("Render readiness", { exact: true })).toBeVisible();
  await expect(page.getByText("FFmpeg available", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Render long-form video", exact: true })).toBeDisabled();
  await screenshot(page, "06-production-animation");

  await page.getByRole("button", { name: /^Videos/ }).click();
  await expect(page.getByText("Project videos", { exact: true })).toBeVisible();

  await navigate(page, "Video Library", "Video Library");
  await screenshot(page, "07-video-library");

  await navigate(page, "Publishing", "Publishing");
  await page.getByRole("button", { name: "Review queue", exact: true }).click();
  await expect(page.getByText("Nothing waiting", { exact: true })).toBeVisible();
  await screenshot(page, "08-review-queue");

  await navigate(page, "Calendar", "Content Calendar");
  await screenshot(page, "09-calendar");

  await navigate(page, "Settings", "Settings");
  for (const label of [
    "AI Providers",
    "Voice Providers",
    "Animation Engines",
    "Social Accounts",
    "Browser Profiles",
    "Storage",
    "Automation",
    "Backups & Diagnostics",
  ]) {
    await expect(page.getByRole("button", { name: label, exact: true })).toBeVisible();
  }
  await page.getByRole("button", { name: "Animation Engines", exact: true }).click();
  await expect(page.getByText("Local animation engines", { exact: true })).toBeVisible();
  await screenshot(page, "10-settings-engines");

  await page.getByRole("button", { name: "Automation", exact: true }).click();
  await expect(page.getByText("Advanced controls", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Animation agents", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Animation Agents", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Skills/ })).toBeVisible();
  await page.getByRole("button", { name: /Skills/ }).click();
  await expect(page.getByText("Shared skill library", { exact: true })).toBeVisible();
  await screenshot(page, "10b-agents-skills");

  await navigate(page, "Settings", "Settings");
  await page.getByRole("button", { name: "Automation", exact: true }).click();
  await page.getByRole("button", { name: "Open browser profiles", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Browser Profiles", exact: true })).toBeVisible();
  await screenshot(page, "10c-browser-accounts");
});

test("imports a validated film from the style output folder", async () => {
  // The default style owns Outputs/<channel-slug>/<style-slug>/READY.
  const readyDir = path.join(workspaceDir, "Outputs", "e2e-story-channel", "default", "READY");
  fs.mkdirSync(readyDir, { recursive: true });
  fs.copyFileSync(sampleVideo, path.join(readyDir, "e2e-finished-film.mp4"));

  await navigate(page, "Video Library", "Video Library");
  // The watcher only imports files that have stopped changing, and needs to
  // observe a file in two consecutive scans. This mirrors real behaviour.
  await page.waitForTimeout(6000);
  await page.getByRole("button", { name: "Scan folders", exact: true }).click();
  await page.waitForTimeout(9000);
  await page.getByRole("button", { name: "Scan folders", exact: true }).click();
  await expect(page.getByText("e2e finished film", { exact: false }).first()).toBeVisible({ timeout: 90_000 });
  await expect(page.locator("span").filter({ hasText: /^READY$/ }).first()).toBeVisible();
  await screenshot(page, "11-video-imported");

  await page.getByRole("button", { name: "Open video", exact: true }).first().click();
  const detail = page.getByRole("dialog");
  await expect(detail.getByText("File size", { exact: true })).toBeVisible();
  await screenshot(page, "12-video-detail");
  await detail.locator('button[aria-label="Close"]').click();
});

test("reuses audio from a rendered video with real mix controls", async () => {
  await openVoiceMusic(page);
  await page.getByRole("button", { name: "Discover Music", exact: true }).click();
  await page.getByRole("button", { name: /^Original Audio/ }).click();
  await expect(page.getByText("Audio from e2e finished film", { exact: false }).first()).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Use track", exact: true }).first().click();
  const editor = page.getByRole("dialog");
  await expect(editor.getByRole("heading", { name: "Use this track" })).toBeVisible();
  await expect(editor.getByText("Segment start (seconds)", { exact: true })).toBeVisible();
  await expect(editor.getByText("Segment end (seconds)", { exact: true })).toBeVisible();
  await expect(editor.getByText("Voiceover ducking", { exact: true })).toBeVisible();
  await screenshot(page, "12b-original-audio-controls");
  await editor.getByRole("button", { name: "Cancel", exact: true }).click();
});

test("shows the imported film in the review queue and prepares an Instagram reminder", async () => {
  await navigate(page, "Publishing", "Publishing");
  await page.getByRole("button", { name: "Review queue", exact: true }).click();
  const queueItem = page.getByRole("button", { name: /e2e finished film/ }).first();
  await expect(queueItem).toBeVisible({ timeout: 30_000 });
  await queueItem.click();
  await expect(page.getByRole("button", { name: "Approve & schedule", exact: true })).toBeVisible();
  await expect(page.getByText("No destinations are connected to this channel.", { exact: false })).toBeVisible();
  await screenshot(page, "13-review-item");

  await page.getByRole("button", { name: /^Instagram/ }).click();
  await page.getByRole("button", { name: "Prepare post", exact: true }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Prepare an Instagram post" })).toBeVisible();
  await dialog.locator("select").first().selectOption({ index: 1 });
  await dialog.locator("textarea").fill("A quiet story for the evening.");
  const planned = new Date(Date.now() + 2 * 86_400_000);
  const pad = (value: number) => String(value).padStart(2, "0");
  const plannedLocal = `${planned.getFullYear()}-${pad(planned.getMonth() + 1)}-${pad(planned.getDate())}T18:00`;
  await dialog.locator('input[type="datetime-local"]').fill(plannedLocal);
  await dialog.getByRole("button", { name: "Prepare post", exact: true }).click();
  await expect(page.getByText("A quiet story for the evening.", { exact: false }).first()).toBeVisible({ timeout: 30_000 });
  await screenshot(page, "14-instagram");

  await navigate(page, "Calendar", "Content Calendar");
  await expect(page.getByText("Instagram manual").first()).toBeVisible();
  await expect(page.getByText("e2e finished film", { exact: false }).first()).toBeVisible();
  await screenshot(page, "15-calendar-filled");
});

test("renders settings diagnostics and keeps the console clean", async () => {
  await navigate(page, "Settings", "Settings");
  await page.getByRole("button", { name: "Backups & Diagnostics", exact: true }).click();
  await expect(page.getByText("Health checks", { exact: true })).toBeVisible();
  await screenshot(page, "16-diagnostics");

  expect(pageErrors, `Page errors:\n${pageErrors.join("\n")}`).toEqual([]);
  expect(consoleErrors, `Console errors:\n${consoleErrors.join("\n")}\n404s:\n${missingResources.join("\n")}`).toEqual([]);
});
