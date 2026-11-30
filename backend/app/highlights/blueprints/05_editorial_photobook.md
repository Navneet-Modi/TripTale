# Blueprint 05: Editorial Collector Photobook (Multi-Spread Interactive Web + Print PDF)

## Inspiration
*Kinfolk*, *Cereal Magazine*, and *Lonely Planet* collector hardcover editions.

## Spread Sequencing Variety Rule
No two consecutive spreads should share identical geometry. Rotate organically across:
1. **Cover Spread**: Left endpaper = Poetic **Opening Dedication** + numbered **Journey Index** + embedded **Real-Tile Overview Map**; Right plate = Framed or full-bleed **Cover Photograph** + Volume Headline & Chapter count.
2. **`hero_fullbleed`**: Asymmetric spread pairing an expansive hero plate on one side with generous editorial breathing room, place badge, serif headline, and whisper pull-quote facing it.
3. **`editorial_duo`**: Balanced 2-photo conversational spread comparing two stops side-by-side with aligned baseline captions.
4. **`asymmetric_trio`**: Magazine grid pairing 1 tall anchor plate beside 2 stacked moment tiles + quiet chapter note.
5. **`map_chapter`**: Chapter transition spread pairing the **Real-Tile Route Map** zoomed to the journey stops on the left with a narrative milestone spotlight photo on the right.
6. **`moment_spotlight`**: Tactile detail spread highlighting cuisine, street craft, or portrait expression with generous cream/gallery mat border and italicized pull-quote.

## Print & Web Fidelity Rules
- Maintain crisp page margins, center book-spine crease shadow in web preview, and clean `@page { size: landscape; margin: 0; }` CSS rules so PDF exports preserve exact background gradients and photo framing without orphaned headers.
- Every caption (`<= 90 chars`) and pull-quote (`<= 80 chars`) must fit cleanly inside its typography column with zero `...` truncation.
