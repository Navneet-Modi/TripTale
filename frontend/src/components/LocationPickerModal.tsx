"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Check, MapPin, Minus, Navigation, Plus, Search, X } from "lucide-react";
import type { Map as MapLibreMap, Marker as MapLibreMarker } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type MouseEvent,
} from "react";

import {
  ApiClientError,
  reverseGeocodePlace,
  searchPlaces,
  type PlaceSearchResult,
} from "@/lib/api-client";
import {
  MAPLIBRE_VECTOR_STYLE,
  OSM_FALLBACK_TILE_URL,
  enforceEnglishMapLabels,
  hasWebGL2Support,
  lonLatToWorldPixel,
  worldPixelToLonLat,
} from "@/lib/map-geometry";
import { motionDurations, motionSprings, reducedMotionTransition } from "@/lib/motion-tokens";

function isRawCoordinateLabel(label?: string | null): boolean {
  if (!label) {
    return true;
  }
  const trimmed = label.trim();
  return (
    trimmed.length === 0 ||
    trimmed === "Pinned on map" ||
    trimmed === "Pinned Location" ||
    /^-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?$/.test(trimmed)
  );
}

export interface PickedLocation {
  latitude: number;
  longitude: number;
  label: string;
}

interface LocationPickerModalProps {
  open: boolean;
  initialLocation?: { latitude: number; longitude: number; label?: string } | null;
  title?: string;
  subtitle?: string;
  onClose: () => void;
  onConfirm: (location: PickedLocation) => void;
}

interface SlippyFallbackMapProps {
  centerLat: number;
  centerLon: number;
  zoom: number;
  picked: PickedLocation | null;
  onMoveView: (lat: number, lon: number, zoom: number) => void;
  onPick: (loc: PickedLocation) => void;
}

function SlippyFallbackMap({
  centerLat,
  centerLon,
  zoom,
  picked,
  onMoveView,
  onPick,
}: SlippyFallbackMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [size, setSize] = useState({ width: 720, height: 384 });
  const dragStartRef = useRef<{ x: number; y: number; lat: number; lon: number; moved: boolean } | null>(
    null,
  );

  useEffect(() => {
    const el = containerRef.current;
    if (!el) {
      return;
    }
    const updateSize = () => {
      setSize({ width: el.clientWidth || 720, height: el.clientHeight || 384 });
    };
    updateSize();
    const ro = new ResizeObserver(updateSize);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const centerPx = lonLatToWorldPixel(centerLon, centerLat, zoom);
  const topLeftX = centerPx.x - size.width / 2;
  const topLeftY = centerPx.y - size.height / 2;
  const tileCount = 2 ** zoom;

  const startTileX = Math.floor(topLeftX / 256);
  const endTileX = Math.floor((topLeftX + size.width) / 256);
  const startTileY = Math.max(0, Math.floor(topLeftY / 256));
  const endTileY = Math.min(tileCount - 1, Math.floor((topLeftY + size.height) / 256));

  const tiles: { key: string; url: string; left: number; top: number }[] = [];
  for (let ty = startTileY; ty <= endTileY; ty += 1) {
    for (let tx = startTileX; tx <= endTileX; tx += 1) {
      const wrappedTx = ((tx % tileCount) + tileCount) % tileCount;
      tiles.push({
        key: `${zoom}-${tx}-${ty}`,
        url: OSM_FALLBACK_TILE_URL.replace("{z}", String(zoom))
          .replace("{x}", String(wrappedTx))
          .replace("{y}", String(ty)),
        left: tx * 256 - topLeftX,
        top: ty * 256 - topLeftY,
      });
    }
  }

  let markerPos: { left: number; top: number } | null = null;
  if (picked) {
    const p = lonLatToWorldPixel(picked.longitude, picked.latitude, zoom);
    markerPos = { left: p.x - topLeftX, top: p.y - topLeftY };
  }

  function handleMouseDown(e: MouseEvent<HTMLDivElement>) {
    dragStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      lat: centerLat,
      lon: centerLon,
      moved: false,
    };
  }

  function handleMouseMove(e: MouseEvent<HTMLDivElement>) {
    const start = dragStartRef.current;
    if (!start) {
      return;
    }
    const dx = e.clientX - start.x;
    const dy = e.clientY - start.y;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) {
      start.moved = true;
    }
    if (!start.moved) {
      return;
    }
    const startPx = lonLatToWorldPixel(start.lon, start.lat, zoom);
    const next = worldPixelToLonLat(startPx.x - dx, startPx.y - dy, zoom);
    onMoveView(next.lat, next.lon, zoom);
  }

  function handleMouseUp(e: MouseEvent<HTMLDivElement>) {
    const start = dragStartRef.current;
    dragStartRef.current = null;
    if (!start || start.moved) {
      return;
    }
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) {
      return;
    }
    const clickX = topLeftX + (e.clientX - rect.left);
    const clickY = topLeftY + (e.clientY - rect.top);
    const coords = worldPixelToLonLat(clickX, clickY, zoom);
    onPick({
      latitude: coords.lat,
      longitude: coords.lon,
      label: "Pinned Location",
    });
  }

  return (
    <div
      ref={containerRef}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={() => {
        dragStartRef.current = null;
      }}
      className="relative h-full w-full cursor-crosshair overflow-hidden bg-stone-200 select-none"
    >
      {tiles.map((t) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={t.key}
          src={t.url}
          alt=""
          draggable={false}
          style={{ left: t.left, top: t.top, width: 256, height: 256 }}
          className="pointer-events-none absolute max-w-none"
        />
      ))}

      {markerPos && (
        <div
          style={{ left: markerPos.left, top: markerPos.top }}
          className="pointer-events-none absolute -translate-x-1/2 -translate-y-full"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-[var(--accent-terracotta)] text-white shadow-lg">
            <MapPin className="h-4 w-4" />
          </div>
        </div>
      )}

      <div className="absolute top-3 right-3 z-10 flex flex-col overflow-hidden rounded-xl border border-stone-300 bg-white shadow-sm">
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onMoveView(centerLat, centerLon, Math.min(18, zoom + 1));
          }}
          aria-label="Zoom in"
          className="p-2 text-stone-700 hover:bg-stone-100"
        >
          <Plus className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onMoveView(centerLat, centerLon, Math.max(1, zoom - 1));
          }}
          aria-label="Zoom out"
          className="border-t border-stone-200 p-2 text-stone-700 hover:bg-stone-100"
        >
          <Minus className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}

export function LocationPickerModal({
  open,
  initialLocation,
  title = "Pick Location on Map",
  subtitle = "Search a city, landmark, or cafe—or click/drag the pin directly on the map.",
  onClose,
  onConfirm,
}: LocationPickerModalProps) {
  const prefersReducedMotion = useReducedMotion();
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markerRef = useRef<MapLibreMarker | null>(null);
  const reverseSeqRef = useRef(0);
  const reverseAbortRef = useRef<AbortController | null>(null);

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PlaceSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [picked, setPicked] = useState<PickedLocation | null>(null);
  const [resolvingPlace, setResolvingPlace] = useState(false);
  const [useFallbackMap, setUseFallbackMap] = useState(false);
  const [fallbackView, setFallbackView] = useState({ lat: 25.0, lon: 10.0, zoom: 2 });

  const pickPointWithReverse = useCallback(
    (lat: number, lon: number, knownLabel?: string) => {
      const roundedLat = Math.round(lat * 1e6) / 1e6;
      const roundedLon = Math.round(lon * 1e6) / 1e6;

      reverseAbortRef.current?.abort();
      const seq = ++reverseSeqRef.current;

      if (knownLabel && !isRawCoordinateLabel(knownLabel)) {
        setResolvingPlace(false);
        setPicked({
          latitude: roundedLat,
          longitude: roundedLon,
          label: knownLabel,
        });
        return;
      }

      setPicked({
        latitude: roundedLat,
        longitude: roundedLon,
        label: "Pinned Location",
      });
      setResolvingPlace(true);

      const controller = new AbortController();
      reverseAbortRef.current = controller;

      void reverseGeocodePlace(roundedLat, roundedLon, controller.signal)
        .then((res) => {
          if (reverseSeqRef.current !== seq) {
            return;
          }
          setPicked((prev) =>
            prev
              ? {
                  ...prev,
                  label: res.place_name || "Pinned Location",
                }
              : {
                  latitude: roundedLat,
                  longitude: roundedLon,
                  label: res.place_name || "Pinned Location",
                },
          );
          setResolvingPlace(false);
        })
        .catch(() => {
          if (reverseSeqRef.current === seq) {
            setResolvingPlace(false);
          }
        });
    },
    [],
  );

  const pickPointRef = useRef(pickPointWithReverse);
  pickPointRef.current = pickPointWithReverse;

  // Handle Escape key without touching form state when parent re-renders.
  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  // Reset picker state only when modal opens.
  useEffect(() => {
    if (!open) {
      reverseAbortRef.current?.abort();
      reverseSeqRef.current += 1;
      setResolvingPlace(false);
      return;
    }
    if (initialLocation) {
      pickPointWithReverse(
        initialLocation.latitude,
        initialLocation.longitude,
        initialLocation.label,
      );
      setFallbackView({
        lat: initialLocation.latitude,
        lon: initialLocation.longitude,
        zoom: 12,
      });
    } else {
      setPicked(null);
      setResolvingPlace(false);
      setFallbackView({ lat: 25.0, lon: 10.0, zoom: 2 });
    }
    setQuery("");
    setResults([]);
    setSearchError(null);
    setUseFallbackMap(!hasWebGL2Support());

    return () => {
      reverseAbortRef.current?.abort();
    };
  }, [open, initialLocation, pickPointWithReverse]);

  // Initialize MapLibre GL JS when WebGL2 is available.
  useEffect(() => {
    if (!open || useFallbackMap || !mapContainerRef.current) {
      return;
    }

    let disposed = false;
    let mapInstance: MapLibreMap | null = null;
    let resizeObserver: ResizeObserver | null = null;
    let resizeTimer: ReturnType<typeof setTimeout> | null = null;

    const initMap = async () => {
      try {
        const maplibregl = await import("maplibre-gl");
        if (disposed || !mapContainerRef.current) {
          return;
        }

        maplibregl.setWorkerUrl(`${window.location.origin}/maplibre-gl-worker.mjs`);

        const startLng = initialLocation?.longitude ?? 10.0;
        const startLat = initialLocation?.latitude ?? 25.0;
        const startZoom = initialLocation ? 12 : 2;

        const createdMap = new maplibregl.Map({
          container: mapContainerRef.current,
          style: MAPLIBRE_VECTOR_STYLE,
          center: [startLng, startLat],
          zoom: startZoom,
        });
        mapInstance = createdMap;
        createdMap.addControl(new maplibregl.NavigationControl(), "top-right");
        mapRef.current = createdMap;

        createdMap.once("styledata", () => {
          enforceEnglishMapLabels(createdMap);
        });
        createdMap.on("load", () => {
          enforceEnglishMapLabels(createdMap);
        });

        createdMap.on("error", (ev) => {
          const msg = ev?.error?.message || "";
          if (msg.toLowerCase().includes("webgl") || msg.toLowerCase().includes("worker")) {
            setUseFallbackMap(true);
          }
        });

        resizeObserver = new ResizeObserver(() => {
          createdMap.resize();
        });
        resizeObserver.observe(mapContainerRef.current);

        // Resize once modal spring animation finishes.
        resizeTimer = setTimeout(() => {
          if (!disposed) {
            createdMap.resize();
          }
        }, 280);

        const placeMarker = (lat: number, lon: number, label?: string) => {
          const roundedLat = Math.round(lat * 1e6) / 1e6;
          const roundedLon = Math.round(lon * 1e6) / 1e6;
          if (!markerRef.current) {
            const marker = new maplibregl.Marker({ color: "#c2593f", draggable: true })
              .setLngLat([roundedLon, roundedLat])
              .addTo(createdMap);
            marker.on("dragend", () => {
              const pos = marker.getLngLat();
              pickPointRef.current(pos.lat, pos.lng);
            });
            markerRef.current = marker;
          } else {
            markerRef.current.setLngLat([roundedLon, roundedLat]);
          }

          pickPointRef.current(roundedLat, roundedLon, label);
        };

        if (initialLocation) {
          placeMarker(initialLocation.latitude, initialLocation.longitude, initialLocation.label);
        }

        createdMap.on("click", (e) => {
          placeMarker(e.lngLat.lat, e.lngLat.lng);
        });
      } catch {
        if (!disposed) {
          setUseFallbackMap(true);
        }
      }
    };

    void initMap();

    return () => {
      disposed = true;
      if (resizeTimer) {
        clearTimeout(resizeTimer);
      }
      resizeObserver?.disconnect();
      markerRef.current?.remove();
      markerRef.current = null;
      mapInstance?.remove();
      mapRef.current = null;
    };
  }, [open, useFallbackMap, initialLocation]);

  const runPlaceSearch = useCallback(async (searchText: string, signal?: AbortSignal) => {
    const trimmed = searchText.trim();
    if (trimmed.length < 2) {
      setResults([]);
      return;
    }
    setSearchError(null);
    setSearching(true);
    try {
      const found = await searchPlaces(trimmed, signal);
      setResults(found);
      if (found.length === 0) {
        setSearchError("No places found—try another name or click directly on the map.");
      }
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        return;
      }
      setSearchError(err instanceof ApiClientError ? err.message : "Place search failed");
    } finally {
      setSearching(false);
    }
  }, []);

  // Debounced auto-search as user types.
  useEffect(() => {
    if (!open) {
      return;
    }
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setResults([]);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      void runPlaceSearch(trimmed, controller.signal);
    }, 350);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, query, runPlaceSearch]);

  async function handleSearchSubmit(event: FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2) {
      setSearchError("Type at least 2 characters to search places.");
      return;
    }
    await runPlaceSearch(query);
  }

  async function selectPlace(place: PlaceSearchResult) {
    if (useFallbackMap) {
      setFallbackView({ lat: place.latitude, lon: place.longitude, zoom: 13 });
    } else {
      const map = mapRef.current;
      if (map) {
        const maplibregl = await import("maplibre-gl");
        map.flyTo({
          center: [place.longitude, place.latitude],
          zoom: 13,
          essential: Boolean(prefersReducedMotion),
        });
        if (!markerRef.current) {
          const marker = new maplibregl.Marker({ color: "#c2593f", draggable: true })
            .setLngLat([place.longitude, place.latitude])
            .addTo(map);
          marker.on("dragend", () => {
            const pos = marker.getLngLat();
            pickPointRef.current(pos.lat, pos.lng);
          });
          markerRef.current = marker;
        } else {
          markerRef.current.setLngLat([place.longitude, place.latitude]);
        }
      }
    }

    pickPointWithReverse(place.latitude, place.longitude, place.name);
    setResults([]);
  }

  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="location-picker-title"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: prefersReducedMotion ? 0.01 : motionDurations.fast }}
            onClick={onClose}
            className="fixed inset-0 bg-stone-950/55 backdrop-blur-xs"
          />

          <motion.div
            initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 8 }}
            transition={prefersReducedMotion ? reducedMotionTransition : motionSprings.gentle}
            className="relative z-10 flex w-full max-w-3xl flex-col overflow-hidden rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-surface)] shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4 border-b border-[var(--border-warm)] px-6 py-4">
              <div>
                <h2 id="location-picker-title" className="text-lg font-semibold text-stone-900">
                  {title}
                </h2>
                <p className="mt-0.5 text-xs text-[var(--ink-muted)]">{subtitle}</p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close map picker"
                className="rounded-full p-1.5 text-stone-500 hover:bg-stone-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="relative z-20 border-b border-[var(--border-warm)] bg-[var(--bg-canvas)]/60 px-6 py-3">
              <form onSubmit={handleSearchSubmit} className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-stone-400" />
                  <input
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search place (handles typos & partial names)…"
                    className="w-full rounded-full border border-[var(--border-warm)] bg-white py-2 pr-4 pl-10 text-sm text-stone-900 outline-none focus:border-[var(--accent-terracotta)]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={searching}
                  className="rounded-full bg-stone-900 px-4 py-2 text-xs font-medium text-white transition hover:opacity-90 disabled:opacity-60"
                >
                  {searching ? "Searching…" : "Search"}
                </button>
              </form>

              {searchError && <p className="mt-2 text-xs text-amber-800">{searchError}</p>}

              {results.length > 0 && (
                <ul className="mt-2 max-h-48 divide-y divide-[var(--border-warm)] overflow-y-auto rounded-2xl border border-[var(--border-warm)] bg-white shadow-md">
                  {results.map((place, idx) => (
                    <li key={`${place.latitude}-${place.longitude}-${idx}`}>
                      <button
                        type="button"
                        onClick={() => void selectPlace(place)}
                        className="flex w-full items-start gap-2.5 px-4 py-2.5 text-left transition hover:bg-stone-50"
                      >
                        <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-terracotta)]" />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-stone-900">{place.name}</p>
                          <p className="truncate text-xs text-[var(--ink-muted)]">
                            {place.display_name}
                          </p>
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="relative h-80 w-full bg-stone-200 sm:h-96">
              {useFallbackMap ? (
                <SlippyFallbackMap
                  centerLat={fallbackView.lat}
                  centerLon={fallbackView.lon}
                  zoom={fallbackView.zoom}
                  picked={picked}
                  onMoveView={(lat, lon, zoom) => setFallbackView({ lat, lon, zoom })}
                  onPick={(loc) => pickPointWithReverse(loc.latitude, loc.longitude)}
                />
              ) : (
                <div
                  ref={mapContainerRef}
                  style={{ width: "100%", height: "100%" }}
                  className="h-full w-full"
                />
              )}

              {!picked && (
                <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-stone-950/75 px-3.5 py-1.5 text-xs font-medium text-white backdrop-blur-xs">
                  Search above or click anywhere on the map to drop a pin
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-warm)] px-6 py-4">
              <div className="flex items-center gap-2 text-xs text-stone-700">
                <Navigation className="h-4 w-4 text-[var(--accent-terracotta)]" />
                {picked ? (
                  <strong className="font-semibold text-stone-900">
                    {resolvingPlace ? "Finding place name…" : picked.label}
                  </strong>
                ) : (
                  <span className="text-[var(--ink-muted)]">No pin placed yet</span>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-full px-4 py-2 text-xs font-medium text-stone-600 hover:bg-stone-100"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={!picked}
                  onClick={() => picked && onConfirm(picked)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-terracotta)] px-5 py-2 text-xs font-medium text-white shadow-xs transition hover:opacity-90 disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  <span>Confirm Location</span>
                </button>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
