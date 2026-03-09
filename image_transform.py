"""
Gemini image transformation module — handles API calls and image utilities.
To swap AI providers, replace transform_image() with a different API call.
"""

import io
import asyncio
from PIL import Image, ImageDraw, ImageFont

from google import genai
from google.genai import types

DEFAULT_PROMPT = "Transform this photo into an AI generated artistic portrait, highly detailed, beautiful lighting"
MODEL = "gemini-2.5-flash-preview-image-generation"


async def transform_image(image_bytes: bytes, api_key: str, prompt: str = DEFAULT_PROMPT) -> bytes:
    """Send an image + prompt to Gemini, returns the generated image as PNG bytes."""
    try:
        input_image = _prepare_image(image_bytes)
        client = genai.Client(api_key=api_key)

        response = await asyncio.to_thread(
            client.models.generate_content,
            model=MODEL,
            contents=[prompt, input_image],
            config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]),
        )

        for part in response.candidates[0].content.parts:
            if part.inline_data is not None:
                return part.inline_data.data

        raise TransformError("Gemini returned no image. Try a different prompt or image!")

    except TransformError:
        raise
    except Exception as e:
        raise TransformError(f"Gemini API error: {type(e).__name__}: {e}")


def create_comparison(original_bytes: bytes, transformed_bytes: bytes) -> bytes:
    """Stitch original + transformed side-by-side with labels."""
    original = Image.open(io.BytesIO(original_bytes)).convert("RGB")
    transformed = Image.open(io.BytesIO(transformed_bytes)).convert("RGB")

    target_height = min(original.height, transformed.height, 1024)
    original = _resize_to_height(original, target_height)
    transformed = _resize_to_height(transformed, target_height)

    label_height = 40
    gap = 8
    total_width = original.width + gap + transformed.width
    total_height = target_height + label_height

    canvas = Image.new("RGB", (total_width, total_height), (30, 30, 30))
    draw = ImageDraw.Draw(canvas)

    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except (OSError, IOError):
        font = ImageFont.load_default()

    draw.text((original.width // 2, 8), "ORIGINAL", fill=(180, 180, 180), font=font, anchor="mt")
    draw.text((original.width + gap + transformed.width // 2, 8), "AI GENERATED", fill=(138, 43, 226), font=font, anchor="mt")

    canvas.paste(original, (0, label_height))
    canvas.paste(transformed, (original.width + gap, label_height))

    output = io.BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()


def _prepare_image(image_bytes: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(image_bytes))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    max_dim = 1536
    if img.width > max_dim or img.height > max_dim:
        img.thumbnail((max_dim, max_dim), Image.LANCZOS)
    return img


def _resize_to_height(img: Image.Image, height: int) -> Image.Image:
    ratio = height / img.height
    return img.resize((int(img.width * ratio), height), Image.LANCZOS)


class TransformError(Exception):
    pass
