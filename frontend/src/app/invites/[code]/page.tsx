"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Compass, Shield } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AppHeader } from "@/components/AppHeader";
import { useAuth } from "@/components/AuthProvider";
import {
  acceptTripInvite,
  ApiClientError,
  previewTripInvite,
  type TripInvitePreviewResponse,
} from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

export default function AcceptInvitePage() {
  const prefersReducedMotion = useReducedMotion();
  const params = useParams<{ code: string }>();
  const code = params.code;
  const router = useRouter();
  const { isLoading: authLoading, isAuthenticated } = useAuth();

  const [preview, setPreview] = useState<TripInvitePreviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [accepting, setAccepting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !isAuthenticated) {
      if (!authLoading && !isAuthenticated) {
        setLoading(false);
      }
      return;
    }

    setLoading(true);
    previewTripInvite(code)
      .then((res) => {
        setPreview(res);
        setError(null);
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiClientError ? err.message : "Could not load invite");
      })
      .finally(() => setLoading(false));
  }, [authLoading, isAuthenticated, code]);

  async function handleAccept() {
    setAccepting(true);
    setError(null);
    try {
      const detail = await acceptTripInvite(code);
      router.push(`/trips/${detail.trip.id}`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not accept invite");
      setAccepting(false);
    }
  }

  const cardVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);
  const nextPath = `/invites/${encodeURIComponent(code)}`;

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)]">
      <AppHeader />
      <main className="mx-auto max-w-lg px-5 py-16">
        <motion.div
          initial="hidden"
          animate="visible"
          variants={cardVariants}
          className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-8 text-center shadow-sm"
        >
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--accent-terracotta)]/12 text-[var(--accent-terracotta)]">
            <Compass className="h-6 w-6" />
          </div>

          {authLoading || loading ? (
            <p className="text-sm text-[var(--ink-muted)]">Checking invite details…</p>
          ) : !isAuthenticated ? (
            <div className="space-y-4">
              <h1 className="text-2xl font-semibold text-stone-900">You&apos;re Invited to a Trip</h1>
              <p className="text-sm text-[var(--ink-muted)]">
                Sign in or create a TripTale account to view and join this trip story.
              </p>
              <div className="flex flex-col gap-2.5 pt-2 sm:flex-row sm:justify-center">
                <Link
                  href={`/auth/login?next=${encodeURIComponent(nextPath)}`}
                  className="rounded-full bg-[var(--accent-terracotta)] px-6 py-2.5 text-sm font-medium text-white"
                >
                  Sign In to Join
                </Link>
                <Link
                  href={`/auth/register?next=${encodeURIComponent(nextPath)}`}
                  className="rounded-full border border-[var(--border-warm)] bg-white px-6 py-2.5 text-sm font-medium text-stone-800"
                >
                  Create Account
                </Link>
              </div>
            </div>
          ) : error && !preview ? (
            <div className="space-y-4">
              <h1 className="text-xl font-semibold text-stone-900">Invite Not Found</h1>
              <p className="text-sm text-red-700">{error}</p>
              <Link
                href="/trips"
                className="inline-block rounded-full bg-stone-900 px-5 py-2 text-sm font-medium text-white"
              >
                Go to Trips
              </Link>
            </div>
          ) : preview ? (
            <div className="space-y-4">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-stone-100 px-3 py-1 text-xs font-medium text-stone-700 capitalize">
                <Shield className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                Invited as {preview.role}
              </span>
              <h1 className="text-2xl font-semibold text-stone-900">{preview.trip_title}</h1>
              {preview.trip_description && (
                <p className="text-sm text-[var(--ink-muted)]">{preview.trip_description}</p>
              )}

              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
                  {error}
                </div>
              )}

              {!preview.is_valid ? (
                <div className="space-y-3 pt-2">
                  <p className="text-sm text-red-700">
                    {preview.invalid_reason || "This invite link is no longer valid."}
                  </p>
                  <Link
                    href="/trips"
                    className="inline-block rounded-full bg-stone-900 px-5 py-2 text-sm font-medium text-white"
                  >
                    Go to Trips
                  </Link>
                </div>
              ) : (
                <div className="pt-2">
                  <button
                    type="button"
                    disabled={accepting}
                    onClick={() => void handleAccept()}
                    className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-6 py-2.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
                  >
                    <span>{accepting ? "Joining Trip…" : "Accept & Open Trip"}</span>
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              )}
            </div>
          ) : null}
        </motion.div>
      </main>
    </div>
  );
}
