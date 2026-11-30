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

function LoginFormContent() {
  const prefersReducedMotion = useReducedMotion();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next") || "/trips";
  const { login, isAuthenticated } = useAuth();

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
      await login({ email: email.trim(), password });
      router.push(nextPath);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Unable to sign in");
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
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900">Welcome back</h1>
        <p className="text-sm text-[var(--ink-muted)]">
          Sign in to open your trips and shared travel timelines.
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="mb-1.5 block text-sm font-medium text-stone-800" htmlFor="login-email">
            Email
          </label>
          <input
            id="login-email"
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
            htmlFor="login-password"
          >
            Password
          </label>
          <input
            id="login-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-5 py-2.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
        >
          <span>{submitting ? "Signing in…" : "Sign In"}</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-[var(--ink-muted)]">
        New to TripTale?{" "}
        <Link
          href={
            nextPath !== "/trips"
              ? `/auth/register?next=${encodeURIComponent(nextPath)}`
              : "/auth/register"
          }
          className="font-medium text-[var(--accent-terracotta)] hover:underline"
        >
          Create an account
        </Link>
      </p>
    </motion.div>
  );
}

export default function LoginPage() {
  return (
    <div className="min-h-screen bg-[var(--bg-canvas)]">
      <AppHeader />
      <main className="px-5 py-14 sm:py-20">
        <Suspense fallback={<div className="mx-auto h-96 max-w-md animate-pulse rounded-3xl bg-stone-200/50" />}>
          <LoginFormContent />
        </Suspense>
      </main>
    </div>
  );
}
