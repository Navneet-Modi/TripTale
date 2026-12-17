"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  ArrowDown,
  ArrowUp,
  BookOpen,
  Check,
  Clapperboard,
  Cpu,
  Download,
  Film,
  Image as ImageIcon,
  Layers,
  Maximize2,
  Music,
  Plus,
  Sparkles,
  Trash2,
  Volume2,
  Wand2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import {
  ApiClientError,
  autoCreateHighlightReel,
  createHighlightCollection,
  deleteHighlightArtifact,
  deleteHighlightCollection,
  generateHighlightExport,
  listTripHighlights,
  resolveApiAssetUrl,
  updateHighlightCollection,
  type AIProvider,
  type AudioMode,
  type ExportArtifactResponse,
  type ExportFormat,
  type HighlightCollectionResponse,
  type HighlightItemInput,
  type HighlightTheme,
  type MediaItemResponse,
  type MusicMood,
  type SocialPlatform,
  type StopDetailResponse,
  type StudioThemeId,
  type TripRole,
} from "@/lib/api-client";

const STUDIO_THEMES_UI: { id: StudioThemeId | "auto"; label: string }[] = [
  { id: "auto", label: "Theme: Auto (Palette + AI)" },
  { id: "cobalt_morning", label: "Cobalt Morning" },
  { id: "warm_heritage", label: "Warm Heritage" },
  { id: "coastal_breeze", label: "Coastal Breeze" },
  { id: "forest_mist", label: "Forest & Mist" },
  { id: "nocturne_neon", label: "Nocturne Neon" },
  { id: "vintage_film", label: "Vintage Film 35mm" },
  { id: "minimalist_gallery", label: "Minimalist Gallery" },
  { id: "scrapbook_postcard", label: "Scrapbook Postcard" },
];
import {
  motionSprings,
  motionVariants,
  reducedMotionTransition,
  resolveMotionVariants,
} from "@/lib/motion-tokens";

interface HighlightsWorkspaceProps {
  tripId: string;
  myRole: TripRole;
  photos: MediaItemResponse[];
  stops: StopDetailResponse[];
  onCountChanged?: (count: number) => void;
}

const THEMES: { value: HighlightTheme; label: string; desc: string }[] = [
  {
    value: "clean_editorial",
    label: "Clean Editorial",
    desc: "Warm ivory paper & terracotta ink",
  },
  {
    value: "warm_postcard",
    label: "Warm Postcard",
    desc: "Sun-baked parchment travel tones",
  },
  {
    value: "nostalgic_film",
    label: "Nostalgic Film",
    desc: "Dark cinema matte & warm amber",
  },
];

const SOCIAL_PLATFORMS: { id: SocialPlatform; label: string; ratio: string }[] = [
  { id: "instagram_reels", label: "Instagram Reels", ratio: "9:16" },
  { id: "tiktok", label: "TikTok", ratio: "9:16" },
  { id: "square_feed", label: "Feed Square", ratio: "1:1" },
];

const AUDIO_MODES: { id: AudioMode; label: string }[] = [
  { id: "music_and_sfx", label: "Music + Sound FX" },
  { id: "music_only", label: "Music Only" },
  { id: "sfx_only", label: "Sound FX Only" },
];

const MUSIC_MOODS: { id: MusicMood; label: string }[] = [
  { id: "warm_acoustic", label: "Warm Acoustic" },
  { id: "upbeat_wanderlust", label: "Upbeat Beat-Sync" },
  { id: "lofi_chill", label: "Lo-Fi Chill" },
  { id: "cinematic_ambient", label: "Cinematic Swell" },
  { id: "none", label: "Silent" },
];

const AI_DIRECTORS: { id: AIProvider; label: string }[] = [
  { id: "auto", label: "Auto Best (Gemini → OpenRouter)" },
  { id: "gemini", label: "Gemini 3 Flash Vision" },
  { id: "openrouter", label: "OpenRouter Vision (Free)" },
  { id: "groq", label: "Groq Storyteller" },
];

const PRINT_EXPORTS: { format: ExportFormat; label: string; badge: string }[] = [
  { format: "photo_frame_png", label: "Wall Frame", badge: "PNG" },
  { format: "summary_card_png", label: "Trip Postcard", badge: "PNG" },
  { format: "story_9x16_png", label: "Story Poster", badge: "PNG" },
];

export function HighlightsWorkspace({
  tripId,
  myRole,
  photos,
  stops,
  onCountChanged,
}: HighlightsWorkspaceProps) {
  const prefersReducedMotion = useReducedMotion();
  const canEdit = myRole === "owner" || myRole === "contributor";
  const fadeVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);

  const visiblePhotos = useMemo(
    () => photos.filter((p) => !p.is_hidden && p.processing_status === "ready"),
    [photos],
  );

  const stopIdByMedia = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of stops) {
      for (const m of s.media) {
        map.set(m.id, s.id);
      }
    }
    return map;
  }, [stops]);

  const [collections, setCollections] = useState<HighlightCollectionResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Platform-first AI video controls (per collection or shared defaults)
  const [selectedPlatform, setSelectedPlatform] = useState<SocialPlatform>("instagram_reels");
  const [selectedMood, setSelectedMood] = useState<MusicMood>("warm_acoustic");
  const [selectedAudioMode, setSelectedAudioMode] = useState<AudioMode>("music_and_sfx");
  const [selectedAiProvider, setSelectedAiProvider] = useState<AIProvider>("auto");
  const [selectedStudioTheme, setSelectedStudioTheme] = useState<StudioThemeId | "auto">("auto");
  const [autoBusy, setAutoBusy] = useState(false);
  const [autoStartedAt, setAutoStartedAt] = useState<number | null>(null);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [previewArtifact, setPreviewArtifact] = useState<{
    artifact: ExportArtifactResponse;
    label: string;
  } | null>(null);

  // Builder form state (create or edit)
  const [builderOpen, setBuilderOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [theme, setTheme] = useState<HighlightTheme>("clean_editorial");
  const [selectedItems, setSelectedItems] = useState<HighlightItemInput[]>([]);

  const loadHighlights = useCallback(async () => {
    try {
      const items = await listTripHighlights(tripId);
      setCollections((prev) => {
        if (prev.length === 0) return items;
        const prevById = new Map(prev.map((c) => [c.id, c]));
        let changed = prev.length !== items.length;
        const merged = items.map((nextCol, idx) => {
          const prevCol = prevById.get(nextCol.id);
          if (!prevCol || prev[idx]?.id !== nextCol.id) {
            changed = true;
            return nextCol;
          }
          const prevArtsById = new Map(prevCol.artifacts.map((a) => [a.id, a]));
          let artsChanged = prevCol.artifacts.length !== nextCol.artifacts.length;
          const mergedArts = nextCol.artifacts.map((nextArt, aIdx) => {
            const prevArt = prevArtsById.get(nextArt.id);
            // Keep exact artifact object & download_url if ready/unchanged so <video> and <img> never reload while another export renders.
            if (
              prevArt &&
              prevCol.artifacts[aIdx]?.id === nextArt.id &&
              prevArt.status === nextArt.status &&
              prevArt.status === "ready" &&
              prevArt.updated_at === nextArt.updated_at &&
              prevArt.error_message === nextArt.error_message
            ) {
              return prevArt;
            }
            artsChanged = true;
            return nextArt;
          });
          if (!artsChanged && prevCol.updated_at === nextCol.updated_at) {
            return prevCol;
          }
          changed = true;
          return { ...nextCol, artifacts: mergedArts };
        });
        return changed ? merged : prev;
      });
      onCountChanged?.(items.length);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not load studio collections");
    } finally {
      setLoading(false);
    }
  }, [onCountChanged, tripId]);

  useEffect(() => {
    void loadHighlights();
  }, [loadHighlights]);

  const activeExport = useMemo(() => {
    for (const col of collections) {
      for (const art of col.artifacts) {
        if (art.status === "queued" || art.status === "processing") {
          return { artifact: art, collection: col };
        }
      }
    }
    return null;
  }, [collections]);

  const hasPendingArtifact = activeExport !== null;
  const isGenerating = autoBusy || busy || hasPendingArtifact;

  useEffect(() => {
    if (!hasPendingArtifact) return;
    const timer = setInterval(() => {
      void loadHighlights();
    }, 1800);
    return () => clearInterval(timer);
  }, [hasPendingArtifact, loadHighlights]);

  useEffect(() => {
    if (!hasPendingArtifact && !autoBusy) return;
    setNowMs(Date.now());
    const tick = setInterval(() => {
      setNowMs(Date.now());
    }, 500);
    return () => clearInterval(tick);
  }, [hasPendingArtifact, autoBusy]);

  function getProgressMetrics(
    format: ExportFormat | "auto_pick",
    clipCount: number,
    createdAtIso: string | null,
  ) {
    const estSec =
      format === "auto_pick"
        ? 30
        : format === "social_reel_mp4"
          ? Math.min(75, Math.max(22, Math.round(14 + Math.min(clipCount, 24) * 2.2)))
          : format === "photo_frame_png"
            ? 16
            : 14;
    const startedMs = createdAtIso
      ? Date.parse(createdAtIso)
      : (autoStartedAt ?? nowMs);
    const elapsedSec = Math.max(0, Math.floor((nowMs - (Number.isFinite(startedMs) ? startedMs : nowMs)) / 1000));
    const ratio = elapsedSec / estSec;
    const pct =
      ratio <= 0.85
        ? Math.max(6, Math.round((ratio / 0.85) * 82))
        : Math.min(95, 82 + Math.round((1 - Math.exp(-(ratio - 0.85) * 2.2)) * 13));
    const remainingSec = Math.max(0, estSec - elapsedSec);
    return { estSec, elapsedSec, pct, remainingSec };
  }

  function flashNotice(msg: string) {
    setNotice(msg);
    setTimeout(() => setNotice(null), 3200);
  }

  function openCreateForm() {
    setEditingId(null);
    setTitle("");
    setSubtitle("");
    setTheme("clean_editorial");
    const starter = visiblePhotos.slice(0, 6).map((p) => ({
      media_id: p.id,
      stop_id: stopIdByMedia.get(p.id) ?? null,
      caption_override: p.caption ?? null,
    }));
    setSelectedItems(starter);
    setBuilderOpen(true);
  }

  function openEditForm(col: HighlightCollectionResponse) {
    setEditingId(col.id);
    setTitle(col.title);
    setSubtitle(col.subtitle ?? "");
    setTheme(col.theme);
    setSelectedItems(
      col.items.map((item) => ({
        media_id: item.media_id,
        stop_id: item.stop_id ?? null,
        caption_override: item.caption_override ?? null,
      })),
    );
    setBuilderOpen(true);
  }

  function toggleMediaPick(photo: MediaItemResponse) {
    setSelectedItems((prev) => {
      if (prev.some((i) => i.media_id === photo.id)) {
        return prev.filter((i) => i.media_id !== photo.id);
      }
      if (prev.length >= 24) return prev;
      return [
        ...prev,
        {
          media_id: photo.id,
          stop_id: stopIdByMedia.get(photo.id) ?? null,
          caption_override: photo.caption ?? null,
        },
      ];
    });
  }

  function moveSelected(index: number, delta: -1 | 1) {
    const target = index + delta;
    if (target < 0 || target >= selectedItems.length) return;
    setSelectedItems((prev) => {
      const copy = [...prev];
      [copy[index], copy[target]] = [copy[target], copy[index]];
      return copy;
    });
  }

  async function handleSaveCollection(event: FormEvent) {
    event.preventDefault();
    if (!title.trim() || selectedItems.length === 0) {
      setError("Enter a reel title and choose at least one photo.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (editingId) {
        await updateHighlightCollection(editingId, {
          title: title.trim(),
          subtitle: subtitle.trim() || null,
          theme,
          items: selectedItems,
        });
        flashNotice("Updated reel & print collection.");
      } else {
        await createHighlightCollection(tripId, {
          title: title.trim(),
          subtitle: subtitle.trim() || null,
          theme,
          items: selectedItems,
        });
        flashNotice("Created reel & print collection.");
      }
      setBuilderOpen(false);
      await loadHighlights();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not save collection");
    } finally {
      setBusy(false);
    }
  }

  async function handleAutoCurateReel() {
    if (isGenerating) return;
    setAutoBusy(true);
    setAutoStartedAt(Date.now());
    setError(null);
    try {
      await autoCreateHighlightReel(tripId, {
        platform: selectedPlatform,
        music_mood: selectedMood,
        audio_mode: selectedAudioMode,
        ai_provider: selectedAiProvider,
        studio_theme_id: selectedStudioTheme === "auto" ? null : selectedStudioTheme,
      });
      await loadHighlights();
      flashNotice(
        "AI picked your best photos, scaled the edit duration to your gallery, and is rendering 1080p MP4…",
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not auto-curate reel");
    } finally {
      setAutoBusy(false);
      setAutoStartedAt(null);
    }
  }

  async function handleGenerateSocialVideo(collectionId: string) {
    if (isGenerating) return;
    setBusy(true);
    setError(null);
    try {
      await generateHighlightExport(collectionId, {
        export_format: "social_reel_mp4",
        platform: selectedPlatform,
        music_mood: selectedMood,
        audio_mode: selectedAudioMode,
        ai_provider: selectedAiProvider,
        studio_theme_id: selectedStudioTheme === "auto" ? null : selectedStudioTheme,
      });
      await loadHighlights();
      flashNotice("Rendering 1080p beat-synced edit with music & SFX…");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not render AI video reel");
    } finally {
      setBusy(false);
    }
  }

  async function handleGeneratePrintExport(collectionId: string, format: ExportFormat) {
    if (isGenerating) return;
    setBusy(true);
    setError(null);
    try {
      await generateHighlightExport(collectionId, {
        export_format: format,
        ai_provider: selectedAiProvider,
        studio_theme_id: selectedStudioTheme === "auto" ? null : selectedStudioTheme,
      });
      await loadHighlights();
      flashNotice("Running Blueprint-guided 4-Agent AI & Playwright Chromium renderer…");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not queue print export");
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(collectionId: string) {
    if (!window.confirm("Delete this reel collection and its generated videos & posters?")) return;
    setBusy(true);
    setError(null);
    try {
      await deleteHighlightCollection(collectionId);
      await loadHighlights();
      flashNotice("Deleted collection.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not delete collection");
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteArtifact(artifactId: string) {
    if (!window.confirm("Delete this generated file permanently?")) return;
    setBusy(true);
    setError(null);
    try {
      await deleteHighlightArtifact(artifactId);
      setPreviewArtifact((prev) => (prev?.artifact.id === artifactId ? null : prev));
      await loadHighlights();
      flashNotice("Deleted generated file.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not delete generated file");
    } finally {
      setBusy(false);
    }
  }

  const photoById = useMemo(() => {
    const map = new Map<string, MediaItemResponse>();
    photos.forEach((p) => map.set(p.id, p));
    return map;
  }, [photos]);

  return (
    <section className="space-y-5 pb-14">
      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50/90 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="inline-flex w-full items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/90 px-4 py-3 text-sm text-emerald-800">
          <Check className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-[28px] px-6 py-4">
        <div>
          <h2 className="font-display text-2xl font-medium tracking-tight text-stone-900">
            AI Reels &amp; Print Studio
          </h2>
          <p className="text-xs text-[var(--ink-muted)] sm:text-sm">
            Let AI pick and sequence your best photos into a beat-cut 1080p edit, or manually select shots below.
          </p>
        </div>

        {canEdit && visiblePhotos.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={isGenerating}
              title={
                isGenerating
                  ? "Wait for the current reel or poster render to finish"
                  : "Let AI pick and sequence your best photos"
              }
              onClick={() => void handleAutoCurateReel()}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-terracotta)] px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-55"
            >
              <Wand2 className="h-3.5 w-3.5" />
              <span>
                {autoBusy
                  ? "AI Selecting Shots…"
                  : hasPendingArtifact
                    ? "Render in Progress…"
                    : "AI Auto-Pick & Edit Reel"}
              </span>
            </button>
            <button
              type="button"
              onClick={() => (builderOpen ? setBuilderOpen(false) : openCreateForm())}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white/90 px-4 py-2 text-xs font-semibold text-stone-800 shadow-2xs transition hover:border-stone-400"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>{builderOpen ? "Close Manual Picker" : "Manual Pick Photos"}</span>
            </button>
          </div>
        )}
      </div>

      {canEdit && visiblePhotos.length > 0 && (
        <div className="glass-panel flex flex-wrap items-center gap-2.5 rounded-3xl px-5 py-3">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">
            Edit Setup:
          </span>
          {SOCIAL_PLATFORMS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setSelectedPlatform(p.id)}
              className={`rounded-full px-3 py-1 text-[11px] font-medium transition ${
                selectedPlatform === p.id
                  ? "bg-stone-900 text-white shadow-xs"
                  : "border border-[var(--border-warm)] bg-white text-stone-700 hover:border-stone-400"
              }`}
            >
              {p.label} · {p.ratio}
            </button>
          ))}
          <select
            value={selectedMood}
            onChange={(e) => setSelectedMood(e.target.value as MusicMood)}
            aria-label="Music mood"
            className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
          >
            {MUSIC_MOODS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
          <select
            value={selectedAudioMode}
            onChange={(e) => setSelectedAudioMode(e.target.value as AudioMode)}
            aria-label="Audio mode"
            className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
          >
            {AUDIO_MODES.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
              </option>
            ))}
          </select>
          <select
            value={selectedAiProvider}
            onChange={(e) => setSelectedAiProvider(e.target.value as AIProvider)}
            aria-label="AI Director model"
            className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
          >
            {AI_DIRECTORS.map((d) => (
              <option key={d.id} value={d.id}>
                {d.label}
              </option>
            ))}
          </select>
          <select
            value={selectedStudioTheme}
            onChange={(e) => setSelectedStudioTheme(e.target.value as StudioThemeId | "auto")}
            aria-label="Studio editorial theme"
            className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
          >
            {STUDIO_THEMES_UI.map((t) => (
              <option key={t.id} value={t.id}>
                {t.label}
              </option>
            ))}
          </select>
        </div>
      )}

      {(autoBusy || activeExport) && (() => {
        const format = activeExport ? activeExport.artifact.export_format : "auto_pick";
        const label = activeExport
          ? activeExport.artifact.export_format === "social_reel_mp4"
            ? "1080p AI Video Reel"
            : (PRINT_EXPORTS.find((f) => f.format === activeExport.artifact.export_format)?.label ??
              "Print Export")
          : "AI Auto-Pick & 1080p Reel";
        const metrics = getProgressMetrics(
          format,
          activeExport?.collection.items.length ?? visiblePhotos.length,
          activeExport?.artifact.created_at ?? null,
        );
        return (
          <div
            role="status"
            aria-live="polite"
            className="glass-panel space-y-2.5 rounded-3xl border border-amber-300/80 bg-amber-50/75 px-5 py-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 animate-pulse text-[var(--accent-terracotta)]" />
                <span className="text-xs font-semibold text-stone-900">
                  Generating {label}
                  {activeExport ? ` — ${activeExport.collection.title}` : "…"}
                </span>
                <span className="rounded-full bg-amber-200/80 px-2 py-0.5 text-[10px] font-semibold uppercase text-amber-950">
                  {activeExport ? activeExport.artifact.status : "curating"}
                </span>
              </div>
              <span className="font-mono text-[11px] font-medium text-stone-700">
                {metrics.elapsedSec}s elapsed ·{" "}
                {metrics.remainingSec > 0
                  ? `~${metrics.remainingSec}s left`
                  : "Finalizing…"}
              </span>
            </div>

            <div className="h-2 w-full overflow-hidden rounded-full bg-stone-200">
              <div
                className="h-full rounded-full bg-[var(--accent-terracotta)] transition-all duration-500 ease-out"
                style={{ width: `${metrics.pct}%` }}
              />
            </div>

            <p className="text-[11px] text-stone-600">
              One export runs at a time to protect server memory (~{metrics.estSec}s estimated). Other
              generate buttons unlock automatically as soon as this finishes.
            </p>
          </div>
        );
      })()}

      <AnimatePresence>
        {builderOpen && canEdit && (
          <motion.form
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: -10 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
            onSubmit={handleSaveCollection}
            className="glass-panel space-y-5 rounded-[28px] p-5 sm:p-6"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">
                  Story / Book Title
                </label>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Autumn Kyoto Wanderlust"
                  className="w-full rounded-xl border border-[var(--border-warm)] bg-white/90 px-3 py-2 text-sm text-stone-900"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">
                  Subtitle / Opening Line
                </label>
                <input
                  type="text"
                  value={subtitle}
                  onChange={(e) => setSubtitle(e.target.value)}
                  placeholder="Bamboo mornings, shrines & ramen"
                  className="w-full rounded-xl border border-[var(--border-warm)] bg-white/90 px-3 py-2 text-sm text-stone-900"
                />
              </div>
            </div>

            <div>
              <span className="mb-2 block text-xs font-medium text-stone-700">Visual Look</span>
              <div className="grid gap-2.5 sm:grid-cols-3">
                {THEMES.map((t) => (
                  <button
                    key={t.value}
                    type="button"
                    onClick={() => setTheme(t.value)}
                    className={`rounded-2xl border p-3 text-left transition ${
                      theme === t.value
                        ? "border-[var(--accent-terracotta)] bg-amber-50/80 ring-2 ring-[var(--accent-terracotta)]/20"
                        : "border-[var(--border-warm)] bg-white/80 hover:border-stone-400"
                    }`}
                  >
                    <p className="text-xs font-semibold text-stone-900">{t.label}</p>
                    <p className="mt-0.5 text-[11px] text-[var(--ink-muted)]">{t.desc}</p>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-medium text-stone-700">
                  Select Clips &amp; Pages ({selectedItems.length} chosen)
                </span>
                <span className="text-[11px] text-[var(--ink-muted)]">
                  First photo sets your opening shot &amp; book cover
                </span>
              </div>
              <div className="grid max-h-52 grid-cols-4 gap-2 overflow-y-auto rounded-2xl border border-[var(--border-warm)] bg-white/60 p-2.5 sm:grid-cols-6">
                {visiblePhotos.map((p) => {
                  const pickedIdx = selectedItems.findIndex((i) => i.media_id === p.id);
                  const picked = pickedIdx >= 0;
                  const thumb = resolveApiAssetUrl(p.thumb_url);
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => toggleMediaPick(p)}
                      className={`relative aspect-square overflow-hidden rounded-xl border-2 transition ${
                        picked
                          ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/25"
                          : "border-transparent opacity-80 hover:opacity-100"
                      }`}
                    >
                      {thumb ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={thumb}
                          alt={p.original_filename}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <ImageIcon className="m-auto h-5 w-5 text-stone-400" />
                      )}
                      {picked && (
                        <span className="absolute top-1 right-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--accent-terracotta)] px-1 text-[10px] font-bold text-white">
                          {pickedIdx + 1}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {selectedItems.length > 0 && (
              <div className="space-y-2">
                <span className="block text-xs font-medium text-stone-700">
                  Sequence &amp; Overlay Captions
                </span>
                <div className="grid gap-2 sm:grid-cols-2">
                  {selectedItems.map((item, idx) => {
                    const photo = photoById.get(item.media_id);
                    const thumb = resolveApiAssetUrl(photo?.thumb_url);
                    return (
                      <div
                        key={item.media_id}
                        className="flex items-center gap-2 rounded-2xl border border-[var(--border-warm)] bg-white/85 p-2"
                      >
                        {thumb && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={thumb}
                            alt=""
                            className="h-10 w-10 shrink-0 rounded-xl object-cover"
                          />
                        )}
                        <input
                          type="text"
                          value={item.caption_override ?? ""}
                          onChange={(e) => {
                            const val = e.target.value;
                            setSelectedItems((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, caption_override: val } : row,
                              ),
                            );
                          }}
                          placeholder={`Caption for scene #${idx + 1}`}
                          className="min-w-0 flex-1 rounded-xl border border-[var(--border-warm)] bg-white px-2.5 py-1 text-xs text-stone-900"
                        />
                        <button
                          type="button"
                          disabled={idx === 0}
                          onClick={() => moveSelected(idx, -1)}
                          className="rounded-lg border border-[var(--border-warm)] p-1 text-stone-600 disabled:opacity-35"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={idx === selectedItems.length - 1}
                          onClick={() => moveSelected(idx, 1)}
                          className="rounded-lg border border-[var(--border-warm)] p-1 text-stone-600 disabled:opacity-35"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setBuilderOpen(false)}
                className="rounded-full px-4 py-2 text-xs font-medium text-stone-600 hover:bg-stone-100"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy || selectedItems.length === 0}
                className="rounded-full bg-stone-900 px-5 py-2 text-xs font-semibold text-white disabled:opacity-50"
              >
                {busy ? "Saving…" : editingId ? "Save Changes" : "Create Collection"}
              </button>
            </div>
          </motion.form>
        )}
      </AnimatePresence>

      {loading ? (
        <div className="space-y-4">
          {[1, 2].map((n) => (
            <div key={n} className="h-44 animate-pulse rounded-3xl bg-stone-200/70" />
          ))}
        </div>
      ) : collections.length === 0 ? (
        <div className="glass-panel rounded-[28px] px-6 py-14 text-center">
          <Clapperboard className="mx-auto mb-3 h-8 w-8 text-[var(--accent-terracotta)]" />
          <p className="text-sm font-medium text-stone-900">Ready to turn memories into a Reel, Postcard, or Frame</p>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            {visiblePhotos.length === 0
              ? "Upload ready photos first to generate 1080p Reels, Multi-Agent Cards, Posters, and Frames."
              : "Click AI Auto-Pick & Edit Reel above or Manual Pick Photos to create 1080p Reels, Multi-Agent Postcards, Story Cards, and Gallery Frames."}
          </p>
        </div>
      ) : (
        <motion.div
          initial="hidden"
          animate="visible"
          variants={fadeVariants}
          className="space-y-5"
        >
          {collections.map((col) => {
            const videoArtifacts = col.artifacts.filter((a) => a.export_format === "social_reel_mp4");
            const printArtifacts = col.artifacts.filter((a) => a.export_format !== "social_reel_mp4");
            return (
              <article
                key={col.id}
                className="glass-panel space-y-5 rounded-[30px] p-5 sm:p-6"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-full bg-amber-100/90 px-2.5 py-0.5 text-[11px] font-semibold text-amber-950">
                        {THEMES.find((t) => t.value === col.theme)?.label ?? col.theme}
                      </span>
                      <span className="text-xs text-[var(--ink-muted)]">
                        {col.items.length} clips · by {col.creator_name}
                      </span>
                    </div>
                    <h3 className="font-display mt-1 text-2xl font-medium text-stone-900">
                      {col.title}
                    </h3>
                    {col.subtitle && (
                      <p className="mt-0.5 text-xs text-[var(--ink-muted)]">{col.subtitle}</p>
                    )}
                  </div>

                  {canEdit && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => openEditForm(col)}
                        className="rounded-full border border-[var(--border-warm)] bg-white/85 px-3 py-1.5 text-xs font-medium text-stone-700 hover:border-stone-400"
                      >
                        Edit Sequence
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleDelete(col.id)}
                        className="rounded-full border border-red-200 p-1.5 text-red-600 hover:bg-red-50"
                        title="Delete collection"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Strip preview of clips */}
                <div className="grid grid-cols-4 gap-2 sm:grid-cols-6 lg:grid-cols-8">
                  {col.items.map((item, idx) => {
                    const thumb = resolveApiAssetUrl(item.thumb_url);
                    return (
                      <div
                        key={item.id}
                        className="relative aspect-square overflow-hidden rounded-2xl border border-white/70 bg-stone-100 shadow-2xs"
                      >
                        {thumb ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={thumb}
                            alt={item.caption_override || item.place_name || ""}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <ImageIcon className="m-auto h-5 w-5 text-stone-400" />
                        )}
                        <span className="absolute top-1.5 left-1.5 rounded-full bg-stone-950/75 px-1.5 py-0.5 text-[10px] font-bold text-white">
                          {idx + 1}
                        </span>
                      </div>
                    );
                  })}
                </div>

                {/* Two-Column Studio Controls: Left = AI Social Video Reel (Platform First), Right = Printable Book & Cards */}
                {canEdit && (
                  <div className="grid gap-4 border-t border-[var(--border-warm)] pt-4 lg:grid-cols-[1.3fr_1fr]">
                    <div className="space-y-3 rounded-2xl border border-white/80 bg-white/65 p-4">
                      <div className="flex items-center gap-2">
                        <Clapperboard className="h-4 w-4 text-[var(--accent-terracotta)]" />
                        <span className="text-xs font-semibold text-stone-900">
                          1. Choose Platform &amp; Music → Generate AI Video Reel
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-1.5">
                        {SOCIAL_PLATFORMS.map((p) => (
                          <button
                            key={p.id}
                            type="button"
                            onClick={() => setSelectedPlatform(p.id)}
                            className={`rounded-full px-3 py-1 text-[11px] font-medium transition ${
                              selectedPlatform === p.id
                                ? "bg-stone-900 text-white shadow-xs"
                                : "border border-[var(--border-warm)] bg-white text-stone-700 hover:border-stone-400"
                            }`}
                          >
                            {p.label} · {p.ratio}
                          </button>
                        ))}
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-600">
                          <Music className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                          Soundtrack:
                        </span>
                        <select
                          value={selectedMood}
                          onChange={(e) => setSelectedMood(e.target.value as MusicMood)}
                          className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
                        >
                          {MUSIC_MOODS.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.label}
                            </option>
                          ))}
                        </select>

                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-600">
                          <Volume2 className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                          Audio:
                        </span>
                        <select
                          value={selectedAudioMode}
                          onChange={(e) => setSelectedAudioMode(e.target.value as AudioMode)}
                          className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
                        >
                          {AUDIO_MODES.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.label}
                            </option>
                          ))}
                        </select>

                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-600">
                          <Cpu className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                          Director:
                        </span>
                        <select
                          value={selectedAiProvider}
                          onChange={(e) => setSelectedAiProvider(e.target.value as AIProvider)}
                          className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800"
                        >
                          {AI_DIRECTORS.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label}
                            </option>
                          ))}
                        </select>

                        <button
                          type="button"
                          disabled={isGenerating}
                          title={
                            isGenerating
                              ? "Another export is already generating"
                              : "Render 1080p MP4 reel"
                          }
                          onClick={() => void handleGenerateSocialVideo(col.id)}
                          className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-terracotta)] px-4 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          <span>{hasPendingArtifact ? "Busy Rendering…" : "Render 1080p Edit"}</span>
                        </button>
                      </div>
                    </div>

                    <div className="space-y-3 rounded-2xl border border-white/80 bg-white/65 p-4">
                      <div className="flex items-center gap-2">
                        <BookOpen className="h-4 w-4 text-[var(--accent-sage)]" />
                        <span className="text-xs font-semibold text-stone-900">
                          2. Multi-Agent AI Cards &amp; Gallery Frames
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-2">
                        {PRINT_EXPORTS.map((exp) => (
                          <button
                            key={exp.format}
                            type="button"
                            disabled={isGenerating}
                            title={
                              isGenerating
                                ? "Wait for active render to complete (1 export at a time)"
                                : `Generate ${exp.label}`
                            }
                            onClick={() => void handleGeneratePrintExport(col.id, exp.format)}
                            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs font-medium text-stone-800 transition hover:border-[var(--accent-terracotta)] disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            <Layers className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                            <span>{exp.label}</span>
                            <span className="rounded-sm bg-stone-100 px-1 text-[10px] font-bold text-stone-600">
                              {exp.badge}
                            </span>
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {/* Inline AI Video Reel Players */}
                {videoArtifacts.length > 0 && (
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {videoArtifacts.map((vid) => {
                      const dlUrl = resolveApiAssetUrl(vid.download_url);
                      const platformId =
                        typeof vid.export_options?.platform === "string"
                          ? vid.export_options.platform
                          : "instagram_reels";
                      const platformLabel =
                        SOCIAL_PLATFORMS.find((p) => p.id === platformId)?.label ?? platformId;
                      return (
                        <div
                          key={vid.id}
                          className="space-y-2.5 rounded-2xl border border-white/80 bg-white/80 p-3 shadow-2xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-stone-900">
                              <Film className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                              {platformLabel}
                            </span>
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                  vid.status === "ready"
                                    ? "bg-emerald-100 text-emerald-900"
                                    : vid.status === "failed"
                                      ? "bg-red-100 text-red-800"
                                      : "bg-amber-100 text-amber-900"
                                }`}
                              >
                                {vid.status}
                              </span>
                              {canEdit && (
                                <button
                                  type="button"
                                  onClick={() => void handleDeleteArtifact(vid.id)}
                                  disabled={busy}
                                  title="Delete generated video"
                                  aria-label="Delete generated video"
                                  className="rounded-full p-1 text-stone-400 transition-colors hover:bg-red-50 hover:text-red-700 disabled:opacity-40"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </div>
                          </div>

                          {vid.status === "ready" && dlUrl ? (
                            <>
                              <video
                                key={vid.id}
                                src={dlUrl}
                                controls
                                playsInline
                                loop
                                preload="metadata"
                                className="max-h-72 w-full rounded-xl bg-stone-950 object-contain"
                              />
                              <div className="flex flex-wrap gap-1 text-[10px] text-stone-600">
                                {typeof vid.export_options?.clip_count === "number" && (
                                  <span className="rounded-full bg-stone-100 px-2 py-0.5 font-medium">
                                    {vid.export_options.clip_count} clips
                                  </span>
                                )}
                                {typeof vid.export_options?.director_provider === "string" && (
                                  <span className="rounded-full bg-stone-100 px-2 py-0.5 font-medium">
                                    AI: {vid.export_options.director_provider}
                                  </span>
                                )}
                                {typeof vid.export_options?.music_source === "string" && (
                                  <span className="truncate max-w-44 rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-950">
                                    ♪ {vid.export_options.music_source}
                                  </span>
                                )}
                                {typeof vid.export_options?.sfx_source === "string" && (
                                  <span className="truncate max-w-40 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-900">
                                    SFX: {vid.export_options.sfx_source}
                                  </span>
                                )}
                                {typeof vid.export_options?.resolution === "string" && (
                                  <span className="rounded-full bg-stone-900 px-2 py-0.5 font-medium text-white">
                                    {vid.export_options.resolution}
                                  </span>
                                )}
                              </div>
                              <a
                                href={dlUrl}
                                download
                                className="inline-flex w-full items-center justify-center gap-1.5 rounded-full bg-stone-900 px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
                              >
                                <Download className="h-3.5 w-3.5" />
                                <span>Download MP4 Reel</span>
                              </a>
                            </>
                          ) : vid.error_message ? (
                            <p className="text-[11px] text-red-700">{vid.error_message}</p>
                          ) : (() => {
                            const m = getProgressMetrics("social_reel_mp4", col.items.length, vid.created_at);
                            return (
                              <div className="space-y-2 py-4">
                                <p className="text-center text-xs font-medium text-stone-700">
                                  Building beat-synced reel…
                                </p>
                                <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
                                  <div
                                    className="h-full rounded-full bg-[var(--accent-terracotta)] transition-all duration-500"
                                    style={{ width: `${m.pct}%` }}
                                  />
                                </div>
                                <p className="text-center font-mono text-[10px] text-[var(--ink-muted)]">
                                  {m.elapsedSec}s elapsed ·{" "}
                                  {m.remainingSec > 0 ? `~${m.remainingSec}s left` : "Encoding MP4…"}
                                </p>
                              </div>
                            );
                          })()}
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Print Artifacts Grid */}
                {printArtifacts.length > 0 && (
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {printArtifacts.map((art) => {
                      const meta = PRINT_EXPORTS.find((f) => f.format === art.export_format);
                      const dlUrl = resolveApiAssetUrl(art.download_url);
                      const previewUrl = dlUrl
                        ? `${dlUrl}${dlUrl.includes("?") ? "&" : "?"}inline=true`
                        : null;
                      const label = meta?.label ?? art.export_format;
                      return (
                        <div
                          key={art.id}
                          className="flex flex-col justify-between gap-2 rounded-2xl border border-white/80 bg-white/80 p-3"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-stone-900">
                              {label}
                            </span>
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                  art.status === "ready"
                                    ? "bg-emerald-100 text-emerald-900"
                                    : art.status === "failed"
                                      ? "bg-red-100 text-red-800"
                                      : "bg-amber-100 text-amber-900"
                                }`}
                              >
                                {art.status}
                              </span>
                              {canEdit && (
                                <button
                                  type="button"
                                  onClick={() => void handleDeleteArtifact(art.id)}
                                  disabled={busy}
                                  title={`Delete ${label}`}
                                  aria-label={`Delete ${label}`}
                                  className="rounded-full p-1 text-stone-400 transition-colors hover:bg-red-50 hover:text-red-700 disabled:opacity-40"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </div>
                          </div>

                          {art.status === "ready" && previewUrl && (
                            <button
                              type="button"
                              onClick={() => setPreviewArtifact({ artifact: art, label })}
                              className="group relative flex h-56 w-full items-center justify-center overflow-hidden rounded-xl border border-[var(--border-warm)] bg-stone-950/5 p-1.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-terracotta)]"
                              title="Click to view full poster / frame"
                            >
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={previewUrl}
                                alt={label}
                                className="h-full w-full object-contain transition-transform duration-200 group-hover:scale-[1.02]"
                              />
                              <span className="pointer-events-none absolute right-2 bottom-2 inline-flex items-center gap-1 rounded-full bg-stone-900/80 px-2.5 py-1 text-[10px] font-medium text-white opacity-90 shadow-sm backdrop-blur-xs group-hover:opacity-100">
                                <Maximize2 className="h-3 w-3" />
                                View Full
                              </span>
                            </button>
                          )}

                          {(typeof art.export_options?.qa_score === "number" ||
                            typeof art.export_options?.studio_theme_name === "string" ||
                            typeof art.export_options?.agents_summary === "string") && (
                            <div className="space-y-1 text-[10px] text-stone-600">
                              <div className="flex flex-wrap items-center gap-1">
                                {typeof art.export_options?.studio_theme_name === "string" && (
                                  <span className="rounded-full bg-blue-50 px-2 py-0.5 font-semibold text-blue-900">
                                    {art.export_options.studio_theme_name}
                                  </span>
                                )}
                                {typeof art.export_options?.qa_score === "number" && (
                                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-900">
                                    Critic QA {art.export_options.qa_score}/10
                                  </span>
                                )}
                                {typeof art.export_options?.layout_variant === "string" && (
                                  <span className="rounded-full bg-stone-100 px-2 py-0.5 font-medium">
                                    {art.export_options.layout_variant.replaceAll("_", " ")}
                                  </span>
                                )}
                              </div>
                              {typeof art.export_options?.agents_summary === "string" && (
                                <p className="line-clamp-2 text-[10px] leading-tight text-stone-500">
                                  {art.export_options.agents_summary}
                                </p>
                              )}
                            </div>
                          )}

                          {art.status === "ready" && dlUrl ? (
                            <div className="grid grid-cols-2 gap-1.5">
                              <button
                                type="button"
                                onClick={() => setPreviewArtifact({ artifact: art, label })}
                                className="inline-flex items-center justify-center gap-1 rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-1.5 text-xs font-medium text-stone-900 hover:bg-stone-50"
                              >
                                <Maximize2 className="h-3.5 w-3.5" />
                                <span>Preview</span>
                              </button>
                              <a
                                href={dlUrl}
                                download
                                className="inline-flex items-center justify-center gap-1 rounded-full bg-stone-900 px-2.5 py-1.5 text-xs font-medium text-white hover:opacity-90"
                              >
                                <Download className="h-3.5 w-3.5" />
                                <span>{meta?.badge ?? "Save"}</span>
                              </a>
                            </div>
                          ) : art.error_message ? (
                            <p className="text-[11px] text-red-700">{art.error_message}</p>
                          ) : (() => {
                            const m = getProgressMetrics(art.export_format, col.items.length, art.created_at);
                            return (
                              <div className="space-y-1.5 py-2">
                                <p className="text-[11px] font-medium text-stone-700">
                                  Rendering map &amp; print layout…
                                </p>
                                <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
                                  <div
                                    className="h-full rounded-full bg-[var(--accent-terracotta)] transition-all duration-500"
                                    style={{ width: `${m.pct}%` }}
                                  />
                                </div>
                                <p className="font-mono text-[10px] text-[var(--ink-muted)]">
                                  {m.elapsedSec}s · {m.remainingSec > 0 ? `~${m.remainingSec}s left` : "Finalizing…"}
                                </p>
                              </div>
                            );
                          })()}
                        </div>
                      );
                    })}
                  </div>
                )}
              </article>
            );
          })}
        </motion.div>
      )}

      {/* High-Res Fullscreen Preview Modal for Posters, Postcards, and Wall Frames */}
      {previewArtifact && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={previewArtifact.label}
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-950/85 p-4 backdrop-blur-sm"
          onClick={() => setPreviewArtifact(null)}
        >
          <div
            className="relative flex max-h-[94vh] w-full max-w-5xl flex-col gap-3 rounded-3xl border border-white/15 bg-stone-900 p-4 text-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <h4 className="font-serif text-lg">{previewArtifact.label}</h4>
                {typeof previewArtifact.artifact.export_options?.studio_theme_name === "string" && (
                  <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-medium">
                    {previewArtifact.artifact.export_options.studio_theme_name}
                  </span>
                )}
                {typeof previewArtifact.artifact.export_options?.qa_score === "number" && (
                  <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-200">
                    Critic QA {previewArtifact.artifact.export_options.qa_score}/10
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                {resolveApiAssetUrl(previewArtifact.artifact.download_url) && (
                  <a
                    href={resolveApiAssetUrl(previewArtifact.artifact.download_url) ?? "#"}
                    download
                    className="inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-1.5 text-xs font-semibold text-stone-900 hover:bg-stone-100"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download High-Res
                  </a>
                )}
                {canEdit && (
                  <button
                    type="button"
                    onClick={() => void handleDeleteArtifact(previewArtifact.artifact.id)}
                    className="inline-flex items-center gap-1 rounded-full bg-red-500/20 px-3 py-1.5 text-xs font-medium text-red-200 hover:bg-red-500/35"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setPreviewArtifact(null)}
                  aria-label="Close preview"
                  className="rounded-full bg-white/10 p-1.5 text-white hover:bg-white/20"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex min-h-0 flex-1 items-center justify-center overflow-auto rounded-2xl bg-stone-950/60 p-2">
              {resolveApiAssetUrl(previewArtifact.artifact.download_url) && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={`${resolveApiAssetUrl(previewArtifact.artifact.download_url)}${
                    (resolveApiAssetUrl(previewArtifact.artifact.download_url) ?? "").includes("?")
                      ? "&"
                      : "?"
                  }inline=true`}
                  alt={previewArtifact.label}
                  className="max-h-[78vh] w-auto max-w-full rounded-xl object-contain"
                />
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
