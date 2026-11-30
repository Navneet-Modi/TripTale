# Blueprint 02: Editorial Trip Postcard (Landscape 16:10 · 1600×1000 High-DPI PNG)

## Inspiration
Airbnb Editorial destination stories × modern collectible architectural postcards.

## Visual Layout & Composition
- **Grid**: 2-column asymmetric magazine grid inside refined paper-grain borders.
  - **Left Stage (~56% width)**: One commanding **hero photograph** (focal-cropped, enhanced, subtle inner frame elevation) paired above a **3-thumbnail supporting story strip**.
  - **Right Editorial Column (~42% width)**:
    - Postal header badge + crisp GPS coordinate postmark (e.g. `12.97° N · 77.59° E`).
    - Editorial Serif **Headline** + clean Sans **Subtitle / Date Range**.
    - Short 2-line poetic **Story Note** anchored to real stop places.
    - Embedded **Real-Tile Route Map** showing curved/routed journey stops.
    - Tracked uppercase **Stop Highlights** list.

## Strict Zero-Truncation Copy Rules
Never emit `...` or ellipsis clipping anywhere on the postcard:
- `headline`: **max 28 characters** (punchy, evocative, specific — e.g., `"Bengaluru Dawn Stride"`).
- `subtitle`: **max 55 characters** (place & date anchor — e.g., `"Cubbon Park to MG Road · Nov 2026"`).
- `editorial_note`: **max 125 characters** (2 crisp sentences maximum).
- `caption` per photo: **max 45 characters** (specific visual detail, zero generic travel clichés).
