import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Check,
  CheckCircle2,
  Clock3,
  Film,
  Loader2,
  RefreshCw,
  Send,
  ShieldCheck,
  X,
} from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import { useFetch } from "@/lib/useFetch";
import { useAppStore } from "@/store/AppStore";
import type { ReviewItem } from "@/lib/types";
import { cn, errorMessage, formatDateTime, formatDuration, fromLocalInput, statusLabel, toLocalInput } from "@/lib/utils";
import { Badge, Button, Card, EmptyState, Field, Input, Progress, Select, StatusBadge, Textarea } from "@/components/ui";
import { VideoThumbnail } from "@/components/shared";
import { useToast } from "@/components/Toast";

export function ReviewQueue({ videoId, onChanged }: { videoId?: number | null; onChanged?: () => void }) {
  const toast = useToast();
  const { selectedChannelId, dataVersion, bumpData } = useAppStore();
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedId, setSelectedId] = useState<number | null>(videoId || null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [hashtags, setHashtags] = useState("");
  const [tags, setTags] = useState("");
  const [reviewer, setReviewer] = useState("Local user");
  const [notes, setNotes] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const [destinations, setDestinations] = useState<number[]>([]);
  const [confirmMusicRights, setConfirmMusicRights] = useState(false);
  const [busy, setBusy] = useState(false);
  const [previewing, setPreviewing] = useState(false);

  const queue = useFetch<{ items: ReviewItem[] }>(
    () =>
      api(
        `/production/review/queue${selectedChannelId ? `?channel_id=${selectedChannelId}` : ""}`,
      ),
    [selectedChannelId, dataVersion, refreshKey],
  );

  const items = queue.data?.items || [];
  const selected = items.find((item) => item.id === selectedId) || items[0] || null;

  useEffect(() => {
    if (videoId) setSelectedId(videoId);
  }, [videoId]);

  useEffect(() => {
    if (!selected) return;
    if (selectedId !== selected.id) setSelectedId(selected.id);
    setTitle(selected.title || "");
    setDescription(selected.description || "");
    setHashtags((selected.hashtags || []).join(" "));
    setTags((selected.tags || []).join(", "));
    setNotes(selected.review_notes || "");
    setScheduledAt(toLocalInput(selected.publications.find((item) => item.scheduled_at)?.scheduled_at || null));
    const defaultDestinations = selected.validation.destinations
      .filter((destination) => destination.enabled && destination.identity_verified)
      .map((destination) => destination.id);
    setDestinations(defaultDestinations);
    setConfirmMusicRights(false);
  }, [selected?.id]);

  const refresh = async () => {
    setRefreshKey((value) => value + 1);
    await queue.reload(true);
    onChanged?.();
  };

  const saveMetadata = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      await api(`/production/review/${selected.id}/metadata`, {
        method: "PATCH",
        json: {
          title,
          description,
          hashtags: hashtags.split(/\s+/).map((tag) => tag.trim()).filter(Boolean),
          tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean),
        },
      });
      toast.success("Publishing metadata saved");
      await refresh();
    } catch (error) {
      toast.error("Could not save metadata", errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const decide = async (decision: "approve" | "reject" | "changes" | "defer" | "manual") => {
    if (!selected) return;
    if (decision === "approve" && !destinations.length) {
      toast.error("Choose a destination", "Approval requires at least one verified destination.");
      return;
    }
    if (decision === "approve") {
      const summary = selected.validation.ready
        ? "Approve this video and create the publication jobs?"
        : `This video has ${selected.validation.issues.length} validation issue(s). Approval may fail until they are fixed. Continue?`;
      if (!window.confirm(summary)) return;
    }
    setBusy(true);
    try {
      const result = await api<{ message: string }>(`/production/review/${selected.id}/decide`, {
        method: "POST",
        json: {
          decision,
          reviewer,
          notes,
          destinations,
          scheduled_at: fromLocalInput(scheduledAt),
          confirm: true,
          confirm_music_rights: confirmMusicRights,
        },
      });
      toast.success("Review recorded", result.message || "The decision was saved.");
      bumpData();
      await refresh();
      if (decision === "approve") setSelectedId(null);
    } catch (error) {
      toast.error("Could not record the decision", errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const suggestSlot = async () => {
    if (!selected || !destinations.length) {
      toast.error("Choose a destination first");
      return;
    }
    setBusy(true);
    try {
      const result = await api<{ slots: Array<{ scheduled_at: string }> }>(
        `/production/schedule/preview?video_id=${selected.id}&connection_id=${destinations[0]}&count=1`,
      );
      const slot = result.slots?.[0]?.scheduled_at;
      if (slot) {
        setScheduledAt(toLocalInput(slot));
        toast.info("Next valid slot", formatDateTime(slot));
      } else {
        toast.error("No slot available", "Check the destination schedule rules.");
      }
    } catch (error) {
      toast.error("Could not preview the schedule", errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const musicNeedsReview = Boolean(
    selected?.validation.destinations.some(
      (destination) => destinations.includes(destination.id) && destination.music?.status === "needs_review",
    ),
  );

  return (
    <div className="grid gap-4 xl:grid-cols-[330px_1fr]">
      <div className="space-y-2">
        <Card className="flex items-center justify-between gap-2 p-3">
          <div>
            <p className="text-[11px] font-bold">Review queue</p>
            <p className="text-[9.5px] text-muted">{items.length} video(s) awaiting a decision</p>
          </div>
          <Button size="sm" variant="secondary" icon={<RefreshCw size={12} />} onClick={() => void refresh()}>
            Refresh
          </Button>
        </Card>
        <div className="max-h-[720px] space-y-2 overflow-y-auto pr-1">
          {queue.loading ? (
            [1, 2, 3].map((index) => <div key={index} className="skeleton h-24 rounded-2xl" />)
          ) : items.length === 0 ? (
            <Card className="p-2">
              <EmptyState
                compact
                icon={<CheckCircle2 size={20} />}
                title="Nothing waiting"
                message="Rendered videos appear here. Unapproved videos never publish."
              />
            </Card>
          ) : (
            items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedId(item.id)}
                className={cn(
                  "flex w-full gap-2.5 rounded-2xl border p-2.5 text-left transition",
                  selected?.id === item.id ? "border-ink/10 bg-white shadow-sm" : "border-white/70 bg-white/40 hover:bg-white/70",
                )}
              >
                <VideoThumbnail
                  videoId={item.id}
                  title={item.title}
                  duration={item.duration}
                  hasThumbnail={Boolean(item.thumbnail_path)}
                  className="h-16 w-24 shrink-0"
                />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[11.5px] font-bold">{item.title || "Untitled video"}</p>
                  <p className="mt-0.5 truncate text-[9.5px] text-muted">
                    {item.channel_name} · {item.style_name || "No style"}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <Badge tone={item.video_type === "short" ? "peach" : "lavender"}>
                      {item.video_type === "short" ? "Short" : "Long"}
                    </Badge>
                    <StatusBadge status={item.approval_status} />
                  </div>
                </div>
              </button>
            ))
          )}
        </div>
      </div>

      {!selected ? (
        <Card className="p-2">
          <EmptyState
            icon={<ShieldCheck size={22} />}
            title="Review and approve"
            message="Approval validates the file, metadata, destination mapping and schedule before creating publication jobs."
          />
        </Card>
      ) : (
        <div className="space-y-4">
          <Card className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone="lavender">{selected.channel_name}</Badge>
                  <Badge tone="neutral">{selected.style_name || "No style"}</Badge>
                  <StatusBadge status={selected.approval_status} />
                  <Badge tone={selected.video_type === "short" ? "peach" : "blue"}>
                    {selected.video_type === "short" ? "Short" : "Long-form"}
                  </Badge>
                </div>
                <p className="mt-2 text-[12.5px] font-bold">{selected.title || "Untitled video"}</p>
                <p className="mt-0.5 text-[10.5px] text-muted">
                  {selected.width}×{selected.height} · {formatDuration(selected.duration)} ·{" "}
                  {selected.validation.style_name || "No style"} · {selected.project_title || "No project"}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {selected.validation.ready ? (
                  <Badge tone="sage" dot>Validation passed</Badge>
                ) : (
                  <Badge tone="rose" dot>{selected.validation.issues.length} issue(s)</Badge>
                )}
                <Button size="sm" variant="secondary" onClick={() => setPreviewing((value) => !value)}>
                  {previewing ? "Hide preview" : "Preview video"}
                </Button>
              </div>
            </div>

            {previewing ? <VideoPreview videoId={selected.id} /> : null}

            <div className="mt-4 grid gap-3 lg:grid-cols-2">
              <Field label="Title" hint={`${title.length}/100 characters`}>
                <Input value={title} onChange={(event) => setTitle(event.target.value)} />
              </Field>
              <Field label="Hashtags" hint="Space separated">
                <Input value={hashtags} onChange={(event) => setHashtags(event.target.value)} placeholder="#story #hindistory" />
              </Field>
              <Field label="Description" className="lg:col-span-2">
                <Textarea value={description} onChange={(event) => setDescription(event.target.value)} className="min-h-[96px]" />
              </Field>
              <Field label="Tags" hint="Comma separated">
                <Input value={tags} onChange={(event) => setTags(event.target.value)} />
              </Field>
              <div className="flex items-end">
                <Button variant="secondary" loading={busy} onClick={() => void saveMetadata()}>
                  Save metadata
                </Button>
              </div>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-5">
              <p className="eyebrow">Validation</p>
              <div className="mt-3 space-y-1.5">
                {selected.validation.issues.length === 0 ? (
                  <p className="rounded-xl bg-sage/25 px-3 py-2 text-[10.5px] text-[#50694f]">
                    File, title and channel checks passed.
                  </p>
                ) : (
                  selected.validation.issues.map((issue) => (
                    <p key={issue} className="flex gap-2 rounded-xl bg-rose/20 px-3 py-2 text-[10.5px] leading-relaxed text-[#8f555b]">
                      <AlertTriangle size={12} className="mt-0.5 shrink-0" /> {issue}
                    </p>
                  ))
                )}
                {selected.validation.warnings.map((warning) => (
                  <p key={warning} className="rounded-xl bg-peach/35 px-3 py-2 text-[10.5px] leading-relaxed text-[#8a5f48]">
                    {warning}
                  </p>
                ))}
              </div>
              <div className="mt-3 rounded-xl bg-white/50 px-3 py-2">
                <p className="text-[9px] font-bold uppercase tracking-[0.1em] text-muted/60">File</p>
                <p className="mt-0.5 break-all font-mono text-[9px] text-ink/55">{selected.final_video_path}</p>
              </div>
            </Card>

            <Card className="p-5">
              <p className="eyebrow">Destinations</p>
              <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
                Choose explicitly. A channel can map to multiple accounts, but nothing is cross-posted silently.
              </p>
              <div className="mt-3 space-y-2">
                {selected.validation.destinations.length === 0 ? (
                  <p className="rounded-xl bg-peach/35 px-3 py-2 text-[10.5px] text-[#8a5f48]">
                    No destinations are connected to this channel. Add one in My Channels → Connections.
                  </p>
                ) : (
                  selected.validation.destinations.map((destination) => {
                    const checked = destinations.includes(destination.id);
                    return (
                      <label
                        key={destination.id}
                        className={cn(
                          "flex cursor-pointer items-start gap-2.5 rounded-xl border px-3 py-2.5 transition",
                          checked ? "border-ink/10 bg-white" : "border-transparent bg-white/40",
                          destination.issues.length && "opacity-80",
                        )}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(event) =>
                            setDestinations((current) =>
                              event.target.checked ? [...current, destination.id] : current.filter((id) => id !== destination.id),
                            )
                          }
                          className="mt-0.5"
                        />
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[11px] font-bold">
                              {destination.platform === "youtube" ? "YouTube" : "Instagram"} ·{" "}
                              {destination.display_name || "Unnamed destination"}
                            </span>
                            {destination.is_default ? <Badge tone="neutral">Default</Badge> : null}
                            <Badge tone={destination.identity_verified ? "sage" : "peach"}>
                              {destination.identity_verified ? "Verified" : "Unverified"}
                            </Badge>
                          </span>
                          {destination.issues.length ? (
                            <span className="mt-1 block text-[9.5px] leading-relaxed text-[#8a5f48]">
                              {destination.issues.join(" · ")}
                            </span>
                          ) : (
                            <span className="mt-1 block text-[9.5px] text-muted">
                              {destination.visibility} · {statusLabel(destination.status)}
                            </span>
                          )}
                          {destination.music ? (
                            <span className="mt-1.5 block rounded-lg bg-lavender/25 px-2 py-1.5 text-[9.5px] leading-relaxed text-[#71618c]">
                              <strong>{destination.music.title || "Native selection"}</strong>
                              {destination.music.artist ? ` · ${destination.music.artist}` : ""}
                              <br />
                              {destination.music.method === "native"
                                ? destination.music.handoff?.title || "Finish music selection inside the official app."
                                : `Music: ${destination.music.status.replace(/_/g, " ")}`}
                              {destination.music.status === "needs_review"
                                ? " · licence needs verification"
                                : ""}
                            </span>
                          ) : (
                            <span className="mt-1.5 block text-[9.5px] text-muted/70">
                              No destination-specific music choice.
                            </span>
                          )}
                        </span>
                      </label>
                    );
                  })
                )}
              </div>
              {musicNeedsReview ? (
                <label className="mt-3 flex cursor-pointer items-start gap-2 rounded-xl bg-peach/35 px-3 py-2 text-[10px] leading-relaxed text-[#8a5f48]">
                  <input
                    type="checkbox"
                    checked={confirmMusicRights}
                    onChange={(event) => setConfirmMusicRights(event.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    I verified the music licence for the selected destination(s). Approval is blocked until this is
                    confirmed.
                  </span>
                </label>
              ) : null}
            </Card>
          </div>

          <Card className="p-5">
            <div className="grid gap-3 lg:grid-cols-[1fr_1fr_auto]">
              <Field label="Proposed publication time" hint="Leave empty to use the next valid channel slot.">
                <Input type="datetime-local" value={scheduledAt} onChange={(event) => setScheduledAt(event.target.value)} />
              </Field>
              <Field label="Reviewer">
                <Input value={reviewer} onChange={(event) => setReviewer(event.target.value)} />
              </Field>
              <div className="flex items-end">
                <Button variant="secondary" loading={busy} icon={<CalendarClock size={13} />} onClick={() => void suggestSlot()}>
                  Suggest slot
                </Button>
              </div>
              <Field label="Review notes" className="lg:col-span-3">
                <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} className="min-h-[64px]" />
              </Field>
            </div>
            <div className="mt-4 flex flex-wrap gap-2 border-t border-ink/[0.06] pt-4">
              <Button loading={busy} icon={<Check size={14} />} onClick={() => void decide("approve")}>
                Approve & schedule
              </Button>
              <Button variant="secondary" loading={busy} onClick={() => void decide("changes")}>
                Request changes
              </Button>
              <Button variant="secondary" loading={busy} onClick={() => void decide("defer")}>
                Defer
              </Button>
              <Button variant="secondary" loading={busy} onClick={() => void decide("manual")}>
                Manual publishing
              </Button>
              <Button variant="danger" loading={busy} onClick={() => void decide("reject")}>
                Reject
              </Button>
            </div>
            <p className="mt-3 text-[10px] leading-relaxed text-muted">
              Approval records the reviewer and timestamp. YouTube uploads are queued with the real OAuth account; Instagram
              items are prepared for guided publishing and are not claimed as automatic.
            </p>
          </Card>

          {selected.publications.length ? (
            <Card className="p-5">
              <p className="eyebrow">Publication history</p>
              <div className="mt-3 space-y-1.5">
                {selected.publications.map((publication) => (
                  <div key={publication.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white/50 px-3 py-2">
                    <div>
                      <p className="text-[10.5px] font-bold">
                        {publication.platform === "youtube" ? "YouTube" : "Instagram"} · {statusLabel(publication.status)}
                      </p>
                      <p className="text-[9.5px] text-muted">{formatDateTime(publication.scheduled_at)}</p>
                      {publication.error ? <p className="text-[9.5px] text-[#8f555b]">{publication.error}</p> : null}
                    </div>
                    {publication.remote_url ? (
                      <a
                        href={publication.remote_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[9.5px] font-bold text-slateblue hover:underline"
                      >
                        Open publication
                      </a>
                    ) : null}
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </div>
      )}
    </div>
  );
}

function VideoPreview({ videoId }: { videoId: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    mediaUrl("video", videoId).then((url) => {
      if (active) setSrc(url);
    });
    return () => {
      active = false;
    };
  }, [videoId]);
  return (
    <div className="mt-4 overflow-hidden rounded-xl bg-ink/90">
      {src ? (
        <video key={src} src={src} controls className="max-h-[360px] w-full" />
      ) : (
        <div className="flex h-40 items-center justify-center text-cream/60">
          <Loader2 size={18} className="animate-spin" />
        </div>
      )}
    </div>
  );
}
