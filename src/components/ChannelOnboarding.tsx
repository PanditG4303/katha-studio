import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock3,
  ExternalLink,
  FileJson,
  FileText,
  FolderOpen,
  Globe,
  Image,
  Layers,
  Link2,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Rocket,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import { api, bridge } from "@/lib/api";
import { useFetch } from "@/lib/useFetch";
import type {
  Channel,
  ChannelPlaybook,
  ChannelPlaybookDetail,
  ChannelReference,
  ChannelReferencePayload,
  ContentTemplate,
  OnboardingPreview,
  OnboardingState,
  ProductionDefaults,
  ProjectSummary,
} from "@/lib/types";
import { cn, errorMessage, formatDate } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  IconButton,
  Input,
  Modal,
  Select,
  Textarea,
  Toggle,
} from "@/components/ui";
import { useToast } from "@/components/Toast";

export const CONTENT_FORMATS = [
  {
    key: "long_form_16x9",
    label: "16:9 long-form",
    aspect: "16:9",
    note: "Full widescreen episodes, usually published on YouTube.",
    pipeline: ["research", "script", "voice", "images", "animation", "review", "publish"],
  },
  {
    key: "shorts_9x16",
    label: "9:16 short",
    aspect: "9:16",
    note: "Vertical shorts with a fast hook and one clear payoff.",
    pipeline: ["hook", "script", "voice", "images", "animation", "review", "publish"],
  },
  {
    key: "reels_9x16",
    label: "9:16 reel",
    aspect: "9:16",
    note: "Instagram reels with a native music handoff.",
    pipeline: ["hook", "script", "voice", "images", "animation", "review", "instagram_handoff"],
  },
  {
    key: "square_1x1",
    label: "1:1 square",
    aspect: "1:1",
    note: "Feed posts and cross-platform square cuts.",
    pipeline: ["script", "voice", "images", "animation", "review", "publish"],
  },
  {
    key: "portrait_4x5",
    label: "4:5 portrait",
    aspect: "4:5",
    note: "Tall feed videos with more room for faces and captions.",
    pipeline: ["script", "voice", "images", "animation", "review", "publish"],
  },
];

const CATEGORIES = ["Storytelling", "Mythology", "History", "Mystery", "Motivation", "Kids", "Culture", "Documentary", "Comedy", "Education", "Horror", "Devotional"];
const LANGUAGES = ["Hindi", "English", "Hinglish", "Tamil", "Telugu", "Bengali", "Marathi", "Gujarati", "Kannada", "Malayalam", "Punjabi", "Urdu", "Odia", "Assamese"];
const ACCENTS = ["#c88f78", "#718a70", "#7b8fa8", "#a58bb8", "#b57f8f", "#b09a6a", "#6f9a95", "#9a7f6a"];
const PLAYBOOK_FILES = [
  "CHANNEL_PROFILE.json",
  "CONTENT_STYLE_GUIDE.md",
  "VISUAL_STYLE_GUIDE.md",
  "AUDIO_STYLE_GUIDE.md",
  "CONTENT_FORMATS.json",
  "REFERENCE_ANALYSIS.md",
  "BRAND_GUIDELINES.md",
  "PROMPT_TEMPLATES.md",
  "PUBLISHING_DEFAULTS.json",
];

const WIZARD_STEPS = [
  { key: "identity", label: "Identity" },
  { key: "formats", label: "Formats" },
  { key: "references", label: "References" },
  { key: "playbook", label: "Playbook" },
  { key: "templates", label: "Templates" },
  { key: "connections", label: "Connections" },
  { key: "preview", label: "Preview" },
];

interface IdentityDraft {
  name: string;
  description: string;
  category: string;
  language: string;
  region: string;
  niche: string;
  main_topic: string;
  target_audience: string;
  brand_voice: string;
  content_purpose: string;
  animation_style: string;
  music_preferences: string;
  narrator_voice: string;
  accent_color: string;
  timezone: string;
  content_formats: string[];
}

const emptyIdentity: IdentityDraft = {
  name: "",
  description: "",
  category: "Storytelling",
  language: "Hindi",
  region: "",
  niche: "",
  main_topic: "",
  target_audience: "",
  brand_voice: "",
  content_purpose: "",
  animation_style: "",
  music_preferences: "",
  narrator_voice: "",
  accent_color: "#c88f78",
  timezone: "local",
  content_formats: ["long_form_16x9", "shorts_9x16"],
};

interface ExtractResult {
  name?: string;
  description?: string;
  category?: string;
  language?: string;
  region?: string;
  niche?: string;
  main_topic?: string;
  target_audience?: string;
  brand_voice?: string;
  content_purpose?: string;
  animation_style?: string;
  music_preferences?: string;
  narrator_voice?: string;
  accent_color?: string;
  timezone?: string;
  content_formats?: string[];
  preferred_formats?: string[];
  source?: string;
  provider_error?: string;
  limitations?: string[];
}

function formatDefinition(key: string) {
  return CONTENT_FORMATS.find((item) => item.key === key);
}

function formatLabel(key: string): string {
  return formatDefinition(key)?.label || key;
}

function formatsFromLabels(labels: string[]): string[] {
  const keys = labels
    .map((label) => CONTENT_FORMATS.find((item) => item.label === label || item.key === label)?.key)
    .filter((value): value is string => Boolean(value));
  return keys.length ? keys : ["long_form_16x9", "shorts_9x16"];
}

function identityFromChannel(channel: Channel): IdentityDraft {
  return {
    name: channel.name || "",
    description: channel.description || "",
    category: channel.category || "Storytelling",
    language: channel.language || "Hindi",
    region: channel.region || "",
    niche: channel.niche || "",
    main_topic: channel.main_topic || "",
    target_audience: channel.target_audience || "",
    brand_voice: channel.brand_voice || "",
    content_purpose: channel.content_purpose || "",
    animation_style: channel.animation_style || "",
    music_preferences: channel.music_preferences || "",
    narrator_voice: channel.narrator_voice || "",
    accent_color: channel.accent_color || "#c88f78",
    timezone: channel.timezone || "local",
    content_formats: channel.content_formats?.length
      ? channel.content_formats
      : formatsFromLabels(channel.preferred_formats || []),
  };
}

function identityFromExtract(result: ExtractResult, current: IdentityDraft): IdentityDraft {
  const formats = result.content_formats?.length
    ? result.content_formats.filter((key) => Boolean(formatDefinition(key)))
    : result.preferred_formats?.length
      ? formatsFromLabels(result.preferred_formats)
      : current.content_formats;
  return {
    ...current,
    ...(result.name ? { name: result.name } : {}),
    ...(result.description ? { description: result.description } : {}),
    ...(result.category ? { category: result.category } : {}),
    ...(result.language ? { language: result.language } : {}),
    ...(result.region ? { region: result.region } : {}),
    ...(result.niche ? { niche: result.niche } : {}),
    ...(result.main_topic ? { main_topic: result.main_topic } : {}),
    ...(result.target_audience ? { target_audience: result.target_audience } : {}),
    ...(result.brand_voice ? { brand_voice: result.brand_voice } : {}),
    ...(result.content_purpose ? { content_purpose: result.content_purpose } : {}),
    ...(result.animation_style ? { animation_style: result.animation_style } : {}),
    ...(result.music_preferences ? { music_preferences: result.music_preferences } : {}),
    ...(result.narrator_voice ? { narrator_voice: result.narrator_voice } : {}),
    ...(result.accent_color ? { accent_color: result.accent_color } : {}),
    ...(result.timezone ? { timezone: result.timezone } : {}),
    content_formats: formats,
  };
}

async function waitForAnalysis(
  analysisId: number,
  onProgress?: (status: string, progress: number) => void,
  timeoutMs = 120_000,
): Promise<{ status: string; progress: number }> {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const result = await api<{ status: string; progress: number }>(`/references/${analysisId}`);
    onProgress?.(result.status, result.progress);
    if (["completed", "partial", "failed"].includes(result.status)) return result;
    await new Promise((resolve) => window.setTimeout(resolve, 2500));
  }
  return { status: "timeout", progress: 0 };
}

/* ------------------------------------------------------------------ identity fields */

export function IdentityFields({
  value,
  onChange,
  compact = false,
}: {
  value: IdentityDraft;
  onChange: (value: IdentityDraft) => void;
  compact?: boolean;
}) {
  const update = (patch: Partial<IdentityDraft>) => onChange({ ...value, ...patch });
  return (
    <div className={cn("grid gap-3", compact ? "sm:grid-cols-2" : "")}>
      <Field label="Channel name">
        <Input value={value.name} onChange={(event) => update({ name: event.target.value })} placeholder="e.g. The Lantern Library" />
      </Field>
      <Field label="Language">
        <Select value={value.language} onChange={(event) => update({ language: event.target.value })}>
          {LANGUAGES.map((language) => (
            <option key={language}>{language}</option>
          ))}
        </Select>
      </Field>
      <Field label="What is this channel about?" className={compact ? "sm:col-span-2" : undefined}>
        <Textarea
          value={value.description}
          onChange={(event) => update({ description: event.target.value })}
          placeholder="A warm, cinematic channel retelling Indian folk tales for young adults."
          className="min-h-[72px]"
        />
      </Field>
      <Field label="Category">
        <Select value={value.category} onChange={(event) => update({ category: event.target.value })}>
          {CATEGORIES.map((category) => (
            <option key={category}>{category}</option>
          ))}
        </Select>
      </Field>
      <Field label="Region / market">
        <Input value={value.region} onChange={(event) => update({ region: event.target.value })} placeholder="India, global, diaspora…" />
      </Field>
      <Field label="Niche">
        <Input value={value.niche} onChange={(event) => update({ niche: event.target.value })} placeholder="Mythology for young adults" />
      </Field>
      <Field label="Main topic">
        <Input value={value.main_topic} onChange={(event) => update({ main_topic: event.target.value })} placeholder="Folk tales, history, mystery…" />
      </Field>
      <Field label="Target audience">
        <Input
          value={value.target_audience}
          onChange={(event) => update({ target_audience: event.target.value })}
          placeholder="18–34 year olds who love cinematic stories"
        />
      </Field>
      <Field label="Brand voice">
        <Input value={value.brand_voice} onChange={(event) => update({ brand_voice: event.target.value })} placeholder="Warm, cinematic, intimate" />
      </Field>
      <Field label="Content purpose" className={compact ? "sm:col-span-2" : undefined}>
        <Textarea
          value={value.content_purpose}
          onChange={(event) => update({ content_purpose: event.target.value })}
          placeholder="What should every episode do for the audience?"
          className="min-h-[60px]"
        />
      </Field>
      <Field label="Visual & animation direction" className={compact ? "sm:col-span-2" : undefined}>
        <Textarea
          value={value.animation_style}
          onChange={(event) => update({ animation_style: event.target.value })}
          placeholder="Painterly 2D animation, muted earth palette, soft paper texture, slow cinematic camera moves."
          className="min-h-[68px]"
        />
      </Field>
      <Field label="Music direction">
        <Input
          value={value.music_preferences}
          onChange={(event) => update({ music_preferences: event.target.value })}
          placeholder="Warm acoustic strings, tabla, gentle ambient beds"
        />
      </Field>
      <Field label="Narrator voice preference">
        <Input
          value={value.narrator_voice}
          onChange={(event) => update({ narrator_voice: event.target.value })}
          placeholder="Leave blank to use the channel voice"
        />
      </Field>
      <Field label="Accent colour">
        <div className="flex flex-wrap gap-2 pt-1">
          {ACCENTS.map((accent) => (
            <button
              key={accent}
              type="button"
              onClick={() => update({ accent_color: accent })}
              className={cn(
                "h-8 w-8 rounded-full border-2 transition",
                value.accent_color === accent ? "scale-105 border-ink/60" : "border-white/70 hover:scale-105",
              )}
              style={{ background: accent }}
              aria-label={accent}
            />
          ))}
        </div>
      </Field>
      <Field label="Timezone">
        <Input value={value.timezone} onChange={(event) => update({ timezone: event.target.value })} placeholder="local" />
      </Field>
    </div>
  );
}

/* ------------------------------------------------------------------ channel wizard */

export function ChannelWizard({
  open,
  onClose,
  onChannelCreated,
  onFinished,
  onManageConnections,
}: {
  open: boolean;
  onClose: () => void;
  onChannelCreated: (channel: Channel) => Promise<void> | void;
  onFinished: (channel: Channel) => Promise<void> | void;
  onManageConnections: (channel: Channel) => Promise<void> | void;
}) {
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [description, setDescription] = useState("");
  const [identity, setIdentity] = useState<IdentityDraft>(emptyIdentity);
  const [extracting, setExtracting] = useState(false);
  const [extractMeta, setExtractMeta] = useState<ExtractResult | null>(null);
  const [refUrls, setRefUrls] = useState("");
  const [refNotes, setRefNotes] = useState("");
  const [refPaths, setRefPaths] = useState<string[]>([]);
  const [analyseRefs, setAnalyseRefs] = useState(true);
  const [channel, setChannel] = useState<Channel | null>(null);
  const [playbook, setPlaybook] = useState<ChannelPlaybook | null>(null);
  const [files, setFiles] = useState<Record<string, string>>({});
  const [templates, setTemplates] = useState<ContentTemplate[]>([]);
  const [references, setReferences] = useState<ChannelReference[]>([]);
  const [preview, setPreview] = useState<OnboardingPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [busy, setBusy] = useState("");
  const [busyNote, setBusyNote] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setStep(0);
    setDescription("");
    setIdentity(emptyIdentity);
    setExtracting(false);
    setExtractMeta(null);
    setRefUrls("");
    setRefNotes("");
    setRefPaths([]);
    setAnalyseRefs(true);
    setChannel(null);
    setPlaybook(null);
    setFiles({});
    setTemplates([]);
    setReferences([]);
    setPreview(null);
    setBusy("");
    setBusyNote("");
    setError("");
  }, [open]);

  useEffect(() => {
    if (step !== 6 || !channel) return;
    let active = true;
    setPreviewLoading(true);
    api<OnboardingPreview>(`/channels/${channel.id}/onboarding/preview`)
      .then((result) => {
        if (active) setPreview(result);
      })
      .catch((err) => {
        if (active) setError(errorMessage(err));
      })
      .finally(() => {
        if (active) setPreviewLoading(false);
      });
    return () => {
      active = false;
    };
  }, [step, channel]);

  const extract = async () => {
    if (!description.trim()) {
      toast.error("Describe the channel", "Write a sentence or two in your own words first.");
      return;
    }
    setExtracting(true);
    setError("");
    try {
      const result = await api<ExtractResult>("/channels/onboarding/extract", {
        method: "POST",
        json: { text: description, use_ai: true },
        timeout: 180_000,
      });
      setIdentity((current) => identityFromExtract(result, current));
      setExtractMeta(result);
      toast.success(
        result.provider_error ? "Settings extracted locally" : "Settings extracted",
        result.provider_error || "Review every field before continuing.",
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setExtracting(false);
    }
  };

  const ensureChannel = async (): Promise<Channel> => {
    if (channel) return channel;
    if (!identity.name.trim()) throw new Error("Give the channel a name before saving it.");
    const payload = {
      ...identity,
      preferred_formats: identity.content_formats.map(formatLabel),
      content_formats: identity.content_formats,
      onboarding_status: "draft",
    };
    const created = await api<Channel>("/channels", { method: "POST", json: payload, timeout: 180_000 });
    setChannel(created);
    await onChannelCreated(created);
    return created;
  };

  const buildPlaybook = async () => {
    setBusy("playbook");
    setBusyNote("Saving channel…");
    setError("");
    try {
      const created = await ensureChannel();
      let referenceRows = references;
      if (!referenceRows.length) {
        const urls = refUrls.split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
        if (urls.length || refPaths.length || refNotes.trim()) {
          setBusyNote("Saving references…");
          const added = await api<{ references: ChannelReference[] }>(`/channels/${created.id}/references`, {
            method: "POST",
            json: { urls, paths: refPaths, notes: refNotes },
            timeout: 180_000,
          });
          referenceRows = added.references;
          setReferences(added.references);
        }
      }
      if (analyseRefs && referenceRows.length) {
        setBusyNote("Analysing references…");
        const started = await api<{ analysis_id: number }>(`/channels/${created.id}/references/analyze`, {
          method: "POST",
          json: { notes: refNotes, objective: identity.content_purpose },
          timeout: 180_000,
        });
        const result = await waitForAnalysis(started.analysis_id, (status, progress) =>
          setBusyNote(`Analysing references… ${status} ${Math.round(progress)}%`),
        );
        if (result.status === "timeout") {
          toast.info("Analysis is still running", "The playbook will use the identity now. Regenerate it after analysis finishes.");
        } else if (result.status === "failed") {
          toast.error("Reference analysis failed", "You can retry it in the channel playbook after creating the channel.");
        }
      }
      setBusyNote("Writing the playbook files…");
      const generated = await api<{ playbook: ChannelPlaybook; files: Record<string, string> }>(
        `/channels/${created.id}/playbook/generate`,
        { method: "POST", json: { use_ai: true }, timeout: 300_000 },
      );
      setPlaybook(generated.playbook);
      setFiles(generated.files);
      setBusyNote("Generating format templates…");
      const generatedTemplates = await api<{ templates: ContentTemplate[] }>(
        `/channels/${created.id}/templates/generate`,
        { method: "POST", json: { formats: identity.content_formats, regenerate: false }, timeout: 180_000 },
      );
      setTemplates(generatedTemplates.templates);
      setStep(3);
      toast.success("Playbook ready", "Nine editable files were written to the channel workspace.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy("");
      setBusyNote("");
    }
  };

  const regeneratePlaybook = async () => {
    if (!channel) return;
    setBusy("regenerate");
    try {
      const generated = await api<{ playbook: ChannelPlaybook; files: Record<string, string> }>(
        `/channels/${channel.id}/playbook/generate`,
        { method: "POST", json: { use_ai: true }, timeout: 300_000 },
      );
      setPlaybook(generated.playbook);
      setFiles(generated.files);
      toast.success("Playbook regenerated", "A new version was written. Existing productions were not rewritten.");
    } catch (err) {
      toast.error("Could not regenerate the playbook", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const regenerateTemplates = async () => {
    if (!channel) return;
    setBusy("templates");
    try {
      const generated = await api<{ templates: ContentTemplate[] }>(`/channels/${channel.id}/templates/generate`, {
        method: "POST",
        json: { formats: identity.content_formats, regenerate: true },
        timeout: 180_000,
      });
      setTemplates(generated.templates);
      toast.success("Templates regenerated", "Each selected format now has a new active template version.");
    } catch (err) {
      toast.error("Could not regenerate templates", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const pickReferenceFiles = async () => {
    const paths = await bridge.pickFiles("Choose reference videos, images, PDFs or audio", [
      "mp4",
      "mov",
      "mkv",
      "webm",
      "png",
      "jpg",
      "jpeg",
      "webp",
      "pdf",
      "txt",
      "md",
      "mp3",
      "wav",
      "m4a",
    ]);
    if (paths.length) setRefPaths((current) => Array.from(new Set([...current, ...paths])));
  };

  const finish = async () => {
    if (!channel) return;
    setBusy("finish");
    setError("");
    try {
      await api(`/channels/${channel.id}/onboarding/finalize`, { method: "POST", timeout: 180_000 });
      toast.success("Channel ready", "Its profile, formats, playbook, templates and defaults are ready for production.");
      await onFinished(channel);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const next = () => {
    if (step === 0 && !identity.name.trim()) {
      toast.error("Name the channel", "A name is required before moving on.");
      return;
    }
    if (step === 1 && !identity.content_formats.length) {
      toast.error("Choose at least one format", "Formats activate the relevant production pipelines.");
      return;
    }
    if (step === 3 && !playbook) {
      toast.error("Build the playbook first", "The playbook is required before templates and preview.");
      return;
    }
    if (step === 4 && !templates.length) {
      toast.error("Generate templates first", "Each selected format needs an editable production template.");
      return;
    }
    setStep((current) => Math.min(current + 1, WIZARD_STEPS.length - 1));
  };

  const canGoBack = step > 0 && !channel;
  const footerBusy = Boolean(busy);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Create a channel"
      description="A guided playbook for how this channel tells stories, looks, sounds and publishes."
      size="xl"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={footerBusy}>
            Cancel
          </Button>
          {canGoBack ? (
            <Button variant="secondary" icon={<ChevronLeft size={13} />} onClick={() => setStep((current) => Math.max(0, current - 1))} disabled={footerBusy}>
              Back
            </Button>
          ) : null}
          {step < WIZARD_STEPS.length - 1 ? (
            step === 3 && !playbook ? (
              <Button loading={busy === "playbook"} icon={<Sparkles size={14} />} onClick={() => void buildPlaybook()}>
                Save channel & build playbook
              </Button>
            ) : (
              <Button icon={<ChevronRight size={13} />} onClick={next} disabled={footerBusy}>
                Continue
              </Button>
            )
          ) : (
            <Button loading={busy === "finish"} icon={<Rocket size={14} />} onClick={() => void finish()} disabled={!playbook || footerBusy}>
              Finish onboarding
            </Button>
          )}
        </>
      }
    >
      <div className="space-y-5">
        <div className="grid grid-cols-7 gap-1.5">
          {WIZARD_STEPS.map((item, index) => {
            const done = index < step;
            const active = index === step;
            return (
              <div
                key={item.key}
                className={cn(
                  "rounded-xl border px-2 py-2 text-center transition",
                  active ? "border-ink/15 bg-white shadow-sm" : done ? "border-sage/50 bg-sage/15" : "border-ink/[0.06] bg-white/35",
                )}
              >
                <div className="flex items-center justify-center">
                  {done ? (
                    <CheckCircle2 size={13} className="text-moss" />
                  ) : (
                    <span className={cn("text-[10px] font-bold", active ? "text-ink" : "text-muted/60")}>{index + 1}</span>
                  )}
                </div>
                <p className={cn("mt-1 text-[8.5px] font-bold uppercase tracking-[0.08em]", active ? "text-ink/70" : "text-muted/60")}>
                  {item.label}
                </p>
              </div>
            );
          })}
        </div>

        {error ? (
          <div className="flex items-start gap-2 rounded-xl bg-rose/25 px-3 py-2.5 text-[11px] leading-relaxed text-[#8f555b]">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        ) : null}

        {busy ? (
          <div className="flex items-center gap-2 rounded-xl bg-sage/20 px-3 py-2 text-[11px] font-semibold text-[#50694f]">
            <Loader2 size={13} className="animate-spin" />
            {busyNote || "Working…"}
          </div>
        ) : null}

        {step === 0 ? (
          <div className="space-y-4">
            <Card className="border-lavender/50 bg-lavender/10 p-4">
              <p className="eyebrow">Describe the channel in your own words</p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted">
                Write naturally. Katha extracts editable settings; nothing is final until you review it. If an AI
                provider is not configured, the local extractor still gives you a starting point.
              </p>
              <Textarea
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="I want a Hindi storytelling channel called The Lantern Library. It retells Indian folk tales for young adults with painterly animation, a warm narrator and 16:9 episodes plus 9:16 shorts. The tone should feel cinematic and intimate, never childish."
                className="mt-3 min-h-[110px]"
              />
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button loading={extracting} icon={<Wand2 size={14} />} onClick={() => void extract()}>
                  Extract settings
                </Button>
                <span className="text-[10px] text-muted/70">You can edit every field below.</span>
              </div>
              {extractMeta ? (
                <div className="mt-3 space-y-1 rounded-xl bg-white/55 px-3 py-2 text-[10px] leading-relaxed text-muted">
                  <p>
                    <strong className="text-ink/70">Source:</strong> {extractMeta.source || "local"}
                    {extractMeta.provider_error ? " · AI provider unavailable, local extraction used" : ""}
                  </p>
                  {extractMeta.limitations?.length ? (
                    <ul className="list-disc pl-4">
                      {extractMeta.limitations.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              ) : null}
            </Card>
            <div>
              <p className="eyebrow mb-2">Editable identity</p>
              <IdentityFields value={identity} onChange={setIdentity} compact />
            </div>
          </div>
        ) : null}

        {step === 1 ? (
          <div className="space-y-4">
            <div>
              <p className="eyebrow">Formats this channel produces</p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted">
                Selected formats activate their production pipelines and receive a real editable template in the next
                steps.
              </p>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {CONTENT_FORMATS.map((format) => {
                const active = identity.content_formats.includes(format.key);
                return (
                  <button
                    key={format.key}
                    type="button"
                    onClick={() =>
                      setIdentity((current) => ({
                        ...current,
                        content_formats: active
                          ? current.content_formats.filter((key) => key !== format.key)
                          : [...current.content_formats, format.key],
                      }))
                    }
                    className={cn(
                      "rounded-2xl border p-4 text-left transition",
                      active ? "border-sage/60 bg-sage/15 shadow-sm" : "border-ink/[0.07] bg-white/45 hover:bg-white/70",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/80 text-[10px] font-bold text-ink/60">
                          {format.aspect}
                        </span>
                        <p className="text-[12px] font-bold">{format.label}</p>
                      </div>
                      {active ? <CheckCircle2 size={15} className="text-moss" /> : <span className="h-4 w-4 rounded-full border border-ink/15" />}
                    </div>
                    <p className="mt-2 text-[10.5px] leading-relaxed text-muted">{format.note}</p>
                    <p className="mt-2 text-[9px] font-semibold uppercase tracking-[0.08em] text-muted/60">
                      {format.pipeline.join(" → ")}
                    </p>
                  </button>
                );
              })}
            </div>
            <div className="rounded-xl bg-powder/30 px-3 py-2.5 text-[10.5px] leading-relaxed text-[#5b7088]">
              <strong>Platform note.</strong> A 9:16 short can target YouTube Shorts or Instagram Reels. Music remains
              destination-specific; Katha never assumes one track is cleared for every platform.
            </div>
          </div>
        ) : null}

        {step === 2 ? (
          <div className="space-y-4">
            <div>
              <p className="eyebrow">References</p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted">
                Add links, videos, images, PDFs, audio, scripts or notes. Analysis extracts high-level narrative,
                visual, audio and editing signals only. It never copies protected expression.
              </p>
            </div>
            <Field label="Reference links" hint="One YouTube, Instagram or article URL per line.">
              <Textarea
                value={refUrls}
                onChange={(event) => setRefUrls(event.target.value)}
                placeholder={"https://www.youtube.com/watch?v=…\nhttps://www.instagram.com/reel/…"}
                className="min-h-[88px]"
              />
            </Field>
            <Field label="What should Katha learn from these references?">
              <Textarea
                value={refNotes}
                onChange={(event) => setRefNotes(event.target.value)}
                placeholder="Pacing, palette, narration intimacy, transitions, sound design, what to avoid…"
                className="min-h-[70px]"
              />
            </Field>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="secondary" icon={<Upload size={13} />} onClick={() => void pickReferenceFiles()}>
                  Add files
                </Button>
                <span className="text-[10px] text-muted/70">Files are referenced in place; they are not copied.</span>
              </div>
              {refPaths.length ? (
                <div className="mt-2 space-y-1">
                  {refPaths.map((path) => (
                    <div key={path} className="flex items-center gap-2 rounded-lg bg-white/55 px-2.5 py-1.5">
                      <FileText size={12} className="shrink-0 text-ink/35" />
                      <span className="min-w-0 flex-1 truncate font-mono text-[9.5px] text-ink/60">{path}</span>
                      <button
                        type="button"
                        onClick={() => setRefPaths((current) => current.filter((item) => item !== path))}
                        className="text-[9px] font-bold text-muted hover:text-ink"
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl bg-white/60 px-3 py-2.5">
              <div>
                <p className="text-[11px] font-bold">Analyse references before building the playbook</p>
                <p className="text-[10px] leading-relaxed text-muted">
                  Uses configured vision, transcription and text providers. Local analysis still runs if a provider is
                  unavailable.
                </p>
              </div>
              <Toggle checked={analyseRefs} onChange={setAnalyseRefs} label="Analyse references" />
            </div>
            <p className="text-[10px] leading-relaxed text-muted/70">
              You can skip this step and add references later in the channel playbook. The playbook can be regenerated
              after new analysis.
            </p>
          </div>
        ) : null}

        {step === 3 ? (
          <div className="space-y-4">
            {!playbook ? (
              <Card className="border-lavender/50 bg-lavender/10 p-4">
                <p className="text-[12px] font-bold">Build the channel playbook</p>
                <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
                  Katha will save the channel, store its references, analyse what is available, then write nine real
                  editable files to the channel workspace. Existing scripts and renders are never touched.
                </p>
                <Button className="mt-3" loading={busy === "playbook"} icon={<Sparkles size={14} />} onClick={() => void buildPlaybook()}>
                  Save channel & build playbook
                </Button>
              </Card>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-sage/15 px-3 py-2.5">
                  <div>
                    <p className="text-[11.5px] font-bold text-[#50694f]">
                      Playbook v{playbook.version} · {playbook.source === "provider" ? "AI-assisted" : "local"}
                    </p>
                    <p className="text-[10px] text-muted">
                      {playbook.limitations.length} limitation(s) recorded. Review them before production.
                    </p>
                  </div>
                  <Button size="sm" variant="secondary" loading={busy === "regenerate"} icon={<RefreshCw size={12} />} onClick={() => void regeneratePlaybook()}>
                    Regenerate
                  </Button>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  {PLAYBOOK_FILES.map((name) => (
                    <div key={name} className="rounded-xl border border-ink/[0.06] bg-white/55 p-3">
                      <div className="flex items-center gap-2">
                        {name.endsWith(".json") ? <FileJson size={13} className="text-[#718a70]" /> : <FileText size={13} className="text-[#7b8fa8]" />}
                        <p className="font-mono text-[10px] font-bold text-ink/70">{name}</p>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[9.5px] leading-relaxed text-muted">
                        {(files[name] || "Generated in the channel workspace.").slice(0, 220)}
                      </p>
                    </div>
                  ))}
                </div>
                <p className="text-[10px] leading-relaxed text-muted/70">
                  The files are editable later from My Channels → Playbook. Applying an edit asks whether it applies to
                  new productions only, selected existing productions, or all future productions.
                </p>
              </>
            )}
          </div>
        ) : null}

        {step === 4 ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="eyebrow">Format templates</p>
                <p className="mt-1 text-[11px] leading-relaxed text-muted">
                  Each selected format has a meaningful, editable template with its pipeline, beats, style and
                  publishing defaults.
                </p>
              </div>
              <Button size="sm" variant="secondary" loading={busy === "templates"} icon={<RefreshCw size={12} />} onClick={() => void regenerateTemplates()}>
                Regenerate
              </Button>
            </div>
            {templates.length === 0 ? (
              <EmptyState compact icon={<Layers size={18} />} title="No templates yet" message="Generate the playbook first, then create a template for each selected format." />
            ) : (
              <div className="space-y-2">
                {templates.map((template) => (
                  <div key={template.id} className="rounded-2xl border border-ink/[0.06] bg-white/55 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <p className="text-[12px] font-bold">{template.name}</p>
                        <p className="mt-0.5 text-[10px] text-muted">
                          {template.format_key} · v{template.version} · {template.source === "provider" ? "AI-assisted" : "local"}
                        </p>
                      </div>
                      <Badge tone={template.active ? "sage" : "neutral"}>{template.active ? "Active" : "Superseded"}</Badge>
                    </div>
                    <div className="mt-2 grid gap-1.5 text-[10px] leading-relaxed text-muted sm:grid-cols-3">
                      <span>Target: {String((template.data as Record<string, unknown>)?.target_duration_seconds || "—")}s</span>
                      <span>Scenes: {String((template.data as Record<string, unknown>)?.scene_count || "—")}</span>
                      <span>Platforms: {String(((template.data as Record<string, unknown>)?.platforms as string[] | undefined)?.join(", ") || "—")}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : null}

        {step === 5 ? (
          <div className="space-y-4">
            <Card className="p-4">
              <p className="eyebrow">Optional social connections</p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted">
                Connections are never required to create a channel. YouTube uploads use official Google OAuth;
                Instagram uses an isolated, verified browser profile. Nothing publishes without an explicit mapping.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  icon={<ExternalLink size={13} />}
                  onClick={() => {
                    if (channel) void onManageConnections(channel);
                  }}
                  disabled={!channel}
                >
                  Manage connections
                </Button>
                <Button variant="ghost" onClick={() => setStep(6)}>
                  Skip for now
                </Button>
              </div>
            </Card>
            <div className="rounded-xl bg-powder/30 px-3 py-2.5 text-[10.5px] leading-relaxed text-[#5b7088]">
              <ShieldCheck size={13} className="mr-1 inline" />
              Credentials, cookies and OAuth tokens stay in Windows Credential Manager or the isolated browser profile.
              Katha stores only destination metadata.
            </div>
          </div>
        ) : null}

        {step === 6 ? (
          <div className="space-y-4">
            {previewLoading ? (
              <div className="space-y-2">
                <div className="skeleton h-20 rounded-2xl" />
                <div className="skeleton h-32 rounded-2xl" />
              </div>
            ) : preview ? (
              <>
                <Card className="p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="eyebrow">Ready to create</p>
                      <h3 className="display mt-1 text-[22px]">{String(preview.channel.name || identity.name)}</h3>
                      <p className="mt-1 text-[11px] text-muted">
                        {String(preview.channel.category || identity.category)} · {String(preview.channel.language || identity.language)} ·{" "}
                        {preview.templates.length} template(s) · {preview.destinations.length} destination(s)
                      </p>
                    </div>
                    <Badge tone="sage" dot>
                      {String(preview.channel.onboarding_status || "draft").replace(/_/g, " ")}
                    </Badge>
                  </div>
                  <div className="mt-3 grid gap-2 sm:grid-cols-3">
                    <div className="rounded-xl bg-white/60 p-3">
                      <p className="text-[9px] font-bold uppercase tracking-[0.1em] text-muted/70">Playbook</p>
                      <p className="mt-1 text-[12px] font-bold">v{preview.playbook?.version || playbook?.version || 1}</p>
                    </div>
                    <div className="rounded-xl bg-white/60 p-3">
                      <p className="text-[9px] font-bold uppercase tracking-[0.1em] text-muted/70">Default format</p>
                      <p className="mt-1 text-[12px] font-bold">{formatLabel(preview.defaults.format_key)}</p>
                    </div>
                    <div className="rounded-xl bg-white/60 p-3">
                      <p className="text-[9px] font-bold uppercase tracking-[0.1em] text-muted/70">Formats</p>
                      <p className="mt-1 text-[12px] font-bold">
                        {((preview.channel.content_formats as string[] | undefined) || identity.content_formats)
                          .map(formatLabel)
                          .join(", ")}
                      </p>
                    </div>
                  </div>
                </Card>
                {preview.warnings.filter(Boolean).length ? (
                  <div className="space-y-1 rounded-xl bg-peach/35 px-3 py-2.5 text-[10.5px] leading-relaxed text-[#8a5f48]">
                    {preview.warnings.filter(Boolean).map((warning) => (
                      <p key={warning}>• {warning}</p>
                    ))}
                  </div>
                ) : null}
                <div className="rounded-xl bg-white/55 p-3">
                  <p className="eyebrow">Default output preview</p>
                  <div className="mt-2 grid gap-2 text-[10.5px] leading-relaxed text-muted sm:grid-cols-2">
                    <p><strong className="text-ink/70">Voice:</strong> {String(preview.defaults.voice?.narrator_voice || identity.narrator_voice || "Local narrator")}</p>
                    <p><strong className="text-ink/70">Music:</strong> {String(preview.defaults.music?.preferences || identity.music_preferences || "Set in music direction")}</p>
                    <p><strong className="text-ink/70">Aspect:</strong> {String((preview.defaults.format as Record<string, unknown>)?.aspect_ratio || formatDefinition(preview.defaults.format_key)?.aspect || "—")}</p>
                    <p><strong className="text-ink/70">Duration:</strong> {String((preview.defaults.format as Record<string, unknown>)?.target_duration_seconds || "—")}s</p>
                  </div>
                </div>
                <p className="text-[10px] leading-relaxed text-muted/70">
                  Finishing onboarding prepares the channel workspace, default style and missing templates. It does not
                  create or rewrite any production.
                </p>
              </>
            ) : (
              <EmptyState compact icon={<AlertTriangle size={18} />} title="Preview unavailable" message={error || "The preview could not be loaded. You can still finish onboarding."} />
            )}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ scope dialog */

type Scope = "new_only" | "selected" | "all_future";

export function ScopeDialog({
  open,
  title,
  description,
  projects,
  busy,
  confirmLabel = "Apply with this scope",
  onClose,
  onConfirm,
}: {
  open: boolean;
  title: string;
  description: string;
  projects: ProjectSummary[];
  busy: boolean;
  confirmLabel?: string;
  onClose: () => void;
  onConfirm: (scope: Scope, projectIds: number[]) => Promise<void> | void;
}) {
  const [scope, setScope] = useState<Scope>("new_only");
  const [selected, setSelected] = useState<number[]>([]);
  const [confirm, setConfirm] = useState(false);

  useEffect(() => {
    if (!open) return;
    setScope("new_only");
    setSelected([]);
    setConfirm(false);
  }, [open]);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button
            loading={busy}
            disabled={!confirm || (scope === "selected" && selected.length === 0)}
            onClick={() => void onConfirm(scope, selected)}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <div className="rounded-xl bg-peach/30 px-3 py-2.5 text-[10.5px] leading-relaxed text-[#8a5f48]">
          Playbook edits never silently rewrite existing scripts, assets or renders. Choose exactly where the new
          defaults apply.
        </div>
        {[
          { value: "new_only" as Scope, label: "New productions only", note: "The safest default. Existing projects keep their current playbook." },
          { value: "selected" as Scope, label: "Selected existing productions", note: "Mark the chosen projects to use this playbook for future work. Their current scripts and renders are untouched." },
          { value: "all_future" as Scope, label: "All future productions", note: "Every new production in this channel uses this playbook. Existing projects are untouched." },
        ].map((option) => (
          <label
            key={option.value}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition",
              scope === option.value ? "border-sage/60 bg-sage/15" : "border-ink/[0.07] bg-white/45 hover:bg-white/70",
            )}
          >
            <input
              type="radio"
              name="playbook-scope"
              checked={scope === option.value}
              onChange={() => setScope(option.value)}
              className="mt-0.5"
            />
            <span>
              <span className="block text-[11.5px] font-bold">{option.label}</span>
              <span className="mt-0.5 block text-[10px] leading-relaxed text-muted">{option.note}</span>
            </span>
          </label>
        ))}
        {scope === "selected" ? (
          <div className="max-h-[180px] space-y-1 overflow-y-auto rounded-xl border border-ink/[0.06] bg-white/45 p-2">
            {projects.length === 0 ? (
              <p className="px-2 py-3 text-[10.5px] text-muted">This channel has no existing productions.</p>
            ) : (
              projects.map((project) => (
                <label key={project.id} className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-white/70">
                  <input
                    type="checkbox"
                    checked={selected.includes(project.id)}
                    onChange={(event) =>
                      setSelected((current) =>
                        event.target.checked ? [...current, project.id] : current.filter((id) => id !== project.id),
                      )
                    }
                  />
                  <span className="min-w-0 flex-1 truncate text-[10.5px]">{project.title}</span>
                  <Badge tone="neutral">{project.status}</Badge>
                </label>
              ))
            )}
          </div>
        ) : null}
        <label className="flex cursor-pointer items-start gap-2 rounded-xl bg-white/55 px-3 py-2 text-[10px] leading-relaxed text-muted">
          <input type="checkbox" checked={confirm} onChange={(event) => setConfirm(event.target.checked)} className="mt-0.5" />
          I understand that existing scripts, assets and renders will not be rewritten by this playbook edit.
        </label>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ references modal */

function ReferenceModal({
  open,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: { urls: string[]; paths: string[]; notes: string; analyse: boolean }) => Promise<void> | void;
}) {
  const [urls, setUrls] = useState("");
  const [notes, setNotes] = useState("");
  const [paths, setPaths] = useState<string[]>([]);
  const [analyse, setAnalyse] = useState(true);

  useEffect(() => {
    if (!open) return;
    setUrls("");
    setNotes("");
    setPaths([]);
    setAnalyse(true);
  }, [open]);

  const pick = async () => {
    const picked = await bridge.pickFiles("Choose reference files", [
      "mp4",
      "mov",
      "mkv",
      "webm",
      "png",
      "jpg",
      "jpeg",
      "webp",
      "pdf",
      "txt",
      "md",
      "mp3",
      "wav",
      "m4a",
    ]);
    if (picked.length) setPaths((current) => Array.from(new Set([...current, ...picked])));
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add references"
      description="Links, files and notes inform high-level creative signals only."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button
            loading={busy}
            icon={<Plus size={13} />}
            onClick={() =>
              void onSubmit({
                urls: urls.split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
                paths,
                notes,
                analyse,
              })
            }
          >
            Save references
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Reference links" hint="One URL per line.">
          <Textarea value={urls} onChange={(event) => setUrls(event.target.value)} placeholder={"https://www.youtube.com/watch?v=…"} />
        </Field>
        <Field label="Notes">
          <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="What should the analysis learn from these references?" />
        </Field>
        <div>
          <Button variant="secondary" icon={<Upload size={13} />} onClick={() => void pick()}>
            Add files
          </Button>
          {paths.length ? (
            <div className="mt-2 space-y-1">
              {paths.map((path) => (
                <div key={path} className="flex items-center gap-2 rounded-lg bg-white/55 px-2.5 py-1.5">
                  <FileText size={12} className="shrink-0 text-ink/35" />
                  <span className="min-w-0 flex-1 truncate font-mono text-[9.5px] text-ink/60">{path}</span>
                  <button type="button" onClick={() => setPaths((current) => current.filter((item) => item !== path))} className="text-[9px] font-bold text-muted hover:text-ink">
                    Remove
                  </button>
                </div>
              ))}
            </div>
          ) : null}
        </div>
        <div className="flex items-center justify-between gap-3 rounded-xl bg-white/60 px-3 py-2.5">
          <div>
            <p className="text-[11px] font-bold">Analyse after saving</p>
            <p className="text-[10px] leading-relaxed text-muted">Runs the configured analysis providers, with local fallbacks.</p>
          </div>
          <Toggle checked={analyse} onChange={setAnalyse} label="Analyse references" />
        </div>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ playbook panel */

export function ChannelPlaybookPanel({
  channel,
  onChanged,
}: {
  channel: Channel;
  onChanged: () => Promise<void>;
}) {
  const toast = useToast();
  const [refreshKey, setRefreshKey] = useState(0);
  const [activeFile, setActiveFile] = useState("CHANNEL_PROFILE.json");
  const [fileDraft, setFileDraft] = useState("");
  const [fileDirty, setFileDirty] = useState(false);
  const [dataDraft, setDataDraft] = useState("");
  const [dataOpen, setDataOpen] = useState(false);
  const [identityOpen, setIdentityOpen] = useState(false);
  const [addRefOpen, setAddRefOpen] = useState(false);
  const [templateEdit, setTemplateEdit] = useState<ContentTemplate | null>(null);
  const [regenOpen, setRegenOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState<
    | { kind: "files"; file: string; content: string }
    | { kind: "data"; data: Record<string, unknown> }
    | { kind: "identity"; identity: IdentityDraft; regenerate: boolean; reanalyse: boolean }
    | null
  >(null);

  const onboarding = useFetch<OnboardingState>(
    () => api(`/channels/${channel.id}/onboarding`),
    [channel.id, refreshKey],
  );
  const detail = useFetch<ChannelPlaybookDetail>(
    () => api(`/channels/${channel.id}/playbook`),
    [channel.id, refreshKey],
  );
  const references = useFetch<ChannelReferencePayload>(
    () => api(`/channels/${channel.id}/references`),
    [channel.id, refreshKey],
  );
  const defaults = useFetch<ProductionDefaults>(
    () => api(`/channels/${channel.id}/production-defaults`),
    [channel.id, refreshKey],
  );

  const files = detail.data?.files || {};
  const playbook = detail.data?.playbook || onboarding.data?.playbook || null;
  const templates = onboarding.data?.templates || channel.templates || [];
  const projects = channel.projects || [];

  useEffect(() => {
    if (!Object.keys(files).length) {
      setFileDraft("");
      return;
    }
    const selected = files[activeFile] ?? files[Object.keys(files)[0]] ?? "";
    setFileDraft(selected);
    setFileDirty(false);
  }, [detail.data, activeFile]);

  const refreshAll = async () => {
    setRefreshKey((value) => value + 1);
    await Promise.all([onboarding.reload(true), detail.reload(true), references.reload(true), defaults.reload(true)]);
    await onChanged();
  };

  const saveFile = () => {
    if (!playbook) return;
    setPending({ kind: "files", file: activeFile, content: fileDraft });
  };

  const openDataEditor = () => {
    if (!playbook) return;
    setDataDraft(JSON.stringify(playbook.data || {}, null, 2));
    setDataOpen(true);
  };

  const saveData = () => {
    try {
      const parsed = JSON.parse(dataDraft) as Record<string, unknown>;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("The playbook data must be a JSON object.");
      setDataOpen(false);
      setPending({ kind: "data", data: parsed });
    } catch (err) {
      toast.error("Invalid JSON", errorMessage(err));
    }
  };

  const applyPending = async (scope: Scope, projectIds: number[]) => {
    if (!pending) return;
    setBusy("scope");
    setError("");
    try {
      if (pending.kind === "files") {
        await api(`/channels/${channel.id}/playbook`, {
          method: "PATCH",
          json: { files: { [pending.file]: pending.content }, scope, project_ids: projectIds, confirm: true },
          timeout: 180_000,
        });
        toast.success("Playbook file saved", "The scope was recorded. Existing scripts and renders were not rewritten.");
      } else if (pending.kind === "data") {
        await api(`/channels/${channel.id}/playbook`, {
          method: "PATCH",
          json: { data: pending.data, scope, project_ids: projectIds, confirm: true },
          timeout: 180_000,
        });
        toast.success("Structured playbook saved", "Future productions use the updated defaults.");
      } else {
        await api(`/channels/${channel.id}`, {
          method: "PATCH",
          json: {
            ...pending.identity,
            preferred_formats: pending.identity.content_formats.map(formatLabel),
          },
          timeout: 180_000,
        });
        if (pending.reanalyse && (references.data?.references.length || 0) > 0) {
          const started = await api<{ analysis_id: number }>(`/channels/${channel.id}/references/analyze`, {
            method: "POST",
            json: { objective: pending.identity.content_purpose },
            timeout: 180_000,
          });
          await waitForAnalysis(started.analysis_id);
        }
        if (pending.regenerate) {
          await api(`/channels/${channel.id}/playbook/generate`, { method: "POST", json: { use_ai: true }, timeout: 300_000 });
          await api(`/channels/${channel.id}/templates/generate`, {
            method: "POST",
            json: { formats: pending.identity.content_formats, regenerate: true },
            timeout: 180_000,
          });
          await api(`/channels/${channel.id}/playbook`, {
            method: "PATCH",
            json: { scope, project_ids: projectIds, confirm: true },
          });
        }
        toast.success("Channel identity updated", pending.regenerate ? "A new playbook and templates were generated." : "The channel settings were saved.");
      }
      setPending(null);
      setIdentityOpen(false);
      await refreshAll();
    } catch (err) {
      setError(errorMessage(err));
      toast.error("Could not apply the change", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const addReferences = async (payload: { urls: string[]; paths: string[]; notes: string; analyse: boolean }) => {
    setBusy("references");
    setError("");
    try {
      await api(`/channels/${channel.id}/references`, {
        method: "POST",
        json: { urls: payload.urls, paths: payload.paths, notes: payload.notes },
        timeout: 180_000,
      });
      if (payload.analyse) {
        const started = await api<{ analysis_id: number }>(`/channels/${channel.id}/references/analyze`, {
          method: "POST",
          json: { notes: payload.notes, objective: channel.content_purpose },
          timeout: 180_000,
        });
        const result = await waitForAnalysis(started.analysis_id);
        if (result.status === "timeout") toast.info("Analysis is still running", "Refresh later, then regenerate the playbook.");
        else if (result.status === "failed") toast.error("Reference analysis failed", "Check the reference and retry.");
        else toast.success("References analysed", "Regenerate the playbook to include the new signals.");
      }
      setAddRefOpen(false);
      await refreshAll();
    } catch (err) {
      setError(errorMessage(err));
      toast.error("Could not add references", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const analyseReferences = async () => {
    if (!references.data?.references.length) {
      toast.error("No references", "Add at least one reference first.");
      return;
    }
    setBusy("analyse");
    setError("");
    try {
      const started = await api<{ analysis_id: number }>(`/channels/${channel.id}/references/analyze`, {
        method: "POST",
        json: { objective: channel.content_purpose },
        timeout: 180_000,
      });
      const result = await waitForAnalysis(started.analysis_id);
      if (result.status === "timeout") toast.info("Analysis is still running", "Refresh later, then regenerate the playbook.");
      else if (result.status === "failed") toast.error("Reference analysis failed", "Check the references and retry.");
      else toast.success("References analysed", "Regenerate the playbook to include the new signals.");
      await refreshAll();
    } catch (err) {
      setError(errorMessage(err));
      toast.error("Could not analyse references", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const removeReference = async (reference: ChannelReference) => {
    if (!window.confirm(`Remove “${reference.name}” from this channel's references?`)) return;
    setBusy("reference-delete");
    try {
      await api(`/channels/${channel.id}/references/${reference.id}?confirm=true`, { method: "DELETE" });
      await refreshAll();
      toast.success("Reference removed");
    } catch (err) {
      toast.error("Could not remove the reference", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const regeneratePlaybook = async () => {
    setBusy("regenerate");
    setError("");
    try {
      await api(`/channels/${channel.id}/playbook/generate`, { method: "POST", json: { use_ai: true }, timeout: 300_000 });
      await api(`/channels/${channel.id}/templates/generate`, {
        method: "POST",
        json: { formats: channel.content_formats || [], regenerate: true },
        timeout: 180_000,
      });
      setRegenOpen(false);
      await refreshAll();
      toast.success("Playbook regenerated", "A new version and fresh templates were written. Existing productions were not rewritten.");
    } catch (err) {
      setError(errorMessage(err));
      toast.error("Could not regenerate the playbook", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const regenerateTemplates = async () => {
    if (!window.confirm("Regenerate active templates for every selected format? Existing productions and renders are not rewritten.")) return;
    setBusy("templates");
    try {
      await api(`/channels/${channel.id}/templates/generate`, {
        method: "POST",
        json: { formats: channel.content_formats || [], regenerate: true },
        timeout: 180_000,
      });
      await refreshAll();
      toast.success("Templates regenerated");
    } catch (err) {
      toast.error("Could not regenerate templates", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const saveTemplate = async (template: ContentTemplate, name: string, data: Record<string, unknown>) => {
    setBusy("template");
    try {
      await api(`/channels/${channel.id}/templates/${template.id}`, { method: "PATCH", json: { name, data } });
      setTemplateEdit(null);
      await refreshAll();
      toast.success("Template saved");
    } catch (err) {
      toast.error("Could not save the template", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const finishOnboarding = async () => {
    setBusy("finish");
    setError("");
    try {
      await api(`/channels/${channel.id}/onboarding/finalize`, { method: "POST", timeout: 180_000 });
      await refreshAll();
      toast.success("Onboarding complete", "The channel workspace, default style and templates are ready.");
    } catch (err) {
      setError(errorMessage(err));
      toast.error("Could not finish onboarding", errorMessage(err));
    } finally {
      setBusy("");
    }
  };

  const activeTemplateProjects = projects;

  return (
    <div className="space-y-4">
      {error ? (
        <div className="flex items-start gap-2 rounded-xl bg-rose/25 px-3 py-2.5 text-[11px] leading-relaxed text-[#8f555b]">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      <Card className="p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="eyebrow">Onboarding</p>
            <p className="mt-1 text-[11.5px] leading-relaxed text-muted">
              Status: <strong className="text-ink/70">{(onboarding.data?.status || channel.onboarding_status || "draft").replace(/_/g, " ")}</strong>
              {playbook ? ` · playbook v${playbook.version}` : " · no playbook yet"}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="secondary" icon={<Pencil size={12} />} onClick={() => setIdentityOpen(true)}>
              Edit identity
            </Button>
            <Button
              size="sm"
              variant="secondary"
              loading={busy === "regenerate"}
              icon={<RefreshCw size={12} />}
              onClick={() => setRegenOpen(true)}
              disabled={!playbook}
            >
              Regenerate playbook
            </Button>
            <Button
              size="sm"
              loading={busy === "finish"}
              icon={<Rocket size={12} />}
              onClick={() => void finishOnboarding()}
              disabled={!playbook || onboarding.data?.status === "ready"}
            >
              {onboarding.data?.status === "ready" ? "Onboarding complete" : "Finish onboarding"}
            </Button>
          </div>
        </div>
        <div className="mt-3 grid gap-1.5 sm:grid-cols-2">
          {(onboarding.data?.steps || []).map((step) => (
            <div key={step.key} className={cn("flex items-center gap-2 rounded-lg px-2.5 py-1.5", step.done ? "bg-sage/15" : "bg-white/55")}>
              {step.done ? <CheckCircle2 size={12} className="shrink-0 text-moss" /> : <Clock3 size={12} className="shrink-0 text-muted/50" />}
              <span className="min-w-0 flex-1 truncate text-[10.5px] font-semibold">{step.label}</span>
              <span className="shrink-0 text-[9px] text-muted/60">{step.detail || (step.done ? "Done" : "Pending")}</span>
            </div>
          ))}
        </div>
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="eyebrow">References</p>
            <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
              Analysis informs abstract qualities only. Reanalyse after adding new references, then regenerate the
              playbook.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="secondary" loading={busy === "analyse"} icon={<Wand2 size={12} />} onClick={() => void analyseReferences()}>
              Reanalyse
            </Button>
            <Button size="sm" icon={<Plus size={12} />} onClick={() => setAddRefOpen(true)}>
              Add
            </Button>
          </div>
        </div>
        <div className="mt-3 space-y-1.5">
          {(references.data?.references || []).length === 0 ? (
            <EmptyState compact icon={<Link2 size={18} />} title="No channel references" message="Add links, files or notes to ground the playbook in real creative direction." />
          ) : (
            references.data?.references.map((reference) => (
              <div key={reference.id} className="flex items-start gap-2 rounded-xl border border-ink/[0.06] bg-white/50 px-3 py-2">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[10.5px] font-bold">{reference.name}</p>
                  <p className="mt-0.5 truncate text-[9px] text-muted/70">
                    {reference.source_type}
                    {reference.source_url ? ` · ${reference.source_url}` : ""}
                    {reference.path ? ` · ${reference.path}` : ""}
                  </p>
                  {reference.error ? <p className="mt-0.5 text-[9px] text-[#a95f66]">{reference.error}</p> : null}
                </div>
                <Badge tone={reference.status === "analysed" ? "sage" : reference.status === "failed" ? "rose" : "peach"}>
                  {reference.status}
                </Badge>
                <IconButton label="Remove reference" onClick={() => void removeReference(reference)} disabled={busy === "reference-delete"}>
                  <Trash2 size={13} />
                </IconButton>
              </div>
            ))
          )}
        </div>
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="eyebrow">Playbook files</p>
            <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
              Nine editable source files. Raw edits and structured JSON both require an explicit scope before saving.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="secondary" icon={<FileJson size={12} />} onClick={openDataEditor} disabled={!playbook}>
              Edit JSON
            </Button>
            <Button size="sm" loading={busy === "scope"} icon={<Check size={12} />} onClick={saveFile} disabled={!playbook || !fileDirty}>
              Save file
            </Button>
          </div>
        </div>
        {!playbook ? (
          <EmptyState compact icon={<BookOpen size={18} />} title="No playbook yet" message="Use Edit identity or the onboarding wizard to generate the first playbook." />
        ) : (
          <>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {PLAYBOOK_FILES.map((name) => (
                <button
                  key={name}
                  type="button"
                  onClick={() => setActiveFile(name)}
                  className={cn(
                    "rounded-full border px-2.5 py-1 text-[9.5px] font-semibold transition",
                    activeFile === name ? "border-ink/15 bg-white text-ink shadow-sm" : "border-ink/10 bg-white/40 text-muted hover:bg-white/70",
                  )}
                >
                  {name}
                </button>
              ))}
            </div>
            <Textarea
              value={fileDraft}
              onChange={(event) => {
                setFileDraft(event.target.value);
                setFileDirty(event.target.value !== (files[activeFile] || ""));
              }}
              className="mt-2 min-h-[260px] font-mono text-[10px] leading-relaxed"
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[9.5px] text-muted/70">
              <span>
                {files[activeFile] ? `${files[activeFile].split("\n").length} lines` : "No content"} ·{" "}
                {playbook.files_path ? <span className="font-mono">{playbook.files_path}</span> : "Workspace path pending"}
              </span>
              <button
                type="button"
                onClick={async () => {
                  if (playbook.files_path) {
                    const result = await bridge.openPath(playbook.files_path);
                    if (!result.ok) toast.error("Could not open the playbook folder", result.error);
                  }
                }}
                className="inline-flex items-center gap-1 font-semibold hover:text-ink"
              >
                <FolderOpen size={11} /> Open folder
              </button>
            </div>
            {playbook.limitations.length ? (
              <div className="mt-3 rounded-xl bg-peach/30 px-3 py-2 text-[9.5px] leading-relaxed text-[#8a5f48]">
                {playbook.limitations.map((item) => (
                  <p key={item}>• {item}</p>
                ))}
              </div>
            ) : null}
            <p className="mt-2 text-[9px] text-muted/60">
              Version history: {(detail.data?.versions || []).slice(0, 4).map((version) => `v${version.version}`).join(", ") || "—"}
            </p>
          </>
        )}
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="eyebrow">Templates</p>
            <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
              Every selected format has a meaningful template with beats, pipeline, voice, music and publishing defaults.
            </p>
          </div>
          <Button size="sm" variant="secondary" loading={busy === "templates"} icon={<RefreshCw size={12} />} onClick={() => void regenerateTemplates()}>
            Regenerate
          </Button>
        </div>
        <div className="mt-3 space-y-2">
          {templates.length === 0 ? (
            <EmptyState compact icon={<Layers size={18} />} title="No templates" message="Regenerate the playbook to create templates for the selected formats." />
          ) : (
            templates.map((template) => (
              <div key={template.id} className="rounded-xl border border-ink/[0.06] bg-white/50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-[11px] font-bold">{template.name}</p>
                    <p className="mt-0.5 text-[9.5px] text-muted">
                      {template.format_key} · v{template.version} · {template.source}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge tone={template.active ? "sage" : "neutral"}>{template.active ? "Active" : "Superseded"}</Badge>
                    <Button size="sm" variant="ghost" icon={<Pencil size={11} />} onClick={() => setTemplateEdit(template)}>
                      Edit
                    </Button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="eyebrow">Default output preview</p>
            <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
              What a new production inherits from this channel. Per-production overrides do not mutate this playbook.
            </p>
          </div>
          <Button size="sm" variant="secondary" icon={<RefreshCw size={12} />} onClick={() => void defaults.reload()}>
            Refresh
          </Button>
        </div>
        {defaults.data ? (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {[
              { label: "Default format", value: formatLabel(defaults.data.format_key) },
              { label: "Aspect", value: String((defaults.data.format as Record<string, unknown>)?.aspect_ratio || "—") },
              { label: "Target duration", value: `${String((defaults.data.format as Record<string, unknown>)?.target_duration_seconds || "—")}s` },
              { label: "Scenes", value: String((defaults.data.format as Record<string, unknown>)?.scene_count || "—") },
              { label: "Narrator", value: String(defaults.data.voice?.narrator_voice || "—") },
              { label: "Music", value: String(defaults.data.music?.preferences || "—") },
              { label: "Playbook", value: defaults.data.playbook_id ? `v${defaults.data.playbook_version}` : "Not generated" },
              { label: "Template", value: defaults.data.template_id ? `v${defaults.data.template_version}` : "Not generated" },
            ].map((item) => (
              <div key={item.label} className="rounded-xl bg-white/60 px-3 py-2">
                <p className="text-[9px] font-bold uppercase tracking-[0.1em] text-muted/70">{item.label}</p>
                <p className="mt-0.5 truncate text-[11px] font-semibold">{item.value}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-3 text-[10.5px] text-muted">Loading defaults…</p>
        )}
      </Card>

      <ReferenceModal open={addRefOpen} busy={busy === "references"} onClose={() => setAddRefOpen(false)} onSubmit={addReferences} />

      <IdentityEditModal
        open={identityOpen}
        channel={channel}
        busy={busy === "scope"}
        onClose={() => setIdentityOpen(false)}
        onApply={(nextIdentity, regenerate, reanalyse) => {
          if (regenerate) {
            setPending({ kind: "identity", identity: nextIdentity, regenerate, reanalyse });
            setIdentityOpen(false);
          } else {
            void (async () => {
              setBusy("scope");
              try {
                await api(`/channels/${channel.id}`, {
                  method: "PATCH",
                  json: { ...nextIdentity, preferred_formats: nextIdentity.content_formats.map(formatLabel) },
                });
                if (reanalyse && (references.data?.references.length || 0) > 0) {
                  const started = await api<{ analysis_id: number }>(`/channels/${channel.id}/references/analyze`, {
                    method: "POST",
                    json: { objective: nextIdentity.content_purpose },
                  });
                  await waitForAnalysis(started.analysis_id);
                }
                setIdentityOpen(false);
                await refreshAll();
                toast.success("Channel identity updated");
              } catch (err) {
                toast.error("Could not update the channel", errorMessage(err));
              } finally {
                setBusy("");
              }
            })();
          }
        }}
      />

      <TemplateEditModal
        template={templateEdit}
        busy={busy === "template"}
        onClose={() => setTemplateEdit(null)}
        onSave={saveTemplate}
      />

      <ScopeDialog
        open={Boolean(pending)}
        title={pending?.kind === "identity" ? "Apply identity changes" : "Apply playbook edit"}
        description={
          pending?.kind === "identity"
            ? "Choose where the regenerated playbook applies. Existing scripts, assets and renders are not rewritten."
            : "Choose where this playbook edit applies. Existing scripts, assets and renders are not rewritten."
        }
        projects={activeTemplateProjects}
        busy={busy === "scope"}
        onClose={() => setPending(null)}
        onConfirm={applyPending}
      />

      <Modal
        open={regenOpen}
        onClose={() => setRegenOpen(false)}
        title="Regenerate the playbook"
        description="A new version is written from the current identity and reference analysis."
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRegenOpen(false)} disabled={busy === "regenerate"}>
              Cancel
            </Button>
            <Button loading={busy === "regenerate"} icon={<RefreshCw size={13} />} onClick={() => void regeneratePlaybook()}>
              Regenerate
            </Button>
          </>
        }
      >
        <div className="space-y-2 text-[11px] leading-relaxed text-muted">
          <p>This creates a new playbook version and regenerates templates for the selected formats.</p>
          <p className="rounded-xl bg-peach/30 px-3 py-2 text-[10.5px] text-[#8a5f48]">
            Existing scripts, assets and renders are not rewritten. New productions use the new defaults.
          </p>
        </div>
      </Modal>

      <Modal
        open={dataOpen}
        onClose={() => setDataOpen(false)}
        title="Edit structured playbook JSON"
        description="This is the structured source used by new productions. Invalid JSON is rejected."
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDataOpen(false)}>
              Cancel
            </Button>
            <Button icon={<Check size={13} />} onClick={saveData}>
              Save with scope
            </Button>
          </>
        }
      >
        <Textarea
          value={dataDraft}
          onChange={(event) => setDataDraft(event.target.value)}
          className="min-h-[420px] font-mono text-[10px] leading-relaxed"
        />
      </Modal>
    </div>
  );
}

/* ------------------------------------------------------------------ identity edit modal */

function IdentityEditModal({
  open,
  channel,
  busy,
  onClose,
  onApply,
}: {
  open: boolean;
  channel: Channel;
  busy: boolean;
  onClose: () => void;
  onApply: (identity: IdentityDraft, regenerate: boolean, reanalyse: boolean) => void;
}) {
  const toast = useToast();
  const [identity, setIdentity] = useState<IdentityDraft>(() => identityFromChannel(channel));
  const [description, setDescription] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [regenerate, setRegenerate] = useState(true);
  const [reanalyse, setReanalyse] = useState(false);
  const [limitations, setLimitations] = useState<string[]>([]);

  useEffect(() => {
    if (!open) return;
    setIdentity(identityFromChannel(channel));
    setDescription("");
    setRegenerate(true);
    setReanalyse(false);
    setLimitations([]);
  }, [open, channel]);

  const extract = async () => {
    if (!description.trim()) {
      toast.error("Describe the change", "Write what should change in your own words.");
      return;
    }
    setExtracting(true);
    try {
      const result = await api<ExtractResult>("/channels/onboarding/extract", {
        method: "POST",
        json: { text: description, use_ai: true },
        timeout: 180_000,
      });
      setIdentity((current) => identityFromExtract(result, current));
      setLimitations(result.limitations || []);
      toast.success("Changes extracted", "Review and edit every field before applying.");
    } catch (err) {
      toast.error("Could not extract the changes", errorMessage(err));
    } finally {
      setExtracting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Edit channel identity"
      description="Change the identity, visual direction, audio direction and formats. Applying a regenerated playbook asks for an explicit scope."
      size="xl"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button loading={busy} icon={<Check size={13} />} onClick={() => onApply(identity, regenerate, reanalyse)}>
            Apply identity
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Card className="border-lavender/50 bg-lavender/10 p-4">
          <p className="eyebrow">Describe the change</p>
          <Textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Make the visual style more painterly, switch the narrator to a warmer voice, add 9:16 reels and keep the pacing slower."
            className="mt-2 min-h-[80px]"
          />
          <Button className="mt-2" size="sm" variant="secondary" loading={extracting} icon={<Wand2 size={13} />} onClick={() => void extract()}>
            Extract changes
          </Button>
          {limitations.length ? (
            <ul className="mt-2 list-disc pl-4 text-[9.5px] leading-relaxed text-muted">
              {limitations.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          ) : null}
        </Card>
        <div>
          <p className="eyebrow mb-2">Editable identity</p>
          <IdentityFields value={identity} onChange={setIdentity} compact />
        </div>
        <div>
          <p className="eyebrow mb-2">Formats</p>
          <div className="flex flex-wrap gap-1.5">
            {CONTENT_FORMATS.map((format) => {
              const active = identity.content_formats.includes(format.key);
              return (
                <button
                  key={format.key}
                  type="button"
                  onClick={() =>
                    setIdentity((current) => ({
                      ...current,
                      content_formats: active
                        ? current.content_formats.filter((key) => key !== format.key)
                        : [...current.content_formats, format.key],
                    }))
                  }
                  className={cn(
                    "rounded-full border px-3 py-1.5 text-[10.5px] font-semibold transition",
                    active ? "border-ink/15 bg-white text-ink shadow-sm" : "border-ink/10 bg-white/40 text-muted hover:bg-white/70",
                  )}
                >
                  {format.label}
                </button>
              );
            })}
          </div>
        </div>
        <div className="space-y-2 rounded-xl bg-white/60 p-3">
          <div className="flex items-center justify-between gap-3">
            <div>
              <p className="text-[11px] font-bold">Regenerate playbook and templates</p>
              <p className="text-[10px] leading-relaxed text-muted">
                Recommended when identity, visual or audio direction changes. You will choose the scope next.
              </p>
            </div>
            <Toggle checked={regenerate} onChange={setRegenerate} label="Regenerate playbook" />
          </div>
          <div className="flex items-center justify-between gap-3 border-t border-ink/[0.05] pt-2">
            <div>
              <p className="text-[11px] font-bold">Reanalyse references first</p>
              <p className="text-[10px] leading-relaxed text-muted">
                Runs reference analysis before the new playbook is generated. This can take a minute.
              </p>
            </div>
            <Toggle checked={reanalyse} onChange={setReanalyse} label="Reanalyse references" />
          </div>
        </div>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ template edit modal */

function TemplateEditModal({
  template,
  busy,
  onClose,
  onSave,
}: {
  template: ContentTemplate | null;
  busy: boolean;
  onClose: () => void;
  onSave: (template: ContentTemplate, name: string, data: Record<string, unknown>) => Promise<void> | void;
}) {
  const [name, setName] = useState("");
  const [draft, setDraft] = useState("");
  const toast = useToast();

  useEffect(() => {
    if (!template) return;
    setName(template.name);
    setDraft(JSON.stringify(template.data || {}, null, 2));
  }, [template]);

  const save = () => {
    if (!template) return;
    try {
      const parsed = JSON.parse(draft) as Record<string, unknown>;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Template data must be a JSON object.");
      void onSave(template, name.trim() || template.name, parsed);
    } catch (err) {
      toast.error("Invalid template JSON", errorMessage(err));
    }
  };

  return (
    <Modal
      open={Boolean(template)}
      onClose={onClose}
      title={template ? `Edit ${template.name}` : "Edit template"}
      description="Editable template data for this format. Existing productions are not rewritten."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button loading={busy} icon={<Check size={13} />} onClick={save}>
            Save template
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Template name">
          <Input value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Template data (JSON)">
          <Textarea value={draft} onChange={(event) => setDraft(event.target.value)} className="min-h-[380px] font-mono text-[10px] leading-relaxed" />
        </Field>
      </div>
    </Modal>
  );
}
