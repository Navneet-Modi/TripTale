import type { components } from "@/types/api.generated";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type UserProfile = components["schemas"]["UserProfile"];
export type TokenPair = components["schemas"]["TokenPair"];
export type AuthResponse = components["schemas"]["AuthResponse"];
export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type UpdateProfileRequest = components["schemas"]["UpdateProfileRequest"];
export type TripSummaryResponse = components["schemas"]["TripSummaryResponse"];
export type TripDetailResponse = components["schemas"]["TripDetailResponse"];
export type TripMemberResponse = components["schemas"]["TripMemberResponse"];
export type TripCreateRequest = components["schemas"]["TripCreateRequest"];
export type TripUpdateRequest = components["schemas"]["TripUpdateRequest"];
export type TripInviteCreateRequest = components["schemas"]["TripInviteCreateRequest"];
export type TripInviteResponse = components["schemas"]["TripInviteResponse"];
export type TripInvitePreviewResponse = components["schemas"]["TripInvitePreviewResponse"];
export type TripRole = TripSummaryResponse["my_role"];
export type InviteRole = TripInviteCreateRequest["role"];
export type TripStatus = TripSummaryResponse["status"];
export type TripStatusFilter = "active" | "archived" | "all";
export type MediaItemResponse = components["schemas"]["MediaItemResponse"];
export type PersonTagResponse = components["schemas"]["PersonTagResponse"];
export type PersonTagCreateRequest = components["schemas"]["PersonTagCreateRequest"];
export type SelectiveZipRequest = components["schemas"]["SelectiveZipRequest"];
export type FaceClusterResponse = components["schemas"]["FaceClusterResponse"];
export type AnalyzeFacesResponse = components["schemas"]["AnalyzeFacesResponse"];
export type UpdateFaceClusterRequest = components["schemas"]["UpdateFaceClusterRequest"];
export type MergeFaceClustersRequest = components["schemas"]["MergeFaceClustersRequest"];
export type MediaUploadBatchResponse = components["schemas"]["MediaUploadBatchResponse"];
export type MediaUpdateRequest = components["schemas"]["MediaUpdateRequest"];
export type BatchRescueRequest = components["schemas"]["BatchRescueRequest"];
export type BatchDeleteResponse = components["schemas"]["BatchDeleteResponse"];
export type PlaceSearchResult = components["schemas"]["PlaceSearchResult"];
export type ReverseGeocodeResponse = components["schemas"]["ReverseGeocodeResponse"];
export type ChapterResponse = components["schemas"]["ChapterResponse"];
export type StopDetailResponse = components["schemas"]["StopDetailResponse"];
export type TripTimelineResponse = components["schemas"]["TripTimelineResponse"];
export type TripPlaybackResponse = components["schemas"]["TripPlaybackResponse"];
export type PlaybackStopMarker = components["schemas"]["PlaybackStopMarker"];
export type PlaybackMediaMarker = components["schemas"]["PlaybackMediaMarker"];
export type PlaybackBounds = components["schemas"]["PlaybackBounds"];
export type ContributorSummary = components["schemas"]["ContributorSummary"];
export type TimelineBuildRequest = components["schemas"]["TimelineBuildRequest"];
export type StopUpdateRequest = components["schemas"]["StopUpdateRequest"];
export type MergeStopsRequest = components["schemas"]["MergeStopsRequest"];
export type SplitStopRequest = components["schemas"]["SplitStopRequest"];
export type ChapterCreateRequest = components["schemas"]["ChapterCreateRequest"];
export type ChapterUpdateRequest = components["schemas"]["ChapterUpdateRequest"];
export type ChapterType = ChapterResponse["chapter_type"];
export type TimelineDownloadZipRequest = components["schemas"]["TimelineDownloadZipRequest"];
export type HighlightCollectionResponse = components["schemas"]["HighlightCollectionResponse"];
export type HighlightItemResponse = components["schemas"]["HighlightItemResponse"];
export type HighlightItemInput = components["schemas"]["HighlightItemInput"];
export type HighlightTheme = HighlightCollectionResponse["theme"];
export type ExportArtifactResponse = components["schemas"]["ExportArtifactResponse"];
export type ExportFormat = ExportArtifactResponse["export_format"];
export type GenerateExportRequest = components["schemas"]["GenerateExportRequest"];
export type SocialPlatform = NonNullable<GenerateExportRequest["platform"]>;
export type MusicMood = NonNullable<GenerateExportRequest["music_mood"]>;
export type AudioMode = NonNullable<GenerateExportRequest["audio_mode"]>;
export type AIProvider = NonNullable<GenerateExportRequest["ai_provider"]>;
export type StudioThemeId = NonNullable<GenerateExportRequest["studio_theme_id"]>;
export type AutoReelRequest = components["schemas"]["AutoReelRequest"];
export type HighlightCollectionCreateRequest =
  components["schemas"]["HighlightCollectionCreateRequest"];
export type HighlightCollectionUpdateRequest =
  components["schemas"]["HighlightCollectionUpdateRequest"];
export type TripShareSettingsResponse = components["schemas"]["TripShareSettingsResponse"];
export type TripVisibility = TripShareSettingsResponse["visibility"];
export type TripShareSettingsUpdateRequest =
  components["schemas"]["TripShareSettingsUpdateRequest"];
export type PublicExploreTripCard = components["schemas"]["PublicExploreTripCard"];
export type PublicTripBundleResponse = components["schemas"]["PublicTripBundleResponse"];
export interface ClientUploadMetadata {
  filename: string;
  captured_at_utc?: string | null;
  captured_tz_offset_minutes?: number | null;
  latitude?: number | null;
  longitude?: number | null;
  place_name?: string | null;
}
export type RescueStatus = MediaItemResponse["rescue_status"];

const DEFAULT_API_URL = "http://localhost:8000";
const TOKEN_STORAGE_KEY = "triptale_auth_tokens";

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || DEFAULT_API_URL;
  if (typeof window !== "undefined") {
    const pageHost = window.location.hostname;
    if (pageHost && pageHost !== "localhost" && pageHost !== "127.0.0.1") {
      try {
        const parsed = new URL(configured);
        if (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") {
          parsed.hostname = pageHost;
          return parsed.toString().replace(/\/$/, "");
        }
      } catch {
        // Ignore malformed URL overrides and return configured value.
      }
    }
  }
  return configured;
}

export function resolveApiAssetUrl(pathOrUrl: string | null | undefined): string | null {
  if (!pathOrUrl) {
    return null;
  }
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  return `${getApiBaseUrl()}${pathOrUrl.startsWith("/") ? pathOrUrl : `/${pathOrUrl}`}`;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export const authTokenStorage = {
  get(): TokenPair | null {
    if (typeof window === "undefined") {
      return null;
    }
    const raw = window.localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    try {
      return JSON.parse(raw) as TokenPair;
    } catch {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      return null;
    }
  },
  set(tokens: TokenPair): void {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(tokens));
    }
  },
  clear(): void {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  },
};

let refreshPromise: Promise<TokenPair | null> | null = null;

async function parseError(response: Response): Promise<ApiClientError> {
  try {
    const body = (await response.json()) as { detail?: unknown; error_code?: string };
    const message =
      typeof body.detail === "string"
        ? body.detail
        : Array.isArray(body.detail) && body.detail[0]?.msg
          ? String(body.detail[0].msg)
          : `Request failed with status ${response.status}`;
    return new ApiClientError(message, response.status, body.error_code);
  } catch {
    return new ApiClientError(`Request failed with status ${response.status}`, response.status);
  }
}

async function refreshTokensSingleFlight(): Promise<TokenPair | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    const current = authTokenStorage.get();
    if (!current?.refresh_token) {
      return null;
    }

    const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/refresh`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ refresh_token: current.refresh_token }),
    });

    if (!response.ok) {
      authTokenStorage.clear();
      return null;
    }

    const data = (await response.json()) as AuthResponse;
    authTokenStorage.set(data.tokens);
    return data.tokens;
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

interface RequestOptions extends RequestInit {
  authenticated?: boolean;
  retryOnUnauthorized?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    authenticated = false,
    retryOnUnauthorized = true,
    headers: customHeaders,
    ...fetchInit
  } = options;

  const url = `${getApiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(customHeaders);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (fetchInit.body && !(fetchInit.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (authenticated) {
    const tokens = authTokenStorage.get();
    if (tokens?.access_token) {
      headers.set("Authorization", `Bearer ${tokens.access_token}`);
    }
  }

  const response = await fetch(url, {
    ...fetchInit,
    headers,
  });

  if (response.status === 401 && authenticated && retryOnUnauthorized) {
    const refreshed = await refreshTokensSingleFlight();
    if (refreshed?.access_token) {
      return apiRequest<T>(path, {
        ...options,
        retryOnUnauthorized: false,
      });
    }
  }

  if (!response.ok) {
    throw await parseError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/v1/health", {
    cache: "no-store",
    signal,
  });
}

export async function registerUser(payload: RegisterRequest): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function loginUser(payload: LoginRequest): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function logoutUser(refreshToken: string): Promise<void> {
  await apiRequest<void>("/api/v1/auth/logout", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
}

export async function getCurrentUser(): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/v1/auth/me", {
    authenticated: true,
    cache: "no-store",
  });
}

export async function updateCurrentUser(payload: UpdateProfileRequest): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/v1/auth/me", {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function uploadAvatar(file: File): Promise<UserProfile> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<UserProfile>("/api/v1/auth/me/avatar", {
    method: "POST",
    authenticated: true,
    body: formData,
  });
}

export async function listTrips(status: TripStatusFilter = "active"): Promise<TripSummaryResponse[]> {
  return apiRequest<TripSummaryResponse[]>(`/api/v1/trips?status=${status}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function createTrip(payload: TripCreateRequest): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>("/api/v1/trips", {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function getTripDetail(tripId: string): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>(`/api/v1/trips/${tripId}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function updateTrip(tripId: string, payload: TripUpdateRequest): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>(`/api/v1/trips/${tripId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function archiveTrip(tripId: string): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>(`/api/v1/trips/${tripId}/archive`, {
    method: "POST",
    authenticated: true,
  });
}

export async function restoreTrip(tripId: string): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>(`/api/v1/trips/${tripId}/restore`, {
    method: "POST",
    authenticated: true,
  });
}

export async function deleteTrip(tripId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/trips/${tripId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function updateTripMemberRole(
  tripId: string,
  memberUserId: string,
  role: TripRole,
): Promise<TripMemberResponse[]> {
  return apiRequest<TripMemberResponse[]>(`/api/v1/trips/${tripId}/members/${memberUserId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify({ role }),
  });
}

export async function removeTripMember(tripId: string, memberUserId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/trips/${tripId}/members/${memberUserId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function createTripInvite(
  tripId: string,
  payload: TripInviteCreateRequest,
): Promise<TripInviteResponse> {
  return apiRequest<TripInviteResponse>(`/api/v1/trips/${tripId}/invites`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function listTripInvites(tripId: string): Promise<TripInviteResponse[]> {
  return apiRequest<TripInviteResponse[]>(`/api/v1/trips/${tripId}/invites`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function revokeTripInvite(tripId: string, inviteId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/trips/${tripId}/invites/${inviteId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function previewTripInvite(code: string): Promise<TripInvitePreviewResponse> {
  return apiRequest<TripInvitePreviewResponse>(`/api/v1/trips/invites/${encodeURIComponent(code)}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function acceptTripInvite(code: string): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>(
    `/api/v1/trips/invites/${encodeURIComponent(code)}/accept`,
    {
      method: "POST",
      authenticated: true,
    },
  );
}

export async function uploadTripMedia(
  tripId: string,
  files: File[],
  options?: {
    clientMetadata?: ClientUploadMetadata[];
    keepDuplicates?: boolean;
    autoRemoveDuplicates?: boolean;
  },
): Promise<MediaUploadBatchResponse> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }
  if (options?.clientMetadata && options.clientMetadata.length > 0) {
    formData.append("client_metadata_json", JSON.stringify(options.clientMetadata));
  }
  if (options?.keepDuplicates) {
    formData.append("keep_duplicates", "true");
  }
  if (options?.autoRemoveDuplicates) {
    formData.append("auto_remove_duplicates", "true");
  }
  return apiRequest<MediaUploadBatchResponse>(`/api/v1/media/trips/${tripId}/upload`, {
    method: "POST",
    authenticated: true,
    body: formData,
  });
}

export async function listTripMedia(
  tripId: string,
  options?: {
    rescueOnly?: boolean;
    includeHidden?: boolean;
    storyUserId?: string | null;
    uploaderId?: string | null;
    faceClusterId?: string | null;
  },
): Promise<MediaItemResponse[]> {
  const params = new URLSearchParams();
  if (options?.rescueOnly) {
    params.set("rescue_only", "true");
  }
  if (options?.includeHidden === false) {
    params.set("include_hidden", "false");
  }
  if (options?.storyUserId) {
    params.set("story_user_id", options.storyUserId);
  }
  if (options?.uploaderId) {
    params.set("uploader_id", options.uploaderId);
  }
  if (options?.faceClusterId) {
    params.set("face_cluster_id", options.faceClusterId);
  }
  const qs = params.toString();
  return apiRequest<MediaItemResponse[]>(
    `/api/v1/media/trips/${tripId}${qs ? `?${qs}` : ""}`,
    {
      authenticated: true,
      cache: "no-store",
    },
  );
}

export async function addMediaPersonTag(
  mediaId: string,
  payload: PersonTagCreateRequest,
): Promise<MediaItemResponse> {
  return apiRequest<MediaItemResponse>(`/api/v1/media/${mediaId}/tags`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function removeMediaPersonTag(
  mediaId: string,
  tagId: string,
): Promise<MediaItemResponse> {
  return apiRequest<MediaItemResponse>(`/api/v1/media/${mediaId}/tags/${tagId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function updateMediaItem(
  mediaId: string,
  payload: MediaUpdateRequest,
): Promise<MediaItemResponse> {
  return apiRequest<MediaItemResponse>(`/api/v1/media/${mediaId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function batchRescueTripMedia(
  tripId: string,
  payload: BatchRescueRequest,
): Promise<MediaItemResponse[]> {
  return apiRequest<MediaItemResponse[]>(`/api/v1/media/trips/${tripId}/rescue/batch`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function resolveMediaDuplicate(
  mediaId: string,
  action: "keep" | "skip",
): Promise<MediaItemResponse | null> {
  return apiRequest<MediaItemResponse | null>(`/api/v1/media/${mediaId}/duplicate-decision`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify({ action }),
  });
}

export async function setTripCoverFromMedia(mediaId: string): Promise<TripDetailResponse> {
  return apiRequest<TripDetailResponse>(`/api/v1/media/${mediaId}/set-cover`, {
    method: "POST",
    authenticated: true,
  });
}

export async function deleteMediaItem(mediaId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/media/${mediaId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function batchDeleteTripMedia(
  tripId: string,
  mediaIds: string[],
): Promise<BatchDeleteResponse> {
  return apiRequest<BatchDeleteResponse>(`/api/v1/media/trips/${tripId}/delete-batch`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify({ media_ids: mediaIds }),
  });
}

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<PlaceSearchResult[]> {
  return apiRequest<PlaceSearchResult[]>(
    `/api/v1/media/places/search?q=${encodeURIComponent(query)}`,
    {
      authenticated: true,
      signal,
    },
  );
}

export async function reverseGeocodePlace(
  latitude: number,
  longitude: number,
  signal?: AbortSignal,
): Promise<ReverseGeocodeResponse> {
  return apiRequest<ReverseGeocodeResponse>(
    `/api/v1/media/places/reverse?lat=${encodeURIComponent(latitude)}&lon=${encodeURIComponent(longitude)}`,
    {
      authenticated: true,
      signal,
    },
  );
}

async function streamZipDownload(path: string, payload: unknown): Promise<void> {
  const url = `${getApiBaseUrl()}${path}`;
  const tokens = authTokenStorage.get();

  const makeRequest = (accessToken?: string) =>
    fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: JSON.stringify(payload),
    });

  let response = await makeRequest(tokens?.access_token);
  if (response.status === 401) {
    const refreshed = await refreshTokensSingleFlight();
    if (refreshed?.access_token) {
      response = await makeRequest(refreshed.access_token);
    }
  }

  if (!response.ok) {
    throw await parseError(response);
  }

  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match?.[1] || "triptale_photos.zip";

  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

export async function downloadTripMediaZip(
  tripId: string,
  selectionOrFilter: string[] | SelectiveZipRequest,
): Promise<void> {
  const payload = Array.isArray(selectionOrFilter)
    ? { media_ids: selectionOrFilter }
    : selectionOrFilter;
  return streamZipDownload(`/api/v1/media/trips/${tripId}/download-zip`, payload);
}

export async function downloadTimelineZip(
  tripId: string,
  payload: TimelineDownloadZipRequest,
): Promise<void> {
  return streamZipDownload(`/api/v1/timeline/trips/${tripId}/download-zip`, payload);
}

export async function getTripTimeline(
  tripId: string,
  options?: { storyUserId?: string | null },
): Promise<TripTimelineResponse> {
  const qs = options?.storyUserId
    ? `?story_user_id=${encodeURIComponent(options.storyUserId)}`
    : "";
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/trips/${tripId}${qs}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function getTripPlayback(
  tripId: string,
  options?: { storyUserId?: string | null },
): Promise<TripPlaybackResponse> {
  const qs = options?.storyUserId
    ? `?story_user_id=${encodeURIComponent(options.storyUserId)}`
    : "";
  return apiRequest<TripPlaybackResponse>(`/api/v1/timeline/trips/${tripId}/playback${qs}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function buildTripTimeline(
  tripId: string,
  payload: Partial<TimelineBuildRequest> = {},
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/trips/${tripId}/build`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function updateTimelineStop(
  stopId: string,
  payload: StopUpdateRequest,
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/stops/${stopId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function mergeTimelineStops(
  tripId: string,
  payload: MergeStopsRequest,
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/trips/${tripId}/stops/merge`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function splitTimelineStop(
  stopId: string,
  payload: SplitStopRequest,
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/stops/${stopId}/split`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function reorderTimelineStops(
  tripId: string,
  orderedIds: string[],
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/trips/${tripId}/stops/reorder`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify({ ordered_ids: orderedIds }),
  });
}

export async function createTimelineChapter(
  tripId: string,
  payload: ChapterCreateRequest,
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/trips/${tripId}/chapters`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function updateTimelineChapter(
  chapterId: string,
  payload: ChapterUpdateRequest,
): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/chapters/${chapterId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function deleteTimelineChapter(chapterId: string): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/chapters/${chapterId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function autoGroupDayChapters(tripId: string): Promise<TripTimelineResponse> {
  return apiRequest<TripTimelineResponse>(`/api/v1/timeline/trips/${tripId}/chapters/auto-days`, {
    method: "POST",
    authenticated: true,
  });
}

export async function listTripFaceClusters(tripId: string): Promise<FaceClusterResponse[]> {
  return apiRequest<FaceClusterResponse[]>(`/api/v1/media/trips/${tripId}/face-clusters`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function analyzeTripFaces(
  tripId: string,
  forceRescan = false,
): Promise<AnalyzeFacesResponse> {
  return apiRequest<AnalyzeFacesResponse>(`/api/v1/media/trips/${tripId}/analyze-faces`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify({ force_rescan: forceRescan }),
  });
}

export async function updateFaceCluster(
  tripId: string,
  clusterId: string,
  payload: UpdateFaceClusterRequest,
): Promise<FaceClusterResponse[]> {
  return apiRequest<FaceClusterResponse[]>(
    `/api/v1/media/trips/${tripId}/face-clusters/${clusterId}`,
    {
      method: "PATCH",
      authenticated: true,
      body: JSON.stringify(payload),
    },
  );
}

export async function mergeFaceClusters(
  tripId: string,
  payload: MergeFaceClustersRequest,
): Promise<FaceClusterResponse[]> {
  return apiRequest<FaceClusterResponse[]>(`/api/v1/media/trips/${tripId}/face-clusters/merge`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function listTripHighlights(tripId: string): Promise<HighlightCollectionResponse[]> {
  return apiRequest<HighlightCollectionResponse[]>(`/api/v1/highlights/trips/${tripId}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function createHighlightCollection(
  tripId: string,
  payload: HighlightCollectionCreateRequest,
): Promise<HighlightCollectionResponse> {
  return apiRequest<HighlightCollectionResponse>(`/api/v1/highlights/trips/${tripId}`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function updateHighlightCollection(
  collectionId: string,
  payload: HighlightCollectionUpdateRequest,
): Promise<HighlightCollectionResponse> {
  return apiRequest<HighlightCollectionResponse>(`/api/v1/highlights/${collectionId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function deleteHighlightCollection(collectionId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/highlights/${collectionId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function deleteHighlightArtifact(artifactId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/highlights/artifacts/${artifactId}`, {
    method: "DELETE",
    authenticated: true,
  });
}

export async function generateHighlightExport(
  collectionId: string,
  payloadOrFormat:
    | ExportFormat
    | (Omit<GenerateExportRequest, "audio_mode" | "ai_provider"> & {
        audio_mode?: AudioMode;
        ai_provider?: AIProvider;
      }),
): Promise<ExportArtifactResponse> {
  const raw =
    typeof payloadOrFormat === "string"
      ? { export_format: payloadOrFormat }
      : payloadOrFormat;
  const body: GenerateExportRequest = {
    audio_mode: "music_and_sfx",
    ai_provider: "auto",
    ...raw,
  };
  return apiRequest<ExportArtifactResponse>(`/api/v1/highlights/${collectionId}/exports`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(body),
  });
}

export async function autoCreateHighlightReel(
  tripId: string,
  payload: Partial<AutoReelRequest> = {},
): Promise<HighlightCollectionResponse> {
  const body: AutoReelRequest = {
    theme: "clean_editorial",
    platform: "instagram_reels",
    audio_mode: "music_and_sfx",
    ai_provider: "auto",
    ...payload,
  };
  return apiRequest<HighlightCollectionResponse>(`/api/v1/highlights/trips/${tripId}/auto-reel`, {
    method: "POST",
    authenticated: true,
    body: JSON.stringify(body),
  });
}

export async function getTripShareSettings(tripId: string): Promise<TripShareSettingsResponse> {
  return apiRequest<TripShareSettingsResponse>(`/api/v1/sharing/trips/${tripId}`, {
    authenticated: true,
    cache: "no-store",
  });
}

export async function updateTripShareSettings(
  tripId: string,
  payload: TripShareSettingsUpdateRequest,
): Promise<TripShareSettingsResponse> {
  return apiRequest<TripShareSettingsResponse>(`/api/v1/sharing/trips/${tripId}`, {
    method: "PATCH",
    authenticated: true,
    body: JSON.stringify(payload),
  });
}

export async function listPublicExploreTrips(limit = 24): Promise<PublicExploreTripCard[]> {
  return apiRequest<PublicExploreTripCard[]>(`/api/v1/sharing/explore?limit=${limit}`, {
    authenticated: false,
    cache: "no-store",
  });
}

export async function getPublicTripBySlug(slug: string): Promise<PublicTripBundleResponse> {
  return apiRequest<PublicTripBundleResponse>(
    `/api/v1/sharing/public/${encodeURIComponent(slug)}`,
    {
      authenticated: false,
      cache: "no-store",
    },
  );
}

export async function downloadPublicTripZip(
  slug: string,
  selectionOrFilter: string[] | SelectiveZipRequest,
): Promise<void> {
  const payload = Array.isArray(selectionOrFilter)
    ? { media_ids: selectionOrFilter, include_tagged: true }
    : selectionOrFilter;
  return streamZipDownload(`/api/v1/sharing/public/${encodeURIComponent(slug)}/download-zip`, payload);
}
