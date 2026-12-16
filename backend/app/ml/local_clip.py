"""
Local CLIP (ViT-B/32, ONNX on CPU). Image and text vectors share one 512-dim
space and are unit length, so a dot product is cosine similarity.

Only the catalogue import uses this; API requests work from stored vectors.
"""
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

MODEL_DIR = os.environ.get("CLIP_MODEL_DIR", "/models")

# Two phrasings each: what the clothes are, and how the style reads
AESTHETIC_PROMPTS: dict[str, list[str]] = {
    "streetwear": ["a streetwear outfit with a graphic hoodie and baggy pants", "urban skate style clothing"],
    "minimalist": ["a minimalist outfit in plain neutral colors", "clean simple understated clothing without logos"],
    "preppy": ["a preppy outfit with a rugby shirt or cable knit sweater", "ivy league collegiate style clothing"],
    "old-money": ["an old money outfit with a tailored wool blazer", "quiet classic aristocratic country club clothing"],
    "gorpcore": ["a gorpcore outfit with a hiking fleece or puffer jacket", "outdoor mountain trail clothing"],
    "techwear": ["a techwear outfit with black technical waterproof fabric", "futuristic utilitarian clothing with straps and zips"],
    "y2k": ["a y2k outfit with a baby tee and low rise jeans", "early 2000s party girl style clothing"],
    "vintage": ["a vintage outfit with a retro 1970s pattern", "faded thrifted retro clothing"],
    "workwear": ["a workwear outfit with a canvas chore coat", "rugged denim and duck canvas work clothing"],
    "cottagecore": ["a cottagecore outfit with a floral prairie dress", "romantic rustic clothing with lace and ruffles"],
    "dark-academia": ["a dark academia outfit with a tweed jacket and turtleneck", "moody scholarly clothing in brown and black"],
    "avant-garde": ["an avant-garde outfit with a sculptural asymmetric shape", "experimental high fashion runway clothing"],
    "sport": ["an athletic outfit for running or the gym", "performance sportswear and track clothing"],
    "luxury-casual": ["a luxury casual outfit with relaxed cashmere knitwear", "elevated designer loungewear"],
}
AESTHETICS = list(AESTHETIC_PROMPTS)

_STYLING_PROMPTS = ["a menswear lookbook photo", "a womenswear lookbook photo"]


@lru_cache(maxsize=1)
def _vision():
    from fastembed import ImageEmbedding
    return ImageEmbedding("Qdrant/clip-ViT-B-32-vision", cache_dir=MODEL_DIR)


@lru_cache(maxsize=1)
def _text():
    from fastembed import TextEmbedding
    return TextEmbedding("Qdrant/clip-ViT-B-32-text", cache_dir=MODEL_DIR)


def unit(x: np.ndarray) -> np.ndarray:
    """Scale vectors to length 1, leaving zero vectors alone."""
    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(norm == 0, 1, norm)


def embed_images(images: list[Image.Image]) -> np.ndarray:
    return unit(np.array(list(_vision().embed(images, batch_size=32)), dtype=np.float32))


def _embed_texts(texts: list[str]) -> np.ndarray:
    return unit(np.array(list(_text().embed(texts)), dtype=np.float32))


@lru_cache(maxsize=1)
def aesthetic_vectors() -> np.ndarray:
    return unit(np.stack([_embed_texts(p).mean(axis=0) for p in AESTHETIC_PROMPTS.values()]))


@lru_cache(maxsize=1)
def _styling_vectors() -> np.ndarray:
    return _embed_texts(_STYLING_PROMPTS)


def _softmax(logits: np.ndarray) -> np.ndarray:
    e = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def outfit_photo_scores(vectors: np.ndarray) -> np.ndarray:
    """
    How clearly each photo shows someone wearing a whole outfit, as opposed to a
    flat product shot, a detail or a tight crop. Above 1 is reliably an outfit.

    A linear classifier over CLIP vectors, fitted to about 200 hand-labelled
    store photos. CLIP text prompts alone could not tell these shots apart.
    """
    probe = np.load(Path(__file__).with_name("outfit_photo_probe.npy"))
    return vectors @ probe[:512] + probe[512]


def lookbook_section(vector: np.ndarray) -> str:
    """Which lookbook a photo of a unisex garment was styled for."""
    men, women = vector @ _styling_vectors().T
    return "men" if men > women else "women"


def aesthetic_blends(vectors: np.ndarray, priors: np.ndarray) -> np.ndarray:
    """
    Per-item aesthetic probabilities, rows matching `vectors`.

    Raw CLIP scores favour some labels across the board, so each label is
    standardised over the whole catalogue first: an item counts as "preppy" when
    it is unusually preppy for this catalogue. `priors` nudges towards what the
    brand is known for.
    """
    sims = vectors @ aesthetic_vectors().T
    z = (sims - sims.mean(axis=0)) / (sims.std(axis=0) + 1e-6)
    return _softmax(1.5 * (z + priors))
