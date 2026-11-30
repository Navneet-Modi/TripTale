import type { Map as MapLibreMap } from "maplibre-gl";

/**
 * Shared map style constants, WebGL2 capability detection, Web Mercator math,
 * cinematic route curve interpolation, and English label enforcement.
 */

export const MAPLIBRE_VECTOR_STYLE = "https://tiles.openfreemap.org/styles/liberty";
export const OSM_FALLBACK_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

export function hasWebGL2Support(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2"));
  } catch {
    return false;
  }
}

export function lonLatToWorldPixel(
  lon: number,
  lat: number,
  zoom: number,
): { x: number; y: number } {
  const scale = 256 * 2 ** zoom;
  const x = ((lon + 180) / 360) * scale;
  const sinLat = Math.sin((Math.max(-85.05, Math.min(85.05, lat)) * Math.PI) / 180);
  const y = (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI)) * scale;
  return { x, y };
}

export function worldPixelToLonLat(
  x: number,
  y: number,
  zoom: number,
): { lat: number; lon: number } {
  const scale = 256 * 2 ** zoom;
  const wrappedX = ((x % scale) + scale) % scale;
  const lon = (wrappedX / scale) * 360 - 180;
  const n = Math.PI - (2 * Math.PI * y) / scale;
  const lat = (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
  return {
    lat: Math.round(Math.max(-85, Math.min(85, lat)) * 1e6) / 1e6,
    lon: Math.round(lon * 1e6) / 1e6,
  };
}

export function haversineMeters(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number,
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const r = 6_371_000;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function easeInOutCubic(t: number): number {
  const clamped = Math.max(0, Math.min(1, t));
  return clamped < 0.5
    ? 4 * clamped * clamped * clamped
    : 1 - Math.pow(-2 * clamped + 2, 3) / 2;
}

/**
 * Evaluate a single point on segment [p1, p2] at normalized u in [0, 1]
 * using a Centripetal Catmull-Rom spline (Barry-Goldman, alpha = 0.5) so curves
 * stay C1-continuous across every waypoint without loops or sharp kinks.
 */
function evalCentripetalCatmullRom(
  p0: [number, number],
  p1: [number, number],
  p2: [number, number],
  p3: [number, number],
  u: number,
): [number, number] {
  const segSpan = (a: [number, number], b: [number, number]) =>
    Math.max(1e-6, Math.sqrt(Math.hypot(b[0] - a[0], b[1] - a[1])));

  const t0 = 0;
  const t1 = t0 + segSpan(p0, p1);
  const t2 = t1 + segSpan(p1, p2);
  const t3 = t2 + segSpan(p2, p3);
  const t = t1 + Math.max(0, Math.min(1, u)) * (t2 - t1);

  const mix = (
    a: [number, number],
    b: [number, number],
    ta: number,
    tb: number,
  ): [number, number] => {
    const w = (t - ta) / Math.max(1e-9, tb - ta);
    return [a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w];
  };

  const A1 = mix(p0, p1, t0, t1);
  const A2 = mix(p1, p2, t1, t2);
  const A3 = mix(p2, p3, t2, t3);
  const B1 = mix(A1, A2, t0, t2);
  const B2 = mix(A2, A3, t1, t3);
  return mix(B1, B2, t1, t2);
}

/**
 * Resolve the 4 Catmull-Rom control points for leg `i -> i+1`.
 * Adds a gentle scenic arch on 2-stop or short near-collinear legs so routes
 * never appear overly direct or boxy.
 */
function legSplineControls(
  coords: [number, number][],
  legIdx: number,
): [
  [number, number],
  [number, number],
  [number, number],
  [number, number],
] {
  const n = coords.length;
  const p1 = coords[legIdx];
  const p2 = coords[legIdx + 1];
  const dx = p2[0] - p1[0];
  const dy = p2[1] - p1[1];
  const span = Math.hypot(dx, dy);

  // Subtle perpendicular offset for 2-stop trips so even single legs curve gracefully.
  if (n === 2) {
    const nx = span > 1e-9 ? -dy / span : 0;
    const ny = span > 1e-9 ? dx / span : 0;
    const bow = span * 0.32;
    const p0: [number, number] = [p1[0] - dx - nx * bow, p1[1] - dy - ny * bow];
    const p3: [number, number] = [p2[0] + dx - nx * bow, p2[1] + dy - ny * bow];
    return [p0, p1, p2, p3];
  }

  let p0: [number, number];
  if (legIdx > 0) {
    p0 = coords[legIdx - 1];
  } else {
    const nextDx = coords[1][0] - coords[0][0];
    const nextDy = coords[1][1] - coords[0][1];
    const n2 = coords[2];
    const perpX = n2[0] - coords[1][0] - nextDx;
    const perpY = n2[1] - coords[1][1] - nextDy;
    p0 = [p1[0] - nextDx + perpX * 0.25, p1[1] - nextDy + perpY * 0.25];
  }

  let p3: [number, number];
  if (legIdx + 2 < n) {
    p3 = coords[legIdx + 2];
  } else {
    const prevDx = coords[n - 1][0] - coords[n - 2][0];
    const prevDy = coords[n - 1][1] - coords[n - 2][1];
    const pPrev = coords[n - 3];
    const perpX = coords[n - 2][0] - pPrev[0] - prevDx;
    const perpY = coords[n - 2][1] - pPrev[1] - prevDy;
    p3 = [p2[0] + prevDx - perpX * 0.25, p2[1] + prevDy - perpY * 0.25];
  }

  return [p0, p1, p2, p3];
}

/**
 * Sample a full smoothed scenic Catmull-Rom corridor through all stop coordinates.
 */
export function buildCurvedCorridor(
  coords: [number, number][],
  samplesPerLeg = 28,
): [number, number][] {
  if (coords.length <= 1) {
    return coords;
  }
  const sampled: [number, number][] = [coords[0]];
  for (let i = 0; i < coords.length - 1; i++) {
    const [p0, p1, p2, p3] = legSplineControls(coords, i);
    for (let s = 1; s <= samplesPerLeg; s++) {
      sampled.push(evalCentripetalCatmullRom(p0, p1, p2, p3, s / samplesPerLeg));
    }
  }
  return sampled;
}

/**
 * Evaluate smooth progress along the Catmull-Rom corridor up to stop-space progress.
 */
export function interpolateRouteProgress(
  coords: [number, number][],
  progress: number,
  samplesPerLeg = 28,
): {
  lineCoords: [number, number][];
  headCoord: [number, number] | null;
} {
  if (coords.length === 0) {
    return { lineCoords: [], headCoord: null };
  }
  if (coords.length === 1) {
    return { lineCoords: [coords[0]], headCoord: coords[0] };
  }

  const clamped = Math.max(0, Math.min(coords.length - 1, progress));
  const activeLeg = Math.min(Math.floor(clamped), coords.length - 2);
  const rawT = clamped - activeLeg;

  const lineCoords: [number, number][] = [coords[0]];
  for (let i = 0; i < activeLeg; i++) {
    const [p0, p1, p2, p3] = legSplineControls(coords, i);
    for (let s = 1; s <= samplesPerLeg; s++) {
      lineCoords.push(evalCentripetalCatmullRom(p0, p1, p2, p3, s / samplesPerLeg));
    }
  }

  const [c0, c1, c2, c3] = legSplineControls(coords, activeLeg);
  if (rawT > 0.001) {
    const subSteps = Math.max(3, Math.round(rawT * samplesPerLeg));
    for (let s = 1; s <= subSteps; s++) {
      lineCoords.push(evalCentripetalCatmullRom(c0, c1, c2, c3, (rawT * s) / subSteps));
    }
  }

  const headCoord = evalCentripetalCatmullRom(c0, c1, c2, c3, rawT);
  return { lineCoords, headCoord };
}

/**
 * Map a continuous frame progress (where each integer unit includes a travel glide
 * followed by a calm dwell pause on the destination photo) to smooth visual progress.
 */
export function computeGlideAndDwell(
  rawProgress: number,
  maxIndex: number,
  glideRatio = 0.56,
): {
  baseIdx: number;
  travelFraction: number;
  visualProgress: number;
  arrivedIdx: number;
} {
  if (maxIndex <= 0) {
    return { baseIdx: 0, travelFraction: 0, visualProgress: 0, arrivedIdx: 0 };
  }
  const clamped = Math.max(0, Math.min(maxIndex, rawProgress));
  if (clamped >= maxIndex) {
    return { baseIdx: maxIndex, travelFraction: 1, visualProgress: maxIndex, arrivedIdx: maxIndex };
  }
  const baseIdx = Math.floor(clamped);
  const localT = clamped - baseIdx;
  const travelFraction = Math.min(1, localT / glideRatio);
  const easedTravel = easeInOutCubic(travelFraction);
  const arrivedIdx = localT >= glideRatio * 0.92 ? Math.min(maxIndex, baseIdx + 1) : baseIdx;
  return {
    baseIdx,
    travelFraction,
    visualProgress: baseIdx + easedTravel,
    arrivedIdx,
  };
}

/**
 * Pick an appropriate camera zoom level for framing a travel leg of a given distance.
 */
export function zoomForDistanceMeters(meters: number): number {
  if (meters < 600) return 14.6;
  if (meters < 1800) return 13.4;
  if (meters < 6000) return 11.9;
  if (meters < 20000) return 10.6;
  if (meters < 80000) return 9.0;
  if (meters < 300000) return 7.2;
  return 5.6;
}

/**
 * Rewrite vector map symbol layers to prefer English labels (`name:en`) over local script.
 */
export function enforceEnglishMapLabels(map: MapLibreMap): void {
  try {
    const layers = map.getStyle()?.layers ?? [];
    for (const layer of layers) {
      if (layer.type !== "symbol") {
        continue;
      }
      const lowerId = layer.id.toLowerCase();
      if (
        lowerId.includes("shield") ||
        lowerId.includes("housenumber") ||
        lowerId.includes("motorway")
      ) {
        continue;
      }
      const textField = map.getLayoutProperty(layer.id, "text-field");
      if (!textField) {
        continue;
      }
      const serialized = JSON.stringify(textField);
      if (serialized.includes("ref") || serialized.includes("housenumber")) {
        continue;
      }
      if (serialized.includes("name")) {
        map.setLayoutProperty(layer.id, "text-field", [
          "coalesce",
          ["get", "name:en"],
          ["get", "name:latin"],
          ["get", "name"],
        ]);
      }
    }
  } catch {
    // Style may still be loading; safe to ignore transient reads.
  }
}
