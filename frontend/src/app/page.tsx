"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, BookOpen, Compass, Film, MapPin, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { AppHeader } from "@/components/AppHeader";
import { useAuth } from "@/components/AuthProvider";
import { fetchHealth, type HealthResponse } from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

const STORY_PILLARS = [
  {
    icon: MapPin,
    title: "Animated Journey Maps",
    description:
      "Fluid route playback with camera easing, clustered stops, and photos popping up right where memories happened.",
  },
  {
    icon: Film,
    title: "Group Stories & Personal Cuts",
    description:
      "Merge everyone's camera rolls with smart deduplication, or switch to your own personal story view in one tap.",
  },
  {
    icon: BookOpen,
    title: "Posters, Frames & Social Reels",
    description:
      "Design postcards, gallery wall frames, vertical social video reels, and world-ready photo stories without clutter.",
  },
] as const;

export default function HomePage() {
  const prefersReducedMotion = useReducedMotion();
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof Error && err.name === "AbortError") {
          return;
        }
        setHealthError("Backend unavailable");
      });

    return () => controller.abort();
  }, []);

  const containerVariants = resolveMotionVariants(
    prefersReducedMotion,
    motionVariants.staggerContainer,
  );
  const itemVariants = resolveMotionVariants(
    prefersReducedMotion,
    motionVariants.fadeSlideUp,
  );
  const cardVariants = resolveMotionVariants(
    prefersReducedMotion,
    motionVariants.cardHover,
  );

  const isHealthy = health?.status === "ok" && health.database === "connected";

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-primary)]">
      <AppHeader />
      <main className="mx-auto flex max-w-5xl flex-col gap-12 px-6 py-14 sm:px-10 sm:py-20">
        <motion.header
          initial="hidden"
          animate="visible"
          variants={containerVariants}
          className="flex flex-col gap-6"
        >
          <motion.div
            variants={itemVariants}
            className="flex flex-wrap items-center justify-between gap-4"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--border-warm)] bg-[var(--bg-surface)] px-4 py-1.5 text-sm font-medium shadow-xs">
              <Compass className="h-4 w-4 text-[var(--accent-terracotta)]" />
              <span>Visual Travel Memories</span>
            </div>

            <div
              role="status"
              aria-live="polite"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--border-warm)] bg-[var(--bg-surface)] px-3.5 py-1.5 text-xs font-medium text-[var(--ink-muted)]"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  isHealthy
                    ? "bg-[var(--accent-sage)]"
                    : healthError
                      ? "bg-[var(--accent-terracotta)]"
                      : "bg-amber-500"
                }`}
              />
              {isHealthy ? (
                <span>API &amp; Postgres connected ({health.domains.length} domains)</span>
              ) : healthError ? (
                <span>{healthError}</span>
              ) : (
                <span>Checking backend health…</span>
              )}
            </div>
          </motion.div>

          <motion.div variants={itemVariants} className="max-w-3xl space-y-5">
            <p className="inline-flex items-center gap-1.5 text-xs font-semibold tracking-widest text-[var(--accent-terracotta)] uppercase">
              <Sparkles className="h-3.5 w-3.5" />
              Phase 1 · Accounts, Trips &amp; Group Invites
            </p>
            <h1 className="text-4xl font-semibold tracking-tight text-stone-900 sm:text-5xl">
              Relive every mile as an effortless, animated travel story.
            </h1>
            <p className="text-base leading-relaxed text-[var(--ink-muted)] sm:text-lg">
              Turn raw camera rolls from solo escapes and group adventures into chronological
              timelines, animated route maps, printable books, and shareable keepsakes.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              {!authLoading && isAuthenticated ? (
                <Link
                  href="/trips"
                  className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-6 py-3 text-sm font-medium text-white shadow-sm transition hover:opacity-90"
                >
                  <span>Open Your Trips</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              ) : (
                <>
                  <Link
                    href="/auth/register"
                    className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-6 py-3 text-sm font-medium text-white shadow-sm transition hover:opacity-90"
                  >
                    <span>Start Your First Trip</span>
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                  <Link
                    href="/auth/login"
                    className="inline-flex items-center gap-2 rounded-full border border-[var(--border-warm)] bg-[var(--bg-surface)] px-6 py-3 text-sm font-medium text-stone-800 transition hover:border-stone-400"
                  >
                    <span>Sign In</span>
                  </Link>
                </>
              )}
            </div>
          </motion.div>
        </motion.header>

        <motion.section
          initial="hidden"
          animate="visible"
          variants={containerVariants}
          aria-label="TripTale core capabilities"
          className="grid gap-5 sm:grid-cols-3"
        >
          {STORY_PILLARS.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <motion.article
                key={pillar.title}
                variants={itemVariants}
                whileHover={prefersReducedMotion ? undefined : "hover"}
                initial="rest"
                animate="rest"
                className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-6 shadow-xs"
              >
                <motion.div variants={cardVariants} className="space-y-3">
                  <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-stone-100 text-[var(--accent-terracotta)]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h2 className="text-base font-semibold text-stone-900">{pillar.title}</h2>
                  <p className="text-sm leading-relaxed text-[var(--ink-muted)]">
                    {pillar.description}
                  </p>
                </motion.div>
              </motion.article>
            );
          })}
        </motion.section>
      </main>
    </div>
  );
}
