"""
ClassifierClient — single interface for all ML inference.

Prototype: calls HuggingFace Inference API.
Production: set CLASSIFIER_BASE_URL to your self-hosted open_clip server.
Zero code changes required — swap one env var.
"""
import httpx
from dataclasses import dataclass, field
from app.core.config import settings

AESTHETICS = [
    "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
    "techwear", "y2k", "vintage", "workwear", "cottagecore",
    "dark-academia", "avant-garde", "sport", "luxury-casual",
]

SILHOUETTES = [
    "a relaxed and layered street outfit",
    "a fitted and minimal outfit",
    "an oversized and bold silhouette",
    "a structured and tailored look",
    "a cropped and athletic outfit",
]

MOODS = ["casual", "formal", "athletic", "editorial"]

SEASONS = ["a summer outfit", "a winter outfit", "a fall outfit", "a spring outfit"]

QUALITY_LABELS = ["a high-quality fashion photograph", "a blurry or low-quality photo"]
FLAT_LAY_LABELS = ["a person wearing a full outfit", "a flat lay product photo"]


@dataclass
class ImageTagResult:
    aesthetic_blend: dict[str, float] = field(default_factory=dict)
    silhouette: str | None = None
    mood: str | None = None
    season: list[str] = field(default_factory=list)
    quality_score: float = 0.0
    is_flat_lay: bool = False
    confidence: float = 0.0


@dataclass
class TextTagResult:
    brand: str | None = None
    type: str | None = None
    condition: str | None = None
    aesthetic: list[str] = field(default_factory=list)
    brand_tier: str | None = None
    confidence: float = 0.0


class ClassifierClient:
    def __init__(self):
        self.base_url = settings.CLASSIFIER_BASE_URL.rstrip("/")
        self.headers = {"Authorization": f"Bearer {settings.HF_API_KEY}"}

    async def _zero_shot(self, image_url: str, candidate_labels: list[str]) -> dict[str, float]:
        """Run CLIP zero-shot classification. Returns {label: probability}."""
        url = f"{self.base_url}/models/openai/clip-vit-large-patch14"
        payload = {
            "inputs": image_url,
            "parameters": {"candidate_labels": candidate_labels},
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload, headers=self.headers)
            resp.raise_for_status()
            data = resp.json()

        # HF response: [{"label": "...", "score": 0.xx}, ...]
        if isinstance(data, list):
            return {item["label"]: item["score"] for item in data}
        return {}

    async def classify_image(self, image_url: str) -> ImageTagResult:
        """
        Full image classification pipeline:
        - Aesthetic probability distribution (CLIP zero-shot)
        - Silhouette, mood, season, quality, flat-lay detection
        """
        # Run all classification tasks concurrently
        import asyncio
        aesthetic_task = self._zero_shot(image_url, AESTHETICS)
        silhouette_task = self._zero_shot(image_url, SILHOUETTES)
        mood_task = self._zero_shot(image_url, MOODS)
        season_task = self._zero_shot(image_url, SEASONS)
        quality_task = self._zero_shot(image_url, QUALITY_LABELS)
        flat_lay_task = self._zero_shot(image_url, FLAT_LAY_LABELS)

        (
            aesthetic_scores,
            silhouette_scores,
            mood_scores,
            season_scores,
            quality_scores,
            flat_lay_scores,
        ) = await asyncio.gather(
            aesthetic_task, silhouette_task, mood_task,
            season_task, quality_task, flat_lay_task,
        )

        # Silhouette: top label, stripped of descriptive prefix
        top_silhouette = max(silhouette_scores, key=silhouette_scores.get) if silhouette_scores else None

        # Season: multi-label — accept all seasons with probability > 0.25
        seasons_detected = [
            s.replace("a ", "").replace(" outfit", "")
            for s, score in season_scores.items()
            if score > 0.25
        ]

        quality_score = quality_scores.get("a high-quality fashion photograph", 0.0)
        is_flat_lay = flat_lay_scores.get("a flat lay product photo", 0.0) > 0.6

        # Confidence = top aesthetic probability
        top_aesthetic_score = max(aesthetic_scores.values()) if aesthetic_scores else 0.0

        return ImageTagResult(
            aesthetic_blend=aesthetic_scores,
            silhouette=top_silhouette,
            mood=max(mood_scores, key=mood_scores.get) if mood_scores else None,
            season=seasons_detected,
            quality_score=quality_score,
            is_flat_lay=is_flat_lay,
            confidence=top_aesthetic_score,
        )

    async def get_embedding(self, image_url: str) -> list[float] | None:
        """Get raw 512-dim CLIP embedding for a given image URL."""
        url = f"{self.base_url}/models/openai/clip-vit-large-patch14"
        payload = {"inputs": {"image": image_url}}
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload, headers=self.headers)
            if resp.status_code != 200:
                return None
            data = resp.json()
            if isinstance(data, list) and len(data) == 512:
                return data
        return None
