"use client";

import { Compass, Globe2, LogOut, Map, User } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { useAuth } from "@/components/AuthProvider";
import { resolveApiAssetUrl } from "@/lib/api-client";

export function AppHeader() {
  const { user, isLoading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const avatarSrc = resolveApiAssetUrl(user?.avatar_url);

  async function handleLogout() {
    await logout();
    router.push("/");
  }

  return (
    <header className="no-print sticky top-0 z-30 border-b border-[var(--border-warm)]/70 bg-[var(--bg-canvas)]/72 backdrop-blur-2xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-8">
        <Link
          href={user ? "/trips" : "/"}
          className="inline-flex items-center gap-2.5 text-stone-900"
        >
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[var(--accent-terracotta)]/14 text-[var(--accent-terracotta)] ring-1 ring-[var(--accent-terracotta)]/20">
            <Compass className="h-4 w-4" />
          </span>
          <span className="font-display text-xl font-semibold tracking-tight">TripTale</span>
        </Link>

        <nav className="flex items-center gap-2 sm:gap-2.5" aria-label="Primary navigation">
          <Link
            href="/explore"
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium transition ${
              pathname.startsWith("/explore")
                ? "bg-stone-900 text-white"
                : "text-stone-700 hover:bg-white/75"
            }`}
          >
            <Globe2 className="h-4 w-4 text-[var(--accent-terracotta)]" />
            <span>World Stories</span>
          </Link>

          {isLoading ? (
            <div className="h-9 w-28 animate-pulse rounded-full bg-stone-200/70" />
          ) : user ? (
            <>
              <Link
                href="/trips"
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium transition ${
                  pathname.startsWith("/trips")
                    ? "bg-stone-900 text-white"
                    : "text-stone-700 hover:bg-stone-200/60"
                }`}
              >
                <Map className="h-4 w-4" />
                <span>Trips</span>
              </Link>

              <Link
                href="/profile"
                className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm font-medium transition ${
                  pathname.startsWith("/profile")
                    ? "border-stone-900 bg-stone-900 text-white"
                    : "border-[var(--border-warm)] bg-[var(--bg-surface)] text-stone-800 hover:border-stone-400"
                }`}
              >
                {avatarSrc ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={avatarSrc}
                    alt={user.display_name}
                    className="h-6 w-6 rounded-full object-cover"
                  />
                ) : (
                  <User className="h-4 w-4" />
                )}
                <span className="max-w-28 truncate">{user.display_name}</span>
              </Link>

              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm font-medium text-stone-700 transition hover:border-stone-400 hover:text-stone-900"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </>
          ) : (
            <>
              <Link
                href="/auth/login"
                className="rounded-full px-4 py-1.5 text-sm font-medium text-stone-700 transition hover:bg-stone-200/60"
              >
                Sign In
              </Link>
              <Link
                href="/auth/register"
                className="rounded-full bg-[var(--accent-terracotta)] px-4 py-1.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90"
              >
                Get Started
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
