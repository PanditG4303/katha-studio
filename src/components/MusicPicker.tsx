import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock3,
  ExternalLink,
  Heart,
  Info,
  Loader2,
  Music2,
  Pause,
  Play,
  RefreshCw,
  Search,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Volume2,
  Waves,
  X,
} from "lucide-react";
import { api, bridge, mediaUrl } from "@/lib/api";
import { useFetch } from "@/lib/useFetch";
import type {
  MusicDiscovery,
  MusicGuidance,
  MusicHandoff,
  MusicProviderInfo,
  MusicSelection,
  MusicTabInfo,
  MusicTrackItem,
} from "@/lib/types";
import { cn, errorMessage, formatDuration } from "@/lib/utils";
import { Badge, Button, Card, EmptyState, Field, IconButton, Input, Modal, Select, Textarea, Toggle } from "@/components/ui";
import { useToast } from "@/components/Toast";

const GENRES = ["Cinematic", "Ambient", "Folk", "Classical", "Electronic", "Jazz", "Rock", "Pop", "World", "Lo-fi"];
const MOODS = ["Calm", "Epic", "Dark", "Hopeful", "Playful", "Tense", "Mysterious", "Uplifting", "Emotional", "Peaceful"];

const DESTINATIONS: Array<{ value: "local" | "youtube" | "instagram"; label: string; note: string }> = [
  { value: "local", label: "Local render", note: "Embedded in the exported video." },
  { value: "youtube", label: "YouTube", note: "Short-form or long-form upload." },
  { value: "instagram", label: "Instagram", note: "Reel or feed video." },
];

const STATE_TONES: Record<string, "sage" | "blue" | "peach" | "lavender" | "rose" | "neutral"> = {
  ready_to_embed: "sage",
  original_audio: "sage",
  available_in_instagram: "lavender",
  available_in_youtube: "lavender",
  native_app_selection: "lavender",
  preview_only: "blue",
  licence_check: "peach",
  unavailable_account: "rose",
};

export interface MusicPickerProps {
  channelId?: number | null;
  projectId?: number | null;
  videoId?: number | null;
  destination?: "local" | "youtube" | "instagram";
  onSelectionChange?: (selection: MusicSelection | null) => void;
  compact?: boolean;
  defaultTab?: string;
}

export function MusicPicker({
  channelId = null,
  projectId = null,
  videoId = null,
  destination: destinationProp = "local",
  onSelectionChange,
  compact = false,
  defaultTab = "for_you",
}: MusicPickerProps) {
  const toast = useToast();
  const [destination, setDestination] = useState(destinationProp);
  const [tab, setTab] = useState(defaultTab);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [genre, setGenre] = useState("");
  const [mood, setMood] = useState("");
  const [provider, setProvider] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [editorTrack, setEditorTrack] = useState<MusicTrackItem | null>(null);
  const [editingSelection, setEditingSelection] = useState<MusicSelection | null>(null);
  const [previewId, setPreviewId] = useState<number | null>(null);
  const [previewMode, setPreviewMode] = useState<"video" | "audio">("audio");
  const [previewBusy, setPreviewBusy] = useState(false);
  const [playingKey, setPlayingKey] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    setDestination(destinationProp);
  }, [destinationProp]);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search.trim()), 380);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    if (tab === "instagram") setDestination("instagram");
    if (tab === "youtube") setDestination("youtube");
  }, [tab]);

  const query = useMemo(() => {
    const params = new URLSearchParams({
      tab,
      destination,
      limit: compact ? "18" : "30",
    });
    if (debouncedSearch) params.set("q", debouncedSearch);
    if (genre) params.set("genre", genre);
    if (mood) params.set("mood", mood);
    if (provider) params.set("provider", provider);
    if (channelId) params.set("channel_id", String(channelId));
    if (projectId) params.set("project_id", String(projectId));
    return params.toString();
  }, [tab, destination, debouncedSearch, genre, mood, provider, channelId, projectId, compact]);

  const discovery = useFetch<MusicDiscovery>(() => api(`/music/discover?${query}`), [query]);
  const providers = useFetch<{ providers: MusicProviderInfo[]; tabs: MusicTabInfo[] }>(
    () => api("/music/providers"),
    [],
  );
  const selections = useFetch<{ selections: MusicSelection[] }>(
    () =>
      api(
        `/music/selections?${new URLSearchParams({
          ...(projectId ? { project_id: String(projectId) } : {}),
          ...(videoId ? { video_id: String(videoId) } : {}),
          ...(channelId ? { channel_id: String(channelId) } : {}),
        }).toString()}`,
      ),
    [channelId, projectId, videoId],
  );

  const currentSelection = useMemo(
    () => (selections.data?.selections || []).find((item) => item.destination === destination) || null,
    [selections.data, destination],
  );

  const tabs = useMemo(() => {
    const list = discovery.data?.tabs || providers.data?.tabs || [];
    return list.filter((item) => item.available);
  }, [discovery.data, providers.data]);

  useEffect(() => {
    if (!tabs.length) return;
    if (!tabs.some((item) => item.key === tab)) setTab(tabs[0].key);
  }, [tabs, tab]);

  useEffect(() => {
    onSelectionChange?.(currentSelection);
  }, [currentSelection, onSelectionChange]);

  const stopPreview = useCallback(() => {
    audioRef.current?.pause();
    audioRef.current = null;
    setPlayingKey("");
  }, []);

  const playTrack = async (track: MusicTrackItem) => {
    if (playingKey === track.key) {
      stopPreview();
      return;
    }
    stopPreview();
    let src = track.preview_url;
    if (!src && track.preview_media) {
      src = await mediaUrl(track.preview_media.kind, track.preview_media.id);
    }
    if (!src) {
      toast.info("No preview available", "This source only permits selection inside its own app.");
      return;
    }
    const audio = new Audio(src);
    audioRef.current = audio;
    setPlayingKey(track.key);
    audio.onended = () => setPlayingKey("");
    audio.onerror = () => {
      setPlayingKey("");
      toast.error("Preview unavailable", "The provider preview could not be played.");
    };
    try {
      await audio.play();
    } catch {
      setPlayingKey("");
      toast.error("Preview blocked", "Your browser or the provider blocked playback. Try again.");
    }
  };

  const toggleFavorite = async (track: MusicTrackItem) => {
    try {
      await api("/music/favorites", {
        method: "POST",
        json: {
          provider: track.provider,
          provider_track_id: track.provider_track_id,
          track_db_id: track.track_db_id,
          title: track.title,
          artist: track.artist,
          artwork_url: track.artwork_url,
          preview_url: track.preview_url,
          duration: track.duration,
          license: track.license,
          license_url: track.license_url,
          metadata: track.metadata,
          remove: track.is_favorite,
        },
      });
      await discovery.reload(true);
      toast.success(track.is_favorite ? "Removed from favourites" : "Saved to favourites");
    } catch (error) {
      toast.error("Could not update favourites", errorMessage(error));
    }
  };

  const openEditor = (track: MusicTrackItem) => {
    stopPreview();
    if (track.state === "native_app_selection" || track.native_only) {
      void createNativeSelection(track);
      return;
    }
    setEditorTrack(track);
    setEditingSelection(null);
  };

  const createNativeSelection = async (track: MusicTrackItem) => {
    try {
      const created = await api<MusicSelection>("/music/selections", {
        method: "POST",
        json: {
          destination,
          provider: track.provider,
          provider_track_id: track.provider_track_id,
          track_db_id: track.track_db_id,
          channel_id: channelId,
          project_id: projectId,
          video_id: videoId,
          method: "native",
          replace: Boolean(currentSelection),
          created_from: "music_picker",
        },
      });
      await selections.reload(true);
      await discovery.reload(true);
      toast.success(
        "Native selection saved",
        created.handoff?.title || "Finish the music choice inside the official app.",
      );
    } catch (error) {
      toast.error("Could not save the native selection", errorMessage(error));
    }
  };

  const createNativeReminder = async () => {
    const providerKey =
      tab === "instagram" ? "instagram_audio" : tab === "youtube" ? "youtube_audio_library" : "meta_sound_collection";
    const label =
      tab === "instagram" ? "Instagram music" : tab === "youtube" ? "YouTube Shorts music" : "Meta Sound Collection";
    try {
      const created = await api<MusicSelection>("/music/selections", {
        method: "POST",
        json: {
          destination,
          provider: providerKey,
          provider_track_id: `native:${providerKey}`,
          channel_id: channelId,
          project_id: projectId,
          video_id: videoId,
          method: "native",
          rights_note: "Finish selection in the official app.",
          replace: Boolean(currentSelection),
          created_from: "native_guidance",
        },
      });
      await selections.reload(true);
      toast.success("Handoff saved", created.handoff?.body || "Finish music selection inside the official app.");
    } catch (error) {
      toast.error("Could not save the handoff", errorMessage(error));
    }
  };

  const previewSelection = async (selection: MusicSelection, seconds = 30) => {
    setPreviewBusy(true);
    try {
      const result = await api<{ mode: "video" | "audio"; selection: MusicSelection }>(
        `/music/selections/${selection.id}/preview`,
        {
          method: "POST",
          json: { video_id: videoId, seconds },
          timeout: 600_000,
        },
      );
      setPreviewMode(result.mode);
      setPreviewId(selection.id);
      setEditingSelection(result.selection);
      toast.success("Preview rendered", "Review the music against the generated video.");
    } catch (error) {
      toast.error("Could not render the preview", errorMessage(error));
    } finally {
      setPreviewBusy(false);
    }
  };

  const removeSelection = async (selection: MusicSelection) => {
    if (!window.confirm(`Remove the ${destination} music choice?`)) return;
    try {
      await api(`/music/selections/${selection.id}?confirm=true`, { method: "DELETE" });
      await selections.reload(true);
      setPreviewId(null);
      toast.success("Music choice removed");
    } catch (error) {
      toast.error("Could not remove the music choice", errorMessage(error));
    }
  };

  const guidance = discovery.data?.guidance || null;
  const items = discovery.data?.items || [];
  const activeProvider = (providers.data?.providers || []).find((item) => item.provider === provider);
  const needsCredential = (providers.data?.providers || []).filter(
    (item) => item.requires_credentials && !item.configured,
  );

  return (
    <div className="space-y-3">
      <Card className="p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[180px] flex-1">
            <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted/50" />
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search tracks, artists or moods…"
              className="pl-8"
            />
          </div>
          <Select value={destination} onChange={(event) => setDestination(event.target.value as typeof destination)} className="w-[150px]">
            {DESTINATIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
          <Select value={genre} onChange={(event) => setGenre(event.target.value)} className="w-[130px]">
            <option value="">Any genre</option>
            {GENRES.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </Select>
          <Select value={mood} onChange={(event) => setMood(event.target.value)} className="w-[130px]">
            <option value="">Any mood</option>
            {MOODS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </Select>
          <IconButton label="Music source settings" onClick={() => setSettingsOpen((value) => !value)}>
            <Settings2 size={15} />
          </IconButton>
        </div>
        <p className="mt-2 text-[10px] leading-relaxed text-muted">
          {DESTINATIONS.find((item) => item.value === destination)?.note} Music is stored separately for each
          destination and is never silently reused across platforms.
        </p>
      </Card>

      {settingsOpen ? (
        <ProviderSettings
          providers={providers.data?.providers || []}
          needsCredential={needsCredential}
          onChanged={async () => {
            await providers.reload(true);
            await discovery.reload(true);
          }}
        />
      ) : null}

      {currentSelection ? (
        <Card className="border-lavender/60 bg-lavender/10 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex min-w-0 items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-lavender/60 text-[#71618c]">
                <Music2 size={16} />
              </div>
              <div className="min-w-0">
                <p className="eyebrow">Current {destination} choice</p>
                <p className="mt-0.5 truncate text-[12.5px] font-bold">{currentSelection.track_title || "Native selection"}</p>
                <p className="mt-0.5 truncate text-[10.5px] text-muted">
                  {currentSelection.artist || "Official app"} · {currentSelection.provider.replace(/_/g, " ")} ·{" "}
                  {currentSelection.method === "native" ? "Native handoff" : "Embedded"}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone={currentSelection.status === "confirmed" || currentSelection.status === "ready" ? "sage" : "peach"}>
                {currentSelection.status.replace(/_/g, " ")}
              </Badge>
              {currentSelection.handoff?.url ? (
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<ExternalLink size={12} />}
                  onClick={() => void bridge.openExternal(currentSelection.handoff!.url)}
                >
                  {currentSelection.handoff.platform === "instagram" ? "Open Instagram" : "Open Studio"}
                </Button>
              ) : null}
              <Button size="sm" variant="secondary" loading={previewBusy} icon={<Play size={12} />} onClick={() => void previewSelection(currentSelection)}>
                Preview mix
              </Button>
              <IconButton label="Edit music selection" onClick={() => setEditingSelection(currentSelection)}>
                <SlidersHorizontal size={14} />
              </IconButton>
              <IconButton label="Remove music selection" onClick={() => void removeSelection(currentSelection)}>
                <Trash2 size={14} />
              </IconButton>
            </div>
          </div>
          {currentSelection.handoff?.required ? (
            <div className="mt-3 rounded-xl bg-peach/35 px-3 py-2 text-[10.5px] leading-relaxed text-[#8a5f48]">
              <strong>{currentSelection.handoff.title}.</strong> {currentSelection.handoff.body}
            </div>
          ) : null}
          {previewId === currentSelection.id ? (
            <div className="mt-3">
              {previewMode === "video" ? (
                <PreviewVideo selectionId={currentSelection.id} />
              ) : (
                <PreviewAudio selectionId={currentSelection.id} />
              )}
            </div>
          ) : null}
        </Card>
      ) : null}

      <div className="flex flex-wrap gap-1.5">
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            title={item.note}
            className={cn(
              "rounded-full border px-3 py-1.5 text-[11px] font-semibold transition",
              tab === item.key
                ? "border-ink/15 bg-white text-ink shadow-sm"
                : "border-ink/10 bg-white/40 text-muted hover:bg-white/70",
            )}
          >
            {item.label}
            {item.native ? <span className="ml-1.5 text-[8.5px] uppercase tracking-[0.08em] text-muted/60">app</span> : null}
          </button>
        ))}
        <Button size="sm" variant="ghost" icon={<RefreshCw size={12} />} onClick={() => void discovery.reload()}>
          Refresh
        </Button>
      </div>

      {discovery.loading ? (
        <div className="grid gap-2 sm:grid-cols-2">
          {[1, 2, 3, 4].map((index) => (
            <div key={index} className="skeleton h-[88px] rounded-2xl" />
          ))}
        </div>
      ) : guidance ? (
        <GuidancePanel
          guidance={guidance}
          canCreateReminder={Boolean(channelId || projectId || videoId)}
          onReminder={() => void createNativeReminder()}
          onOpen={() => void bridge.openExternal(guidance.url)}
        />
      ) : items.length === 0 ? (
        <Card className="p-2">
          <EmptyState
            compact
            icon={<Music2 size={20} />}
            title={tab === "trending" ? "No real trending source connected" : "No tracks in this view"}
            message={
              tab === "trending"
                ? "Katha only shows trending when a provider exposes a genuine popularity order. Connect Jamendo in music source settings."
                : activeProvider?.note || "Try another search, source or filter. Your local library and original audio are always available."
            }
          />
        </Card>
      ) : (
        <div className={cn("grid gap-2", compact ? "grid-cols-1" : "sm:grid-cols-2")}>
          {items.map((track) => (
            <TrackCard
              key={track.key}
              track={track}
              playing={playingKey === track.key}
              onPlay={() => void playTrack(track)}
              onFavorite={() => void toggleFavorite(track)}
              onUse={() => openEditor(track)}
            />
          ))}
        </div>
      )}

      {discovery.data?.errors?.length ? (
        <div className="rounded-xl bg-rose/20 px-3 py-2 text-[10.5px] leading-relaxed text-[#8f555b]">
          {discovery.data.errors.map((error) => (
            <p key={error}>{error}</p>
          ))}
        </div>
      ) : null}

      {editorTrack ? (
        <SelectionEditor
          track={editorTrack}
          selection={editingSelection}
          destination={destination}
          channelId={channelId}
          projectId={projectId}
          videoId={videoId}
          hasExisting={Boolean(currentSelection)}
          onClose={() => setEditorTrack(null)}
          onSaved={async (selection) => {
            setEditorTrack(null);
            setEditingSelection(null);
            await selections.reload(true);
            await discovery.reload(true);
            toast.success("Music saved", `${selection.track_title} is stored for ${destination}.`);
          }}
        />
      ) : null}

      {editingSelection && !editorTrack ? (
        <SelectionEditor
          track={null}
          selection={editingSelection}
          destination={destination}
          channelId={channelId}
          projectId={projectId}
          videoId={videoId}
          hasExisting
          onClose={() => {
            setEditingSelection(null);
            setPreviewId(null);
          }}
          onSaved={async (selection) => {
            setEditingSelection(selection);
            await selections.reload(true);
            toast.success("Selection updated", "The destination music settings were saved.");
          }}
        />
      ) : null}
    </div>
  );
}

function TrackCard({
  track,
  playing,
  onPlay,
  onFavorite,
  onUse,
}: {
  track: MusicTrackItem;
  playing: boolean;
  onPlay: () => void;
  onFavorite: () => void;
  onUse: () => void;
}) {
  const tone = STATE_TONES[track.state] || "neutral";
  return (
    <div className="group flex items-start gap-3 rounded-2xl border border-white/70 bg-white/50 p-3 transition hover:border-white hover:bg-white/80">
      <button
        type="button"
        onClick={onPlay}
        className="relative flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-gradient-to-br from-sage/70 to-powder/70 text-moss"
        aria-label={playing ? "Stop preview" : "Play preview"}
      >
        {track.artwork_url ? (
          <img src={track.artwork_url} alt="" className="absolute inset-0 h-full w-full object-cover" />
        ) : null}
        <span className="relative flex h-6 w-6 items-center justify-center rounded-full bg-white/85 shadow-sm">
          {playing ? <Pause size={11} /> : <Play size={11} />}
        </span>
      </button>
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="truncate text-[12px] font-bold">{track.title || "Untitled track"}</p>
            <p className="mt-0.5 truncate text-[10px] text-muted">
              {track.artist || "Unknown artist"} · {track.source_label || track.provider}
              {track.duration ? ` · ${formatDuration(track.duration)}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onFavorite}
            className={cn("shrink-0 rounded-full p-1 transition", track.is_favorite ? "text-[#b56c6c]" : "text-ink/25 hover:text-ink/60")}
            aria-label={track.is_favorite ? "Remove favourite" : "Save favourite"}
          >
            <Heart size={14} fill={track.is_favorite ? "currentColor" : "none"} />
          </button>
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <Badge tone={tone}>{track.state_label || track.state}</Badge>
          {track.license ? <Badge tone="neutral">{track.license}</Badge> : null}
          {track.popularity !== null && track.popularity !== undefined ? (
            <Badge tone="blue">Popularity {Math.round(track.popularity)}</Badge>
          ) : null}
        </div>
        <p className="mt-1.5 line-clamp-2 text-[9.5px] leading-relaxed text-muted/80">{track.state_detail}</p>
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <Button size="sm" variant="secondary" onClick={onUse}>
            {track.state === "native_app_selection" || track.native_only ? "Save handoff" : "Use track"}
          </Button>
          {track.source_url ? (
            <button
              type="button"
              onClick={() => void bridge.openExternal(track.source_url)}
              className="inline-flex items-center gap-1 text-[9.5px] font-semibold text-muted hover:text-ink"
            >
              <ExternalLink size={10} /> Source
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function GuidancePanel({
  guidance,
  canCreateReminder,
  onReminder,
  onOpen,
}: {
  guidance: MusicGuidance;
  canCreateReminder: boolean;
  onReminder: () => void;
  onOpen: () => void;
}) {
  return (
    <Card className="border-lavender/50 bg-lavender/10 p-4">
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-lavender/60 text-[#71618c]">
          <Info size={16} />
        </div>
        <div>
          <p className="text-[12.5px] font-bold">{guidance.title}</p>
          <p className="mt-1 text-[10.5px] leading-relaxed text-muted">{guidance.body}</p>
          <ol className="mt-2 list-decimal space-y-1 pl-4 text-[10.5px] leading-relaxed text-ink/70">
            {guidance.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" icon={<ExternalLink size={12} />} onClick={onOpen}>
              {guidance.action}
            </Button>
            {canCreateReminder ? (
              <Button size="sm" icon={<CheckCircle2 size={12} />} onClick={onReminder}>
                Save handoff reminder
              </Button>
            ) : null}
          </div>
          {guidance.never_substitute ? (
            <p className="mt-2 text-[9.5px] font-semibold text-[#8a5f48]">
              Katha will never substitute another track for this destination.
            </p>
          ) : null}
        </div>
      </div>
    </Card>
  );
}

function ProviderSettings({
  providers,
  needsCredential,
  onChanged,
}: {
  providers: MusicProviderInfo[];
  needsCredential: MusicProviderInfo[];
  onChanged: () => Promise<void>;
}) {
  const toast = useToast();
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const save = async (provider: string) => {
    const value = (values[provider] || "").trim();
    if (!value) return;
    setBusy(provider);
    try {
      await api(`/music/providers/${provider}`, { method: "PATCH", json: { credential_value: value } });
      setValues((current) => ({ ...current, [provider]: "" }));
      await onChanged();
      toast.success("Music source connected");
    } catch (error) {
      toast.error("Could not save the credential", errorMessage(error));
    } finally {
      setBusy("");
    }
  };
  return (
    <Card className="p-4">
      <p className="eyebrow">Music sources</p>
      <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
        Only official APIs are searched. Instagram, YouTube Audio Library and Meta Sound Collection are native/manual
        selections and are never scraped or downloaded.
      </p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {providers.map((provider) => (
          <div key={provider.provider} className="rounded-xl border border-ink/[0.06] bg-white/55 p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[11px] font-bold">{provider.label}</p>
              <Badge tone={provider.configured ? "sage" : provider.native_only ? "lavender" : "peach"}>
                {provider.native_only ? "Native app" : provider.configured ? "Connected" : "Needs setup"}
              </Badge>
            </div>
            <p className="mt-1 text-[9.5px] leading-relaxed text-muted">{provider.note}</p>
            {provider.requires_credentials && !provider.configured ? (
              <div className="mt-2 flex gap-1.5">
                <Input
                  type="password"
                  value={values[provider.provider] || ""}
                  onChange={(event) => setValues((current) => ({ ...current, [provider.provider]: event.target.value }))}
                  placeholder={provider.provider === "jamendo" ? "Jamendo client ID" : "API key"}
                  className="h-8 text-[11px]"
                />
                <Button size="sm" loading={busy === provider.provider} onClick={() => void save(provider.provider)}>
                  Save
                </Button>
              </div>
            ) : null}
            {provider.docs_url ? (
              <button
                type="button"
                onClick={() => void bridge.openExternal(provider.docs_url)}
                className="mt-2 inline-flex items-center gap-1 text-[9px] font-semibold text-muted hover:text-ink"
              >
                <ExternalLink size={10} /> Official docs
              </button>
            ) : null}
            {provider.last_error ? <p className="mt-1 text-[9px] text-[#a95f66]">{provider.last_error}</p> : null}
          </div>
        ))}
      </div>
      {needsCredential.length ? (
        <p className="mt-2 text-[9.5px] text-muted/70">
          Credentials are stored in Windows Credential Manager, never in the database.
        </p>
      ) : null}
    </Card>
  );
}

function SelectionEditor({
  track,
  selection,
  destination,
  channelId,
  projectId,
  videoId,
  hasExisting,
  onClose,
  onSaved,
}: {
  track: MusicTrackItem | null;
  selection: MusicSelection | null;
  destination: "local" | "youtube" | "instagram" | string;
  channelId: number | null;
  projectId: number | null;
  videoId: number | null;
  hasExisting: boolean;
  onClose: () => void;
  onSaved: (selection: MusicSelection) => Promise<void>;
}) {
  const toast = useToast();
  const isNew = Boolean(track);
  const duration = Number(track?.duration || selection?.duration || 0);
  const [start, setStart] = useState(String(selection?.start_time ?? 0));
  const [end, setEnd] = useState(String(selection?.end_time || duration || 0));
  const [volume, setVolume] = useState(String(Math.round((selection?.volume ?? 0.22) * 100)));
  const [fadeIn, setFadeIn] = useState(String(selection?.fade_in ?? 0.8));
  const [fadeOut, setFadeOut] = useState(String(selection?.fade_out ?? 1.2));
  const [ducking, setDucking] = useState(selection?.ducking ?? true);
  const [rights, setRights] = useState(selection?.rights_note || track?.rights_note || "");
  const [materialize, setMaterialize] = useState(Boolean(track?.download_allowed && track?.provider !== "my_library"));
  const [saving, setSaving] = useState(false);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewReady, setPreviewReady] = useState(Boolean(selection?.id && selection?.render_status === "preview_ready"));
  const [previewMode, setPreviewMode] = useState<"video" | "audio">("audio");

  const canPreview = Boolean(selection?.id || isNew) && (track?.download_allowed || track?.provider === "original_audio" || selection?.audio_asset_id || selection?.dialogue_line_id || selection?.provider === "original_audio");
  const nativeOnly = Boolean(track?.native_only || track?.state === "native_app_selection");

  const save = async () => {
    setSaving(true);
    try {
      const payload = {
        destination,
        start_time: Math.max(0, Number(start) || 0),
        end_time: Math.max(0, Number(end) || 0),
        volume: Math.max(0, Math.min(1, Number(volume) / 100)),
        fade_in: Math.max(0, Number(fadeIn) || 0),
        fade_out: Math.max(0, Number(fadeOut) || 0),
        ducking,
        rights_note: rights,
      };
      let saved: MusicSelection;
      if (isNew && track) {
        saved = await api<MusicSelection>("/music/selections", {
          method: "POST",
          json: {
            ...payload,
            provider: track.provider,
            provider_track_id: track.provider_track_id,
            track_db_id: track.track_db_id,
            audio_asset_id: track.local_asset_id,
            channel_id: channelId,
            project_id: projectId,
            video_id: videoId,
            materialize,
            replace: hasExisting,
            created_from: "music_picker",
          },
          timeout: 600_000,
        });
      } else if (selection) {
        saved = await api<MusicSelection>(`/music/selections/${selection.id}`, {
          method: "PATCH",
          json: payload,
        });
      } else {
        throw new Error("No track is selected.");
      }
      await onSaved(saved);
    } catch (error) {
      toast.error("Could not save the music choice", errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const preview = async () => {
    if (!selection?.id) {
      toast.info("Save first", "Save the music choice, then render a preview against the generated video.");
      return;
    }
    setPreviewBusy(true);
    try {
      const result = await api<{ mode: "video" | "audio" }>(`/music/selections/${selection.id}/preview`, {
        method: "POST",
        json: { video_id: videoId, seconds: 30 },
        timeout: 600_000,
      });
      setPreviewMode(result.mode);
      setPreviewReady(true);
      toast.success("Preview rendered");
    } catch (error) {
      toast.error("Could not render the preview", errorMessage(error));
    } finally {
      setPreviewBusy(false);
    }
  };

  return (
    <Modal
      open
      onClose={onClose}
      title={isNew ? "Use this track" : "Music selection"}
      description={
        isNew
          ? "Set the segment, volume, fades and voiceover ducking for this destination."
          : "Edit the destination-specific music settings. Existing scripts and renders are not rewritten."
      }
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          {canPreview && selection?.id ? (
            <Button variant="secondary" loading={previewBusy} icon={<Play size={13} />} onClick={() => void preview()}>
              Preview against video
            </Button>
          ) : null}
          {!nativeOnly ? (
            <Button loading={saving} icon={<Check size={13} />} onClick={() => void save()}>
              {isNew ? "Save for " + destination : "Save changes"}
            </Button>
          ) : null}
        </>
      }
    >
      <div className="space-y-4">
        <div className="rounded-xl bg-white/60 p-3">
          <p className="text-[12px] font-bold">{track?.title || selection?.track_title}</p>
          <p className="mt-0.5 text-[10.5px] text-muted">
            {track?.artist || selection?.artist} · {track?.source_label || selection?.provider} ·{" "}
            {duration ? formatDuration(duration) : "Duration unknown"}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Badge tone="lavender">{destination}</Badge>
            {track?.state_label || selection?.status ? (
              <Badge tone={STATE_TONES[track?.state || ""] || "neutral"}>{track?.state_label || selection?.status}</Badge>
            ) : null}
            {track?.license || selection?.license ? <Badge tone="neutral">{track?.license || selection?.license}</Badge> : null}
          </div>
          {track?.state_detail ? <p className="mt-2 text-[10px] leading-relaxed text-muted">{track.state_detail}</p> : null}
        </div>

        {nativeOnly ? (
          <div className="rounded-xl bg-peach/35 px-3 py-2.5 text-[11px] leading-relaxed text-[#8a5f48]">
            This provider only allows selection in its own app. Save the handoff, then choose the exact track in the
            official composer. Katha will not download it or substitute another track.
          </div>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Segment start (seconds)">
                <Input type="number" min={0} value={start} onChange={(event) => setStart(event.target.value)} />
              </Field>
              <Field label="Segment end (seconds)" hint={duration ? `Track length: ${formatDuration(duration)}` : undefined}>
                <Input type="number" min={0} value={end} onChange={(event) => setEnd(event.target.value)} />
              </Field>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={`Volume — ${volume}%`}>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={volume}
                  onChange={(event) => setVolume(event.target.value)}
                  className="w-full accent-[#718a70]"
                />
              </Field>
              <Field label="Voiceover ducking" hint="Lower the music automatically under narration.">
                <div className="flex h-10 items-center">
                  <Toggle checked={ducking} onChange={setDucking} label="Duck music under voiceover" />
                </div>
              </Field>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Fade in (seconds)">
                <Input type="number" min={0} value={fadeIn} onChange={(event) => setFadeIn(event.target.value)} />
              </Field>
              <Field label="Fade out (seconds)">
                <Input type="number" min={0} value={fadeOut} onChange={(event) => setFadeOut(event.target.value)} />
              </Field>
            </div>
            <Field label="Rights note" hint="Keep the licence or attribution with the production.">
              <Textarea value={rights} onChange={(event) => setRights(event.target.value)} rows={2} />
            </Field>
            {isNew && track?.download_allowed ? (
              <div className="flex items-start justify-between gap-4 rounded-xl bg-sage/20 p-3">
                <div>
                  <p className="text-[11px] font-bold text-ink/80">Download licensed audio</p>
                  <p className="mt-0.5 text-[10px] leading-relaxed text-muted">
                    Katha will save the provider file into My Library so it can be mixed and previewed. Only providers
                    that explicitly allow download are offered.
                  </p>
                </div>
                <Toggle checked={materialize} onChange={setMaterialize} label="Download licensed audio" />
              </div>
            ) : null}
          </>
        )}

        {previewReady && selection?.id ? (
          <div>
            <p className="eyebrow mb-1.5">Preview against the generated video</p>
            {previewMode === "video" ? (
              <PreviewVideo selectionId={selection.id} />
            ) : (
              <PreviewAudio selectionId={selection.id} />
            )}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}

function PreviewVideo({ selectionId }: { selectionId: number }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let active = true;
    mediaUrl("music-preview", selectionId).then((url) => {
      if (active) setSrc(`${url}&v=${Date.now()}`);
    });
    return () => {
      active = false;
    };
  }, [selectionId]);
  return src ? <video controls src={src} className="max-h-[320px] w-full rounded-xl bg-black" /> : null;
}

function PreviewAudio({ selectionId }: { selectionId: number }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let active = true;
    mediaUrl("music-preview", selectionId).then((url) => {
      if (active) setSrc(`${url}&v=${Date.now()}`);
    });
    return () => {
      active = false;
    };
  }, [selectionId]);
  return src ? <audio controls src={src} className="w-full" /> : null;
}
