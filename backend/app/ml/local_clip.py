"""
Local CLIP (ViT-B/32, ONNX on CPU). Image and text vectors share one 512-dim
space and are unit length, so a dot product is cosine similarity.

Only the catalogue import uses this; API requests work from stored vectors.
"""
import hashlib
import logging
import os
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

# Pinned, so every photo is measured by exactly the same model
MODEL_URL = ("https://huggingface.co/Qdrant/clip-ViT-B-32-vision/resolve/"
             "e0c24ed0fa57fa3e4f97f30de74c51d944036ace/model.onnx")
MODEL_SHA256 = "c68d3d9a200ddd2a8c8a5510b576d4c94d1ae383bf8b36dd8c084f94e1fb4d63"
# Where to keep it between runs. Unset online: Vercel's disk is too small for it
MODEL_DIR = os.environ.get("CLIP_MODEL_DIR")

_SIDE = 224
_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)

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
    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 1   # on Vercel's one processor, more is ten times slower
    return onnxruntime.InferenceSession(_model_bytes(), options, providers=["CPUExecutionProvider"])


def _model_bytes() -> bytes:
    """The 350 MB image model, held in memory rather than on disk."""
    saved = Path(MODEL_DIR) / f"{MODEL_SHA256}.onnx" if MODEL_DIR else None
    if saved and saved.exists():
        return saved.read_bytes()
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        data = client.get(MODEL_URL).raise_for_status().content
    if hashlib.sha256(data).hexdigest() != MODEL_SHA256:
        raise RuntimeError("The image model arrived damaged or changed")
    logger.info("Downloaded the image model")
    if saved:
        partial = saved.with_suffix(".partial")
        partial.write_bytes(data)
        partial.rename(saved)
    return data


def _prepare(image: Image.Image) -> np.ndarray:
    """CLIP's own steps: shortest side to 224, cut out the middle square, standardise the colours."""
    image = image.convert("RGB")
    short, long = sorted(image.size)
    scaled = int(_SIDE * long / short)
    image = image.resize((_SIDE, scaled) if image.width <= image.height else (scaled, _SIDE), Image.Resampling.BICUBIC)
    left, top = (image.width - _SIDE) // 2, (image.height - _SIDE) // 2
    pixels = np.asarray(image.crop((left, top, left + _SIDE, top + _SIDE)), dtype=np.float32) / 255
    return ((pixels - _MEAN) / _STD).transpose(2, 0, 1)


def unit(x: np.ndarray) -> np.ndarray:
    """Scale vectors to length 1, leaving zero vectors alone."""
    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(norm == 0, 1, norm)


def embed_images(images: list[Image.Image]) -> np.ndarray:
    batches = (np.stack([_prepare(i) for i in images[n : n + 8]]) for n in range(0, len(images), 8))
    return unit(np.concatenate([_vision().run(None, {"pixel_values": b})[0] for b in batches]))


def compute_text_vectors() -> np.ndarray:
    """One row per aesthetic, then one per styling prompt."""
    from fastembed import TextEmbedding
    model = TextEmbedding("Qdrant/clip-ViT-B-32-text", cache_dir=MODEL_DIR)

    def embed(texts: list[str]) -> np.ndarray:
        return unit(np.array(list(model.embed(texts)), dtype=np.float32))

    styles = unit(np.stack([embed(p).mean(axis=0) for p in AESTHETIC_PROMPTS.values()]))
    return np.vstack([styles, embed(_STYLING_PROMPTS)])


# Saved with the code so imports needn't load a second 240 MB model. After
# changing a prompt:  python -m app.ml.local_clip
_TEXT_VECTORS_FILE = Path(__file__).with_name("text_vectors.npy")


@lru_cache(maxsize=1)
def _text_vectors() -> np.ndarray:
    return np.load(_TEXT_VECTORS_FILE)


def aesthetic_vectors() -> np.ndarray:
    return _text_vectors()[: len(AESTHETICS)]


def _styling_vectors() -> np.ndarray:
    return _text_vectors()[len(AESTHETICS) :]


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


if __name__ == "__main__":
    np.save(_TEXT_VECTORS_FILE, compute_text_vectors())
