# TripTale — Codebase Architecture & Deep-Dive Engineering Guide

TripTale is a collaborative travel memory, automated timeline reconstruction, animated route-playback, and studio-grade media export platform built as a decoupled **Next.js 15 (App Router + TypeScript)** frontend and **FastAPI (Python 3.13 + Async SQLAlchemy 2.0)** backend backed by **PostgreSQL 16**.

This guide documents the architecture, database schema, end-to-end execution flows, trade-offs, and scaling paths based strictly on the files and symbols present in this repository.

---

## 1. System Overview & Monorepo Architecture

```mermaid
flowchart TB
    subgraph Client["Browser / Next.js 15 Frontend (/frontend)"]
        UI["App Router Pages<br/>/trips, /trips/[tripId], /explore, /t/[slug]"]
        Prep["client-image-prep.ts<br/>Data Saver 1600px WebP + JPEG EXIF Hint"]
        MapUI["JourneyPlaybackMap.tsx + map-geometry.ts<br/>MapLibre GL JS + Catmull-Rom Splines<br/>+ SlippyPlaybackCanvas Fallback"]
        ClientAPI["lib/api-client.ts<br/>Typed via types/api.generated.ts"]
    end

    subgraph Backend["FastAPI Modular Monolith (/backend, Python 3.13)"]
        Main["app/main.py -> create_app()<br/>/api/v1/* Routers + CORS + Exception Handlers"]
        Domains["6 Domain Modules<br/>auth | trips | media | timeline | highlights | sharing"]
        Jobs["FastAPIJobRunner (core/jobs.py)<br/>In-process BackgroundTasks"]
        Storage["StorageBackend (core/storage.py)<br/>LocalStorageBackend <-> S3StorageBackend"]
        Blueprints["BlueprintLoader (blueprint_loader.py)<br/>backend/app/highlights/blueprints/*.md"]
    end

    subgraph MediaEngines["In-Container Media & Rendering Engines"]
        PIL["Pillow + pillow-heif + imagehash<br/>EXIF, HEIC, WebP Variants, pHash, Grade"]
        CV["OpenCV (headless)<br/>YuNet + SFace Clustering, Haar Focal Crop,<br/>WarpAffine Ken Burns Motion"]
        PW["Playwright Chromium (html_renderer.py)<br/>2x High-DPI PNG Cards, Posters, Frames"]
        FF["FFmpeg via imageio-ffmpeg<br/>720p Clip Transcode, Audio Ducking/Loudnorm,<br/>1080p MP4 Reel Encoding"]
    end

    subgraph Infra["Persistence & External Services"]
        PG[("PostgreSQL 16<br/>docker-compose.yml :5433")]
        Obj[("Local Disk /data/storage_local<br/>or S3 / Cloudflare R2")]
        AI["LLM Waterfall<br/>Gemini -> OpenRouter -> Groq"]
        Audio["Jamendo (Music) + Freesound /<br/>ElevenLabs Sound FX (No Voiceover)"]
        Geo["OSRM Routing + OSM Tiles +<br/>Nominatim & Photon Geocoders"]
        MB["OpenFreeMap Liberty Vector Style<br/>tiles.openfreemap.org"]
    end

    UI --> Prep --> ClientAPI
    UI --> MapUI
    MapUI -->|Vector Tiles| MB
    ClientAPI -->|REST JSON / Multipart / Range Bytes / ZIP Stream| Main
    Main --> Domains
    Domains --> Jobs
    Domains -->|asyncpg| PG
    Domains --> Storage --> Obj
    Jobs --> PIL & CV & PW & FF
    Domains --> Blueprints
    Domains -->|Vision/JSON + Critic Audit| AI
    Domains -->|Instrumental + SFX| Audio
    Domains -->|Road Splines + Reverse/Search| Geo
```

### Why a Decoupled Monorepo + OpenAPI-to-TypeScript Contract?

Instead of embedding Python server-side templates or merging backend logic into Next.js API routes, TripTale separates `/frontend` and `/backend` inside one repository:

1. **Runtime Specialization**: Next.js 15 + React 19 handles interactive WebGL2 MapLibre playback, drag-and-drop client prep, Framer Motion animations, and SSR metadata (`/t/[slug]/page.tsx`), while Python 3.13 + FastAPI owns CPU/native-binary workloads (`opencv-python-headless`, `playwright`, `imageio-ffmpeg`, `pillow-heif`, `imagehash`). Keeping them cleanly split also supports deploying `/frontend` on Vercel while hosting `/backend` on a persistent Docker runtime (`backend/Dockerfile`, `render.yaml`, `backend/railway.toml`).
2. **Automated End-to-End Type Safety**: [`frontend/scripts/generate-api-types.mjs`](frontend/scripts/generate-api-types.mjs) inspects `app.openapi()` directly from `backend/app/main.py` (via `uv run python`) or `OPENAPI_URL` and generates [`frontend/src/types/api.generated.ts`](frontend/src/types/api.generated.ts) using `openapi-typescript`. Every request/response type in [`frontend/src/lib/api-client.ts`](frontend/src/lib/api-client.ts) aliases `components["schemas"][...]`. Running `npm run check:types-sync` in CI/dev fails with exit code `1` whenever a Pydantic schema in `backend/` drifts from `api.generated.ts`, eliminating silent JSON shape mismatches at build time.

---

## 2. Backend Architecture & Domain-Driven Design ("The Why")

### Active Domains Inventory

Every domain mounted in [`backend/app/main.py`](backend/app/main.py) (`REGISTERED_DOMAINS` + `api_v1`) lives under `backend/app/domains/`:

| Domain | Prefix (`/api/v1/...`) | Primary Responsibilities |
| :--- | :--- | :--- |
| **`auth`** | `/auth` | Registration, Argon2id password login, rotating SHA-256 refresh tokens with replay revocation, JWT bearer auth, user profile & avatar WebP upload. *(Note: `OAuthAccount` model & `HttpGoogleOAuthProvider` remain dormant in `service.py`; Google routes & UI were removed.)* |
| **`trips`** | `/trips` | Trip CRUD, archive/restore, owner/contributor/viewer RBAC (`assert_trip_member`), member role updates, invite link creation/acceptance/revocation. |
| **`media`** | `/media` | Batch upload, client metadata hints, EXIF/HEIC parsing, SHA-256 & perceptual hash dedup, WebP `thumb`/`display` variants, native video 720p transcode + HTTP `206` Range streaming, Rescue Tray, OpenCV YuNet/SFace clustering, person tags, Nominatim/Photon geocoding, selective ZIP streaming. |
| **`timeline`** | `/timeline` | Spatial-temporal stop clustering, spike/jitter route smoothing, day/activity chapters, stop merge/split/reorder, `story_user_id` personal timeline cuts, MapLibre GeoJSON playback payloads, stop-scoped ZIP streaming. |
| **`highlights`** | `/highlights` | Highlight collections, `BlueprintLoader`, dynamic 8-theme selection, 4-agent LLM pipeline (Curator → Designer → Copywriter → Critic), Playwright 2x PNG rendering (`summary_card_png`, `story_9x16_png`, `photo_frame_png`), 1080p FFmpeg MP4 reels (`social_reel_mp4`) with Jamendo music + Freesound/ElevenLabs SFX. |
| **`sharing`** | `/sharing` | Per-trip privacy visibility (`private` / `group` / `public`), custom slug validation, `shared_media_ids` allow-lists, download locks (`allow_downloads`), public `/explore` directory, public story bundle + filtered public ZIP downloads. |

> **Schema History Note:** Earlier phases created `food_logs` (`33a8e7bcfddd`) and `discovery_preferences` / `discovery_notifications` (`baaacf91381e`), which were cleanly dropped in migration `b68e1365f78c_remove_food_and_discovery_tables.py`. Likewise, user-facing Photobook UI, PDF endpoints (`book-edition`, `book-pdf`, `book-map`), and legacy `photobook_pdf`/`photo_frame_pdf` DB rows (`c9f2a1d84e10`) have been removed, leaving only internal unused photobook specs (`05_editorial_photobook.md`, `"book"` in `multi_agent.py` `FORMAT_SPECS`, and `direct_photobook_edition` in `ai_director.py`) unused by any router.

### Layer Responsibilities (Example: `backend/app/domains/media/`)

Every domain follows a strict 5-file boundary:

1. **`router.py`** (HTTP Transport Only): Defines FastAPI routes, extracts query/form/path parameters (`UploadFile`, `Request`, `Annotated[UserProfile, Depends(get_current_user)]`), maps streams (`StreamingResponse`) and HTTP status codes (`201`, `202`, `204`, `206`), and delegates immediately to the domain service. Example: `upload_trip_media()` in `backend/app/domains/media/router.py` parses `client_metadata_json` via Pydantic `TypeAdapter` and passes straight to `MediaService.upload_batch()`.
2. **`service.py`** (Business Logic & Orchestration): Owns RBAC enforcement (`await self.trips_service.assert_trip_member(...)`), database transactions, external API calls, storage operations, and background job scheduling. Example: `MediaService` in `backend/app/domains/media/service.py` enforces `MAX_BATCH_FILES = 60`, SHA-256 duplicate checks, variant creation, reverse geocoding, and `process_media_item_job()` queuing.
3. **`models.py`** (SQLAlchemy ORM Persistence): Defines PostgreSQL tables using `UUIDPrimaryKeyMixin`, `TimestampMixin`, and `Base` from `backend/app/core/database.py`. ORM models never contain HTTP logic or business validations.
4. **`schemas.py`** (Pydantic v2 DTOs & Contracts): Defines strict API input/output validation (`MediaUploadBatchResponse`, `SelectiveZipRequest.validate_selection_or_filter`, `MediaItemResponse`, etc.). These schemas drive OpenAPI generation directly.
5. **`dependencies.py`** (DI Wiring & Test Seams): Wires `AsyncSession` (`get_db`), `StorageBackend` (`get_storage`), and cross-domain read/write services (e.g., `get_media_service()` injects `TripsService`, `AuthService`, and `PlaceGeocoder`). FastAPI's `app.dependency_overrides` lets tests swap `get_face_engine`, `get_place_geocoder`, or `get_storage` cleanly without monkeypatching service internals.

### Why Business Logic Lives in `service.py` & How Domains Stay Decoupled

- **Zero Direct Cross-Domain ORM Coupling**: Notice `TimelineService` (`backend/app/domains/timeline/service.py`) never queries `MediaItem` or runs raw `StorageBackend` reads on media keys directly—it asks `MediaService` via explicit cross-domain methods (`list_placed_media_for_timeline()`, `get_media_map_for_trip()`, `reverse_geocode()`). Similarly, `AuthService.get_users_by_ids()` exposes a read-only `UserSummary` directory lookup, and `SharingService` composes `TripsService`, `MediaService`, `TimelineService`, and `HighlightsService` outputs.
- **Pluggable Processing Modules**: Heavy algorithmic helpers sit beside `service.py` inside each domain (`pipeline.py`, `video_pipeline.py`, `faces.py` in `media/`; `clustering.py` in `timeline/`; `multi_agent.py`, `ai_director.py`, `themes.py`, `photo_enhancer.py`, `map_renderer.py`, `html_renderer.py`, `audio_engine.py`, `video_renderer.py` in `highlights/`), making it straightforward to add a new media type or output format inside a domain without touching HTTP routers or unrelated domains.

---

## 3. Database Schema, Migrations & Indexing

### Core Tables, Foreign Keys, Cascades & Indexes

All tables share `NAMING_CONVENTION` in `backend/app/core/database.py` (`pk_`, `fk_`, `ix_`, `uq_`, `ck_`) and UUID primary keys (`uuid4`).

```mermaid
erDiagram
    users ||--o{ oauth_accounts : "CASCADE"
    users ||--o{ refresh_tokens : "CASCADE"
    users ||--o{ trips : "owner_id CASCADE"
    trips ||--o{ trip_members : "CASCADE"
    users ||--o{ trip_members : "CASCADE"
    trips ||--o{ trip_invites : "CASCADE"
    trips ||--o| trip_share_settings : "CASCADE (unique)"
    trips ||--o{ media_items : "CASCADE"
    media_items ||--o{ media_items : "duplicate_of_id SET NULL"
    media_items ||--o{ media_variants : "CASCADE (unique media+type)"
    media_items ||--o{ media_person_tags : "CASCADE"
    trips ||--o{ face_clusters : "CASCADE"
    face_clusters ||--o{ media_faces : "SET NULL"
    media_items ||--o{ media_faces : "CASCADE"
    trips ||--o{ chapters : "CASCADE"
    trips ||--o{ stops : "CASCADE"
    chapters ||--o{ stops : "SET NULL"
    stops ||--o{ stop_media : "CASCADE"
    media_items ||--o{ stop_media : "CASCADE"
    trips ||--o{ highlight_collections : "CASCADE"
    highlight_collections ||--o{ highlight_items : "CASCADE"
    media_items ||--o{ highlight_items : "CASCADE"
    stops ||--o{ highlight_items : "SET NULL"
    highlight_collections ||--o{ export_artifacts : "CASCADE"
```

#### Key Indexing & Constraints per Domain

- **`auth` (`backend/app/domains/auth/models.py`)**:
  - `users`: unique index `ix_users_email` on `email` (`String(320)`); nullable `password_hash` (allows OAuth accounts without local passwords).
  - `oauth_accounts`: `uq_oauth_accounts_provider_subject` on `(provider, provider_subject)`; `ix_oauth_accounts_user_id`.
  - `refresh_tokens`: unique `ix_refresh_tokens_token_hash` on `token_hash` (SHA-256 hex digest, `String(64)`); `ix_refresh_tokens_user_id`; `revoked_at` enables token rotation & replay detection.
- **`trips` (`backend/app/domains/trips/models.py`)**:
  - `trips`: `ix_trips_owner_id`, `ix_trips_status` (`active` / `archived`). Note `cover_media_id` is stored intentionally without a hard DB FK so cover assignment avoids circular FK dependency during trip/media deletion.
  - `trip_members`: `uq_trip_members_trip_user` on `(trip_id, user_id)`, plus `ix_trip_members_trip_id`, `ix_trip_members_user_id`.
  - `trip_invites`: unique `ix_trip_invites_code`, `ix_trip_invites_trip_id`.
- **`media` (`backend/app/domains/media/models.py`)**:
  - `media_items`: indexed on `trip_id`, `uploader_id`, `processing_status`, `rescue_status`, `sha256_hash`, `perceptual_hash`, `captured_at_utc`. Stores `width`, `height`, `duration_seconds`, `captured_tz_offset_minutes`, `exif_raw` (`JSONB` on Postgres), `latitude`/`longitude` (`Double(53)`), `is_hidden`, `faces_scanned`.
  - `media_variants`: `uq_media_variants_media_type` on `(media_id, variant_type)` (`original`, `display`, `thumb`, `poster`, `transcoded_720p`) and `ix_media_variants_media_id`.
  - `media_person_tags`: `ix_media_person_tags_media_id`, `ix_media_person_tags_user_id` (`ondelete="SET NULL"`).
  - `face_clusters` & `media_faces`: indexed on `trip_id`, `media_id`, `cluster_id` (`ondelete="SET NULL"`), `user_id` (`ondelete="SET NULL"`); `media_faces.embedding` uses `JSON().with_variant(JSONB(), "postgresql")` to hold 128-D SFace vectors cleanly.
- **`timeline` (`backend/app/domains/timeline/models.py`)**:
  - `chapters`: `ix_chapters_trip_id`, `chapter_type` (`day` / `activity` / `custom`), `sort_order`.
  - `stops`: `ix_stops_trip_id`, `ix_stops_chapter_id` (`ondelete="SET NULL"`), `ix_stops_arrived_at`, dual raw (`latitude`, `longitude`) & smoothed (`smoothed_latitude`, `smoothed_longitude`) coordinates, `is_manual_override`.
  - `stop_media`: ordered join table (`uq_stop_media_stop_media` on `(stop_id, media_id)`) instead of a single `stop_id` column on `media_items`, keeping `media` independent of `timeline` stop layouts.
- **`highlights` & `sharing` (`highlights/models.py`, `sharing/models.py`)**:
  - `highlight_collections`, `highlight_items` (`stop_id` `SET NULL`, `media_id` `CASCADE`), `export_artifacts` (indexed on `collection_id` & `status`, `export_options` `JSONB` for AI metadata/music/SFX attribution).
  - `trip_share_settings`: unique `ix_trip_share_settings_trip_id`, indexed `visibility`, unique `ix_trip_share_settings_share_slug`, `shared_media_ids` (`JSONB` selective-share allow-list).

### Why Async SQLAlchemy 2.0 (`asyncpg`) + Alembic?

- **Non-blocking I/O Concurrency**: Async SQLAlchemy 2.0 with `asyncpg` lets a single FastAPI worker overlap PostgreSQL queries cleanly alongside network I/O (`httpx` calls to Nominatim/Photon, OSRM, OpenRouter, Gemini, Groq, Jamendo, Freesound, ElevenLabs) and `asyncio.to_thread()` file/media tasks. Setting `expire_on_commit=False` in `async_session_factory` (`backend/app/core/database.py`) prevents synchronous implicit lazy-loads on detached ORM instances after `commit()`.
- **Future-Proofing Built Into Schema Design**: Notice `media_items` already carried `media_type` (`String(16)`) and `duration_seconds` (`Float`) in migration `35a8bc39743a` *long before* native video upload/transcode (`transcoded_720p`, `poster`) was implemented in Phase 8—meaning Phase 8 shipped with **zero database migrations**. Similarly, `JSON().with_variant(JSONB(), "postgresql")` columns (`exif_raw`, `embedding`, `export_options`, `shared_media_ids`) allow adding structured fields (like `studio_theme_id`, `qa_score`, `music_source`, `clip_count`) without schema rewrites.

### Migration Chain (`backend/alembic/versions/`)

`0001_baseline` → `f8510bf089c8` (`users`, `oauth_accounts`, `refresh_tokens`, `trips`, `trip_invites`, `trip_members`) → `35a8bc39743a` (`media_items`, `media_variants`) → `79542f9198d6` (`chapters`, `stops`, `stop_media`) → `33a8e7bcfddd` (`media_person_tags`, `food_logs`) → `77ec54600d08` (`face_clusters`, `media_faces`, `media_items.faces_scanned`) → `8a04f70e165d` (`highlight_collections`, `highlight_items`, `export_artifacts`, `trip_share_settings`) → `321f488cab5d` (`export_options`, `shared_media_ids`) → `baaacf91381e` (`discovery_*`) → `b68e1365f78c` (drop `food_logs` & `discovery_*`) → `c9f2a1d84e10` (clean up legacy highlight rows & stale jobs).

---

## 4. Step-by-Step Code Walkthroughs

### Flow 1: Auth, Roles & Privacy Enforcement

1. **Login / Session Issuance**: User submits `/auth/login` (`frontend/src/app/auth/login/page.tsx`) → `AuthProvider.login()` (`frontend/src/components/AuthProvider.tsx`) calls `loginUser()` (`frontend/src/lib/api-client.ts`) → `POST /api/v1/auth/login` (`backend/app/domains/auth/router.py`) → `AuthService.login()` normalizes email (`_normalize_email()`), checks Argon2id hash via `verify_password()` (`core/security.py`), ensures `user.is_active`, and runs `AuthService._issue_session()`.
2. **Dual Token Rotation & Replay Protection**: `_issue_session()` generates a `30`-minute HS256 access JWT (`create_access_token`) and a `14`-day refresh JWT (`create_refresh_token` with random `jti`), storing only the **SHA-256 hex digest** (`_hash_token()`) in `refresh_tokens`. On `POST /api/v1/auth/refresh`, `apiRequest()` in `api-client.ts` deduplicates concurrent `401` refresh attempts via a single `refreshPromise`. If an already-revoked token is replayed (`stored.revoked_at is not None`), `AuthService.refresh_session()` immediately revokes **all** active `RefreshToken` rows for that user and raises `UnauthorizedError`.
3. **RBAC Guard on Protected Routes**: Authenticated handlers depend on `get_current_user()` (`auth/dependencies.py`), which validates the Bearer JWT (`type == "access"`) and fetches the active `UserProfile`. Every trip-scoped service method then calls `TripsService.assert_trip_member(trip_id, user_id, allowed_roles=...)` (`backend/app/domains/trips/service.py`):
   - **Owner-only** (`allowed_roles={"owner"}`): trip edit/archive/delete, invite create/revoke, member role changes, sharing privacy settings (`SharingService.update_settings`).
   - **Editor (`{"owner", "contributor"}`)**: uploads, EXIF rescue, face scan/merge/rename, timeline edits/rebuilds, highlight collection & export mutations (`HighlightsService.delete_artifact`, `generate_export`, `auto_create_and_render_reel`).
   - **Viewer (`allowed_roles=None`)**: any trip member can view timelines, playback, and downloads.
4. **Public Visibility & `shared_media_ids` Enforcement**: `SharingService.update_settings()` sets `visibility` (`private` | `group` | `public`), `allow_downloads`, `shared_media_ids`, and auto-generates `share_slug`. Unauthenticated endpoints (`GET /api/v1/sharing/explore`, `GET /api/v1/sharing/public/{slug}`, `POST /api/v1/sharing/public/{slug}/download-zip`) call `_resolve_public_trip(slug)` requiring `visibility == "public"` and an active trip. When `shared_media_ids` is set, `SharingService.get_public_trip_bundle()` filters `media`, `timeline.stops`, `playback.stops`, and `highlights` down to allowed UUIDs (dropping emptied stops/collections). When `allow_downloads=False`, `original_url` is blanked (`""`) and `prepare_public_zip_stream()` raises `ForbiddenError`.

### Flow 2: Multi-Photo Upload, Video Ingestion, Dedup & EXIF Rescue

1. **Client-Side Data Saver Compression & EXIF Hinting**: Dropping files in `TripMediaWorkspace.tsx` triggers `processAndUploadFiles()` → `preparePhotoForUpload(file, dataSaver)` (`frontend/src/lib/client-image-prep.ts`):
   - Videos (`.mp4`, `.mov`, `.m4v`, `.webm`), HEIC/HEIF images, and files `<= 350 KiB` pass through untouched.
   - Larger JPEGs/PNGs have `extractJpegExifHint()` parse the first `512 KiB` for IFD0/ExifIFD timestamps, timezone offset (`0x9011`), and GPS DMS tags *before* `<canvas>` strips metadata, then downscale to max `1600px` WebP at quality `0.82` when smaller than the original file.
   - `uploadTripMedia(tripId, preparedFiles, { clientMetadata, autoRemoveDuplicates: true })` posts multipart `FormData` to `POST /api/v1/media/trips/{trip_id}/upload`.
2. **Ingestion & Exact SHA-256 Deduplication**: `MediaService.upload_batch()` enforces `MAX_BATCH_FILES = 60` (`50 MiB` photo cap, `200 MiB` video cap), computes `sha256_hex`, and checks against non-hidden trip items + earlier items in the same batch. Because the workspace sends `autoRemoveDuplicates: true` (and `keepDuplicates` omitted), exact duplicates are skipped and tallied in `removed_duplicate_count` without creating clutter rows. Accepted originals are saved via `StorageBackend.save_bytes()` (`trips/{trip_id}/media/{media_id}/original{ext}`), inserted as `processing_status="pending"`, and queued via `job_runner.enqueue(process_media_item_job, ...)`.
3. **Background Image/Video Pipeline**:
   - **Photos (`backend/app/domains/media/pipeline.py` → `extract_exif_and_process_photo()`)**: Registers `pillow_heif.register_heif_opener()`, parses EXIF datetime + offset (localizing naive timestamps using `trip.default_timezone` → UTC), falls back to `client_hint`, EXIF-transposes via `ImageOps.exif_transpose()`, computes 64-bit `imagehash.phash()`, and writes LANCZOS WebP variants (`display` ≤ `1600px` q=84, `thumb` ≤ `480px` q=78).
   - **Videos (`backend/app/domains/media/video_pipeline.py` → `extract_metadata_and_process_video()`)**: Probes duration, `creation_time`, and ISO-6709 GPS via bundled FFmpeg, seeks OpenCV `VideoCapture` to the 25% frame for `phash` + WebP `display`/`thumb`/`poster` variants, and transcodes browser-safe H.264/AAC fast-start 720p MP4 (`transcoded_720p`). Served cleanly via `GET /api/v1/media/{media_id}/variants/{variant_type}` with `206 Partial Content` byte-range streaming (`Content-Range`, `Accept-Ranges: bytes`).
   - **Perceptual Near-Duplicate Removal & Reverse Geocoding**: `process_media_item_job()` checks `is_near_duplicate_phash()` (Hamming distance `<= PHASH_NEAR_DUPLICATE_THRESHOLD = 5`); with `auto_remove_duplicates=True`, near-duplicates delete the `MediaItem` and its stored variants cleanly. Placed coordinates reverse-geocode through `NominatimPlaceGeocoder.reverse()` (cached by 3-decimal coordinate grid, preferring English `name:en` / `int_name`).
4. **EXIF-Missing Rescue Tray & Faces**: `compute_rescue_status()` classifies each item as `"placed"`, `"needs_location"`, `"needs_timestamp"`, or `"needs_both"`. The UI polls every `800ms` until `processing_status === "ready"` and renders any non-`"placed"` items in the Rescue Tray, where users batch-patch GPS/timestamps via `LocationPickerModal` + `POST /api/v1/media/trips/{trip_id}/rescue/batch` (`MediaService.batch_rescue()`). Meanwhile, `POST /api/v1/media/trips/{trip_id}/analyze-faces` runs `OpenCVFaceEngine` (YuNet `face_detection_yunet_2023mar.onnx` + SFace 128-D embeddings, cosine threshold `0.40`), sorting returned `face_clusters` by `photo_count DESC, face_count DESC`.

### Flow 3: Timeline, Smart Stop Clustering & Personal Story Filtering

1. **Clustering & Route Smoothing**: `TimelineService.build_timeline()` (`backend/app/domains/timeline/service.py`) fetches `"placed"` media via `MediaService.list_placed_media_for_timeline()`, preserves `is_manual_override=True` stops when `rebuild_mode == "preserve_manual"`, and groups remaining photos with `cluster_placed_points()` (`backend/app/domains/timeline/clustering.py`). Points are sorted by `captured_at_utc` and joined to the active `StopCluster` when `time_gap <= max_time_gap_minutes * 60` (default `120` min) **and** Haversine distance to the running arithmetic centroid is `<= max_distance_meters` (default `350.0` m). Next, `_recompute_smoothed_route()` runs `smooth_route_coordinates()`, which dampens single-point GPS spikes (`d_prev > 2000m`, `d_next > 2000m`, `d_span < 0.35*(d_prev+d_next)`) 65% toward neighbors' midpoint and smooths walking jitter (`< 1500m`) with `[0.2, 0.6, 0.2]` weights.
2. **Place Naming & Day Chapters**: Clusters inherit member `place_name` tags or query `NominatimPlaceGeocoder.reverse()`. `_auto_assign_day_chapters()` groups non-custom stops by calendar date in `trip.default_timezone` (`ZoneInfo`), generating `"Day N · Mon DD"` chapters ordered cleanly before custom/activity chapters.
3. **Group Editing & Personal Story Cuts**: Editors merge stops (`merge_stops()`), split photos into a new stop (`split_stop()`), or drag-reorder (`reorder_stops()`), each marking `is_manual_override = True` and recomputing geometry + smoothed route. Passing `?story_user_id=<UUID>` to `GET /api/v1/timeline/trips/{trip_id}` or `/playback` filters media to items uploaded by OR person-tagged with that user, drops stops left with `0` items, and dynamically re-runs `smooth_route_coordinates()` in memory across the user's visited stops.

### Flow 4: Animated Journey Map Playback

1. **Playback API Contract**: `GET /api/v1/timeline/trips/{trip_id}/playback` (`TripPlaybackResponse`) returns smoothed `stops` (each carrying ordered `markers: PlaybackMediaMarker[]`), `bounds`, and a `FeatureCollection` (`route_geojson`: `LineString` over smoothed stops + `Point` features per stop).
2. **Spline Corridor & MapLibre Layers**: [`frontend/src/components/JourneyPlaybackMap.tsx`](frontend/src/components/JourneyPlaybackMap.tsx) dynamically imports `maplibre-gl`, initializes `MAPLIBRE_VECTOR_STYLE` (`https://tiles.openfreemap.org/styles/liberty`), and calls `enforceEnglishMapLabels()` (`frontend/src/lib/map-geometry.ts`) on `styledata`/`load` to rewrite map symbol layers to `["coalesce", ["get", "name:en"], ["get", "name:latin"], ["get", "name"]]`. `buildCurvedCorridor()` samples 28 points per leg using an $\alpha = 0.5$ centripetal Catmull-Rom spline (`evalCentripetalCatmullRom()`), driving `"route-full"` (dashed), `"route-progress"` (glow + solid line), and `"travel-head"` (ring + dot) GeoJSON sources.
3. **VSync Animation & Showcase Sync**: `frames` expands every stop's photo/video moments (`PlaybackFrame[]`). During playback, a `requestAnimationFrame` loop advances continuous progress at `BASE_STEPS_PER_SECOND = 0.34 * speed` (`1x | 2x | 4x`), splits each step via `computeGlideAndDwell()` (`GLIDE_RATIO = 0.56` with `easeInOutCubic()`), calls `interpolateRouteProgress()` and updates `route-progress` / `travel-head` + `map.jumpTo()` synchronously with a mid-leg scenic altitude pull-out (`-sin(pi * localT) * pullOut`), while throttling React UI state to `~20fps` (`48ms`). Pin/card interactions call `glideToFrame()` for smooth ease-in-out camera glides and sync bidirectionally with [`TripTimelineView.tsx`](frontend/src/components/TripTimelineView.tsx) via `activeStopId` + `stopFocusTick`. Environments without WebGL2 seamlessly render `SlippyPlaybackCanvas` using OSM tiles (`tile.openstreetmap.org`) + SVG splines.

### Flow 5: Studio-Grade Highlights, Multi-Agent Static Exports & 1080p Reels

1. **Runtime Blueprint Loading**: `get_blueprint_loader()` (`backend/app/domains/highlights/blueprint_loader.py`) discovers `.md` instruction specs in `backend/app/highlights/blueprints/` (`00_theme_and_photo_enhancer.md`, `01_map_renderer.md`, `02_trip_postcard.md`, `03_wall_frame.md`, `04_story_poster.md`, `06_video_reel_and_audio.md`) and injects format-scoped instructions into prompts without code edits.
2. **Dynamic Themes, Photo Enhancement & Route Maps**:
   - `extract_collection_palette()` (`themes.py`) runs mini k-means (`k=4`) and HSV saturation/luminance profiling across collection photos; `select_dynamic_theme()` chooses from 8 themes (`cobalt_morning`, `warm_heritage`, `coastal_breeze`, `forest_mist`, `nocturne_neon`, `vintage_film`, `minimalist_gallery`, `scrapbook_postcard`) using scene hints + color ratios instead of defaulting to brown.
   - `enhance_photo_bytes()` (`photo_enhancer.py`) applies Gray-World white-balance blend, dark gamma recovery, theme tinting, `+10%` contrast/vibrance, unsharp mask, and optional `maybe_upscale_with_hf()` (`caidas/swin2SR-classical-sr-x2-64` for sub-900px photos).
   - `render_route_map_png()` (`map_renderer.py`) resolves consecutive legs `<= 450 km` via public **OSRM** (`router.project-osrm.org`) with `catmull_rom_spline()` fallback, grades cached `tile.openstreetmap.org` tiles (`dark_matter`, `positron`, `voyager`), and draws a glowing route + numbered markers (or topographic fallback offline).
3. **4-Agent Multi-LLM Pipeline + Critic Revision Loop**: For static formats (`summary_card_png`, `story_9x16_png`, `photo_frame_png`), `run_collaborative_pipeline()` (`multi_agent.py`) runs sequentially across fallback waterfalls (**Gemini → OpenRouter → Groq**):
   - **Curator Agent**: vision-ranks hero/collage photos + focal boxes.
   - **Designer Agent**: picks theme, layout variant, and enforces WCAG AA contrast `>= 4.5:1`.
   - **Copywriter Agent**: writes zero-truncation headlines/notes clamped cleanly on sentence/word boundaries by `clean_copy_no_ellipsis()`.
   - **Critic Agent**: checks banned clichés, `"..."`, overflow budgets, contrast, and runs a cross-model QA audit—triggering a targeted 1-pass Designer → Copywriter → Critic revision when `not approved`.
4. **Playwright 2x High-DPI Static Rendering**: `render_static_export_playwright()` (`html_renderer.py`) injects radial color-aura gradients, SVG noise grain, Web Fonts, `.no-clip`, and blurred letterbox containers, launching headless Chromium at `device_scale_factor=2` to capture **Postcards** (`1600×1000`), **Story Posters** (`1080×1920`), and **Gallery Wall Frames** (`2400×3000`).
5. **1080p Beat-Cut Video Reels & Audio Mix**: `POST /api/v1/highlights/trips/{trip_id}/auto-reel` calls `select_and_sequence_best_photos()` (`ai_director.py`), dynamically scaling selected clips up to `18` AI-picked (`24` manual) clips (`pace_scale` adapts to clip count). `build_edit_timeline()` (`video_renderer.py`) snaps cut points to `detect_music_beats()` peaks (`+-0.34s`). `render_directed_reel_mp4()` combines a `render_animated_map_frames()` route opener, `1.24x` overscanned full-bleed OpenCV `warpAffine` speed-ramped photo motion, live sampled frames from uploaded video clips (`_decode_sampled_video_frames`), whip/punch/flash transitions, and 35mm grain into raw `rgb24` piped into FFmpeg (`libx264`, `-crf 18`, `yuv420p`) mixed by `finalize_music_sfx_mix()` (`audio_engine.py`) with **Jamendo instrumental music**, **Freesound/ElevenLabs non-vocal SFX**, `-4 dB` transition ducking, and `loudnorm=I=-16:TP=-1.5:LRA=11` (**strictly zero voiceover/TTS**).

---

## 5. Key Engineering Decisions & Trade-Offs

| Decision | What Was Built | Why This Choice | Alternatives Rejected |
| :--- | :--- | :--- | :--- |
| **In-Process Jobs Behind an Interface** | `JobRunner` Protocol + `FastAPIJobRunner` (`core/jobs.py`) calling `BackgroundTasks`. | Zero-broker local/single-container deployment (no Redis/Celery worker needed on Day 1) while isolating job signatures cleanly. | Deploying Celery/Redis immediately (adds operational moving parts early); note: requires a persistent server/container, making serverless hosts unsuitable. |
| **StorageBackend Adapter** | Abstract `StorageBackend` (`core/storage.py`) with `LocalStorageBackend` and `S3StorageBackend` + HMAC signed URLs (`core/security.py`). | Instant zero-config local volume dev (`./storage_local`) and seamless switch via `STORAGE_BACKEND=s3` to S3/Cloudflare R2 without changing domain code. | Storing blobs directly in PostgreSQL BYTEA or hardcoding `Path` calls in domains. |
| **Dual Hashing (SHA-256 + pHash)** | Byte-level `sha256_hash` checked at upload; 64-bit `perceptual_hash` checked post-EXIF-transpose (`PHASH_NEAR_DUPLICATE_THRESHOLD = 5`). | Catches both exact copies immediately and re-compressed/cropped phone duplicates (e.g., WhatsApp vs camera roll) with optional `auto_remove_duplicates`. | Filename matching (breaks on renamed files) or SHA-256 only (misses re-encoded duplicates). |
| **Playwright HTML/CSS Rendering vs. Pillow** | Headless Chromium at `2x` DPI (`html_renderer.py`) for PNG cards/posters/frames (`renderer.py` retains `RenderPhotoEntry` + legacy helper). | CSS Grid, Web Fonts, fractional `object-fit` framing, SVG grain, and radial gradients yield magazine-grade layout polish cleanly. | Drawing complex multi-card typography & shadows imperatively in Pillow pixel coordinates. |
| **OSRM + Splines + Graded OSM Tiles** | Public OSRM road geometries `<= 450km` + `catmull_rom_spline()` + cached OSM tiles (`map_renderer.py`), plus client Catmull-Rom MapLibre playback. | Produces smooth organic routes on real geography with zero API-key cost and graceful offline topographic fallback. | Straight point-to-point polylines on blank boxes, or paid Google Maps Static/Directions APIs. |
| **External `.md` Blueprints** | Runtime `BlueprintLoader` reading `backend/app/highlights/blueprints/*.md`. | Prompt structure, copy limits, and visual hierarchy can be tuned and tested independently of Python orchestration code. | Hardcoding multi-hundred-line prompt strings inside Python functions. |
| **Motion Tokens & 15-Min Bucketed Signed URLs** | Centralized `motion-tokens.ts` + WebP variants + `_stable_exp_timestamp(bucket_seconds=900)` + identity-preserving poll merges in `HighlightsWorkspace.tsx`. | Keeps animations 60fps with reduced-motion accessibility, prevents browser `<video>`/`<img>` reloads during polling, and maximizes image cache hits. | Ad-hoc inline animation durations, per-second fluctuating signed URLs, or full-res unresized camera JPEG rendering. |

---

## 6. Frontend Architecture & State Management

### App Router Pages & Global Providers (`/frontend/src/`)

- **Root Shell (`app/layout.tsx`)**: Loads `Plus_Jakarta_Sans` (`--font-sans`), `Newsreader` (`--font-display`), and `Geist_Mono` (`--font-mono`), wrapping children in `<MotionProvider>` (`MotionConfig reducedMotion="user"`) and `<AuthProvider>` (`AuthContext`: `user`, JWT storage in `localStorage` under `triptale_auth_tokens`, auto token refresh).
- **Routes**:
  - `/` (`app/page.tsx`): Landing overview + `/health` probe.
  - `/auth/login`, `/auth/register`, `/profile`: Email/password session forms & avatar/profile management.
  - `/trips` (`app/trips/page.tsx`) & `/invites/[code]` (`app/invites/[code]/page.tsx`): Trip dashboard (create/active/archived filter) & invite redemption.
  - `/trips/[tripId]` (`app/trips/[tripId]/page.tsx`): Main workspace switching across 3 tabs—**Photos** (`TripMediaWorkspace`), **Timeline & Map** (`TripTimelineView` + dynamic `JourneyPlaybackMap` wrapped with `retryDynamicImport` in `lib/chunk-retry.ts` to auto-recover from dev `ChunkLoadError`s), and **AI Reels & Print** (`HighlightsWorkspace`)—paired with `MembersInvitesDrawer`, `SharePrivacyModal`, and trip-wide **Personal Story Lens** (`storyUserId`).
  - `/explore` & `/t/[slug]` (`app/explore/page.tsx`, `app/t/[slug]/page.tsx`): Public story directory and SSR OpenGraph trip story viewer (`PublicTripStoryView`).

### Key Client Patterns

- **Flicker-Free Highlights Polling (`HighlightsWorkspace.tsx`)**: Polls `listTripHighlights(tripId)` every `1800ms` while any artifact is `queued`/`processing`, but reuses existing `prevArt` object references whenever `status === "ready"` and `updated_at` / `error_message` are unchanged so `<video>` reels keep playing uninterrupted while sibling exports finish.
- **Selective ZIP Downloads (`api-client.ts`)**: `streamZipDownload()` sends `POST` JSON payloads (`SelectiveZipRequest` or `TimelineDownloadZipRequest` with auth Bearer token or public slug) to FastAPI's `StreamingResponse`, receives the zipped `Blob` (`ZIP_STORED`, `256 KiB` server buffer chunks), triggers browser download via `URL.createObjectURL()`, and revokes the object URL cleanly.
- **Bidirectional Map ↔ Timeline Sync**: `TripTimelineView` and `JourneyPlaybackMap` synchronize via `activeStopId` and `stopFocusTick` (with `prevExternalStopRef` guards to prevent ping-pong loops).

---

## 7. Testing, Verification & Future Scaling Path

### Automated Test & Verification Suite

- **Backend (`backend/tests/`, 11 modules + `conftest.py` using isolated `triptale_test` Postgres DB, `APP_ENV=test`, per-test `TRUNCATE ... CASCADE`, `tmp_path` storage, and offline geocoder stub)**:
  - `test_health.py` & `test_core.py`: Health contracts, Argon2id, JWT rotation, storage traversal guard, `FastAPIJobRunner`, DB URL & CORS env normalization.
  - `test_auth.py` & `test_trips.py`: Register/login/refresh replay/logout, avatar WebP upload, trip CRUD/archive/invites/RBAC.
  - `test_media.py`, `test_faces.py`, `test_phase8_video_media.py`: Upload, EXIF/HEIC, Data Saver hints, Rescue Tray, exact & pHash near-dedup (`auto_remove_duplicates`), Nominatim/Photon parsing, face YuNet/SFace clustering & frequency sort, streaming ZIPs, MP4 upload, 720p transcode, HTTP `206` Range byte streaming.
  - `test_timeline.py` & `test_phase5.py`: Clustering, route smoothing, day chapters, stop merge/split/reorder, `story_user_id` cuts, GeoJSON playback.
  - `test_phase6.py` & `test_studio_engine.py`: Multi-agent 4-format pipeline, Playwright PNG pixel sizes (`1080×1920`, `1600×1000`, `2400×3000`), `qa_score >= 8`, zero-ellipsis clamping, 1080p MP4 verification, zero voiceover check, per-artifact deletion, sharing ACLs, public Explore & selective ZIPs.
- **Frontend & Build Verification**:
  - `npm run check:types-sync` (`node scripts/generate-api-types.mjs --check`), `npm run lint` (`eslint .`), `npx tsc --noEmit`, `npm run build` (`next build`), and `docker build` validation on [`backend/Dockerfile`](backend/Dockerfile) + [`docker-compose.prod.yml`](docker-compose.prod.yml).

### Concrete Scaling Upgrade Paths

Every scaling bottleneck in TripTale already has an explicit architectural seam ready to swap without rewriting domain logic:

| Scaling Bottleneck | Current Implementation | Exact Upgrade Plug-In Seam |
| :--- | :--- | :--- |
| **Long Video / Playwright Renders Blocking Web Workers** | `FastAPIJobRunner` (`backend/app/core/jobs.py`) queues jobs onto `FastAPI` `BackgroundTasks` in the API process. | Keep `JobRunner.enqueue(fn, ...)` signature; swap `get_job_runner` in `core/jobs.py` to enqueue onto **ARQ + Redis** or **Celery**, running dedicated worker containers from the same `backend/Dockerfile` image. *(Notice job functions like `process_media_item_job` and `render_export_job` already open fresh `async_session_factory()` DB sessions independently of request lifecycle!)* |
| **Multi-Instance Media Storage** | `STORAGE_BACKEND=local` (`LocalStorageBackend` in `/data/storage_local`). | Switch env vars (`STORAGE_BACKEND=s3`, `S3_BUCKET_NAME`, `S3_ENDPOINT_URL`, credentials) to activate the already-implemented `S3StorageBackend` (`core/storage.py`) against **Cloudflare R2** or **AWS S3**. |
| **Signed Media Bandwidth Through FastAPI** | `GET /api/v1/media/{id}/variants/{type}` and `/highlights/artifacts/{id}/download` stream bytes from storage through FastAPI. | Update `build_signed_media_url` / `build_signed_export_url` (`core/security.py`) or `S3StorageBackend` to emit CloudFront/Cloudflare R2 presigned CDN URLs directly so edge POPs serve images/videos without touching Python workers. |
| **In-Memory Caching (`Nominatim`, Map Tiles, Face Models)** | `NominatimPlaceGeocoder._reverse_cache` (per-process dict), `_map_cache` & `_models` (on `storage_local_dir`). | Back `_reverse_cache` with **Redis** (`redis.asyncio`) keyed by 3-decimal `(lat, lon)`, bake YuNet/SFace `.onnx` models into the Docker image layer, and move `_map_cache` to Redis or shared R2 cache. |
| **Postgres Connection Scaling & Face Search** | Direct `asyncpg` engine per container; linear cosine similarity in Python (`analyze_trip_faces`). | Place **PgBouncer** (`pool_mode=transaction`) in front of Postgres, and migrate `media_faces.embedding` from `JSONB` to **pgvector** (`vector(128)`) with an HNSW/IVFFlat index for cross-trip people search at scale. |
