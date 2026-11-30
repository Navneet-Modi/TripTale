"use client";

import { Compass, Download, Film, Globe2, Image as ImageIcon, MapPin, X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import {
  ApiClientError,
  downloadPublicTripZip,
  resolveApiAssetUrl,
  type MediaItemResponse,
  type PublicTripBundleResponse,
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
      <div className="flex h-[380px] items-center justify-center rounded-3xl border border-[var(--border-warm)] bg-[var(--surface-card)] text-xs text-[var(--ink-muted)]">
        Loading interactive journey map…
      </div>
    ),
  },
);

interface PublicTripStoryViewProps {
  bundle: PublicTripBundleResponse;
  slug: string;
}

export function PublicTripStoryView({ bundle, slug }: PublicTripStoryViewProps) {
  const { trip, share, owner_name: ownerName, timeline, playback, media, highlights } = bundle;
  const coverSrc = resolveApiAssetUrl(trip.cover_display_url || trip.cover_thumb_url);

  const [activeStopId, setActiveStopId] = useState<string | null>(
    playback.stops[0]?.id ?? timeline.stops[0]?.id ?? null,
  );
  const [stopFocusTick, setStopFocusTick] = useState(0);
  const [mapExpanded, setMapExpanded] = useState(false);
  const [lightboxPhoto, setLightboxPhoto] = useState<MediaItemResponse | null>(null);
  const [downloadingZip, setDownloadingZip] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDownloadAllZip() {
    if (!share.allow_downloads || media.length === 0) return;
    setDownloadingZip(true);
    setError(null);
    try {
      await downloadPublicTripZip(slug, media.map((m) => m.id));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not download archive");
    } finally {
      setDownloadingZip(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-stone-900">
      <header className="sticky top-0 z-30 border-b border-[var(--border-warm)]/80 bg-[var(--bg-canvas)]/90 backdrop-blur-lg">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <Link href="/explore" className="inline-flex items-center gap-2.5 text-stone-900">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[var(--accent-terracotta)]/12 text-[var(--accent-terracotta)]">
              <Compass className="h-4 w-4" />
            </span>
            <span className="font-display text-xl font-semibold tracking-tight">TripTale</span>
          </Link>

          <div className="flex items-center gap-2.5">
            {share.allow_downloads && media.length > 0 && (
              <button
                type="button"
                disabled={downloadingZip}
                onClick={() => void handleDownloadAllZip()}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-4 py-1.5 text-xs font-semibold text-stone-800 hover:border-stone-400 disabled:opacity-60"
              >
                <Download className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                <span>{downloadingZip ? "Preparing ZIP…" : "Download Trip ZIP"}</span>
              </button>
            )}
            <Link
              href="/explore"
              className="rounded-full bg-stone-900 px-4 py-1.5 text-xs font-semibold text-white hover:opacity-90"
            >
              Explore Stories
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-10 px-5 py-8 sm:px-8">
        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}

        <section className="overflow-hidden rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] shadow-sm">
          {coverSrc && (
            <div className="relative h-72 w-full bg-stone-900 sm:h-96">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={coverSrc} alt={trip.title} className="h-full w-full object-cover" />
              <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-stone-950/80 via-stone-950/25 to-transparent" />
              <div className="absolute inset-x-0 bottom-0 p-6 sm:p-10">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-white/90 px-3 py-1 text-xs font-semibold text-stone-900">
                  <Globe2 className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                  <span>Shared Story · by {ownerName}</span>
                </span>
                <h1 className="font-display mt-3 text-3xl font-medium tracking-tight text-white sm:text-5xl">
                  {share.og_title || trip.title}
                </h1>
              </div>
            </div>
          )}

          <div className="space-y-2 p-6 sm:p-8">
            {!coverSrc && (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-950">
                  <Globe2 className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                  <span>Shared Story · by {ownerName}</span>
                </span>
                <h1 className="font-display text-3xl font-medium tracking-tight text-stone-900 sm:text-5xl">
                  {share.og_title || trip.title}
                </h1>
              </>
            )}
            {(share.og_description || trip.description) && (
              <p className="max-w-3xl text-sm leading-relaxed text-[var(--ink-muted)] sm:text-base">
                {share.og_description || trip.description}
              </p>
            )}
            <div className="flex flex-wrap items-center gap-3 pt-2 text-xs text-[var(--ink-muted)]">
              {(trip.start_date || trip.end_date) && (
                <span>
                  {trip.start_date ?? ""} {trip.end_date ? `→ ${trip.end_date}` : ""}
                </span>
              )}
              <span>· {timeline.stops.length} stops</span>
              <span>· {media.length} photos</span>
            </div>
          </div>
        </section>

        {highlights.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-center gap-2">
              <Film className="h-5 w-5 text-[var(--accent-terracotta)]" />
              <h2 className="font-display text-2xl font-medium text-stone-900">
                Curated Highlights
              </h2>
            </div>
            <div className="grid gap-5 md:grid-cols-2">
              {highlights.map((col) => (
                <article
                  key={col.id}
                  className="space-y-3 rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-5 shadow-xs"
                >
                  <div>
                    <h3 className="font-display text-xl font-medium text-stone-900">{col.title}</h3>
                    {col.subtitle && (
                      <p className="text-xs text-[var(--ink-muted)]">{col.subtitle}</p>
                    )}
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {col.items.slice(0, 4).map((item) => {
                      const thumb = resolveApiAssetUrl(item.thumb_url);
                      return (
                        <div
                          key={item.id}
                          className="aspect-square overflow-hidden rounded-xl bg-stone-100"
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
                        </div>
                      );
                    })}
                  </div>
                  {share.allow_downloads && col.artifacts.some((a) => a.status === "ready") && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {col.artifacts
                        .filter((a) => a.status === "ready" && a.download_url)
                        .map((art) => (
                          <a
                            key={art.id}
                            href={resolveApiAssetUrl(art.download_url) ?? "#"}
                            download
                            className="inline-flex items-center gap-1 rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-[11px] font-medium text-stone-800 hover:border-stone-400"
                          >
                            <Download className="h-3 w-3 text-[var(--accent-terracotta)]" />
                            <span>{art.export_format.replaceAll("_", " ")}</span>
                          </a>
                        ))}
                    </div>
                  )}
                </article>
              ))}
            </div>
          </section>
        )}

        {playback.stops.length > 0 && (
          <section className="space-y-4">
            <h2 className="font-display text-2xl font-medium text-stone-900">
              Journey Map &amp; Timeline
            </h2>
            <div
              className={
                mapExpanded
                  ? "space-y-6"
                  : "grid gap-6 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:items-start"
              }
            >
              <div className={mapExpanded ? "" : "lg:sticky lg:top-20"}>
                <JourneyPlaybackMap
                  playback={playback}
                  activeStopId={activeStopId}
                  stopFocusTick={stopFocusTick}
                  onSelectStop={(stopId) => setActiveStopId(stopId)}
                  expanded={mapExpanded}
                  onToggleExpand={() => setMapExpanded((prev) => !prev)}
                />
              </div>

              <div className="space-y-4">
                {timeline.stops.map((stop, idx) => {
                  const isFocused = activeStopId === stop.id;
                  return (
                    <article
                      key={stop.id}
                      onClick={() => {
                        setActiveStopId(stop.id);
                        setStopFocusTick((t) => t + 1);
                      }}
                      className={`cursor-pointer space-y-3 rounded-3xl border bg-[var(--bg-surface)] p-5 transition ${
                        isFocused
                          ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/20"
                          : "border-[var(--border-warm)] hover:border-stone-300"
                      }`}
                    >
                      <div className="flex items-center gap-2 text-xs text-[var(--ink-muted)]">
                        <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-[10px] font-bold text-white">
                          {idx + 1}
                        </span>
                        <MapPin className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                        <span className="font-semibold text-stone-900">
                          {stop.place_name || stop.title}
                        </span>
                      </div>

                      <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
                        {stop.media.map((photo) => {
                          const thumb = resolveApiAssetUrl(photo.thumb_url);
                          return (
                            <button
                              key={photo.id}
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setLightboxPhoto(photo);
                              }}
                              className="aspect-square overflow-hidden rounded-xl bg-stone-100"
                            >
                              {thumb ? (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img
                                  src={thumb}
                                  alt={photo.caption || photo.original_filename}
                                  className="h-full w-full object-cover"
                                />
                              ) : (
                                <ImageIcon className="m-auto h-5 w-5 text-stone-400" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>
          </section>
        )}
      </main>

      {lightboxPhoto && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-950/80 p-4 backdrop-blur-xs"
          onClick={() => setLightboxPhoto(null)}
        >
          <div
            className="relative max-h-[90vh] max-w-3xl overflow-hidden rounded-3xl bg-stone-950 p-3"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setLightboxPhoto(null)}
              className="absolute top-4 right-4 rounded-full bg-stone-900/80 p-2 text-white"
            >
              <X className="h-4 w-4" />
            </button>
            {lightboxPhoto.media_type === "video" && resolveApiAssetUrl(lightboxPhoto.video_url) ? (
              <video
                src={resolveApiAssetUrl(lightboxPhoto.video_url) ?? ""}
                poster={resolveApiAssetUrl(lightboxPhoto.display_url || lightboxPhoto.thumb_url) ?? undefined}
                controls
                playsInline
                autoPlay
                className="max-h-[78vh] w-full rounded-2xl object-contain"
              />
            ) : resolveApiAssetUrl(lightboxPhoto.display_url || lightboxPhoto.thumb_url) && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={resolveApiAssetUrl(lightboxPhoto.display_url || lightboxPhoto.thumb_url) ?? ""}
                alt={lightboxPhoto.caption || lightboxPhoto.original_filename}
                className="max-h-[78vh] w-full rounded-2xl object-contain"
              />
            )}
            <div className="flex items-center justify-between px-2 pt-2 text-xs text-stone-300">
              <span>{lightboxPhoto.caption || lightboxPhoto.place_name || lightboxPhoto.original_filename}</span>
              {share.allow_downloads && lightboxPhoto.original_url && (
                <a
                  href={resolveApiAssetUrl(lightboxPhoto.original_url) ?? "#"}
                  download={lightboxPhoto.original_filename}
                  className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1 text-xs font-semibold text-stone-900"
                >
                  <Download className="h-3 w-3" />
                  <span>Download</span>
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
