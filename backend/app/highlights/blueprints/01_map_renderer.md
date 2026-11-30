# Blueprint 01: Real-Tile Map Renderer & Route Geometry

## Goal
Never draw straight geometric lines on an empty solid rectangle. Every map in a TripTale export must display real geography stitched from cartographic tiles with natural routed curves.

## Tile Styling & Theme Matching
Fetch standard Web Mercator (256x256) tiles centered around the trip bounding box with generous visual margin (at least 18% padding so stop pins never crowd frame edges):
- Dark editorial themes (`nocturne_neon`, dark `vintage_film`, `forest_mist`, `midnight_gallery`): CartoDB **Dark Matter** (`dark_all`).
- Minimalist / bright urban themes (`minimalist_gallery`, `cobalt_morning`, `coastal_breeze`): CartoDB **Positron** (`light_all`) with gentle theme tinting.
- Heritage / Postcard / Scrapbook themes (`warm_heritage`, `scrapbook_postcard`, light `vintage_film`): CartoDB **Voyager** (`rastertiles/voyager`) warmed subtly to match the paper palette.

## Natural Route Geometry
1. **Road / Trail Snapping (Primary)**: Query the public **OSRM** routing engine (`router.project-osrm.org/route/v1/driving`) for consecutive stops within regional travel distance (`<= 450 km`). Decode GeoJSON coordinates so routes trace real highways, coastal roads, and streets.
2. **Smooth Spline Fallback**: When stops span long distances (flights/cross-country) or OSRM is unavailable, compute a multi-sample **Catmull-Rom cubic spline** between consecutive waypoints so paths curve naturally instead of jagged straight triangles.

## Cartographic Polish
- Render a translucent soft outer glow underneath the primary route curve in the theme's `accent` color.
- Overlay crisp ringed/numbered circular markers for Start, waypoints, and Finish so route direction is immediately legible.
- Frame the map with clean rounded corners and a subtle edge vignette integrating seamlessly with the surrounding design surface.
