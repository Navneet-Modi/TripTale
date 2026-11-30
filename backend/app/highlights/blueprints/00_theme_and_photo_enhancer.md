# Blueprint 00: Dynamic Theme Engine & Photo Enhancement

## Role & Objective
Never render any travel output on a flat, muddy, or arbitrary default dark-brown background. Every TripTale card, wall frame, story poster, photobook, and video reel must receive an intentional, magazine-grade visual identity derived from the trip's actual photography and setting.

## 8 Curated Magazine-Grade Themes
Select the best-matching theme by combining extracted dominant/accent photo color palettes (k-means / HSV hue-saturation-luminance clustering) with scene context (urban, coastal, forest, golden hour, night, film, architecture):

1. **`cobalt_morning` — Cobalt Morning / Urban Energy**
   - Canvas: Crisp slate-alabaster (`#F4F7FC`) or deep slate-navy (`#0F172A` for high-energy night runs)
   - Ink: `#0F172A` (on light) / `#F8FAFC` (on dark)
   - Accents: Electric cobalt `#1D4ED8`, azure sky `#38BDF8`
   - Best for: Marathons, city mornings, blue sky/jerseys/architecture, cool daylight frames.
2. **`warm_heritage` — Warm Heritage / Golden Hour**
   - Canvas: Sun-washed sandstone `#F4EAD9`, elevated cream card `#FAF4EA`
   - Ink: `#231812`, Muted: `#6B5344`, Accent: Terracotta `#B84528` & Burnished Gold `#C58B32`
   - Best for: Temples, desertforts, sunset golden hour, warm sandstone/brick scenes.
3. **`coastal_breeze` — Coastal Breeze**
   - Canvas: Airy sea-salt white `#F2F8FB`, translucent mist `#FFFFFF`
   - Ink: `#0F2936`, Muted: `#4E6E7D`, Accent: Cerulean `#0284C7` & Coral `#EA6D55`
   - Best for: Oceans, beaches, islands, lakes, bright cyan skies.
4. **`forest_mist` — Forest & Mist**
   - Canvas: Deep botanical pine `#14221B` (or pale moss `#EEF3EE` for bright daytime meadows)
   - Ink: `#EDF5EF`, Muted: `#9FB8A8`, Accent: Botanical sage `#74C69D`
   - Best for: Mountains, bamboo groves, hikes, rainforests, lush green valleys.
5. **`nocturne_neon` — Nocturne / Neon City**
   - Canvas: Rich charcoal-indigo `#0D111A`, card surface `#161C2B`
   - Ink: `#F3F6FC`, Muted: `#9BA7C0`, Accent: Dynamic neon glow extracted from the scene (amber/magenta/cyan `#F472B6` / `#38BDF8`)
   - Best for: Night markets, illuminated skylines, twilight concerts, dark-mode photography.
6. **`vintage_film` — Vintage Film / Analog 35mm**
   - Canvas: Warm archival film stock `#F2ECE1` or darkroom matte `#171412`
   - Ink: `#1F1A16` (light) / `#F4EFE6` (dark), Accent: Kodak amber `#D97736`
   - Styling: Subtle grain texture, 35mm date-stamp monospace tags, clean thin borders.
7. **`minimalist_gallery` — Minimalist Gallery (Kinfolk / Cereal Style)**
   - Canvas: Pure archival cotton white `#FAF9F6`, stone hairline `#E4E0D8`
   - Ink: `#181715`, Muted: `#736E66`, Accent: Quiet umber `#8C5E3C`
   - Styling: Generous whitespace, unhurried museum serif headers, tracked uppercase sans labels.
8. **`scrapbook_postcard` — Scrapbook / Postcard Collage**
   - Canvas: Textured cotton-kraft `#F5EFE4`, crisp ivory photo frames `#FFFFFF`
   - Ink: `#292018`, Muted: `#786858`, Accent: Postal carmine `#C2412D`
   - Styling: Soft layered elevation shadows, coordinate postmark badges, subtle paper fibers.

## Atmospheric Depth Rules
- Never leave any background as a flat solid hex fill.
- Layer 2 soft radial ambient gradients tinted subtly from the hero photo's dominant & accent palette + subtle SVG film/paper noise grain overlay.
- Always enforce WCAG AA readability (`contrast_ratio >= 4.5:1`) between `ink` and `canvas/surface`.

## Automatic Non-Destructive Photo Enhancement Pipeline
Run on every user photo prior to layout or video placement:
1. EXIF-safe auto-orientation + subtle white-balance neutralization (35% gray-world blend to remove green/fluorescent phone casts while keeping golden sunset warmth).
2. Exposure recovery when dark/flat (`mean_luma < 110`).
3. Contrast (+10%), Vibrance/Color (+10%), and light `UnsharpMask(radius=1.2, percent=65, threshold=3)`.
4. Cohesive theme-matched micro-tint (5–8% strength) across all photos in the asset.
5. Face & saliency focal point preservation (`focal_x`, `focal_y`) so people's faces and landmarks are never clipped.
