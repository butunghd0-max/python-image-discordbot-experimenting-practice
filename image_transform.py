"""
Google Gemini image transformation module.

Uses the Gemini API (Nano Banana) to transform a source image into
an AI-generated version based on a text prompt. Completely free!
"""

import io
import asyncio
from PIL import Image, ImageDraw, ImageFont

from google import genai
from google.genai import types

DEFAULT_PROMPT = "Transform this photo into an AI generated artistic portrait, highly detailed, beautiful lighting"
MODEL = "gemini-2.5-flash-preview-image-generation"


async def transform_image(
    image_bytes: bytes,
    api_key: str,
    prompt: str = DEFAULT_PROMPT,
) -> bytes:
    """
    Transform an image using Google Gemini's image generation.

    Args:
        image_bytes: Raw bytes of the source image.
        api_key: Google Gemini API key.
        prompt: Text prompt describing the desired transformation.

    Returns:
        Raw bytes of the generated image (PNG).

    Raises:
        TransformError: If the API call fails.
    """
    try:
        input_image = _prepare_image(image_bytes)

        # Create Gemini client
        client = genai.Client(api_key=api_key)

        # Run the synchronous Gemini call in a thread to avoid blocking
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=MODEL,
            contents=[prompt, input_image],
            config=types.GenerateContentConfig(
                response_modalities=["TEXT", "IMAGE"],
            ),
        )

        # Extract the generated image from the response
        for part in response.candidates[0].content.parts:
            if part.inline_data is not None:
                return part.inline_data.data

        raise TransformError(
            "Gemini returned a response but no image was generated. "
            "Try a different prompt or image!"
        )

    except TransformError:
        raise
    except Exception as e:
        raise TransformError(f"Gemini API error: {type(e).__name__}: {e}")


def _prepare_image(image_bytes: bytes) -> Image.Image:
    """Load, convert, and resize an image for the API."""
    img = Image.open(io.BytesIO(image_bytes))

    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")

    max_dim = 1536
    if img.width > max_dim or img.height > max_dim:
        img.thumbnail((max_dim, max_dim), Image.LANCZOS)

    return img


def create_comparison(original_bytes: bytes, transformed_bytes: bytes) -> bytes:
    """
    Create a side-by-side comparison image with labels.

    Args:
        original_bytes: Raw bytes of the original image.
        transformed_bytes: Raw bytes of the transformed image.

    Returns:
        Raw bytes of the comparison image (PNG).
    """
    original = Image.open(io.BytesIO(original_bytes)).convert("RGB")
    transformed = Image.open(io.BytesIO(transformed_bytes)).convert("RGB")

    # Normalize heights
    target_height = min(original.height, transformed.height, 1024)
    original = _resize_to_height(original, target_height)
    transformed = _resize_to_height(transformed, target_height)

    # Layout
    label_height = 40
    gap = 8
    total_width = original.width + gap + transformed.width
    total_height = target_height + label_height

    canvas = Image.new("RGB", (total_width, total_height), (30, 30, 30))

    # Draw labels
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except (OSError, IOError):
        font = ImageFont.load_default()

    # "ORIGINAL" label
    orig_label_x = original.width // 2
    draw.text((orig_label_x, 8), "ORIGINAL", fill=(180, 180, 180), font=font, anchor="mt")

    # "AI GENERATED" label
    ai_label_x = original.width + gap + transformed.width // 2
    draw.text((ai_label_x, 8), "AI GENERATED", fill=(138, 43, 226), font=font, anchor="mt")

    # Paste images below labels
    canvas.paste(original, (0, label_height))
    canvas.paste(transformed, (original.width + gap, label_height))

    output = io.BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()


def _resize_to_height(img: Image.Image, height: int) -> Image.Image:
    """Resize an image to a target height, preserving aspect ratio."""
    ratio = height / img.height
    new_width = int(img.width * ratio)
    return img.resize((new_width, height), Image.LANCZOS)


class TransformError(Exception):
    """Raised when the image transformation fails."""
    pass
