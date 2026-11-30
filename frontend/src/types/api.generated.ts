// Auto-generated from FastAPI OpenAPI schema by scripts/generate-api-types.mjs.
// Do not edit manually — run `npm run generate:types`.
export interface paths {
    "/api/v1/auth/avatars/{user_id}/{filename}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Avatar Image */
        get: operations["getAvatarImage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Login */
        post: operations["loginUser"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout */
        post: operations["logoutUser"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Me */
        get: operations["getCurrentUserProfile"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Me */
        patch: operations["updateCurrentUserProfile"];
        trace?: never;
    };
    "/api/v1/auth/me/avatar": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Upload Avatar */
        post: operations["uploadCurrentUserAvatar"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Refresh Session */
        post: operations["refreshSession"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/register": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Register */
        post: operations["registerUser"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health Check */
        get: operations["getApiV1Health"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/highlights/{collection_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Highlight Collection */
        delete: operations["deleteHighlightCollection"];
        options?: never;
        head?: never;
        /** Update Highlight Collection */
        patch: operations["updateHighlightCollection"];
        trace?: never;
    };
    "/api/v1/highlights/{collection_id}/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Generate Highlight Export */
        post: operations["generateHighlightExport"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/highlights/artifacts/{artifact_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Highlight Artifact */
        delete: operations["deleteHighlightArtifact"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/highlights/artifacts/{artifact_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Download Highlight Artifact */
        get: operations["downloadHighlightArtifact"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/highlights/trips/{trip_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Trip Highlights */
        get: operations["listTripHighlights"];
        put?: never;
        /** Create Highlight Collection */
        post: operations["createHighlightCollection"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/highlights/trips/{trip_id}/auto-reel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Auto Create Highlight Reel */
        post: operations["autoCreateHighlightReel"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/{media_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Media Item */
        delete: operations["deleteMediaItem"];
        options?: never;
        head?: never;
        /** Update Media Item */
        patch: operations["updateMediaItem"];
        trace?: never;
    };
    "/api/v1/media/{media_id}/duplicate-decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resolve Media Duplicate */
        post: operations["resolveMediaDuplicate"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/{media_id}/set-cover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Set Trip Cover From Media */
        post: operations["setTripCoverFromMedia"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/{media_id}/tags": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Add Media Person Tag */
        post: operations["addMediaPersonTag"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/{media_id}/tags/{tag_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove Media Person Tag */
        delete: operations["removeMediaPersonTag"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/{media_id}/variants/{variant_type}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Media Variant */
        get: operations["getMediaVariant"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/faces/{face_id}/crop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Face Crop */
        get: operations["getFaceCrop"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/places/reverse": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Reverse Geocode Place */
        get: operations["reverseGeocodePlace"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/places/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Search Places */
        get: operations["searchPlaces"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Trip Media */
        get: operations["listTripMedia"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/analyze-faces": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Analyze Trip Faces */
        post: operations["analyzeTripFaces"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/delete-batch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Batch Delete Trip Media */
        post: operations["batchDeleteTripMedia"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/download-zip": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Download Trip Media Zip */
        post: operations["downloadTripMediaZip"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/face-clusters": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Trip Face Clusters */
        get: operations["listTripFaceClusters"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/face-clusters/{cluster_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Face Cluster */
        patch: operations["updateFaceCluster"];
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/face-clusters/merge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Merge Face Clusters */
        post: operations["mergeFaceClusters"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/rescue/batch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Batch Rescue Trip Media */
        post: operations["batchRescueTripMedia"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/media/trips/{trip_id}/upload": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Upload Trip Media */
        post: operations["uploadTripMedia"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sharing/explore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Public Explore Trips */
        get: operations["listPublicExploreTrips"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sharing/public/{slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Public Trip By Slug */
        get: operations["getPublicTripBySlug"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sharing/public/{slug}/download-zip": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Download Public Trip Zip */
        post: operations["downloadPublicTripZip"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sharing/trips/{trip_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Trip Share Settings */
        get: operations["getTripShareSettings"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Trip Share Settings */
        patch: operations["updateTripShareSettings"];
        trace?: never;
    };
    "/api/v1/timeline/chapters/{chapter_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Timeline Chapter */
        delete: operations["deleteTimelineChapter"];
        options?: never;
        head?: never;
        /** Update Timeline Chapter */
        patch: operations["updateTimelineChapter"];
        trace?: never;
    };
    "/api/v1/timeline/stops/{stop_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Timeline Stop */
        patch: operations["updateTimelineStop"];
        trace?: never;
    };
    "/api/v1/timeline/stops/{stop_id}/split": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Split Timeline Stop */
        post: operations["splitTimelineStop"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Trip Timeline */
        get: operations["getTripTimeline"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/build": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Build Trip Timeline */
        post: operations["buildTripTimeline"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/chapters": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Timeline Chapter */
        post: operations["createTimelineChapter"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/chapters/auto-days": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Auto Group Day Chapters */
        post: operations["autoGroupDayChapters"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/chapters/reorder": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reorder Timeline Chapters */
        post: operations["reorderTimelineChapters"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/download-zip": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Download Timeline Zip */
        post: operations["downloadTimelineZip"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/playback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Trip Playback */
        get: operations["getTripPlayback"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/stops/merge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Merge Timeline Stops */
        post: operations["mergeTimelineStops"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timeline/trips/{trip_id}/stops/reorder": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reorder Timeline Stops */
        post: operations["reorderTimelineStops"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Trips */
        get: operations["listTrips"];
        put?: never;
        /** Create Trip */
        post: operations["createTrip"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips/{trip_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Trip Detail */
        get: operations["getTripDetail"];
        put?: never;
        post?: never;
        /** Delete Trip */
        delete: operations["deleteTrip"];
        options?: never;
        head?: never;
        /** Update Trip */
        patch: operations["updateTrip"];
        trace?: never;
    };
    "/api/v1/trips/{trip_id}/archive": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Archive Trip */
        post: operations["archiveTrip"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips/{trip_id}/invites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Invites */
        get: operations["listTripInvites"];
        put?: never;
        /** Create Invite */
        post: operations["createTripInvite"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips/{trip_id}/invites/{invite_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Invite */
        delete: operations["revokeTripInvite"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips/{trip_id}/members/{member_user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove Member */
        delete: operations["removeTripMember"];
        options?: never;
        head?: never;
        /** Update Member Role */
        patch: operations["updateTripMemberRole"];
        trace?: never;
    };
    "/api/v1/trips/{trip_id}/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Restore Trip */
        post: operations["restoreTrip"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips/invites/{code}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Preview Invite */
        get: operations["previewTripInvite"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/trips/invites/{code}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Accept Invite */
        post: operations["acceptTripInvite"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health Check */
        get: operations["getHealth"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * AnalyzeFacesRequest
         * @description Trigger face detection & similarity clustering across a trip's photos.
         */
        AnalyzeFacesRequest: {
            /**
             * Force Rescan
             * @default false
             */
            force_rescan: boolean;
        };
        /**
         * AnalyzeFacesResponse
         * @description Summary after running local OpenCV YuNet + SFace clustering.
         */
        AnalyzeFacesResponse: {
            /** Clusters */
            clusters: components["schemas"]["FaceClusterResponse"][];
            /** Faces Detected */
            faces_detected: number;
            /** Scanned Photos */
            scanned_photos: number;
        };
        /**
         * AuthResponse
         * @description Response returned on successful authentication or refresh.
         */
        AuthResponse: {
            tokens: components["schemas"]["TokenPair"];
            user: components["schemas"]["UserProfile"];
        };
        /**
         * AutoReelRequest
         * @description One-click AI mode: selects best photos, sequences story arc, and renders an edit.
         */
        AutoReelRequest: {
            /**
             * Ai Provider
             * @default auto
             * @enum {string}
             */
            ai_provider: "auto" | "gemini" | "openrouter" | "groq";
            /**
             * Audio Mode
             * @default music_and_sfx
             * @enum {string}
             */
            audio_mode: "music_and_sfx" | "music_only" | "sfx_only";
            /** Max Clips */
            max_clips?: number | null;
            /** Music Mood */
            music_mood?: ("warm_acoustic" | "upbeat_wanderlust" | "lofi_chill" | "cinematic_ambient" | "none") | null;
            /**
             * Platform
             * @default instagram_reels
             * @enum {string}
             */
            platform: "instagram_reels" | "tiktok" | "square_feed";
            /** Studio Theme Id */
            studio_theme_id?: ("cobalt_morning" | "warm_heritage" | "coastal_breeze" | "forest_mist" | "nocturne_neon" | "vintage_film" | "minimalist_gallery" | "scrapbook_postcard") | null;
            /**
             * Theme
             * @default clean_editorial
             * @enum {string}
             */
            theme: "nostalgic_film" | "clean_editorial" | "warm_postcard";
            /** Title */
            title?: string | null;
        };
        /**
         * BatchDeleteResponse
         * @description Result summary for bulk photo deletion.
         */
        BatchDeleteResponse: {
            /** Deleted Count */
            deleted_count: number;
            /** Deleted Ids */
            deleted_ids: string[];
        };
        /**
         * BatchMediaIdsRequest
         * @description Selection of media IDs for bulk deletion.
         */
        BatchMediaIdsRequest: {
            /** Media Ids */
            media_ids: string[];
        };
        /**
         * BatchRescueRequest
         * @description Batch-assign missing timestamps and/or coordinates in the Rescue Tray.
         */
        BatchRescueRequest: {
            /** Captured At Utc */
            captured_at_utc?: string | null;
            /** Captured Tz Offset Minutes */
            captured_tz_offset_minutes?: number | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /** Media Ids */
            media_ids: string[];
            /** Place Name */
            place_name?: string | null;
        };
        /** Body_uploadCurrentUserAvatar */
        Body_uploadCurrentUserAvatar: {
            /** File */
            file: string;
        };
        /** Body_uploadTripMedia */
        Body_uploadTripMedia: {
            /**
             * Auto Remove Duplicates
             * @default false
             */
            auto_remove_duplicates: boolean;
            /** Client Metadata Json */
            client_metadata_json?: string | null;
            /** Files */
            files: string[];
            /**
             * Keep Duplicates
             * @default false
             */
            keep_duplicates: boolean;
        };
        /**
         * ChapterCreateRequest
         * @description Create a day, activity, or custom chapter and optionally assign stops.
         */
        ChapterCreateRequest: {
            /** Activity Tag */
            activity_tag?: string | null;
            /**
             * Chapter Type
             * @default custom
             * @enum {string}
             */
            chapter_type: "day" | "activity" | "custom";
            /** Stop Ids */
            stop_ids?: string[];
            /** Title */
            title: string;
        };
        /**
         * ChapterResponse
         * @description Timeline chapter grouping stops by day, activity, or custom theme.
         */
        ChapterResponse: {
            /** Activity Tag */
            activity_tag?: string | null;
            /**
             * Chapter Type
             * @enum {string}
             */
            chapter_type: "day" | "activity" | "custom";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** End At */
            end_at?: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Sort Order */
            sort_order: number;
            /** Start At */
            start_at?: string | null;
            /** Title */
            title: string;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ChapterUpdateRequest
         * @description Update a chapter title, type, or activity tag.
         */
        ChapterUpdateRequest: {
            /** Activity Tag */
            activity_tag?: string | null;
            /** Chapter Type */
            chapter_type?: ("day" | "activity" | "custom") | null;
            /** Title */
            title?: string | null;
        };
        /**
         * ContributorSummary
         * @description Trip contributor attribution summary for unified group timelines.
         */
        ContributorSummary: {
            /** Display Name */
            display_name: string;
            /** Photo Count */
            photo_count: number;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
        };
        /**
         * DuplicateDecisionRequest
         * @description User choice for a flagged duplicate/near-duplicate media item.
         */
        DuplicateDecisionRequest: {
            /**
             * Action
             * @enum {string}
             */
            action: "keep" | "skip";
        };
        /**
         * ExportArtifactResponse
         * @description Generated or in-progress export artifact (9:16 PNG, summary PNG, or photo frame).
         */
        ExportArtifactResponse: {
            /**
             * Collection Id
             * Format: uuid
             */
            collection_id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Download Url */
            download_url?: string | null;
            /** Error Message */
            error_message?: string | null;
            /**
             * Export Format
             * @enum {string}
             */
            export_format: "story_9x16_png" | "summary_card_png" | "photo_frame_png" | "social_reel_mp4";
            /** Export Options */
            export_options?: {
                [key: string]: unknown;
            } | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Mime Type */
            mime_type?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "processing" | "ready" | "failed";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * FaceClusterResponse
         * @description Automatically clustered person group across trip photos.
         */
        FaceClusterResponse: {
            /** Avatar Url */
            avatar_url?: string | null;
            /** Display Label */
            display_label?: string | null;
            /** Face Count */
            face_count: number;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Is Dismissed
             * @default false
             */
            is_dismissed: boolean;
            /** Media Ids */
            media_ids?: string[];
            /** Photo Count */
            photo_count: number;
            /** Representative Face Id */
            representative_face_id?: string | null;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /** User Id */
            user_id?: string | null;
        };
        /**
         * GenerateExportRequest
         * @description Request generation of a highlight PNG or AI MP4 reel.
         */
        GenerateExportRequest: {
            /**
             * Ai Provider
             * @default auto
             * @enum {string}
             */
            ai_provider: "auto" | "gemini" | "openrouter" | "groq";
            /**
             * Audio Mode
             * @default music_and_sfx
             * @enum {string}
             */
            audio_mode: "music_and_sfx" | "music_only" | "sfx_only";
            /**
             * Export Format
             * @enum {string}
             */
            export_format: "story_9x16_png" | "summary_card_png" | "photo_frame_png" | "social_reel_mp4";
            /** Music Mood */
            music_mood?: ("warm_acoustic" | "upbeat_wanderlust" | "lofi_chill" | "cinematic_ambient" | "none") | null;
            /** Platform */
            platform?: ("instagram_reels" | "tiktok" | "square_feed") | null;
            /** Studio Theme Id */
            studio_theme_id?: ("cobalt_morning" | "warm_heritage" | "coastal_breeze" | "forest_mist" | "nocturne_neon" | "vintage_film" | "minimalist_gallery" | "scrapbook_postcard") | null;
        };
        /**
         * GeoJsonLineStringGeometry
         * @description RFC 7946 LineString geometry for smoothed journey routes.
         */
        GeoJsonLineStringGeometry: {
            /** Coordinates */
            coordinates: number[][];
            /**
             * Type
             * @default LineString
             * @constant
             */
            type: "LineString";
        };
        /**
         * GeoJsonPointGeometry
         * @description RFC 7946 Point geometry for ordered journey stops.
         */
        GeoJsonPointGeometry: {
            /** Coordinates */
            coordinates: number[];
            /**
             * Type
             * @default Point
             * @constant
             */
            type: "Point";
        };
        /**
         * HealthResponse
         * @description Structured service and database health payload.
         */
        HealthResponse: {
            /** App Name */
            app_name: string;
            /**
             * Database
             * @enum {string}
             */
            database: "connected" | "unavailable";
            /** Domains */
            domains: string[];
            /** Environment */
            environment: string;
            /**
             * Status
             * @enum {string}
             */
            status: "ok" | "degraded";
            /** Version */
            version: string;
        };
        /**
         * HighlightCollectionCreateRequest
         * @description Create a curated highlight collection from selected trip photos.
         */
        HighlightCollectionCreateRequest: {
            /** Items */
            items: components["schemas"]["HighlightItemInput"][];
            /** Subtitle */
            subtitle?: string | null;
            /**
             * Theme
             * @default clean_editorial
             * @enum {string}
             */
            theme: "nostalgic_film" | "clean_editorial" | "warm_postcard";
            /** Title */
            title: string;
        };
        /**
         * HighlightCollectionResponse
         * @description Complete highlight collection including ordered items and generated exports.
         */
        HighlightCollectionResponse: {
            /** Artifacts */
            artifacts: components["schemas"]["ExportArtifactResponse"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Created By
             * Format: uuid
             */
            created_by: string;
            /** Creator Name */
            creator_name: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Items */
            items: components["schemas"]["HighlightItemResponse"][];
            /** Subtitle */
            subtitle?: string | null;
            /**
             * Theme
             * @enum {string}
             */
            theme: "nostalgic_film" | "clean_editorial" | "warm_postcard";
            /** Title */
            title: string;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * HighlightCollectionUpdateRequest
         * @description Update title, subtitle, theme, or curated photo list of a highlight collection.
         */
        HighlightCollectionUpdateRequest: {
            /** Items */
            items?: components["schemas"]["HighlightItemInput"][] | null;
            /** Subtitle */
            subtitle?: string | null;
            /** Theme */
            theme?: ("nostalgic_film" | "clean_editorial" | "warm_postcard") | null;
            /** Title */
            title?: string | null;
        };
        /**
         * HighlightItemInput
         * @description Photo item configuration when creating or updating a highlight collection.
         */
        HighlightItemInput: {
            /** Caption Override */
            caption_override?: string | null;
            /**
             * Media Id
             * Format: uuid
             */
            media_id: string;
            /** Stop Id */
            stop_id?: string | null;
        };
        /**
         * HighlightItemResponse
         * @description Serialized photo item inside a highlight collection.
         */
        HighlightItemResponse: {
            /** Caption Override */
            caption_override?: string | null;
            /** Display Url */
            display_url?: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Media Id
             * Format: uuid
             */
            media_id: string;
            /** Place Name */
            place_name?: string | null;
            /** Sort Order */
            sort_order: number;
            /** Stop Id */
            stop_id?: string | null;
            /** Stop Title */
            stop_title?: string | null;
            /** Thumb Url */
            thumb_url?: string | null;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * LoginRequest
         * @description Email/password login payload.
         */
        LoginRequest: {
            /**
             * Email
             * Format: email
             */
            email: string;
            /** Password */
            password: string;
        };
        /**
         * MediaItemResponse
         * @description Media item representation returned to TripTale clients.
         */
        MediaItemResponse: {
            /** Byte Size */
            byte_size: number;
            /** Caption */
            caption?: string | null;
            /** Captured At Utc */
            captured_at_utc?: string | null;
            /** Captured Tz Offset Minutes */
            captured_tz_offset_minutes?: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Display Url */
            display_url?: string | null;
            /** Duplicate Kind */
            duplicate_kind?: ("exact" | "near") | null;
            /** Duplicate Of Id */
            duplicate_of_id?: string | null;
            /** Duration Seconds */
            duration_seconds?: number | null;
            /** Exif Raw */
            exif_raw?: {
                [key: string]: unknown;
            } | null;
            /** Face Cluster Ids */
            face_cluster_ids?: string[];
            /** Height */
            height?: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Is Hidden */
            is_hidden: boolean;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /**
             * Media Type
             * @enum {string}
             */
            media_type: "photo" | "video";
            /** Mime Type */
            mime_type: string;
            /** Original Filename */
            original_filename: string;
            /** Original Url */
            original_url: string;
            /** Perceptual Hash */
            perceptual_hash?: string | null;
            /** Person Tags */
            person_tags?: components["schemas"]["PersonTagResponse"][];
            /** Place Name */
            place_name?: string | null;
            /**
             * Processing Status
             * @enum {string}
             */
            processing_status: "pending" | "processing" | "ready" | "failed";
            /**
             * Rescue Status
             * @enum {string}
             */
            rescue_status: "placed" | "needs_location" | "needs_timestamp" | "needs_both";
            /** Sha256 Hash */
            sha256_hash: string;
            /** Thumb Url */
            thumb_url?: string | null;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Uploader Id
             * Format: uuid
             */
            uploader_id: string;
            /** Uploader Name */
            uploader_name: string;
            /** Video Url */
            video_url?: string | null;
            /** Width */
            width?: number | null;
        };
        /**
         * MediaUpdateRequest
         * @description Update caption, visibility, timestamp, or coordinates on a media item.
         */
        MediaUpdateRequest: {
            /** Caption */
            caption?: string | null;
            /** Captured At Utc */
            captured_at_utc?: string | null;
            /** Captured Tz Offset Minutes */
            captured_tz_offset_minutes?: number | null;
            /** Is Hidden */
            is_hidden?: boolean | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /** Place Name */
            place_name?: string | null;
        };
        /**
         * MediaUploadBatchResponse
         * @description Summary returned after uploading a batch of photos.
         */
        MediaUploadBatchResponse: {
            /** Duplicate Count */
            duplicate_count: number;
            /**
             * Removed Duplicate Count
             * @default 0
             */
            removed_duplicate_count: number;
            /** Rescue Needed Count */
            rescue_needed_count: number;
            /** Uploaded */
            uploaded: components["schemas"]["MediaItemResponse"][];
        };
        /**
         * MergeFaceClustersRequest
         * @description Merge two face clusters representing the same person.
         */
        MergeFaceClustersRequest: {
            /**
             * Source Cluster Id
             * Format: uuid
             */
            source_cluster_id: string;
            /**
             * Target Cluster Id
             * Format: uuid
             */
            target_cluster_id: string;
        };
        /**
         * MergeStopsRequest
         * @description Merge 2 or more stops into a single stop.
         */
        MergeStopsRequest: {
            /** Stop Ids */
            stop_ids: string[];
            /** Title */
            title?: string | null;
        };
        /**
         * PersonTagCreateRequest
         * @description Tag a trip member and/or custom display label on a photo.
         */
        PersonTagCreateRequest: {
            /** Display Label */
            display_label?: string | null;
            /** User Id */
            user_id?: string | null;
        };
        /**
         * PersonTagResponse
         * @description Tagged person on a photo (registered trip member and/or custom display label).
         */
        PersonTagResponse: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Display Label */
            display_label: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Media Id
             * Format: uuid
             */
            media_id: string;
            /**
             * Tagged By
             * Format: uuid
             */
            tagged_by: string;
            /** User Id */
            user_id?: string | null;
        };
        /**
         * PlaceSearchResult
         * @description Geocoded place suggestion returned for map location picking.
         */
        PlaceSearchResult: {
            /** Category */
            category?: string | null;
            /** Country */
            country?: string | null;
            /** Display Name */
            display_name: string;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Name */
            name: string;
        };
        /**
         * PlaybackBounds
         * @description Bounding box enclosing all journey stops for initial map framing.
         */
        PlaybackBounds: {
            /** Max Latitude */
            max_latitude: number;
            /** Max Longitude */
            max_longitude: number;
            /** Min Latitude */
            min_latitude: number;
            /** Min Longitude */
            min_longitude: number;
        };
        /**
         * PlaybackMediaMarker
         * @description Lightweight photo or video moment marker belonging to a playback stop.
         */
        PlaybackMediaMarker: {
            /** Caption */
            caption?: string | null;
            /** Captured At Utc */
            captured_at_utc?: string | null;
            /** Display Url */
            display_url?: string | null;
            /** Duration Seconds */
            duration_seconds?: number | null;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /**
             * Media Id
             * Format: uuid
             */
            media_id: string;
            /**
             * Media Type
             * @default photo
             * @enum {string}
             */
            media_type: "photo" | "video";
            /** Place Name */
            place_name?: string | null;
            /** Thumb Url */
            thumb_url?: string | null;
            /** Uploader Name */
            uploader_name: string;
            /** Video Url */
            video_url?: string | null;
        };
        /**
         * PlaybackRouteFeature
         * @description GeoJSON Feature wrapping the smoothed journey LineString.
         */
        PlaybackRouteFeature: {
            geometry: components["schemas"]["GeoJsonLineStringGeometry"];
            properties: components["schemas"]["PlaybackRouteFeatureProperties"];
            /**
             * Type
             * @default Feature
             * @constant
             */
            type: "Feature";
        };
        /**
         * PlaybackRouteFeatureCollection
         * @description GeoJSON FeatureCollection combining the route line and stop anchors.
         */
        PlaybackRouteFeatureCollection: {
            /** Features */
            features: (components["schemas"]["PlaybackRouteFeature"] | components["schemas"]["PlaybackStopFeature"])[];
            /**
             * Type
             * @default FeatureCollection
             * @constant
             */
            type: "FeatureCollection";
        };
        /**
         * PlaybackRouteFeatureProperties
         * @description Metadata attached to the journey route LineString feature.
         */
        PlaybackRouteFeatureProperties: {
            /**
             * Kind
             * @default route
             * @constant
             */
            kind: "route";
            /** Stop Count */
            stop_count: number;
        };
        /**
         * PlaybackStopFeature
         * @description GeoJSON Feature wrapping an ordered stop anchor.
         */
        PlaybackStopFeature: {
            geometry: components["schemas"]["GeoJsonPointGeometry"];
            properties: components["schemas"]["PlaybackStopFeatureProperties"];
            /**
             * Type
             * @default Feature
             * @constant
             */
            type: "Feature";
        };
        /**
         * PlaybackStopFeatureProperties
         * @description Metadata attached to each stop Point feature in GeoJSON.
         */
        PlaybackStopFeatureProperties: {
            /** Arrived At */
            arrived_at?: string | null;
            /** Chapter Id */
            chapter_id?: string | null;
            /** Cover Thumb Url */
            cover_thumb_url?: string | null;
            /** Departed At */
            departed_at?: string | null;
            /**
             * Kind
             * @default stop
             * @constant
             */
            kind: "stop";
            /** Photo Count */
            photo_count: number;
            /** Place Name */
            place_name?: string | null;
            /**
             * Stop Id
             * Format: uuid
             */
            stop_id: string;
            /** Stop Index */
            stop_index: number;
            /** Title */
            title: string;
        };
        /**
         * PlaybackStopMarker
         * @description Ordered stop waypoint with smoothed coordinates and photo moments.
         */
        PlaybackStopMarker: {
            /** Arrived At */
            arrived_at?: string | null;
            /** Chapter Id */
            chapter_id?: string | null;
            /** Chapter Title */
            chapter_title?: string | null;
            /** Cover Thumb Url */
            cover_thumb_url?: string | null;
            /** Departed At */
            departed_at?: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Markers */
            markers: components["schemas"]["PlaybackMediaMarker"][];
            /** Photo Count */
            photo_count: number;
            /** Place Name */
            place_name?: string | null;
            /** Stop Index */
            stop_index: number;
            /** Title */
            title: string;
        };
        /**
         * PublicExploreTripCard
         * @description Public directory card shown on TripTale Explore (`/explore`).
         */
        PublicExploreTripCard: {
            /** Cover Display Url */
            cover_display_url?: string | null;
            /** Cover Thumb Url */
            cover_thumb_url?: string | null;
            /** Creator Name */
            creator_name: string;
            /** Description */
            description?: string | null;
            /** End Date */
            end_date?: string | null;
            /** Og Description */
            og_description?: string | null;
            /** Og Title */
            og_title?: string | null;
            /**
             * Photo Count
             * @default 0
             */
            photo_count: number;
            /** Published At */
            published_at?: string | null;
            /** Share Slug */
            share_slug: string;
            /** Start Date */
            start_date?: string | null;
            /**
             * Stop Count
             * @default 0
             */
            stop_count: number;
            /** Title */
            title: string;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
        };
        /**
         * PublicTripBundleResponse
         * @description Read-only public trip payload served for `/t/[slug]` and Next.js OpenGraph.
         */
        PublicTripBundleResponse: {
            /** Highlights */
            highlights: components["schemas"]["HighlightCollectionResponse"][];
            /** Media */
            media: components["schemas"]["MediaItemResponse"][];
            /** Owner Name */
            owner_name: string;
            playback: components["schemas"]["TripPlaybackResponse"];
            share: components["schemas"]["TripShareSettingsResponse"];
            timeline: components["schemas"]["TripTimelineResponse"];
            trip: components["schemas"]["TripSummaryResponse"];
        };
        /**
         * RefreshRequest
         * @description Refresh or logout payload.
         */
        RefreshRequest: {
            /** Refresh Token */
            refresh_token: string;
        };
        /**
         * RegisterRequest
         * @description Email/password account registration payload.
         */
        RegisterRequest: {
            /** Display Name */
            display_name: string;
            /**
             * Email
             * Format: email
             */
            email: string;
            /** Password */
            password: string;
        };
        /**
         * ReorderIdsRequest
         * @description Explicitly reorder stops or chapters.
         */
        ReorderIdsRequest: {
            /** Ordered Ids */
            ordered_ids: string[];
        };
        /**
         * ReverseGeocodeResponse
         * @description Human-readable place name resolved for coordinates.
         */
        ReverseGeocodeResponse: {
            /** Display Name */
            display_name?: string | null;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Place Name */
            place_name: string;
        };
        /**
         * SelectiveZipRequest
         * @description Selective streaming ZIP export filtered by manual IDs, contributor, or day.
         */
        SelectiveZipRequest: {
            /** Archive Label */
            archive_label?: string | null;
            /** Contributor Id */
            contributor_id?: string | null;
            /**
             * Include Tagged
             * @default true
             */
            include_tagged: boolean;
            /** Local Date */
            local_date?: string | null;
            /** Media Ids */
            media_ids?: string[] | null;
        };
        /**
         * SplitStopRequest
         * @description Split selected media items out of a stop into a new subsequent stop.
         */
        SplitStopRequest: {
            /** Media Ids */
            media_ids: string[];
            /** New Title */
            new_title?: string | null;
        };
        /**
         * StopDetailResponse
         * @description Stop card with coordinates, smoothed route anchor, and ordered media.
         */
        StopDetailResponse: {
            /** Arrived At */
            arrived_at?: string | null;
            /** Chapter Id */
            chapter_id?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Departed At */
            departed_at?: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Is Manual Override */
            is_manual_override: boolean;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Media */
            media: components["schemas"]["MediaItemResponse"][];
            /** Place Name */
            place_name?: string | null;
            /** Smoothed Latitude */
            smoothed_latitude: number;
            /** Smoothed Longitude */
            smoothed_longitude: number;
            /** Sort Order */
            sort_order: number;
            /** Title */
            title: string;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * StopUpdateRequest
         * @description Update stop metadata, chapter assignment, or manual coordinates.
         */
        StopUpdateRequest: {
            /** Chapter Id */
            chapter_id?: string | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /** Place Name */
            place_name?: string | null;
            /** Title */
            title?: string | null;
        };
        /**
         * TimelineBuildRequest
         * @description Parameters for clustering placed media into timeline stops and day chapters.
         */
        TimelineBuildRequest: {
            /**
             * Auto Group Days
             * @default true
             */
            auto_group_days: boolean;
            /**
             * Max Distance Meters
             * @default 350
             */
            max_distance_meters: number;
            /**
             * Max Time Gap Minutes
             * @default 120
             */
            max_time_gap_minutes: number;
            /**
             * Rebuild Mode
             * @default preserve_manual
             * @enum {string}
             */
            rebuild_mode: "preserve_manual" | "reset_all";
        };
        /**
         * TimelineDownloadZipRequest
         * @description Selective ZIP download scoped by timeline stop, chapter, Personal Story, or IDs.
         */
        TimelineDownloadZipRequest: {
            /** Chapter Id */
            chapter_id?: string | null;
            /** Media Ids */
            media_ids?: string[] | null;
            /** Stop Id */
            stop_id?: string | null;
            /** Story User Id */
            story_user_id?: string | null;
        };
        /**
         * TokenPair
         * @description JWT access and refresh token pair.
         */
        TokenPair: {
            /** Access Token */
            access_token: string;
            /** Expires In Seconds */
            expires_in_seconds: number;
            /** Refresh Token */
            refresh_token: string;
            /**
             * Token Type
             * @default bearer
             */
            token_type: string;
        };
        /**
         * TripCreateRequest
         * @description Create a new trip.
         */
        TripCreateRequest: {
            /**
             * Default Timezone
             * @default UTC
             */
            default_timezone: string;
            /** Description */
            description?: string | null;
            /** End Date */
            end_date?: string | null;
            /** Start Date */
            start_date?: string | null;
            /** Title */
            title: string;
        };
        /**
         * TripDetailResponse
         * @description Full trip details including its member roster.
         */
        TripDetailResponse: {
            /** Members */
            members: components["schemas"]["TripMemberResponse"][];
            trip: components["schemas"]["TripSummaryResponse"];
        };
        /**
         * TripInviteCreateRequest
         * @description Create an invite code for a trip.
         */
        TripInviteCreateRequest: {
            /**
             * Expires In Hours
             * @default 168
             */
            expires_in_hours: number;
            /** Max Uses */
            max_uses?: number | null;
            /**
             * Role
             * @default contributor
             * @enum {string}
             */
            role: "contributor" | "viewer";
        };
        /**
         * TripInvitePreviewResponse
         * @description Preview information for an invite code before accepting.
         */
        TripInvitePreviewResponse: {
            /** Code */
            code: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Invalid Reason */
            invalid_reason?: string | null;
            /** Is Valid */
            is_valid: boolean;
            /**
             * Role
             * @enum {string}
             */
            role: "contributor" | "viewer";
            /** Trip Description */
            trip_description?: string | null;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /** Trip Title */
            trip_title: string;
        };
        /**
         * TripInviteResponse
         * @description Trip invite metadata.
         */
        TripInviteResponse: {
            /** Code */
            code: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Created By
             * Format: uuid
             */
            created_by: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Max Uses */
            max_uses?: number | null;
            /** Revoked At */
            revoked_at?: string | null;
            /**
             * Role
             * @enum {string}
             */
            role: "contributor" | "viewer";
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /** Use Count */
            use_count: number;
        };
        /**
         * TripMemberResponse
         * @description Trip member entry hydrated with user summary metadata.
         */
        TripMemberResponse: {
            /** Avatar Url */
            avatar_url?: string | null;
            /** Display Name */
            display_name: string;
            /** Email */
            email: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Joined At
             * Format: date-time
             */
            joined_at: string;
            /**
             * Role
             * @enum {string}
             */
            role: "owner" | "contributor" | "viewer";
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
        };
        /**
         * TripMemberRoleUpdateRequest
         * @description Request to update a trip member's role.
         */
        TripMemberRoleUpdateRequest: {
            /**
             * Role
             * @enum {string}
             */
            role: "owner" | "contributor" | "viewer";
        };
        /**
         * TripPlaybackResponse
         * @description Complete animated map playback payload: smoothed route GeoJSON, stops, and photo markers.
         */
        TripPlaybackResponse: {
            bounds?: components["schemas"]["PlaybackBounds"] | null;
            /** Chapters */
            chapters: components["schemas"]["ChapterResponse"][];
            /** Default Timezone */
            default_timezone: string;
            route_geojson: components["schemas"]["PlaybackRouteFeatureCollection"];
            /** Stops */
            stops: components["schemas"]["PlaybackStopMarker"][];
            /** Total Stops */
            total_stops: number;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
        };
        /**
         * TripShareSettingsResponse
         * @description Trip visibility settings, public URL slug, and OpenGraph preview metadata.
         */
        TripShareSettingsResponse: {
            /** Allow Downloads */
            allow_downloads: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Og Description */
            og_description?: string | null;
            /** Og Title */
            og_title?: string | null;
            /** Published At */
            published_at?: string | null;
            /** Share Slug */
            share_slug?: string | null;
            /** Shared Media Ids */
            shared_media_ids?: string[] | null;
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Visibility
             * @enum {string}
             */
            visibility: "private" | "group" | "public";
        };
        /**
         * TripShareSettingsUpdateRequest
         * @description Owner update request for trip visibility, selective photos, slug, downloads, or OG copy.
         */
        TripShareSettingsUpdateRequest: {
            /** Allow Downloads */
            allow_downloads?: boolean | null;
            /** Og Description */
            og_description?: string | null;
            /** Og Title */
            og_title?: string | null;
            /** Share Slug */
            share_slug?: string | null;
            /** Shared Media Ids */
            shared_media_ids?: string[] | null;
            /** Visibility */
            visibility?: ("private" | "group" | "public") | null;
        };
        /**
         * TripSummaryResponse
         * @description Summary of a trip from the caller's perspective.
         */
        TripSummaryResponse: {
            /** Cover Display Url */
            cover_display_url?: string | null;
            /** Cover Media Id */
            cover_media_id?: string | null;
            /** Cover Thumb Url */
            cover_thumb_url?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Default Timezone */
            default_timezone: string;
            /** Description */
            description?: string | null;
            /** End Date */
            end_date?: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Member Count */
            member_count: number;
            /**
             * My Role
             * @enum {string}
             */
            my_role: "owner" | "contributor" | "viewer";
            /**
             * Owner Id
             * Format: uuid
             */
            owner_id: string;
            /** Start Date */
            start_date?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "archived";
            /** Title */
            title: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * TripTimelineResponse
         * @description Complete unified timeline payload for a trip.
         */
        TripTimelineResponse: {
            /** Chapters */
            chapters: components["schemas"]["ChapterResponse"][];
            /** Contributors */
            contributors: components["schemas"]["ContributorSummary"][];
            /** Default Timezone */
            default_timezone: string;
            /** Placed Media Count */
            placed_media_count: number;
            /** Stops */
            stops: components["schemas"]["StopDetailResponse"][];
            /**
             * Trip Id
             * Format: uuid
             */
            trip_id: string;
            /** Unassigned Placed Count */
            unassigned_placed_count: number;
        };
        /**
         * TripUpdateRequest
         * @description Update trip metadata, status, or cover media.
         */
        TripUpdateRequest: {
            /** Cover Media Id */
            cover_media_id?: string | null;
            /** Default Timezone */
            default_timezone?: string | null;
            /** Description */
            description?: string | null;
            /** End Date */
            end_date?: string | null;
            /** Start Date */
            start_date?: string | null;
            /** Status */
            status?: ("active" | "archived") | null;
            /** Title */
            title?: string | null;
        };
        /**
         * UpdateFaceClusterRequest
         * @description Name, link to a trip member, or dismiss/restore a detected face cluster.
         */
        UpdateFaceClusterRequest: {
            /** Display Label */
            display_label?: string | null;
            /** Is Dismissed */
            is_dismissed?: boolean | null;
            /** User Id */
            user_id?: string | null;
        };
        /**
         * UpdateProfileRequest
         * @description Profile update payload.
         */
        UpdateProfileRequest: {
            /** Avatar Url */
            avatar_url?: string | null;
            /** Display Name */
            display_name?: string | null;
        };
        /**
         * UserProfile
         * @description Authenticated user profile DTO.
         */
        UserProfile: {
            /** Avatar Url */
            avatar_url?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Display Name */
            display_name: string;
            /**
             * Email
             * Format: email
             */
            email: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Is Active */
            is_active: boolean;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Context */
            ctx?: Record<string, never>;
            /** Input */
            input?: unknown;
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    getAvatarImage: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                filename: string;
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    loginUser: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logoutUser: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefreshRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getCurrentUserProfile: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserProfile"];
                };
            };
        };
    };
    updateCurrentUserProfile: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateProfileRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserProfile"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    uploadCurrentUserAvatar: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_uploadCurrentUserAvatar"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserProfile"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refreshSession: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefreshRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    registerUser: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RegisterRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getApiV1Health: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
    deleteHighlightCollection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateHighlightCollection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HighlightCollectionUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HighlightCollectionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    generateHighlightExport: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GenerateExportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportArtifactResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deleteHighlightArtifact: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    downloadHighlightArtifact: {
        parameters: {
            query?: {
                exp?: number | null;
                inline?: boolean;
                sig?: string | null;
            };
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listTripHighlights: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HighlightCollectionResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    createHighlightCollection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HighlightCollectionCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HighlightCollectionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    autoCreateHighlightReel: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AutoReelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HighlightCollectionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deleteMediaItem: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                media_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateMediaItem: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                media_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MediaUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaItemResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resolveMediaDuplicate: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                media_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DuplicateDecisionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaItemResponse"] | null;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    setTripCoverFromMedia: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                media_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    addMediaPersonTag: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                media_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PersonTagCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaItemResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    removeMediaPersonTag: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                media_id: string;
                tag_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaItemResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getMediaVariant: {
        parameters: {
            query?: {
                exp?: number | null;
                sig?: string | null;
            };
            header?: never;
            path: {
                media_id: string;
                variant_type: "original" | "display" | "thumb" | "poster" | "transcoded_720p";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getFaceCrop: {
        parameters: {
            query?: {
                exp?: number | null;
                sig?: string | null;
            };
            header?: never;
            path: {
                face_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reverseGeocodePlace: {
        parameters: {
            query: {
                lat: number;
                lon: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReverseGeocodeResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    searchPlaces: {
        parameters: {
            query: {
                q: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlaceSearchResult"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listTripMedia: {
        parameters: {
            query?: {
                face_cluster_id?: string | null;
                include_hidden?: boolean;
                rescue_only?: boolean;
                story_user_id?: string | null;
                uploader_id?: string | null;
            };
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaItemResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    analyzeTripFaces: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnalyzeFacesRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalyzeFacesResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    batchDeleteTripMedia: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BatchMediaIdsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchDeleteResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    downloadTripMediaZip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SelectiveZipRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listTripFaceClusters: {
        parameters: {
            query?: {
                include_dismissed?: boolean;
            };
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FaceClusterResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateFaceCluster: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cluster_id: string;
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateFaceClusterRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FaceClusterResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mergeFaceClusters: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MergeFaceClustersRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FaceClusterResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    batchRescueTripMedia: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BatchRescueRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaItemResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    uploadTripMedia: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_uploadTripMedia"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MediaUploadBatchResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listPublicExploreTrips: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PublicExploreTripCard"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getPublicTripBySlug: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PublicTripBundleResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    downloadPublicTripZip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SelectiveZipRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getTripShareSettings: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripShareSettingsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateTripShareSettings: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TripShareSettingsUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripShareSettingsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deleteTimelineChapter: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chapter_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateTimelineChapter: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chapter_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChapterUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateTimelineStop: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stop_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StopUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    splitTimelineStop: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stop_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SplitStopRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getTripTimeline: {
        parameters: {
            query?: {
                story_user_id?: string | null;
            };
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    buildTripTimeline: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TimelineBuildRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    createTimelineChapter: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChapterCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    autoGroupDayChapters: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reorderTimelineChapters: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReorderIdsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    downloadTimelineZip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TimelineDownloadZipRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getTripPlayback: {
        parameters: {
            query?: {
                story_user_id?: string | null;
            };
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripPlaybackResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mergeTimelineStops: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MergeStopsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reorderTimelineStops: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReorderIdsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripTimelineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listTrips: {
        parameters: {
            query?: {
                status?: "active" | "archived" | "all";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripSummaryResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    createTrip: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TripCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getTripDetail: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deleteTrip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateTrip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TripUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    archiveTrip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listTripInvites: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripInviteResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    createTripInvite: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TripInviteCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripInviteResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revokeTripInvite: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                invite_id: string;
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    removeTripMember: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                member_user_id: string;
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    updateTripMemberRole: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                member_user_id: string;
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TripMemberRoleUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripMemberResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restoreTrip: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    previewTripInvite: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripInvitePreviewResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    acceptTripInvite: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TripDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    getHealth: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
}
