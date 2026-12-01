"use client";

import { motion, useReducedMotion } from "framer-motion";
import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  Calendar,
  Check,
  Edit3,
  Film,
  Globe2,
  ImageIcon,
  Share2,
  Shield,
  Sparkles,
  Trash2,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { AppHeader } from "@/components/AppHeader";
import { useAuth } from "@/components/AuthProvider";
import { HighlightsWorkspace } from "@/components/HighlightsWorkspace";
import { MembersInvitesDrawer } from "@/components/MembersInvitesDrawer";
import { SharePrivacyModal } from "@/components/SharePrivacyModal";
import { TripMediaWorkspace } from "@/components/TripMediaWorkspace";
import { TripTimelineView } from "@/components/TripTimelineView";
import {
  ApiClientError,
  archiveTrip,
  deleteTrip,
  getTripDetail,
  getTripTimeline,
  listTripMedia,
  resolveApiAssetUrl,
  restoreTrip,
  updateTrip,
  type MediaItemResponse,
  type StopDetailResponse,
  type TripDetailResponse,
  type TripMemberResponse,
} from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

export default function TripWorkspacePage() {
  const prefersReducedMotion = useReducedMotion();
  const params = useParams<{ tripId: string }>();
  const tripId = params.tripId;
  const router = useRouter();
  const { user, isLoading: authLoading, isAuthenticated } = useAuth();

  const [detail, setDetail] = useState<TripDetailResponse | null>(null);
  const [tripPhotos, setTripPhotos] = useState<MediaItemResponse[]>([]);
  const [timelineStops, setTimelineStops] = useState<StopDetailResponse[]>([]);
  const [highlightsCount, setHighlightsCount] = useState(0);
  const [storyUserId, setStoryUserId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"photos" | "timeline" | "highlights">("photos");
  const [visitedTabs, setVisitedTabs] = useState<Set<"photos" | "timeline" | "highlights">>(
    () => new Set(["photos"]),
  );
  const selectTab = useCallback((tab: "photos" | "timeline" | "highlights") => {
    setActiveTab(tab);
    setVisitedTabs((prev) => {
      if (prev.has(tab)) {
        return prev;
      }
      const next = new Set(prev);
      next.add(tab);
      return next;
    });
  }, []);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);

  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [defaultTimezone, setDefaultTimezone] = useState("UTC");
  const [coverMediaId, setCoverMediaId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace(`/auth/login?next=/trips/${tripId}`);
    }
  }, [authLoading, isAuthenticated, router, tripId]);

  const syncForm = useCallback((nextDetail: TripDetailResponse) => {
    setDetail(nextDetail);
    setTitle(nextDetail.trip.title);
    setDescription(nextDetail.trip.description ?? "");
    setStartDate(nextDetail.trip.start_date ?? "");
    setEndDate(nextDetail.trip.end_date ?? "");
    setDefaultTimezone(nextDetail.trip.default_timezone);
    setCoverMediaId(nextDetail.trip.cover_media_id ?? null);
  }, []);

  const loadTrip = useCallback(async () => {
    if (!isAuthenticated) {
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await getTripDetail(tripId);
      syncForm(res);
      const [stopsResult, mediaResult] = await Promise.allSettled([
        getTripTimeline(tripId),
        listTripMedia(tripId),
      ]);
      if (stopsResult.status === "fulfilled") {
        setTimelineStops(stopsResult.value.stops);
      }
      if (mediaResult.status === "fulfilled") {
        setTripPhotos(mediaResult.value);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not load trip");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, syncForm, tripId]);

  useEffect(() => {
    if (isAuthenticated) {
      void loadTrip();
    }
  }, [isAuthenticated, loadTrip]);

  async function handleSaveEdit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const updated = await updateTrip(tripId, {
        title: title.trim(),
        description: description.trim() || null,
        start_date: startDate || null,
        end_date: endDate || null,
        default_timezone: defaultTimezone.trim() || "UTC",
        cover_media_id: coverMediaId,
      });
      syncForm(updated);
      setEditing(false);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update trip");
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleArchive() {
    if (!detail) {
      return;
    }
    setError(null);
    try {
      const updated =
        detail.trip.status === "archived"
          ? await restoreTrip(tripId)
          : await archiveTrip(tripId);
      syncForm(updated);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update trip status");
    }
  }

  async function handleDeleteTrip() {
    if (!window.confirm("Delete this trip permanently? This cannot be undone.")) {
      return;
    }
    setError(null);
    try {
      await deleteTrip(tripId);
      router.push("/trips");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not delete trip");
    }
  }

  function handleMembersUpdated(members: TripMemberResponse[]) {
    setDetail((prev) =>
      prev
        ? {
            trip: { ...prev.trip, member_count: members.length },
            members,
          }
        : prev,
    );
  }

  const fadeVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);

  if (authLoading || loading) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)]">
        <AppHeader />
        <main className="mx-auto max-w-5xl px-6 py-12">
          <div className="h-64 animate-pulse rounded-3xl bg-stone-200/60" />
        </main>
      </div>
    );
  }

  if (error && !detail) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)]">
        <AppHeader />
        <main className="mx-auto max-w-2xl px-6 py-16 text-center">
          <div className="rounded-3xl border border-red-200 bg-white p-8 shadow-xs">
            <h1 className="text-xl font-semibold text-stone-900">Trip Unavailable</h1>
            <p className="mt-2 text-sm text-red-700">{error}</p>
            <Link
              href="/trips"
              className="mt-5 inline-flex items-center gap-2 rounded-full bg-stone-900 px-5 py-2 text-sm font-medium text-white"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Trips
            </Link>
          </div>
        </main>
      </div>
    );
  }

  if (!detail || !user) {
    return null;
  }

  const { trip, members } = detail;
  const isOwner = trip.my_role === "owner";
  const coverDisplaySrc = resolveApiAssetUrl(trip.cover_display_url);
  const selectableCoverPhotos = tripPhotos.filter(
    (item) => !item.is_hidden && item.processing_status === "ready" && item.thumb_url,
  );

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)]">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-5 px-4 py-6 sm:px-8">
        <div className="no-print flex items-center justify-between gap-3">
          <Link
            href="/trips"
            className="glass-pill inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold text-stone-700 transition hover:text-stone-950"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>All Trips</span>
          </Link>
        </div>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50/90 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}

        {savedNotice && (
          <div className="inline-flex w-full items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/90 px-4 py-3 text-sm text-emerald-800">
            <Check className="h-4 w-4" />
            <span>Trip settings updated.</span>
          </div>
        )}

        <motion.section
          initial="hidden"
          animate="visible"
          variants={fadeVariants}
          className="no-print glass-panel overflow-hidden rounded-[30px]"
        >
          {coverDisplaySrc ? (
            <div className="relative h-64 w-full overflow-hidden bg-stone-900 sm:h-80">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={coverDisplaySrc}
                alt={`${trip.title} cover`}
                className="h-full w-full object-cover"
              />
              <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-stone-950/80 via-stone-950/25 to-transparent" />
              <div className="absolute inset-x-0 bottom-0 p-6 sm:p-8">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded-full bg-white/90 px-3 py-0.5 text-xs font-medium text-stone-800 capitalize shadow-xs">
                    <Shield className="h-3 w-3" />
                    {trip.my_role}
                  </span>
                  <span
                    className={`inline-flex items-center rounded-full px-3 py-0.5 text-xs font-medium capitalize ${
                      trip.status === "archived"
                        ? "bg-amber-100 text-amber-900"
                        : "bg-emerald-100 text-emerald-900"
                    }`}
                  >
                    {trip.status}
                  </span>
                </div>
                <h1 className="font-display mt-2.5 text-3xl font-medium tracking-tight text-white sm:text-4xl">
                  {trip.title}
                </h1>
              </div>
            </div>
          ) : null}

          <div className="p-6 sm:px-8 sm:py-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-2">
                {!coverDisplaySrc && (
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-3 py-0.5 text-xs font-medium text-stone-700 capitalize">
                        <Shield className="h-3 w-3" />
                        {trip.my_role}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-full px-3 py-0.5 text-xs font-medium capitalize ${
                          trip.status === "archived"
                            ? "bg-amber-100 text-amber-900"
                            : "bg-emerald-100 text-emerald-900"
                        }`}
                      >
                        {trip.status}
                      </span>
                    </div>

                    <h1 className="font-display text-3xl font-medium tracking-tight text-stone-900 sm:text-4xl">
                      {trip.title}
                    </h1>
                  </>
                )}
                {trip.description && (
                  <p className="max-w-2xl text-sm leading-relaxed text-[var(--ink-muted)]">
                    {trip.description}
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-4 pt-1 text-xs text-[var(--ink-muted)]">
                  {(trip.start_date || trip.end_date) && (
                    <span className="inline-flex items-center gap-1.5">
                      <Calendar className="h-3.5 w-3.5" />
                      {trip.start_date ?? "TBD"}
                      {trip.end_date ? ` → ${trip.end_date}` : ""}
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1.5">
                    <Globe2 className="h-3.5 w-3.5" />
                    {trip.default_timezone}
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShareOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-terracotta)] px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:opacity-90 sm:text-sm"
                >
                  <Share2 className="h-4 w-4" />
                  <span>Share</span>
                </button>

                <button
                  type="button"
                  onClick={() => setDrawerOpen(true)}
                  className="inline-flex items-center gap-2 rounded-full border border-[var(--border-warm)] bg-white/80 px-4 py-2 text-xs font-medium text-stone-800 transition hover:border-stone-400 sm:text-sm"
                >
                  <Users className="h-4 w-4 text-[var(--accent-terracotta)]" />
                  <span>Members ({members.length})</span>
                </button>

                {isOwner && (
                  <>
                    <button
                      type="button"
                      onClick={() => setEditing((prev) => !prev)}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-4 py-2 text-sm font-medium text-stone-800 transition hover:border-stone-400"
                    >
                      <Edit3 className="h-4 w-4" />
                      <span>{editing ? "Close Editor" : "Edit Trip"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleToggleArchive()}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-4 py-2 text-sm font-medium text-stone-800 transition hover:border-stone-400"
                    >
                      {trip.status === "archived" ? (
                        <>
                          <ArchiveRestore className="h-4 w-4" />
                          <span>Restore</span>
                        </>
                      ) : (
                        <>
                          <Archive className="h-4 w-4" />
                          <span>Archive</span>
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDeleteTrip()}
                      title="Delete trip"
                      className="inline-flex items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-4 py-2 text-sm font-medium text-red-700 transition hover:bg-red-100"
                    >
                      <Trash2 className="h-4 w-4" />
                      <span>Delete</span>
                    </button>
                  </>
                )}
              </div>
            </div>

            {editing && isOwner && (
              <form
                onSubmit={handleSaveEdit}
                className="mt-6 space-y-4 border-t border-[var(--border-warm)] pt-6"
              >
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="edit-title"
                      className="mb-1 block text-xs font-medium text-stone-700"
                    >
                      Trip Title
                    </label>
                    <input
                      id="edit-title"
                      type="text"
                      required
                      maxLength={160}
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2 text-sm text-stone-900"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="edit-timezone"
                      className="mb-1 block text-xs font-medium text-stone-700"
                    >
                      Default Timezone (IANA)
                    </label>
                    <input
                      id="edit-timezone"
                      type="text"
                      required
                      value={defaultTimezone}
                      onChange={(e) => setDefaultTimezone(e.target.value)}
                      className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2 text-sm text-stone-900"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="edit-description"
                    className="mb-1 block text-xs font-medium text-stone-700"
                  >
                    Description
                  </label>
                  <textarea
                    id="edit-description"
                    rows={2}
                    maxLength={4000}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2 text-sm text-stone-900"
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="edit-start"
                      className="mb-1 block text-xs font-medium text-stone-700"
                    >
                      Start Date
                    </label>
                    <input
                      id="edit-start"
                      type="date"
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2 text-sm text-stone-900"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="edit-end"
                      className="mb-1 block text-xs font-medium text-stone-700"
                    >
                      End Date
                    </label>
                    <input
                      id="edit-end"
                      type="date"
                      value={endDate}
                      min={startDate || undefined}
                      onChange={(e) => setEndDate(e.target.value)}
                      className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2 text-sm text-stone-900"
                    />
                  </div>
                </div>

                <div>
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-stone-700">
                      <ImageIcon className="h-3.5 w-3.5" />
                      Trip Cover Photo
                    </span>
                    {coverMediaId && (
                      <button
                        type="button"
                        onClick={() => setCoverMediaId(null)}
                        className="text-xs font-medium text-stone-500 hover:text-stone-900"
                      >
                        Clear cover
                      </button>
                    )}
                  </div>

                  {selectableCoverPhotos.length === 0 ? (
                    <p className="rounded-xl border border-dashed border-[var(--border-warm)] px-3.5 py-3 text-xs text-[var(--ink-muted)]">
                      Upload photos below first, then pick any photo here (or click &ldquo;Set as
                      Cover&rdquo; directly on a photo card).
                    </p>
                  ) : (
                    <div className="flex gap-2.5 overflow-x-auto pb-1">
                      {selectableCoverPhotos.map((photo) => {
                        const selected = coverMediaId === photo.id;
                        const src = resolveApiAssetUrl(photo.thumb_url);
                        return (
                          <button
                            key={photo.id}
                            type="button"
                            onClick={() => setCoverMediaId(photo.id)}
                            className={`relative h-16 w-24 shrink-0 overflow-hidden rounded-xl border-2 transition ${
                              selected
                                ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/25"
                                : "border-[var(--border-warm)] opacity-80 hover:opacity-100"
                            }`}
                          >
                            {src && (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                src={src}
                                alt={photo.original_filename}
                                className="h-full w-full object-cover"
                              />
                            )}
                            {selected && (
                              <span className="absolute top-1 right-1 inline-flex h-4 w-4 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-white">
                                <Check className="h-2.5 w-2.5" />
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setEditing(false)}
                    className="rounded-full px-4 py-2 text-xs font-medium text-stone-600 hover:bg-stone-100"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="rounded-full bg-[var(--accent-terracotta)] px-5 py-2 text-xs font-medium text-white transition hover:opacity-90 disabled:opacity-60"
                  >
                    {saving ? "Saving…" : "Save Trip Details"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </motion.section>

        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <div className="glass-pill inline-flex flex-wrap rounded-full p-1">
            <button
              type="button"
              onClick={() => selectTab("photos")}
              className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-semibold transition sm:text-sm ${
                activeTab === "photos"
                  ? "bg-stone-900 text-white shadow-xs"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <span>Photos</span>
              {tripPhotos.length > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] ${
                    activeTab === "photos" ? "bg-white/20 text-white" : "bg-stone-100 text-stone-700"
                  }`}
                >
                  {tripPhotos.filter((p) => !p.is_hidden).length}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => selectTab("timeline")}
              className={`rounded-full px-4 py-1.5 text-xs font-semibold transition sm:text-sm ${
                activeTab === "timeline"
                  ? "bg-stone-900 text-white shadow-xs"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              Timeline &amp; Map
            </button>
            <button
              type="button"
              onClick={() => selectTab("highlights")}
              className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-semibold transition sm:text-sm ${
                activeTab === "highlights"
                  ? "bg-stone-900 text-white shadow-xs"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <Film className="h-3.5 w-3.5" />
              <span>AI Reels &amp; Print</span>
              {highlightsCount > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] ${
                    activeTab === "highlights"
                      ? "bg-white/20 text-white"
                      : "bg-stone-100 text-stone-700"
                  }`}
                >
                  {highlightsCount}
                </span>
              )}
            </button>
          </div>

          {activeTab !== "highlights" && (
            <div className="glass-pill flex flex-wrap items-center gap-1.5 rounded-full px-2.5 py-1">
              <span className="inline-flex items-center gap-1 px-1.5 text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                <Sparkles className="h-3 w-3 text-[var(--accent-terracotta)]" />
                Story Lens:
              </span>
              <button
                type="button"
                onClick={() => setStoryUserId(null)}
                className={`rounded-full px-2.5 py-1 text-xs font-medium transition ${
                  storyUserId === null
                    ? "bg-stone-900 text-white"
                    : "text-stone-600 hover:bg-stone-100"
                }`}
              >
                Everyone
              </button>
              <button
                type="button"
                onClick={() => setStoryUserId(user.id)}
                className={`rounded-full px-2.5 py-1 text-xs font-medium transition ${
                  storyUserId === user.id
                    ? "bg-[var(--accent-terracotta)] text-white"
                    : "text-stone-600 hover:bg-stone-100"
                }`}
              >
                My Story
              </button>
              {members
                .filter((m) => m.user_id !== user.id)
                .map((m) => (
                  <button
                    key={m.user_id}
                    type="button"
                    onClick={() => setStoryUserId(m.user_id)}
                    className={`rounded-full px-2.5 py-1 text-xs font-medium transition ${
                      storyUserId === m.user_id
                        ? "bg-[var(--accent-terracotta)] text-white"
                        : "text-stone-600 hover:bg-stone-100"
                    }`}
                  >
                    {m.display_name}
                  </button>
                ))}
            </div>
          )}
        </div>

        {visitedTabs.has("photos") && (
          <div className={activeTab === "photos" ? "block" : "hidden"}>
            <TripMediaWorkspace
              tripId={trip.id}
              myRole={trip.my_role}
              currentUserId={user.id}
              coverMediaId={trip.cover_media_id ?? null}
              defaultTimezone={trip.default_timezone}
              members={members}
              storyUserId={storyUserId}
              onTripUpdated={syncForm}
              onMediaSynced={setTripPhotos}
            />
          </div>
        )}
        {visitedTabs.has("timeline") && (
          <div className={activeTab === "timeline" ? "block" : "hidden"}>
            <TripTimelineView
              tripId={trip.id}
              myRole={trip.my_role}
              storyUserId={storyUserId}
              onStopsLoaded={setTimelineStops}
              onGoToUpload={() => selectTab("photos")}
            />
          </div>
        )}
        {visitedTabs.has("highlights") && (
          <div className={activeTab === "highlights" ? "block" : "hidden"}>
            <HighlightsWorkspace
              tripId={trip.id}
              myRole={trip.my_role}
              photos={tripPhotos}
              stops={timelineStops}
              onCountChanged={setHighlightsCount}
            />
          </div>
        )}
      </main>

      <MembersInvitesDrawer
        open={drawerOpen}
        tripId={trip.id}
        myRole={trip.my_role}
        currentUserId={user.id}
        members={members}
        onClose={() => setDrawerOpen(false)}
        onMembersUpdated={handleMembersUpdated}
        onLeftTrip={() => router.push("/trips")}
      />

      <SharePrivacyModal
        open={shareOpen}
        tripId={trip.id}
        tripTitle={trip.title}
        myRole={trip.my_role}
        photos={tripPhotos}
        onClose={() => setShareOpen(false)}
      />
    </div>
  );
}
