"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Calendar, Globe2, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import {
  ApiClientError,
  createTrip,
  type TripDetailResponse,
} from "@/lib/api-client";
import {
  motionDurations,
  motionSprings,
  reducedMotionTransition,
} from "@/lib/motion-tokens";

const COMMON_TIMEZONES = [
  "UTC",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Paris",
  "Europe/Rome",
  "Asia/Dubai",
  "Asia/Kolkata",
  "Asia/Bangkok",
  "Asia/Tokyo",
  "Asia/Seoul",
  "Australia/Sydney",
];

interface CreateTripModalProps {
  open: boolean;
  onClose: () => void;
  onCreated: (detail: TripDetailResponse) => void;
}

export function CreateTripModal({ open, onClose, onCreated }: CreateTripModalProps) {
  const prefersReducedMotion = useReducedMotion();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [defaultTimezone, setDefaultTimezone] = useState("UTC");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    try {
      const detected = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (detected) {
        setDefaultTimezone(detected);
      }
    } catch {
      // Keep UTC default if browser timezone is unavailable.
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const detail = await createTrip({
        title: title.trim(),
        description: description.trim() || null,
        start_date: startDate || null,
        end_date: endDate || null,
        default_timezone: defaultTimezone.trim() || "UTC",
      });
      setTitle("");
      setDescription("");
      setStartDate("");
      setEndDate("");
      onCreated(detail);
      onClose();
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Could not create trip. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-trip-title"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
            onClick={onClose}
            className="fixed inset-0 bg-stone-950/40 backdrop-blur-xs"
          />

          <motion.div
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 12 }}
            animate={prefersReducedMotion ? { opacity: 1 } : { opacity: 1, scale: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 8 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
            className="relative z-10 w-full max-w-lg rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-6 shadow-xl sm:p-7"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <h2 id="create-trip-title" className="text-xl font-semibold text-stone-900">
                  Start a New Trip Story
                </h2>
                <p className="mt-1 text-sm text-[var(--ink-muted)]">
                  Give your memories a home—invite friends later as contributors or viewers.
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close modal"
                className="rounded-full p-1.5 text-stone-500 transition hover:bg-stone-100 hover:text-stone-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {error && (
              <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="mb-1.5 block text-sm font-medium text-stone-800" htmlFor="trip-title">
                  Trip Title
                </label>
                <input
                  id="trip-title"
                  type="text"
                  required
                  maxLength={160}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Autumn in Kyoto & Nara"
                  className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                />
              </div>

              <div>
                <label
                  className="mb-1.5 block text-sm font-medium text-stone-800"
                  htmlFor="trip-description"
                >
                  Story Notes <span className="font-normal text-stone-400">(optional)</span>
                </label>
                <textarea
                  id="trip-description"
                  rows={3}
                  maxLength={4000}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Temples at sunrise, street ramen, and late-night train rides..."
                  className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-stone-800"
                    htmlFor="trip-start"
                  >
                    <Calendar className="h-3.5 w-3.5 text-stone-500" />
                    Start Date
                  </label>
                  <input
                    id="trip-start"
                    type="date"
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                  />
                </div>
                <div>
                  <label
                    className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-stone-800"
                    htmlFor="trip-end"
                  >
                    <Calendar className="h-3.5 w-3.5 text-stone-500" />
                    End Date
                  </label>
                  <input
                    id="trip-end"
                    type="date"
                    value={endDate}
                    min={startDate || undefined}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                  />
                </div>
              </div>

              <div>
                <label
                  className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-stone-800"
                  htmlFor="trip-timezone"
                >
                  <Globe2 className="h-3.5 w-3.5 text-stone-500" />
                  Default Trip Timezone
                </label>
                <input
                  id="trip-timezone"
                  list="triptale-timezones"
                  value={defaultTimezone}
                  onChange={(e) => setDefaultTimezone(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                />
                <datalist id="triptale-timezones">
                  {COMMON_TIMEZONES.map((tz) => (
                    <option key={tz} value={tz} />
                  ))}
                </datalist>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-full px-4 py-2 text-sm font-medium text-stone-600 transition hover:bg-stone-100"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-full bg-[var(--accent-terracotta)] px-5 py-2 text-sm font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
                >
                  {submitting ? "Creating…" : "Create Trip"}
                </button>
              </div>
            </form>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
