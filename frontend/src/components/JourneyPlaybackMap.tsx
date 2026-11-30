"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  Compass,
  Expand,
  Image as ImageIcon,
  Keyboard,
  MapPin,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  User,
} from "lucide-react";
import type { GeoJSONSource, Map as MapLibreMap, Marker as MapLibreMarker } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  resolveApiAssetUrl,
  type PlaybackMediaMarker,
  type PlaybackStopMarker,
  type TripPlaybackResponse,
} from "@/lib/api-client";
import {
  MAPLIBRE_VECTOR_STYLE,
  OSM_FALLBACK_TILE_URL,
  buildCurvedCorridor,
  computeGlideAndDwell,
  easeInOutCubic,
  enforceEnglishMapLabels,
  hasWebGL2Support,
  haversineMeters,
  interpolateRouteProgress,
  lonLatToWorldPixel,
  zoomForDistanceMeters,
} from "@/lib/map-geometry";
import {
  motionDurations,
  motionEasings,
  reducedMotionTransition,
} from "@/lib/motion-tokens";

interface JourneyPlaybackMapProps {
  playback: TripPlaybackResponse | null;
  activeStopId: string | null;
  stopFocusTick?: number;
  onSelectStop: (stopId: string, options?: { scrollToCard?: boolean }) => void;
  onOpenPhoto?: (mediaId: string, stopId: string) => void;
  expanded?: boolean;
  onToggleExpand?: () => void;
}

type PlaybackSpeed = 1 | 2 | 4;
const BASE_STEPS_PER_SECOND = 0.34;
const GLIDE_RATIO = 0.56;

interface PlaybackFrame {
  frameIndex: number;
  stopIndex: number;
  stop: PlaybackStopMarker;
  momentIndex: number;
  marker: PlaybackMediaMarker | null;
  coordinate: [number, number];
}

function formatStopTimestamp(iso: string | null | undefined, timeZone: string): string {
  if (!iso) {
    return "Time unset";
  }
  try {
    return new Intl.DateTimeFormat(undefined, {
      timeZone,
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    }).format(new Date(iso));
  } catch {
    return new Date(iso).toLocaleString();
  }
}

function buildLineGeoJson(coords: [number, number][]) {
  return {
    type: "FeatureCollection" as const,
    features:
      coords.length >= 2
        ? [
            {
              type: "Feature" as const,
              geometry: {
                type: "LineString" as const,
                coordinates: coords,
              },
              properties: {},
            },
          ]
        : [],
  };
}

function buildHeadGeoJson(coord: [number, number] | null) {
  return {
    type: "FeatureCollection" as const,
    features: coord
      ? [
          {
            type: "Feature" as const,
            geometry: {
              type: "Point" as const,
              coordinates: coord,
            },
            properties: {},
          },
        ]
      : [],
  };
}

interface SlippyPlaybackCanvasProps {
  stops: PlaybackStopMarker[];
  corridorCoords: [number, number][];
  lineCoords: [number, number][];
  headCoord: [number, number] | null;
  activeIdx: number;
  onMarkerClick: (idx: number) => void;
}

function SlippyPlaybackCanvas({
  stops,
  corridorCoords,
  lineCoords,
  headCoord,
  activeIdx,
  onMarkerClick,
}: SlippyPlaybackCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [size, setSize] = useState({ width: 720, height: 420 });

  useEffect(() => {
    const el = containerRef.current;
    if (!el) {
      return;
    }
    const update = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setSize({ width: rect.width, height: rect.height });
      }
    };
    update();
    const obs = new ResizeObserver(update);
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const focusStop = stops[activeIdx] ?? stops[0];
  const centerLat = headCoord ? headCoord[1] : (focusStop?.latitude ?? 25.0);
  const centerLon = headCoord ? headCoord[0] : (focusStop?.longitude ?? 10.0);
  const zoom = useMemo(() => {
    if (stops.length <= 1) {
      return 13;
    }
    const lats = stops.map((s) => s.latitude);
    const lons = stops.map((s) => s.longitude);
    const maxSpan = Math.max(
      Math.max(...lats) - Math.min(...lats),
      Math.max(...lons) - Math.min(...lons),
    );
    if (maxSpan < 0.03) return 14;
    if (maxSpan < 0.12) return 12;
    if (maxSpan < 0.5) return 10;
    if (maxSpan < 2.2) return 8;
    if (maxSpan < 9) return 6;
    return 4;
  }, [stops]);

  const centerPx = lonLatToWorldPixel(centerLon, centerLat, zoom);
  const topLeftX = centerPx.x - size.width / 2;
  const topLeftY = centerPx.y - size.height / 2;

  const worldTiles = 2 ** zoom;
  const startTileX = Math.floor(topLeftX / 256);
  const endTileX = Math.floor((topLeftX + size.width) / 256);
  const startTileY = Math.max(0, Math.floor(topLeftY / 256));
  const endTileY = Math.min(worldTiles - 1, Math.floor((topLeftY + size.height) / 256));

  const tiles: { key: string; url: string; left: number; top: number }[] = [];
  for (let tx = startTileX; tx <= endTileX; tx++) {
    const wrappedX = ((tx % worldTiles) + worldTiles) % worldTiles;
    for (let ty = startTileY; ty <= endTileY; ty++) {
      tiles.push({
        key: `${zoom}-${tx}-${ty}`,
        url: OSM_FALLBACK_TILE_URL.replace("{z}", String(zoom))
          .replace("{x}", String(wrappedX))
          .replace("{y}", String(ty)),
        left: tx * 256 - topLeftX,
        top: ty * 256 - topLeftY,
      });
    }
  }

  const toScreen = (lon: number, lat: number) => {
    const p = lonLatToWorldPixel(lon, lat, zoom);
    return { x: p.x - topLeftX, y: p.y - topLeftY };
  };

  const fullPoints = corridorCoords
    .map(([lon, lat]) => {
      const pt = toScreen(lon, lat);
      return `${pt.x},${pt.y}`;
    })
    .join(" ");

  const progressPoints = lineCoords
    .map(([lon, lat]) => {
      const pt = toScreen(lon, lat);
      return `${pt.x},${pt.y}`;
    })
    .join(" ");

  const headPt = headCoord ? toScreen(headCoord[0], headCoord[1]) : null;

  return (
    <div
      ref={containerRef}
      className="relative h-full w-full overflow-hidden bg-stone-200 select-none"
    >
      {tiles.map((t) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={t.key}
          src={t.url}
          alt=""
          draggable={false}
          style={{
            position: "absolute",
            left: t.left,
            top: t.top,
            width: 256,
            height: 256,
          }}
          className="pointer-events-none max-w-none opacity-95"
        />
      ))}

      <svg className="pointer-events-none absolute inset-0 h-full w-full">
        {corridorCoords.length >= 2 && (
          <polyline
            fill="none"
            stroke="#57534e"
            strokeOpacity={0.45}
            strokeWidth={3}
            strokeDasharray="6 6"
            strokeLinecap="round"
            strokeLinejoin="round"
            points={fullPoints}
          />
        )}
        {lineCoords.length >= 2 && (
          <polyline
            fill="none"
            stroke="#bf4e34"
            strokeWidth={4.5}
            strokeLinecap="round"
            strokeLinejoin="round"
            points={progressPoints}
          />
        )}
        {headPt && (
          <>
            <circle cx={headPt.x} cy={headPt.y} r={12} fill="#bf4e34" fillOpacity={0.22} />
            <circle
              cx={headPt.x}
              cy={headPt.y}
              r={6.5}
              fill="#bf4e34"
              stroke="#ffffff"
              strokeWidth={2.5}
            />
          </>
        )}
      </svg>

      {stops.map((stop, idx) => {
        const pt = toScreen(stop.longitude, stop.latitude);
        const isActive = idx === activeIdx;
        return (
          <div
            key={stop.id}
            style={{ left: pt.x, top: pt.y, transform: "translate(-50%, -50%)" }}
            className={`absolute ${isActive ? "z-20" : "z-10"}`}
          >
            <button
              type="button"
              onClick={() => onMarkerClick(idx)}
              aria-label={`Focus ${stop.place_name || stop.title}`}
              className={`relative flex h-7 w-7 items-center justify-center rounded-full border-2 text-[11px] font-bold shadow-md transition-colors ${
                isActive
                  ? "border-white bg-[var(--accent-terracotta)] text-white ring-4 ring-[var(--accent-terracotta)]/30"
                  : "border-white bg-stone-900/90 text-white hover:bg-[var(--accent-terracotta)]"
              }`}
            >
              {idx + 1}
              {stop.photo_count > 1 && (
                <span className="pointer-events-none absolute -top-2 -right-2 inline-flex h-4 min-w-4 items-center justify-center rounded-full border border-white bg-amber-600 px-1 text-[9px] font-bold text-white shadow-xs">
                  {stop.photo_count}
                </span>
              )}
            </button>
          </div>
        );
      })}
    </div>
  );
}

export function JourneyPlaybackMap({
  playback,
  activeStopId,
  stopFocusTick = 0,
  onSelectStop,
  onOpenPhoto,
  expanded = false,
  onToggleExpand,
}: JourneyPlaybackMapProps) {
  const prefersReducedMotion = useReducedMotion();
  const stops = useMemo(() => playback?.stops ?? [], [playback]);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const mapLoadedRef = useRef(false);
  // Inner <button> references — never touch the outer MapLibre Marker wrapper transform!
  const pinButtonsRef = useRef<Map<string, HTMLButtonElement>>(new Map());
  const markersRef = useRef<MapLibreMarker[]>([]);
  const stepTweenRafRef = useRef<number | null>(null);

  const [useFallbackMap, setUseFallbackMap] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<PlaybackSpeed>(1);
  // Continuous visual position across frames [0 .. frames.length - 1]
  const [visualPos, setVisualPos] = useState(0);
  // Active card frame index shown in the showcase (advances synchronously with camera arrival)
  const [activeFrameIdx, setActiveFrameIdx] = useState(0);
  const [photoDirection, setPhotoDirection] = useState<1 | -1>(1);

  const routeCoords = useMemo<[number, number][]>(
    () => stops.map((s) => [s.longitude, s.latitude]),
    [stops],
  );
  const corridorCoords = useMemo(() => buildCurvedCorridor(routeCoords), [routeCoords]);

  const frames = useMemo<PlaybackFrame[]>(() => {
    const list: PlaybackFrame[] = [];
    stops.forEach((stop, stopIndex) => {
      if (stop.markers.length > 0) {
        stop.markers.forEach((marker, momentIndex) => {
          list.push({
            frameIndex: list.length,
            stopIndex,
            stop,
            momentIndex,
            marker,
            coordinate: [marker.longitude, marker.latitude],
          });
        });
      } else {
        list.push({
          frameIndex: list.length,
          stopIndex,
          stop,
          momentIndex: 0,
          marker: null,
          coordinate: [stop.longitude, stop.latitude],
        });
      }
    });
    return list;
  }, [stops]);

  const stopFirstFrameIndex = useMemo(() => {
    const map = new Map<number, number>();
    frames.forEach((f) => {
      if (!map.has(f.stopIndex)) {
        map.set(f.stopIndex, f.frameIndex);
      }
    });
    return map;
  }, [frames]);

  const maxFrameIdx = Math.max(0, frames.length - 1);
  const safeFrameIdx = frames.length === 0 ? 0 : Math.min(maxFrameIdx, activeFrameIdx);
  const activeFrame = frames[safeFrameIdx] ?? null;
  const activeIdx = activeFrame?.stopIndex ?? 0;
  const activeStop = activeFrame?.stop ?? null;
  const activeMoment = activeFrame?.marker ?? null;

  // Map continuous frame-space progress [0 .. frames.length - 1] onto stop-space [0 .. stops.length - 1]
  // so route-progress & travel-head stay 100% locked to the numbered stop pins and corridor.
  const frameToStopProgress = useCallback(
    (framePos: number) => {
      if (frames.length === 0 || stops.length <= 1) {
        return 0;
      }
      const clamped = Math.max(0, Math.min(frames.length - 1, framePos));
      const baseIdx = Math.min(frames.length - 1, Math.floor(clamped));
      const nextIdx = Math.min(frames.length - 1, baseIdx + 1);
      const baseStopIdx = frames[baseIdx].stopIndex;
      const nextStopIdx = frames[nextIdx].stopIndex;
      if (nextStopIdx === baseStopIdx) {
        return baseStopIdx;
      }
      const frac = clamped - baseIdx;
      return baseStopIdx + (nextStopIdx - baseStopIdx) * frac;
    },
    [frames, stops.length],
  );

  const [stopPos, setStopPos] = useState(0);
  const stopPosRef = useRef(0);
  stopPosRef.current = stopPos;

  const { lineCoords, headCoord } = useMemo(
    () => interpolateRouteProgress(routeCoords, stopPos),
    [routeCoords, stopPos],
  );

  const stopZooms = useMemo(() => {
    return stops.map((s, stopIdx) => {
      const neighbors: number[] = [];
      if (stopIdx > 0) {
        const p = stops[stopIdx - 1];
        neighbors.push(haversineMeters(p.latitude, p.longitude, s.latitude, s.longitude));
      }
      if (stopIdx < stops.length - 1) {
        const n = stops[stopIdx + 1];
        neighbors.push(haversineMeters(s.latitude, s.longitude, n.latitude, n.longitude));
      }
      if (neighbors.length === 0) {
        return 14.8;
      }
      const nearest = Math.min(...neighbors);
      return Math.max(12.2, Math.min(15.6, zoomForDistanceMeters(nearest) + 0.6));
    });
  }, [stops]);

  const computeTargetZoom = useCallback(
    (frameIndex: number) => {
      const target = frames[frameIndex];
      const stopIdx = target?.stopIndex ?? 0;
      return stopZooms[stopIdx] ?? 14.5;
    },
    [frames, stopZooms],
  );

  /**
   * Synchronize camera center, scenic arc zoom pull-out, pitch, bearing,
   * glowing trail, and moving circle on the exact same VSync frame so the map
   * never fights or lags behind the traveler marker.
   */
  const syncCameraToStopProgress = useCallback(
    (nextStopPos: number, headCoord: [number, number] | null, frameIndexHint?: number) => {
      const map = mapRef.current;
      if (!map || !mapLoadedRef.current || !headCoord || stops.length === 0) {
        return;
      }
      const maxIdx = Math.max(0, stops.length - 1);
      const clamped = Math.max(0, Math.min(maxIdx, nextStopPos));
      const baseIdx = Math.min(maxIdx, Math.floor(clamped));
      const nextIdx = Math.min(maxIdx, baseIdx + 1);
      const localT = clamped - baseIdx;

      const z0 = stopZooms[baseIdx] ?? 14.2;
      const z1 = stopZooms[nextIdx] ?? z0;
      const s0 = stops[baseIdx];
      const s1 = stops[nextIdx];
      const legDist = s0 && s1 ? haversineMeters(s0.latitude, s0.longitude, s1.latitude, s1.longitude) : 0;
      const pullOut =
        legDist > 20000
          ? 2.4
          : legDist > 4000
            ? 1.45
            : legDist > 700
              ? 0.72
              : legDist > 80
                ? 0.28
                : 0;
      const microBreath = frameIndexHint !== undefined && frameIndexHint % 2 === 1 ? 0.2 : 0;
      const zoom = z0 * (1 - localT) + z1 * localT - Math.sin(Math.PI * localT) * pullOut + microBreath;

      const b0 = baseIdx % 2 === 0 ? -5 : 5;
      const b1 = nextIdx % 2 === 0 ? -5 : 5;
      const bearing = b0 * (1 - localT) + b1 * localT;

      map.stop();
      map.jumpTo({
        center: headCoord,
        zoom,
        pitch: prefersReducedMotion ? 0 : 26,
        bearing: prefersReducedMotion ? 0 : bearing,
      });
    },
    [stops, stopZooms, prefersReducedMotion],
  );

  const flyToFrame = useCallback(
    (frameIndex: number, _fromFrameIndex?: number, durationMs?: number) => {
      const map = mapRef.current;
      const frame = frames[frameIndex];
      if (!map || !mapLoadedRef.current || !frame) {
        return;
      }
      const lon = frame.stop.longitude;
      const lat = frame.stop.latitude;
      const targetZoom = computeTargetZoom(frameIndex);

      if (prefersReducedMotion) {
        map.jumpTo({ center: [lon, lat], zoom: targetZoom, pitch: 0 });
        return;
      }

      map.easeTo({
        center: [lon, lat],
        zoom: frameIndex % 2 === 0 ? targetZoom : Math.min(16.0, targetZoom + 0.28),
        pitch: 26,
        bearing: frameIndex % 2 === 0 ? -5 : 5,
        duration: durationMs ?? 620,
        essential: true,
      });
    },
    [frames, computeTargetZoom, prefersReducedMotion],
  );

  const fitFullRoute = useCallback(() => {
    const map = mapRef.current;
    const bounds = playback?.bounds;
    if (!map || !mapLoadedRef.current || !bounds) {
      return;
    }
    const isSinglePoint =
      Math.abs(bounds.max_longitude - bounds.min_longitude) < 0.0005 &&
      Math.abs(bounds.max_latitude - bounds.min_latitude) < 0.0005;

    if (isSinglePoint) {
      map.easeTo({
        center: [bounds.min_longitude, bounds.min_latitude],
        zoom: 14.5,
        pitch: 18,
        bearing: 0,
        duration: prefersReducedMotion ? 0 : motionDurations.normal * 1000,
      });
      return;
    }

    map.fitBounds(
      [
        [bounds.min_longitude, bounds.min_latitude],
        [bounds.max_longitude, bounds.max_latitude],
      ],
      {
        padding: { top: 64, bottom: 64, left: 64, right: 64 },
        maxZoom: 14.2,
        pitch: 10,
        bearing: 0,
        duration: prefersReducedMotion ? 0 : motionDurations.story * 1000,
      },
    );
  }, [playback?.bounds, prefersReducedMotion]);

  const pushMapGeoJson = useCallback(
    (nextStopPos: number, syncCamera = false, frameIndexHint?: number) => {
      const { lineCoords: nextLine, headCoord: nextHead } = interpolateRouteProgress(
        routeCoords,
        nextStopPos,
      );
      const map = mapRef.current;
      if (map && mapLoadedRef.current) {
        const progressSrc = map.getSource("route-progress") as GeoJSONSource | undefined;
        progressSrc?.setData(buildLineGeoJson(nextLine));

        const headSrc = map.getSource("travel-head") as GeoJSONSource | undefined;
        headSrc?.setData(buildHeadGeoJson(nextHead));

        if (syncCamera) {
          syncCameraToStopProgress(nextStopPos, nextHead, frameIndexHint);
        }
      }
    },
    [routeCoords, syncCameraToStopProgress],
  );

  const cancelStepTween = useCallback(() => {
    if (stepTweenRafRef.current !== null) {
      cancelAnimationFrame(stepTweenRafRef.current);
      stepTweenRafRef.current = null;
    }
  }, []);

  // Live refs so manual tweens & RAF playback always transition smoothly from current spot.
  const visualPosRef = useRef(0);
  visualPosRef.current = visualPos;
  const activeFrameIdxRef = useRef(0);
  activeFrameIdxRef.current = safeFrameIdx;

  /**
   * Smoothly glide the circle along `routeCoords` (locked to numbered stop pins) and fly camera.
   */
  const glideToFrame = useCallback(
    (targetIdx: number, notifyParent = true) => {
      if (frames.length === 0) {
        return;
      }
      const clamped = Math.max(0, Math.min(frames.length - 1, targetIdx));
      const target = frames[clamped];
      if (!target) {
        return;
      }

      const startStopPos = stopPosRef.current;
      const targetStopPos = target.stopIndex;
      const fromIdx = activeFrameIdxRef.current;
      setPlaying(false);
      cancelStepTween();
      setPhotoDirection(clamped >= fromIdx ? 1 : -1);
      setActiveFrameIdx(clamped);
      visualPosRef.current = clamped;
      setVisualPos(clamped);

      if (notifyParent && target.stop.id !== prevExternalStopRef.current) {
        prevExternalStopRef.current = target.stop.id;
        onSelectStop(target.stop.id, { scrollToCard: true });
      }

      const fromStop = frames[fromIdx]?.stop ?? target.stop;
      const legDist = haversineMeters(
        fromStop.latitude,
        fromStop.longitude,
        target.stop.latitude,
        target.stop.longitude,
      );

      if (prefersReducedMotion || Math.abs(targetStopPos - startStopPos) < 0.005) {
        stopPosRef.current = targetStopPos;
        setStopPos(targetStopPos);
        pushMapGeoJson(targetStopPos, false);
        flyToFrame(clamped, fromIdx, prefersReducedMotion ? 0 : 560);
        return;
      }

      const tweenMs = legDist > 12000 ? 1150 : legDist > 2000 ? 920 : 720;
      const t0 = performance.now();
      let lastReactTs = 0;
      const step = (now: number) => {
        const rawT = Math.min(1, (now - t0) / tweenMs);
        const eased = easeInOutCubic(rawT);
        const curStop = startStopPos + (targetStopPos - startStopPos) * eased;
        stopPosRef.current = curStop;
        // Update GeoJSON trail, traveler dot, and map camera together at 60fps!
        pushMapGeoJson(curStop, true, clamped);
        if (useFallbackMap || rawT >= 1 || now - lastReactTs >= 48) {
          lastReactTs = now;
          setStopPos(curStop);
        }
        if (rawT < 1) {
          stepTweenRafRef.current = requestAnimationFrame(step);
        } else {
          stepTweenRafRef.current = null;
        }
      };
      stepTweenRafRef.current = requestAnimationFrame(step);
    },
    [
      frames,
      cancelStepTween,
      flyToFrame,
      onSelectStop,
      prefersReducedMotion,
      pushMapGeoJson,
      useFallbackMap,
    ],
  );

  const prevExternalStopRef = useRef<string | null>(null);
  const prevFocusTickRef = useRef<number>(stopFocusTick);

  // Detect WebGL2 availability client-side without SSR mismatch.
  useEffect(() => {
    setUseFallbackMap(!hasWebGL2Support());
  }, []);

  // Sync external timeline card clicks -> smoothly glide map & circle to the selected stop.
  useEffect(() => {
    if (!activeStopId || stops.length === 0) {
      return;
    }
    const tickChanged = stopFocusTick !== prevFocusTickRef.current;
    if (prevExternalStopRef.current === activeStopId && !tickChanged) {
      return;
    }
    prevFocusTickRef.current = stopFocusTick;
    const isInitialMount = prevExternalStopRef.current === null && !tickChanged;
    prevExternalStopRef.current = activeStopId;

    const targetStopIdx = stops.findIndex((s) => s.id === activeStopId);
    if (targetStopIdx < 0) {
      return;
    }
    const targetFrame = stopFirstFrameIndex.get(targetStopIdx) ?? 0;
    if (isInitialMount) {
      // On initial open, fitFullRoute() frames the whole journey; snap position cleanly to Stop 1.
      visualPosRef.current = targetFrame;
      stopPosRef.current = targetStopIdx;
      setVisualPos(targetFrame);
      setStopPos(targetStopIdx);
      setActiveFrameIdx(targetFrame);
      return;
    }
    glideToFrame(targetFrame, false);
  }, [activeStopId, stopFocusTick, stops, stopFirstFrameIndex, glideToFrame]);

  useEffect(() => {
    if (frames.length === 0) {
      setPlaying(false);
      setVisualPos(0);
      setActiveFrameIdx(0);
      return;
    }
    if (activeFrameIdx > frames.length - 1) {
      setVisualPos(0);
      setActiveFrameIdx(0);
    }
  }, [frames.length, activeFrameIdx]);

  const onSelectStopRef = useRef(onSelectStop);
  onSelectStopRef.current = onSelectStop;
  const glideToFrameRef = useRef(glideToFrame);
  glideToFrameRef.current = glideToFrame;

  // Initialize interactive MapLibre GL JS instance once per stops/mode mount.
  useEffect(() => {
    if (useFallbackMap || !mapContainerRef.current || stops.length === 0) {
      return;
    }

    let disposed = false;
    let mapInstance: MapLibreMap | null = null;
    let resizeObserver: ResizeObserver | null = null;

    const init = async () => {
      try {
        const maplibregl = await import("maplibre-gl");
        if (disposed || !mapContainerRef.current) {
          return;
        }
        maplibregl.setWorkerUrl(`${window.location.origin}/maplibre-gl-worker.mjs`);

        const first = stops[0];
        const createdMap = new maplibregl.Map({
          container: mapContainerRef.current,
          style: MAPLIBRE_VECTOR_STYLE,
          center: [first.longitude, first.latitude],
          zoom: 12.5,
          pitch: 12,
        });
        mapInstance = createdMap;
        mapRef.current = createdMap;
        createdMap.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");

        createdMap.once("styledata", () => {
          enforceEnglishMapLabels(createdMap);
        });

        createdMap.on("error", (ev) => {
          const msg = ev?.error?.message || "";
          if (msg.toLowerCase().includes("webgl") || msg.toLowerCase().includes("worker")) {
            setUseFallbackMap(true);
          }
        });

        createdMap.on("load", () => {
          if (disposed) {
            return;
          }
          mapLoadedRef.current = true;
          enforceEnglishMapLabels(createdMap);

          createdMap.addSource("route-full", {
            type: "geojson",
            data: buildLineGeoJson(corridorCoords),
          });
          createdMap.addLayer({
            id: "route-full-line",
            type: "line",
            source: "route-full",
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-color": "#78716c",
              "line-width": 2.6,
              "line-opacity": 0.38,
              "line-dasharray": [2, 2],
            },
          });

          createdMap.addSource("route-progress", {
            type: "geojson",
            data: buildLineGeoJson([]),
          });
          createdMap.addLayer({
            id: "route-progress-glow",
            type: "line",
            source: "route-progress",
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-color": "#bf4e34",
              "line-width": 10,
              "line-opacity": 0.22,
            },
          });
          createdMap.addLayer({
            id: "route-progress-line",
            type: "line",
            source: "route-progress",
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-color": "#bf4e34",
              "line-width": 4.2,
            },
          });

          createdMap.addSource("travel-head", {
            type: "geojson",
            data: buildHeadGeoJson(routeCoords[0] ?? null),
          });
          createdMap.addLayer({
            id: "travel-head-ring",
            type: "circle",
            source: "travel-head",
            paint: {
              "circle-radius": 14,
              "circle-color": "#bf4e34",
              "circle-opacity": 0.24,
              "circle-pitch-alignment": "map",
            },
          });
          createdMap.addLayer({
            id: "travel-head-dot",
            type: "circle",
            source: "travel-head",
            paint: {
              "circle-radius": 6.5,
              "circle-color": "#bf4e34",
              "circle-stroke-color": "#ffffff",
              "circle-stroke-width": 2.5,
              "circle-pitch-alignment": "map",
            },
          });

          // Clean, zero-flicker waypoint markers (MapLibre owns wrapper transform, we style inner button)
          const nextBtnMap = new Map<string, HTMLButtonElement>();
          const createdMarkers: MapLibreMarker[] = [];

          stops.forEach((stop, idx) => {
            const wrapper = document.createElement("div");
            wrapper.className = "pointer-events-auto";

            const inner = document.createElement("div");
            inner.className = "relative";

            const dotBtn = document.createElement("button");
            dotBtn.type = "button";
            dotBtn.textContent = String(idx + 1);
            dotBtn.setAttribute("aria-label", `Stop ${idx + 1}: ${stop.place_name || stop.title}`);
            dotBtn.className =
              "flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border-2 border-white bg-stone-900/90 text-[11px] font-bold text-white shadow-md transition-colors duration-200 hover:bg-[#bf4e34] focus:outline-none";

            dotBtn.addEventListener("click", (ev) => {
              ev.stopPropagation();
              const targetFrame = stopFirstFrameIndex.get(idx) ?? 0;
              glideToFrameRef.current(targetFrame, true);
            });

            inner.appendChild(dotBtn);

            if (stop.photo_count > 1) {
              const countBadge = document.createElement("span");
              countBadge.textContent = String(stop.photo_count);
              countBadge.title = `${stop.photo_count} grouped photos`;
              countBadge.className =
                "pointer-events-none absolute -top-2 -right-2 inline-flex h-4 min-w-4 items-center justify-center rounded-full border border-white bg-amber-600 px-1 text-[9px] font-bold text-white shadow-xs";
              inner.appendChild(countBadge);
            }

            wrapper.appendChild(inner);

            const marker = new maplibregl.Marker({ element: wrapper, anchor: "center" })
              .setLngLat([stop.longitude, stop.latitude])
              .addTo(createdMap);

            nextBtnMap.set(stop.id, dotBtn);
            createdMarkers.push(marker);
          });

          pinButtonsRef.current = nextBtnMap;
          markersRef.current = createdMarkers;

          fitFullRoute();
        });

        resizeObserver = new ResizeObserver(() => {
          createdMap.resize();
        });
        resizeObserver.observe(mapContainerRef.current);
      } catch {
        setUseFallbackMap(true);
      }
    };

    void init();

    return () => {
      disposed = true;
      cancelStepTween();
      mapLoadedRef.current = false;
      resizeObserver?.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      pinButtonsRef.current.clear();
      mapInstance?.remove();
      mapRef.current = null;
    };
  }, [
    useFallbackMap,
    stops,
    routeCoords,
    corridorCoords,
    stopFirstFrameIndex,
    fitFullRoute,
    cancelStepTween,
  ]);

  // Keep GeoJSON synced when idle / paused.
  useEffect(() => {
    if (!playing) {
      pushMapGeoJson(stopPos);
    }
  }, [playing, stopPos, pushMapGeoJson]);

  // Highlight active pin ONLY on stop change (zero 60fps marker flickering).
  useEffect(() => {
    pinButtonsRef.current.forEach((btn, stopId) => {
      const isActive = activeStop?.id === stopId;
      btn.style.backgroundColor = isActive ? "#bf4e34" : "rgba(28, 25, 23, 0.9)";
      btn.style.boxShadow = isActive
        ? "0 0 0 5px rgba(191, 78, 52, 0.28), 0 6px 14px rgba(0,0,0,0.28)"
        : "0 2px 6px rgba(0,0,0,0.25)";
    });
  }, [activeStop?.id]);

  // Resize map smoothly when theater view expands/compacts.
  useEffect(() => {
    const timer = setTimeout(() => {
      mapRef.current?.resize();
    }, 180);
    return () => clearTimeout(timer);
  }, [expanded]);

  // Cinematic 60fps locked Spline + Camera Playback Loop (zero fighting timers or VSync lag).
  const rawPlaybackRef = useRef(0);
  useEffect(() => {
    if (!playing || frames.length <= 1) {
      return;
    }

    cancelStepTween();
    let rafId = 0;
    let lastTime = performance.now();
    let lastReactSync = 0;

    const startIdx = Math.min(maxFrameIdx, Math.round(visualPosRef.current));
    rawPlaybackRef.current = startIdx;
    let arrivedStep = startIdx;

    // Ease smoothly into the starting waypoint on frame 0 before gliding out.
    const startStopPos = frameToStopProgress(startIdx);
    pushMapGeoJson(startStopPos, true, startIdx);

    const tick = (now: number) => {
      const dtSeconds = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;

      const nextRaw = Math.min(
        maxFrameIdx,
        rawPlaybackRef.current + dtSeconds * BASE_STEPS_PER_SECOND * speed,
      );
      rawPlaybackRef.current = nextRaw;

      const {
        visualProgress: nextVisPos,
        arrivedIdx,
      } = computeGlideAndDwell(nextRaw, maxFrameIdx, GLIDE_RATIO);

      visualPosRef.current = nextVisPos;
      const nextStopPos = frameToStopProgress(nextVisPos);
      stopPosRef.current = nextStopPos;

      // Update WebGL trail, traveler circle, AND camera zoom/pan synchronously every single VSync frame.
      pushMapGeoJson(nextStopPos, true, arrivedIdx);

      // Throttle React scrubber UI updates (~20fps) unless using pure-React fallback or arriving at a stop.
      const isDone = nextRaw >= maxFrameIdx;
      if (useFallbackMap || isDone || arrivedIdx !== arrivedStep || now - lastReactSync >= 48) {
        lastReactSync = now;
        setVisualPos(nextVisPos);
        setStopPos(nextStopPos);
      }

      // Crossfade photo card cleanly right as circle & camera land on destination!
      if (arrivedIdx !== arrivedStep) {
        arrivedStep = arrivedIdx;
        const landed = frames[arrivedIdx];
        if (landed) {
          setPhotoDirection(1);
          setActiveFrameIdx(arrivedIdx);
          if (landed.stop.id !== prevExternalStopRef.current) {
            prevExternalStopRef.current = landed.stop.id;
            onSelectStopRef.current(landed.stop.id, { scrollToCard: true });
          }
        }
      }

      if (isDone) {
        setPlaying(false);
        return;
      }

      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [
    playing,
    speed,
    frames,
    maxFrameIdx,
    cancelStepTween,
    frameToStopProgress,
    pushMapGeoJson,
    useFallbackMap,
  ]);

  const jumpToFrame = useCallback(
    (frameIdx: number) => {
      glideToFrame(frameIdx, true);
    },
    [glideToFrame],
  );

  const jumpToStop = useCallback(
    (stopIdx: number) => {
      if (stops.length === 0) {
        return;
      }
      const clamped = Math.max(0, Math.min(stops.length - 1, stopIdx));
      const firstFrame = stopFirstFrameIndex.get(clamped) ?? 0;
      glideToFrame(firstFrame, true);
    },
    [stops.length, stopFirstFrameIndex, glideToFrame],
  );

  const handleTogglePlay = useCallback(() => {
    if (frames.length <= 1) {
      return;
    }
    if (playing) {
      setPlaying(false);
      return;
    }
    cancelStepTween();
    if (visualPosRef.current >= maxFrameIdx - 0.05) {
      setPhotoDirection(1);
      visualPosRef.current = 0;
      stopPosRef.current = 0;
      setVisualPos(0);
      setStopPos(0);
      setActiveFrameIdx(0);
      const first = frames[0];
      if (first) {
        prevExternalStopRef.current = first.stop.id;
        onSelectStop(first.stop.id, { scrollToCard: true });
        pushMapGeoJson(0);
        flyToFrame(0, undefined, 500);
      }
    }
    setPlaying(true);
  }, [
    frames,
    playing,
    cancelStepTween,
    maxFrameIdx,
    onSelectStop,
    pushMapGeoJson,
    flyToFrame,
  ]);

  // Global keyboard arrow & Spacebar navigation (allows range scrubber, stops cleanly at ends).
  useEffect(() => {
    if (frames.length === 0) {
      return;
    }
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isRangeInput =
        target instanceof HTMLInputElement && target.type === "range";
      if (
        target &&
        !isRangeInput &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (document.querySelector('[role="dialog"]')) {
        return;
      }
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        if (e.shiftKey) {
          if (activeIdx > 0) {
            jumpToStop(activeIdx - 1);
          }
        } else if (safeFrameIdx > 0) {
          jumpToFrame(safeFrameIdx - 1);
        }
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        if (e.shiftKey) {
          if (activeIdx < stops.length - 1) {
            jumpToStop(activeIdx + 1);
          }
        } else if (safeFrameIdx < frames.length - 1) {
          jumpToFrame(safeFrameIdx + 1);
        }
      } else if (e.key === " " && target?.tagName !== "BUTTON") {
        e.preventDefault();
        handleTogglePlay();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    frames.length,
    safeFrameIdx,
    activeIdx,
    stops.length,
    jumpToFrame,
    jumpToStop,
    handleTogglePlay,
  ]);

  if (!playback || stops.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-[var(--border-warm)] bg-[var(--surface-card)] px-6 py-14 text-center">
        <Compass className="mb-3 h-7 w-7 text-[var(--accent-terracotta)]" />
        <h3 className="text-base font-semibold text-stone-900">Journey Map awaits your stops</h3>
        <p className="mt-1 max-w-sm text-xs text-[var(--ink-muted)]">
          Cluster your placed photos into stops to animate the route, explore moments on the map,
          and fly smoothly from stop to stop.
        </p>
      </div>
    );
  }

  const activePhotoSrc = resolveApiAssetUrl(
    activeMoment?.display_url || activeMoment?.thumb_url || activeStop?.cover_thumb_url,
  );

  return (
    <div className="overflow-hidden rounded-3xl border border-[var(--border-warm)] bg-[var(--surface-card)] shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-warm)] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--accent-terracotta)]/12 text-[var(--accent-terracotta)]">
            <Compass className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <h3 className="truncate text-sm font-semibold text-stone-900">
              Animated Journey Map
            </h3>
            <p className="truncate text-[11px] text-[var(--ink-muted)]">
              Stop {activeIdx + 1} of {stops.length} ·{" "}
              {activeStop?.place_name || activeStop?.title}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {!useFallbackMap && (
            <button
              type="button"
              onClick={fitFullRoute}
              className="rounded-full border border-[var(--border-warm)] bg-white px-3 py-1 text-[11px] font-medium text-stone-700 hover:border-stone-400"
            >
              Fit Route
            </button>
          )}
          {onToggleExpand && (
            <button
              type="button"
              onClick={onToggleExpand}
              title={expanded ? "Split view" : "Expand map"}
              className="inline-flex items-center gap-1 rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-1 text-[11px] font-medium text-stone-700 hover:border-stone-400"
            >
              {expanded ? (
                <>
                  <Minimize2 className="h-3.5 w-3.5" />
                  <span>Compact</span>
                </>
              ) : (
                <>
                  <Expand className="h-3.5 w-3.5" />
                  <span>Expand</span>
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* 100% Unobstructed Interactive Map Viewport */}
      <div
        className={`relative w-full bg-stone-200 transition-all duration-300 ${
          expanded ? "h-[460px] sm:h-[520px]" : "h-[330px] sm:h-[380px]"
        }`}
      >
        {useFallbackMap ? (
          <SlippyPlaybackCanvas
            stops={stops}
            corridorCoords={corridorCoords}
            lineCoords={lineCoords}
            headCoord={headCoord}
            activeIdx={activeIdx}
            onMarkerClick={jumpToStop}
          />
        ) : (
          <div ref={mapContainerRef} className="h-full w-full" />
        )}

        {activeStop && (
          <div className="pointer-events-none absolute top-3 left-3 z-10 inline-flex max-w-[calc(100%-6rem)] items-center gap-1.5 rounded-full bg-stone-950/75 px-3 py-1 text-[11px] font-medium text-white shadow-sm backdrop-blur-xs">
            <MapPin className="h-3 w-3 shrink-0 text-[var(--accent-terracotta)]" />
            <span className="truncate">{activeStop.place_name || activeStop.title}</span>
          </div>
        )}
      </div>

      {/* Dedicated Docked Photo Showcase Stage (never covers the map!) */}
      {activeStop && (
        <div className="grid gap-0 border-t border-[var(--border-warm)] bg-white sm:grid-cols-[240px_1fr]">
          <div className="relative h-48 overflow-hidden bg-stone-900 sm:h-52">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={`${activeStop.id}-${activeMoment?.media_id ?? "empty"}`}
                initial={
                  prefersReducedMotion
                    ? { opacity: 0 }
                    : { opacity: 0, x: photoDirection * 24, scale: 1.03 }
                }
                animate={{ opacity: 1, x: 0, scale: 1 }}
                exit={
                  prefersReducedMotion
                    ? { opacity: 0 }
                    : { opacity: 0, x: -photoDirection * 24, scale: 0.98 }
                }
                transition={
                  prefersReducedMotion
                    ? reducedMotionTransition
                    : { duration: motionDurations.normal, ease: motionEasings.editorial }
                }
                className="h-full w-full"
              >
                {activePhotoSrc ? (
                  <button
                    type="button"
                    onClick={() =>
                      activeMoment && onOpenPhoto?.(activeMoment.media_id, activeStop.id)
                    }
                    title="View full photo"
                    className="group relative block h-full w-full text-left"
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={activePhotoSrc}
                      alt={activeMoment?.caption || activeStop.place_name || activeStop.title}
                      className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                    />
                    <span className="pointer-events-none absolute right-2 bottom-2 inline-flex items-center gap-1 rounded-full bg-stone-950/65 px-2 py-0.5 text-[10px] font-medium text-white opacity-0 backdrop-blur-xs transition group-hover:opacity-100">
                      <Maximize2 className="h-2.5 w-2.5" />
                      Full view
                    </span>
                  </button>
                ) : (
                  <div className="flex h-full w-full items-center justify-center bg-stone-100 text-stone-400">
                    <ImageIcon className="h-8 w-8" />
                  </div>
                )}
              </motion.div>
            </AnimatePresence>

            {frames.length > 1 && (
              <>
                <button
                  type="button"
                  disabled={safeFrameIdx <= 0}
                  onClick={() => jumpToFrame(safeFrameIdx - 1)}
                  aria-label="Previous photo"
                  className="absolute top-1/2 left-2 z-10 -translate-y-1/2 rounded-full bg-stone-950/75 p-1.5 text-white shadow-md backdrop-blur-xs transition hover:scale-105 hover:bg-stone-950 disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:scale-100"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  disabled={safeFrameIdx >= frames.length - 1}
                  onClick={() => jumpToFrame(safeFrameIdx + 1)}
                  aria-label="Next photo"
                  className="absolute top-1/2 right-2 z-10 -translate-y-1/2 rounded-full bg-stone-950/75 p-1.5 text-white shadow-md backdrop-blur-xs transition hover:scale-105 hover:bg-stone-950 disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:scale-100"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
                <span className="pointer-events-none absolute bottom-2 left-2 z-10 rounded-full bg-stone-950/75 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur-xs">
                  Photo {safeFrameIdx + 1} / {frames.length}
                </span>
              </>
            )}
          </div>

          <div className="flex flex-col justify-between gap-3 p-4">
            <div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="rounded-full bg-[var(--accent-terracotta)]/12 px-2.5 py-0.5 text-[10px] font-semibold text-[var(--accent-terracotta)]">
                  Stop {activeIdx + 1} of {stops.length}
                </span>
                {activeStop.photo_count > 1 && (
                  <span className="rounded-full bg-amber-100/90 px-2.5 py-0.5 text-[10px] font-semibold text-amber-900">
                    {(activeFrame?.momentIndex ?? 0) + 1} of {activeStop.photo_count} grouped
                  </span>
                )}
                {activeStop.chapter_title && (
                  <span className="rounded-full bg-stone-100 px-2.5 py-0.5 text-[10px] font-medium text-stone-700">
                    {activeStop.chapter_title}
                  </span>
                )}
              </div>

              <h4 className="font-display mt-1.5 text-lg font-medium tracking-tight text-stone-900">
                {activeStop.title}
              </h4>

              {activeStop.place_name && activeStop.place_name !== activeStop.title && (
                <p className="mt-0.5 inline-flex items-center gap-1 text-xs text-stone-700">
                  <MapPin className="h-3.5 w-3.5 shrink-0 text-[var(--accent-terracotta)]" />
                  <span>{activeStop.place_name}</span>
                </p>
              )}

              <p className="mt-1 text-[11px] text-[var(--ink-muted)]">
                {formatStopTimestamp(
                  activeMoment?.captured_at_utc || activeStop.arrived_at,
                  playback.default_timezone,
                )}
              </p>

              {activeMoment && (
                <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs text-stone-700">
                  <User className="h-3.5 w-3.5 shrink-0 text-stone-400" />
                  <span>
                    {activeMoment.uploader_name}
                    {activeMoment.caption ? ` — “${activeMoment.caption}”` : ""}
                  </span>
                </p>
              )}

              {activeStop.markers.length > 1 && (
                <div className="mt-2.5 flex items-center gap-1.5 overflow-x-auto pb-0.5">
                  {activeStop.markers.map((mk, mIdx) => {
                    const thumb = resolveApiAssetUrl(mk.thumb_url);
                    const isCurrent = mIdx === (activeFrame?.momentIndex ?? 0);
                    const targetF = (stopFirstFrameIndex.get(activeIdx) ?? 0) + mIdx;
                    return (
                      <button
                        key={mk.media_id}
                        type="button"
                        onClick={() => jumpToFrame(targetF)}
                        title={`Grouped photo ${mIdx + 1} of ${activeStop.markers.length}`}
                        className={`relative h-10 w-10 shrink-0 overflow-hidden rounded-lg border-2 transition ${
                          isCurrent
                            ? "border-[var(--accent-terracotta)] ring-2 ring-[var(--accent-terracotta)]/25"
                            : "border-transparent opacity-70 hover:opacity-100"
                        }`}
                      >
                        {thumb ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={thumb}
                            alt={mk.caption || `Moment ${mIdx + 1}`}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <span className="flex h-full w-full items-center justify-center bg-stone-100 text-[10px] font-semibold text-stone-600">
                            {mIdx + 1}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {stops.length > 1 && (
              <div className="flex flex-wrap items-center gap-1 pt-1">
                {stops.map((st, idx) => (
                  <button
                    key={st.id}
                    type="button"
                    onClick={() => jumpToStop(idx)}
                    title={st.place_name || st.title}
                    className={`inline-flex h-6 min-w-6 items-center justify-center rounded-full px-2 text-[10px] font-semibold transition ${
                      idx === activeIdx
                        ? "bg-[var(--accent-terracotta)] text-white"
                        : "bg-stone-100 text-stone-600 hover:bg-stone-200"
                    }`}
                  >
                    {idx + 1}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Playback controls + scrubber */}
      <div className="space-y-2.5 border-t border-[var(--border-warm)] bg-[var(--bg-canvas)]/45 px-4 py-3">
        <div className="flex items-center gap-3">
          <input
            type="range"
            aria-label="Journey progress"
            min={0}
            max={maxFrameIdx}
            step={0.01}
            disabled={frames.length <= 1}
            value={Math.max(0, Math.min(maxFrameIdx, visualPos))}
            onChange={(e) => {
              const val = Number(e.target.value);
              setPlaying(false);
              cancelStepTween();
              const nextIdx = Math.max(0, Math.min(maxFrameIdx, Math.round(val)));
              setPhotoDirection(nextIdx >= safeFrameIdx ? 1 : -1);
              const nextStopPos = frameToStopProgress(val);
              visualPosRef.current = val;
              stopPosRef.current = nextStopPos;
              setVisualPos(val);
              setStopPos(nextStopPos);
              setActiveFrameIdx(nextIdx);
              pushMapGeoJson(nextStopPos);
              const target = frames[nextIdx];
              if (target && target.stop.id !== prevExternalStopRef.current) {
                prevExternalStopRef.current = target.stop.id;
                onSelectStop(target.stop.id, { scrollToCard: false });
                flyToFrame(nextIdx, undefined, 450);
              }
            }}
            className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-stone-300 accent-[var(--accent-terracotta)] disabled:cursor-default disabled:opacity-50"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => jumpToFrame(0)}
              disabled={frames.length <= 1 || safeFrameIdx === 0}
              aria-label="Restart route"
              title="Restart route"
              className="rounded-full border border-[var(--border-warm)] bg-white p-1.5 text-stone-700 hover:bg-stone-50 disabled:opacity-40"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>

            <button
              type="button"
              onClick={() => jumpToStop(activeIdx - 1)}
              disabled={stops.length <= 1 || activeIdx <= 0}
              aria-label="Previous stop"
              title="Previous stop (Shift + Left Arrow)"
              className="rounded-full border border-[var(--border-warm)] bg-white p-1.5 text-stone-700 hover:bg-stone-50 disabled:opacity-40"
            >
              <SkipBack className="h-3.5 w-3.5" />
            </button>

            <button
              type="button"
              onClick={handleTogglePlay}
              disabled={frames.length <= 1}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-terracotta)] px-4 py-1.5 text-xs font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-50"
            >
              {playing ? (
                <>
                  <Pause className="h-3.5 w-3.5" />
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  <span>Play Route</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => jumpToStop(activeIdx + 1)}
              disabled={stops.length <= 1 || activeIdx >= stops.length - 1}
              aria-label="Next stop"
              title="Next stop (Shift + Right Arrow)"
              className="rounded-full border border-[var(--border-warm)] bg-white p-1.5 text-stone-700 hover:bg-stone-50 disabled:opacity-40"
            >
              <SkipForward className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1 text-[10px] text-[var(--ink-muted)] sm:inline-flex">
              <Keyboard className="h-3 w-3" />
              ←/→ photos · Space play
            </span>

            <div className="flex items-center gap-1 rounded-full border border-[var(--border-warm)] bg-white p-0.5">
              {([1, 2, 4] as PlaybackSpeed[]).map((rate) => (
                <button
                  key={rate}
                  type="button"
                  onClick={() => setSpeed(rate)}
                  className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                    speed === rate
                      ? "bg-stone-900 text-white"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  {rate}x
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
