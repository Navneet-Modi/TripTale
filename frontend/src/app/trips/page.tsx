"use client";

import { motion, useReducedMotion } from "framer-motion";
import { Archive, Calendar, Compass, Globe2, Plus, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AppHeader } from "@/components/AppHeader";
import { useAuth } from "@/components/AuthProvider";
import { CreateTripModal } from "@/components/CreateTripModal";
import {
  ApiClientError,
  listTrips,
  resolveApiAssetUrl,
  type TripDetailResponse,
  type TripStatusFilter,
  type TripSummaryResponse,
} from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

const FILTER_TABS: { value: TripStatusFilter; label: string }[] = [
  { value: "active", label: "Active" },
  { value: "archived", label: "Archived" },
  { value: "all", label: "All Trips" },
];

export default function TripsDashboardPage() {
  const prefersReducedMotion = useReducedMotion();
  const router = useRouter();
  const { isLoading: authLoading, isAuthenticated } = useAuth();

  const [statusFilter, setStatusFilter] = useState<TripStatusFilter>("active");
  const [trips, setTrips] = useState<TripSummaryResponse[]>([]);
  const [loadingTrips, setLoadingTrips] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace("/auth/login?next=/trips");
    }
  }, [authLoading, isAuthenticated, router]);

  const loadTrips = useCallback(async () => {
    if (!isAuthenticated) {
      return;
    }
    setLoadingTrips(true);
    setError(null);
    try {
      const data = await listTrips(statusFilter);
      setTrips(data);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not load trips");
    } finally {
      setLoadingTrips(false);
    }
  }, [isAuthenticated, statusFilter]);

  useEffect(() => {
    if (isAuthenticated) {
      void loadTrips();
    }
  }, [isAuthenticated, loadTrips]);

  function handleCreated(detail: TripDetailResponse) {
    setCreateOpen(false);
    router.push(`/trips/${detail.trip.id}`);
  }

  const containerVariants = resolveMotionVariants(
    prefersReducedMotion,
    motionVariants.staggerContainer,
  );
  const itemVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);
  const cardHoverVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.cardHover);

  if (authLoading || !isAuthenticated) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)]">
        <AppHeader />
        <main className="mx-auto max-w-6xl px-6 py-12">
          <div className="h-48 animate-pulse rounded-3xl bg-stone-200/60" />
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)]">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-8 px-5 py-10 sm:px-8 sm:py-12">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-widest text-[var(--accent-terracotta)] uppercase">
              Travel Library
            </p>
            <h1 className="font-display mt-1 text-4xl font-medium tracking-tight text-stone-900">
              Your Trip Stories
            </h1>
          </div>

          <button
            type="button"
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-5 py-2.5 text-sm font-medium text-white shadow-sm transition hover:opacity-90"
          >
            <Plus className="h-4 w-4" />
            <span>New Trip</span>
          </button>
        </div>

        <div className="flex items-center gap-2">
          <div className="glass-pill inline-flex rounded-full p-1">
            {FILTER_TABS.map((tab) => {
              const active = statusFilter === tab.value;
              return (
                <button
                  key={tab.value}
                  type="button"
                  onClick={() => setStatusFilter(tab.value)}
                  className={`rounded-full px-4 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-stone-900 text-white shadow-xs"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}

        {loadingTrips ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((idx) => (
              <div key={idx} className="h-48 animate-pulse rounded-3xl bg-stone-200/60" />
            ))}
          </div>
        ) : trips.length === 0 ? (
          <div className="rounded-3xl border border-dashed border-[var(--border-warm)] bg-[var(--bg-surface)] px-6 py-16 text-center">
            <div className="mx-auto mb-3 inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-stone-100 text-[var(--accent-terracotta)]">
              <Compass className="h-6 w-6" />
            </div>
            <h2 className="text-lg font-semibold text-stone-900">
              {statusFilter === "archived" ? "No archived trips" : "No trip stories yet"}
            </h2>
            <p className="mx-auto mt-1 max-w-md text-sm text-[var(--ink-muted)]">
              {statusFilter === "archived"
                ? "Archived trips appear here when you tuck past adventures away."
                : "Create your first trip to organize memories and invite friends."}
            </p>
            {statusFilter !== "archived" && (
              <button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="mt-5 inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-5 py-2.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90"
              >
                <Plus className="h-4 w-4" />
                <span>Create First Trip</span>
              </button>
            )}
          </div>
        ) : (
          <motion.div
            initial="hidden"
            animate="visible"
            variants={containerVariants}
            className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3"
          >
            {trips.map((trip) => {
              const coverSrc = resolveApiAssetUrl(trip.cover_thumb_url);
              return (
                <motion.div key={trip.id} variants={itemVariants}>
                  <Link href={`/trips/${trip.id}`} className="block h-full">
                    <motion.article
                      whileHover={prefersReducedMotion ? undefined : "hover"}
                      initial="rest"
                      animate="rest"
                      variants={cardHoverVariants}
                      className="glass-panel group flex h-full flex-col justify-between overflow-hidden rounded-[28px] transition-shadow hover:shadow-lg"
                    >
                      <div>
                        <div className="relative h-44 w-full overflow-hidden bg-gradient-to-br from-[#ede4d4] via-[#f5efe4] to-[#dfe8e2]">
                          {coverSrc ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={coverSrc}
                              alt={`${trip.title} cover`}
                              className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                            />
                          ) : (
                            <div className="flex h-full w-full items-center justify-center">
                              <Compass className="h-8 w-8 text-stone-400/80" />
                            </div>
                          )}
                          <div className="pointer-events-none absolute inset-x-0 top-0 flex items-center justify-between p-3.5">
                            <span className="inline-flex items-center rounded-full bg-stone-950/65 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-xs capitalize">
                              {trip.my_role}
                            </span>
                            {trip.status === "archived" && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100/90 px-2.5 py-0.5 text-[11px] font-medium text-amber-900 backdrop-blur-xs">
                                <Archive className="h-3 w-3" />
                                Archived
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="space-y-1.5 p-6 pb-0">
                          <h2 className="font-display text-2xl font-medium tracking-tight text-stone-900">
                            {trip.title}
                          </h2>
                          {trip.description && (
                            <p className="line-clamp-2 text-xs leading-relaxed text-[var(--ink-muted)]">
                              {trip.description}
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-[var(--border-warm)] px-6 py-4 text-xs text-[var(--ink-muted)]">
                        {(trip.start_date || trip.end_date) && (
                          <span className="inline-flex items-center gap-1">
                            <Calendar className="h-3.5 w-3.5" />
                            {trip.start_date ?? "TBD"}
                            {trip.end_date ? ` → ${trip.end_date}` : ""}
                          </span>
                        )}
                        <span className="inline-flex items-center gap-1">
                          <Globe2 className="h-3.5 w-3.5" />
                          {trip.default_timezone}
                        </span>
                        <span className="ml-auto inline-flex items-center gap-1 font-medium text-stone-700">
                          <Users className="h-3.5 w-3.5" />
                          {trip.member_count}
                        </span>
                      </div>
                    </motion.article>
                  </Link>
                </motion.div>
              );
            })}
          </motion.div>
        )}
      </main>

      <CreateTripModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={handleCreated}
      />
    </div>
  );
}
