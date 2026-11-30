"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Compass } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";

import { AppHeader } from "@/components/AppHeader";
import { useAuth } from "@/components/AuthProvider";
import { ApiClientError } from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

function RegisterFormContent() {
  const prefersReducedMotion = useReducedMotion();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next") || "/trips";
  const { register, isAuthenticated } = useAuth();

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isAuthenticated) {
      router.replace(nextPath);
    }
  }, [isAuthenticated, nextPath, router]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await register({
        display_name: displayName.trim(),
        email: email.trim(),
        password,
      });
      router.push(nextPath);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Unable to create account");
    } finally {
      setSubmitting(false);
    }
  }

  const cardVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={cardVariants}
      className="mx-auto w-full max-w-md rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-7 shadow-sm sm:p-8"
    >
      <div className="mb-6 space-y-2 text-center">
        <div className="mx-auto inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-[var(--accent-terracotta)]/12 text-[var(--accent-terracotta)]">
          <Compass className="h-5 w-5" />
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
          Create your TripTale account
        </h1>
        <p className="text-sm text-[var(--ink-muted)]">
          Preserve your favorite journeys and invite travel companions.
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            className="mb-1.5 block text-sm font-medium text-stone-800"
            htmlFor="register-name"
          >
            Display Name
          </label>
          <input
            id="register-name"
            type="text"
            required
            maxLength={120}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            placeholder="Aarav Mehta"
            className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
          />
        </div>

        <div>
          <label
            className="mb-1.5 block text-sm font-medium text-stone-800"
            htmlFor="register-email"
          >
            Email
          </label>
          <input
            id="register-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
          />
        </div>

        <div>
          <label
            className="mb-1.5 block text-sm font-medium text-stone-800"
            htmlFor="register-password"
          >
            Password <span className="font-normal text-stone-400">(8+ characters)</span>
          </label>
          <input
            id="register-password"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="At least 8 characters"
            className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-5 py-2.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
        >
          <span>{submitting ? "Creating account…" : "Create Account"}</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-[var(--ink-muted)]">
        Already have an account?{" "}
        <Link
          href={
            nextPath !== "/trips"
              ? `/auth/login?next=${encodeURIComponent(nextPath)}`
              : "/auth/login"
          }
          className="font-medium text-[var(--accent-terracotta)] hover:underline"
        >
          Sign in
        </Link>
      </p>
    </motion.div>
  );
}

export default function RegisterPage() {
  return (
    <div className="min-h-screen bg-[var(--bg-canvas)]">
      <AppHeader />
      <main className="px-5 py-14 sm:py-20">
        <Suspense fallback={<div className="mx-auto h-96 max-w-md animate-pulse rounded-3xl bg-stone-200/50" />}>
          <RegisterFormContent />
        </Suspense>
      </main>
    </div>
  );
}
