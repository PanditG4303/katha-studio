import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Clapperboard,
  Clock3,
  Film,
  Plus,
  Radio,
  Send,
  Sparkles,
  Wand2,
} from "lucide-react";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/useFetch";
import { useAppStore } from "@/store/AppStore";
import type { ProductionOverview, SocialAccount, Video } from "@/lib/types";
import { cn, formatDateTime, greeting, relativeTime, statusLabel } from "@/lib/utils";
import { PageHeader } from "@/components/AppShell";
import { Badge, Button, Card, CardHeader, EmptyState, Progress, Stat, StatusBadge } from "@/components/ui";
import { VideoThumbnail } from "@/components/shared";

export function OverviewPage() {
  const navigate = useNavigate();
  const { channels, providers, selectedChannelId, setSelectedChannelId, dataVersion } = useAppStore();

  const channelId = channels.some((item) => item.id === selectedChannelId)
    ? selectedChannelId
    : channels[0]?.id ?? null;
  const channel = channels.find((item) => item.id === channelId) || null;

  const overview = useFetch<ProductionOverview>(
    () => api(`/production/overview${channelId ? `?channel_id=${channelId}` : ""}`),
    [channelId, dataVersion],
  );
  const videos = useFetch<{ videos: Video[] }>(
    () => api(`/videos?limit=8${channelId ? `&channel_id=${channelId}` : ""}`),
    [channelId, dataVersion],
  );
  const accounts = useFetch<{ accounts: SocialAccount[] }>(() => api("/publishing/accounts"), [dataVersion]);

  const counts = overview.data?.counts;
  const aiReady = providers.some(
    (provider) =>
      ["zen", "openrouter", "anthropic"].includes(provider.provider) &&
      provider.credential_status === "configured",
  );
  const elevenReady = providers.find((provider) => provider.provider === "elevenlabs")?.credential_status === "configured";
  const youtubeReady = (accounts.data?.accounts || []).some((account) => account.provider === "youtube");
  const awaiting = overview.data?.awaiting_approval || [];
  const upcoming = useMemo(
    () => (overview.data?.upcoming_publications || []) as Array<Record<string, unknown>>,
    [overview.data],
  );
  const recent = videos.data?.videos || [];

  if (!channels.length) {
    return (
      <div className="animate-float-in">
        <PageHeader
          eyebrow="Welcome to Katha Studio"
          title="One calm studio for stories that move."
          description="Create a channel to give your stories a language, a visual world and a place to publish."
        />
        <Card className="overflow-hidden">
          <div className="grid gap-8 p-8 lg:grid-cols-[1.1fr_0.9fr]">
            <div>
              <Badge tone="lavender" dot>
                Start here
              </Badge>
              <h2 className="display mt-4 max-w-lg text-[30px] leading-tight">
                A channel is the home for one creative world.
              </h2>
              <p className="mt-3 max-w-xl text-[13px] leading-relaxed text-muted">
                Each channel has its own content styles, character bible, voice, social destinations and output folders.
                Everything stays on this computer until you connect an account.
              </p>
              <div className="mt-6 flex flex-wrap gap-2">
                <Button icon={<Radio size={14} />} onClick={() => navigate("/channels")}>
                  Create your first channel
                </Button>
                <Button variant="secondary" onClick={() => navigate("/settings")}>
                  Open settings
                </Button>
              </div>
            </div>
            <div className="rounded-2xl bg-gradient-to-br from-lavender/50 via-peach/30 to-sage/40 p-6">
              <p className="eyebrow">The studio flow</p>
              <ol className="mt-4 space-y-3 text-[12px] text-ink/70">
                <li className="flex gap-2.5">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/80 text-[10px] font-bold">1</span>
                  Choose a channel and style
                </li>
                <li className="flex gap-2.5">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/80 text-[10px] font-bold">2</span>
                  Bring a reference, an objective or a note
                </li>
                <li className="flex gap-2.5">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/80 text-[10px] font-bold">3</span>
                  Review the brief, script and voice
                </li>
                <li className="flex gap-2.5">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/80 text-[10px] font-bold">4</span>
                  Render, approve and publish
                </li>
              </ol>
            </div>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="animate-float-in">
      <PageHeader
        eyebrow={`${greeting()} · ${channel?.name || "Studio"}`}
        title={channel ? `${channel.name}, taking shape.` : "Your stories, taking shape."}
        description={
          channel
            ? `${channel.niche || channel.category} · ${channel.language}${channel.target_audience ? ` · for ${channel.target_audience}` : ""}`
            : "One channel-scoped view of everything in motion."
        }
        actions={
          <>
            <Button variant="secondary" icon={<Clapperboard size={14} />} onClick={() => navigate("/videos")}>
              Video library
            </Button>
            <Button icon={<Plus size={14} />} onClick={() => navigate("/create")}>
              Create
            </Button>
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          {channels.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setSelectedChannelId(item.id)}
              className={cn(
                "flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11.5px] font-bold transition",
                item.id === channelId
                  ? "border-ink/15 bg-white text-ink shadow-sm"
                  : "border-white/70 bg-white/40 text-muted hover:bg-white/70",
              )}
            >
              <span className="h-2 w-2 rounded-full" style={{ background: item.accent_color }} />
              {item.name}
            </button>
          ))}
          <span className="mx-1 h-4 w-px bg-ink/10" />
          <span className="flex items-center gap-1.5 text-[10.5px] font-semibold text-muted/70">
            <span className={cn("h-1.5 w-1.5 rounded-full", aiReady ? "bg-moss" : "bg-clay/70")} />
            AI {aiReady ? "connected" : "not connected"}
          </span>
          <span className="flex items-center gap-1.5 text-[10.5px] font-semibold text-muted/70">
            <span className={cn("h-1.5 w-1.5 rounded-full", elevenReady ? "bg-moss" : "bg-clay/70")} />
            Voice {elevenReady ? "connected" : "offline voice only"}
          </span>
          <span className="flex items-center gap-1.5 text-[10.5px] font-semibold text-muted/70">
            <span className={cn("h-1.5 w-1.5 rounded-full", youtubeReady ? "bg-moss" : "bg-clay/70")} />
            YouTube {youtubeReady ? "connected" : "not connected"}
          </span>
        </div>
      </PageHeader>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label="Awaiting approval"
          value={counts?.awaiting_approval ?? 0}
          hint="Videos cannot publish until you approve them"
          tone="peach"
          icon={<Clapperboard size={16} />}
        />
        <Stat
          label="Active jobs"
          value={counts?.active_jobs ?? 0}
          hint="Rendering, voice and publishing run in the background"
          tone="sage"
          icon={<Wand2 size={16} />}
        />
        <Stat
          label="Upcoming"
          value={upcoming.length}
          hint="Confirmed publication slots"
          tone="lavender"
          icon={<CalendarDays size={16} />}
        />
        <Stat
          label="Needs attention"
          value={counts?.failed ?? 0}
          hint="Failed renders, stages or uploads"
          tone="powder"
          icon={<AlertTriangle size={16} />}
        />
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-[1.25fr_0.75fr]">
        <div className="space-y-5">
          <Card className="p-5">
            <CardHeader
              title="Ready for your review"
              subtitle="Approve, request changes or defer. Unapproved videos never publish."
              icon={<CheckCircle2 size={16} />}
              action={
                <Button variant="ghost" size="sm" onClick={() => navigate("/publishing?tab=review")}>
                  Review queue <ArrowRight size={13} />
                </Button>
              }
            />
            <div className="mt-4 space-y-2">
              {awaiting.length === 0 ? (
                <EmptyState
                  compact
                  icon={<Clapperboard size={18} />}
                  title="Nothing waiting"
                  message="Rendered videos appear here for approval before any destination receives them."
                />
              ) : (
                awaiting.slice(0, 4).map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => navigate(`/publishing?tab=review&video=${item.id}`)}
                    className="flex w-full items-center gap-3 rounded-xl border border-ink/[0.06] bg-white/50 p-2.5 text-left transition hover:bg-white/80"
                  >
                    <VideoThumbnail
                      videoId={item.id}
                      title={item.title}
                      duration={item.duration}
                      hasThumbnail={Boolean(item.thumbnail_path)}
                      className="h-14 w-24 shrink-0"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[12.5px] font-bold">{item.title || "Untitled video"}</p>
                      <p className="mt-0.5 truncate text-[10.5px] text-muted">
                        {item.style_name || "No style"} · {item.video_type === "short" ? "Short" : "Long-form"} ·{" "}
                        {item.validation.ready ? "validation passed" : `${item.validation.issues.length} issue(s)`}
                      </p>
                    </div>
                    <StatusBadge status={item.approval_status} />
                  </button>
                ))
              )}
            </div>
          </Card>

          <Card className="p-5">
            <CardHeader
              title="Recent videos"
              subtitle={`Only ${channel?.name || "this channel"}'s videos appear here.`}
              icon={<Film size={16} />}
              action={
                <Button variant="ghost" size="sm" onClick={() => navigate("/videos")}>
                  Library <ArrowRight size={13} />
                </Button>
              }
            />
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {recent.length === 0 ? (
                <div className="sm:col-span-2">
                  <EmptyState
                    compact
                    icon={<Film size={18} />}
                    title="No videos yet"
                    message="Create a story, render it, then import the finished file into this channel."
                  />
                </div>
              ) : (
                recent.slice(0, 4).map((video) => (
                  <button
                    key={video.id}
                    type="button"
                    onClick={() => navigate(video.project_id ? `/production?project=${video.project_id}` : "/videos")}
                    className="group overflow-hidden rounded-xl border border-ink/[0.06] bg-white/50 text-left transition hover:bg-white/80"
                  >
                    <VideoThumbnail
                      videoId={video.id}
                      title={video.title}
                      duration={video.duration}
                      hasThumbnail={video.has_thumbnail}
                      className="h-28 w-full rounded-none"
                    />
                    <div className="p-3">
                      <p className="truncate text-[12px] font-bold">{video.title}</p>
                      <div className="mt-1.5 flex items-center gap-2">
                        <StatusBadge status={video.production_status} />
                        <span className="text-[9.5px] font-semibold text-muted/70">
                          {relativeTime(video.updated_at)}
                        </span>
                      </div>
                    </div>
                  </button>
                ))
              )}
            </div>
          </Card>
        </div>

        <div className="space-y-5">
          <Card className="p-5">
            <CardHeader
              title="Upcoming publications"
              subtitle="Only confirmed schedules appear here."
              icon={<CalendarDays size={16} />}
            />
            <div className="mt-4 space-y-2">
              {upcoming.length === 0 ? (
                <p className="rounded-xl bg-white/50 px-3 py-4 text-[11.5px] leading-relaxed text-muted">
                  Nothing scheduled for this channel. Approve a video in the review queue to create the next valid slot.
                </p>
              ) : (
                upcoming.slice(0, 5).map((item) => (
                  <div key={String(item.id)} className="flex items-start gap-2.5 rounded-xl bg-white/50 p-2.5">
                    <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-lavender/60 text-ink/60">
                      <Send size={12} />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-[11.5px] font-bold">
                        {String(item.platform || "").toLowerCase() === "youtube" ? "YouTube" : "Instagram"} ·{" "}
                        {String(item.status || "")}
                      </p>
                      <p className="text-[10.5px] text-muted">{formatDateTime(String(item.scheduled_at || ""))}</p>
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card className="p-5">
            <CardHeader
              title="Studio activity"
              subtitle="Real background jobs, updated live."
              icon={<Clock3 size={16} />}
            />
            <div className="mt-4 space-y-3">
              {(overview.data?.active_jobs || []).length === 0 ? (
                <p className="rounded-xl bg-white/50 px-3 py-4 text-[11.5px] leading-relaxed text-muted">
                  The studio is idle. Rendering, voice generation and uploads will appear here with real progress.
                </p>
              ) : (
                (overview.data?.active_jobs || []).slice(0, 5).map((job) => (
                  <div key={job.id}>
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-[11px] font-bold">{job.message || job.type}</p>
                      <span className="text-[10px] font-bold text-moss">{Math.round(job.progress)}%</span>
                    </div>
                    <Progress value={job.progress} className="mt-1.5" />
                  </div>
                ))
              )}
            </div>
          </Card>

          {(overview.data?.failures || []).length > 0 || (overview.data?.stage_failures || []).length > 0 ? (
            <Card className="border-rose/40 bg-rose/15 p-5">
              <CardHeader
                title="Needs attention"
                subtitle="Real errors, kept until they are fixed."
                icon={<AlertTriangle size={16} />}
              />
              <div className="mt-3 space-y-2">
                {(overview.data?.failures || []).slice(0, 4).map((failure) => (
                  <button
                    key={failure.video_id}
                    type="button"
                    onClick={() => navigate("/videos")}
                    className="w-full rounded-xl bg-white/60 p-2.5 text-left"
                  >
                    <p className="truncate text-[11px] font-bold">{failure.title}</p>
                    <p className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-[#8f555b]">{failure.error}</p>
                  </button>
                ))}
                {(overview.data?.stage_failures || []).slice(0, 3).map((stage) => (
                  <div key={stage.id} className="rounded-xl bg-white/60 p-2.5">
                    <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#8f555b]">
                      {statusLabel(stage.stage)}
                    </p>
                    <p className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-[#8f555b]">{stage.error || stage.message}</p>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}

          <Card className="bg-gradient-to-br from-peach/40 to-lavender/40 p-5">
            <p className="eyebrow">Quick create</p>
            <p className="mt-2 text-[13px] font-bold">Start from a reference or a spark.</p>
            <p className="mt-1 text-[11px] leading-relaxed text-muted">
              Bring a video, image, PDF, link or note. Katha analyses what is really accessible, then helps you shape an
              original story in this channel's style.
            </p>
            <Button className="mt-3" size="sm" icon={<Sparkles size={13} />} onClick={() => navigate("/create")}>
              Create something
            </Button>
          </Card>
        </div>
      </div>
    </div>
  );
}
