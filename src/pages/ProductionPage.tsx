import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  AudioLines,
  Check,
  CheckCircle2,
  Clapperboard,
  Clock3,
  ExternalLink,
  Feather,
  Film,
  FolderOpen,
  Layers,
  Loader2,
  Mic2,
  Play,
  Plus,
  RefreshCw,
  Scissors,
  Search,
  Send,
  Sparkles,
  Wand2,
} from "lucide-react";
import { api, bridge } from "@/lib/api";
import { useFetch } from "@/lib/useFetch";
import { useAppStore } from "@/store/AppStore";
import type {
  Channel,
  ChannelConnection,
  Episode,
  Job,
  ProductionStage,
  Project,
  ProjectSummary,
  ShortClip,
  VoiceProviderOptions,
} from "@/lib/types";
import { cn, errorMessage, formatDuration, relativeTime, statusLabel } from "@/lib/utils";
import { PageHeader } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  Field,
  Input,
  Progress,
  Select,
  StatusBadge,
  Tabs,
  Textarea,
} from "@/components/ui";
import { useToast } from "@/components/Toast";
import { MusicPicker } from "@/components/MusicPicker";

type ProductionTab = "overview" | "script" | "voice" | "music" | "animation" | "videos" | "publishing";

interface WorkspaceData {
  project: ProjectSummary;
  style: {
    id: number;
    name: string;
    slug: string;
    workspace_path: string;
    output_path: string;
    visual_guide: string;
    character_bible: string;
    animation_conventions: string;
    audio_guide: string;
    aspect_ratio: string;
    resolution: string;
    fps: number;
    render_settings: Record<string, unknown>;
  } | null;
  channel: { id: number; name: string; slug: string } | null;
  stages: ProductionStage[];
  shorts: ShortClip[];
  videos: Array<{
    id: number;
    title: string;
    video_type: string;
    approval_status: string;
    production_status: string;
    final_video_path: string;
    thumbnail_path: string;
    duration: number;
    width: number;
    height: number;
    subtitle_path: string;
  }>;
}

interface EnginesData {
  ffmpeg: { ready?: boolean; ffmpeg?: string; ffprobe?: string; error?: string };
  remotion_available: boolean;
  engines: Array<{ id: string; label: string; available: boolean; note: string }>;
}

const STAGE_ORDER = [
  "REFERENCE_ANALYSIS",
  "CONTENT_PLANNING",
  "SCRIPT_GENERATION",
  "SCRIPT_REVIEW",
  "VOICE_GENERATION",
  "AUDIO_ASSEMBLY",
  "SUBTITLE_GENERATION",
  "ANIMATION_PLANNING",
  "ANIMATION_EXECUTION",
  "VIDEO_RENDERING",
  "VIDEO_VALIDATION",
  "VIDEO_IMPORT",
  "METADATA_GENERATION",
  "AWAITING_APPROVAL",
  "PUBLISHING",
  "SCHEDULED",
  "PUBLISHED",
];

export function ProductionPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { channels, selectedChannelId, setSelectedChannelId, dataVersion, bumpData } = useAppStore();
  const [searchParams, setSearchParams] = useSearchParams();
  const projectParam = Number(searchParams.get("project")) || null;
  const [channelId, setChannelId] = useState<number | null>(selectedChannelId || channels[0]?.id || null);
  const [selectedId, setSelectedId] = useState<number | null>(projectParam);
  const [tab, setTab] = useState<ProductionTab>((searchParams.get("tab") as ProductionTab) || "overview");
  const [search, setSearch] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [expandedEpisode, setExpandedEpisode] = useState<number | null>(null);

  useEffect(() => {
    if (selectedChannelId) setChannelId(selectedChannelId);
  }, [selectedChannelId]);

  useEffect(() => {
    if (projectParam) {
      setSelectedId(projectParam);
      const projectChannel = channels.find((item) => item.id === selectedChannelId);
      if (projectChannel) setChannelId(projectChannel.id);
    }
  }, [projectParam]);

  const projects = useFetch<{ projects: ProjectSummary[] }>(
    () => api(`/projects?limit=200${channelId ? `&channel_id=${channelId}` : ""}`),
    [channelId, dataVersion],
  );

  const filteredProjects = useMemo(() => {
    const list = projects.data?.projects || [];
    if (!search.trim()) return list;
    return list.filter((project) =>
      `${project.title} ${project.status} ${project.style_name}`.toLowerCase().includes(search.toLowerCase()),
    );
  }, [projects.data, search]);

  useEffect(() => {
    const list = projects.data?.projects || [];
    if (!list.length) {
      if (selectedId) setSelectedId(null);
      return;
    }
    if (!selectedId || !list.some((project) => project.id === selectedId)) {
      setSelectedId(list[0].id);
    }
  }, [projects.data, selectedId]);

  const project = useFetch<Project>(
    () => api(`/projects/${selectedId}`),
    [selectedId, dataVersion],
    { immediate: Boolean(selectedId) },
  );
  const workspace = useFetch<WorkspaceData>(
    () => api(`/production/projects/${selectedId}/workspace`),
    [selectedId, dataVersion],
    { immediate: Boolean(selectedId) },
  );
  const engines = useFetch<EnginesData>(
    () => api(`/production/engines${workspace.data?.style ? `?style_id=${workspace.data.style.id}` : ""}`),
    [workspace.data?.style?.id, dataVersion],
    { immediate: Boolean(workspace.data?.style) },
  );
  const voice = useFetch<VoiceProviderOptions>(() => api("/voice/providers"), [dataVersion]);
  const channelDetail = useFetch<Channel>(
    () => api(`/channels/${channelId}`),
    [channelId, dataVersion],
    { immediate: Boolean(channelId) },
  );

  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const fresh = await api<Job>(`/system/jobs/${job.id}`);
        setJob(fresh);
        if (fresh.status === "completed") {
          window.clearInterval(timer);
          toast.success("Job finished", fresh.message || "The studio finished this step.");
          bumpData();
          void projects.reload(true);
          void project.reload(true);
          void workspace.reload(true);
        } else if (fresh.status === "failed") {
          window.clearInterval(timer);
          toast.error("Job failed", fresh.error || "Open the job log in Settings for the real error.");
          void workspace.reload(true);
        }
      } catch {
        // Keep polling; transient errors are expected while the local service works.
      }
    }, 1800);
    return () => window.clearInterval(timer);
  }, [job?.id, job?.status]);

  const submit = async (path: string, json: Record<string, unknown>, label: string) => {
    setBusy(true);
    try {
      const result = await api<{ job: Job }>(path, { method: "POST", json });
      setJob(result.job);
      toast.info(label, "This runs in the background. You can keep working.");
    } catch (error) {
      toast.error("Could not start the job", errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const openProject = (id: number, nextTab: ProductionTab = "overview") => {
    setSelectedId(id);
    setTab(nextTab);
    setSearchParams({ project: String(id), tab: nextTab });
  };

  const changeTab = (value: ProductionTab) => {
    setTab(value);
    setSearchParams((current) => {
      const next = new URLSearchParams(current);
      next.set("tab", value);
      return next;
    });
  };

  const openPath = async (path: string | null | undefined) => {
    if (!path) {
      toast.info("No folder yet", "Refresh the style workspace first.");
      return;
    }
    const result = await bridge.openPath(path);
    if (!result.ok) toast.error("Could not open the folder", result.error);
  };

  const stageMap = useMemo(() => {
    const map: Record<string, ProductionStage> = {};
    for (const stage of workspace.data?.stages || []) map[stage.stage] = stage;
    return map;
  }, [workspace.data]);

  const selectedProject = project.data || null;
  const style = workspace.data?.style || null;
  const episodes = selectedProject?.episodes || [];
  const scenes = episodes.flatMap((episode) => episode.scenes || []);
  const lines = scenes.flatMap((scene) => scene.dialogue || []);
  const readyLines = lines.filter((line) => line.audio_status === "ready").length;
  const approvedScript = Boolean(selectedProject?.approved_at);
  const voiceReady = lines.length > 0 && readyLines === lines.length;
  const shortCount = workspace.data?.shorts.length || 0;

  const connections = channelDetail.data?.connections || [];

  return (
    <div className="animate-float-in">
      <PageHeader
        eyebrow="The production room"
        title="Production"
        description="One workspace for the brief, script, voice, animation, rendered videos and publishing status. Everything is scoped to the selected channel and style."
        actions={
          <>
            <Button variant="secondary" icon={<Plus size={14} />} onClick={() => navigate("/create")}>
              New story
            </Button>
            <Button variant="secondary" icon={<Clapperboard size={14} />} onClick={() => navigate("/videos")}>
              Video library
            </Button>
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          <Select
            value={channelId ? String(channelId) : ""}
            onChange={(event) => {
              const id = Number(event.target.value) || null;
              setChannelId(id);
              setSelectedChannelId(id);
              setSelectedId(null);
              setSearchParams({});
            }}
            className="w-[220px]"
          >
            {channels.map((channel) => (
              <option key={channel.id} value={channel.id}>
                {channel.name}
              </option>
            ))}
          </Select>
          {workspace.data?.style ? (
            <Badge tone="lavender" dot>
              {workspace.data.style.name} · {workspace.data.style.aspect_ratio} · {workspace.data.style.resolution}
            </Badge>
          ) : null}
          {job && ["queued", "running"].includes(job.status) ? (
            <span className="flex items-center gap-2 text-[11px] font-semibold text-moss">
              <Loader2 size={12} className="animate-spin" /> {job.message || "Working"} · {Math.round(job.progress)}%
            </span>
          ) : null}
        </div>
      </PageHeader>

      <div className="grid gap-5 xl:grid-cols-[300px_1fr]">
        <div className="space-y-3">
          <Card className="p-3">
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted/50" />
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search stories..."
                className="pl-9"
              />
            </div>
            <div className="mt-3 max-h-[520px] space-y-1 overflow-y-auto pr-1">
              {projects.loading ? (
                <div className="space-y-2">
                  <div className="skeleton h-16" />
                  <div className="skeleton h-16" />
                  <div className="skeleton h-16" />
                </div>
              ) : filteredProjects.length === 0 ? (
                <EmptyState
                  compact
                  icon={<Feather size={18} />}
                  title="No stories yet"
                  message="Create a story from a reference, note or objective."
                  action={
                    <Button size="sm" onClick={() => navigate("/create")}>
                      Create
                    </Button>
                  }
                />
              ) : (
                filteredProjects.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => openProject(item.id)}
                    className={cn(
                      "w-full rounded-xl border p-3 text-left transition",
                      item.id === selectedId
                        ? "border-ink/10 bg-white shadow-sm"
                        : "border-transparent bg-white/35 hover:bg-white/70",
                    )}
                  >
                    <p className="truncate text-[12px] font-bold">{item.title}</p>
                    <p className="mt-0.5 truncate text-[10px] text-muted">
                      {item.style_name || "No style"} · {item.episode_count} part(s)
                    </p>
                    <div className="mt-2 flex items-center justify-between gap-2">
                      <StatusBadge status={item.status} />
                      <span className="text-[9px] font-semibold text-muted/60">{relativeTime(item.updated_at)}</span>
                    </div>
                  </button>
                ))
              )}
            </div>
          </Card>

          <Card className="p-4">
            <p className="eyebrow">Style workspace</p>
            {style ? (
              <>
                <p className="mt-2 text-[12px] font-bold">{style.name}</p>
                <p className="mt-1 line-clamp-3 text-[10.5px] leading-relaxed text-muted">
                  {style.visual_guide || "Add a visual guide in My Channels → Styles."}
                </p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  <Badge tone="neutral">{style.aspect_ratio}</Badge>
                  <Badge tone="neutral">{style.resolution}</Badge>
                  <Badge tone="neutral">{style.fps} fps</Badge>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  <Button size="sm" variant="secondary" icon={<FolderOpen size={12} />} onClick={() => openPath(style.workspace_path)}>
                    Style files
                  </Button>
                  <Button size="sm" variant="secondary" icon={<FolderOpen size={12} />} onClick={() => openPath(style.output_path)}>
                    Outputs
                  </Button>
                </div>
              </>
            ) : (
              <p className="mt-2 text-[11px] text-muted">Select a story to load its style workspace.</p>
            )}
          </Card>
        </div>

        <div className="min-w-0">
          {!selectedId || !selectedProject ? (
            <Card className="p-2">
              <EmptyState
                icon={<Film size={22} />}
                title="Choose a story"
                message="Pick a story on the left, or create one from a reference. The full production workspace opens here."
                action={
                  <Button onClick={() => navigate("/create")} icon={<Sparkles size={14} />}>
                    Create a story
                  </Button>
                }
              />
            </Card>
          ) : (
            <div className="space-y-4">
              <Card className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={selectedProject.status} />
                      {style ? <Badge tone="lavender">{style.name}</Badge> : null}
                      {selectedProject.is_demo ? <Badge tone="peach">Demo</Badge> : null}
                    </div>
                    <h2 className="display mt-2 text-[24px] leading-tight">{selectedProject.title}</h2>
                    <p className="mt-1 text-[11.5px] text-muted">
                      {selectedProject.channel_name} · {selectedProject.language} · {selectedProject.aspect_ratio}
                      {selectedProject.approved_at ? ` · script approved` : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="secondary" icon={<Feather size={13} />} onClick={() => navigate(`/scripts?project=${selectedProject.id}`)}>
                      Full script editor
                    </Button>
                    <Button size="sm" variant="secondary" icon={<AudioLines size={13} />} onClick={() => navigate(`/voice?project=${selectedProject.id}`)}>
                      Voice & music
                    </Button>
                  </div>
                </div>
                <div className="mt-4">
                  <Tabs
                    value={tab}
                    onChange={changeTab}
                    tabs={[
                      { id: "overview", label: "Overview" },
                      { id: "script", label: "Script", count: episodes.length },
                      { id: "voice", label: "Voice & Music", count: lines.length },
                      { id: "music", label: "Music" },
                      { id: "animation", label: "Animation", count: shortCount },
                      { id: "videos", label: "Videos", count: workspace.data?.videos.length || 0 },
                      { id: "publishing", label: "Publishing" },
                    ]}
                  />
                </div>
                {job && ["queued", "running"].includes(job.status) ? (
                  <div className="mt-4 rounded-xl bg-sage/25 px-3 py-2.5">
                    <div className="flex items-center justify-between gap-3">
                      <p className="truncate text-[11px] font-bold text-[#50694f]">{job.message || job.type}</p>
                      <span className="text-[10px] font-bold text-[#50694f]">{Math.round(job.progress)}%</span>
                    </div>
                    <Progress value={job.progress} className="mt-1.5" />
                  </div>
                ) : null}
                {job?.status === "failed" ? (
                  <div className="mt-4 rounded-xl bg-rose/25 px-3 py-2.5 text-[11px] leading-relaxed text-[#8f555b]">
                    <strong>Job failed:</strong> {job.error || "Open Settings → Diagnostics for the real error."}
                  </div>
                ) : null}
              </Card>

              {tab === "overview" ? (
                <OverviewTab
                  project={selectedProject}
                  stages={stageMap}
                  style={style}
                  onPlan={() => submit("/production/plan", { project_id: selectedProject.id, format: selectedProject.plan_format || "long_form_plus_shorts", shorts_count: 4 }, "Planning the production")}
                  onScript={() => submit("/production/script", { project_id: selectedProject.id }, "Writing the script")}
                  onScriptTab={() => changeTab("script")}
                  busy={busy}
                />
              ) : null}

              {tab === "script" ? (
                <ScriptTab
                  project={selectedProject}
                  expandedEpisode={expandedEpisode}
                  setExpandedEpisode={setExpandedEpisode}
                  onChanged={() => {
                    void project.reload(true);
                    void workspace.reload(true);
                  }}
                  onApprove={async () => {
                    setBusy(true);
                    try {
                      await api(`/projects/${selectedProject.id}/approve`, { method: "POST", json: { approved: true } });
                      toast.success("Script approved", "Voice generation can now run for every line.");
                      void project.reload(true);
                      void workspace.reload(true);
                      bumpData();
                    } catch (error) {
                      toast.error("Could not approve the script", errorMessage(error));
                    } finally {
                      setBusy(false);
                    }
                  }}
                  busy={busy}
                  approved={approvedScript}
                />
              ) : null}

              {tab === "voice" ? (
                <VoiceTab
                  lines={lines}
                  readyLines={readyLines}
                  voice={voice.data}
                  style={style}
                  busy={busy}
                  onGenerate={(provider, profileId) =>
                    submit(
                      "/voice/generate",
                      {
                        project_id: selectedProject.id,
                        provider,
                        voice_profile_id: profileId || null,
                        language: selectedProject.language,
                        overwrite: false,
                      },
                      "Generating narration",
                    )
                  }
                  onOpenStudio={() => navigate(`/voice?project=${selectedProject.id}`)}
                />
              ) : null}

              {tab === "music" ? (
                <Card className="p-5">
                  <p className="eyebrow">Music for this production</p>
                  <h2 className="display mt-1 text-[21px]">Destination-specific music</h2>
                  <p className="mt-1 max-w-2xl text-[11.5px] leading-relaxed text-muted">
                    Choose a local render track or prepare a native handoff for YouTube and Instagram. Existing
                    scripts, assets and renders are never rewritten by a music choice.
                  </p>
                  <div className="mt-4">
                    <MusicPicker
                      channelId={selectedProject.channel_id}
                      projectId={selectedProject.id}
                      destination="local"
                    />
                  </div>
                </Card>
              ) : null}

              {tab === "animation" ? (
                <AnimationTab
                  project={selectedProject}
                  engines={engines.data}
                  shorts={workspace.data?.shorts || []}
                  voiceReady={voiceReady}
                  approved={approvedScript}
                  style={style}
                  busy={busy}
                  onRender={() =>
                    submit(
                      "/production/render",
                      { project_id: selectedProject.id, engine: "auto", confirm: true },
                      "Rendering the video",
                    )
                  }
                  onPlanShorts={() =>
                    submit(
                      "/production/shorts/plan",
                      { project_id: selectedProject.id, count: 4 },
                      "Planning coherent shorts",
                    )
                  }
                  onRenderShort={(clipId) => submit(`/production/shorts/${clipId}/render`, {}, "Rendering the short")}
                  onRefresh={() => {
                    void workspace.reload(true);
                    void engines.reload(true);
                  }}
                />
              ) : null}

              {tab === "videos" ? (
                <VideosTab
                  videos={workspace.data?.videos || []}
                  onReview={(videoId) => navigate(`/publishing?tab=review&video=${videoId}`)}
                  onRefresh={() => void workspace.reload(true)}
                />
              ) : null}

              {tab === "publishing" ? (
                <PublishingTab
                  videos={workspace.data?.videos || []}
                  connections={connections}
                  onReview={(videoId) => navigate(`/publishing?tab=review&video=${videoId}`)}
                  onDestinations={() => navigate("/channels")}
                />
              ) : null}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function OverviewTab({
  project,
  stages,
  style,
  onPlan,
  onScript,
  onScriptTab,
  busy,
}: {
  project: Project;
  stages: Record<string, ProductionStage>;
  style: WorkspaceData["style"];
  onPlan: () => void;
  onScript: () => void;
  onScriptTab: () => void;
  busy: boolean;
}) {
  const brief = project.brief || {};
  return (
    <div className="grid gap-4 xl:grid-cols-[1.15fr_0.85fr]">
      <Card className="p-5">
        <CardHeader
          title="Production stages"
          subtitle="Real state, preserved errors and safe retries. Downstream stages stay blocked when an upstream stage fails."
          icon={<Layers size={16} />}
        />
        <div className="mt-4 space-y-1.5">
          {STAGE_ORDER.map((stageName) => {
            const stage = stages[stageName];
            return (
              <div
                key={stageName}
                className={cn(
                  "flex items-start gap-3 rounded-xl px-3 py-2",
                  stage?.status === "failed" ? "bg-rose/20" : stage?.status === "completed" ? "bg-sage/15" : "bg-white/40",
                )}
              >
                <span
                  className={cn(
                    "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[9px] font-bold",
                    stage?.status === "completed"
                      ? "bg-moss text-white"
                      : stage?.status === "running"
                        ? "bg-slateblue text-white"
                        : stage?.status === "failed"
                          ? "bg-[#b56c6c] text-white"
                          : "bg-ink/[0.06] text-muted",
                  )}
                >
                  {stage?.status === "completed" ? <Check size={11} /> : stage?.status === "running" ? <Loader2 size={11} className="animate-spin" /> : "·"}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-bold">{statusLabel(stageName)}</p>
                    <span className="text-[9px] font-semibold uppercase tracking-[0.08em] text-muted/60">
                      {stage?.status || "pending"}
                    </span>
                  </div>
                  {stage?.message ? <p className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-muted">{stage.message}</p> : null}
                  {stage?.error ? <p className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-[#8f555b]">{stage.error}</p> : null}
                  {stage && stage.status === "running" ? <Progress value={stage.progress} className="mt-1.5" /> : null}
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      <div className="space-y-4">
        <Card className="p-5">
          <CardHeader title="Creative brief" subtitle="Edit the brief from Create, or refine it here through the story editor." icon={<Sparkles size={16} />} />
          {brief.logline || brief.title ? (
            <div className="mt-3 space-y-2 text-[11.5px] leading-relaxed text-ink/75">
              {brief.title ? <p className="font-bold text-ink">{brief.title}</p> : null}
              {brief.logline ? <p>{brief.logline}</p> : null}
              {brief.tone ? <p className="text-muted">Tone: {brief.tone}</p> : null}
              {brief.visual_direction ? <p className="text-muted">Visual: {brief.visual_direction}</p> : null}
              {Array.isArray(brief.must_avoid) && brief.must_avoid.length ? (
                <p className="rounded-lg bg-peach/40 px-2.5 py-1.5 text-[10.5px] text-[#8a5f48]">
                  Must avoid: {brief.must_avoid.join(", ")}
                </p>
              ) : null}
            </div>
          ) : (
            <p className="mt-3 rounded-xl bg-white/50 px-3 py-3 text-[11px] leading-relaxed text-muted">
              No brief saved yet. Create a story from a reference to generate an editable brief.
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" loading={busy} icon={<Wand2 size={13} />} onClick={onPlan}>
              Plan production
            </Button>
            {!project.episodes.length ? (
              <Button size="sm" loading={busy} icon={<Feather size={13} />} onClick={onScript}>
                Generate script
              </Button>
            ) : (
              <Button size="sm" variant="secondary" icon={<Feather size={13} />} onClick={onScriptTab}>
                Open script
              </Button>
            )}
          </div>
        </Card>

        <Card className="p-5">
          <CardHeader title="Style continuity" subtitle="Every prompt reads this permanent style workspace." icon={<Film size={16} />} />
          {style ? (
            <div className="mt-3 space-y-2 text-[11px] leading-relaxed text-muted">
              <p className="font-bold text-ink">{style.name}</p>
              <p className="line-clamp-4">{style.character_bible || "No character bible yet."}</p>
              <p className="rounded-lg bg-white/60 px-2.5 py-2 font-mono text-[9.5px] text-ink/55">{style.output_path}</p>
            </div>
          ) : (
            <p className="mt-3 text-[11px] text-muted">This story has no style linked yet.</p>
          )}
        </Card>
      </div>
    </div>
  );
}

function ScriptTab({
  project,
  expandedEpisode,
  setExpandedEpisode,
  onChanged,
  onApprove,
  busy,
  approved,
}: {
  project: Project;
  expandedEpisode: number | null;
  setExpandedEpisode: (id: number | null) => void;
  onChanged: () => void;
  onApprove: () => void;
  busy: boolean;
  approved: boolean;
}) {
  const toast = useToast();
  const [saving, setSaving] = useState<number | null>(null);
  const [edits, setEdits] = useState<Record<number, { heading?: string; narration?: string }>>({});
  const [lineEdits, setLineEdits] = useState<Record<number, string>>({});

  const saveScene = async (sceneId: number) => {
    const edit = edits[sceneId];
    if (!edit) return;
    setSaving(sceneId);
    try {
      await api(`/projects/scenes/${sceneId}`, { method: "PATCH", json: edit });
      setEdits((current) => {
        const next = { ...current };
        delete next[sceneId];
        return next;
      });
      toast.success("Scene saved");
      onChanged();
    } catch (error) {
      toast.error("Could not save the scene", errorMessage(error));
    } finally {
      setSaving(null);
    }
  };

  const saveLine = async (lineId: number) => {
    const text = lineEdits[lineId];
    if (text === undefined) return;
    setSaving(lineId);
    try {
      await api(`/projects/dialogue/${lineId}`, { method: "PATCH", json: { text } });
      toast.success("Dialogue saved", "Existing audio is kept and marked stale only when the text changed.");
      setLineEdits((current) => {
        const next = { ...current };
        delete next[lineId];
        return next;
      });
      onChanged();
    } catch (error) {
      toast.error("Could not save the line", errorMessage(error));
    } finally {
      setSaving(null);
    }
  };

  if (!project.episodes.length) {
    return (
      <Card className="p-2">
        <EmptyState
          icon={<Feather size={22} />}
          title="No script yet"
          message="Generate a script from the brief, then edit each scene and line here without regenerating the whole story."
        />
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
        <div>
          <p className="text-[12px] font-bold">{approved ? "Script approved" : "Script needs approval"}</p>
          <p className="mt-0.5 text-[10.5px] text-muted">
            {project.episodes.length} part(s) · {project.episodes.reduce((sum, episode) => sum + (episode.scenes?.length || 0), 0)} scenes. Editing a line
            never deletes the previous audio file; it is marked stale.
          </p>
        </div>
        <Button size="sm" loading={busy} disabled={approved} icon={<CheckCircle2 size={13} />} onClick={onApprove}>
          {approved ? "Approved" : "Approve script"}
        </Button>
      </Card>

      {project.episodes.map((episode: Episode) => {
        const open = expandedEpisode === episode.id;
        return (
          <Card key={episode.id} className="overflow-hidden">
            <button
              type="button"
              onClick={() => setExpandedEpisode(open ? null : episode.id)}
              className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left transition hover:bg-white/40"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="lavender">Part {episode.episode_number}</Badge>
                  <StatusBadge status={episode.status} />
                  <span className="text-[10px] text-muted">{episode.scene_count ?? episode.scenes?.length ?? 0} scenes</span>
                </div>
                <p className="mt-1.5 truncate text-[13px] font-bold">{episode.title}</p>
              </div>
              <span className="text-[10px] font-bold text-muted">{open ? "Hide" : "Open"}</span>
            </button>
            {open ? (
              <div className="space-y-3 border-t border-ink/[0.06] px-5 py-4">
                {(episode.scenes || []).map((scene) => {
                  const edit = edits[scene.id] || {};
                  const dirty = Object.keys(edit).length > 0;
                  return (
                    <div key={scene.id} className="rounded-xl border border-ink/[0.06] bg-white/45 p-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-[10px] font-bold uppercase tracking-[0.1em] text-muted/70">
                          Scene {scene.scene_number}
                        </p>
                        <span className="text-[9px] text-muted/60">{formatDuration(Math.max(0, scene.end_time - scene.start_time))}</span>
                      </div>
                      <Input
                        value={edit.heading ?? scene.heading}
                        onChange={(event) =>
                          setEdits((current) => ({ ...current, [scene.id]: { ...current[scene.id], heading: event.target.value } }))
                        }
                        className="mt-1.5"
                      />
                      <Textarea
                        value={edit.narration ?? scene.narration}
                        onChange={(event) =>
                          setEdits((current) => ({ ...current, [scene.id]: { ...current[scene.id], narration: event.target.value } }))
                        }
                        className="mt-2 min-h-[86px]"
                      />
                      <div className="mt-2 flex items-center justify-between">
                        <span className="text-[9.5px] text-muted/60">{scene.dialogue?.length || 0} dialogue line(s)</span>
                        {dirty ? (
                          <Button size="sm" loading={saving === scene.id} onClick={() => void saveScene(scene.id)}>
                            Save scene
                          </Button>
                        ) : null}
                      </div>
                      {scene.dialogue?.length ? (
                        <div className="mt-2 space-y-1.5">
                          {scene.dialogue.map((line) => (
                            <div key={line.id} className="rounded-lg bg-white/70 p-2.5">
                              <div className="flex items-center justify-between gap-2">
                                <p className="text-[10px] font-bold text-ink/70">
                                  {line.speaker} <span className="font-normal text-muted">· {statusLabel(line.audio_status)}</span>
                                </p>
                                {lineEdits[line.id] !== undefined && lineEdits[line.id] !== line.text ? (
                                  <button
                                    type="button"
                                    onClick={() => void saveLine(line.id)}
                                    className="text-[9.5px] font-bold text-moss hover:underline"
                                  >
                                    Save line
                                  </button>
                                ) : null}
                              </div>
                              <Textarea
                                value={lineEdits[line.id] ?? line.text}
                                onChange={(event) => setLineEdits((current) => ({ ...current, [line.id]: event.target.value }))}
                                className="mt-1 min-h-[48px] border-transparent bg-transparent px-0 text-[11px]"
                              />
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : null}
          </Card>
        );
      })}
    </div>
  );
}

function VoiceTab({
  lines,
  readyLines,
  voice,
  style,
  busy,
  onGenerate,
  onOpenStudio,
}: {
  lines: Array<{ id: number; audio_status: string; speaker: string }>;
  readyLines: number;
  voice: VoiceProviderOptions | null;
  style: WorkspaceData["style"];
  busy: boolean;
  onGenerate: (provider: string, profileId: number | null) => void;
  onOpenStudio: () => void;
}) {
  const providers = voice?.providers || [];
  const eleven = providers.find((provider) => provider.id === "elevenlabs");
  const [provider, setProvider] = useState(eleven?.connected ? "elevenlabs" : "windows_sapi");
  const [profileId, setProfileId] = useState<number | null>(null);
  const [profiles, setProfiles] = useState<Array<{ id: number; name: string; provider: string; role: string }>>([]);

  useEffect(() => {
    if (eleven?.connected) setProvider("elevenlabs");
  }, [eleven?.connected]);

  useEffect(() => {
    let active = true;
    api<{ profiles: Array<{ id: number; name: string; provider: string; role: string }> }>("/voice/profiles")
      .then((data) => {
        if (active) setProfiles(data.profiles || []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const matching = profiles.filter((profile) => profile.provider === provider);
  const missing = Math.max(0, lines.length - readyLines);

  return (
    <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
      <Card className="p-5">
        <CardHeader title="Narration and dialogue" subtitle="Saved voice profiles from this channel and style are used first." icon={<Mic2 size={16} />} />
        <div className="mt-4 grid gap-2 sm:grid-cols-3">
          <div className="rounded-xl bg-white/60 p-3">
            <p className="text-[9px] font-bold uppercase tracking-[0.12em] text-muted/70">Lines</p>
            <p className="display mt-1 text-[24px]">{lines.length}</p>
          </div>
          <div className="rounded-xl bg-sage/30 p-3">
            <p className="text-[9px] font-bold uppercase tracking-[0.12em] text-muted/70">Voiced</p>
            <p className="display mt-1 text-[24px]">{readyLines}</p>
          </div>
          <div className={cn("rounded-xl p-3", missing ? "bg-peach/40" : "bg-white/60")}>
            <p className="text-[9px] font-bold uppercase tracking-[0.12em] text-muted/70">Still missing</p>
            <p className="display mt-1 text-[24px]">{missing}</p>
          </div>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <Field label="Voice provider">
            <Select value={provider} onChange={(event) => setProvider(event.target.value)}>
              {providers.map((item) => (
                <option key={item.id} value={item.id} disabled={!item.connected && item.id === "elevenlabs"}>
                  {item.label}
                  {item.connected ? "" : " (not connected)"}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Saved voice profile" hint={matching.length ? undefined : "Optional. Katha falls back to the channel narrator voice."}>
            <Select value={profileId ?? ""} onChange={(event) => setProfileId(Number(event.target.value) || null)}>
              <option value="">Channel default</option>
              {matching.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.name} · {profile.role}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <Button loading={busy} icon={<AudioLines size={14} />} onClick={() => onGenerate(provider, profileId)}>
            Generate missing narration
          </Button>
          <Button variant="secondary" icon={<ExternalLink size={13} />} onClick={onOpenStudio}>
            Open full voice studio
          </Button>
        </div>
        <p className="mt-3 text-[10.5px] leading-relaxed text-muted">
          Only spoken dialogue is sent to the voice provider. Scene headings, labels and technical notes are never spoken.
          Existing audio is preserved unless you explicitly regenerate it.
        </p>
      </Card>

      <Card className="p-5">
        <CardHeader title="Audio direction" subtitle="Read from the permanent style workspace." icon={<AudioLines size={16} />} />
        <p className="mt-3 whitespace-pre-wrap text-[11.5px] leading-relaxed text-muted">
          {style?.audio_guide || "No audio guide yet. Add one in My Channels → Styles so every episode keeps the same voice and music direction."}
        </p>
        {lines.length ? (
          <div className="mt-4">
            <p className="eyebrow mb-2">Per-speaker readiness</p>
            <div className="space-y-1.5">
              {Object.entries(
                lines.reduce<Record<string, { ready: number; total: number }>>((acc, line) => {
                  const key = line.speaker || "Narrator";
                  acc[key] = acc[key] || { ready: 0, total: 0 };
                  acc[key].total += 1;
                  if (line.audio_status === "ready") acc[key].ready += 1;
                  return acc;
                }, {}),
              ).map(([speaker, value]) => (
                <div key={speaker} className="flex items-center justify-between rounded-lg bg-white/50 px-3 py-2">
                  <span className="text-[11px] font-semibold">{speaker}</span>
                  <span className="text-[10px] font-bold text-muted">
                    {value.ready}/{value.total} voiced
                  </span>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </Card>
    </div>
  );
}

function AnimationTab({
  project,
  engines,
  shorts,
  voiceReady,
  approved,
  style,
  busy,
  onRender,
  onPlanShorts,
  onRenderShort,
  onRefresh,
}: {
  project: Project;
  engines: EnginesData | null;
  shorts: ShortClip[];
  voiceReady: boolean;
  approved: boolean;
  style: WorkspaceData["style"];
  busy: boolean;
  onRender: () => void;
  onPlanShorts: () => void;
  onRenderShort: (clipId: number) => void;
  onRefresh: () => void;
}) {
  const ffmpeg = engines?.engines.find((engine) => engine.id === "ffmpeg_storyboard");
  const remotion = engines?.engines.find((engine) => engine.id === "remotion");
  const ready = voiceReady && approved;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
        <Card className="p-5">
          <CardHeader
            title="Render readiness"
            subtitle="Text is never completion. Only a real FFprobe-valid video file counts."
            icon={<Play size={16} />}
            action={<Button size="sm" variant="secondary" icon={<RefreshCw size={12} />} onClick={onRefresh}>Refresh</Button>}
          />
          <div className="mt-4 space-y-2">
            <ReadinessRow label="Script approved" ready={approved} note={approved ? "Approved for production." : "Approve the script in the Script tab."} />
            <ReadinessRow label="Every line voiced" ready={voiceReady} note={voiceReady ? "All narration has audio." : "Generate missing narration first."} />
            <ReadinessRow label="FFmpeg available" ready={Boolean(ffmpeg?.available)} note={ffmpeg?.note || "FFmpeg was not found."} />
            <ReadinessRow label="Remotion detected" ready={Boolean(remotion?.available)} note={remotion?.note || "Optional."} />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button loading={busy} disabled={!ready} icon={<Film size={14} />} onClick={onRender}>
              Render long-form video
            </Button>
            <Button variant="secondary" loading={busy} disabled={!ready} icon={<Scissors size={14} />} onClick={onPlanShorts}>
              Plan coherent shorts
            </Button>
          </div>
          {!ready ? (
            <p className="mt-3 rounded-xl bg-peach/40 px-3 py-2 text-[10.5px] leading-relaxed text-[#8a5f48]">
              Rendering stays locked until the script is approved and every narration line has real audio.
            </p>
          ) : null}
        </Card>

        <Card className="p-5">
          <CardHeader title="Output location" subtitle="Long-form masters and shorts are kept separately." icon={<FolderOpen size={16} />} />
          <p className="mt-3 break-all rounded-xl bg-white/60 px-3 py-2 font-mono text-[9.5px] text-ink/60">
            {style?.output_path || "No style output folder."}
          </p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {["Long_Form", "Shorts", "READY", "REVIEWED", "SCHEDULED", "PUBLISHED", "FAILED"].map((folder) => (
              <Badge key={folder} tone="neutral">{folder}</Badge>
            ))}
          </div>
          <p className="mt-3 text-[10.5px] leading-relaxed text-muted">
            Rendering writes to this style workspace. Import validates the file with FFprobe before it appears in the review
            queue, and the original file is never deleted.
          </p>
        </Card>
      </div>

      <Card className="p-5">
        <CardHeader
          title="Shorts plan"
          subtitle="Built from real narration timing and scene boundaries, with a hook, payoff and standalone beginning and ending."
          icon={<Scissors size={16} />}
          action={<Badge tone="lavender">{shorts.length} planned</Badge>}
        />
        <div className="mt-4 space-y-2">
          {shorts.length === 0 ? (
            <EmptyState
              compact
              icon={<Scissors size={18} />}
              title="No shorts planned"
              message="Plan shorts after the long-form narration is ready. The long-form master is always preserved."
            />
          ) : (
            shorts.map((clip) => (
              <div key={clip.id} className="rounded-xl border border-ink/[0.06] bg-white/50 p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="text-[12px] font-bold">{clip.title || "Untitled short"}</p>
                      <StatusBadge status={clip.status} />
                    </div>
                    <p className="mt-0.5 text-[10px] text-muted">
                      {formatDuration(clip.start_time)} → {formatDuration(clip.end_time)} · {clip.hook || "No hook yet"}
                    </p>
                    {clip.error ? <p className="mt-1 text-[10px] text-[#8f555b]">{clip.error}</p> : null}
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={busy}
                    disabled={!ready}
                    onClick={() => onRenderShort(clip.id)}
                  >
                    Render short
                  </Button>
                </div>
                {clip.output_path ? (
                  <p className="mt-1.5 truncate font-mono text-[9px] text-muted/60">{clip.output_path}</p>
                ) : null}
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
}

function ReadinessRow({ label, ready, note }: { label: string; ready: boolean; note: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl bg-white/45 px-3 py-2">
      <span className={cn("mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full", ready ? "bg-moss text-white" : "bg-ink/[0.07] text-muted")}>
        {ready ? <Check size={11} /> : <Clock3 size={11} />}
      </span>
      <div>
        <p className="text-[11px] font-bold">{label}</p>
        <p className="text-[10px] leading-relaxed text-muted">{note}</p>
      </div>
    </div>
  );
}

function VideosTab({
  videos,
  onReview,
  onRefresh,
}: {
  videos: WorkspaceData["videos"];
  onReview: (id: number) => void;
  onRefresh: () => void;
}) {
  return (
    <Card className="p-5">
      <CardHeader
        title="Project videos"
        subtitle="Long-form masters and rendered shorts, with their real approval state."
        icon={<Clapperboard size={16} />}
        action={<Button size="sm" variant="secondary" icon={<RefreshCw size={12} />} onClick={onRefresh}>Refresh</Button>}
      />
      <div className="mt-4 space-y-2">
        {videos.length === 0 ? (
          <EmptyState
            compact
            icon={<Clapperboard size={18} />}
            title="No rendered videos"
            message="Render in the Animation tab, or import a finished file in the Video Library."
          />
        ) : (
          videos.map((video) => (
            <div key={video.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-ink/[0.06] bg-white/50 p-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="truncate text-[12px] font-bold">{video.title}</p>
                  <Badge tone={video.video_type === "short" ? "peach" : "lavender"}>
                    {video.video_type === "short" ? "Short" : "Long-form"}
                  </Badge>
                  <StatusBadge status={video.approval_status} />
                </div>
                <p className="mt-0.5 text-[10px] text-muted">
                  {video.width}×{video.height} · {formatDuration(video.duration)} · {statusLabel(video.production_status)}
                </p>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => onReview(video.id)}>
                  Review & publish
                </Button>
              </div>
            </div>
          ))
        )}
      </div>
    </Card>
  );
}

function PublishingTab({
  videos,
  connections,
  onReview,
  onDestinations,
}: {
  videos: WorkspaceData["videos"];
  connections: ChannelConnection[];
  onReview: (id: number) => void;
  onDestinations: () => void;
}) {
  return (
    <div className="space-y-4">
      <Card className="p-5">
        <CardHeader
          title="Destinations for this channel"
          subtitle="Only explicitly mapped accounts can receive this channel's videos. Nothing is cross-posted silently."
          icon={<Send size={16} />}
          action={<Button size="sm" variant="secondary" onClick={onDestinations}>Manage connections</Button>}
        />
        <div className="mt-4 grid gap-2 sm:grid-cols-2">
          {connections.length === 0 ? (
            <div className="sm:col-span-2">
              <EmptyState
                compact
                icon={<Send size={18} />}
                title="No destinations yet"
                message="Connect YouTube or an isolated Instagram profile in My Channels → Connections before publishing."
              />
            </div>
          ) : (
            connections.map((connection) => (
              <div key={connection.id} className="rounded-xl border border-ink/[0.06] bg-white/50 p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[12px] font-bold">{connection.display_name || connection.platform}</p>
                  <Badge tone={connection.identity_verified ? "sage" : "peach"} dot>
                    {connection.identity_verified ? "Verified" : "Needs verification"}
                  </Badge>
                </div>
                <p className="mt-1 text-[10px] text-muted">
                  {connection.platform === "youtube" ? "YouTube" : "Instagram"} · {connection.visibility} ·{" "}
                  {connection.enabled ? "enabled" : "disabled"} {connection.is_default ? "· default" : ""}
                </p>
                {connection.last_error ? <p className="mt-1 text-[10px] text-[#8f555b]">{connection.last_error}</p> : null}
              </div>
            ))
          )}
        </div>
      </Card>

      <Card className="p-5">
        <CardHeader
          title="Videos ready to review"
          subtitle="Approval validates the file, metadata, destinations and schedule before creating publication jobs."
          icon={<CheckCircle2 size={16} />}
        />
        <div className="mt-4 space-y-2">
          {videos.length === 0 ? (
            <p className="rounded-xl bg-white/50 px-3 py-4 text-[11.5px] text-muted">No videos to publish yet.</p>
          ) : (
            videos.map((video) => (
              <div key={video.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white/50 p-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="truncate text-[12px] font-bold">{video.title}</p>
                    <StatusBadge status={video.approval_status} />
                  </div>
                  <p className="mt-0.5 text-[10px] text-muted">
                    {video.video_type === "short" ? "Short" : "Long-form"} · {formatDuration(video.duration)}
                  </p>
                </div>
                <Button size="sm" onClick={() => onReview(video.id)}>
                  Open review
                </Button>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
}
