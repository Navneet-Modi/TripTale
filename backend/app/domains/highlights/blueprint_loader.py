"""Runtime Markdown blueprint loader for TripTale creative generation."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

DEFAULT_BLUEPRINTS_DIR = Path(__file__).resolve().parents[2] / "highlights" / "blueprints"

FORMAT_BLUEPRINT_MAP: dict[str, tuple[str, ...]] = {
    "summary_card": (
        "00_theme_and_photo_enhancer.md",
        "01_map_renderer.md",
        "02_trip_postcard.md",
    ),
    "photo_frame": (
        "00_theme_and_photo_enhancer.md",
        "01_map_renderer.md",
        "03_wall_frame.md",
    ),
    "story_9x16_card": (
        "00_theme_and_photo_enhancer.md",
        "01_map_renderer.md",
        "04_story_poster.md",
    ),
    "book": (
        "00_theme_and_photo_enhancer.md",
        "01_map_renderer.md",
        "05_editorial_photobook.md",
    ),
    "social_reel": (
        "00_theme_and_photo_enhancer.md",
        "01_map_renderer.md",
        "06_video_reel_and_audio.md",
    ),
}


class BlueprintLoader:
    """Loads markdown creative instructions & LLM prompt directives at runtime."""

    def __init__(self, blueprints_dir: Path | None = None) -> None:
        self.blueprints_dir = Path(blueprints_dir or DEFAULT_BLUEPRINTS_DIR)

    def available_blueprints(self) -> list[str]:
        """Return sorted filenames of all available markdown blueprint specs."""
        if not self.blueprints_dir.exists():
            return []
        return sorted(p.name for p in self.blueprints_dir.glob("*.md"))

    def load_file(self, filename: str) -> str:
        """Read a single markdown blueprint file cleanly from disk."""
        target = (self.blueprints_dir / filename).resolve()
        root = self.blueprints_dir.resolve()
        if not str(target).startswith(str(root)) or not target.exists():
            raise FileNotFoundError(f"Blueprint not found: {filename}")
        return target.read_text(encoding="utf-8")

    def load_for_format(self, format_key: str, *, max_chars: int = 12000) -> str:
        """Concatenate the relevant blueprint markdown instructions for a creative format."""
        files = FORMAT_BLUEPRINT_MAP.get(
            format_key,
            ("00_theme_and_photo_enhancer.md",),
        )
        # Put the format-specific blueprint first so key layout rules remain untrimmed
        ordered = (files[-1], *files[:-1]) if len(files) > 1 else files
        chunks: list[str] = []
        for fname in ordered:
            try:
                chunks.append(self.load_file(fname).strip())
            except FileNotFoundError:
                continue
        combined = "\n\n---\n\n".join(chunks)
        return combined[:max_chars]


@lru_cache(maxsize=4)
def get_blueprint_loader(blueprints_dir: Path | None = None) -> BlueprintLoader:
    """Return a cached BlueprintLoader instance."""
    return BlueprintLoader(blueprints_dir=blueprints_dir)
