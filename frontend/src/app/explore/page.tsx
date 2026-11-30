"use client";

import { motion, useReducedMotion } from "framer-motion";
import { Calendar, Compass, Globe2, Image as ImageIcon, MapPin, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { AppHeader } from "@/components/AppHeader";
import {
  listPublicExploreTrips,
  resolveApiAssetUrl,
  type PublicExploreTripCard,
} from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

export default function ExplorePage() {
  const prefersReducedMotion = useReducedMotion();
  const fadeVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);

  const [cards, setCards] = useState<PublicExploreTripCard[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    listPublicExploreTrips(36)
      .then((data) => {
        if (active) setCards(data);
      })
      .catch(() => {
        if (active) setError("Could not load public world stories.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return cards;
    return cards.filter((c) =>
      [c.title, c.og_title ?? "", c.description ?? "", c.og_description ?? "", c.creator_name]
        .join(" ")
        .toLowerCase()
        .includes(q),
    );
  }, [cards, query]);

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-stone-900">
      <AppHeader />

      <main className="mx-auto max-w-7xl space-y-7 px-4 py-8 sm:px-8">
        <motion.section
          initial="hidden"
          animate="visible"
          variants={fadeVariants}
          className="glass-panel flex flex-col justify-between gap-5 rounded-[30px] p-6 sm:flex-row sm:items-end sm:p-8"
        >
          <div className="space-y-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100/85 px-3 py-1 text-xs font-semibold text-amber-950">
              <Globe2 className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
              <span>TripTale World Stories</span>
            </span>
            <h1 className="font-display text-3xl font-medium tracking-tight text-stone-900 sm:text-5xl">
              Trips Shared With the World
            </h1>
            <p className="max-w-xl text-xs leading-relaxed text-[var(--ink-muted)] sm:text-sm">
              Relive interactive journey maps, curated photo stories, and travel memories shared publicly by travelers. Open any trip via Share → Share to World to publish yours here.
            </p>
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-stone-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search world stories…"
              className="w-full rounded-full border border-[var(--border-warm)] bg-white/85 py-2 pr-4 pl-10 text-xs text-stone-900 placeholder:text-stone-400 focus:border-[var(--accent-terracotta)] focus:outline-none sm:text-sm"
            />
          </div>
        </motion.section>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50/90 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}

        {loading ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((n) => (
              <div key={n} className="h-80 animate-pulse rounded-[28px] bg-stone-200/70" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="glass-panel rounded-[28px] px-6 py-16 text-center">
            <Compass className="mx-auto mb-3 h-9 w-9 text-[var(--accent-terracotta)]" />
            <p className="text-base font-medium text-stone-900">
              {cards.length === 0 ? "No world stories published yet" : "No stories match your search"}
            </p>
            <p className="mt-1 text-xs text-[var(--ink-muted)]">
              Open any trip, press <strong>Share</strong> → <strong>Share to World</strong>, pick which photos to share, and publish cleanly.
            </p>
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((card) => {
              const coverSrc = resolveApiAssetUrl(card.cover_display_url || card.cover_thumb_url);
              return (
                <Link
                  key={card.trip_id}
                  href={`/t/${card.share_slug}`}
                  className="glass-panel group overflow-hidden rounded-[28px] transition hover:-translate-y-0.5 hover:shadow-lg"
                >
                  <div className="relative h-52 w-full overflow-hidden bg-stone-100">
                    {coverSrc ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={coverSrc}
                        alt={card.title}
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                      />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center text-stone-400">
                        <ImageIcon className="h-9 w-9" />
                      </div>
                    )}
                    <span className="absolute top-3 left-3 rounded-full bg-stone-950/75 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-md">
                      by {card.creator_name}
                    </span>
                  </div>

                  <div className="space-y-2 p-5">
                    <h2 className="font-display text-2xl font-medium text-stone-900 group-hover:text-[var(--accent-terracotta)]">
                      {card.og_title || card.title}
                    </h2>
                    {(card.og_description || card.description) && (
                      <p className="line-clamp-2 text-xs leading-relaxed text-[var(--ink-muted)]">
                        {card.og_description || card.description}
                      </p>
                    )}
                    <div className="flex flex-wrap items-center gap-3 pt-1 text-[11px] font-medium text-stone-600">
                      {(card.start_date || card.end_date) && (
                        <span className="inline-flex items-center gap-1">
                          <Calendar className="h-3 w-3" />
                          {card.start_date ?? ""}
                          {card.end_date ? ` → ${card.end_date}` : ""}
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3 w-3 text-[var(--accent-terracotta)]" />
                        {card.stop_count} stops
                      </span>
                      <span>{card.photo_count} photos</span>
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
