# Blueprint 06: AI Video Reel & Sound Design (1080p MP4 · Zero Voiceover)

## Strict Audio Mandate: MUSIC + SOUND FX ONLY (ZERO VOICEOVER / NO TTS)
- Never synthesize spoken narration, voiceover, or TTS audio tracks under any circumstance.
- Use **Jamendo API** (primary) for mood-matched instrumental music tracks matched to the trip theme (`cobalt_morning` / `upbeat_wanderlust`, `warm_heritage` / `warm_acoustic`, `coastal_breeze` / `lofi_chill`, `nocturne_neon` / `cinematic_ambient`). Fall back cleanly to Freesound or procedural groove when needed.
- Layer tasteful SFX from **Freesound API** (primary) or **ElevenLabs Sound Effects API** (optional custom fallback):
  1. Soft **camera shutter click** on key portrait/hero reveals.
  2. Gentle **cinematic whoosh / swoosh** on map & chapter cuts.
  3. Subtle **1.8s ambient atmospheric bed** (city dawn / forest breeze / coastal surf) under the opener.
- Master with **FFmpeg** loudness normalization (`loudnorm=I=-16:TP=-1.5:LRA=11`), gentle **-4dB music ducking** under SFX transients, and smooth **1.0s fade-in + 2.0s fade-out**.

## Visual Pacing & Full-Bleed Motion (Fix Flat Blur Boxes)
- **Full-Bleed Fill**:
  - Portrait & square shots fill the 1080×1920 (or 1080×1080) frame cleanly with focal-aware coverage and gentle 30fps eased Ken Burns zoom (`1.0x -> 1.08x`) + subtle pan.
  - Wide landscape shots in 9:16 use either **smooth horizontal cinema pan** across the full-bleed height OR an animated **Editorial Floating Plate Stage** (crisp elevated plate with soft drop shadow & subtle animated ticker over an atmospheric palette-matched backdrop — never an awkward raw static box).
- **Animated Real-Tile Map Sequence (2.2s Opener or Closer)**:
  - Render real cartographic tiles centered on the trip stops and smoothly animate the glowing route path & stop pins drawing sequentially as an intro/outro chapter marker.
- **Beat-Aware Cuts**: Snap variable shot durations (`1.4s–2.4s`) to detected musical peaks (`beat_times`) with smooth `whip_left`, `zoom_punch`, warm `flash_warm`, and optical `dissolve` transitions + clean fade-in title/location typography.
