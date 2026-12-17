"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  AlertTriangle,
  Calendar,
  CalendarClock,
  Check,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Download,
  Film,
  GitMerge,
  Image as ImageIcon,
  Layers,
  MapPin,
  ScanFace,
  Search,
  Sparkles,
  Square,
  Star,
  Trash2,
  UploadCloud,
  UserPlus,
  Users,
  Wrench,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  type MouseEvent,
} from "react";

import { LocationPickerModal, type PickedLocation } from "@/components/LocationPickerModal";
import {
  ApiClientError,
  addMediaPersonTag,
  analyzeTripFaces,
  batchDeleteTripMedia,
  batchRescueTripMedia,
  deleteMediaItem,
  downloadTripMediaZip,
  listTripFaceClusters,
  listTripMedia,
  mergeFaceClusters,
  removeMediaPersonTag,
  resolveApiAssetUrl,
  resolveMediaDuplicate,
  setTripCoverFromMedia,
  updateFaceCluster,
  updateMediaItem,
  uploadTripMedia,
  type ClientUploadMetadata,
  type FaceClusterResponse,
  type MediaItemResponse,
  type TripDetailResponse,
  type TripMemberResponse,
  type TripRole,
} from "@/lib/api-client";
import { preparePhotoForUpload } from "@/lib/client-image-prep";
import {
  motionDurations,
  motionSprings,
  motionVariants,
  reducedMotionTransition,
  resolveMotionVariants,
} from "@/lib/motion-tokens";

interface TripMediaWorkspaceProps {
  tripId: string;
  myRole: TripRole;
  currentUserId: string;
  coverMediaId: string | null;
  defaultTimezone?: string;
  members?: TripMemberResponse[];
  storyUserId?: string | null;
  onTripUpdated: (detail: TripDetailResponse) => void;
  onMediaSynced?: (items: MediaItemResponse[]) => void;
}

type GroupByMode = "all" | "place" | "people" | "date" | "contributor";

type MapPickerTarget =
  | { mode: "rescue" }
  | { mode: "bulk" }
  | { mode: "detail"; mediaId: string };

/** Put the people appearing across the most photos at the front of the tray. */
function sortFaceClustersByFrequency(
  clusters: FaceClusterResponse[],
): FaceClusterResponse[] {
  return [...clusters].sort(
    (a, b) =>
      b.photo_count - a.photo_count ||
      b.face_count - a.face_count ||
      (a.display_label ?? "~").localeCompare(b.display_label ?? "~"),
  );
}

function formatRescueBadge(
  status: MediaItemResponse["rescue_status"],
  processingStatus: MediaItemResponse["processing_status"],
): {
  label: string;
  tone: string;
} {
  if (processingStatus === "failed") {
    return { label: "Failed", tone: "bg-red-100 text-red-800" };
  }
  switch (status) {
    case "placed":
      return { label: "Placed", tone: "bg-emerald-100 text-emerald-900" };
    case "needs_location":
      return { label: "Needs GPS", tone: "bg-amber-100 text-amber-900" };
    case "needs_timestamp":
      return { label: "Needs Time", tone: "bg-amber-100 text-amber-900" };
    case "needs_both":
      return { label: "Needs Time & GPS", tone: "bg-orange-100 text-orange-900" };
  }
}

function formatClipDuration(seconds: number | null | undefined): string {
  if (!seconds || !Number.isFinite(seconds)) return "Video";
  const rounded = Math.max(1, Math.round(seconds));
  const mins = Math.floor(rounded / 60);
  const secs = rounded % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function TripMediaWorkspace({
  tripId,
  myRole,
  currentUserId,
  coverMediaId,
  defaultTimezone = "UTC",
  members = [],
  storyUserId = null,
  onTripUpdated,
  onMediaSynced,
}: TripMediaWorkspaceProps) {
  const prefersReducedMotion = useReducedMotion();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const canContribute = myRole === "owner" || myRole === "contributor";
  const isOwner = myRole === "owner";

  const [items, setItems] = useState<MediaItemResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgressText, setUploadProgressText] = useState<string | null>(null);
  const [dataSaver, setDataSaver] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Gallery multi-selection & bulk actions
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [lastSelectedIndex, setLastSelectedIndex] = useState<number | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  // Rescue tray state
  const [rescueOpen, setRescueOpen] = useState(false);
  const [selectedRescueIds, setSelectedRescueIds] = useState<Set<string>>(new Set());
  const [rescueDateTime, setRescueDateTime] = useState("");
  const [rescueLocation, setRescueLocation] = useState<PickedLocation | null>(null);
  const [rescuing, setRescuing] = useState(false);

  // Detail modal state
  const [activePhoto, setActivePhoto] = useState<MediaItemResponse | null>(null);
  const [editCaption, setEditCaption] = useState("");
  const [editLocation, setEditLocation] = useState<PickedLocation | null>(null);
  const [editDateTime, setEditDateTime] = useState("");
  const [savingDetail, setSavingDetail] = useState(false);
  const [tagLabelInput, setTagLabelInput] = useState("");
  const [tagBusy, setTagBusy] = useState(false);

  // Smart Search, Photo Clubbing & AI Face Clustering state
  const [searchQuery, setSearchQuery] = useState("");
  const [groupBy, setGroupBy] = useState<GroupByMode>("all");
  const [faceClusters, setFaceClusters] = useState<FaceClusterResponse[]>([]);
  const [selectedClusterId, setSelectedClusterId] = useState<string | null>(null);
  const [scanningFaces, setScanningFaces] = useState(false);
  const [editingClusterId, setEditingClusterId] = useState<string | null>(null);
  const [clusterLabelDraft, setClusterLabelDraft] = useState("");
  const [clusterMemberDraft, setClusterMemberDraft] = useState<string>("");
  const [mergeSourceClusterId, setMergeSourceClusterId] = useState<string | null>(null);

  // Shared Map Location Picker Modal state
  const [mapTarget, setMapTarget] = useState<MapPickerTarget | null>(null);

  const loadMedia = useCallback(async () => {
    try {
      const [mediaResult, clustersResult] = await Promise.allSettled([
        listTripMedia(tripId, {
          includeHidden: true,
          storyUserId,
        }),
        listTripFaceClusters(tripId),
      ]);
      if (mediaResult.status === "rejected") {
        throw mediaResult.reason;
      }
      const data = mediaResult.value;
      setItems(data);
      onMediaSynced?.(data);
      setActivePhoto((prev) => (prev ? data.find((d) => d.id === prev.id) ?? null : null));
      const existingIds = new Set(data.map((d) => d.id));
      setSelectedIds((prev) => {
        const next = new Set(Array.from(prev).filter((id) => existingIds.has(id)));
        return next.size === prev.size ? prev : next;
      });
      if (clustersResult.status === "fulfilled") {
        setFaceClusters(sortFaceClustersByFrequency(clustersResult.value));
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not load trip photos");
    } finally {
      setLoading(false);
    }
  }, [onMediaSynced, storyUserId, tripId]);

  useEffect(() => {
    void loadMedia();
  }, [loadMedia]);

  const hasPending = useMemo(
    () =>
      items.some(
        (item) => item.processing_status === "pending" || item.processing_status === "processing",
      ),
    [items],
  );

  useEffect(() => {
    if (!hasPending) {
      return;
    }
    const timer = setInterval(() => {
      void loadMedia();
    }, 800);
    return () => clearInterval(timer);
  }, [hasPending, loadMedia]);

  const duplicateItems = useMemo(
    () => items.filter((item) => item.is_hidden && item.duplicate_of_id !== null),
    [items],
  );
  const visibleItems = useMemo(() => items.filter((item) => !item.is_hidden), [items]);
  const rescueItems = useMemo(
    () => visibleItems.filter((item) => item.rescue_status !== "placed"),
    [visibleItems],
  );

  const faceClusterMap = useMemo(() => {
    const map = new Map<string, FaceClusterResponse>();
    faceClusters.forEach((c) => map.set(c.id, c));
    return map;
  }, [faceClusters]);

  const formatPhotoDayLabel = useCallback(
    (iso: string | null | undefined): string => {
      if (!iso) return "Date Unset";
      try {
        return new Intl.DateTimeFormat(undefined, {
          timeZone: defaultTimezone,
          weekday: "short",
          month: "short",
          day: "numeric",
          year: "numeric",
        }).format(new Date(iso));
      } catch {
        return new Date(iso).toLocaleDateString();
      }
    },
    [defaultTimezone],
  );

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return visibleItems.filter((item) => {
      if (selectedClusterId && !(item.face_cluster_ids ?? []).includes(selectedClusterId)) {
        return false;
      }
      if (!q) {
        return true;
      }
      if (q === "needs location" || q === "needs gps") {
        return item.rescue_status === "needs_location" || item.rescue_status === "needs_both";
      }
      if (q === "needs time" || q === "rescue") {
        return item.rescue_status !== "placed";
      }
      const haystackParts: string[] = [
        item.original_filename,
        item.caption ?? "",
        item.place_name ?? "",
        item.uploader_name,
        formatPhotoDayLabel(item.captured_at_utc),
        item.captured_at_utc ? item.captured_at_utc.slice(0, 10) : "",
        ...(item.person_tags ?? []).map((t) => t.display_label),
        ...(item.face_cluster_ids ?? []).map(
          (cid) => faceClusterMap.get(cid)?.display_label ?? "",
        ),
      ];
      return haystackParts.join(" ").toLowerCase().includes(q);
    });
  }, [
    visibleItems,
    selectedClusterId,
    searchQuery,
    formatPhotoDayLabel,
    faceClusterMap,
  ]);

  const quickSearchSuggestions = useMemo(() => {
    const places = new Map<string, number>();
    const people = new Map<string, number>();
    for (const item of visibleItems) {
      if (item.place_name) {
        places.set(item.place_name, (places.get(item.place_name) ?? 0) + 1);
      }
      for (const tag of item.person_tags ?? []) {
        people.set(tag.display_label, (people.get(tag.display_label) ?? 0) + 1);
      }
    }
    const topPlaces = Array.from(places.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4)
      .map(([label]) => ({ kind: "place" as const, label }));
    const topPeople = Array.from(people.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4)
      .map(([label]) => ({ kind: "person" as const, label }));
    return { topPlaces, topPeople };
  }, [visibleItems]);

  const groupedSections = useMemo(() => {
    if (groupBy === "all") {
      return [];
    }
    const groups = new Map<
      string,
      { id: string; label: string; subtitle?: string; items: MediaItemResponse[] }
    >();
    const pushItem = (key: string, label: string, item: MediaItemResponse, subtitle?: string) => {
      const existing = groups.get(key);
      if (existing) {
        if (!existing.items.some((x) => x.id === item.id)) {
          existing.items.push(item);
        }
      } else {
        groups.set(key, { id: key, label, subtitle, items: [item] });
      }
    };

    const clusterOrderIndex = new Map<string, number>();
    faceClusters.forEach((c, i) => clusterOrderIndex.set(c.id, i + 1));

    for (const item of filteredItems) {
      if (groupBy === "place") {
        const place = item.place_name?.trim() || "Location Unset";
        pushItem(`place:${place.toLowerCase()}`, place, item);
      } else if (groupBy === "date") {
        const day = formatPhotoDayLabel(item.captured_at_utc);
        pushItem(`date:${day}`, day, item);
      } else if (groupBy === "contributor") {
        pushItem(`uploader:${item.uploader_id}`, item.uploader_name, item);
      } else if (groupBy === "people") {
        let attached = false;
        for (const tag of item.person_tags ?? []) {
          pushItem(
            `person:${tag.user_id ?? tag.display_label.toLowerCase()}`,
            tag.display_label,
            item,
            "Tagged person",
          );
          attached = true;
        }
        for (const cid of item.face_cluster_ids ?? []) {
          const fc = faceClusterMap.get(cid);
          if (!fc) continue;
          const label = fc.display_label || `Person #${clusterOrderIndex.get(cid) ?? "?"}`;
          if (fc.user_id) {
            pushItem(`person:${fc.user_id}`, label, item, "AI Face + Member");
          } else {
            pushItem(`cluster:${cid}`, label, item, "AI Detected Face");
          }
          attached = true;
        }
        if (!attached) {
          pushItem("people:untagged", "Scenery / Untagged", item);
        }
      }
    }

    const list = Array.from(groups.values());
    if (groupBy === "place" || groupBy === "people" || groupBy === "contributor") {
      list.sort((a, b) => {
        if (a.id === "people:untagged" || a.label === "Location Unset") return 1;
        if (b.id === "people:untagged" || b.label === "Location Unset") return -1;
        return b.items.length - a.items.length;
      });
    }
    return list;
  }, [groupBy, filteredItems, formatPhotoDayLabel, faceClusters, faceClusterMap]);

  function showTransientNotice(msg: string) {
    setNotice(msg);
    setTimeout(() => setNotice(null), 3500);
  }

  async function processAndUploadFiles(fileList: FileList | File[]) {
    const rawFiles = Array.from(fileList);
    if (rawFiles.length === 0) {
      return;
    }
    setError(null);
    setNotice(null);
    setUploading(true);
    setUploadProgressText(
      dataSaver
        ? `Optimizing ${rawFiles.length} photo(s) in Data Saver mode…`
        : `Uploading ${rawFiles.length} photo(s)…`,
    );

    try {
      const preparedFiles: File[] = [];
      const metadataList: ClientUploadMetadata[] = [];

      for (const file of rawFiles) {
        const prepared = await preparePhotoForUpload(file, dataSaver);
        preparedFiles.push(prepared.file);
        if (prepared.metadata) {
          metadataList.push(prepared.metadata);
        }
      }

      setUploadProgressText(`Uploading ${preparedFiles.length} photo(s) to TripTale…`);
      const batch = await uploadTripMedia(tripId, preparedFiles, {
        clientMetadata: metadataList,
        autoRemoveDuplicates: true,
      });

      await loadMedia();
      const removedDupCount = batch.removed_duplicate_count ?? 0;
      if (removedDupCount > 0 || batch.duplicate_count > 0) {
        const parts: string[] = [`Uploaded ${batch.uploaded.length} photo(s).`];
        if (removedDupCount > 0) {
          parts.push(`Automatically removed ${removedDupCount} duplicate(s).`);
        }
        if (batch.duplicate_count > 0) {
          parts.push(`${batch.duplicate_count} potential duplicate(s) flagged for review below.`);
        }
        showTransientNotice(parts.join(" "));
      } else {
        showTransientNotice(`Uploaded ${batch.uploaded.length} photo(s) successfully.`);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Photo upload failed");
    } finally {
      setUploading(false);
      setUploadProgressText(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  function handleFileInputChange(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files) {
      void processAndUploadFiles(event.target.files);
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    if (!canContribute || uploading) {
      return;
    }
    if (event.dataTransfer.files?.length) {
      void processAndUploadFiles(event.dataTransfer.files);
    }
  }

  function toggleCardSelection(
    index: number,
    mediaId: string,
    event: MouseEvent<HTMLButtonElement>,
  ) {
    event.stopPropagation();
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (event.shiftKey && lastSelectedIndex !== null) {
        const start = Math.min(lastSelectedIndex, index);
        const end = Math.max(lastSelectedIndex, index);
        for (let i = start; i <= end; i += 1) {
          const item = filteredItems[i];
          if (item) {
            next.add(item.id);
          }
        }
      } else if (next.has(mediaId)) {
        next.delete(mediaId);
      } else {
        next.add(mediaId);
      }
      return next;
    });
    setLastSelectedIndex(index);
  }

  async function handleBulkDelete() {
    if (selectedIds.size === 0) {
      return;
    }
    if (!window.confirm(`Delete ${selectedIds.size} selected photo(s) from this trip?`)) {
      return;
    }
    setError(null);
    setBulkBusy(true);
    try {
      const res = await batchDeleteTripMedia(tripId, Array.from(selectedIds));
      setSelectedIds(new Set());
      setLastSelectedIndex(null);
      await loadMedia();
      if (coverMediaId && res.deleted_ids.includes(coverMediaId)) {
        onTripUpdated({
          ...(await import("@/lib/api-client").then((m) => m.getTripDetail(tripId))),
        });
      }
      showTransientNotice(`Deleted ${res.deleted_count} photo(s).`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not delete selected photos");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleBulkDownloadZip() {
    if (selectedIds.size === 0) {
      return;
    }
    setError(null);
    setBulkBusy(true);
    try {
      await downloadTripMediaZip(tripId, Array.from(selectedIds));
      showTransientNotice(`Downloaded ${selectedIds.size} photo(s) as ZIP.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not download ZIP archive");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleDuplicateDecision(mediaId: string, action: "keep" | "skip") {
    setError(null);
    try {
      await resolveMediaDuplicate(mediaId, action);
      await loadMedia();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not resolve duplicate");
    }
  }

  async function handleSetCover(mediaId: string) {
    setError(null);
    try {
      const updatedTrip = await setTripCoverFromMedia(mediaId);
      onTripUpdated(updatedTrip);
      showTransientNotice("Trip cover updated.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not set trip cover");
    }
  }

  async function handleDeletePhoto(mediaId: string) {
    if (!window.confirm("Delete this photo from the trip?")) {
      return;
    }
    setError(null);
    try {
      await deleteMediaItem(mediaId);
      if (activePhoto?.id === mediaId) {
        setActivePhoto(null);
      }
      await loadMedia();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not delete photo");
    }
  }

  function toggleRescueSelection(id: string) {
    setSelectedRescueIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  async function handleBatchRescueSubmit(event: FormEvent) {
    event.preventDefault();
    if (selectedRescueIds.size === 0) {
      setError("Select at least one photo in the Rescue Tray first.");
      return;
    }
    if (!rescueDateTime && !rescueLocation) {
      setError("Pick a location on the map, choose a date/time, or both.");
      return;
    }

    setError(null);
    setRescuing(true);
    try {
      const isoTime = rescueDateTime ? new Date(rescueDateTime).toISOString() : null;
      const offsetMinutes = rescueDateTime ? -new Date(rescueDateTime).getTimezoneOffset() : null;
      await batchRescueTripMedia(tripId, {
        media_ids: Array.from(selectedRescueIds),
        captured_at_utc: isoTime,
        captured_tz_offset_minutes: offsetMinutes,
        latitude: rescueLocation?.latitude ?? null,
        longitude: rescueLocation?.longitude ?? null,
        place_name: rescueLocation?.label ?? null,
      });
      setSelectedRescueIds(new Set());
      setRescueDateTime("");
      setRescueLocation(null);
      await loadMedia();
      showTransientNotice("Location & date applied to rescued photos.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not rescue photos");
    } finally {
      setRescuing(false);
    }
  }

  async function handleMapLocationConfirmed(location: PickedLocation) {
    const target = mapTarget;
    setMapTarget(null);
    if (!target) {
      return;
    }

    if (target.mode === "rescue") {
      setRescueLocation(location);
      return;
    }

    if (target.mode === "detail") {
      setEditLocation(location);
      return;
    }

    if (target.mode === "bulk" && selectedIds.size > 0) {
      setError(null);
      setBulkBusy(true);
      try {
        await batchRescueTripMedia(tripId, {
          media_ids: Array.from(selectedIds),
          latitude: location.latitude,
          longitude: location.longitude,
          place_name: location.label,
        });
        await loadMedia();
        showTransientNotice(`Assigned "${location.label}" to ${selectedIds.size} photo(s).`);
      } catch (err) {
        setError(err instanceof ApiClientError ? err.message : "Could not assign location");
      } finally {
        setBulkBusy(false);
      }
    }
  }

  const openPhotoModal = useCallback((item: MediaItemResponse) => {
    setActivePhoto(item);
    setEditCaption(item.caption ?? "");
    if (
      item.latitude !== null &&
      item.latitude !== undefined &&
      item.longitude !== null &&
      item.longitude !== undefined
    ) {
      setEditLocation({
        latitude: item.latitude,
        longitude: item.longitude,
        label: item.place_name || "Pinned Location",
      });
    } else {
      setEditLocation(null);
    }
    if (item.captured_at_utc) {
      const d = new Date(item.captured_at_utc);
      const localIso = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16);
      setEditDateTime(localIso);
    } else {
      setEditDateTime("");
    }
  }, []);

  useEffect(() => {
    if (!activePhoto || mapTarget) {
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (e.key === "Escape") {
        setActivePhoto(null);
      } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        const curIdx = filteredItems.findIndex((i) => i.id === activePhoto.id);
        if (curIdx < 0) {
          return;
        }
        const nextIdx = e.key === "ArrowLeft" ? curIdx - 1 : curIdx + 1;
        if (nextIdx >= 0 && nextIdx < filteredItems.length) {
          openPhotoModal(filteredItems[nextIdx]);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activePhoto, mapTarget, filteredItems, openPhotoModal]);

  async function handleSavePhotoDetail(event: FormEvent) {
    event.preventDefault();
    if (!activePhoto) {
      return;
    }
    setError(null);
    setSavingDetail(true);
    try {
      const updated = await updateMediaItem(activePhoto.id, {
        caption: editCaption.trim() || null,
        captured_at_utc: editDateTime ? new Date(editDateTime).toISOString() : null,
        captured_tz_offset_minutes: editDateTime
          ? -new Date(editDateTime).getTimezoneOffset()
          : null,
        latitude: editLocation?.latitude ?? null,
        longitude: editLocation?.longitude ?? null,
        place_name: editLocation?.label ?? null,
      });
      setActivePhoto(updated);
      await loadMedia();
      showTransientNotice("Photo details updated.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update photo details");
    } finally {
      setSavingDetail(false);
    }
  }

  async function handleAddMemberTag(member: TripMemberResponse) {
    if (!activePhoto) {
      return;
    }
    setError(null);
    setTagBusy(true);
    try {
      const updated = await addMediaPersonTag(activePhoto.id, { user_id: member.user_id });
      setActivePhoto(updated);
      await loadMedia();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not tag person");
    } finally {
      setTagBusy(false);
    }
  }

  async function handleAddCustomTag(event: FormEvent) {
    event.preventDefault();
    if (!activePhoto || !tagLabelInput.trim()) {
      return;
    }
    setError(null);
    setTagBusy(true);
    try {
      const updated = await addMediaPersonTag(activePhoto.id, {
        display_label: tagLabelInput.trim(),
      });
      setActivePhoto(updated);
      setTagLabelInput("");
      await loadMedia();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not tag person");
    } finally {
      setTagBusy(false);
    }
  }

  async function handleRemoveTag(tagId: string) {
    if (!activePhoto) {
      return;
    }
    setError(null);
    setTagBusy(true);
    try {
      const updated = await removeMediaPersonTag(activePhoto.id, tagId);
      setActivePhoto(updated);
      await loadMedia();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not remove tag");
    } finally {
      setTagBusy(false);
    }
  }

  async function handleAnalyzeFaces(forceRescan = false) {
    setError(null);
    setScanningFaces(true);
    try {
      const res = await analyzeTripFaces(tripId, forceRescan);
      setFaceClusters(sortFaceClustersByFrequency(res.clusters));
      await loadMedia();
      showTransientNotice(
        res.faces_detected > 0
          ? `Detected ${res.faces_detected} face(s) across ${res.scanned_photos} photo(s) into ${res.clusters.length} person group(s).`
          : `Scanned ${res.scanned_photos} photo(s); ${res.clusters.length} person group(s) ready.`,
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not analyze faces");
    } finally {
      setScanningFaces(false);
    }
  }

  async function handleSaveClusterName(clusterId: string, event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBulkBusy(true);
    try {
      const updated = await updateFaceCluster(tripId, clusterId, {
        user_id: clusterMemberDraft ? clusterMemberDraft : null,
        display_label: clusterLabelDraft.trim() || null,
      });
      setFaceClusters(sortFaceClustersByFrequency(updated));
      setEditingClusterId(null);
      setClusterLabelDraft("");
      setClusterMemberDraft("");
      await loadMedia();
      showTransientNotice("Updated person group & synced photo tags.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update person group");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleMergeClusterTarget(targetClusterId: string) {
    if (!mergeSourceClusterId || mergeSourceClusterId === targetClusterId) {
      setMergeSourceClusterId(null);
      return;
    }
    setError(null);
    setBulkBusy(true);
    try {
      const updated = await mergeFaceClusters(tripId, {
        source_cluster_id: mergeSourceClusterId,
        target_cluster_id: targetClusterId,
      });
      if (selectedClusterId === mergeSourceClusterId) {
        setSelectedClusterId(targetClusterId);
      }
      setFaceClusters(sortFaceClustersByFrequency(updated));
      setMergeSourceClusterId(null);
      await loadMedia();
      showTransientNotice("Merged person groups.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not merge person groups");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleDownloadGroupZip(groupItems: MediaItemResponse[], label: string) {
    if (groupItems.length === 0) return;
    setError(null);
    setBulkBusy(true);
    try {
      await downloadTripMediaZip(tripId, {
        media_ids: groupItems.map((i) => i.id),
        include_tagged: true,
        archive_label: label,
      });
      showTransientNotice(`Downloaded "${label}" ZIP archive.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not download group ZIP");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleDownloadFilteredZip() {
    if (filteredItems.length === 0) {
      return;
    }
    setError(null);
    setBulkBusy(true);
    try {
      await downloadTripMediaZip(
        tripId,
        storyUserId && !searchQuery.trim() && !selectedClusterId
          ? { contributor_id: storyUserId, include_tagged: true }
          : filteredItems.map((i) => i.id),
      );
      showTransientNotice("Downloaded ZIP archive.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not download ZIP archive");
    } finally {
      setBulkBusy(false);
    }
  }

  const popVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.photoPopIn);
  const fadeVariants = resolveMotionVariants(prefersReducedMotion, motionVariants.fadeSlideUp);

  const initialModalLocation = useMemo(() => {
    if (!mapTarget) {
      return null;
    }
    if (mapTarget.mode === "rescue") {
      return rescueLocation;
    }
    if (mapTarget.mode === "detail") {
      return editLocation;
    }
    return null;
  }, [mapTarget, rescueLocation, editLocation]);

  const filteredIndexMap = useMemo(() => {
    const map = new Map<string, number>();
    filteredItems.forEach((item, idx) => map.set(item.id, idx));
    return map;
  }, [filteredItems]);

  function renderPhotoCard(item: MediaItemResponse, flatIndex: number) {
    const thumbSrc = resolveApiAssetUrl(item.thumb_url);
    const isCover = coverMediaId === item.id;
    const isSelected = selectedIds.has(item.id);
    const rescueBadge = formatRescueBadge(item.rescue_status, item.processing_status);
    return (
      <motion.article
        key={item.id}
        initial="hidden"
        animate="visible"
        variants={popVariants}
        className={`group relative overflow-hidden rounded-2xl border-2 bg-[var(--bg-surface)] shadow-xs transition ${
          isSelected
            ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/20"
            : "border-[var(--border-warm)]"
        }`}
      >
        <button
          type="button"
          onClick={() => openPhotoModal(item)}
          className="relative block aspect-square w-full overflow-hidden bg-stone-100 text-left"
        >
          {thumbSrc ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={thumbSrc}
              alt={item.caption || item.original_filename}
              className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
            />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center gap-1 text-xs text-stone-500">
              <ImageIcon className="h-6 w-6" />
              <span className="capitalize">{item.processing_status}</span>
            </div>
          )}
          {item.media_type === "video" && (
            <span className="absolute bottom-2 left-2 inline-flex items-center gap-1 rounded-full bg-stone-950/80 px-2 py-0.5 text-[10px] font-semibold text-white backdrop-blur-xs">
              <Film className="h-3 w-3 text-amber-300" />
              <span>{formatClipDuration(item.duration_seconds)}</span>
            </span>
          )}
        </button>

        <button
          type="button"
          onClick={(e) => toggleCardSelection(flatIndex, item.id, e)}
          aria-label={isSelected ? "Deselect photo" : "Select photo"}
          title="Select photo (Shift+click for range)"
          className={`absolute top-2.5 right-2.5 inline-flex h-7 w-7 items-center justify-center rounded-full border shadow-xs transition ${
            isSelected
              ? "border-[var(--accent-terracotta)] bg-[var(--accent-terracotta)] text-white opacity-100"
              : `border-white/80 bg-stone-950/55 text-white backdrop-blur-xs ${
                  selectedIds.size > 0
                    ? "opacity-100"
                    : "opacity-0 group-hover:opacity-100 focus:opacity-100"
                }`
          }`}
        >
          {isSelected ? (
            <Check className="h-4 w-4" />
          ) : (
            <span className="h-3 w-3 rounded-xs border border-white/90" />
          )}
        </button>

        <div className="flex items-center justify-between gap-2 px-3 py-2">
          <div className="min-w-0">
            {item.caption && (
              <p className="truncate text-xs font-medium text-stone-800">
                {item.caption}
              </p>
            )}
            <p className="truncate text-[11px] text-[var(--ink-muted)]">
              {item.captured_at_utc
                ? new Date(item.captured_at_utc).toLocaleDateString()
                : "Date unset"}
              {item.place_name ? ` · ${item.place_name}` : ""}
              {item.person_tags && item.person_tags.length > 0
                ? ` · ${item.person_tags.length} tagged`
                : ""}
            </p>
          </div>

          <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ${rescueBadge.tone}`}>
            {rescueBadge.label}
          </span>
        </div>

        {isCover ? (
          <span className="absolute top-2.5 left-2.5 inline-flex items-center gap-1 rounded-full bg-stone-950/80 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur-xs">
            <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
            Cover
          </span>
        ) : (
          isOwner &&
          item.processing_status === "ready" && (
            <button
              type="button"
              onClick={() => void handleSetCover(item.id)}
              className="absolute top-2.5 left-2.5 rounded-full bg-stone-950/75 px-2.5 py-1 text-[11px] font-medium text-white opacity-0 backdrop-blur-xs transition group-hover:opacity-100 focus:opacity-100"
            >
              Set as Cover
            </button>
          )
        )}
      </motion.article>
    );
  }

  return (
    <section className="space-y-6 pb-16">
      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {notice && (
        <div className="inline-flex w-full items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <Check className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {canContribute && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`rounded-3xl border-2 border-dashed p-6 transition sm:p-7 ${
            isDragging
              ? "border-[var(--accent-terracotta)] bg-[var(--accent-terracotta)]/6"
              : "border-[var(--border-warm)] bg-[var(--bg-surface)]"
          }`}
        >
          <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
            <div className="flex items-start gap-4">
              <div className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[var(--accent-terracotta)]/12 text-[var(--accent-terracotta)]">
                <UploadCloud className="h-6 w-6" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-stone-900">Add Trip Photos</h2>
                <p className="mt-0.5 text-sm text-[var(--ink-muted)]">
                  Drop JPG, PNG, WebP, or iPhone HEIC photos here. EXIF GPS &amp; timestamps are
                  extracted automatically.
                </p>
                {uploadProgressText && (
                  <p className="mt-1.5 text-xs font-medium text-[var(--accent-terracotta)]">
                    {uploadProgressText}
                  </p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-[var(--border-warm)] bg-[var(--bg-canvas)] px-3.5 py-1.5 text-xs font-medium text-stone-700">
                <input
                  type="checkbox"
                  checked={dataSaver}
                  onChange={(e) => setDataSaver(e.target.checked)}
                  className="accent-[var(--accent-terracotta)]"
                />
                <span>Data Saver Mode</span>
              </label>

              <button
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-full bg-[var(--accent-terracotta)] px-5 py-2.5 text-sm font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-60"
              >
                <UploadCloud className="h-4 w-4" />
                <span>{uploading ? "Uploading…" : "Choose Photos & Clips"}</span>
              </button>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,video/mp4,video/quicktime,video/webm,.mp4,.mov,.m4v,.webm"
                onChange={handleFileInputChange}
                className="hidden"
              />
            </div>
          </div>
        </div>
      )}

      {duplicateItems.length > 0 && canContribute && (
        <motion.div
          initial="hidden"
          animate="visible"
          variants={fadeVariants}
          className="space-y-3 rounded-3xl border border-amber-200 bg-amber-50/70 p-5"
        >
          <div className="flex items-center gap-2 text-amber-950">
            <AlertTriangle className="h-4 w-4 text-amber-700" />
            <h3 className="text-sm font-semibold">
              {duplicateItems.length} Potential Duplicate{duplicateItems.length > 1 ? "s" : ""}{" "}
              Detected
            </h3>
          </div>
          <p className="text-xs text-amber-900">
            Exact (SHA-256) or visually similar (perceptual hash) photos were held out of the
            gallery. Keep or remove each below.
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {duplicateItems.map((dup) => {
              const thumbSrc = resolveApiAssetUrl(dup.thumb_url);
              return (
                <div
                  key={dup.id}
                  className="flex items-center gap-3 rounded-2xl border border-amber-200 bg-white p-3"
                >
                  {thumbSrc ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={thumbSrc}
                      alt={dup.original_filename}
                      className="h-14 w-14 shrink-0 rounded-xl object-cover"
                    />
                  ) : (
                    <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-stone-100 text-stone-400">
                      <ImageIcon className="h-5 w-5" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-medium text-stone-900">
                      {dup.original_filename}
                    </p>
                    <p className="text-[11px] text-amber-800">
                      {dup.duplicate_kind === "exact" ? "Exact match" : "Near-duplicate"}
                    </p>
                    <div className="mt-1.5 flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void handleDuplicateDecision(dup.id, "keep")}
                        className="rounded-full bg-stone-900 px-2.5 py-1 text-[11px] font-medium text-white hover:opacity-90"
                      >
                        Keep Anyway
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDuplicateDecision(dup.id, "skip")}
                        className="rounded-full border border-stone-300 px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:bg-stone-100"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </motion.div>
      )}

      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Layers className="h-5 w-5 text-[var(--accent-terracotta)]" />
            <h2 className="text-lg font-semibold text-stone-900">
              Trip Photos ({filteredItems.length}
              {filteredItems.length !== visibleItems.length ? ` of ${visibleItems.length}` : ""})
            </h2>
            {hasPending && (
              <span className="inline-flex items-center gap-1 rounded-full bg-stone-200/80 px-2.5 py-0.5 text-xs font-medium text-stone-700">
                <Sparkles className="h-3 w-3 animate-pulse" />
                Processing WebP &amp; EXIF…
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {canContribute && visibleItems.length > 0 && (
              <button
                type="button"
                disabled={scanningFaces}
                onClick={() => void handleAnalyzeFaces(false)}
                title="Detect and group similar faces automatically using local OpenCV AI"
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-800 transition hover:border-[var(--accent-terracotta)] disabled:opacity-60"
              >
                <ScanFace className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                <span>{scanningFaces ? "Scanning Faces…" : "Scan Faces (AI)"}</span>
              </button>
            )}

            {filteredItems.length > 0 && (
              <>
                <button
                  type="button"
                  disabled={bulkBusy}
                  onClick={() => void handleDownloadFilteredZip()}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-700 transition hover:border-stone-400 disabled:opacity-60"
                >
                  <Download className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                  <span>
                    {searchQuery.trim() || selectedClusterId
                      ? "Download Filtered ZIP"
                      : storyUserId
                        ? "Download Story ZIP"
                        : "Download All ZIP"}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    const allFilteredSelected =
                      filteredItems.length > 0 &&
                      filteredItems.every((i) => selectedIds.has(i.id));
                    if (allFilteredSelected) {
                      setSelectedIds(new Set());
                      setLastSelectedIndex(null);
                    } else {
                      setSelectedIds(new Set(filteredItems.map((i) => i.id)));
                    }
                  }}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] bg-white px-3.5 py-1.5 text-xs font-medium text-stone-700 transition hover:border-stone-400"
                >
                  {filteredItems.length > 0 &&
                  filteredItems.every((i) => selectedIds.has(i.id)) ? (
                    <>
                      <CheckSquare className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                      <span>Deselect All</span>
                    </>
                  ) : (
                    <>
                      <Square className="h-3.5 w-3.5" />
                      <span>Select All</span>
                    </>
                  )}
                </button>
              </>
            )}

            {canContribute && rescueItems.length > 0 && (
              <button
                type="button"
                onClick={() => setRescueOpen((prev) => !prev)}
                className="inline-flex items-center gap-2 rounded-full border border-amber-300 bg-amber-50 px-4 py-1.5 text-xs font-semibold text-amber-900 transition hover:bg-amber-100"
              >
                <Wrench className="h-3.5 w-3.5" />
                <span>EXIF Rescue Tray ({rescueItems.length})</span>
              </button>
            )}
          </div>
        </div>

        {/* Google Photos–style Smart Search Bar & Photo Clubbing Toolbar */}
        {visibleItems.length > 0 && (
          <div className="glass-panel space-y-3 rounded-[28px] p-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-stone-400" />
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search photos by place, person, date, dish, caption, or filename…"
                  aria-label="Search trip photos"
                  className="w-full rounded-full border border-[var(--border-warm)] bg-[var(--bg-canvas)]/60 py-2 pr-9 pl-10 text-xs text-stone-900 placeholder:text-stone-400 focus:border-[var(--accent-terracotta)] focus:bg-white focus:outline-none sm:text-sm"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    aria-label="Clear search"
                    className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-full p-1 text-stone-400 hover:bg-stone-200 hover:text-stone-700"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <span className="px-1 text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                  Club by:
                </span>
                {(
                  [
                    { id: "all", label: "All Photos" },
                    { id: "place", label: "Places" },
                    { id: "people", label: "People" },
                    { id: "date", label: "Days" },
                    { id: "contributor", label: "Contributors" },
                  ] as const
                ).map((mode) => (
                  <button
                    key={mode.id}
                    type="button"
                    onClick={() => setGroupBy(mode.id)}
                    className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                      groupBy === mode.id
                        ? "bg-stone-900 text-white shadow-xs"
                        : "border border-[var(--border-warm)] bg-white text-stone-700 hover:border-stone-400"
                    }`}
                  >
                    {mode.label}
                  </button>
                ))}
              </div>
            </div>

            {(quickSearchSuggestions.topPlaces.length > 0 ||
              quickSearchSuggestions.topPeople.length > 0 ||
              rescueItems.length > 0 ||
              selectedClusterId) && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="font-medium text-stone-500">Quick filters:</span>
                {quickSearchSuggestions.topPlaces.map((p) => (
                  <button
                    key={`qp-${p.label}`}
                    type="button"
                    onClick={() =>
                      setSearchQuery((prev) => (prev === p.label ? "" : p.label))
                    }
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium transition ${
                      searchQuery === p.label
                        ? "bg-[var(--accent-terracotta)] text-white"
                        : "bg-stone-100 text-stone-700 hover:bg-stone-200"
                    }`}
                  >
                    <MapPin className="h-3 w-3" />
                    <span>{p.label}</span>
                  </button>
                ))}
                {quickSearchSuggestions.topPeople.map((p) => (
                  <button
                    key={`qper-${p.label}`}
                    type="button"
                    onClick={() =>
                      setSearchQuery((prev) => (prev === p.label ? "" : p.label))
                    }
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium transition ${
                      searchQuery === p.label
                        ? "bg-[var(--accent-terracotta)] text-white"
                        : "bg-amber-50 text-amber-950 hover:bg-amber-100"
                    }`}
                  >
                    <Users className="h-3 w-3" />
                    <span>{p.label}</span>
                  </button>
                ))}
                {rescueItems.length > 0 && (
                  <button
                    type="button"
                    onClick={() =>
                      setSearchQuery((prev) =>
                        prev === "needs location" ? "" : "needs location",
                      )
                    }
                    className={`rounded-full px-2.5 py-0.5 font-medium transition ${
                      searchQuery === "needs location"
                        ? "bg-amber-700 text-white"
                        : "bg-amber-50 text-amber-900 hover:bg-amber-100"
                    }`}
                  >
                    Needs GPS ({rescueItems.length})
                  </button>
                )}
              </div>
            )}

            {/* Google Photos–style People & Detected Faces Circular Tray */}
            {(faceClusters.length > 0 || (canContribute && visibleItems.length > 0)) && (
              <div className="border-t border-[var(--border-warm)] pt-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-stone-800">
                    <ScanFace className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                    <span>People &amp; Faces ({faceClusters.length})</span>
                    {mergeSourceClusterId && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-950">
                        Pick target person to merge into…{" "}
                        <button
                          type="button"
                          onClick={() => setMergeSourceClusterId(null)}
                          className="underline"
                        >
                          Cancel
                        </button>
                      </span>
                    )}
                  </div>
                  {canContribute && faceClusters.length > 0 && (
                    <button
                      type="button"
                      disabled={scanningFaces}
                      onClick={() => void handleAnalyzeFaces(true)}
                      className="text-[11px] font-medium text-stone-500 hover:text-stone-900 hover:underline disabled:opacity-50"
                    >
                      Re-scan all photos
                    </button>
                  )}
                </div>

                {faceClusters.length === 0 ? (
                  <p className="text-xs text-[var(--ink-muted)]">
                    Click <strong>Scan Faces (AI)</strong> to detect faces and automatically club photos of the same person together.
                  </p>
                ) : (
                  <div className="flex items-start gap-3 overflow-x-auto pb-1">
                    {faceClusters.map((cluster, cIdx) => {
                      const avatarSrc = resolveApiAssetUrl(cluster.avatar_url);
                      const isActive = selectedClusterId === cluster.id;
                      const label = cluster.display_label || `Person #${cIdx + 1}`;
                      const isMergeSource = mergeSourceClusterId === cluster.id;
                      return (
                        <div key={cluster.id} className="flex w-20 shrink-0 flex-col items-center gap-1">
                          <div className="relative">
                            <button
                              type="button"
                              onClick={() => {
                                if (mergeSourceClusterId) {
                                  void handleMergeClusterTarget(cluster.id);
                                  return;
                                }
                                setSelectedClusterId((prev) =>
                                  prev === cluster.id ? null : cluster.id,
                                );
                              }}
                              title={
                                mergeSourceClusterId
                                  ? `Merge into ${label}`
                                  : `Filter photos featuring ${label}`
                              }
                              className={`relative h-14 w-14 overflow-hidden rounded-full border-2 bg-stone-200 transition ${
                                isMergeSource
                                  ? "border-amber-500 ring-2 ring-amber-400/50"
                                  : isActive
                                    ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/30"
                                    : "border-white shadow-xs hover:border-stone-400"
                              }`}
                            >
                              {avatarSrc ? (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img
                                  src={avatarSrc}
                                  alt={label}
                                  className="h-full w-full object-cover"
                                />
                              ) : (
                                <Users className="m-auto h-6 w-6 text-stone-400" />
                              )}
                            </button>
                            <span className="pointer-events-none absolute -right-1 -bottom-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full border border-white bg-stone-900 px-1 text-[10px] font-bold text-white">
                              {cluster.photo_count}
                            </span>
                          </div>

                          <div className="flex max-w-full items-center gap-0.5">
                            <button
                              type="button"
                              onClick={() => {
                                if (!canContribute) {
                                  setSelectedClusterId((prev) =>
                                    prev === cluster.id ? null : cluster.id,
                                  );
                                  return;
                                }
                                setEditingClusterId(
                                  editingClusterId === cluster.id ? null : cluster.id,
                                );
                                setClusterLabelDraft(cluster.display_label ?? "");
                                setClusterMemberDraft(cluster.user_id ?? "");
                              }}
                              title={canContribute ? "Click to name or link person" : label}
                              className="truncate text-[11px] font-medium text-stone-800 hover:text-[var(--accent-terracotta)]"
                            >
                              {label}
                            </button>
                            {canContribute && faceClusters.length >= 2 && (
                              <button
                                type="button"
                                onClick={() =>
                                  setMergeSourceClusterId((prev) =>
                                    prev === cluster.id ? null : cluster.id,
                                  )
                                }
                                title="Merge with another person group"
                                className="shrink-0 text-stone-400 hover:text-stone-800"
                              >
                                <GitMerge className="h-2.5 w-2.5" />
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {editingClusterId && canContribute && (
                  <form
                    onSubmit={(e) => void handleSaveClusterName(editingClusterId, e)}
                    className="mt-3 flex flex-wrap items-end gap-2 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/60 p-3"
                  >
                    <div className="min-w-44 flex-1">
                      <label className="mb-1 block text-[11px] font-medium text-stone-700">
                        Person Name
                      </label>
                      <input
                        type="text"
                        value={clusterLabelDraft}
                        onChange={(e) => setClusterLabelDraft(e.target.value)}
                        placeholder="e.g. Mom, Rohan, Sarah…"
                        className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs text-stone-900"
                      />
                    </div>
                    {members.length > 0 && (
                      <div className="min-w-44">
                        <label className="mb-1 block text-[11px] font-medium text-stone-700">
                          Link to Trip Member (auto-syncs Story)
                        </label>
                        <select
                          value={clusterMemberDraft}
                          onChange={(e) => setClusterMemberDraft(e.target.value)}
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs text-stone-900"
                        >
                          <option value="">Not a member / guest</option>
                          {members.map((m) => (
                            <option key={m.user_id} value={m.user_id}>
                              {m.display_name}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                    <button
                      type="submit"
                      disabled={bulkBusy}
                      className="rounded-full bg-stone-900 px-4 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                    >
                      Save Person
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingClusterId(null)}
                      className="rounded-full px-3 py-1.5 text-xs text-stone-600 hover:bg-stone-200"
                    >
                      Cancel
                    </button>
                  </form>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <AnimatePresence>
        {rescueOpen && canContribute && rescueItems.length > 0 && (
          <motion.div
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: -8 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
            className="space-y-4 rounded-3xl border border-amber-200 bg-[var(--bg-surface)] p-5 shadow-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-stone-900">EXIF-Missing Rescue Tray</h3>
                <p className="text-xs text-[var(--ink-muted)]">
                  Select photos missing timestamps or GPS (e.g., WhatsApp or edited photos), search
                  a place on the map, or set a date.
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  setSelectedRescueIds(
                    selectedRescueIds.size === rescueItems.length
                      ? new Set()
                      : new Set(rescueItems.map((i) => i.id)),
                  )
                }
                className="text-xs font-medium text-[var(--accent-terracotta)] hover:underline"
              >
                {selectedRescueIds.size === rescueItems.length ? "Clear selection" : "Select all"}
              </button>
            </div>

            <div className="flex gap-3 overflow-x-auto pb-2">
              {rescueItems.map((item) => {
                const thumbSrc = resolveApiAssetUrl(item.thumb_url);
                const selected = selectedRescueIds.has(item.id);
                const badge = formatRescueBadge(item.rescue_status, item.processing_status);
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => toggleRescueSelection(item.id)}
                    className={`group relative w-28 shrink-0 overflow-hidden rounded-2xl border-2 text-left transition ${
                      selected
                        ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/20"
                        : "border-[var(--border-warm)]"
                    }`}
                  >
                    {thumbSrc ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={thumbSrc}
                        alt={item.original_filename}
                        className="h-24 w-full object-cover"
                      />
                    ) : (
                      <div className="flex h-24 w-full items-center justify-center bg-stone-100">
                        <ImageIcon className="h-5 w-5 text-stone-400" />
                      </div>
                    )}
                    <div className="bg-white p-1.5">
                      <span
                        className={`inline-block rounded-full px-1.5 py-0.5 text-[10px] font-medium ${badge.tone}`}
                      >
                        {badge.label}
                      </span>
                    </div>
                    {selected && (
                      <span className="absolute top-1.5 right-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-white">
                        <Check className="h-3 w-3" />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            <form
              onSubmit={handleBatchRescueSubmit}
              className="flex flex-wrap items-end gap-3 border-t border-[var(--border-warm)] pt-4"
            >
              <div className="min-w-48 flex-1">
                <label
                  htmlFor="rescue-dt"
                  className="mb-1 flex items-center gap-1 text-xs font-medium text-stone-700"
                >
                  <CalendarClock className="h-3.5 w-3.5" />
                  Date &amp; Time <span className="font-normal text-stone-400">(optional)</span>
                </label>
                <input
                  id="rescue-dt"
                  type="datetime-local"
                  value={rescueDateTime}
                  onChange={(e) => setRescueDateTime(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-xs text-stone-900"
                />
              </div>

              <div className="min-w-56 flex-1">
                <span className="mb-1 flex items-center gap-1 text-xs font-medium text-stone-700">
                  <MapPin className="h-3.5 w-3.5" />
                  Place / Map Pin <span className="font-normal text-stone-400">(optional)</span>
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setMapTarget({ mode: "rescue" })}
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[var(--border-warm)] bg-white px-3.5 py-2 text-xs font-medium text-stone-800 transition hover:border-[var(--accent-terracotta)]"
                  >
                    <MapPin className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                    <span className="truncate">
                      {rescueLocation ? rescueLocation.label : "Search Place on Map"}
                    </span>
                  </button>
                  {rescueLocation && (
                    <button
                      type="button"
                      onClick={() => setRescueLocation(null)}
                      title="Clear picked location"
                      className="rounded-lg p-2 text-stone-500 hover:bg-stone-100"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>

              <button
                type="submit"
                disabled={rescuing || selectedRescueIds.size === 0}
                className="rounded-full bg-stone-900 px-5 py-2.5 text-xs font-medium text-white transition hover:opacity-90 disabled:opacity-50"
              >
                {rescuing ? "Applying…" : `Apply to ${selectedRescueIds.size} Selected`}
              </button>
            </form>
          </motion.div>
        )}
      </AnimatePresence>

      {loading ? (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="aspect-square animate-pulse rounded-2xl bg-stone-200/70" />
          ))}
        </div>
      ) : visibleItems.length === 0 ? (
        <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] px-6 py-14 text-center">
          <ImageIcon className="mx-auto mb-3 h-8 w-8 text-stone-400" />
          <p className="text-sm font-medium text-stone-800">No photos in this trip yet</p>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            {canContribute
              ? "Upload photos above to populate the gallery and pick a trip cover."
              : "Photos uploaded by trip contributors will appear here."}
          </p>
        </div>
      ) : filteredItems.length === 0 ? (
        <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] px-6 py-12 text-center">
          <Search className="mx-auto mb-2.5 h-7 w-7 text-stone-400" />
          <p className="text-sm font-medium text-stone-800">No photos match your filter</p>
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setSelectedClusterId(null);
            }}
            className="mt-3 rounded-full bg-stone-900 px-4 py-1.5 text-xs font-medium text-white"
          >
            Clear search &amp; person filter
          </button>
        </div>
      ) : groupBy === "all" ? (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {filteredItems.map((item, idx) => renderPhotoCard(item, idx))}
        </div>
      ) : (
        <div className="space-y-8">
          {groupedSections.map((group) => (
            <div key={group.id} className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-warm)] pb-2">
                <div className="flex items-center gap-2">
                  {groupBy === "place" ? (
                    <MapPin className="h-4 w-4 text-[var(--accent-terracotta)]" />
                  ) : groupBy === "date" ? (
                    <Calendar className="h-4 w-4 text-[var(--accent-terracotta)]" />
                  ) : (
                    <Users className="h-4 w-4 text-[var(--accent-terracotta)]" />
                  )}
                  <h3 className="text-base font-semibold text-stone-900">{group.label}</h3>
                  <span className="rounded-full bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-stone-600">
                    {group.items.length}
                  </span>
                  {group.subtitle && (
                    <span className="text-[11px] text-[var(--ink-muted)]">{group.subtitle}</span>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedIds((prev) => {
                        const next = new Set(prev);
                        const allSelected = group.items.every((i) => next.has(i.id));
                        for (const item of group.items) {
                          if (allSelected) next.delete(item.id);
                          else next.add(item.id);
                        }
                        return next;
                      })
                    }
                    className="rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:border-stone-400"
                  >
                    {group.items.every((i) => selectedIds.has(i.id))
                      ? "Deselect Group"
                      : "Select Group"}
                  </button>
                  <button
                    type="button"
                    disabled={bulkBusy}
                    onClick={() => void handleDownloadGroupZip(group.items, group.label)}
                    className="inline-flex items-center gap-1 rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:border-stone-400 disabled:opacity-50"
                  >
                    <Download className="h-3 w-3 text-[var(--accent-terracotta)]" />
                    <span>ZIP</span>
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
                {group.items.map((item) =>
                  renderPhotoCard(item, filteredIndexMap.get(item.id) ?? 0),
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <AnimatePresence>
        {selectedIds.size > 0 && (
          <motion.div
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 20 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.snappy}
            className="fixed bottom-5 left-1/2 z-40 flex w-[calc(100%-2rem)] max-w-2xl -translate-x-1/2 flex-wrap items-center justify-between gap-3 rounded-full border border-stone-700 bg-stone-900 px-5 py-3 text-white shadow-2xl"
          >
            <div className="flex items-center gap-3">
              <span className="text-sm font-semibold">{selectedIds.size} selected</span>
              <button
                type="button"
                onClick={() => {
                  setSelectedIds(new Set());
                  setLastSelectedIndex(null);
                }}
                className="text-xs text-stone-300 hover:text-white"
              >
                Clear
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={bulkBusy}
                onClick={() => void handleBulkDownloadZip()}
                className="inline-flex items-center gap-1.5 rounded-full bg-stone-800 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-stone-700 disabled:opacity-60"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Download ZIP</span>
              </button>

              {canContribute && (
                <>
                  <button
                    type="button"
                    disabled={bulkBusy}
                    onClick={() => setMapTarget({ mode: "bulk" })}
                    className="inline-flex items-center gap-1.5 rounded-full bg-stone-800 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-stone-700 disabled:opacity-60"
                  >
                    <MapPin className="h-3.5 w-3.5 text-amber-300" />
                    <span>Set Location</span>
                  </button>

                  <button
                    type="button"
                    disabled={bulkBusy}
                    onClick={() => void handleBulkDelete()}
                    className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-red-500 disabled:opacity-60"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Delete</span>
                  </button>
                </>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {activePhoto && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            role="dialog"
            aria-modal="true"
          >
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
              onClick={() => setActivePhoto(null)}
              className="fixed inset-0 bg-stone-950/60 backdrop-blur-xs"
            />
            <motion.div
              initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96 }}
              animate={prefersReducedMotion ? { opacity: 1 } : { opacity: 1, scale: 1 }}
              exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96 }}
              transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
              className="relative z-10 grid max-h-[90vh] w-full max-w-4xl overflow-hidden rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] shadow-2xl md:grid-cols-5"
            >
              <div className="relative flex items-center justify-center bg-stone-950 md:col-span-3">
                {filteredItems.length > 1 && (() => {
                  const curIdx = filteredItems.findIndex((i) => i.id === activePhoto.id);
                  return (
                    <>
                      <button
                        type="button"
                        disabled={curIdx <= 0}
                        onClick={() => {
                          if (curIdx > 0) {
                            openPhotoModal(filteredItems[curIdx - 1]);
                          }
                        }}
                        aria-label="Previous photo"
                        className="absolute top-1/2 left-3 z-20 -translate-y-1/2 rounded-full bg-stone-900/75 p-2 text-white backdrop-blur-xs transition hover:scale-105 hover:bg-stone-800 disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:scale-100"
                      >
                        <ChevronLeft className="h-5 w-5" />
                      </button>
                      <button
                        type="button"
                        disabled={curIdx < 0 || curIdx >= filteredItems.length - 1}
                        onClick={() => {
                          if (curIdx >= 0 && curIdx < filteredItems.length - 1) {
                            openPhotoModal(filteredItems[curIdx + 1]);
                          }
                        }}
                        aria-label="Next photo"
                        className="absolute top-1/2 right-3 z-20 -translate-y-1/2 rounded-full bg-stone-900/75 p-2 text-white backdrop-blur-xs transition hover:scale-105 hover:bg-stone-800 disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:scale-100"
                      >
                        <ChevronRight className="h-5 w-5" />
                      </button>
                    </>
                  );
                })()}
                {activePhoto.media_type === "video" && resolveApiAssetUrl(activePhoto.video_url) ? (
                  <video
                    key={activePhoto.id}
                    src={resolveApiAssetUrl(activePhoto.video_url) ?? ""}
                    poster={resolveApiAssetUrl(activePhoto.display_url) ?? undefined}
                    controls
                    playsInline
                    autoPlay
                    className="max-h-[75vh] w-full object-contain"
                  />
                ) : resolveApiAssetUrl(activePhoto.display_url) ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    key={activePhoto.id}
                    src={resolveApiAssetUrl(activePhoto.display_url) ?? ""}
                    alt={activePhoto.original_filename}
                    className="max-h-[75vh] w-full object-contain"
                  />
                ) : (
                  <ImageIcon className="h-12 w-12 text-stone-600" />
                )}
              </div>

              <div className="flex flex-col justify-between overflow-y-auto p-6 md:col-span-2">
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="truncate text-base font-semibold text-stone-900">
                        {activePhoto.caption ||
                          activePhoto.place_name ||
                          (activePhoto.media_type === "video" ? "Video Clip" : "Trip Photo")}
                      </h3>
                      <p className="text-xs text-[var(--ink-muted)]">
                        By {activePhoto.uploader_name}
                        {activePhoto.width && activePhoto.height
                          ? ` · ${activePhoto.width}×${activePhoto.height}`
                          : ""}
                        {activePhoto.media_type === "video" && activePhoto.duration_seconds
                          ? ` · ${formatClipDuration(activePhoto.duration_seconds)}`
                          : ""}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActivePhoto(null)}
                      aria-label="Close photo"
                      className="rounded-full p-1 text-stone-500 hover:bg-stone-100"
                    >
                      <X className="h-5 w-5" />
                    </button>
                  </div>

                  {canContribute ? (
                    <form onSubmit={handleSavePhotoDetail} className="space-y-3">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-stone-700">
                          Caption
                        </label>
                        <textarea
                          rows={2}
                          value={editCaption}
                          onChange={(e) => setEditCaption(e.target.value)}
                          placeholder="Add a memory note…"
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-xs text-stone-900"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-xs font-medium text-stone-700">
                          Captured At
                        </label>
                        <input
                          type="datetime-local"
                          value={editDateTime}
                          onChange={(e) => setEditDateTime(e.target.value)}
                          className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-xs text-stone-900"
                        />
                      </div>

                      <div>
                        <div className="mb-1 flex items-center justify-between">
                          <span className="text-xs font-medium text-stone-700">Location</span>
                          {editLocation && (
                            <button
                              type="button"
                              onClick={() => setEditLocation(null)}
                              className="text-[11px] text-stone-500 hover:text-stone-900"
                            >
                              Clear
                            </button>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setMapTarget({ mode: "detail", mediaId: activePhoto.id })
                          }
                          className="inline-flex w-full items-center justify-between gap-2 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-2 text-left text-xs text-stone-800 transition hover:border-[var(--accent-terracotta)]"
                        >
                          <span className="inline-flex min-w-0 items-center gap-1.5">
                            <MapPin className="h-3.5 w-3.5 shrink-0 text-[var(--accent-terracotta)]" />
                            <span className="truncate">
                              {editLocation ? editLocation.label : "Search place or drop pin on map"}
                            </span>
                          </span>
                          <span className="shrink-0 font-medium text-[var(--accent-terracotta)]">
                            {editLocation ? "Change" : "Open Map"}
                          </span>
                        </button>
                      </div>

                      <button
                        type="submit"
                        disabled={savingDetail}
                        className="w-full rounded-full bg-stone-900 px-4 py-2 text-xs font-medium text-white hover:opacity-90 disabled:opacity-60"
                      >
                        {savingDetail ? "Saving…" : "Save Photo Info"}
                      </button>
                    </form>
                  ) : (
                    <div className="space-y-2 text-xs text-stone-700">
                      {activePhoto.caption && <p>{activePhoto.caption}</p>}
                      {activePhoto.captured_at_utc && (
                        <p>Captured: {new Date(activePhoto.captured_at_utc).toLocaleString()}</p>
                      )}
                      {activePhoto.latitude !== null && activePhoto.longitude !== null && (
                        <p>Location: {activePhoto.place_name || "Pinned Location"}</p>
                      )}
                    </div>
                  )}

                  {/* People Tagging Section */}
                  <div className="space-y-2 border-t border-[var(--border-warm)] pt-3">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-stone-700">
                      <Users className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                      <span>People in this photo</span>
                    </div>

                    {activePhoto.person_tags && activePhoto.person_tags.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {activePhoto.person_tags.map((tag) => {
                          const canRemoveTag =
                            isOwner ||
                            (canContribute &&
                              (tag.tagged_by === currentUserId ||
                                activePhoto.uploader_id === currentUserId));
                          return (
                            <span
                              key={tag.id}
                              className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2.5 py-0.5 text-[11px] font-medium text-stone-800"
                            >
                              <span>{tag.display_label}</span>
                              {canRemoveTag && (
                                <button
                                  type="button"
                                  disabled={tagBusy}
                                  onClick={() => void handleRemoveTag(tag.id)}
                                  aria-label={`Remove ${tag.display_label}`}
                                  className="rounded-full text-stone-400 hover:text-stone-800"
                                >
                                  <X className="h-3 w-3" />
                                </button>
                              )}
                            </span>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="text-[11px] text-[var(--ink-muted)]">No one tagged yet.</p>
                    )}

                    {canContribute && (
                      <div className="space-y-2 pt-1">
                        {members.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {members
                              .filter(
                                (m) =>
                                  !(activePhoto.person_tags ?? []).some(
                                    (t) => t.user_id === m.user_id,
                                  ),
                              )
                              .map((m) => (
                                <button
                                  key={m.user_id}
                                  type="button"
                                  disabled={tagBusy}
                                  onClick={() => void handleAddMemberTag(m)}
                                  className="inline-flex items-center gap-1 rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-0.5 text-[11px] font-medium text-stone-700 transition hover:border-[var(--accent-terracotta)] hover:text-stone-900 disabled:opacity-50"
                                >
                                  <UserPlus className="h-2.5 w-2.5 text-[var(--accent-terracotta)]" />
                                  <span>{m.display_name}</span>
                                </button>
                              ))}
                          </div>
                        )}

                        <form onSubmit={handleAddCustomTag} className="flex gap-1.5">
                          <input
                            type="text"
                            maxLength={120}
                            value={tagLabelInput}
                            onChange={(e) => setTagLabelInput(e.target.value)}
                            placeholder="Tag friend name…"
                            className="min-w-0 flex-1 rounded-full border border-[var(--border-warm)] bg-[var(--bg-canvas)]/50 px-3 py-1 text-xs text-stone-900"
                          />
                          <button
                            type="submit"
                            disabled={tagBusy || !tagLabelInput.trim()}
                            className="rounded-full bg-stone-800 px-3 py-1 text-[11px] font-medium text-white hover:opacity-90 disabled:opacity-50"
                          >
                            Tag
                          </button>
                        </form>
                      </div>
                    )}
                  </div>
                </div>

                <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-[var(--border-warm)] pt-4">
                  <a
                    href={resolveApiAssetUrl(activePhoto.original_url) ?? "#"}
                    download={activePhoto.original_filename}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] px-3.5 py-1.5 text-xs font-medium text-stone-800 hover:border-stone-400"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Original</span>
                  </a>

                  {isOwner && activePhoto.processing_status === "ready" && (
                    <button
                      type="button"
                      onClick={() => void handleSetCover(activePhoto.id)}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-warm)] px-3.5 py-1.5 text-xs font-medium text-stone-800 hover:border-stone-400"
                    >
                      <Star className="h-3.5 w-3.5 text-amber-500" />
                      <span>
                        {coverMediaId === activePhoto.id ? "Current Cover" : "Set Cover"}
                      </span>
                    </button>
                  )}

                  {(isOwner ||
                    (canContribute && activePhoto.uploader_id === currentUserId)) && (
                    <button
                      type="button"
                      onClick={() => void handleDeletePhoto(activePhoto.id)}
                      className="ml-auto inline-flex items-center gap-1 rounded-full border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Delete</span>
                    </button>
                  )}
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <LocationPickerModal
        open={mapTarget !== null}
        initialLocation={initialModalLocation}
        title={
          mapTarget?.mode === "bulk"
            ? `Set Location for ${selectedIds.size} Selected Photo(s)`
            : "Pick Location on Map"
        }
        onClose={() => setMapTarget(null)}
        onConfirm={(loc) => void handleMapLocationConfirmed(loc)}
      />
    </section>
  );
}
