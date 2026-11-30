"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Check, CheckSquare, Copy, ExternalLink, Globe2, Image as ImageIcon, Lock, Square, Users, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import {
  ApiClientError,
  getTripShareSettings,
  resolveApiAssetUrl,
  updateTripShareSettings,
  type MediaItemResponse,
  type TripRole,
  type TripShareSettingsResponse,
  type TripVisibility,
} from "@/lib/api-client";
import {
  motionDurations,
  motionSprings,
  reducedMotionTransition,
} from "@/lib/motion-tokens";

interface SharePrivacyModalProps {
  open: boolean;
  tripId: string;
  tripTitle: string;
  myRole: TripRole;
  photos: MediaItemResponse[];
  onClose: () => void;
  onSettingsUpdated?: (settings: TripShareSettingsResponse) => void;
}

const VISIBILITY_OPTIONS: {
  value: TripVisibility;
  label: string;
  desc: string;
  icon: typeof Lock;
}[] = [
  {
    value: "private",
    label: "Private",
    desc: "Only you — hidden from World Feed and public links.",
    icon: Lock,
  },
  {
    value: "group",
    label: "Group Members",
    desc: "Shared only with invited trip members.",
    icon: Users,
  },
  {
    value: "public",
    label: "Share to World",
    desc: "Publish selected photos to World Stories (/explore & /t/slug).",
    icon: Globe2,
  },
];

export function SharePrivacyModal({
  open,
  tripId,
  tripTitle,
  myRole,
  photos,
  onClose,
  onSettingsUpdated,
}: SharePrivacyModalProps) {
  const prefersReducedMotion = useReducedMotion();
  const isOwner = myRole === "owner";

  const shareablePhotos = useMemo(
    () => photos.filter((p) => !p.is_hidden && p.processing_status === "ready"),
    [photos],
  );

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [savedToast, setSavedToast] = useState(false);

  const [visibility, setVisibility] = useState<TripVisibility>("group");
  const [shareSlug, setShareSlug] = useState("");
  const [allowDownloads, setAllowDownloads] = useState(true);
  const [ogTitle, setOgTitle] = useState("");
  const [ogDescription, setOgDescription] = useState("");
  const [selectedMediaIds, setSelectedMediaIds] = useState<Set<string>>(new Set());

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getTripShareSettings(tripId);
      setVisibility(data.visibility);
      setShareSlug(data.share_slug ?? "");
      setAllowDownloads(data.allow_downloads);
      setOgTitle(data.og_title ?? "");
      setOgDescription(data.og_description ?? "");
      if (data.shared_media_ids && data.shared_media_ids.length > 0) {
        setSelectedMediaIds(new Set(data.shared_media_ids));
      } else {
        setSelectedMediaIds(new Set(shareablePhotos.map((p) => p.id)));
      }
      onSettingsUpdated?.(data);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not load sharing settings");
    } finally {
      setLoading(false);
    }
  }, [onSettingsUpdated, shareablePhotos, tripId]);

  useEffect(() => {
    if (open) {
      void loadSettings();
    }
  }, [open, loadSettings]);

  const allSelected =
    shareablePhotos.length > 0 && shareablePhotos.every((p) => selectedMediaIds.has(p.id));

  function toggleAllPhotos() {
    if (allSelected) {
      setSelectedMediaIds(new Set());
    } else {
      setSelectedMediaIds(new Set(shareablePhotos.map((p) => p.id)));
    }
  }

  function toggleOnePhoto(mediaId: string) {
    setSelectedMediaIds((prev) => {
      const next = new Set(prev);
      if (next.has(mediaId)) next.delete(mediaId);
      else next.add(mediaId);
      return next;
    });
  }

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    if (!isOwner) return;
    if (visibility === "public" && shareablePhotos.length > 0 && selectedMediaIds.size === 0) {
      setError("Select at least one photo (or click Select All) to share with the World.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const updated = await updateTripShareSettings(tripId, {
        visibility,
        share_slug: shareSlug.trim() || null,
        allow_downloads: allowDownloads,
        og_title: ogTitle.trim() || null,
        og_description: ogDescription.trim() || null,
        shared_media_ids:
          visibility === "public" ? Array.from(selectedMediaIds) : null,
      });
      setVisibility(updated.visibility);
      setShareSlug(updated.share_slug ?? "");
      setAllowDownloads(updated.allow_downloads);
      setSavedToast(true);
      setTimeout(() => setSavedToast(false), 2400);
      onSettingsUpdated?.(updated);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not save sharing settings");
    } finally {
      setSaving(false);
    }
  }

  const publicUrl =
    typeof window !== "undefined" && shareSlug
      ? `${window.location.origin}/t/${shareSlug}`
      : shareSlug
        ? `/t/${shareSlug}`
        : "";

  async function handleCopyLink() {
    if (!publicUrl) return;
    try {
      await navigator.clipboard.writeText(publicUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2200);
    } catch {
      // Clipboard blocked in non-HTTPS contexts
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Share trip to the world"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
            onClick={onClose}
            className="fixed inset-0 bg-stone-950/45 backdrop-blur-sm"
          />

          <motion.div
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 10 }}
            animate={prefersReducedMotion ? { opacity: 1 } : { opacity: 1, scale: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 10 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
            className="glass-panel relative z-10 max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-[32px] bg-white/88 p-6 shadow-2xl"
          >
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="font-display text-2xl font-medium text-stone-900">
                  Share &amp; World Publishing
                </h2>
                <p className="text-xs text-[var(--ink-muted)]">{tripTitle}</p>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="rounded-full p-2 text-stone-500 hover:bg-stone-200/60"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {error && (
              <div className="mb-3 rounded-2xl border border-red-200 bg-red-50/90 px-3.5 py-2.5 text-xs text-red-800">
                {error}
              </div>
            )}
            {savedToast && (
              <div className="mb-3 inline-flex w-full items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/90 px-3.5 py-2 text-xs font-medium text-emerald-800">
                <Check className="h-4 w-4" />
                <span>Sharing settings saved.</span>
              </div>
            )}

            {loading ? (
              <div className="h-48 animate-pulse rounded-3xl bg-stone-200/70" />
            ) : (
              <form onSubmit={handleSave} className="space-y-4">
                <div className="grid gap-2.5 sm:grid-cols-3">
                  {VISIBILITY_OPTIONS.map((opt) => {
                    const Icon = opt.icon;
                    const active = visibility === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        disabled={!isOwner}
                        onClick={() => setVisibility(opt.value)}
                        className={`flex flex-col gap-1.5 rounded-2xl border p-3.5 text-left transition ${
                          active
                            ? "border-[var(--accent-terracotta)] bg-amber-50/80 ring-2 ring-[var(--accent-terracotta)]/20"
                            : "border-[var(--border-warm)] bg-white/70 hover:border-stone-400"
                        } disabled:opacity-75`}
                      >
                        <div className="flex items-center gap-2">
                          <Icon className="h-4 w-4 shrink-0 text-[var(--accent-terracotta)]" />
                          <span className="text-xs font-semibold text-stone-900">{opt.label}</span>
                        </div>
                        <p className="text-[11px] leading-snug text-[var(--ink-muted)]">{opt.desc}</p>
                      </button>
                    );
                  })}
                </div>

                {visibility === "public" && (
                  <div className="space-y-4 rounded-3xl border border-[var(--border-warm)] bg-white/75 p-4">
                    {/* Photo Selector for Public World Story */}
                    <div className="space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="text-xs font-semibold text-stone-900">
                            Select Photos to Share With the World ({selectedMediaIds.size} of{" "}
                            {shareablePhotos.length})
                          </span>
                          <p className="text-[11px] text-[var(--ink-muted)]">
                            Only selected photos and stops will appear publicly on World Stories.
                          </p>
                        </div>
                        {isOwner && shareablePhotos.length > 0 && (
                          <button
                            type="button"
                            onClick={toggleAllPhotos}
                            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-xs font-medium text-stone-800 hover:border-stone-400"
                          >
                            {allSelected ? (
                              <>
                                <CheckSquare className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                                <span>Deselect All</span>
                              </>
                            ) : (
                              <>
                                <Square className="h-3.5 w-3.5" />
                                <span>Select All Photos</span>
                              </>
                            )}
                          </button>
                        )}
                      </div>

                      {shareablePhotos.length > 0 ? (
                        <div className="grid max-h-48 grid-cols-4 gap-2 overflow-y-auto rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/60 p-2 sm:grid-cols-6">
                          {shareablePhotos.map((p) => {
                            const picked = selectedMediaIds.has(p.id);
                            const thumb = resolveApiAssetUrl(p.thumb_url);
                            return (
                              <button
                                key={p.id}
                                type="button"
                                disabled={!isOwner}
                                onClick={() => toggleOnePhoto(p.id)}
                                className={`relative aspect-square overflow-hidden rounded-xl border-2 transition ${
                                  picked
                                    ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/20"
                                    : "border-transparent opacity-60 hover:opacity-100"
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
                                  <span className="absolute top-1 right-1 inline-flex h-4 w-4 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-white">
                                    <Check className="h-2.5 w-2.5" />
                                  </span>
                                )}
                              </button>
                            );
                          })}
                        </div>
                      ) : (
                        <p className="text-xs text-[var(--ink-muted)]">
                          Upload ready photos first to share them with the world.
                        </p>
                      )}
                    </div>

                    <div className="grid gap-2.5 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-stone-700">
                          Public Link Slug (/t/slug)
                        </label>
                        <input
                          type="text"
                          disabled={!isOwner}
                          value={shareSlug}
                          onChange={(e) => setShareSlug(e.target.value)}
                          placeholder="auto-generated-on-save"
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs text-stone-900"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-stone-700">
                          Public Story Title
                        </label>
                        <input
                          type="text"
                          disabled={!isOwner}
                          value={ogTitle}
                          onChange={(e) => setOgTitle(e.target.value)}
                          placeholder={tripTitle}
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs text-stone-900"
                        />
                      </div>
                    </div>

                    <div>
                      <label className="mb-1 block text-xs font-medium text-stone-700">
                        Story Summary (shown on World Feed &amp; Link Previews)
                      </label>
                      <input
                        type="text"
                        disabled={!isOwner}
                        value={ogDescription}
                        onChange={(e) => setOgDescription(e.target.value)}
                        placeholder="Interactive journey map, curated photos, and local bites."
                        className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs text-stone-900"
                      />
                    </div>

                    <label className="flex cursor-pointer items-center gap-2 text-xs text-stone-700">
                      <input
                        type="checkbox"
                        disabled={!isOwner}
                        checked={allowDownloads}
                        onChange={(e) => setAllowDownloads(e.target.checked)}
                        className="accent-[var(--accent-terracotta)]"
                      />
                      <span>Allow visitors to download shared photo ZIPs</span>
                    </label>

                    {shareSlug && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-stone-100/80 px-3.5 py-2">
                        <span className="truncate text-xs font-medium text-stone-700">
                          /t/{shareSlug}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => void handleCopyLink()}
                            className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-[11px] font-medium text-stone-800 shadow-2xs"
                          >
                            {copied ? (
                              <Check className="h-3 w-3 text-emerald-600" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                            <span>{copied ? "Copied" : "Copy"}</span>
                          </button>
                          <a
                            href={`/t/${shareSlug}`}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-full bg-stone-900 px-2.5 py-1 text-[11px] font-medium text-white"
                          >
                            <ExternalLink className="h-3 w-3" />
                            <span>Open</span>
                          </a>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <div className="flex justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={onClose}
                    className="rounded-full px-4 py-2 text-xs font-medium text-stone-600 hover:bg-stone-100"
                  >
                    Close
                  </button>
                  {isOwner && (
                    <button
                      type="submit"
                      disabled={saving}
                      className="rounded-full bg-[var(--accent-terracotta)] px-5 py-2 text-xs font-semibold text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
                    >
                      {saving
                        ? "Publishing…"
                        : visibility === "public"
                          ? "Publish to World"
                          : "Save Visibility"}
                    </button>
                  )}
                </div>
              </form>
            )}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
