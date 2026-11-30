# TripTale — Architecture & Phased Build Plan

## 1. Product Vision & Scope Boundaries

**TripTale** is a web application for travelers to relive their trips, capture nostalgia, and turn travel memories into interactive visual stories—clean, emotional, smoothly animated, and effortless to share.

### In Scope (v1)
1. Multi-photo upload (JPG, PNG, WebP, auto-converted HEIC) with optional client-side **Data Saver Upload Mode**, EXIF GPS/timestamp extraction, and chronological timeline generation.
2. Flexible segmentation (**Day-wise**, **Activity-wise**, or custom chapters) plus a clean **Photo Album** view toggle.
3. Animated Journey Map (MapLibre GL JS) with smooth camera easing, animated route drawing, photo pop-ups at stops/moments, playback controls, and bidirectional map/timeline sync.
4. Group trips with unified timeline/map merging, exact (SHA-256) and near-duplicate (perceptual hash) detection, and **Selective Downloads** (individual or streamed ZIP).
5. **Personal Stories** filtering a group trip to photos uploaded by or tagged with the viewer.
6. **Highlights & Shareable Exports** (9:16 Social Stories, Trip Summary Cards, Printable Photo Frame PNG/PDF layouts).
7. **Food & Cuisine Log** linked to stops and photos.
8. **Privacy & World Sharing** (`private`, `group`, `public`), shareable slugs, OpenGraph previews, and a public Explore feed.
9. Foundational necessities: Auth & profiles, trip lifecycle & roles (`owner`, `contributor`, `viewer`), **EXIF-Missing Rescue Tray** & timezone normalization, **Smart Stop Clustering & Route Smoothing**, multi-variant WebP pipeline (originals preserved), and lightweight people tagging.
10. Pluggable **Nearby Discovery Notifications** module (Phase 7).

### Strictly Out of Scope
- Trip planning (itineraries, flights, trains, hotels, pricing, EV charging).
- Stats dashboards (distance/km, elevation, duration counters, country/state counters).
- Gamification (points, badges, leaderboards, achievements).

---

## 2. Monorepo & Infrastructure Architecture

```
TripTale/
├── docker-compose.yml          # PostgreSQL 16 (named volume + healthcheck)
├── .env.example / .env         # Root Compose & shared local configuration
├── .gitignore
├── PLAN.md
├── PROGRESS.md
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py              # Async SQLAlchemy migration runner
│   │   └── versions/
│   ├── app/
│   │   ├── main.py             # FastAPI factory, lifespan, CORS, domain routers
│   │   ├── core/
│   │   │   ├── config.py       # pydantic-settings configuration
│   │   │   ├── database.py     # AsyncEngine, async_sessionmaker, Base, get_db
│   │   │   ├── security.py     # Argon2 hashing, JWT encode/decode helpers
│   │   │   ├── storage.py      # StorageBackend ABC + LocalFilesystem + S3-compatible
│   │   │   ├── jobs.py         # JobRunner interface + FastAPI BackgroundTasks impl
│   │   │   └── exceptions.py   # Domain exception hierarchy + HTTP handlers
│   │   └── domains/
│   │       ├── auth/           # router, service, models, schemas, dependencies
│   │       ├── trips/          # router, service, models, schemas, dependencies
│   │       ├── media/          # router, service, models, schemas, dependencies
│   │       ├── timeline/       # router, service, models, schemas, dependencies
│   │       ├── food/           # router, service, models, schemas, dependencies
│   │       ├── highlights/     # router, service, models, schemas, dependencies
│   │       ├── sharing/        # router, service, models, schemas, dependencies
│   │       └── discovery/      # router, service, models, schemas, dependencies
│   └── tests/
│       ├── conftest.py
│       └── test_health.py
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── next.config.ts
    ├── scripts/
    │   └── generate-api-types.mjs  # Generates src/types/api.generated.ts from FastAPI OpenAPI
    └── src/
        ├── app/                    # Next.js App Router pages
        ├── components/             # Reusable UI & motion primitives
        ├── lib/
        │   ├── motion-tokens.ts    # Centralized Framer Motion spring/easing/reduced-motion config
        │   └── api-client.ts       # Typed fetch wrapper
        └── types/
            └── api.generated.ts    # Generated from backend OpenAPI schema
```

### Infrastructure & Adapters
- **Database**: PostgreSQL 16 via Docker Compose (`postgres:16-alpine`), persistent volume `triptale_pgdata`, health check via `pg_isready`. Host port defaults to `5433` (configurable via `POSTGRES_PORT`) to avoid collisions with local Postgres instances on `5432`.
- **StorageBackend**:
  - `LocalStorageBackend`: stores files under `STORAGE_LOCAL_DIR` and serves/streams securely via backend endpoints.
  - `S3StorageBackend`: `boto3`/`aioboto3`-compatible adapter (Cloudflare R2, MinIO, AWS S3) configured via endpoint URL, bucket, access key, and secret key.
- **Background Jobs**:
  - `JobRunner` protocol (`enqueue(fn, *args, **kwargs)`) backed by FastAPI `BackgroundTasks` in v1, swappable to ARQ/Celery without touching domain code.

---

## 3. Domain-Driven Module Boundaries

Every feature lives in `backend/app/domains/<domain>/` with five standard files:
- `models.py` — SQLAlchemy 2.0 ORM models owned exclusively by that domain.
- `schemas.py` — Pydantic v2 request/response DTOs.
- `service.py` — Business logic and cross-domain service interfaces.
- `dependencies.py` — FastAPI dependency providers (auth guards, trip role guards, service factories).
- `router.py` — Thin HTTP handlers delegating exclusively to `service.py`.

### Cross-Domain Communication Rules
1. **No foreign table queries**: Domain A never imports Domain B's SQLAlchemy `models.py` to execute direct queries.
2. **Service-to-service contracts**: Domain A calls an explicit method or read-only DTO query on Domain B's `service.py` (injected via FastAPI dependencies or service composition).
3. **Database foreign keys**: Foreign keys reference `table.id` strings/UUIDs cleanly at the SQL schema level while keeping ORM relationships scoped inside their owning domain (or read via service DTOs).
4. **Pluggable Discovery**: `discovery` observes visited stop coordinates through `timeline`/`trips` service interfaces and stores its own suggestions/notifications cleanly; removing `discovery` leaves all other domains unaffected.

### Domain Ownership Map
| Domain | Responsibilities | Owned Tables |
| :--- | :--- | :--- |
| `auth` | Registration, Argon2 password login, JWT access/refresh tokens, Google OAuth/OIDC, user profile & avatar | `users`, `refresh_tokens`, `oauth_accounts` |
| `trips` | Trip CRUD, lifecycle (`active`/`archived`), cover media reference, membership roles (`owner`/`contributor`/`viewer`), invite links/codes | `trips`, `trip_members`, `trip_invites` |
| `media` | Upload pipeline, HEIC→WebP/JPEG conversion, EXIF extraction (GPS, captured_at, timezone offset), SHA-256 + pHash dedup, multi-variant storage (`original`, `display`, `thumb`), rescue tray state, people tags, selective ZIP streaming | `media_items`, `media_variants`, `media_person_tags` |
| `timeline` | Smart stop clustering (time + Haversine distance), route smoothing, stop merge/split/reorder, chapters (`day`, `activity`, `custom`), stop-to-media associations | `chapters`, `stops`, `stop_media` |
| `food` | Dishes, street food, cafes, cuisine tags, tasting notes linked to stops and/or media items | `food_logs` |
| `highlights` | Curated highlight collections, ordered highlight items, export jobs & generated 9:16 story / summary card / printable photo frame PNG/PDF artifacts | `highlight_collections`, `highlight_items`, `export_artifacts` |
| `sharing` | Trip visibility (`private`/`group`/`public`), unique share slugs, public Explore feed queries, OpenGraph metadata DTOs | `trip_share_settings` |
| `discovery` | Pluggable nearby unvisited/newly opened spot recommendations relative to trip stops and notification inbox | `discovery_notifications`, `discovery_preferences` |

---

## 4. Complete Database Schema (PostgreSQL + UUID PKs + Timestamps)

All tables use `UUID` primary keys (`uuid.uuid4`), `created_at` / `updated_at` (`TIMESTAMPTZ`), and indexed foreign keys.

### `auth`
- `users`: `id`, `email` (unique), `password_hash` (nullable for OAuth-only), `display_name`, `avatar_url`, `is_active`, `created_at`, `updated_at`.
- `oauth_accounts`: `id`, `user_id` (FK `users.id`), `provider` (`google`), `provider_subject` (unique per provider), `email`, `created_at`.
- `refresh_tokens`: `id`, `user_id` (FK `users.id`), `token_hash` (unique), `expires_at`, `revoked_at`, `created_at`.

### `trips`
- `trips`: `id`, `owner_id` (FK `users.id`), `title`, `description`, `start_date`, `end_date`, `default_timezone` (IANA string, e.g. `Asia/Tokyo`), `cover_media_id` (nullable UUID), `status` (`active` | `archived`), `created_at`, `updated_at`.
- `trip_members`: `id`, `trip_id` (FK `trips.id`), `user_id` (FK `users.id`), `role` (`owner` | `contributor` | `viewer`), `joined_at`, unique `(trip_id, user_id)`.
- `trip_invites`: `id`, `trip_id` (FK `trips.id`), `created_by` (FK `users.id`), `code` (unique), `role` (`contributor` | `viewer`), `expires_at`, `max_uses`, `use_count`, `revoked_at`, `created_at`.

### `media` (Photo-Only v1, Video-Ready Schema)
- `media_items`:
  - `id`, `trip_id` (FK `trips.id`), `uploader_id` (FK `users.id`)
  - `media_type` (`photo` | `video`, default `photo` for v1)
  - `processing_status` (`pending` | `processing` | `ready` | `failed`)
  - `rescue_status` (`placed` | `needs_location` | `needs_timestamp` | `needs_both`)
  - `original_filename`, `mime_type`, `byte_size`, `width`, `height`, `duration_seconds` (nullable for future video)
  - `sha256_hash` (indexed per trip), `perceptual_hash` (64-bit hex pHash for near-duplicate detection), `duplicate_of_id` (nullable self-FK)
  - `captured_at_utc` (`TIMESTAMPTZ`, nullable), `captured_tz_offset_minutes` (nullable `INT`), `exif_raw` (`JSONB` extensible camera/video metadata)
  - `latitude` (`DOUBLE PRECISION`, nullable), `longitude` (`DOUBLE PRECISION`, nullable)
  - `caption`, `is_hidden`, `created_at`, `updated_at`
- `media_variants`:
  - `id`, `media_id` (FK `media_items.id`), `variant_type` (`original` | `display` | `thumb` | `poster` | `transcoded_720p`)
  - `storage_key`, `mime_type`, `byte_size`, `width`, `height`, `created_at`, unique `(media_id, variant_type)`
- `media_person_tags`:
  - `id`, `media_id` (FK `media_items.id`), `user_id` (FK `users.id`, nullable for non-registered/future face-cluster labels), `display_label`, `tagged_by` (FK `users.id`), `created_at`

### `timeline`
- `chapters`: `id`, `trip_id` (FK `trips.id`), `title`, `chapter_type` (`day` | `activity` | `custom`), `activity_tag` (nullable, e.g. `trek`, `beach`, `cafe`), `sort_order`, `start_at`, `end_at`, `created_at`, `updated_at`.
- `stops`: `id`, `trip_id` (FK `trips.id`), `chapter_id` (FK `chapters.id`, nullable), `title`, `place_name`, `latitude`, `longitude`, `smoothed_latitude`, `smoothed_longitude`, `arrived_at`, `departed_at`, `sort_order`, `is_manual_override` (`BOOLEAN`), `created_at`, `updated_at`.
- `stop_media`: `id`, `stop_id` (FK `stops.id`), `media_id` (FK `media_items.id`), `sort_order`, unique `(stop_id, media_id)`.

### `food`
- `food_logs`: `id`, `trip_id` (FK `trips.id`), `stop_id` (FK `stops.id`, nullable), `media_id` (FK `media_items.id`, nullable), `author_id` (FK `users.id`), `dish_name`, `venue_name`, `cuisine_type`, `category` (`street_food` | `cafe` | `restaurant` | `snack` | `drink` | `other`), `notes`, `latitude`, `longitude`, `eaten_at`, `created_at`, `updated_at`.

### `highlights`
- `highlight_collections`: `id`, `trip_id` (FK `trips.id`), `created_by` (FK `users.id`), `title`, `subtitle`, `theme` (`nostalgic_film` | `clean_editorial` | `warm_postcard`), `created_at`, `updated_at`.
- `highlight_items`: `id`, `collection_id` (FK `highlight_collections.id`), `media_id` (FK `media_items.id`), `stop_id` (FK `stops.id`, nullable), `caption_override`, `sort_order`, `created_at`.
- `export_artifacts`: `id`, `collection_id` (FK `highlight_collections.id`), `export_format` (`story_9x16_png` | `summary_card_png` | `photo_frame_png` | `photo_frame_pdf`), `status` (`queued` | `processing` | `ready` | `failed`), `storage_key`, `mime_type`, `error_message`, `created_at`, `updated_at`.

### `sharing`
- `trip_share_settings`: `id`, `trip_id` (FK `trips.id`, unique), `visibility` (`private` | `group` | `public`), `share_slug` (unique, nullable), `allow_downloads` (`BOOLEAN`), `og_title`, `og_description`, `published_at`, `created_at`, `updated_at`.

### `discovery` (Pluggable)
- `discovery_preferences`: `id`, `user_id` (FK `users.id`, unique), `enabled` (`BOOLEAN`), `radius_km` (`FLOAT`), `updated_at`.
- `discovery_notifications`: `id`, `user_id` (FK `users.id`), `trip_id` (FK `trips.id`), `anchor_stop_id` (UUID), `place_name`, `category`, `latitude`, `longitude`, `summary`, `is_newly_opened` (`BOOLEAN`), `is_read` (`BOOLEAN`), `dismissed_at`, `created_at`.

---

## 5. Phased Implementation Roadmap (Phases 0–7)

### Phase 0 — Monorepo Foundation & Contract Pipeline
- **Scope**:
  - Root `docker-compose.yml` (PostgreSQL 16 + volume + healthcheck) and `.env.example` / `.env`.
  - Backend `/backend` with `pyproject.toml`, `pydantic-settings` config, Async SQLAlchemy 2.0 + `asyncpg`, Alembic async setup + baseline migration, `StorageBackend` (Local + S3 adapter), `JobRunner`, Argon2/JWT security primitives, domain package skeletons (`auth`, `trips`, `media`, `timeline`, `food`, `highlights`, `sharing`, `discovery`), FastAPI `/api/v1/health` (verifying app + DB connectivity), and `pytest` harness.
  - Frontend `/frontend` with Next.js App Router, TypeScript, Tailwind CSS, Framer Motion + centralized `src/lib/motion-tokens.ts` (respecting `prefers-reduced-motion`), OpenAPI-to-TypeScript generation script (`npm run generate:types`), typed API client, and a clean initial landing page querying live `/api/v1/health`.
  - `PROGRESS.md` documenting setup and verification.
- **Verification Gate**: Postgres healthy, `alembic upgrade head` clean, `pytest` green, OpenAPI TS generation matches committed types, `tsc --noEmit` + `eslint` + `next build` pass, live `/health` + frontend smoke test green.

### Phase 1 — Auth, Profiles, Trips & Group Roles
- **Scope**:
  - Email/password signup & login (Argon2 + JWT access/refresh rotation), Google OAuth/OIDC callback flow (plus testable provider abstraction), user profile edit & avatar upload/URL.
  - Trips CRUD (create, list, edit, archive, cover photo selection), `trip_members` (`owner`, `contributor`, `viewer`) role enforcement, and invite link/code creation + redemption.
  - Frontend Auth UI (Sign In / Sign Up / Profile), Trips Dashboard, Trip Creation modal, Member & Invite management drawer.
- **Verification Gate**: Full auth/trip/role/invite pytest suite (including RBAC negative tests), OpenAPI TS sync, frontend build, live smoke test across auth + trip flows.

### Phase 2 — Media Upload, EXIF/HEIC Pipeline, Deduplication & Rescue Tray
- **Scope**:
  - Multi-photo upload endpoint + client-side **Data Saver Upload Mode** (optional browser canvas resize/WebP compression before upload).
  - Background media pipeline using `Pillow` + `pillow-heif`: HEIC→JPEG/WebP, auto-orientation from EXIF, EXIF GPS + timestamp + timezone extraction, `original` + `display` (WebP) + `thumb` (WebP) variants via `StorageBackend`.
  - Exact dedup via `SHA-256` and near-duplicate detection via `imagehash` pHash with UI warning/choice ("Keep anyway" / "Skip duplicate").
  - **EXIF-Missing Rescue Tray**: API + UI drawer for photos lacking GPS and/or timestamp to batch-assign date/timezone or drop a map pin.
- **Verification Gate**: Pipeline unit & integration tests (HEIC/JPEG/PNG, EXIF extraction, exact & pHash dedup, rescue placement), OpenAPI sync, frontend build, live multi-photo upload smoke test.

### Phase 3 — Smart Stop Clustering, Chapters, Album Mode & Unified Group Timeline
- **Scope**:
  - Clustering algorithm grouping `placed` media by time gap + Haversine distance into `stops`, plus route smoothing (noise filtering / outlier dampening) and manual merge, split, and reorder endpoints.
  - Flexible `chapters` (`day`, `activity`, `custom`) with assignment and reordering.
  - Unified Group Timeline merging all members' placed photos chronologically with contributor attribution, plus clean **Timeline View / Photo Album View** toggle on the frontend.
- **Verification Gate**: Clustering, merge/split/reorder, and chapter tests; OpenAPI sync; frontend build; live timeline & album smoke test.

### Phase 4 — Animated Journey Map (MapLibre GL JS)
- **Scope**:
  - Timeline playback payload endpoint returning smoothed route GeoJSON, ordered stops, and lightweight media thumb markers.
  - MapLibre GL JS interactive map component driven by `motion-tokens`: smooth `flyTo`/camera easing along the route, animated route line progress, photo pop-up markers at stops/moments, playback controls (Play/Pause, 1x/2x/4x speed, scrubber), and bidirectional click-to-sync between map markers and timeline cards.
- **Verification Gate**: Route GeoJSON & playback API tests, OpenAPI sync, frontend build (MapLibre SSR-safe dynamic client loading), live map playback smoke test.

### Phase 5 — People Tagging, Personal Stories, Selective Downloads & Food Log
- **Scope**:
  - Lightweight people tagging (`media_person_tags`) for trip members (and display labels).
  - **Personal Story** toggle on trips: filters timeline, album, and animated journey map to photos uploaded by or tagged with the selected user.
  - **Selective Downloads**: filter by contributor/day/stop or manual selection → individual original download or memory-safe streaming ZIP endpoint (`zipstream-ng` / streaming generator).
  - **Food & Cuisine Log**: CRUD + dish/cafe/street food tagging linked to stops/photos, surfaced directly on stop cards and a dedicated trip Food Log tab.
- **Verification Gate**: People tag, Personal Story filter, streaming ZIP integrity, and Food Log tests; OpenAPI sync; frontend build; live smoke test.

### Phase 6 — Highlights Builder, Shareable Exports & Privacy / World Sharing
- **Scope**:
  - Highlights collection builder (select favorite moments, theme, custom captions, order).
  - Modular export renderer generating high-res **Instagram/Social Story (9:16 PNG)**, **Trip Summary Card (PNG)**, and **Printable Photo Frame (PNG & PDF)** with route snapshot, title/dates, and curated photos.
  - Per-trip privacy controls (`private`, `group`, `public`), shareable slugs (`/t/[slug]`), OpenGraph metadata (`generateMetadata` in Next.js), and Public Explore feed (`/explore`).
- **Verification Gate**: Export rendering tests (valid PNG/PDF bytes & dimensions), privacy/ACL tests (private vs group vs public), OpenAPI sync, frontend build, live export + public share smoke test.

### Phase 7 — Pluggable Nearby Discovery & End-to-End Polish
- **Scope**:
  - Decoupled `discovery` module: computes unvisited/newly opened nearby spots relative to trip stop coordinates via a pluggable provider interface, generates user notifications, and supports opt-in preferences & dismiss/mark-read actions.
  - Full UI polish, accessibility & `prefers-reduced-motion` audit, bundle/image optimization check, and complete end-to-end regression suite across Phases 0–7.
- **Verification Gate**: Discovery isolation & notification tests, full regression suite, contract sync, frontend build, comprehensive live E2E smoke test.
