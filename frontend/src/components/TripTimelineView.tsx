"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  ArrowDown,
  ArrowUp,
  BookOpen,
  Calendar,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  Edit3,
  FolderPlus,
  GitMerge,
  Image as ImageIcon,
  Layers,
  MapPin,
  Scissors,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import {
  ApiClientError,
  autoGroupDayChapters,
  buildTripTimeline,
  createTimelineChapter,
  deleteTimelineChapter,
  downloadTimelineZip,
  getTripPlayback,
  getTripTimeline,
  mergeTimelineStops,
  reorderTimelineStops,
  resolveApiAssetUrl,
  splitTimelineStop,
  updateTimelineStop,
  type ChapterType,
  type MediaItemResponse,
  type StopDetailResponse,
  type TripPlaybackResponse,
  type TripRole,
  type TripTimelineResponse,
} from "@/lib/api-client";
import { retryDynamicImport } from "@/lib/chunk-retry";

const JourneyPlaybackMap = dynamic(
  () =>
    retryDynamicImport(
      () => import("@/components/JourneyPlaybackMap").then((m) => m.JourneyPlaybackMap),
      "JourneyPlaybackMap",
    ),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[380px] items-center justify-center rounded-3xl border border-[var(--border-warm)] bg-[var(--surface-card)] text-xs text-[var(--ink-muted)] sm:h-[430px]">
        Loading interactive journey map…
      </div>
    ),
  },
);
import { LocationPickerModal, type PickedLocation } from "@/components/LocationPickerModal";
import {
  motionDurations,
  motionSprings,
  motionVariants,
  reducedMotionTransition,
  resolveMotionVariants,
} from "@/lib/motion-tokens";

interface TripTimelineViewProps {
  tripId: string;
  myRole: TripRole;
  storyUserId?: string | null;
  onStopsLoaded?: (stops: StopDetailResponse[]) => void;
  onGoToUpload: () => void;
}

function formatStopTimeRange(
  arrivedAt: string | null | undefined,
  departedAt: string | null | undefined,
  timeZone: string,
): string {
  if (!arrivedAt) {
    return "Time unset";
  }
  const opts: Intl.DateTimeFormatOptions = {
    timeZone,
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  };
  try {
    const startStr = new Intl.DateTimeFormat(undefined, opts).format(new Date(arrivedAt));
    if (!departedAt || departedAt === arrivedAt) {
      return startStr;
    }
    const endStr = new Intl.DateTimeFormat(undefined, {
      timeZone,
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(departedAt));
    return `${startStr} – ${endStr}`;
  } catch {
    return new Date(arrivedAt).toLocaleString();
  }
}

export function TripTimelineView({
  tripId,
  myRole,
  storyUserId = null,
  onStopsLoaded,
  onGoToUpload,
}: TripTimelineViewProps) {
  const prefersReducedMotion = useReducedMotion();
  const canEdit = myRole === "owner" || myRole === "contributor";

  const [timeline, setTimeline] = useState<TripTimelineResponse | null>(null);
  const [playback, setPlayback] = useState<TripPlaybackResponse | null>(null);
  const [activeStopId, setActiveStopId] = useState<string | null>(null);
  const [stopFocusTick, setStopFocusTick] = useState(0);
  const [mapExpanded, setMapExpanded] = useState(false);
  const stopCardRefs = useRef<Map<string, HTMLElement>>(new Map());
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [activeChapterFilter, setActiveChapterFilter] = useState<string>("all");
  const [mergeIds, setMergeIds] = useState<Set<string>>(new Set());

  // Stop inline edit state
  const [editingStopId, setEditingStopId] = useState<string | null>(null);
  const [editStopTitle, setEditStopTitle] = useState("");
  const [editStopPlace, setEditStopPlace] = useState("");
  const [mapStopTarget, setMapStopTarget] = useState<StopDetailResponse | null>(null);

  // Split stop state
  const [splittingStopId, setSplittingStopId] = useState<string | null>(null);
  const [splitMediaIds, setSplitMediaIds] = useState<Set<string>>(new Set());
  const [splitTitle, setSplitTitle] = useState("");

  // New chapter form state
  const [chapterFormOpen, setChapterFormOpen] = useState(false);
  const [chapterTitle, setChapterTitle] = useState("");
  const [chapterType, setChapterType] = useState<ChapterType>("activity");
  const [chapterTag, setChapterTag] = useState("");

  // Album lightbox photo
  const [lightboxPhoto, setLightboxPhoto] = useState<MediaItemResponse | null>(null);
  const [downloadingZip, setDownloadingZip] = useState(false);

  const applyTimelineUpdate = useCallback(
    (next: TripTimelineResponse) => {
      setTimeline(next);
      onStopsLoaded?.(next.stops);
      setActiveStopId((prev) => {
        if (prev && next.stops.some((s) => s.id === prev)) {
          return prev;
        }
        return next.stops[0]?.id ?? null;
      });
      void getTripPlayback(tripId, { storyUserId })
        .then(setPlayback)
        .catch(() => {
          // Non-fatal; playback refreshes on next explicit timeline load
        });
    },
    [onStopsLoaded, storyUserId, tripId],
  );

  const loadTimeline = useCallback(async () => {
    setError(null);
    try {
      const [data, pb] = await Promise.all([
        getTripTimeline(tripId, { storyUserId }),
        getTripPlayback(tripId, { storyUserId }),
      ]);
      setTimeline(data);
      setPlayback(pb);
      onStopsLoaded?.(data.stops);
      setActiveStopId((prev) => {
        if (prev && data.stops.some((s) => s.id === prev)) {
          return prev;
        }
        return data.stops[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not load trip timeline");
    } finally {
      setLoading(false);
    }
  }, [onStopsLoaded, storyUserId, tripId]);

  const handleMapSelectStop = useCallback(
    (stopId: string, options?: { scrollToCard?: boolean }) => {
      setActiveStopId(stopId);
      if (options?.scrollToCard) {
        const card = stopCardRefs.current.get(stopId);
        card?.scrollIntoView({
          behavior: prefersReducedMotion ? "auto" : "smooth",
          block: "nearest",
        });
      }
    },
    [prefersReducedMotion],
  );

  const handleOpenPhotoFromMap = useCallback(
    (mediaId: string, stopId: string) => {
      setActiveStopId(stopId);
      const stop = timeline?.stops.find((s) => s.id === stopId);
      const photo =
        stop?.media.find((m) => m.id === mediaId) ??
        timeline?.stops.flatMap((s) => s.media).find((m) => m.id === mediaId);
      if (photo) {
        setLightboxPhoto(photo);
      }
    },
    [timeline],
  );

  useEffect(() => {
    void loadTimeline();
  }, [loadTimeline]);

  function showNotice(msg: string) {
    setNotice(msg);
    setTimeout(() => setNotice(null), 3000);
  }

  async function handleBuildTimeline(mode: "preserve_manual" | "reset_all" = "preserve_manual") {
    setBusy(true);
    setError(null);
    try {
      const next = await buildTripTimeline(tripId, {
        rebuild_mode: mode,
        auto_group_days: true,
      });
      applyTimelineUpdate(next);
      setMergeIds(new Set());
      showNotice(
        next.stops.length > 0
          ? `Timeline synced: ${next.stops.length} stop(s) across ${next.chapters.length} chapter(s).`
          : "No placed photos with both date and location yet.",
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not build timeline");
    } finally {
      setBusy(false);
    }
  }


  async function handleAutoDays() {
    setBusy(true);
    setError(null);
    try {
      const next = await autoGroupDayChapters(tripId);
      applyTimelineUpdate(next);
      showNotice("Day-wise chapters updated.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not group day chapters");
    } finally {
      setBusy(false);
    }
  }


  async function handleCreateChapter(event: FormEvent) {
    event.preventDefault();
    if (!chapterTitle.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await createTimelineChapter(tripId, {
        title: chapterTitle.trim(),
        chapter_type: chapterType,
        activity_tag: chapterType === "activity" && chapterTag.trim() ? chapterTag.trim() : null,
      });
      applyTimelineUpdate(next);
      setChapterTitle("");
      setChapterTag("");
      setChapterFormOpen(false);
      showNotice("Chapter created.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create chapter");
    } finally {
      setBusy(false);
    }
  }


  async function handleDeleteChapter(chapterId: string) {
    if (!window.confirm("Delete this chapter? Its stops will remain in the timeline.")) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await deleteTimelineChapter(chapterId);
      applyTimelineUpdate(next);
      if (activeChapterFilter === chapterId) {
        setActiveChapterFilter("all");
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not delete chapter");
    } finally {
      setBusy(false);
    }
  }


  async function handleSaveStopEdit(stopId: string, event: FormEvent) {
    event.preventDefault();
    if (!editStopTitle.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await updateTimelineStop(stopId, {
        title: editStopTitle.trim(),
        place_name: editStopPlace.trim() || null,
      });
      applyTimelineUpdate(next);
      setEditingStopId(null);
      showNotice("Stop updated.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update stop");
    } finally {
      setBusy(false);
    }
  }


  async function handleStopMapLocationConfirmed(location: PickedLocation) {
    const targetStop = mapStopTarget;
    setMapStopTarget(null);
    if (!targetStop) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await updateTimelineStop(targetStop.id, {
        place_name: location.label,
        latitude: location.latitude,
        longitude: location.longitude,
      });
      applyTimelineUpdate(next);
      if (editingStopId === targetStop.id) {
        setEditStopPlace(location.label);
        const updatedStop = next.stops.find((s) => s.id === targetStop.id);
        if (updatedStop) {
          setEditStopTitle(updatedStop.title);
        }
      }
      showNotice(`Stop place set to "${location.label}".`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update stop place");
    } finally {
      setBusy(false);
    }
  }


  async function handleAssignStopChapter(stopId: string, chapterId: string) {
    setBusy(true);
    setError(null);
    try {
      const next = await updateTimelineStop(stopId, {
        chapter_id: chapterId || null,
      });
      applyTimelineUpdate(next);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not assign chapter");
    } finally {
      setBusy(false);
    }
  }


  async function handleMoveStop(stopId: string, direction: -1 | 1) {
    if (!timeline) {
      return;
    }
    const ids = timeline.stops.map((s) => s.id);
    const idx = ids.indexOf(stopId);
    const target = idx + direction;
    if (idx < 0 || target < 0 || target >= ids.length) {
      return;
    }
    const reordered = [...ids];
    [reordered[idx], reordered[target]] = [reordered[target], reordered[idx]];

    setBusy(true);
    setError(null);
    try {
      const next = await reorderTimelineStops(tripId, reordered);
      applyTimelineUpdate(next);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not reorder stops");
    } finally {
      setBusy(false);
    }
  }


  async function handleMergeSelected() {
    if (mergeIds.size < 2) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await mergeTimelineStops(tripId, {
        stop_ids: Array.from(mergeIds),
      });
      applyTimelineUpdate(next);
      setMergeIds(new Set());
      showNotice("Stops merged.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not merge stops");
    } finally {
      setBusy(false);
    }
  }


  async function handleSplitStopSubmit(stopId: string, event: FormEvent) {
    event.preventDefault();
    if (splitMediaIds.size === 0) {
      setError("Select at least one photo to move into the new stop.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await splitTimelineStop(stopId, {
        media_ids: Array.from(splitMediaIds),
        new_title: splitTitle.trim() || null,
      });
      applyTimelineUpdate(next);
      setSplittingStopId(null);
      setSplitMediaIds(new Set());
      setSplitTitle("");
      showNotice("Stop split into two moments.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not split stop");
    } finally {
      setBusy(false);
    }
  }


  async function handleDownloadZip(options: { stopId?: string | null; chapterId?: string | null }) {
    setDownloadingZip(true);
    setError(null);
    try {
      await downloadTimelineZip(tripId, {
        stop_id: options.stopId ?? null,
        chapter_id: options.chapterId ?? null,
        story_user_id: storyUserId ?? null,
      });
      showNotice("Downloaded timeline ZIP archive.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not prepare ZIP download");
    } finally {
      setDownloadingZip(false);
    }
  }

  const chapterMap = useMemo(() => {
    const map = new Map<string, NonNullable<TripTimelineResponse["chapters"]>[number]>();
    for (const ch of timeline?.chapters ?? []) {
      map.set(ch.id, ch);
    }
    return map;
  }, [timeline]);

  const filteredStops = useMemo(() => {
    if (!timeline) {
      return [];
    }
    if (activeChapterFilter === "all") {
      return timeline.stops;
    }
    if (activeChapterFilter === "uncategorized") {
      return timeline.stops.filter((s) => !s.chapter_id);
    }
    return timeline.stops.filter((s) => s.chapter_id === activeChapterFilter);
  }, [timeline, activeChapterFilter]);

  const lightboxPhotos = useMemo(
    () => filteredStops.flatMap((s) => s.media),
    [filteredStops],
  );

  const stepLightboxPhoto = useCallback(
    (delta: -1 | 1) => {
      if (!lightboxPhoto || lightboxPhotos.length <= 1) {
        return;
      }
      const curIdx = lightboxPhotos.findIndex((m) => m.id === lightboxPhoto.id);
      if (curIdx < 0) {
        return;
      }
      const nextIdx = curIdx + delta;
      if (nextIdx < 0 || nextIdx >= lightboxPhotos.length) {
        return;
      }
      setLightboxPhoto(lightboxPhotos[nextIdx]);
    },
    [lightboxPhoto, lightboxPhotos],
  );

  const lightboxIndex = lightboxPhoto
    ? lightboxPhotos.findIndex((m) => m.id === lightboxPhoto.id)
    : -1;

  useEffect(() => {
    if (!lightboxPhoto) {
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") {
        stepLightboxPhoto(-1);
      } else if (e.key === "ArrowRight") {
        stepLightboxPhoto(1);
      } else if (e.key === "Escape") {
        setLightboxPhoto(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightboxPhoto, stepLightboxPhoto]);

  const fadeVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);
  const popVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.photoPopIn);

  if (loading) {
    return <div className="h-64 animate-pulse rounded-3xl bg-stone-200/60" />;
  }

  return (
    <section className="space-y-6">
      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {notice && (
        <div className="inline-flex w-full items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <Check className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-[28px] p-4 sm:px-6">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-1.5 rounded-full bg-stone-900 px-4 py-1.5 text-xs font-semibold text-white">
            <BookOpen className="h-3.5 w-3.5" />
            <span>Timeline View</span>
          </div>

          {timeline && timeline.contributors.length > 0 && (
            <div className="inline-flex items-center gap-1.5 rounded-full bg-stone-100 px-3 py-1 text-xs text-stone-700">
              <Users className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
              <span>
                {timeline.contributors.map((c) => `${c.display_name} (${c.photo_count})`).join(" · ")}
              </span>
            </div>
          )}
        </div>

        {canEdit && (
          <div className="flex flex-wrap items-center gap-2">
            {mergeIds.size >= 2 && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleMergeSelected()}
                className="inline-flex items-center gap-1.5 rounded-full bg-stone-900 px-4 py-1.5 text-xs font-medium text-white transition hover:opacity-90"
              >
                <GitMerge className="h-3.5 w-3.5" />
                <span>Merge {mergeIds.size} Stops</span>
              </button>
            )}

            <button
              type="button"
              disabled={busy}
              onClick={() => setChapterFormOpen((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-800 hover:border-stone-400"
            >
              <FolderPlus className="h-3.5 w-3.5" />
              <span>New Chapter</span>
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => void handleAutoDays()}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-800 hover:border-stone-400"
            >
              <Calendar className="h-3.5 w-3.5" />
              <span>Auto-Group Days</span>
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => void handleBuildTimeline("preserve_manual")}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-terracotta)] px-4 py-1.5 text-xs font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>
                {busy
                  ? "Syncing…"
                  : timeline && timeline.unassigned_placed_count > 0
                    ? `Cluster ${timeline.unassigned_placed_count} New Photo(s)`
                    : "Cluster Stops"}
              </span>
            </button>
          </div>
        )}

        {timeline && filteredStops.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={downloadingZip}
              onClick={() =>
                void handleDownloadZip({
                  chapterId:
                    activeChapterFilter !== "all" && activeChapterFilter !== "uncategorized"
                      ? activeChapterFilter
                      : null,
                })
              }
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-800 hover:border-stone-400 disabled:opacity-60"
            >
              <Download className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
              <span>
                {downloadingZip
                  ? "Zipping…"
                  : activeChapterFilter !== "all" && activeChapterFilter !== "uncategorized"
                    ? "Download Chapter ZIP"
                    : storyUserId
                      ? "Download Story ZIP"
                      : "Download Timeline ZIP"}
              </span>
            </button>
          </div>
        )}
      </div>

      <AnimatePresence>
        {chapterFormOpen && canEdit && (
          <motion.form
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: -8 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
            onSubmit={handleCreateChapter}
            className="flex flex-wrap items-end gap-3 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-5 shadow-xs"
          >
            <div className="min-w-48 flex-1">
              <label className="mb-1 block text-xs font-medium text-stone-700">
                Chapter Title
              </label>
              <input
                type="text"
                required
                value={chapterTitle}
                onChange={(e) => setChapterTitle(e.target.value)}
                placeholder="Morning Bamboo Grove Trek"
                className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-xs text-stone-900"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-stone-700">Type</label>
              <select
                value={chapterType}
                onChange={(e) => setChapterType(e.target.value as ChapterType)}
                className="rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-xs text-stone-900"
              >
                <option value="activity">Activity</option>
                <option value="day">Day</option>
                <option value="custom">Custom</option>
              </select>
            </div>

            {chapterType === "activity" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">
                  Activity Tag
                </label>
                <input
                  type="text"
                  value={chapterTag}
                  onChange={(e) => setChapterTag(e.target.value)}
                  placeholder="trek, beach, cafe"
                  className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-xs text-stone-900"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="rounded-full bg-stone-900 px-5 py-2 text-xs font-medium text-white hover:opacity-90"
            >
              Add Chapter
            </button>
          </motion.form>
        )}
      </AnimatePresence>

      {timeline && timeline.chapters.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveChapterFilter("all")}
            className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
              activeChapterFilter === "all"
                ? "bg-stone-900 text-white"
                : "border border-[var(--border-warm)] bg-white text-stone-700 hover:border-stone-400"
            }`}
          >
            All Chapters ({timeline.stops.length})
          </button>
          {timeline.chapters.map((ch) => (
            <div
              key={ch.id}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
                activeChapterFilter === ch.id
                  ? "border-stone-900 bg-stone-900 text-white"
                  : "border-[var(--border-warm)] bg-white text-stone-700"
              }`}
            >
              <button
                type="button"
                onClick={() => setActiveChapterFilter(ch.id)}
                className="inline-flex items-center gap-1.5"
              >
                <span>{ch.title}</span>
                {ch.activity_tag && (
                  <span className="rounded-full bg-[var(--accent-terracotta)]/15 px-1.5 py-0.5 text-[10px] text-[var(--accent-terracotta)]">
                    #{ch.activity_tag}
                  </span>
                )}
              </button>
              {canEdit && (
                <button
                  type="button"
                  onClick={() => void handleDeleteChapter(ch.id)}
                  title="Delete chapter"
                  className="ml-0.5 opacity-60 hover:opacity-100"
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {!timeline || timeline.stops.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-[var(--border-warm)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <Layers className="mx-auto mb-3 h-9 w-9 text-[var(--accent-terracotta)]" />
          <h3 className="text-lg font-semibold text-stone-900">
            {timeline && timeline.placed_media_count > 0
              ? `${timeline.placed_media_count} Placed Photo(s) Ready to Cluster`
              : "No Placed Photos in Timeline Yet"}
          </h3>
          <p className="mx-auto mt-1.5 max-w-lg text-sm text-[var(--ink-muted)]">
            {timeline && timeline.placed_media_count > 0
              ? "Click Cluster Stops above to automatically group your placed photos by time and distance into clean story stops and day chapters."
              : "Upload photos with EXIF GPS & timestamps (or assign places & dates in the Rescue Tray), then build your trip timeline."}
          </p>
          <div className="mt-5 flex justify-center gap-3">
            {timeline && timeline.placed_media_count > 0 && canEdit ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleBuildTimeline("preserve_manual")}
                className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-5 py-2.5 text-sm font-medium text-white shadow-xs"
              >
                <Sparkles className="h-4 w-4" />
                <span>Build Trip Timeline</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onGoToUpload}
                className="inline-flex items-center gap-2 rounded-full bg-stone-900 px-5 py-2.5 text-sm font-medium text-white"
              >
                <span>Open Photos &amp; Upload</span>
              </button>
            )}
          </div>
        </div>
      ) : (
        <div
          key="timeline-map-grid"
          className={`grid gap-6 ${
            mapExpanded
              ? "grid-cols-1"
              : "items-start lg:grid-cols-[minmax(0,1.18fr)_minmax(0,1fr)]"
          }`}
        >
              <div className={mapExpanded ? "" : "lg:sticky lg:top-6"}>
                <JourneyPlaybackMap
                  playback={playback}
                  activeStopId={activeStopId}
                  stopFocusTick={stopFocusTick}
                  onSelectStop={handleMapSelectStop}
                  onOpenPhoto={handleOpenPhotoFromMap}
                  expanded={mapExpanded}
                  onToggleExpand={() => setMapExpanded((prev) => !prev)}
                />
              </div>

              <motion.div
                key="timeline-view"
                initial="hidden"
                animate="visible"
                exit="hidden"
                variants={fadeVariants}
                className="relative space-y-6 pl-4 sm:pl-7"
              >
                <div className="absolute top-3 bottom-3 left-1.5 w-0.5 bg-[var(--border-warm)] sm:left-3" />

                {filteredStops.map((stop: StopDetailResponse, idx: number) => {
                  const chapter = stop.chapter_id ? chapterMap.get(stop.chapter_id) : undefined;
                  const isEditingThis = editingStopId === stop.id;
                  const isSplittingThis = splittingStopId === stop.id;
                  const isCheckedForMerge = mergeIds.has(stop.id);
                  const isMapFocused = activeStopId === stop.id;
                  const stopContributors = Array.from(
                    new Set(stop.media.map((m) => m.uploader_name)),
                  );

                  return (
                    <motion.article
                      key={stop.id}
                      ref={(el) => {
                        if (el) {
                          stopCardRefs.current.set(stop.id, el);
                        } else {
                          stopCardRefs.current.delete(stop.id);
                        }
                      }}
                      variants={popVariants}
                      onClick={() => {
                        setActiveStopId(stop.id);
                        setStopFocusTick((t) => t + 1);
                      }}
                      className={`relative cursor-pointer rounded-3xl border bg-[var(--bg-surface)] p-5 shadow-xs transition sm:p-6 ${
                        isMapFocused
                          ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/20"
                          : "border-[var(--border-warm)] hover:border-stone-300"
                      }`}
                    >
                      <span className="absolute top-7 -left-[1.35rem] flex h-6 w-6 items-center justify-center rounded-full border-2 border-[var(--bg-canvas)] bg-[var(--accent-terracotta)] text-[11px] font-bold text-white sm:-left-[1.75rem]">
                        {stop.sort_order + 1}
                      </span>

                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          {chapter && (
                            <span className="rounded-full bg-stone-100 px-2.5 py-0.5 text-[11px] font-medium text-stone-700">
                              {chapter.title}
                            </span>
                          )}
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                              stop.media.length > 1
                                ? "bg-amber-100/80 text-amber-950"
                                : "bg-stone-100 text-stone-700"
                            }`}
                          >
                            <ImageIcon className="h-3 w-3" />
                            {stop.media.length} {stop.media.length === 1 ? "photo" : "photos grouped"}
                          </span>
                          {stop.is_manual_override && (
                            <span className="rounded-full bg-emerald-100/80 px-2 py-0.5 text-[10px] font-medium text-emerald-900">
                              Curated
                            </span>
                          )}
                          <span className="inline-flex items-center gap-1 text-xs text-[var(--ink-muted)]">
                            <Clock className="h-3.5 w-3.5" />
                            {formatStopTimeRange(
                              stop.arrived_at,
                              stop.departed_at,
                              timeline.default_timezone,
                            )}
                          </span>
                        </div>

                        <h3 className="font-display text-2xl font-medium tracking-tight text-stone-900">
                          {stop.place_name && stop.place_name !== stop.title
                            ? `${stop.title} · ${stop.place_name}`
                            : stop.title}
                        </h3>

                        <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--ink-muted)]">
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                            {stop.place_name || "Pinned Location"}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <Users className="h-3.5 w-3.5" />
                            {stopContributors.join(", ")}
                          </span>
                        </div>
                      </div>

                      <div
                        className="flex flex-wrap items-center gap-1.5"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          disabled={downloadingZip}
                          onClick={() => void handleDownloadZip({ stopId: stop.id })}
                          title="Download stop photos as ZIP"
                          className="rounded-full border border-[var(--border-warm)] p-1.5 text-stone-600 hover:bg-stone-100 disabled:opacity-50"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </button>

                        {canEdit && (
                          <>
                            <label className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[var(--border-warm)] px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:bg-stone-50">
                              <input
                                type="checkbox"
                                checked={isCheckedForMerge}
                                onChange={() => {
                                  setMergeIds((prev) => {
                                    const next = new Set(prev);
                                    if (next.has(stop.id)) {
                                      next.delete(stop.id);
                                    } else {
                                      next.add(stop.id);
                                    }
                                    return next;
                                  });
                                }}
                                className="accent-[var(--accent-terracotta)]"
                              />
                              <span>Merge</span>
                            </label>

                            {timeline.chapters.length > 0 && (
                              <select
                                aria-label="Assign chapter"
                                value={stop.chapter_id ?? ""}
                                onChange={(e) =>
                                  void handleAssignStopChapter(stop.id, e.target.value)
                                }
                                className="rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-1 text-[11px] font-medium text-stone-700"
                              >
                                <option value="">No Chapter</option>
                                {timeline.chapters.map((ch) => (
                                  <option key={ch.id} value={ch.id}>
                                    {ch.title}
                                  </option>
                                ))}
                              </select>
                            )}

                            <button
                              type="button"
                              onClick={() => {
                                setEditingStopId(isEditingThis ? null : stop.id);
                                setEditStopTitle(stop.title);
                                setEditStopPlace(stop.place_name ?? "");
                              }}
                              title="Rename stop"
                              className="rounded-full border border-[var(--border-warm)] p-1.5 text-stone-600 hover:bg-stone-100"
                            >
                              <Edit3 className="h-3.5 w-3.5" />
                            </button>

                            {stop.media.length >= 2 && (
                              <button
                                type="button"
                                onClick={() => {
                                  setSplittingStopId(isSplittingThis ? null : stop.id);
                                  setSplitMediaIds(new Set());
                                  setSplitTitle("");
                                }}
                                title="Split stop"
                                className="rounded-full border border-[var(--border-warm)] p-1.5 text-stone-600 hover:bg-stone-100"
                              >
                                <Scissors className="h-3.5 w-3.5" />
                              </button>
                            )}

                            <button
                              type="button"
                              disabled={idx === 0 || busy}
                              onClick={() => void handleMoveStop(stop.id, -1)}
                              title="Move stop earlier"
                              className="rounded-full border border-[var(--border-warm)] p-1.5 text-stone-600 hover:bg-stone-100 disabled:opacity-40"
                            >
                              <ArrowUp className="h-3.5 w-3.5" />
                            </button>

                            <button
                              type="button"
                              disabled={idx === filteredStops.length - 1 || busy}
                              onClick={() => void handleMoveStop(stop.id, 1)}
                              title="Move stop later"
                              className="rounded-full border border-[var(--border-warm)] p-1.5 text-stone-600 hover:bg-stone-100 disabled:opacity-40"
                            >
                              <ArrowDown className="h-3.5 w-3.5" />
                            </button>
                          </>
                        )}
                      </div>
                    </div>

                    {isEditingThis && canEdit && (
                      <form
                        onSubmit={(e) => void handleSaveStopEdit(stop.id, e)}
                        className="mt-4 flex flex-wrap items-end gap-3 border-t border-[var(--border-warm)] pt-4"
                      >
                        <div className="min-w-44 flex-1">
                          <label className="mb-1 block text-xs font-medium text-stone-700">
                            Stop Title
                          </label>
                          <input
                            type="text"
                            required
                            value={editStopTitle}
                            onChange={(e) => setEditStopTitle(e.target.value)}
                            className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-1.5 text-xs text-stone-900"
                          />
                        </div>
                        <div className="min-w-44 flex-1">
                          <label className="mb-1 block text-xs font-medium text-stone-700">
                            Place Name
                          </label>
                          <input
                            type="text"
                            value={editStopPlace}
                            onChange={(e) => setEditStopPlace(e.target.value)}
                            placeholder="Fushimi Inari Taisha"
                            className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-1.5 text-xs text-stone-900"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={() => setMapStopTarget(stop)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-800 hover:border-[var(--accent-terracotta)] disabled:opacity-50"
                        >
                          <MapPin className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                          <span>Pick Place on Map</span>
                        </button>
                        <button
                          type="submit"
                          disabled={busy}
                          className="rounded-full bg-stone-900 px-4 py-1.5 text-xs font-medium text-white"
                        >
                          Save
                        </button>
                      </form>
                    )}

                    {isSplittingThis && canEdit && (
                      <form
                        onSubmit={(e) => void handleSplitStopSubmit(stop.id, e)}
                        className="mt-4 space-y-3 rounded-2xl border border-amber-200 bg-amber-50/70 p-4"
                      >
                        <p className="text-xs font-medium text-amber-950">
                          Click photos below to split into a new stop (keep at least 1 here):
                        </p>
                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            type="text"
                            value={splitTitle}
                            onChange={(e) => setSplitTitle(e.target.value)}
                            placeholder="New stop title (optional)"
                            className="min-w-48 flex-1 rounded-xl border border-amber-200 bg-white px-3 py-1.5 text-xs text-stone-900"
                          />
                          <button
                            type="submit"
                            disabled={busy || splitMediaIds.size === 0}
                            className="rounded-full bg-stone-900 px-4 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                          >
                            Split {splitMediaIds.size} Photo(s)
                          </button>
                        </div>
                      </form>
                    )}

                    <div className="mt-4 grid grid-cols-3 gap-2.5 sm:grid-cols-4 md:grid-cols-6">
                      {stop.media.map((photo) => {
                        const thumb = resolveApiAssetUrl(photo.thumb_url);
                        const splitPicked = splitMediaIds.has(photo.id);
                        return (
                          <button
                            key={photo.id}
                            type="button"
                            onClick={() => {
                              if (isSplittingThis) {
                                setSplitMediaIds((prev) => {
                                  const next = new Set(prev);
                                  if (next.has(photo.id)) {
                                    next.delete(photo.id);
                                  } else {
                                    next.add(photo.id);
                                  }
                                  return next;
                                });
                              } else {
                                setLightboxPhoto(photo);
                              }
                            }}
                            className={`group relative aspect-square overflow-hidden rounded-2xl border-2 bg-stone-100 transition ${
                              splitPicked
                                ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/25"
                                : "border-transparent hover:border-stone-300"
                            }`}
                          >
                            {thumb ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                src={thumb}
                                alt={photo.caption || photo.original_filename}
                                className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                              />
                            ) : (
                              <ImageIcon className="m-auto h-6 w-6 text-stone-400" />
                            )}
                            <span className="absolute right-1 bottom-1 left-1 truncate rounded-lg bg-stone-950/65 px-1.5 py-0.5 text-[10px] text-white backdrop-blur-xs">
                              {photo.uploader_name}
                            </span>
                            {splitPicked && (
                              <span className="absolute top-1.5 right-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-white">
                                <Check className="h-3 w-3" />
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </motion.article>
                );
              })}
              </motion.div>
            </div>
      )}

      <AnimatePresence>
        {lightboxPhoto && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            role="dialog"
            aria-modal="true"
          >
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
              onClick={() => setLightboxPhoto(null)}
              className="fixed inset-0 bg-stone-950/75 backdrop-blur-xs"
            />
            <motion.div
              initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96 }}
              transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
              className="relative z-10 max-h-[90vh] max-w-4xl overflow-hidden rounded-3xl bg-stone-950 shadow-2xl"
            >
              <button
                type="button"
                onClick={() => setLightboxPhoto(null)}
                aria-label="Close photo preview"
                className="absolute top-3 right-3 z-20 rounded-full bg-stone-900/75 p-2 text-white hover:bg-stone-800"
              >
                <X className="h-5 w-5" />
              </button>
              {lightboxPhotos.length > 1 && (
                <>
                  <button
                    type="button"
                    disabled={lightboxIndex <= 0}
                    onClick={() => stepLightboxPhoto(-1)}
                    aria-label="Previous photo"
                    className="absolute top-1/2 left-3 z-20 -translate-y-1/2 rounded-full bg-stone-900/75 p-2.5 text-white backdrop-blur-xs transition hover:scale-105 hover:bg-stone-800 disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:scale-100"
                  >
                    <ChevronLeft className="h-5 w-5" />
                  </button>
                  <button
                    type="button"
                    disabled={lightboxIndex >= lightboxPhotos.length - 1}
                    onClick={() => stepLightboxPhoto(1)}
                    aria-label="Next photo"
                    className="absolute top-1/2 right-3 z-20 -translate-y-1/2 rounded-full bg-stone-900/75 p-2.5 text-white backdrop-blur-xs transition hover:scale-105 hover:bg-stone-800 disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:scale-100"
                  >
                    <ChevronRight className="h-5 w-5" />
                  </button>
                </>
              )}
              <AnimatePresence mode="wait" initial={false}>
                {lightboxPhoto.media_type === "video" && resolveApiAssetUrl(lightboxPhoto.video_url) ? (
                  <video
                    key={lightboxPhoto.id}
                    src={resolveApiAssetUrl(lightboxPhoto.video_url) ?? ""}
                    poster={resolveApiAssetUrl(lightboxPhoto.display_url) ?? undefined}
                    controls
                    playsInline
                    autoPlay
                    className="max-h-[82vh] w-full object-contain"
                  />
                ) : (
                  <motion.img
                    key={lightboxPhoto.id}
                    src={resolveApiAssetUrl(lightboxPhoto.display_url) ?? ""}
                    alt={lightboxPhoto.original_filename}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
                    className="max-h-[82vh] w-full object-contain"
                  />
                )}
              </AnimatePresence>
              <div className="flex items-center justify-between gap-4 bg-stone-950 px-5 py-3 text-xs text-stone-300">
                <span>
                  {lightboxPhoto.caption || lightboxPhoto.place_name
                    ? `${lightboxPhoto.caption || lightboxPhoto.place_name} · `
                    : ""}
                  {lightboxPhoto.uploader_name}
                  {lightboxPhotos.length > 1 && lightboxIndex >= 0
                    ? ` (${lightboxIndex + 1} / ${lightboxPhotos.length})`
                    : ""}
                </span>
                {lightboxPhoto.captured_at_utc && (
                  <span>{new Date(lightboxPhoto.captured_at_utc).toLocaleString()}</span>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <LocationPickerModal
        open={mapStopTarget !== null}
        initialLocation={
          mapStopTarget
            ? {
                latitude: mapStopTarget.smoothed_latitude,
                longitude: mapStopTarget.smoothed_longitude,
                label: mapStopTarget.place_name ?? undefined,
              }
            : null
        }
        title="Pick Place for Timeline Stop"
        onClose={() => setMapStopTarget(null)}
        onConfirm={(loc) => void handleStopMapLocationConfirmed(loc)}
      />
    </section>
  );
}
