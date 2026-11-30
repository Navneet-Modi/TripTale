"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Check, Copy, Link2, Shield, Trash2, UserMinus, Users, X } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import {
  ApiClientError,
  createTripInvite,
  listTripInvites,
  removeTripMember,
  resolveApiAssetUrl,
  revokeTripInvite,
  updateTripMemberRole,
  type InviteRole,
  type TripInviteResponse,
  type TripMemberResponse,
  type TripRole,
} from "@/lib/api-client";
import {
  motionDurations,
  motionSprings,
  reducedMotionTransition,
} from "@/lib/motion-tokens";

interface MembersInvitesDrawerProps {
  open: boolean;
  tripId: string;
  myRole: TripRole;
  currentUserId: string;
  members: TripMemberResponse[];
  onClose: () => void;
  onMembersUpdated: (members: TripMemberResponse[]) => void;
  onLeftTrip: () => void;
}

export function MembersInvitesDrawer({
  open,
  tripId,
  myRole,
  currentUserId,
  members,
  onClose,
  onMembersUpdated,
  onLeftTrip,
}: MembersInvitesDrawerProps) {
  const prefersReducedMotion = useReducedMotion();
  const isOwner = myRole === "owner";

  const [invites, setInvites] = useState<TripInviteResponse[]>([]);
  const [loadingInvites, setLoadingInvites] = useState(false);
  const [inviteRole, setInviteRole] = useState<InviteRole>("contributor");
  const [maxUses, setMaxUses] = useState<string>("");
  const [expiresHours, setExpiresHours] = useState<number>(168);
  const [creatingInvite, setCreatingInvite] = useState(false);
  const [copiedCode, setCopiedCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadInvites = useCallback(async () => {
    if (!isOwner) {
      return;
    }
    setLoadingInvites(true);
    try {
      const list = await listTripInvites(tripId);
      setInvites(list);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load invites");
    } finally {
      setLoadingInvites(false);
    }
  }, [isOwner, tripId]);

  useEffect(() => {
    if (open) {
      setError(null);
      void loadInvites();
    }
  }, [open, loadInvites]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  async function handleCreateInvite(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setCreatingInvite(true);
    try {
      const parsedMax = maxUses.trim() ? Number.parseInt(maxUses.trim(), 10) : null;
      const created = await createTripInvite(tripId, {
        role: inviteRole,
        expires_in_hours: expiresHours,
        max_uses: parsedMax && !Number.isNaN(parsedMax) ? parsedMax : null,
      });
      setInvites((prev) => [created, ...prev]);
      setMaxUses("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create invite");
    } finally {
      setCreatingInvite(false);
    }
  }

  async function handleRevokeInvite(inviteId: string) {
    setError(null);
    try {
      await revokeTripInvite(tripId, inviteId);
      await loadInvites();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not revoke invite");
    }
  }

  async function handleRoleChange(memberUserId: string, role: TripRole) {
    setError(null);
    try {
      const updated = await updateTripMemberRole(tripId, memberUserId, role);
      onMembersUpdated(updated);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update role");
    }
  }

  async function handleRemoveMember(memberUserId: string) {
    setError(null);
    try {
      await removeTripMember(tripId, memberUserId);
      if (memberUserId === currentUserId) {
        onLeftTrip();
        return;
      }
      onMembersUpdated(members.filter((m) => m.user_id !== memberUserId));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not remove member");
    }
  }

  async function handleCopyInvite(code: string) {
    const url = `${window.location.origin}/invites/${code}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedCode(code);
      setTimeout(() => setCopiedCode(null), 2000);
    } catch {
      setCopiedCode(code);
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-50 flex justify-end"
          role="dialog"
          aria-modal="true"
          aria-labelledby="members-drawer-title"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
            onClick={onClose}
            className="fixed inset-0 bg-stone-950/35 backdrop-blur-xs"
          />

          <motion.aside
            initial={prefersReducedMotion ? { opacity: 0 } : { x: "100%" }}
            animate={prefersReducedMotion ? { opacity: 1 } : { x: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { x: "100%" }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.snappy}
            className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-[var(--border-warm)] bg-[var(--bg-surface)] shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-warm)] px-6 py-4">
              <div className="flex items-center gap-2.5">
                <Users className="h-5 w-5 text-[var(--accent-terracotta)]" />
                <h2 id="members-drawer-title" className="text-lg font-semibold text-stone-900">
                  Members &amp; Invites
                </h2>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close drawer"
                className="rounded-full p-1.5 text-stone-500 transition hover:bg-stone-100 hover:text-stone-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
                  {error}
                </div>
              )}

              <section className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold tracking-wider text-stone-500 uppercase">
                    Trip Members ({members.length})
                  </h3>
                </div>

                <ul className="space-y-2.5">
                  {members.map((member) => {
                    const avatarSrc = resolveApiAssetUrl(member.avatar_url);
                    const isSelf = member.user_id === currentUserId;
                    return (
                      <li
                        key={member.id}
                        className="flex items-center justify-between gap-3 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/40 px-3.5 py-2.5"
                      >
                        <div className="flex min-w-0 items-center gap-3">
                          {avatarSrc ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={avatarSrc}
                              alt={member.display_name}
                              className="h-9 w-9 shrink-0 rounded-full object-cover"
                            />
                          ) : (
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-stone-200 text-xs font-semibold text-stone-700">
                              {member.display_name.slice(0, 2).toUpperCase()}
                            </div>
                          )}
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium text-stone-900">
                              {member.display_name} {isSelf && "(You)"}
                            </p>
                            <p className="truncate text-xs text-[var(--ink-muted)]">{member.email}</p>
                          </div>
                        </div>

                        <div className="flex shrink-0 items-center gap-2">
                          {isOwner ? (
                            <select
                              aria-label={`Role for ${member.display_name}`}
                              value={member.role}
                              onChange={(e) =>
                                void handleRoleChange(member.user_id, e.target.value as TripRole)
                              }
                              className="rounded-lg border border-[var(--border-warm)] bg-white px-2 py-1 text-xs font-medium text-stone-800"
                            >
                              <option value="owner">Owner</option>
                              <option value="contributor">Contributor</option>
                              <option value="viewer">Viewer</option>
                            </select>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2.5 py-0.5 text-xs font-medium text-stone-700 capitalize">
                              <Shield className="h-3 w-3" />
                              {member.role}
                            </span>
                          )}

                          {(isOwner || isSelf) && (
                            <button
                              type="button"
                              onClick={() => void handleRemoveMember(member.user_id)}
                              title={isSelf ? "Leave trip" : "Remove member"}
                              className="rounded-lg p-1.5 text-stone-500 transition hover:bg-red-50 hover:text-red-700"
                            >
                              <UserMinus className="h-4 w-4" />
                            </button>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </section>

              {isOwner && (
                <section className="space-y-4 border-t border-[var(--border-warm)] pt-5">
                  <div>
                    <h3 className="text-xs font-semibold tracking-wider text-stone-500 uppercase">
                      Create Invite Link
                    </h3>
                    <p className="mt-1 text-xs text-[var(--ink-muted)]">
                      Share an invite link to bring travelers into this trip.
                    </p>
                  </div>

                  <form
                    onSubmit={handleCreateInvite}
                    className="space-y-3 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/40 p-4"
                  >
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label
                          htmlFor="invite-role"
                          className="mb-1 block text-xs font-medium text-stone-700"
                        >
                          Role
                        </label>
                        <select
                          id="invite-role"
                          value={inviteRole}
                          onChange={(e) => setInviteRole(e.target.value as InviteRole)}
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-xs font-medium text-stone-900"
                        >
                          <option value="contributor">Contributor</option>
                          <option value="viewer">Viewer</option>
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="invite-expiry"
                          className="mb-1 block text-xs font-medium text-stone-700"
                        >
                          Expires
                        </label>
                        <select
                          id="invite-expiry"
                          value={expiresHours}
                          onChange={(e) => setExpiresHours(Number(e.target.value))}
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-xs font-medium text-stone-900"
                        >
                          <option value={24}>24 hours</option>
                          <option value={168}>7 days</option>
                          <option value={720}>30 days</option>
                        </select>
                      </div>
                    </div>

                    <div>
                      <label
                        htmlFor="invite-max-uses"
                        className="mb-1 block text-xs font-medium text-stone-700"
                      >
                        Max Uses <span className="text-stone-400">(optional)</span>
                      </label>
                      <input
                        id="invite-max-uses"
                        type="number"
                        min={1}
                        max={100}
                        value={maxUses}
                        onChange={(e) => setMaxUses(e.target.value)}
                        placeholder="Unlimited"
                        className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-xs text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                      />
                    </div>

                    <button
                      type="submit"
                      disabled={creatingInvite}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-4 py-2 text-xs font-medium text-white transition hover:opacity-90 disabled:opacity-60"
                    >
                      <Link2 className="h-3.5 w-3.5" />
                      {creatingInvite ? "Generating Link…" : "Generate Invite Link"}
                    </button>
                  </form>

                  <div className="space-y-2.5">
                    <h4 className="text-xs font-semibold tracking-wider text-stone-500 uppercase">
                      Invite History
                    </h4>
                    {loadingInvites ? (
                      <p className="text-xs text-[var(--ink-muted)]">Loading invites…</p>
                    ) : invites.length === 0 ? (
                      <p className="text-xs text-[var(--ink-muted)]">No invite links created yet.</p>
                    ) : (
                      <ul className="space-y-2">
                        {invites.map((invite) => {
                          const isRevoked = Boolean(invite.revoked_at);
                          const isCopied = copiedCode === invite.code;
                          return (
                            <li
                              key={invite.id}
                              className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2.5"
                            >
                              <div className="min-w-0">
                                <p className="truncate font-mono text-xs text-stone-800">
                                  /invites/{invite.code}
                                </p>
                                <p className="text-[11px] text-[var(--ink-muted)]">
                                  <span className="capitalize">{invite.role}</span> · {invite.use_count}
                                  {invite.max_uses ? `/${invite.max_uses}` : ""} uses
                                  {isRevoked ? " · Revoked" : ""}
                                </p>
                              </div>

                              <div className="flex shrink-0 items-center gap-1">
                                {!isRevoked && (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() => void handleCopyInvite(invite.code)}
                                      title="Copy invite URL"
                                      className="rounded-lg p-1.5 text-stone-600 transition hover:bg-stone-100"
                                    >
                                      {isCopied ? (
                                        <Check className="h-4 w-4 text-[var(--accent-sage)]" />
                                      ) : (
                                        <Copy className="h-4 w-4" />
                                      )}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => void handleRevokeInvite(invite.id)}
                                      title="Revoke invite"
                                      className="rounded-lg p-1.5 text-stone-500 transition hover:bg-red-50 hover:text-red-700"
                                    >
                                      <Trash2 className="h-4 w-4" />
                                    </button>
                                  </>
                                )}
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                </section>
              )}
            </div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}
