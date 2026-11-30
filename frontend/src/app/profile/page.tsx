"use client";

import { motion, useReducedMotion } from "framer-motion";
import { Camera, Check, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { AppHeader } from "@/components/AppHeader";
import { useAuth } from "@/components/AuthProvider";
import { ApiClientError, resolveApiAssetUrl } from "@/lib/api-client";
import { motionVariants, resolveMotionVariants } from "@/lib/motion-tokens";

export default function ProfilePage() {
  const prefersReducedMotion = useReducedMotion();
  const router = useRouter();
  const { user, isLoading, isAuthenticated, updateProfile, uploadUserAvatar } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [displayName, setDisplayName] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [saving, setSaving] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/auth/login?next=/profile");
    }
  }, [isLoading, isAuthenticated, router]);

  useEffect(() => {
    if (user) {
      setDisplayName(user.display_name);
      setAvatarUrl(user.avatar_url ?? "");
    }
  }, [user]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSavedNotice(false);
    setSaving(true);
    try {
      await updateProfile({
        display_name: displayName.trim(),
        avatar_url: avatarUrl.trim() || null,
      });
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not save profile");
    } finally {
      setSaving(false);
    }
  }

  async function handleAvatarFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setError(null);
    setUploadingAvatar(true);
    try {
      const updated = await uploadUserAvatar(file);
      setAvatarUrl(updated.avatar_url ?? "");
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Avatar upload failed");
    } finally {
      setUploadingAvatar(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  const cardVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);
  const avatarSrc = resolveApiAssetUrl(user?.avatar_url);

  if (isLoading || !user) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)]">
        <AppHeader />
        <main className="mx-auto max-w-2xl px-6 py-16">
          <div className="h-72 animate-pulse rounded-3xl bg-stone-200/60" />
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)]">
      <AppHeader />
      <main className="mx-auto max-w-2xl px-6 py-12 sm:py-16">
        <motion.div
          initial="hidden"
          animate="visible"
          variants={cardVariants}
          className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] p-7 shadow-sm sm:p-9"
        >
          <div className="mb-8 flex flex-wrap items-center gap-5">
            <div className="relative">
              {avatarSrc ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={avatarSrc}
                  alt={user.display_name}
                  className="h-20 w-20 rounded-full border border-[var(--border-warm)] object-cover"
                />
              ) : (
                <div className="flex h-20 w-20 items-center justify-center rounded-full border border-[var(--border-warm)] bg-stone-100 text-stone-500">
                  <User className="h-8 w-8" />
                </div>
              )}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={uploadingAvatar}
                title="Upload avatar image"
                className="absolute -right-1 -bottom-1 inline-flex h-8 w-8 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-white shadow-sm transition hover:opacity-90 disabled:opacity-60"
              >
                <Camera className="h-4 w-4" />
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
                onChange={handleAvatarFileChange}
                className="hidden"
              />
            </div>

            <div>
              <h1 className="text-2xl font-semibold text-stone-900">{user.display_name}</h1>
              <p className="text-sm text-[var(--ink-muted)]">{user.email}</p>
              <p className="mt-1 text-xs text-stone-500">
                {uploadingAvatar
                  ? "Processing WebP avatar…"
                  : "Upload JPG, PNG, WebP, or HEIC or paste an image URL below."}
              </p>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
              {error}
            </div>
          )}

          {savedNotice && (
            <div className="mb-4 inline-flex w-full items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
              <Check className="h-4 w-4" />
              <span>Profile updated.</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="profile-display-name"
                className="mb-1.5 block text-sm font-medium text-stone-800"
              >
                Display Name
              </label>
              <input
                id="profile-display-name"
                type="text"
                required
                maxLength={120}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
              />
            </div>

            <div>
              <label
                htmlFor="profile-avatar-url"
                className="mb-1.5 block text-sm font-medium text-stone-800"
              >
                Avatar URL <span className="font-normal text-stone-400">(optional)</span>
              </label>
              <input
                id="profile-avatar-url"
                type="text"
                maxLength={2048}
                value={avatarUrl}
                onChange={(e) => setAvatarUrl(e.target.value)}
                placeholder="https://example.com/avatar.jpg"
                className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
              />
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="submit"
                disabled={saving}
                className="rounded-full bg-[var(--accent-terracotta)] px-6 py-2.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
              >
                {saving ? "Saving…" : "Save Changes"}
              </button>
            </div>
          </form>
        </motion.div>
      </main>
    </div>
  );
}
