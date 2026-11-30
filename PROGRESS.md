# TripTale — Build Progress

## Phase 0 — Monorepo Foundation & Contract Pipeline
**Status**: Complete (Verified 2026-11-29)

### Deliverables Completed
- **Architecture Plan**: [`PLAN.md`](./PLAN.md) covering product boundaries, monorepo layout, domain-driven boundaries (`auth`, `trips`, `media`, `timeline`, `food`, `highlights`, `sharing`, `discovery`), PostgreSQL schema, and Phases 0–7.
- **Infrastructure**:
  - [`docker-compose.yml`](./docker-compose.yml): PostgreSQL 16 (`postgres:16-alpine`, persistent volume `triptale_pgdata`, `pg_isready` health check, host port `5433` via `POSTGRES_PORT` to avoid local `5432` conflicts).
  - Root [`.env.example`](./.env.example), backend [`backend/.env.example`](./backend/.env.example), frontend [`frontend/.env.example`](./frontend/.env.example), plus local `.env` / `.env.local` files and [`.gitignore`](./.gitignore).
- **Backend (`/backend`)**:
  - [`pyproject.toml`](./backend/pyproject.toml) managed via `uv` (Python 3.13, FastAPI, Async SQLAlchemy 2.0, `asyncpg`, Alembic, Pydantic v2, Argon2, PyJWT, Pillow, `pillow-heif`, `imagehash`, `boto3`, `pytest`, `ruff`).
  - Core modules: `config.py`, `database.py`, `security.py`, `storage.py` (`StorageBackend` ABC + `LocalStorageBackend` + `S3StorageBackend`), `jobs.py`, and `exceptions.py`.
  - Domain package scaffolding across all 8 domains mounted under `/api/v1` and `/health` / `/api/v1/health`.
- **Frontend (`/frontend`)**:
  - Next.js 15 App Router + TypeScript + Tailwind CSS v4 + Framer Motion (`motion-tokens.ts`, `MotionProvider.tsx`).
  - OpenAPI-to-TypeScript contract generator [`scripts/generate-api-types.mjs`](./frontend/scripts/generate-api-types.mjs).

---

## Phase 1 — Auth, Profiles, Trips & Group Roles
**Status**: Complete (Verified 2026-11-29)

### Deliverables Completed
- **Database Migration**: [`f8510bf089c8_phase1_auth_and_trips.py`](./backend/alembic/versions/f8510bf089c8_phase1_auth_and_trips.py) (`users`, `oauth_accounts`, `refresh_tokens`, `trips`, `trip_members`, `trip_invites`).
- **Backend**: `auth` domain (Argon2 + JWT rotation, Google OAuth provider abstraction, profile & WebP avatar upload) and `trips` domain (CRUD, archive/restore, RBAC `owner`/`contributor`/`viewer`, invites).
- **Frontend**: `/auth/login`, `/auth/register`, `/auth/google/callback`, `/profile`, `/trips`, `/trips/[tripId]`, `/invites/[code]`, `CreateTripModal`, `MembersInvitesDrawer`.

---

## Phase 2 — Media Upload, EXIF/HEIC Pipeline, Deduplication, Rescue Tray & Visual Cover Picker
**Status**: Complete (Verified 2026-11-29)

### Deliverables Completed
- **Database Migration**:
  - [`35a8bc39743a_phase2_media_items_and_variants.py`](./backend/alembic/versions/35a8bc39743a_phase2_media_items_and_variants.py): Creates `media_items` (video-ready `media_type`, `duration_seconds`, EXIF/GPS, SHA-256 + perceptual hash, `rescue_status`) and `media_variants` (`original`, `display`, `thumb`, extensible for future video variants).
- **Backend `media` Domain** ([`backend/app/domains/media`](./backend/app/domains/media)):
  - [`pipeline.py`](./backend/app/domains/media/pipeline.py): `Pillow` + `pillow-heif` photo decoder supporting JPG, PNG, WebP, and HEIC; EXIF orientation normalization; GPS & `DateTimeOriginal`/offset extraction with trip timezone fallback, null-byte/`NaN` sanitization, `bytes` GPS ref decoding, and truncated JPEG handling; `display` (1600px WebP) and `thumb` (480px WebP) generation while preserving `original`; 64-bit `imagehash` pHash; `rescue_status` classification (`placed`, `needs_location`, `needs_timestamp`, `needs_both`).
  - [`service.py`](./backend/app/domains/media/service.py) & [`router.py`](./backend/app/domains/media/router.py): Batch upload via `JobRunner` (`BackgroundTasks`, up to 50 MB/file), exact (`SHA-256`) and near-duplicate (`pHash`) detection with `keep`/`skip` resolution, single & batch EXIF Rescue Tray updates, bulk delete (`POST /api/v1/media/trips/{trip_id}/delete-batch`), streaming ZIP download (`POST /api/v1/media/trips/{trip_id}/download-zip`), Nominatim place search (`GET /api/v1/media/places/search`), `POST /api/v1/media/{media_id}/set-cover` visual cover setter, delete with automatic cover cleanup, and HMAC-signed variant serving (`GET /api/v1/media/{media_id}/variants/{variant_type}`).
  - Updated [`trips/schemas.py`](./backend/app/domains/trips/schemas.py) & [`trips/service.py`](./backend/app/domains/trips/service.py) with signed `cover_thumb_url` and `cover_display_url` fields.
- **Frontend Media & Visual Cover UI** ([`/frontend/src`](./frontend/src)):
  - [`src/lib/client-image-prep.ts`](./frontend/src/lib/client-image-prep.ts): Client-side **Data Saver Upload Mode** resizing/compressing large photos to WebP while preserving extracted JPEG EXIF timestamps and GPS (scanning past XMP APP1 segments up to 512 KB).
  - [`src/components/LocationPickerModal.tsx`](./frontend/src/components/LocationPickerModal.tsx): Interactive MapLibre GL JS map modal with place search, smooth `flyTo` easing, click-to-drop and draggable pin.
  - [`src/components/TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx): Drag-and-drop multi-photo upload, Data Saver toggle, background processing polling, Duplicate Review banner (`Keep Anyway` / `Remove`), multi-select checkboxes (`Select All` & `Shift+Click` range) + floating Bulk Action Bar (**Download ZIP**, **Set Location**, **Delete**), collapsible **EXIF Rescue Tray** with map picker + batch date assignment, responsive Photo Grid with **Set as Cover** action, and Photo Detail modal (`display` preview, caption/map-location/date editor, original download, delete).
  - Updated [`src/app/trips/[tripId]/page.tsx`](./frontend/src/app/trips/[tripId]/page.tsx) and [`src/app/trips/page.tsx`](./frontend/src/app/trips/page.tsx): Replaced the raw `Cover Media UUID` text input with a visual **Cover Photo Picker** thumbnail strip and rendered trip cover banners on both trip detail headers and dashboard cards.
- **Automated Tests**:
  - [`tests/test_media.py`](./backend/tests/test_media.py) covering EXIF GPS/timestamp extraction, null-byte/`bytes`-GPS/zero-rational edge cases, HEIC conversion, signed WebP variant delivery, exact + near-duplicate detection & decisions, Data Saver metadata fallback, batch Rescue Tray updates, bulk delete, streaming ZIP download, place search, cover selection & deletion cleanup, and contributor/viewer RBAC boundaries.

### Verification Results (Phase 0 + Phase 1 + Phase 2 Regression Gate)
| Check | Command | Result |
| :--- | :--- | :--- |
| Postgres Health | `docker compose ps` | **PASS** — `triptale-db` Up (healthy) on `0.0.0.0:5433->5432/tcp` |
| Alembic Migrations | `uv run alembic upgrade head && uv run alembic check` | **PASS** — Head `35a8bc39743a` applied, no drift |
| Backend Lint | `uv run ruff check .` | **PASS** — All checks passed |
| Full Pytest Suite | `uv run pytest -v` | **PASS** — 17 passed (`test_media.py`, `test_auth.py`, `test_trips.py`, `test_core.py`, `test_health.py`) |
| OpenAPI TS Sync | `npm run generate:types && npm run check:types-sync` | **PASS** — `src/types/api.generated.ts` generated and in sync |
| Frontend Typecheck | `npm run typecheck` (`tsc --noEmit`) | **PASS** — 0 errors |
| Frontend Lint | `npm run lint` (`eslint .`) | **PASS** — 0 errors, 0 warnings |
| Frontend Build | `npm run build` (`next build`) | **PASS** — All 9 App Router routes built cleanly |
| Live Smoke Test | `uvicorn` + `next start` | **PASS** — Verified `/api/v1/health`, register, create trip, upload JPEG with EXIF, async WebP processing, signed thumb fetch, `set-cover`, cleanup delete, and frontend HTTP 200; temporary servers shut down cleanly |

---

## Phase 3 — Smart Stop Clustering, Chapters, Album Mode & Unified Group Timeline
**Status**: Complete (Verified 2026-11-29)

### Deliverables Completed
- **Database Migration**:
  - [`79542f9198d6_phase3_timeline_chapters_and_stops.py`](./backend/alembic/versions/79542f9198d6_phase3_timeline_chapters_and_stops.py): Creates `chapters`, `stops` (raw + smoothed route coordinates, `is_manual_override`), and `stop_media` with cascading foreign keys and indexes.
- **Backend `timeline` Domain** ([`backend/app/domains/timeline`](./backend/app/domains/timeline)):
  - [`clustering.py`](./backend/app/domains/timeline/clustering.py): Haversine distance & time-gap stop clustering (`cluster_placed_points`) and GPS zig-zag/outlier route smoother (`smooth_route_coordinates`).
  - [`service.py`](./backend/app/domains/timeline/service.py) & [`router.py`](./backend/app/domains/timeline/router.py):
    - `GET /api/v1/timeline/trips/{trip_id}`: Unified group timeline merging all contributors' placed photos chronologically with `ContributorSummary` attribution.
    - `POST /api/v1/timeline/trips/{trip_id}/build`: Smart clustering with `preserve_manual` / `reset_all` modes and optional automatic Day-wise chapter grouping in `trip.default_timezone`.
    - Stop curation: `PATCH /stops/{stop_id}`, `POST /trips/{trip_id}/stops/merge`, `POST /stops/{stop_id}/split`, `POST /trips/{trip_id}/stops/reorder`.
    - Chapter management (`day`, `activity`, `custom`): `POST /chapters`, `PATCH /chapters/{id}`, `POST /chapters/reorder`, `DELETE /chapters/{id}`, `POST /chapters/auto-days`.
    - Strict domain isolation: reads placed media exclusively through [`MediaService.list_placed_media_for_timeline`](file:///home/beast_pc/Projects/TripTale/backend/app/domains/media/service.py) and `get_media_map_for_trip`.
- **Frontend Timeline & Album UI** ([`/frontend/src`](./frontend/src)):
  - [`src/components/TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx) & [`src/app/trips/[tripId]/page.tsx`](./frontend/src/app/trips/[tripId]/page.tsx):
    - Trip Workspace tabs: **Photos & Upload**, **Timeline**, and **Photo Album**, plus an animated **Timeline View / Photo Album** toggle.
    - Stop cards showing chapter badges, arrival/departure times in trip timezone, smoothed route coordinates, contributor attribution, inline rename/place edit, Up/Down reorder, multi-stop Merge, photo Split mode, and chapter assignment.
    - Chapter pills & creator (`day`, `activity` with tags, `custom`) + 1-click **Auto-Group Days** and **Cluster Stops**, plus Album Mode with chapter sections and photo lightbox.
- **Automated Tests**:
  - [`tests/test_timeline.py`](./backend/tests/test_timeline.py) covering unit clustering & GPS spike smoothing, multi-member unified timeline merging, day/activity chapters, merge/split/reorder persistence, and contributor/viewer RBAC checks.

### Verification Results (Phase 0–3 Regression Gate)
| Check | Command | Result |
| :--- | :--- | :--- |
| Postgres Health | `docker compose ps` | **PASS** — `triptale-db` Up (healthy) on `0.0.0.0:5433->5432/tcp` |
| Alembic Migrations | `uv run alembic upgrade head && uv run alembic check` | **PASS** — Head `79542f9198d6` applied, no drift |
| Backend Lint | `uv run ruff check .` | **PASS** — All checks passed |
| Full Pytest Suite | `uv run pytest -v` | **PASS** — 19 passed (`test_timeline.py`, `test_media.py`, `test_auth.py`, `test_trips.py`, `test_core.py`, `test_health.py`) |
| OpenAPI TS Sync | `npm run generate:types && npm run check:types-sync` | **PASS** — `src/types/api.generated.ts` generated and in sync |
| Frontend Typecheck | `npm run typecheck` (`tsc --noEmit`) | **PASS** — 0 errors |
| Frontend Lint | `npm run lint` (`eslint .`) | **PASS** — 0 errors, 0 warnings |
| Frontend Build | `npm run build` (`next build`) | **PASS** — All 9 App Router routes built cleanly |
| Live Smoke Test | `uvicorn` + `next start` | **PASS** — Verified `/api/v1/health`, upload 3 placed photos across 2 days, `POST /timeline/trips/{id}/build` -> 2 stops & 2 day chapters, clean teardown, and HTTP 200 across frontend routes |

### Post-Phase 3 UX Refinement — Human-Readable Place Names Everywhere (Verified 2026-11-29)
- **Reverse Geocoding & Auto `place_name` Resolution**:
  - [`backend/app/domains/media/service.py`](./backend/app/domains/media/service.py) & [`router.py`](./backend/app/domains/media/router.py): Added cached `NominatimPlaceGeocoder.reverse()` and authenticated `GET /api/v1/media/places/reverse`, automatically resolving human-readable place names (`exif_raw["place_name"]`) during EXIF processing, batch Rescue Tray updates, and single-photo edits.
  - [`backend/app/domains/timeline/service.py`](./backend/app/domains/timeline/service.py): Automatically populates `stop.place_name` (and default `Stop N` titles) during timeline clustering and stop coordinate edits.
- **Coordinate-Free UI**:
  - Updated [`LocationPickerModal.tsx`](./frontend/src/components/LocationPickerModal.tsx), [`TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx), and [`TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx) to resolve pins to place names on click/drag/open, replace all user-facing decimal coordinate strings with place names (`"Pinned Location"` fallback), and add **Pick Place on Map** inside timeline stop editing.
- **Verification**: Full backend `ruff check .`, `pytest -v` (**21 passed** including `test_reverse_geocode_and_auto_place_name` & `test_timeline_auto_populates_stop_place_names`), frontend `check:types-sync`, `tsc --noEmit`, `eslint .`, `next build`, and live smoke verification (`uvicorn` + `next start` with live reverse geocoding and timeline `place_name` resolution) all **PASS**.

---

## Phase 4 — Animated Journey Map (MapLibre GL JS)
**Status**: Complete (Verified 2026-11-29)

### Deliverables Completed
- **Schema Status**: Zero new migrations required — builds directly on `stops` (`smoothed_latitude`, `smoothed_longitude`, `place_name`), `chapters`, and `media_items` / `media_variants`. Verified clean via `uv run alembic check`.
- **Backend `timeline` Playback Endpoint** ([`backend/app/domains/timeline`](./backend/app/domains/timeline)):
  - Added typed GeoJSON and playback DTOs in [`schemas.py`](./backend/app/domains/timeline/schemas.py): `TripPlaybackResponse`, `PlaybackStopMarker`, `PlaybackMediaMarker`, `PlaybackBounds`, and RFC 7946 `PlaybackRouteFeatureCollection` (`LineString` route + `Point` stop anchors).
  - Implemented [`TimelineService.get_playback`](file:///home/beast_pc/Projects/TripTale/backend/app/domains/timeline/service.py) and `GET /api/v1/timeline/trips/{trip_id}/playback` (`operation_id="getTripPlayback"`) enforcing trip membership (`owner`/`contributor`/`viewer`).
- **Frontend Animated Journey Map & Bidirectional Sync** ([`/frontend/src`](./frontend/src)):
  - [`src/lib/map-geometry.ts`](./frontend/src/lib/map-geometry.ts): Extracted shared WebGL2 detection, Web Mercator projection math, style constants, and `interpolateRouteProgress` linear route interpolation (reused across `LocationPickerModal.tsx` and `JourneyPlaybackMap.tsx`).
  - [`src/components/JourneyPlaybackMap.tsx`](./frontend/src/components/JourneyPlaybackMap.tsx): SSR-safe MapLibre GL JS journey player (plus OSM slippy + SVG fallback when WebGL2 is unavailable) featuring `route-full` dashed corridor, 60fps `requestAnimationFrame` animated `route-progress` terracotta path and moving traveler head, `flyTo` camera easing aligned with `motion-tokens` (`prefers-reduced-motion` aware), clickable thumbnail waypoint markers, floating Framer Motion stop photo pop-up card with multi-moment navigation, **Fit Route**, **Expand/Compact** toggle, **Play/Pause**, **Previous/Next/Restart**, continuous route scrubber, and **1x / 2x / 4x** speed controls.
  - [`src/components/TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx) & [`src/app/trips/[tripId]/page.tsx`](./frontend/src/app/trips/[tripId]/page.tsx): Dynamically imported `JourneyPlaybackMap` (`ssr: false`) in a sticky split layout alongside Timeline stop cards (**Timeline & Map** tab), wired with bidirectional click-to-sync between map waypoint markers / playback progression and highlighted timeline stop cards + photo lightbox.
- **Automated Tests**:
  - [`tests/test_timeline.py`](./backend/tests/test_timeline.py): Added `test_trip_playback_geojson_and_permissions` verifying auth/RBAC boundaries, empty state, GeoJSON `LineString` + ordered `Point` features, signed thumbnail markers, resolved `place_name`, and route bounding box.

### Verification Results (Phase 0–4 Regression Gate)
| Check | Command | Result |
| :--- | :--- | :--- |
| Postgres Health | `docker compose ps` | **PASS** — `triptale-db` Up (healthy) on `0.0.0.0:5433->5432/tcp` |
| Alembic Migrations | `uv run alembic upgrade head && uv run alembic check` | **PASS** — Head `79542f9198d6` applied, no drift |
| Backend Lint | `uv run ruff check .` | **PASS** — All checks passed |
| Full Pytest Suite | `uv run pytest -v` | **PASS** — 22 passed (`test_timeline.py`, `test_media.py`, `test_auth.py`, `test_trips.py`, `test_core.py`, `test_health.py`) |
| OpenAPI TS Sync | `npm run generate:types && npm run check:types-sync` | **PASS** — `src/types/api.generated.ts` generated and in sync |
| Frontend Typecheck | `npm run typecheck` (`tsc --noEmit`) | **PASS** — 0 errors |
| Frontend Lint | `npm run lint` (`eslint .`) | **PASS** — 0 errors, 0 warnings |
| Frontend Build | `npm run build` (`next build`) | **PASS** — All 9 App Router routes built cleanly (`ssr: false` MapLibre dynamic load) |
| Live Smoke Test | `uvicorn` + `next start` | **PASS** — Verified `/api/v1/health`, `/`, `/trips`, `/maplibre-gl-worker.mjs` (`200`), 2-photo upload + timeline build, `GET /api/v1/timeline/trips/{id}/playback` (`LineString` + 2 stop markers + signed thumb `200`), clean trip deletion, and zero server errors |

---

## Phase 5 — People Tagging, Personal Stories, Selective Downloads & Food Log
**Status**: Complete (Verified 2026-11-30)

### Deliverables Completed
- **Database Migration**:
  - [`33a8e7bcfddd_phase5_people_tags_and_food_logs.py`](./backend/alembic/versions/33a8e7bcfddd_phase5_people_tags_and_food_logs.py): Creates `media_person_tags` (`media_items.id` FK cascade, optional `user_id` FK set null, `display_label`, `tagged_by`) and `food_logs` (`trip_id` FK cascade, `user_id` FK cascade, optional `stop_id` & `media_id` FKs set null, `dish_name`, `venue_name`, `category`, `rating`, `notes`, `eaten_at_utc`, coordinates/`place_name`, indexes).
- **Backend `media`, `timeline` & `food` Domains** ([`backend/app/domains`](./backend/app/domains)):
  - **People Tagging & Personal Story Lens**: Added `POST /api/v1/media/{media_id}/tags`, `DELETE /api/v1/media/{media_id}/tags/{tag_id}`, batch `person_tags` serialization on `MediaItemResponse`, and `story_user_id` filtering (`uploader_id == story_user_id` OR tagged in `media_person_tags`) across `GET /api/v1/media/trips/{trip_id}`, `GET /api/v1/timeline/trips/{trip_id}`, and `GET /api/v1/timeline/trips/{trip_id}/playback` (with smoothed route recomputed dynamically for filtered stops).
  - **Selective ZIP Streaming**: Extended `POST /api/v1/media/trips/{trip_id}/download-zip` (`media_ids`, `contributor_id`, `include_tagged`, `local_date`, `archive_label`) and added `POST /api/v1/timeline/trips/{trip_id}/download-zip` (`stop_id`, `chapter_id`, `story_user_id`, `media_ids`) streaming 256 KB ZIP chunks without whole-archive memory buffering.
  - **Food & Cuisine Log (`food` domain)**: Added [`models.py`](./backend/app/domains/food/models.py), [`schemas.py`](./backend/app/domains/food/schemas.py), [`service.py`](./backend/app/domains/food/service.py), [`dependencies.py`](./backend/app/domains/food/dependencies.py), and [`router.py`](./backend/app/domains/food/router.py) (`GET/POST /api/v1/food/trips/{trip_id}`, `PATCH/DELETE /api/v1/food/{food_id}`) with location/timestamp inheritance from linked stops or photos, Nominatim reverse geocoding for map-picked spots, and `owner`/`contributor` + author-or-owner RBAC. Cross-domain stop lookups use `TimelineService.get_stop_summary_map` / `assert_stop_in_trip` DTOs without violating domain isolation.
- **Frontend Phase 5 Experience** ([`/frontend/src`](./frontend/src)):
  - [`src/components/FoodLogWorkspace.tsx`](./frontend/src/components/FoodLogWorkspace.tsx): Dedicated **Food Log** workspace tab with category filters (`restaurant`, `street_food`, `cafe`, `snack`, `drink`, `other`), optional Timeline Stop & Photo linkers, LocationPickerModal map pinning, 1–5 star ratings, and inline edit/delete controls.
  - [`src/components/TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx): Added **People in this photo** tag manager (quick-tag trip members + custom names) inside Photo Detail modal, tag count badges, `story_user_id` gallery filtering, and **Download All / Story ZIP** export.
  - [`src/components/TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx): Wired `story_user_id` into timeline & animated JourneyPlaybackMap queries, added **Download Timeline / Chapter / Story ZIP** and **Download Stop ZIP** buttons, and surfaced linked food chips + an inline **+ Food** quick logger directly inside timeline Stop Cards.
  - [`src/app/trips/[tripId]/page.tsx`](./frontend/src/app/trips/[tripId]/page.tsx): Added the **Personal Story Lens** strip (`Everyone`, `My Story`, plus per-member filters) synced across Photos, Timeline & Map, and Photo Album, alongside the new **Food Log** tab.
- **Automated Tests**:
  - [`tests/test_phase5.py`](./backend/tests/test_phase5.py): Added `test_people_tags_personal_story_and_selective_zip` and `test_food_log_crud_linking_and_rbac`.

### Verification Results (Phase 0–5 Regression Gate)
| Check | Command | Result |
| :--- | :--- | :--- |
| Postgres Health | `docker compose ps` | **PASS** — `triptale-db` Up (healthy) on `0.0.0.0:5433->5432/tcp` |
| Alembic Migrations | `uv run alembic upgrade head && uv run alembic check` | **PASS** — Head `33a8e7bcfddd` applied, no drift |
| Backend Lint | `uv run ruff check .` | **PASS** — All checks passed |
| Full Pytest Suite | `uv run pytest -v` | **PASS** — 26 passed (`test_phase5.py`, `test_timeline.py`, `test_media.py`, `test_auth.py`, `test_trips.py`, `test_core.py`, `test_health.py`) |
| OpenAPI TS Sync | `npm run check:types-sync` | **PASS** — `src/types/api.generated.ts` matches live OpenAPI schema |
| Frontend Typecheck | `npx tsc --noEmit` | **PASS** — 0 errors |
| Frontend Lint | `npm run lint` (`eslint .`) | **PASS** — 0 errors, 0 warnings |
| Frontend Build | `npm run build` (`next build`) | **PASS** — All 9 App Router routes built cleanly |
| Live Smoke Test | `uvicorn` + `next start` | **PASS** — Verified `/api/v1/health`, `/`, `/trips`, `/maplibre-gl-worker.mjs` (`200`), 2-user registration + contributor invite, 2-photo EXIF/GPS upload, member people tag (`POST /media/{id}/tags`), timeline build (2 stops) -> `story_user_id` filtered timeline & playback (`1 stop`), linked Food Log `POST`/`PATCH`, filtered story ZIP stream (`arashiyama_1.jpg`), clean teardown, and zero tracebacks |

### Post-Phase 5 Intelligence & UX Upgrade — Local AI Face Clustering, Catmull-Rom Map Motion, Smart Search & Clubbing (Verified 2026-11-30)
- **Database Migration**: [`77ec54600d08_add_face_clusters_and_media_faces.py`](./backend/alembic/versions/77ec54600d08_add_face_clusters_and_media_faces.py) adding `face_clusters`, `media_faces`, and `media_items.faces_scanned`.
- **Local OpenCV AI Face Clustering ([`faces.py`](./backend/app/domains/media/faces.py))**: Integrated OpenCV Zoo YuNet + SFace neural models (cached locally under `storage_local/_models`, zero API keys required), generating 128-D L2-normalized embeddings, signed 160x160 WebP portrait crops (`GET /api/v1/media/faces/{face_id}/crop`), cosine similarity clustering (`POST /api/v1/media/trips/{trip_id}/analyze-faces`), naming/linking synced directly to `media_person_tags` (`PATCH /face-clusters/{cluster_id}`), and cluster merging (`POST /face-clusters/merge`).
- **Smooth Map Curves & Locked 60fps Motion**: Upgraded [`map-geometry.ts`](./frontend/src/lib/map-geometry.ts) to Centripetal Catmull-Rom splines and [`JourneyPlaybackMap.tsx`](./frontend/src/components/JourneyPlaybackMap.tsx) to unified single-VSync camera + spline + traveler dot interpolation.
- **Google Photos–Style Search & Grouping**: Upgraded [`TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx) with live full-text search across places, tagged/detected people, dates, captions, filenames, contributors, and food dishes, quick suggestion chips, grouping modes (**All Photos**, **Places**, **People**, **Days**, **Contributors**), and circular People & Faces tray.
- **Automated Tests**: Added [`tests/test_faces.py`](./backend/tests/test_faces.py).

---

## Phase 6 — Highlights Builder, Shareable Exports & Privacy / World Sharing
**Status**: Complete (Verified 2026-11-30)

### Deliverables Completed
- **Database Migration**:
  - [`8a04f70e165d_phase6_highlights_and_sharing.py`](./backend/alembic/versions/8a04f70e165d_phase6_highlights_and_sharing.py): Creates `highlight_collections`, `highlight_items`, `export_artifacts` (`highlights` domain), and `trip_share_settings` (`sharing` domain).
- **Backend `highlights` Domain** ([`backend/app/domains/highlights`](./backend/app/domains/highlights)):
  - [`renderer.py`](./backend/app/domains/highlights/renderer.py): Modular Pillow PNG/PDF export renderer supporting 3 editorial themes (`clean_editorial`, `warm_postcard`, `nostalgic_film`), scenic mini route traces, and 4 output formats: `story_9x16_png` (`1080x1920`), `summary_card_png` (`1600x1000`), `photo_frame_png` (`2400x3000`), and 300-DPI `photo_frame_pdf` (`2400x3000` PDF).
  - [`service.py`](./backend/app/domains/highlights/service.py) & [`router.py`](./backend/app/domains/highlights/router.py): Highlight collection CRUD (`GET/POST /api/v1/highlights/trips/{trip_id}`, `PATCH/DELETE /api/v1/highlights/{id}`), async `JobRunner` export rendering (`POST /api/v1/highlights/{id}/exports`), and HMAC-signed or authenticated download endpoint (`GET /api/v1/highlights/artifacts/{artifact_id}/download`).
- **Backend `sharing` Domain** ([`backend/app/domains/sharing`](./backend/app/domains/sharing)):
  - [`service.py`](./backend/app/domains/sharing/service.py) & [`router.py`](./backend/app/domains/sharing/router.py): Owner-restricted privacy policy (`private`, `group`, `public`), unique share slug validation/generation, `allow_downloads` gating, `GET /api/v1/sharing/trips/{trip_id}`, `PATCH /api/v1/sharing/trips/{trip_id}`, public directory `GET /api/v1/sharing/explore`, read-only story bundle `GET /api/v1/sharing/public/{slug}`, and download-gated `POST /api/v1/sharing/public/{slug}/download-zip`. Cross-domain reads go exclusively through `TripsService`, `MediaService`, `TimelineService`, `FoodService`, and `HighlightsService`.
- **Frontend Highlights, Explore & Public Share UI** ([`/frontend/src`](./frontend/src)):
  - [`src/components/HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx): Highlight reel builder, photo ordering & caption overrides, theme picker, background export polling, preview cards, and downloads inside the **Highlights & Print** trip tab.
  - [`src/components/SharePrivacyModal.tsx`](./frontend/src/components/SharePrivacyModal.tsx): Trip privacy visibility control, custom slug & OpenGraph metadata editor, download toggle, and 1-click link copy wired into [`src/app/trips/[tripId]/page.tsx`](./frontend/src/app/trips/%5BtripId%5D/page.tsx).
  - [`src/app/t/[slug]/page.tsx`](./frontend/src/app/t/%5Bslug%5D/page.tsx) & [`src/components/PublicTripStoryView.tsx`](./frontend/src/components/PublicTripStoryView.tsx): Server-rendered OpenGraph / Twitter metadata (`generateMetadata`) + read-only story page with interactive animated route map, highlights, stops, food memories, and conditional ZIP downloads.
  - [`src/app/explore/page.tsx`](./frontend/src/app/explore/page.tsx) & [`src/components/AppHeader.tsx`](./frontend/src/components/AppHeader.tsx): Public **Explore** feed and navigation link.
- **Automated Tests**:
  - [`tests/test_phase6.py`](./backend/tests/test_phase6.py): Added `test_highlight_collections_and_exports` (validating all PNG pixel dimensions + PDF binary headers + RBAC) and `test_sharing_privacy_acls_public_slug_and_explore` (validating `private`/`group`/`public` ACLs, slug uniqueness, Explore counts, redacted originals & `403` download gating).

### Verification Results (Phase 0–6 Regression Gate)
| Check | Command | Result |
| :--- | :--- | :--- |
| Postgres Health | `docker compose ps` | **PASS** — `triptale-db` Up (healthy) on `0.0.0.0:5433->5432/tcp` |
| Alembic Migrations | `uv run alembic upgrade head && uv run alembic check` | **PASS** — Head `8a04f70e165d` applied, no drift |
| Backend Lint | `uv run ruff check .` | **PASS** — All checks passed |
| Full Pytest Suite | `uv run pytest -v` | **PASS** — 30 passed (`test_phase6.py`, `test_faces.py`, `test_phase5.py`, `test_timeline.py`, `test_media.py`, `test_auth.py`, `test_trips.py`, `test_core.py`, `test_health.py`) |
| OpenAPI TS Sync | `npm run check:types-sync` | **PASS** — `src/types/api.generated.ts` matches live OpenAPI schema |
| Frontend Typecheck | `npx tsc --noEmit` | **PASS** — 0 errors |
| Frontend Lint | `npm run lint` (`eslint .`) | **PASS** — 0 errors, 0 warnings |
| Frontend Build | `npm run build` (`next build`) | **PASS** — All 11 App Router routes built cleanly (`/explore`, `/t/[slug]`, etc.) |
| Live Smoke Test | `uvicorn` + `next start` | **PASS** — Verified `/api/v1/health`, `/`, `/explore`, `/trips`, `/maplibre-gl-worker.mjs` (`200`), 2-photo upload + timeline build, highlight creation & live rendering of `story_9x16_png` (`%PNG`) + `photo_frame_pdf` (`%PDF`), public share slug publishing + Explore + public bundle `200`, clean trip teardown, and zero tracebacks |

### Post-Phase 6 Creative Studio, Photobook, World Sharing & Frosted UI Upgrade (Verified 2026-11-30)
- **Database Migration**: [`321f488cab5d_add_export_options_and_shared_media_ids.py`](./backend/alembic/versions/321f488cab5d_add_export_options_and_shared_media_ids.py) adding `export_artifacts.export_options` and `trip_share_settings.shared_media_ids`.
- **Platform-First AI Video Reel Engine ([`video_renderer.py`](./backend/app/domains/highlights/video_renderer.py))**: Generates H.264 + AAC `.mp4` reels tailored to **Instagram Reels (9:16)**, **TikTok (9:16)**, **YouTube Shorts (9:16)**, **YouTube Video (16:9)**, and **Feed Square (1:1)** via `imageio-ffmpeg` with smooth Ken Burns camera motion, crossfade transitions, translucent title & location overlays, and NumPy-synthesized stereo backing tracks (`warm_acoustic`, `upbeat_wanderlust`, `lofi_chill`, `cinematic_ambient`, or `none`).
- **Interactive Printable Coffee-Table Photobook (`photobook_pdf` & [`PrintablePhotobookView.tsx`](./frontend/src/components/PrintablePhotobookView.tsx))**: Replaced the basic album grid with realistic two-page open-book spreads (spine gutter shadow, cover/index spread, folio numbering, arrow-key page turning, browser `@media print`, and 300-DPI multi-page `photobook_pdf` binding).
- **Photo-Selective Share-to-World Flow ([`SharePrivacyModal.tsx`](./frontend/src/components/SharePrivacyModal.tsx) & [`sharing/service.py`](./backend/app/domains/sharing/service.py))**: Owners can click **Share → Share to World**, select specific photos or **Select All Photos**, and publish only curated photos/stops/highlights/ZIP entries to **World Stories** ([`/explore`](./frontend/src/app/explore/page.tsx) & [`/t/[slug]`](./frontend/src/app/t/%5Bslug%5D/page.tsx)).
- **Translucent Frosted Glass UI (`globals.css` & workspace views)**: Updated headers, segmented tabs, cards, search toolbar, and modals to rounded translucent frosted surfaces (`.glass-panel`, `.glass-pill`) with tighter spacing.
- **Verification**: Backend `alembic check` (`321f488cab5d`), `ruff check .`, `pytest -v` (**30 passed** including MP4 `ftyp`, multi-page `photobook_pdf`, and `shared_media_ids` ACL checks), frontend `check:types-sync`, `tsc --noEmit`, `eslint .`, `next build`, and live smoke verification (`social_reel_mp4` + `photobook_pdf` + selective World photo bundle) all **PASS**.

## Phase 7 — Pluggable Nearby Discovery & End-to-End Polish (Completed 2026-11-30)

### Deliverables Implemented
- **Decoupled Backend Discovery Domain (`backend/app/domains/discovery/`)**:
  - **Schema & Migration**: [`models.py`](./backend/app/domains/discovery/models.py) (`DiscoveryPreference`, `DiscoveryNotification`) and Alembic migration [`baaacf91381e_phase7_discovery_preferences_and_.py`](./backend/alembic/versions/baaacf91381e_phase7_discovery_preferences_and_.py).
  - **Pluggable Provider**: [`provider.py`](./backend/app/domains/discovery/provider.py) defines `NearbySpotCandidate`, `NearbyDiscoveryProvider` protocol, `haversine_km`, and `OverpassDiscoveryProvider` (OSM Overpass POI adapter).
  - **Service & Domain Isolation**: [`service.py`](./backend/app/domains/discovery/service.py) implements `DiscoveryService` reading trip summaries (`TripsService.get_trip_summaries_by_ids`) and visited stop coordinates (`TimelineService.get_stop_summary_map`) strictly via domain service DTOs with zero foreign ORM model imports, filtering out visited overlaps (`<120m` or matching names) and previously dismissed spots while enforcing opt-in `enabled` and `radius_km`.
  - **API & Wiring**: [`schemas.py`](./backend/app/domains/discovery/schemas.py), [`dependencies.py`](./backend/app/domains/discovery/dependencies.py), and [`router.py`](./backend/app/domains/discovery/router.py) expose `GET/PATCH /api/v1/discovery/preferences`, `GET /api/v1/discovery/notifications`, `POST /api/v1/discovery/trips/{trip_id}/scan`, `POST /api/v1/discovery/notifications/{id}/read`, `POST /api/v1/discovery/notifications/read-all`, and `DELETE /api/v1/discovery/notifications/{id}`.
- **Frontend Inbox & Trip Timeline Discovery Controls**:
  - Regenerated [`src/types/api.generated.ts`](./frontend/src/types/api.generated.ts) and added Phase 7 client functions in [`src/lib/api-client.ts`](./frontend/src/lib/api-client.ts).
  - Added [`DiscoveryInboxDrawer.tsx`](./frontend/src/components/DiscoveryInboxDrawer.tsx) and Bell unread badge trigger in [`AppHeader.tsx`](./frontend/src/components/AppHeader.tsx) with accessible dialog semantics, opt-in toggle, radius selector (`1`, `2.5`, `5`, `10` km), unread filter, mark-read, mark-all-read, and dismiss actions.
  - Added **Discover Nearby** scan action and dismissible nearby spots card tray inside [`TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx).
- **Automated Tests**:
  - [`tests/test_phase7.py`](./backend/tests/test_phase7.py): Added `test_discovery_module_does_not_import_foreign_domain_models` and `test_discovery_preferences_scan_filtering_and_inbox_lifecycle`.

### Verification Results (Full Phase 0–7 Gate)
| Check | Command | Result |
| :--- | :--- | :--- |
| Postgres Health | `docker compose ps` | **PASS** — `triptale-db` Up (healthy) on `0.0.0.0:5433->5432/tcp` |
| Alembic Migrations | `uv run alembic upgrade head && uv run alembic check` | **PASS** — Head `baaacf91381e` applied (`No new upgrade operations detected.`) |
| Backend Lint | `uv run ruff check .` | **PASS** — `All checks passed!` |
| Full Pytest Suite | `uv run pytest -v` | **PASS** — `32 passed in 19.91s` (`test_phase7.py` through `test_health.py`) |
| OpenAPI TS Sync | `npm run check:types-sync` | **PASS** — `OpenAPI TypeScript types are in sync.` |
| Frontend Typecheck | `npx tsc --noEmit` | **PASS** — 0 errors |
| Frontend Lint | `npm run lint` (`eslint .`) | **PASS** — 0 errors, 0 warnings |
| Frontend Build | `npm run build` (`next build`) | **PASS** — All 11 App Router routes built cleanly |
| Full E2E Smoke Test | `uvicorn` (`:18000`) + `next start` (`:13000`) | **PASS** — `FULL_E2E_PHASE_0_TO_7_OK` (exit code 0 across auth, upload, face scan, timeline/map playback, food log, MP4 reel + photobook PDF, World sharing, discovery opt-in/scan/inbox, teardown, and zero tracebacks) |

### Post-Phase 7 Feature Removal — Food & Bell/Discovery (Completed 2026-11-30)
- **Removed Backend Domains & Tables**: Deleted `backend/app/domains/food/`, `backend/app/domains/discovery/`, and `backend/tests/test_phase7.py`; unmounted `food_router` and `discovery_router` from [`main.py`](./backend/app/main.py); removed `food_logs` from [`sharing/schemas.py`](./backend/app/domains/sharing/schemas.py), [`sharing/dependencies.py`](./backend/app/domains/sharing/dependencies.py), and [`sharing/service.py`](./backend/app/domains/sharing/service.py); generated and applied Alembic migration [`b68e1365f78c_remove_food_and_discovery_tables.py`](./backend/alembic/versions/b68e1365f78c_remove_food_and_discovery_tables.py) dropping `food_logs`, `discovery_preferences`, and `discovery_notifications`.
- **Removed Frontend UI & Regenerated Contract**: Deleted `DiscoveryInboxDrawer.tsx` and `FoodLogWorkspace.tsx`; removed the Bell inbox trigger from [`AppHeader.tsx`](./frontend/src/components/AppHeader.tsx), the Food tab from [`trips/[tripId]/page.tsx`](./frontend/src/app/trips/%5BtripId%5D/page.tsx), nearby discovery & quick-add food UI from [`TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx), food search indexing from [`TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx), public dish memories from [`PublicTripStoryView.tsx`](./frontend/src/components/PublicTripStoryView.tsx), and food/discovery types & helpers from [`api-client.ts`](./frontend/src/lib/api-client.ts) + regenerated [`api.generated.ts`](./frontend/src/types/api.generated.ts).
- **Verification**: `alembic upgrade head && alembic check` (`b68e1365f78c`, no drift), `uv run ruff check .`, `uv run pytest -v` (**29 passed in 17.60s**), `npm run check:types-sync`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` all exited `0`.

### Post-Phase 7 AI Creative Overhaul & Atmospheric Print Book (Completed 2026-11-30)
- **Removed Standalone PDF Exports**: Removed `photobook_pdf` and `photo_frame_pdf` from [`highlights/schemas.py`](./backend/app/domains/highlights/schemas.py), [`highlights/renderer.py`](./backend/app/domains/highlights/renderer.py), [`highlights/service.py`](./backend/app/domains/highlights/service.py), [`PrintablePhotobookView.tsx`](./frontend/src/components/PrintablePhotobookView.tsx), and [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx).
- **Subject/Face-Aware Smart Framing ([`focal.py`](./backend/app/domains/highlights/focal.py))**: OpenCV Haar face + spectral gradient saliency focal anchoring plus mood palette extraction (`dominant_hex`, `accent_hex`) and blurred ambient stage fallback when portrait/landscape ratios diverge sharply.
- **Multi-Provider Vision AI Director ([`ai_director.py`](./backend/app/domains/highlights/ai_director.py))**: Compares/dispatches across `Gemini (gemini-3-flash-preview / 3.5-flash)`, `OpenRouter (nvidia/nemotron-3.5-super-vl:free / gemma-4-31b-it:free)`, and `Groq (qwen/qwen3.8-27b)` to script reel hooks, music queries, spoken voiceover lines, color grades, transitions, and editorial book prose.
- **Real Music, Beat-Sync & Voiceover Audio Engine ([`audio_engine.py`](./backend/app/domains/highlights/audio_engine.py) & [`video_renderer.py`](./backend/app/domains/highlights/video_renderer.py))**: Fetches real studio MP3 tracks & SFX from Freesound (`FREESOUND_API_KEY`) / Jamendo (`JAMENDO_CLIENT_ID`), detects spectral beat peaks in NumPy for beat-locked zoom pulses, whip-pan / zoom-punch / flash transitions & film LUT grading, and mixes `Gemini 3.8 Flash TTS` / `ElevenLabs` voiceover with automatic sidechain music ducking.
- **Atmospheric Print Book ([`PrintablePhotobookView.tsx`](./frontend/src/components/PrintablePhotobookView.tsx) & `GET/POST /api/v1/highlights/trips/{trip_id}/book-edition`)**: Replaced plain `#fcfaf5` boxes with 4 textured atmospheric paper palettes (`midnight_gallery`, `terracotta_atelier`, `sage_expedition`, `velvet_editorial`), dynamic photo-sampled color auras, aspect/focal-safe photo framing, alternating hero/duo magazine spreads, and 1-click AI Book Styling across Gemini / OpenRouter / Groq.
- **Verification**: `uv run ruff check .`, `uv run pytest -v` (**29 passed**), live AI benchmark (`Gemini`, `OpenRouter`, `Groq`, `Freesound`, `Gemini 3.8 Flash TTS` -> `MP4` + `Book Edition`), `npm run check:types-sync`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` all **PASS**.

### Post-Phase 7 AI Auto-Edit Upgrade, 1080p Engine & Music/SFX-Only Mode (Completed 2026-11-30)
- **Removed YouTube Options & Voiceover**: Removed `youtube_shorts` and `youtube_landscape` platforms (keeping `instagram_reels`, `tiktok`, and `square_feed`) and stripped all TTS voiceover synthesis/toggles cleanly across [`highlights/schemas.py`](./backend/app/domains/highlights/schemas.py), [`audio_engine.py`](./backend/app/domains/highlights/audio_engine.py), [`highlights/service.py`](./backend/app/domains/highlights/service.py), [`api-client.ts`](./frontend/src/lib/api-client.ts), and [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx). Added `audio_mode` (`music_and_sfx`, `music_only`, `sfx_only`).
- **AI Auto-Pick & Dramatic Sequencing (`POST /api/v1/highlights/trips/{trip_id}/auto-reel`)**: Added `select_and_sequence_best_photos` in [`ai_director.py`](./backend/app/domains/highlights/ai_director.py) + 1-click **AI Auto-Pick & Edit Reel** alongside **Manual Pick Photos** in [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx).
- **1080p 30fps Beat-Cut Short Edit Engine ([`video_renderer.py`](./backend/app/domains/highlights/video_renderer.py))**: Renders `1080x1920 @ 30fps` (or `1080x1080 @ 30fps`) edits with variable beat-snapped cut timing (`build_edit_timeline`), OpenCV `warpAffine` speed-ramped motion + gimbal micro-drift, split-panel montage beats, whip-blur / zoom-punch / flash transitions synced to Freesound whoosh/shutter SFX, 35mm grain, film LUTs, and automated OpenCV stream integrity verification (`_verify_mp4_integrity`).

### Post-Phase 7 Consistency Audit & 4-Agent AI Pipeline for Books, Cards & Frames (Completed 2026-11-30)
- **Database Cleanup & Startup Stale-Job Recovery**: Created and applied Alembic migration [`c9f2a1d84e10_cleanup_legacy_highlight_artifacts.py`](./backend/alembic/versions/c9f2a1d84e10_cleanup_legacy_highlight_artifacts.py) (`b68e1365f78c -> c9f2a1d84e10`) removing invalid legacy `photobook_pdf`/`photo_frame_pdf` rows, normalizing `youtube_shorts`/`youtube_landscape` platforms, and failing stale `queued`/`processing` artifacts that caused `Marathon` to throw schema validation errors while `Meghna` worked cleanly. Added defensive serialization normalization in [`highlights/service.py`](./backend/app/domains/highlights/service.py) and startup sweep in [`main.py`](./backend/app/main.py).
- **Global Frontend UI Consistency**: Unified `"Print Book"` naming and `.glass-panel`/`.glass-pill` toolbar styling in [`TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx) and [`trips/page.tsx`](./frontend/src/app/trips/page.tsx); removed legacy YouTube empty-state copy and surfaced AI provider & QA badges in [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx) and [`PrintablePhotobookView.tsx`](./frontend/src/components/PrintablePhotobookView.tsx); synced OpenAPI types in [`api.generated.ts`](./frontend/src/types/api.generated.ts).
- **4-Agent Collaborative AI Pipeline ([`multi_agent.py`](./backend/app/domains/highlights/multi_agent.py) + [`renderer.py`](./backend/app/domains/highlights/renderer.py))**: Implemented sequential Context/Curator → Design/Layout (with WCAG contrast verification) → Copywriting → Quality Assurance Critic (with targeted revision loop when `qa_score < 8` or `not approved`) across extensible `FORMAT_SPECS` (`book`, `summary_card`, `story_9x16_card`, `photo_frame`). Upgraded [`renderer.py`](./backend/app/domains/highlights/renderer.py) with `DirectedRenderContext`, atmospheric backdrops, beveled museum frame mats, and focal-safe photo fitting.
- **Verification**: `alembic upgrade head && alembic check` (`No new upgrade operations detected.`), `uv run ruff check .` (`All checks passed!`), `uv run pytest -v` (`29 passed in 263.10s`), live `Marathon` vs `Meghna` verification (`MULTI_AGENT_MARATHON_VERIFIED_OK`), `npm run check:types-sync`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` all exited `0`.

### Studio-Grade Media & Export Engine Upgrade (Completed 2026-11-30)
- **Runtime Blueprints Architecture ([`/backend/app/highlights/blueprints/`](./backend/app/highlights/blueprints/) + [`blueprint_loader.py`](./backend/app/domains/highlights/blueprint_loader.py))**: Created all 7 modular instruction blueprints (`00_theme_and_photo_enhancer.md` through `06_video_reel_and_audio.md`) loaded at runtime by `BlueprintLoader` into `multi_agent.py` and `ai_director.py`.
- **Dynamic 8-Theme Engine & Non-Destructive Photo Enhancer ([`themes.py`](./backend/app/domains/highlights/themes.py), [`photo_enhancer.py`](./backend/app/domains/highlights/photo_enhancer.py))**: Added 8 editorial themes (`cobalt_morning`, `warm_heritage`, `coastal_breeze`, `forest_mist`, `nocturne_neon`, `vintage_film`, `minimalist_gallery`, `scrapbook_postcard`) automatically selected from k-means/HSV photo color clusters + scene context (never defaulting vibrant blues to muddy brown), paired with Python auto-white-balance, exposure lift, vibrance/contrast/unsharp enhancement, and optional non-blocking HF super-resolution.
- **Real-Tile Map Engine ([`map_renderer.py`](./backend/app/domains/highlights/map_renderer.py))**: Replaced geometric box lines with real Web Mercator street tiles styled to theme (`positron`, `voyager`, `dark_matter`), public OSRM road snapping (`router.project-osrm.org`) with Catmull-Rom cubic splines, glowing route curves, numbered pins, and progressive animated map intro sequences for video reels.
- **Playwright High-DPI Static Renderer & Collector PDF ([`html_renderer.py`](./backend/app/domains/highlights/html_renderer.py), [`router.py`](./backend/app/domains/highlights/router.py))**: Switched **Trip Postcard** (`1600×1000`), **Wall Frame** (`2400×3000`), **Story Poster** (`1080×1920`), and **Collector Photobook PDF** (`GET /api/v1/highlights/trips/{trip_id}/book-pdf`) to Headless Chromium HTML/CSS rendering at 2× DPI with radial photo-aura gradients, paper grain textures, and strict word/sentence zero-truncation (`clean_copy_no_ellipsis`).
- **Smart Audio Mix & Full-Bleed Motion Video ([`audio_engine.py`](./backend/app/domains/highlights/audio_engine.py), [`video_renderer.py`](./backend/app/domains/highlights/video_renderer.py))**: Routed Jamendo instrumental music primary, Freesound + ElevenLabs Sound Effects API (`strictly no voiceover / zero TTS`), FFmpeg `loudnorm` + `-4dB` music ducking + fades, full-bleed Ken Burns motion (removing murky landscape borders), and animated map opener (`1080×1920@30fps`).
- **Frontend Studio & Photobook Integration ([`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx), [`PrintablePhotobookView.tsx`](./frontend/src/components/PrintablePhotobookView.tsx), [`api-client.ts`](./frontend/src/lib/api-client.ts))**: Exposed 8-theme selection, **Export Print PDF** download, and rotating `trio` / `duo` / `hero` spreads synced with [`api.generated.ts`](./frontend/src/types/api.generated.ts).
- **Verification**: `uv run ruff check .` (`All checks passed!`), `uv run pytest -v` (`34 passed`, including new `tests/test_studio_engine.py`), live 5-format end-to-end `Marathon` verification (`ALL_5_FORMATS_LIVE_VERIFIED_OK` with visual inspection of PNG/PDF/MP4), `npm run check:types-sync`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` all exited `0`.

## Phase 8 — Native Video Clip Upload, Streaming Playback & Mixed Photo/Video Studio Reels (Completed 2026-11-30)
- **Zero-Migration Video Pipeline ([`video_pipeline.py`](./backend/app/domains/media/video_pipeline.py))**: Leveraged the existing video-ready `media_items` & `media_variants` columns to ingest `.mp4`, `.mov`, `.m4v`, and `.webm` uploads (up to 200 MB), probe duration/timestamps/ISO-6709 GPS via bundled FFmpeg, extract crisp `display`/`thumb`/`poster` WebP frames + pHash via OpenCV, and transcode browser-friendly 720p H.264/AAC fast-start MP4 (`transcoded_720p`).
- **HTTP Range Streaming & Mixed Highlight Weaving ([`media/router.py`](./backend/app/domains/media/router.py), [`media/service.py`](./backend/app/domains/media/service.py), [`highlights/video_renderer.py`](./backend/app/domains/highlights/video_renderer.py))**: Added `206 Partial Content` byte-range serving for `<video>` scrubbing (`video_url`), propagated `media_type` / `duration_seconds` / `video_url` into [`timeline/schemas.py`](./backend/app/domains/timeline/schemas.py) (`PlaybackMediaMarker`), and upgraded `render_directed_reel_mp4` to weave live sampled frames from uploaded video clips cleanly alongside enhanced photos and animated route maps.
- **Frontend Mixed Gallery, Timeline & Story Players ([`TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx), [`TripTimelineView.tsx`](./frontend/src/components/TripTimelineView.tsx), [`PublicTripStoryView.tsx`](./frontend/src/components/PublicTripStoryView.tsx), [`client-image-prep.ts`](./frontend/src/lib/client-image-prep.ts))**: Updated upload dropzone for photos + video clips (skipping Data Saver canvas compression for video files), added duration badges on tiles, and embedded native HTML5 `<video controls playsInline>` playback across gallery detail modals, timeline lightboxes, and public World Stories.
- **Verification**: `uv run ruff check .` (`All checks passed!`), `uv run alembic check` (`No new upgrade operations detected.`), `uv run pytest -v` (`35 passed in 45.89s` including `test_phase8_video_media.py`), `npm run check:types-sync`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` all exited `0`.




### Post-Phase 8 Studio, Upload & People UX Fixes (Completed 2026-11-30)
- **Auto-Remove Duplicate Uploads ([`media/router.py`](./backend/app/domains/media/router.py), [`media/service.py`](./backend/app/domains/media/service.py), [`TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx))**: Added `auto_remove_duplicates` form flag (enabled by default in the upload workspace) + `removed_duplicate_count` response counter so exact SHA-256 and perceptual-hash near-duplicates are automatically skipped/cleaned up during ingestion without leaving cluttered hidden items.
- **Flicker-Free Studio Polling & Uninterrupted Playback ([`security.py`](./backend/app/core/security.py), [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx))**: Bucketed signed media/face/export expiration timestamps into 15-minute windows (`_stable_exp_timestamp`) and preserved unchanged `ready` artifact objects across `1800ms` background polls so playing `<video>` reels and images never reload or flicker while another asset generates.
- **Photo-Count Scaled Reels & Individual Artifact Deletion ([`ai_director.py`](./backend/app/domains/highlights/ai_director.py), [`video_renderer.py`](./backend/app/domains/highlights/video_renderer.py), [`highlights/router.py`](./backend/app/domains/highlights/router.py), [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx))**: Removed the fixed 8-clip cap in auto-reels so clip counts and pacing scale dynamically with gallery size (up to 18 AI-selected / 24 manual clips), and added `DELETE /api/v1/highlights/artifacts/{artifact_id}` + `DELETE /api/v1/highlights/trips/{trip_id}/book-edition` with delete controls on every card.
- **Full-Size Poster/Frame Viewing & 8-Theme Interactive Photobook ([`highlights/router.py`](./backend/app/domains/highlights/router.py), [`HighlightsWorkspace.tsx`](./frontend/src/components/HighlightsWorkspace.tsx), [`PrintablePhotobookView.tsx`](./frontend/src/components/PrintablePhotobookView.tsx))**: Added `inline=true` preview support, aspect-preserving print thumbnails with a full-screen lightbox modal, and upgraded the Photobook viewer to apply all 8 Studio Themes (`STUDIO_THEME_TOKENS`), embed the real-tile route map (`GET /trips/{trip_id}/book-map`), render `map_chapter` spreads, and support interactive **Preview PDF**.
- **Frequency-Sorted Scan Faces ([`media/service.py`](./backend/app/domains/media/service.py), [`TripMediaWorkspace.tsx`](./frontend/src/components/TripMediaWorkspace.tsx))**: Sorted face clusters by `-photo_count`, `-face_count`, and label so people appearing most frequently always appear first.
- **Verification**: `uv run ruff check .` (`All checks passed!`), `uv run alembic check` (`No new upgrade operations detected.`), `uv run pytest -v` (`37 passed in 56.25s`, including auto-dedup, face frequency sorting, inline preview, map, and deletion tests), `npm run check:types-sync`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` all exited `0`.
