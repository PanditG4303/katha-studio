import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  AudioLines,
  Check,
  CheckCircle2,
  Clapperboard,
  FileText,
  Film,
  Image,
  Link2,
  Loader2,
  Paperclip,
  Plus,
  RefreshCw,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { api, uploadFiles } from "@/lib/api";
import { useFetch } from "@/lib/useFetch";
import { useAppStore } from "@/store/AppStore";
import type { ChannelStyle, CreativeBrief, Job, ReferenceAnalysis } from "@/lib/types";
import { MusicPicker } from "@/components/MusicPicker";
import { cn, errorMessage } from "@/lib/utils";
import { PageHeader } from "@/components/AppShell";
import { ProviderModelPicker } from "@/components/shared";
import {
  Badge,
  Button,
  Card,
  Field,
  Input,
  Progress,
  Select,
  Textarea,
  Toggle,
} from "@/components/ui";
import { useToast } from "@/components/Toast";

const FORMATS = [
  {
    id: "standalone",
    label: "One standalone video",
    note: "A single complete piece with its own beginning, middle and end.",
  },
  {
    id: "long_form",
    label: "One long video",
    note: "One continuous story and narration, built for a longer watch.",
  },
  {
    id: "long_story_parts",
    label: "Long story in parts",
    note: "A complete long story told across episodes with clean part boundaries.",
  },
  {
    id: "independent_shorts",
    label: "Independent shorts",
    note: "Several standalone short stories, each with a hook and payoff.",
  },
  {
    id: "long_form_plus_shorts",
    label: "Long video + shorts",
    note: "One long master plus coherent shorts taken from real scene and narration boundaries.",
  },
] as const;

type FormatId = (typeof FORMATS)[number]["id"];

interface AssetRef {
  id: number;
  name: string;
  kind: string;
}

export function CreateContentPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { channels, providers, selectedChannelId, setSelectedChannelId, dataVersion, bumpData } = useAppStore();
  const [channelId, setChannelId] = useState<number | null>(selectedChannelId || channels[0]?.id || null);
  const [styleId, setStyleId] = useState<number | null>(null);
  const [assets, setAssets] = useState<AssetRef[]>([]);
  const [urls, setUrls] = useState<string[]>([]);
  const [urlInput, setUrlInput] = useState("");
  const [notes, setNotes] = useState("");
  const [objective, setObjective] = useState("");
  const [name, setName] = useState("");
  const [demo, setDemo] = useState(false);
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [uploading, setUploading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<ReferenceAnalysis | null>(null);
  const [analysisError, setAnalysisError] = useState("");
  const [brief, setBrief] = useState<CreativeBrief>({});
  const [format, setFormat] = useState<FormatId>("long_form_plus_shorts");
  const [shortsCount, setShortsCount] = useState(4);
  const [planJob, setPlanJob] = useState<Job | null>(null);
  const [scriptJob, setScriptJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!channelId && channels.length) setChannelId(channels[0].id);
  }, [channels, channelId]);

  useEffect(() => {
    if (provider) return;
    const candidates = providers.filter((item) => ["zen", "openrouter", "anthropic"].includes(item.provider));
    const first = candidates.find((item) => item.credential_status === "configured") || candidates[0];
    if (first) setProvider(first.provider);
  }, [providers, provider]);

  useEffect(() => {
    if (selectedChannelId) setChannelId(selectedChannelId);
  }, [selectedChannelId]);

  const styles = useFetch<{ styles: ChannelStyle[] }>(
    () => api(`/channels/${channelId}/styles`),
    [channelId, dataVersion],
    { immediate: Boolean(channelId) },
  );

  useEffect(() => {
    const list = styles.data?.styles || [];
    if (!list.length) {
      setStyleId(null);
      return;
    }
    if (!styleId || !list.some((style) => style.id === styleId)) {
      setStyleId((list.find((style) => style.is_default) || list[0]).id);
    }
  }, [styles.data, styleId]);

  const channel = channels.find((item) => item.id === channelId);
  const style = styles.data?.styles.find((item) => item.id === styleId) || null;
  const aiReady = providers.some(
    (provider) =>
      ["zen", "openrouter", "anthropic"].includes(provider.provider) &&
      provider.credential_status === "configured",
  );

  useEffect(() => {
    if (!analysis || !["queued", "running"].includes(analysis.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const fresh = await api<ReferenceAnalysis>(`/references/${analysis.id}`);
        setAnalysis(fresh);
        if (["completed", "partial"].includes(fresh.status)) {
          window.clearInterval(timer);
          setAnalyzing(false);
          setBrief(fresh.brief || {});
          setName(fresh.name || name);
          toast.success(
            fresh.status === "partial" ? "Reference analysed with gaps" : "Reference analysed",
            fresh.status === "partial"
              ? "Some parts could not be read. Review the completeness report before planning."
              : "The creative brief is ready to edit.",
          );
        } else if (fresh.status === "failed") {
          window.clearInterval(timer);
          setAnalyzing(false);
          setAnalysisError(fresh.error || "The reference could not be analysed.");
          toast.error("Analysis failed", fresh.error || "Upload the file directly or add more notes.");
        }
      } catch {
        // Keep polling while the local service works.
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [analysis?.id, analysis?.status]);

  useEffect(() => {
    if (!planJob || !["queued", "running"].includes(planJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const fresh = await api<Job>(`/system/jobs/${planJob.id}`);
        setPlanJob(fresh);
        if (fresh.status === "completed") {
          window.clearInterval(timer);
          bumpData();
          toast.success("Production plan ready", "The project workspace is ready for the script.");
          navigate(`/production?project=${analysis?.project_id}&tab=overview`);
        } else if (fresh.status === "failed") {
          window.clearInterval(timer);
          toast.error("Planning failed", fresh.error || "Review the job error and try again.");
        }
      } catch {
        // Keep polling.
      }
    }, 1800);
    return () => window.clearInterval(timer);
  }, [planJob?.id, planJob?.status]);

  useEffect(() => {
    if (!scriptJob || !["queued", "running"].includes(scriptJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const fresh = await api<Job>(`/system/jobs/${scriptJob.id}`);
        setScriptJob(fresh);
        if (fresh.status === "completed") {
          window.clearInterval(timer);
          bumpData();
          toast.success("Script ready", "Review every scene before generating voice.");
          navigate(`/production?project=${analysis?.project_id}&tab=script`);
        } else if (fresh.status === "failed") {
          window.clearInterval(timer);
          toast.error("Script generation failed", fresh.error || "Review the job error and try again.");
        }
      } catch {
        // Keep polling.
      }
    }, 1800);
    return () => window.clearInterval(timer);
  }, [scriptJob?.id, scriptJob?.status]);

  const attachFiles = async (files: FileList | null) => {
    if (!files?.length || !channelId) return;
    setUploading(true);
    try {
      const result = await uploadFiles(Array.from(files), channelId);
      setAssets((current) => [
        ...current,
        ...result.assets.map((asset) => ({ id: asset.id, name: asset.name, kind: asset.kind })),
      ]);
      toast.success("Reference attached", "The local copy is stored in this channel's assets.");
    } catch (error) {
      toast.error("Upload failed", errorMessage(error));
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const addUrl = () => {
    const value = urlInput.trim();
    if (!value) return;
    try {
      const parsed = new URL(value);
      if (!["http:", "https:"].includes(parsed.protocol)) throw new Error("Only http and https links are supported.");
    } catch {
      toast.error("Check the link", "Paste a full public http or https URL.");
      return;
    }
    setUrls((current) => [...current, value]);
    setUrlInput("");
  };

  const startAnalysis = async () => {
    if (!channelId) return;
    if (!assets.length && !urls.length && !notes.trim() && !objective.trim()) {
      toast.error("Add a reference first", "Upload a file, paste a public link, or write a note or objective.");
      return;
    }
    setAnalyzing(true);
    setAnalysisError("");
    setAnalysis(null);
    try {
      const result = await api<{ analysis: ReferenceAnalysis; project_id: number }>("/references/analyze", {
        method: "POST",
        json: {
          channel_id: channelId,
          style_id: styleId,
          asset_ids: assets.map((asset) => asset.id),
          urls,
          notes,
          objective,
          name: name.trim() || "New story",
          demo,
          provider: provider || undefined,
          model: model || undefined,
        },
      });
      setAnalysis(result.analysis);
      toast.info("Analysing the reference", "Katha is reading the real file and audio, not pretending a link was opened.");
    } catch (error) {
      setAnalyzing(false);
      setAnalysisError(errorMessage(error));
      toast.error("Could not start the analysis", errorMessage(error));
    }
  };

  const retryAnalysis = async () => {
    if (!analysis) return;
    setAnalyzing(true);
    setAnalysisError("");
    try {
      const result = await api<{ analysis: ReferenceAnalysis }>(`/references/${analysis.id}/retry`, { method: "POST" });
      setAnalysis(result.analysis);
    } catch (error) {
      setAnalyzing(false);
      toast.error("Could not retry", errorMessage(error));
    }
  };

  const saveBrief = async () => {
    if (!analysis) return false;
    setBusy(true);
    try {
      const updated = await api<ReferenceAnalysis>(`/references/${analysis.id}/brief`, {
        method: "PATCH",
        json: brief,
      });
      setAnalysis(updated);
      if (analysis.project_id) {
        await api(`/projects/${analysis.project_id}`, {
          method: "PATCH",
          json: { plan_format: format, brief: updated.brief },
        });
      }
      toast.success("Brief saved", "This brief is now the source of truth for the script and style prompts.");
      return true;
    } catch (error) {
      toast.error("Could not save the brief", errorMessage(error));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const createPlan = async () => {
    if (!analysis?.project_id) return;
    const saved = await saveBrief();
    if (!saved) return;
    setBusy(true);
    try {
      const result = await api<{ job: Job }>("/production/plan", {
        method: "POST",
        json: {
          project_id: analysis.project_id,
          format,
          shorts_count: shortsCount,
          demo,
          provider: provider || undefined,
          model: model || undefined,
        },
      });
      setPlanJob(result.job);
      toast.info("Planning production", "The project plan is being written in the background.");
    } catch (error) {
      toast.error("Could not start planning", errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const generateScript = async () => {
    if (!analysis?.project_id) return;
    const saved = await saveBrief();
    if (!saved) return;
    setBusy(true);
    try {
      const result = await api<{ job: Job }>("/production/script", {
        method: "POST",
        json: {
          project_id: analysis.project_id,
          format,
          shorts_count: shortsCount,
          demo,
          provider: provider || undefined,
          model: model || undefined,
        },
      });
      setScriptJob(result.job);
      toast.info("Writing the script", "You will review every scene before voice generation.");
    } catch (error) {
      toast.error("Could not start the script", errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const completeness = analysis?.completeness || {};
  const failedItems = analysis?.failed_items || [];
  const metadata = (analysis?.metadata || {}) as Record<string, unknown>;

  const briefFields: Array<{ key: keyof CreativeBrief; label: string; multiline?: boolean; placeholder?: string }> = useMemo(
    () => [
      { key: "title", label: "Working title" },
      { key: "logline", label: "Logline", multiline: true, placeholder: "One or two sentences that capture the original story." },
      { key: "audience", label: "Audience" },
      { key: "tone", label: "Tone" },
      { key: "visual_direction", label: "Visual direction", multiline: true },
      { key: "audio_direction", label: "Audio direction", multiline: true },
      { key: "must_keep", label: "Must keep", multiline: true, placeholder: "One idea per line" },
      { key: "must_avoid", label: "Must avoid", multiline: true, placeholder: "One idea per line" },
      { key: "notes", label: "Notes", multiline: true },
    ],
    [],
  );

  const updateBrief = (key: keyof CreativeBrief, value: string) => {
    if (key === "must_keep" || key === "must_avoid") {
      setBrief((current) => ({ ...current, [key]: value.split("\n").map((line) => line.trim()).filter(Boolean) }));
      return;
    }
    setBrief((current) => ({ ...current, [key]: value }));
  };

  return (
    <div className="animate-float-in">
      <PageHeader
        eyebrow="Reference-first creation"
        title="Create"
        description="Choose the channel and style, bring what you have, and let Katha analyse only what it can really read. Then shape an original story from an editable brief."
        actions={
          <Button variant="secondary" icon={<Film size={14} />} onClick={() => navigate("/production")}>
            Production workspace
          </Button>
        }
      />

      {!channels.length ? (
        <Card className="p-8 text-center">
          <p className="text-[14px] font-bold">Create a channel first</p>
          <p className="mx-auto mt-1 max-w-md text-[12px] leading-relaxed text-muted">
            A channel holds the style, voice and destinations for this story. It takes a minute and stays on this computer.
          </p>
          <Button className="mt-4" onClick={() => navigate("/channels")}>Go to My Channels</Button>
        </Card>
      ) : (
        <div className="space-y-5">
          <Card className="p-5">
            <div className="grid gap-4 lg:grid-cols-[1fr_1fr_auto]">
              <Field label="Channel" hint={channel ? `${channel.niche || channel.category} · ${channel.language}` : undefined}>
                <Select
                  value={channelId ? String(channelId) : ""}
                  onChange={(event) => {
                    const id = Number(event.target.value) || null;
                    setChannelId(id);
                    setSelectedChannelId(id);
                    setStyleId(null);
                    setAnalysis(null);
                  }}
                >
                  {channels.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Content style" hint={style ? style.description || `${style.aspect_ratio} · ${style.resolution}` : "Styles are permanent visual workspaces."}>
                <Select value={styleId ? String(styleId) : ""} onChange={(event) => setStyleId(Number(event.target.value) || null)}>
                  {(styles.data?.styles || []).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                      {item.is_default ? " · default" : ""}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="flex items-end">
                <Button variant="secondary" onClick={() => navigate("/channels")}>
                  Manage styles
                </Button>
              </div>
            </div>
            <div className="mt-4 border-t border-ink/[0.06] pt-4">
              <ProviderModelPicker
                provider={provider}
                model={model}
                onProviderChange={setProvider}
                onModelChange={setModel}
                compact
              />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Badge tone={aiReady ? "sage" : "peach"} dot>
                {aiReady ? "Vision / text provider connected" : "No AI provider connected"}
              </Badge>
              {style ? (
                <>
                  <Badge tone="neutral">{style.aspect_ratio}</Badge>
                  <Badge tone="neutral">{style.resolution}</Badge>
                  <Badge tone="neutral">{style.fps} fps</Badge>
                </>
              ) : null}
              {!aiReady ? (
                <span className="text-[10.5px] text-muted">
                  Local frame, colour and audio analysis still runs; connect a provider in Settings for creative interpretation.
                </span>
              ) : null}
            </div>
          </Card>

          <div className="grid gap-5 xl:grid-cols-[1.05fr_0.95fr]">
            <Card className="p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="eyebrow">Step 1 · Reference</p>
                  <h2 className="display mt-1 text-[21px]">Bring what you have</h2>
                  <p className="mt-1 text-[11.5px] leading-relaxed text-muted">
                    Video, audio, images, PDFs, a public YouTube or Instagram link, or a written note. Private and
                    login-protected links cannot be read; Katha will ask for an upload instead of pretending.
                  </p>
                </div>
                <Badge tone="lavender">{assets.length + urls.length} source(s)</Badge>
              </div>

              <div
                className="mt-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-ink/15 bg-white/40 px-5 py-7 text-center transition hover:bg-white/70"
                onClick={() => fileInput.current?.click()}
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault();
                  void attachFiles(event.dataTransfer.files);
                }}
              >
                <input
                  ref={fileInput}
                  type="file"
                  multiple
                  accept="video/*,audio/*,image/*,.pdf"
                  className="hidden"
                  onChange={(event) => void attachFiles(event.target.files)}
                />
                {uploading ? <Loader2 size={20} className="animate-spin text-muted" /> : <Upload size={20} className="text-muted/60" />}
                <p className="mt-2 text-[12px] font-bold">{uploading ? "Uploading…" : "Drop files or choose from this computer"}</p>
                <p className="mt-0.5 text-[10.5px] text-muted">MP4, MOV, MP3, WAV, JPG, PNG, PDF · multiple files welcome</p>
              </div>

              {assets.length ? (
                <div className="mt-3 space-y-1.5">
                  {assets.map((asset) => (
                    <div key={asset.id} className="flex items-center gap-2 rounded-lg bg-white/60 px-2.5 py-2">
                      <Paperclip size={12} className="text-muted/60" />
                      <span className="min-w-0 flex-1 truncate text-[11px] font-semibold">{asset.name}</span>
                      <Badge tone="neutral">{asset.kind}</Badge>
                      <button
                        type="button"
                        onClick={() => setAssets((current) => current.filter((item) => item.id !== asset.id))}
                        className="rounded p-1 text-muted hover:bg-ink/5"
                        aria-label={`Remove ${asset.name}`}
                      >
                        <X size={12} />
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}

              <div className="mt-4">
                <Field label="Public reference links" hint="YouTube, Instagram and other public URLs. Inaccessible links are reported honestly after analysis.">
                  <div className="flex gap-2">
                    <Input
                      value={urlInput}
                      onChange={(event) => setUrlInput(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.preventDefault();
                          addUrl();
                        }
                      }}
                      placeholder="https://www.youtube.com/watch?v=…"
                    />
                    <Button variant="secondary" icon={<Link2 size={13} />} onClick={addUrl}>
                      Add
                    </Button>
                  </div>
                </Field>
                {urls.length ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {urls.map((url) => (
                      <span key={url} className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-lavender/50 px-2.5 py-1 text-[10px] font-semibold text-[#71618c]">
                        <span className="max-w-[240px] truncate">{url}</span>
                        <button type="button" onClick={() => setUrls((current) => current.filter((item) => item !== url))} aria-label="Remove link">
                          <X size={10} />
                        </button>
                      </span>
                    ))}
                  </div>
                ) : null}
              </div>

              <div className="mt-4 grid gap-3">
                <Field label="What should this story achieve?">
                  <Textarea
                    value={objective}
                    onChange={(event) => setObjective(event.target.value)}
                    placeholder="Example: a warm 6-minute story about a child waiting for the first monsoon rain, made for families."
                    className="min-h-[70px]"
                  />
                </Field>
                <Field label="Notes, optional script or things to keep" hint="Katha treats these as creative direction, not as text to copy.">
                  <Textarea
                    value={notes}
                    onChange={(event) => setNotes(event.target.value)}
                    placeholder="Pacing, emotions, a scene you love, a line you want to keep, or a rough script."
                    className="min-h-[90px]"
                  />
                </Field>
                <Field label="Working name">
                  <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="The First Rain" />
                </Field>
                <div className="flex items-center justify-between rounded-xl bg-white/50 px-3 py-2.5">
                  <div>
                    <p className="text-[11px] font-bold">Demo mode</p>
                    <p className="text-[10px] text-muted">Clearly labelled fictional material. Not researched fact.</p>
                  </div>
                  <Toggle checked={demo} onChange={setDemo} label="Demo mode" />
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2">
                <Button loading={analyzing} icon={<Sparkles size={14} />} onClick={() => void startAnalysis()}>
                  {analyzing ? "Analysing reference…" : "Analyse & build brief"}
                </Button>
                {analysis ? (
                  <Button variant="secondary" icon={<RefreshCw size={13} />} onClick={() => void retryAnalysis()} disabled={analyzing}>
                    Retry analysis
                  </Button>
                ) : null}
              </div>
              {analysis && ["queued", "running"].includes(analysis.status) ? (
                <div className="mt-3 rounded-xl bg-sage/25 px-3 py-2.5">
                  <div className="flex items-center justify-between">
                    <p className="text-[10.5px] font-bold text-[#50694f]">Reading the real file, frames and audio…</p>
                    <span className="text-[10px] font-bold text-[#50694f]">{Math.round(analysis.progress)}%</span>
                  </div>
                  <Progress value={analysis.progress} className="mt-1.5" />
                </div>
              ) : null}
              {analysisError ? (
                <p className="mt-3 rounded-xl bg-rose/25 px-3 py-2 text-[10.5px] leading-relaxed text-[#8f555b]">{analysisError}</p>
              ) : null}
            </Card>

            <Card className="p-5">
              <p className="eyebrow">Step 2 · Creative brief</p>
              <h2 className="display mt-1 text-[21px]">Make it yours</h2>
              {!analysis || !["completed", "partial"].includes(analysis.status) ? (
                <div className="mt-6 rounded-2xl border border-dashed border-ink/10 bg-white/35 px-5 py-10 text-center">
                  <FileText size={24} className="mx-auto text-ink/20" />
                  <p className="mt-3 text-[12px] font-bold">The brief appears here</p>
                  <p className="mx-auto mt-1 max-w-xs text-[11px] leading-relaxed text-muted">
                    After analysis you can edit every field. The brief is saved to the project and used by script and
                    production prompts.
                  </p>
                </div>
              ) : (
                <>
                  <div className="mt-3 flex flex-wrap items-center gap-1.5">
                    <Badge tone={analysis.status === "partial" ? "peach" : "sage"} dot>
                      {analysis.status === "partial" ? "Partial analysis" : "Analysis complete"}
                    </Badge>
                    <Badge tone="neutral">{analysis.provider || "local analysis"}</Badge>
                    {analysis.model ? <Badge tone="neutral">{analysis.model}</Badge> : null}
                  </div>
                  {failedItems.length ? (
                    <div className="mt-3 rounded-xl bg-peach/40 px-3 py-2 text-[10.5px] leading-relaxed text-[#8a5f48]">
                      <p className="font-bold">Not everything could be read</p>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4">
                        {failedItems.slice(0, 4).map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                      <p className="mt-1">Upload the private or unsupported file directly to include it.</p>
                    </div>
                  ) : null}
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {Object.entries(completeness).slice(0, 4).map(([key, value]) => (
                      <div key={key} className="rounded-lg bg-white/55 px-2.5 py-1.5">
                        <p className="text-[8.5px] font-bold uppercase tracking-[0.1em] text-muted/60">{key.replace(/_/g, " ")}</p>
                        <p className="truncate text-[10px] font-semibold">{String(value)}</p>
                      </div>
                    ))}
                  </div>
                  {metadata.duration ? (
                    <p className="mt-2 text-[10px] text-muted">
                      Media: {String(metadata.width || "?")}×{String(metadata.height || "?")} ·{" "}
                      {Math.round(Number(metadata.duration) || 0)}s · {String(metadata.codec || "unknown codec")}
                    </p>
                  ) : null}
                  {analysis.transcript ? (
                    <details className="mt-3 rounded-xl bg-white/50 px-3 py-2">
                      <summary className="cursor-pointer text-[10.5px] font-bold text-ink/70">Transcript excerpt</summary>
                      <p className="mt-1.5 max-h-28 overflow-y-auto whitespace-pre-wrap text-[10.5px] leading-relaxed text-muted">
                        {analysis.transcript.slice(0, 1600)}
                      </p>
                    </details>
                  ) : null}

                  <div className="mt-4 grid gap-3">
                    {briefFields.map((field) => (
                      <Field key={field.key} label={field.label}>
                        {field.multiline ? (
                          <Textarea
                            value={
                              Array.isArray(brief[field.key])
                                ? (brief[field.key] as string[]).join("\n")
                                : String(brief[field.key] ?? "")
                            }
                            onChange={(event) => updateBrief(field.key, event.target.value)}
                            placeholder={field.placeholder}
                            className="min-h-[64px]"
                          />
                        ) : (
                          <Input
                            value={String(brief[field.key] ?? "")}
                            onChange={(event) => updateBrief(field.key, event.target.value)}
                            placeholder={field.placeholder}
                          />
                        )}
                      </Field>
                    ))}
                  </div>
                </>
              )}
            </Card>
          </div>

          {analysis && ["completed", "partial"].includes(analysis.status) ? (
            <Card className="p-5">
              <p className="eyebrow">Step 3 · Format & production</p>
              <div className="mt-1 flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 className="display text-[21px]">Choose what this becomes</h2>
                  <p className="mt-1 max-w-2xl text-[11.5px] leading-relaxed text-muted">
                    The AI can recommend a format, but you decide. Long-form keeps one complete script and continuous
                    narration; shorts are planned from real sentence, scene and audio boundaries.
                  </p>
                </div>
                <Badge tone="lavender">AI suggests: long video + shorts</Badge>
              </div>
              <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                {FORMATS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setFormat(item.id)}
                    className={cn(
                      "rounded-xl border p-3.5 text-left transition",
                      format === item.id ? "border-ink/15 bg-white shadow-sm" : "border-ink/[0.06] bg-white/40 hover:bg-white/70",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[12px] font-bold">{item.label}</p>
                      {format === item.id ? <CheckCircle2 size={15} className="text-moss" /> : null}
                    </div>
                    <p className="mt-1 text-[10.5px] leading-relaxed text-muted">{item.note}</p>
                  </button>
                ))}
              </div>
              {format === "long_form_plus_shorts" || format === "independent_shorts" ? (
                <div className="mt-3 flex items-center gap-3">
                  <span className="text-[11px] font-semibold text-muted">Shorts to plan</span>
                  <Select value={String(shortsCount)} onChange={(event) => setShortsCount(Number(event.target.value))} className="w-24">
                    {[2, 3, 4, 5, 6, 8].map((count) => (
                      <option key={count} value={count}>{count}</option>
                    ))}
                  </Select>
                </div>
              ) : null}
              <div className="mt-4 flex flex-wrap gap-2">
                <Button loading={busy} icon={<Sparkles size={14} />} onClick={() => void createPlan()}>
                  Save brief & plan production
                </Button>
                <Button variant="secondary" loading={busy} icon={<FileText size={14} />} onClick={() => void generateScript()}>
                  Save brief & write script
                </Button>
                <Button variant="ghost" onClick={() => navigate(`/production?project=${analysis.project_id}`)}>
                  Open project <ArrowRight size={13} />
                </Button>
              </div>
              {planJob && ["queued", "running"].includes(planJob.status) ? (
                <div className="mt-3 rounded-xl bg-sage/25 px-3 py-2.5">
                  <div className="flex items-center justify-between">
                    <p className="text-[10.5px] font-bold text-[#50694f]">{planJob.message || "Planning…"}</p>
                    <span className="text-[10px] font-bold text-[#50694f]">{Math.round(planJob.progress)}%</span>
                  </div>
                  <Progress value={planJob.progress} className="mt-1.5" />
                </div>
              ) : null}
              {scriptJob && ["queued", "running"].includes(scriptJob.status) ? (
                <div className="mt-2 rounded-xl bg-lavender/35 px-3 py-2.5">
                  <div className="flex items-center justify-between">
                    <p className="text-[10.5px] font-bold text-[#71618c]">{scriptJob.message || "Writing…"}</p>
                    <span className="text-[10px] font-bold text-[#71618c]">{Math.round(scriptJob.progress)}%</span>
                  </div>
                  <Progress value={scriptJob.progress} className="mt-1.5" tone="slate" />
                </div>
              ) : null}
            </Card>
          ) : null}

          {analysis && ["completed", "partial"].includes(analysis.status) ? (
            <Card className="p-5">
              <p className="eyebrow">Music for this production</p>
              <h2 className="display mt-1 text-[21px]">Choose music per destination</h2>
              <p className="mt-1 max-w-2xl text-[11.5px] leading-relaxed text-muted">
                A track chosen for the local render is not reused for YouTube or Instagram. Online results come only
                from official APIs, and native platform catalogues stay inside their own apps.
              </p>
              <div className="mt-4">
                <MusicPicker channelId={channelId} projectId={analysis.project_id} destination="local" />
              </div>
            </Card>
          ) : null}
        </div>
      )}
    </div>
  );
}
