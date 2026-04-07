"""
Dominant color extraction using colorthief.
Maps raw RGB values to named colors from our taxonomy.
"""
import io
import math
import httpx
from colorthief import ColorThief

COLOR_MAP: list[tuple[tuple[int, int, int], str]] = [
    ((0, 0, 0), "black"),
    ((255, 255, 255), "white"),
    ((128, 128, 128), "grey"),
    ((0, 0, 128), "navy"),
    ((245, 245, 220), "beige"),
    ((139, 69, 19), "brown"),
    ((220, 20, 60), "red"),
    ((0, 128, 0), "green"),
    ((0, 0, 255), "blue"),
    ((128, 0, 128), "purple"),
    ((255, 165, 0), "orange"),
    ((255, 255, 0), "yellow"),
    ((255, 182, 193), "pink"),
]


def _closest_color(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    min_dist = float("inf")
    closest = "black"
    for (cr, cg, cb), name in COLOR_MAP:
        dist = math.sqrt((r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2)
        if dist < min_dist:
            min_dist = dist
            closest = name
    return closest


async def extract_palette(image_url: str, color_count: int = 4) -> list[str]:
    """
    Download image, extract up to `color_count` dominant colors,
    map each to our named color taxonomy.
    Returns deduplicated list (preserving order by dominance).
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(image_url)
            resp.raise_for_status()
            image_bytes = resp.content

        ct = ColorThief(io.BytesIO(image_bytes))
        palette = ct.get_palette(color_count=color_count, quality=5)

        named = []
        seen = set()
        for rgb in palette:
            name = _closest_color(rgb)
            if name not in seen:
                seen.add(name)
                named.append(name)
        return named
    except Exception:
        return []
