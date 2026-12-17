# TripTale — Architecture & Build Plan

## 1. Product Vision & Scope Boundaries

**TripTale** is a collaborative web application for travelers to relive their trips, capture nostalgia, and turn photos and video clips into interactive visual stories, animated journey maps, studio-grade printable PNG art, and beat-synced 1080p social video reels.

### Implemented Features (In Scope)
1. **Multi-Photo & Video Clip Upload**: Supports JPG, PNG, WebP, auto-converted HEIC/HEIF photos, and native video clips (`.mp4`, `.mov`, `.m4v`, `.webm` up to 200 MiB) with client-side **Data Saver Upload Mode** (`1600px` WebP compression preserving JPEG EXIF GPS/timestamps), automatic duplicate removal (`SHA-256` exact match + `imagehash` perceptual hash), and multi-variant WebP + 720p fast-start MP4 transcoding (`206` Range streaming).
2. **EXIF-Missing Rescue Tray & Smart Geocoding**: Batch-assign missing dates, timezones, and GPS pins (using Nominatim + Photon place search/reverse geocoding) so every memory places cleanly on the map.
3. **AI People & Face Discovery**: On-device OpenCV **YuNet + SFace** face detection & 128-D cosine clustering sorted by photo frequency, with 1-click person naming/merging synced to `media_person_tags`.
4. **Smart Stop Clustering & Chapters**: Groups placed media by time gap + Haversine centroid distance into stops (`stops` + `stop_media`), applies GPS outlier/jitter route smoothing, supports manual merge/split/reorder, and organizes trips into **Day-wise**, **Activity-wise**, or **Custom** chapters.
5. **Animated Journey Map (MapLibre GL JS)**: Interactive map with **centripetal Catmull-Rom curved corridors**, smooth ease-in-out camera gliding (`1x`/`2x`/`4x` speeds), docked moment showcase, bidirectional map ↔ timeline sync, and a WebGL2-free `SlippyPlaybackCanvas` fallback.
6. **Personal Stories & Selective Downloads**: Filter any group trip's gallery, timeline, and animated map to a single traveler (`story_user_id`), and stream selected or filtered photos as an uncompressed **ZIP** (`StreamingResponse`).
7. **Studio-Grade AI Highlights & 1080p Reels**:
   - External Markdown **Blueprints** (`BlueprintLoader`) + **Dynamic 8-Theme Engine** (k-means/HSV palette selection) + **Non-Destructive Photo Enhancer** + **OSRM / Spline Real-Tile Route Maps**.
   - **4-Agent Multi-LLM Pipeline** (*Curator → Designer → Copywriter → Critic* with **Gemini → OpenRouter → Groq** fallback + WCAG contrast & zero-truncation enforcement) rendered via **Playwright Chromium (2× DPI)** into **Story Posters** (`1080×1920`), **Trip Postcards** (`1600×1000`), and **Museum Wall Frames** (`2400×3000`).
   - **AI Video Reels (`1080p @ 30fps`)** for Instagram Reels (`9:16`), TikTok (`9:16`), and Square Feed (`1:1`) featuring **AI Auto-Pick & Sequence** scaled dynamically to gallery size, OpenCV speed-ramped motion, mixed live video clip weaving, animated route map opener, **Jamendo** instrumental music + **Freesound / ElevenLabs** sound effects (**strictly zero voiceover**).
8. **Privacy & World Sharing**: Per-trip visibility (`private`, `group`, `public`), `owner`/`contributor`/`viewer` RBAC, selective `shared_media_ids` allow-lists, download locks (`allow_downloads`), shareable `/t/[slug]` OpenGraph pages, and a public `/explore` directory.

### Strictly Out of Scope
- Trip planning (itineraries, flights, trains, hotels, pricing, EV charging).
- Stats dashboards (distance/km, elevation, country/state counters) and gamification (points, badges, leaderboards).

---

## 2. Monorepo & Infrastructure Architecture

```text
TripTale/
├── docker-compose.yml            # Local PostgreSQL 16 (named volume + healthcheck)
├── docker-compose.prod.yml       # Production Postgres + Backend Docker Compose stack
├── render.yaml                   # Render Docker + Managed Postgres blueprint
├── ARCHITECTURE_DEEP_DIVE.md     # Detailed system architecture & walkthroughs
├── PLAN.md
├── PROGRESS.md
├── backend/
│   ├── Dockerfile                # Python 3.13 + uv + FFmpeg + OpenCV + Playwright Chromium
│   ├── start.sh                  # Alembic migration runner + Uvicorn entrypoint
│   ├── railway.toml              # Railway Dockerfile deploy + /health config
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py                # Async SQLAlchemy migration runner
│   │   └── versions/
│   ├── app/
│   │   ├── main.py               # FastAPI factory, lifespan, CORS, domain routers
│   │   ├── highlights/blueprints/# External runtime Markdown styling & AI blueprints
│   │   ├── core/
│   │   │   ├── config.py         # pydantic-settings configuration + URL/CORS validators
│   │   │   ├── database.py       # AsyncEngine, async_sessionmaker, Base, get_db
│   │   │   ├── security.py       # Argon2id hashing, JWT + 15-min bucketed HMAC URLs
│   │   │   ├── storage.py        # StorageBackend ABC + LocalStorageBackend + S3StorageBackend
│   │   │   ├── jobs.py           # JobRunner protocol + FastAPIJobRunner (BackgroundTasks)
│   │   │   └── exceptions.py     # Domain exception hierarchy + HTTP handlers
│   │   └── domains/
│   │       ├── auth/             # router, service, models, schemas, dependencies
│   │       ├── trips/            # router, service, models, schemas, dependencies
│   │       ├── media/            # router, service, models, schemas, pipeline, video_pipeline, faces
│   │       ├── timeline/         # router, service, models, schemas, clustering, dependencies
│   │       ├── highlights/       # router, service, multi_agent, ai_director, themes, html/video/map/audio renderers
│   │       └── sharing/          # router, service, models, schemas, dependencies
│   └── tests/                    # 37 pytest integration & studio engine unit tests
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── next.config.ts
    ├── scripts/
    │   └── generate-api-types.mjs # Generates src/types/api.generated.ts from FastAPI OpenAPI
    └── src/
        ├── app/                  # Next.js 15 App Router pages (/trips, /trips/[tripId], /explore, /t/[slug])
        ├── components/           # TripMediaWorkspace, TripTimelineView, JourneyPlaybackMap, HighlightsWorkspace
        ├── lib/
        │   ├── motion-tokens.ts  # Centralized Framer Motion tokens (reduced-motion safe)
        │   ├── map-geometry.ts   # Catmull-Rom splines, Haversine zoom, cubic glide/dwell math
        │   ├── client-image-prep.ts # Client EXIF hint parser + 1600px Data Saver WebP compression
        │   └── api-client.ts     # Typed fetch wrapper + LAN hostname resolution + ZIP streamer
        └── types/
            └── api.generated.ts  # Auto-generated from FastAPI OpenAPI schema
```

### Infrastructure & Adapters
- **Database**: PostgreSQL 16 (`postgres:16-alpine`), Async SQLAlchemy 2.0 + `asyncpg`, Alembic migrations.
- **StorageBackend**:
  - `LocalStorageBackend`: stores files on persistent local/volume disk (`/data/storage_local` in production) and serves via HMAC-signed URLs + HTTP `206` Range streaming.
  - `S3StorageBackend`: `boto3`-compatible adapter for Cloudflare R2 / AWS S3 / MinIO.
- **Background Jobs**:
  - `JobRunner` protocol (`enqueue(fn, *args, **kwargs)`) backed by FastAPI `BackgroundTasks`, cleanly swappable to ARQ/Celery workers.

---

## 3. Domain-Driven Module Boundaries

Every domain lives in `backend/app/domains/<domain>/` with clear layer separation:
- `models.py` — SQLAlchemy 2.0 ORM models owned exclusively by that domain.
- `schemas.py` — Pydantic v2 request/response DTOs driving OpenAPI type generation.
- `service.py` — Business logic, RBAC enforcement, external API calls, and cross-domain contracts.
- `dependencies.py` — FastAPI dependency providers & test override seams.
- `router.py` — Thin HTTP handlers delegating to `service.py`.

### Domain Ownership Map
| Domain | Responsibilities | Owned Tables |
| :--- | :--- | :--- |
| `auth` | Email/password signup & login (Argon2id), JWT access/refresh rotation with replay revocation, profile & avatar WebP | `users`, `refresh_tokens` |
| `trips` | Trip CRUD, lifecycle (`active`/`archived`), cover media, membership roles (`owner`/`contributor`/`viewer`), invite codes | `trips`, `trip_members`, `trip_invites` |
| `media` | Photo + video upload, HEIC→WebP, 720p video transcode + `206` streaming, EXIF extraction, SHA-256 + pHash dedup, Rescue Tray, YuNet/SFace face clustering, person tags, Nominatim/Photon geocoding, selective ZIP streaming | `media_items`, `media_variants`, `media_person_tags`, `face_clusters`, `media_faces` |
| `timeline` | Smart stop clustering (time + Haversine), route smoothing, stop merge/split/reorder, `day`/`activity`/`custom` chapters, playback GeoJSON & `story_user_id` cuts | `chapters`, `stops`, `stop_media` |
| `highlights` | Curated collections, Blueprint-guided 4-agent AI PNG exports (Postcards, Story Posters, Wall Frames via Playwright Chromium), 1080p beat-cut MP4 reels (FFmpeg + Jamendo/Freesound/ElevenLabs audio) | `highlight_collections`, `highlight_items`, `export_artifacts` |
| `sharing` | Trip visibility (`private`/`group`/`public`), unique share slugs, `shared_media_ids` selective sharing, download locks, `/explore` & OpenGraph public bundles | `trip_share_settings` |

---

## 4. Core Database Schema (PostgreSQL + UUID PKs + Timestamps)

All tables use `UUID` primary keys (`uuid.uuid4`), `created_at` / `updated_at` (`TIMESTAMPTZ`), and indexed foreign keys (`CASCADE` / `SET NULL`).

- **`auth`**: `users` (`email` unique, `password_hash`, `display_name`, `avatar_url`, `is_active`), `refresh_tokens` (`token_hash` unique, `expires_at`, `revoked_at`).
- **`trips`**: `trips` (`owner_id`, `title`, `description`, `start_date`, `end_date`, `default_timezone`, `cover_media_id`, `status`), `trip_members` (`trip_id`, `user_id`, `role`), `trip_invites` (`code` unique, `role`, `expires_at`, `max_uses`, `use_count`).
- **`media`**:
  - `media_items` (`media_type` `photo`|`video`, `processing_status`, `rescue_status`, `sha256_hash`, `perceptual_hash`, `duplicate_of_id`, `captured_at_utc`, `captured_tz_offset_minutes`, `exif_raw` JSONB, `latitude`, `longitude`, `duration_seconds`, `is_hidden`, `faces_scanned`)
  - `media_variants` (`original` | `display` | `thumb` | `poster` | `transcoded_720p`)
  - `media_person_tags`, `face_clusters`, and `media_faces` (`embedding` 128-D JSONB, bounding box, `crop_storage_key`).
- **`timeline`**: `chapters` (`day` | `activity` | `custom`), `stops` (raw + `smoothed_latitude`/`smoothed_longitude`, `is_manual_override`), `stop_media` (ordered join table).
- **`highlights`**: `highlight_collections`, `highlight_items`, `export_artifacts` (`story_9x16_png` | `summary_card_png` | `photo_frame_png` | `social_reel_mp4`, `export_options` JSONB).
- **`sharing`**: `trip_share_settings` (`visibility`, `share_slug` unique, `allow_downloads`, `shared_media_ids` JSONB, `og_title`, `og_description`, `published_at`).

---

## 5. Phased Implementation Summary

- **Phase 0 — Monorepo Foundation & Type-Sync Contract**: Docker Postgres 16, Async SQLAlchemy 2.0 + Alembic, `StorageBackend` + `JobRunner`, Next.js 15 + Framer Motion `motion-tokens`, OpenAPI → TypeScript generator (`check:types-sync`), and `/health` check.
- **Phase 1 — Auth, Profiles, Trips & RBAC**: Argon2id auth + rotating JWT sessions, user profile/avatar WebP uploads, Trips CRUD/archive, `owner`/`contributor`/`viewer` RBAC, and shareable invite codes.
- **Phase 2 — Media Upload, EXIF/HEIC Pipeline, Auto-Dedup, Faces & Rescue Tray**: Client Data Saver `1600px` WebP compression with binary JPEG EXIF preservation, HEIC→WebP conversion, SHA-256 + perceptual pHash automatic deduplication, EXIF-Missing Rescue Tray + Nominatim/Photon geocoding, and frequency-sorted OpenCV YuNet/SFace face clustering.
- **Phase 3 — Smart Stop Clustering & Chapters**: Haversine + time-gap clustering, GPS spike/jitter smoothing, day/activity chapters, and manual stop merge/split/reorder.
- **Phase 4 — Animated Journey Map**: MapLibre GL JS playback with centripetal Catmull-Rom curved corridors, smooth ease-in-out camera motion, docked moment showcase, bidirectional map ↔ timeline sync, and `SlippyPlaybackCanvas` fallback.
- **Phase 5 — People Tagging, Personal Stories & Selective Downloads**: Filter trips by contributor/tagged person (`story_user_id`), and stream selected/filtered ZIP archives (`StreamingResponse`).
- **Phase 6 — Studio-Grade Highlights Engine & World Sharing**: Runtime `.md` Blueprints, Dynamic 8-Theme Engine, Photo Enhancer, OSRM/spline real-tile route maps, 4-agent LLM pipeline (Gemini → OpenRouter → Groq), Playwright 2× DPI PNG exports (Postcards, Story Posters, Gallery Wall Frames), 1080p beat-cut MP4 reels (Jamendo music + Freesound/ElevenLabs SFX, zero voiceover, mixed video+photo weaving, memory-streaming renderer), plus privacy/slug controls (`/explore`, `/t/[slug]`).
- **Phase 7 — Native Video Clip Pipeline & Production Deployment**: Native `.mp4`/`.mov`/`.m4v`/`.webm` upload + 720p transcoding + `206` Range streaming, persistent tab state in workspace UI, and production Docker/Railway/Vercel configs ([`backend/Dockerfile`](backend/Dockerfile), [`backend/railway.toml`](backend/railway.toml), [`render.yaml`](render.yaml), [`docker-compose.prod.yml`](docker-compose.prod.yml)).
